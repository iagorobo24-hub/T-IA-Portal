"""CLI agent-native para TIA Portal V20.

Contrato (el que un agente puede aprender sin leer este código):

* Todo comando acepta ``--json`` y devuelve un sobre con ``ok`` y ``data``.
* Códigos de salida estables: 0 ok, 1 error, 2 uso, 3 compuerta, 4 transporte.
* Las escrituras se anuncian antes de ocurrir: ``--apply`` es obligatorio y el
  resultado incluye lo que se tocó.
* ``tia skill`` imprime la ruta del SKILL.md para que el agente lo lea.

Este proceso **no** habla con Openness: habla con un servidor MCP (o con el daemon,
que a su vez habla con ese servidor). Openness es .NET Framework 4.8 y remoting;
cargarlo en Python no es una opción.
"""

from __future__ import annotations

import atexit
import json
import os
import shlex
import hashlib
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

import click

from .core import gates, registry, session
from .core.engine import OperationEngine, EngineContext, validate_compile_result
from .core.errors import GateBlocked, NotFoundError, TiaCliError, ToolError, TransportError
from .core.proposal import EngineeringProposal, ProposedChange
from .core.registry import Verb
from .utils import binding as binding_mod
from .utils import daemon as daemon_mod
from .utils.tia_backend import make_backend

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_GATE = 3
EXIT_TRANSPORT = 4

# Herramientas que cambian el proyecto. `tia call` se niega a ejecutarlas sin --apply.
MUTATING_TOOL_MARKERS = (
    "save", "import", "write", "delete", "create", "generate", "download",
    "compile", "rename", "move", "set", "add", "remove", "archive",
)

_BACKENDS: dict[str, object] = {}
_BINDING_CACHE: dict[str, dict] = {}
_ONLINE_CACHE: dict[str, bool] = {}
_ROSTER_CACHE: dict[str, set] = {}

# Último comando en curso, para que un error que escapa del comando salga igualmente
# con nombre y duración en el sobre JSON.
_CURRENT: dict = {"command": "", "started": 0.0, "ctx": None}


def _close_backends() -> None:
    for backend in _BACKENDS.values():
        try:
            backend.close()
        except Exception:
            pass


atexit.register(_close_backends)


# ---------------------------------------------------------------------------
# Descubrimiento del workspace
# ---------------------------------------------------------------------------

def repo_root() -> Path:
    for candidate in Path(__file__).resolve().parents:
        if (candidate / "30-tools" / "mcp" / "servers.json").is_file():
            return candidate
    for candidate in [Path.cwd(), *Path.cwd().resolve().parents]:
        if (candidate / "30-tools" / "mcp" / "servers.json").is_file():
            return candidate
    return Path.cwd()


def server_manifest() -> dict:
    path = repo_root() / "30-tools" / "mcp" / "servers.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


SERVER_ALIASES = {"inspect": "tia-inspect", "create": "tia-create"}


def resolve_server(name: str) -> tuple[str, list[str]]:
    """Resuelve ejecutable y argumentos desde ``servers.json`` (fuente de verdad del repo).

    Acepta el nombre del manifiesto (``tia-inspect``) y el alias corto (``inspect``).
    Falla con código 4 y una ruta concreta si el binario no está compilado aquí.
    """
    canonical = SERVER_ALIASES.get(name, name)
    manifest = server_manifest().get("servers", {})
    entry = manifest.get(canonical)
    if not entry:
        known = ", ".join(sorted(manifest)) or "(servers.json vacío o ilegible)"
        raise TransportError(
            f"El servidor '{name}' no está en 30-tools/mcp/servers.json.",
            hint=f"Servidores declarados: {known}. Usa --server <nombre> o --server-cmd.",
            details={"server": name, "known": sorted(manifest)},
        )
    command = repo_root() / entry["commandRelative"]
    if not command.is_file():
        raise TransportError(
            f"El binario de '{canonical}' no existe en esta copia del repo: {command}",
            hint=("Compílalo con 30-tools/mcp/<servidor>/build.ps1 o pasa --server-cmd. "
                  "Los binarios están gitignored: cada worktree necesita los suyos."),
            details={"server": canonical, "expected": str(command),
                     "manifest": str(repo_root() / "30-tools" / "mcp" / "servers.json")},
        )
    return str(command), list(entry.get("baseArgs") or [])


# ---------------------------------------------------------------------------
# Contexto y salida
# ---------------------------------------------------------------------------

@dataclass
class Cli:
    json_mode: bool
    transport: str
    server: str
    server_cmd: str | None
    server_args: list[str]
    timeout: float
    project: str | None = None
    fields: dict = field(default_factory=dict)

    def backend(self):
        transport = self.transport
        if transport == "auto":
            transport = "daemon" if daemon_mod.status().get("running") else "stdio"
        if transport == "stdio":
            command = self.server_cmd
            args = self.server_args
            if not command:
                command, args = resolve_server(self.server)
            key = f"stdio::{command}::{','.join(args)}"
            if key not in _BACKENDS:
                _BACKENDS[key] = make_backend(
                    "stdio", command=command, args=args, timeout=self.timeout,
                    cwd=str(Path(command).parent) if Path(command).parent.exists() else None,
                )
            return _BACKENDS[key]
        key = f"{transport}::shared"
        if key not in _BACKENDS:
            _BACKENDS[key] = make_backend(transport, timeout=self.timeout)
        return _BACKENDS[key]


def envelope(command: str, *, data: dict | None = None, error: dict | None = None,
             started: float, ctx: Cli) -> dict:
    payload: dict = {"ok": error is None, "command": command}
    if error is None:
        payload["data"] = data or {}
    else:
        payload["error"] = error
    payload["meta"] = {
        "schemaVersion": 1,
        "durationMs": int((time.monotonic() - started) * 1000),
        "transport": ctx.transport,
        "repoRoot": str(repo_root()),
    }
    return payload


def emit(ctx: Cli, command: str, data: dict, *, started: float, human: list[str] | None = None) -> None:
    if ctx.json_mode:
        click.echo(json.dumps(envelope(command, data=data, started=started, ctx=ctx), ensure_ascii=False, indent=2))
        return
    for line in human or []:
        click.echo(line)
    if not human:
        click.echo(json.dumps(data, ensure_ascii=False, indent=2))


def fail(ctx: Cli, command: str, exc: TiaCliError, *, started: float) -> int:
    if ctx.json_mode:
        click.echo(json.dumps(envelope(command, error=exc.to_dict(), started=started, ctx=ctx),
                              ensure_ascii=False, indent=2))
    else:
        click.echo(f"✗ {command}: {exc.message}", err=True)
        if exc.hint:
            click.echo(f"  → {exc.hint}", err=True)
        if exc.details:
            click.echo(f"  detalle: {json.dumps(exc.details, ensure_ascii=False)[:600]}", err=True)
    return exc.exit_code


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _roster(ctx: Cli) -> set[str]:
    """Roster vivo, una vez por proceso: el CLI nunca asume qué herramientas existen."""
    key = f"{ctx.transport}::{ctx.server}::{ctx.server_cmd}"
    if key not in _ROSTER_CACHE:
        _ROSTER_CACHE[key] = {
            tool["name"] for tool in ctx.backend().list_tools() if tool.get("name")
        }
    return _ROSTER_CACHE[key]


def ensure_software(ctx: Cli, *, plc: str | None = None, explicit: str | None = None,
                    kind: str = "plc") -> str:
    """Revalidate the requested or cached binding against current GetDevices.

    Neither --software nor a previous session binding authorizes a target alone.
    """
    backend = ctx.backend()
    requested = explicit
    if requested is None and not plc:
        previous = session.get_binding(kind) or {}
        if isinstance(previous, dict):
            requested = previous.get("softwarePath")
    resolved = binding_mod.resolve(backend, plc=plc, explicit=requested, kind=kind, project=ctx.project)
    session.set_binding(resolved, kind)
    return resolved["softwarePath"]


def probe_online(ctx: Cli, software: str | None) -> bool | None:
    """Estado online real si el servidor lo expone. `None` = no se puede saber."""
    if not software:
        return None
    if software in _ONLINE_CACHE:
        return _ONLINE_CACHE[software]
    try:
        result = ctx.backend().call_tool("GetOnlineState", {"softwarePath": software})
    except TiaCliError:
        return None
    online = bool(result.get("online"))
    _ONLINE_CACHE[software] = online
    session.set_online(online, result.get("address"))
    return online


# ---------------------------------------------------------------------------
# Grupo raíz
# ---------------------------------------------------------------------------

def begin(ctx: Cli) -> float:
    """Marca el inicio del comando actual y devuelve el instante de referencia."""
    started = time.monotonic()
    current = click.get_current_context(silent=True)
    name = current.command_path.replace("tia ", "") if current else ""
    _CURRENT.update(command=name.strip(), started=started, ctx=ctx)
    return started


class TiaGroup(click.Group):
    """Convierte cualquier ``TiaCliError`` que escape de un comando en sobre + exit code.

    Sin esto, invocar el grupo desde un test o desde otra herramienta devolvería un
    traceback en vez del contrato JSON. El punto de entrada de consola y el
    ``CliRunner`` se comportan igual porque ambos pasan por ``invoke``.
    """

    def invoke(self, ctx: click.Context):
        started = time.monotonic()
        try:
            return super().invoke(ctx)
        except TiaCliError as exc:
            if isinstance(ctx.obj, Cli):
                name = _CURRENT.get("command") or ctx.command_path.replace("tia ", "")
                code = fail(ctx.obj, name, exc, started=started)
            else:
                click.echo(f"✗ {exc.message}", err=True)
                code = exc.exit_code
            raise click.exceptions.Exit(code) from None
        except Exception as exc:  # noqa: BLE001 - un agente no debe recibir un traceback crudo
            if os.environ.get("TIA_CLI_DEBUG") == "1":
                raise
            wrapped = TiaCliError(
                f"Fallo inesperado del CLI: {type(exc).__name__}: {exc}",
                hint="Repite con TIA_CLI_DEBUG=1 para ver el traceback y repórtalo.",
                details={"type": type(exc).__name__},
            )
            if isinstance(ctx.obj, Cli):
                name = _CURRENT.get("command") or ctx.command_path.replace("tia ", "")
                code = fail(ctx.obj, name, wrapped, started=started)
            else:
                click.echo(f"✗ {wrapped.message}", err=True)
                code = wrapped.exit_code
            raise click.exceptions.Exit(code) from None


@click.group(cls=TiaGroup, invoke_without_command=True,
             context_settings={"help_option_names": ["-h", "--help"]})
@click.option("--json", "json_mode", is_flag=True, default=False,
              help="Salida JSON con sobre {ok, data|error, meta}. Obligatoria para agentes.")
@click.option("--transport", type=click.Choice(["auto", "stdio", "daemon", "mock"]), default="auto",
              show_default=True, help="auto: daemon si está vivo, si no stdio.")
@click.option("--server", default="inspect", show_default=True,
              help="Servidor MCP del workspace: inspect|create o tia-inspect|tia-create.")
@click.option("--server-cmd", default=None, help="Ejecutable del servidor MCP (override de servers.json).")
@click.option("--server-arg", "server_args", multiple=True, help="Argumento extra para el servidor (repetible).")
@click.option("--timeout", type=float, default=300.0, show_default=True,
              help="Segundos por llamada. Openness puede tardar minutos.")
@click.option("--project", default=None, help="Proyecto objetivo (nombre o ruta). Obligatorio en escrituras.")
@click.pass_context
def cli(ctx: click.Context, json_mode: bool, transport: str, server: str, server_cmd: str | None,
        server_args: tuple[str, ...], timeout: float, project: str | None) -> None:
    """Controla TIA Portal desde la línea de comandos, con compuertas del workspace."""
    ctx.obj = Cli(
        json_mode=json_mode or os.environ.get("TIA_CLI_JSON") == "1",
        transport=transport,
        server=server,
        server_cmd=server_cmd,
        server_args=list(server_args),
        timeout=timeout,
        project=project,
    )
    _CURRENT.update(command="", started=0.0, ctx=None)
    # Si no hay subcomando se entra en REPL. Antes, validar que el servidor
    # existe (cuando el transporte lo requiera) para no arrancar un REPL
    # inutilizable con exit code silencioso 0.
    if ctx.invoked_subcommand is None and transport in ("stdio", "auto"):
        try:
            resolve_server(server if not server_cmd else server)
        except TransportError:
            if transport == "stdio" or not daemon_mod.status().get("running"):
                raise
    if ctx.invoked_subcommand is None:
        ctx.invoke(repl)


def _tree_lines(node: dict, depth: int, max_depth: int) -> list[str]:
    pad = "  " * depth
    kind = f" [{node['type']}]" if node.get("type") else ""
    lines = [f"{pad}{node.get('name', '?')}{kind}   {node.get('path', '')}"]
    if depth < max_depth:
        for child in node.get("children") or []:
            lines.extend(_tree_lines(child, depth + 1, max_depth))
    return lines


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------

@cli.command()
@click.pass_obj
def doctor(ctx: Cli) -> None:
    """Comprueba entorno, servidor MCP y sesión antes de tocar nada."""
    started = begin(ctx)
    checks: dict[str, dict] = {}
    command, args = ("", [])
    if ctx.transport == "stdio" and not ctx.server_cmd:
        try:
            command, args = resolve_server(ctx.server)
            exists = Path(command).is_file()
            checks["serverBinary"] = {
                "ok": exists,
                "detail": command,
                "hint": None if exists else "Compila el servidor: 30-tools/mcp/<server>/build.ps1",
            }
        except TiaCliError as exc:
            checks["serverBinary"] = {"ok": False, "detail": exc.message, "hint": exc.hint}
    else:
        checks["serverBinary"] = {"ok": True, "detail": ctx.server_cmd or ctx.transport, "hint": None}
    checks["python"] = {"ok": sys.version_info >= (3, 10), "detail": sys.version.split()[0], "hint": None}
    try:
        state = session.state_dir()
        checks["stateDir"] = {"ok": True, "detail": str(state), "hint": None}
    except OSError as exc:
        checks["stateDir"] = {"ok": False, "detail": str(exc), "hint": None}
    checks["daemon"] = {"ok": True, "detail": daemon_mod.status().get("running"), "hint": None}

    openness: dict = {}
    try:
        openness = ctx.backend().call_tool("Doctor", {})
        checks["openness"] = {"ok": True, "detail": openness, "hint": None}
    except TiaCliError as exc:
        checks["openness"] = {"ok": False, "detail": exc.message, "hint": exc.hint or exc.code}

    ok = all(item["ok"] for item in checks.values())
    human = [f"{'✓' if item['ok'] else '✗'} {name}: {item['detail']}" for name, item in checks.items()]
    human.append(f"→ {'entorno listo' if ok else 'entorno NO listo: resuelve lo marcado antes de continuar'}")
    emit(ctx, "doctor", {"ok": ok, "checks": checks, "openness": openness}, started=started, human=human)
    if not ok:
        raise SystemExit(EXIT_ERROR)


@cli.command()
@click.option("--depth", type=int, default=6, show_default=True, help="Profundidad máxima del árbol.")
@click.pass_obj
def tree(ctx: Cli, depth: int) -> None:
    """Árbol real de objetos de ingeniería (la única fuente legítima de rutas)."""
    started = begin(ctx)
    result = ctx.backend().call_tool("GetProjectTree", {})
    root = result.get("tree") or {}
    emit(ctx, "tree", {"project": result.get("project") or root.get("name"), "tree": root},
         started=started, human=_tree_lines(root, 0, depth))


@cli.command()
@click.option("--plc", default="PLC_1", show_default=True, help="Nombre del PLC.")
@click.pass_obj
def blocks(ctx: Cli, plc: str) -> None:
    """Lista bloques con su ruta Openness y su marca Failsafe."""
    started = begin(ctx)
    software = ensure_software(ctx, plc=plc)
    result = ctx.backend().call_tool("GetBlocks", {"softwarePath": software})
    rows = result.get("blocks") or []
    human = [f"{b.get('type', '?'):<3} {b.get('name', ''):<28} {b.get('path', '')}"
             f"{'  [F]' if b.get('isFailsafe') else ''}" for b in rows]
    emit(ctx, "blocks", {"plc": plc, "count": len(rows), "blocks": rows}, started=started,
         human=human or ["(sin bloques)"])


@cli.command()
@click.option("--plc", default="PLC_1", show_default=True, help="Nombre del PLC.")
@click.pass_obj
def tags(ctx: Cli, plc: str) -> None:
    """Lista tags con dirección, tipo y marca Safety."""
    started = begin(ctx)
    software = ensure_software(ctx, plc=plc)
    result = ctx.backend().call_tool("GetTags", {"softwarePath": software})
    rows = result.get("tags") or []
    human = [f"{t.get('name', ''):<24} {t.get('dataType', ''):<8} {t.get('address', ''):<8}"
             f"{'  [F]' if t.get('isSafety') else ''}" for t in rows]
    emit(ctx, "tags", {"plc": plc, "count": len(rows), "tags": rows}, started=started,
         human=human or ["(sin tags)"])


@cli.group()
def block() -> None:
    """Operaciones sobre un bloque concreto."""


@block.command("read")
@click.option("--path", "block_path", required=True, help="Ruta exacta de `tia tree`.")
@click.pass_obj
def block_read(ctx: Cli, block_path: str) -> None:
    """Lee la fuente de un bloque (nunca escribir sin haber leído)."""
    started = begin(ctx)
    software = ensure_software(ctx)
    result = ctx.backend().call_tool("GetBlockSource",
                                     {"softwarePath": software, "blockPath": block_path})
    text = result.get("text", "")
    fmt = result.get("format", "?")
    truncated = bool(result.get("truncated", False))
    emit(ctx, "block read", {
        "path": block_path,
        "format": fmt,
        "truncated": truncated,
        "totalChars": result.get("totalChars"),
        "source": text,
    }, started=started,
         human=[f"// {block_path}  [{fmt}{' (truncado)' if truncated else ''}]", text])


# ---------------------------------------------------------------------------
# Escritura (con compuertas)
# ---------------------------------------------------------------------------

@cli.command()
@click.option("--plc", default="PLC_1", show_default=True, help="Nombre del PLC.")
@click.pass_obj
def compile(ctx: Cli, plc: str) -> None:
    """Compila el software y registra el resultado para la compuerta de `save`."""
    started = begin(ctx)
    software = ensure_software(ctx, plc=plc)
    result = ctx.backend().call_tool("CompileSoftware", {"softwarePath": software})
    errors, warnings = validate_compile_result(result, software)
    session.set_last_compile(errors, warnings, plc=plc)
    session.record("compile", status="ok" if errors == 0 else "errors",
                   project=ctx.project, detail={"errors": errors, "warnings": warnings})
    human = [f"{plc}: {errors} errores, {warnings} avisos",
             "→ guardar permitido" if errors == 0 and warnings == 0 else "→ NO guardes: limpia primero"]
    emit(ctx, "compile", {"plc": plc, "errors": errors, "warnings": warnings,
                          "saveAllowed": errors == 0 and warnings == 0,
                          "messages": result.get("messages") or []}, started=started, human=human)
    if errors or warnings:
        raise SystemExit(EXIT_ERROR)


@cli.command()
@click.option("--apply", is_flag=True, help="Confirma el guardado. Sin esto sólo se previsualiza.")
@click.pass_obj
def save(ctx: Cli, apply: bool) -> None:
    """Guarda el proyecto. Exige compilación 0/0 previa en esta sesión."""
    started = begin(ctx)
    last = session.load_state().get("lastCompile")
    if not last:
        return_code = fail(ctx, "save",
                           GateBlocked("No hay compilación registrada en esta sesión.",
                                       hint="Ejecuta `tia compile` y consigue 0 errores y 0 avisos."),
                           started=started)
        raise SystemExit(return_code)
    if last.get("errors") or last.get("warnings"):
        return_code = fail(ctx, "save",
                           GateBlocked(
                               f"La última compilación fue {last.get('errors')}/0 errores y "
                               f"{last.get('warnings')} avisos.",
                               hint="Arregla los avisos y recompila: la compuerta exige 0/0.",
                               details={"lastCompile": last}),
                           started=started)
        raise SystemExit(return_code)
    if not apply:
        emit(ctx, "save", {"applied": False, "wouldSave": True, "lastCompile": last}, started=started,
             human=["(preview) se guardaría el proyecto; añade --apply para ejecutarlo"])
        raise SystemExit(EXIT_GATE)
    result = ctx.backend().call_tool("SaveProject", {})
    session.record("save", status="ok", project=ctx.project)
    emit(ctx, "save", {**result, "applied": True}, started=started,
         human=[f"guardado: {result.get('project', ctx.project or 'proyecto')}"])


@cli.command()
@click.option("--project-path", "project_path", required=True, help="Ruta del .ap20 a copiar.")
@click.option("--out", "out_dir", default=None, help="Carpeta destino de la copia.")
@click.pass_obj
def backup(ctx: Cli, project_path: str, out_dir: str | None) -> None:
    """Copia de seguridad del .ap20 con sha256 (el 'undo' real de este workspace)."""
    started = begin(ctx)
    try:
        result = session.make_backup(project_path, out_dir)
    except (OSError, ValueError) as exc:
        raise SystemExit(fail(ctx, "backup", TiaCliError(str(exc)), started=started))
    session.record("backup", status="ok", detail={"backup": result["backup"]})
    emit(ctx, "backup", result, started=started,
         human=[f"backup: {result['backup']}", f"sha256: {result['sha256']}"])


@cli.command()
@click.option("--name", required=True, help="Nombre del proyecto abierto en TIA.")
@click.pass_obj
def attach(ctx: Cli, name: str) -> None:
    """Se adjunta a la instancia de TIA que el ingeniero tiene abierta."""
    started = begin(ctx)
    if not ctx.project:
        ctx.project = name
    result = ctx.backend().call_tool("AttachToOpenProject", {"projectName": name})
    session.record("attach", status="ok", project=name)
    emit(ctx, "attach", result, started=started,
         human=[f"adjunto a {result.get('project', name)} ({result.get('mode', '?')})"])


@cli.command()
@click.option("--target", required=True, help="PLC destino. PLCSIM es libre; hardware NO.")
@click.option("--plc", default="PLC_1", show_default=True, help="PLC de origen.")
@click.option("--apply", is_flag=True, help="Confirma la descarga.")
@click.option("--confirm-hardware", is_flag=True,
              help="Segunda llave: obligatoria si el destino no es PLCSIM.")
@click.pass_obj
def download(ctx: Cli, target: str, plc: str, apply: bool, confirm_hardware: bool) -> None:
    """Descarga a CPU. Bloqueada en esta versión; se conserva para diagnóstico."""
    started = begin(ctx)
    state = session.load_state()
    # B3: descargas bloqueadas por defecto. Ningún flag las autoriza.
    gates.enforce(tool="DownloadToPlc", level="danger", apply=apply,
                  confirm_online=False, confirm_hardware=confirm_hardware,
                  target=target, backup=state.get("backup"), online=None,
                  project=ctx.project)
    # Si llegamos aquí, la compuerta no bloqueó (no debería ocurrir en esta versión).
    software = ensure_software(ctx, plc=plc)
    result = ctx.backend().call_tool(
        "DownloadToPlc",
        {"softwarePath": software, "targetIpAddress": None if "plcsim" in target.lower() else target,
         "consistentBlocksOnly": True},
    )
    session.record("download", status="ok", project=ctx.project, detail={"target": target})
    emit(ctx, "download", {**result, "applied": True}, started=started,
         human=[f"descargado {plc} → {result.get('target', target)}"])


# ---------------------------------------------------------------------------
# Introspección
# ---------------------------------------------------------------------------

@cli.group()
def tools() -> None:
    """Descubre el roster real del servidor conectado."""


@tools.command("list")
@click.pass_obj
def tools_list(ctx: Cli) -> None:
    """Herramientas disponibles ahora mismo (no las que crees que existen)."""
    started = begin(ctx)
    roster = ctx.backend().list_tools()
    human = [f"{t.get('name', ''):<32} {(t.get('description') or '')[:80]}" for t in roster]
    emit(ctx, "tools list", {"count": len(roster), "tools": roster}, started=started,
         human=human or ["(roster vacío)"])


@tools.command("schema")
@click.argument("name")
@click.pass_obj
def tools_schema(ctx: Cli, name: str) -> None:
    """Esquema de entrada de una herramienta concreta."""
    started = begin(ctx)
    roster = ctx.backend().list_tools()
    match = next((t for t in roster if t.get("name") == name), None)
    if match is None:
        raise SystemExit(fail(ctx, "tools schema", ToolError(
            f"'{name}' no está en el roster.",
            hint="Ejecuta `tia tools list`."), started=started))
    emit(ctx, "tools schema", match, started=started,
         human=[name, json.dumps(match.get("inputSchema"), ensure_ascii=False, indent=2)])


@cli.command("call")
@click.argument("tool")
@click.option("--args", "args_json", default="{}", show_default=True, help="Argumentos JSON de la herramienta.")
@click.option("--apply", is_flag=True, help="Obligatorio para herramientas que mutan el proyecto.")
@click.pass_obj
def call_tool(ctx: Cli, tool: str, args_json: str, apply: bool) -> None:
    """Llama cualquier herramienta del roster (válvula de escape tipada)."""
    started = begin(ctx)
    try:
        arguments = json.loads(args_json or "{}")
    except json.JSONDecodeError as exc:
        raise SystemExit(fail(ctx, "call", ToolError(f"--args no es JSON válido: {exc}"), started=started))
    if not isinstance(arguments, dict):
        raise SystemExit(fail(ctx, "call", ToolError("--args debe ser un objeto JSON."), started=started))
    # B1: punto único de autorización. La clasificación procede del registro,
    # no del nombre de la herramienta ni de los argumentos del agente.
    reg = registry.load()
    declared = registry.tool_level(reg, tool)
    level = gates.classify_tool(tool, declared, reg)
    state = session.load_state()
    if "softwarePath" in arguments:
        binding_mod.validate_software_argument(ctx.backend(), arguments["softwarePath"], project=ctx.project)
    online = probe_online(ctx, arguments.get("softwarePath")) if level == "write" else None
    gates.enforce(tool=tool, level=level, apply=apply,
                  confirm_online=False, confirm_hardware=False,
                  target=arguments.get("target"),
                  backup=state.get("backup"), online=online,
                  project=ctx.project)
    result = ctx.backend().call_tool(tool, arguments)
    session.record(f"call {tool}", status="ok", project=ctx.project)
    mutating = level != "read"
    emit(ctx, "call", {"tool": tool, "arguments": arguments, "mutating": mutating, "result": result},
         started=started, human=[json.dumps(result, ensure_ascii=False, indent=2)])


@cli.group()
def session_cmd() -> None:
    """Estado local del CLI (qué proyecto, qué compiló, qué se ejecutó)."""


@session_cmd.command("show")
@click.pass_obj
def session_show(ctx: Cli) -> None:
    """Muestra el estado persistido entre invocaciones."""
    started = begin(ctx)
    state = session.load_state()
    emit(ctx, "session show", state, started=started,
         human=[json.dumps(state, ensure_ascii=False, indent=2)])


@session_cmd.command("reset")
@click.pass_obj
def session_reset(ctx: Cli) -> None:
    """Borra el estado local (no toca TIA ni el proyecto)."""
    started = begin(ctx)
    session.save_state({"schemaVersion": session.SCHEMA_VERSION, "project": None,
                        "attached": None, "lastCompile": None, "history": []})
    emit(ctx, "session reset", {"reset": True}, started=started, human=["estado local borrado"])


cli.add_command(session_cmd, "session")


@cli.command("skill")
@click.option("--print", "print_body", is_flag=True, help="Imprime el SKILL.md completo.")
@click.pass_obj
def skill(ctx: Cli, print_body: bool) -> None:
    """Ruta del SKILL.md que debe leer el agente antes de usar el CLI."""
    started = begin(ctx)
    path = Path(__file__).resolve().parent / "skills" / "SKILL.md"
    body = path.read_text(encoding="utf-8") if path.is_file() else ""
    emit(ctx, "skill", {"path": str(path), "exists": path.is_file()}, started=started,
         human=[str(path), ""] + ([body] if print_body else []))


# ---------------------------------------------------------------------------
# Binding, capacidades y comandos por dominio
# ---------------------------------------------------------------------------

@cli.command()
@click.option("--software", default=None, help="softwarePath explícito (p.ej. 'PC-System_1/Software PLC_1').")
@click.option("--plc", default=None, help="Nombre del PLC para desambiguar.")
@click.option("--kind", type=click.Choice(["plc", "hmi"]), default="plc", show_default=True,
              help="Tipo de software a fijar.")
@click.pass_obj
def bind(ctx: Cli, software: str | None, plc: str | None, kind: str) -> None:
    """Fija el software (PLC o HMI) sobre el que trabajará el resto de comandos."""
    started = begin(ctx)
    resolved = binding_mod.resolve(ctx.backend(), plc=plc, explicit=software, kind=kind, project=ctx.project)
    session.set_binding(resolved, kind)
    emit(ctx, "bind", resolved, started=started,
         human=[f"{resolved['kind']}: {resolved['softwarePath']} ({resolved['source']})"])


@cli.command()
@click.option("--domain", default=None, help="Filtra por dominio (block, tag, hmi…).")
@click.option("--check", is_flag=True, help="Compara el registro con el roster vivo; exit 1 si falta un verbo verificado.")
@click.option("--offline", is_flag=True, help="No conecta: informa sólo de lo declarado.")
@click.pass_obj
def capabilities(ctx: Cli, domain: str | None, check: bool, offline: bool) -> None:
    """Qué puede hacer el CLI aquí y ahora, y con qué herramienta."""
    started = begin(ctx)
    roster = None if offline else _roster(ctx)
    report = registry.coverage(registry.load(), roster)
    rows = [r for r in report["rows"] if not domain or r["domain"] == domain]
    human = []
    for row in rows:
        mark = "?" if row["available"] is None else ("✓" if row["available"] else "✗")
        tool = row["tool"] or ",".join(row["tools"])
        flag = "" if row["verified"] else "  (sin verificar en vivo)"
        human.append(f"{mark} {row['verb']:<24} {row['level']:<6} → {tool}{flag}")
    human.append(f"→ {len(rows)} verbos; {report['available'] if report['available'] is not None else '?'} disponibles")
    emit(ctx, "capabilities", {**report, "rows": rows, "checked": check and not offline}, started=started, human=human)
    if check and not offline and report["verifiedMissing"]:
        raise SystemExit(EXIT_ERROR)


def _common_params() -> list:
    """Opciones uniformes de todo verbo de dominio (objetos, no decoradores).

    `click.Command(callback=...)` no lee los `@click.option` del callback, así que se
    declaran explícitamente. La uniformidad es deliberada: un agente aprende estos flags
    una vez y los usa en los ~60 verbos.
    """
    return [
        click.Option(["--apply"], is_flag=True,
                     help="Ejecuta el cambio; sin esto sólo se previsualiza."),
        click.Option(["--confirm-online"], is_flag=True,
                     help="Autoriza actuar sobre la CPU."),
        click.Option(["--confirm-hardware"], is_flag=True,
                     help="Autoriza hardware físico."),
        click.Option(["--target"], default=None, help="Target de descarga (PLCSIM o IP)."),
        click.Option(["--path", "path_value"], default=None, help="Ruta u objeto del verbo."),
        click.Option(["--out", "out_value"], default=None, help="Carpeta de exportación."),
        click.Option(["--plc"], default=None, help="PLC para resolver softwarePath."),
        click.Option(["--ip"], default=None, help="IP de la CPU."),
        click.Option(["--software"], default=None, help="softwarePath explícito."),
        click.Option(["--args", "args_json"], default="{}", show_default=True,
                     help="Argumentos JSON extra."),
    ]


def _verb_context(ctx: Cli, kwargs: dict, software: str | None) -> dict:
    path = kwargs.get("path_value")
    out = kwargs.get("out_value")
    return {
        "softwarePath": software,
        "plc": kwargs.get("plc"),
        "ip": kwargs.get("ip"),
        "project": ctx.project,
        "projectName": ctx.project,
        "path": path,
        "projectPath": path,
        "importPath": path,
        "blockPath": path,
        "typePath": path,
        "objectPath": path,
        "devicePath": path,
        "deviceItemPath": path,
        "anchorDeviceItemPath": path,
        "tagName": path,
        "tag": path,
        "tableName": path,
        "toName": path,
        "libraryPath": path,
        "name": path,
        "screenName": path,
        "watchTableName": path,
        "tagTableName": path,
        "pattern": path,
        "groupPath": path,
        "folderPath": path,
        "slot": path,
        "out": out,
        "exportPath": out,
    }


def _verb_command(verb: Verb) -> click.Command:
    """Construye el comando Click de un verbo del registro (sin escribirlo a mano)."""

    def callback(ctx: Cli, **kwargs):
        started = begin(ctx)
        state = session.load_state()
        try:
            extra = json.loads(kwargs.get("args_json") or "{}")
        except json.JSONDecodeError as exc:
            raise SystemExit(fail(ctx, verb.key, ToolError(f"--args no es JSON válido: {exc}"),
                                  started=started))
        if not isinstance(extra, dict):
            raise SystemExit(fail(ctx, verb.key, ToolError("--args debe ser un objeto JSON."),
                                  started=started))
        needs_software = any(
            isinstance(value, str) and "{softwarePath}" in value for value in verb.args.values()
        )
        software = ensure_software(ctx, plc=kwargs.get("plc"), explicit=kwargs.get("software"),
                                   kind=verb.software_kind) if needs_software else None
        arguments = registry.build_arguments(verb, _verb_context(ctx, kwargs, software), extra)
        if "softwarePath" in arguments:
            binding_mod.resolve(ctx.backend(), explicit=arguments["softwarePath"],
                                kind=verb.software_kind, project=ctx.project)
        tool = registry.resolve_tool(verb, _roster(ctx))
        if tool is None:
            raise SystemExit(fail(ctx, verb.key, ToolError(
                f"Ninguna de {list(verb.tools)} está en el roster conectado.",
                hint="Ejecuta `tia capabilities --check --json` para ver la deriva."),
                started=started))
        if verb.level != "read" and not kwargs.get("apply"):
            emit(ctx, verb.key, {"applied": False,
                                 "preview": {"tool": tool, "arguments": arguments}},
                 started=started,
                 human=[f"(preview) {tool} {json.dumps(arguments, ensure_ascii=False)}",
                        "añade --apply para ejecutarlo"])
            raise SystemExit(EXIT_GATE)
        online = probe_online(ctx, software) if verb.level == "write" else None
        gates.enforce(tool=tool, level=verb.level, apply=bool(kwargs.get("apply")),
                      confirm_online=bool(kwargs.get("confirm_online")),
                      confirm_hardware=bool(kwargs.get("confirm_hardware")),
                      target=kwargs.get("target"), backup=state.get("backup"),
                      online=online, project=ctx.project)
        result = ctx.backend().call_tool(tool, arguments)
        session.record(verb.key, status="ok", project=ctx.project)
        if verb.level == "write":
            session.clear_last_compile()
        emit(ctx, verb.key,
             {"verb": verb.key, "level": verb.level, "tool": tool,
              "arguments": arguments, "result": result},
             started=started, human=[json.dumps(result, ensure_ascii=False, indent=2)])

    return click.Command(
        verb.name,
        callback=click.pass_obj(callback),
        params=_common_params(),
        help=f"[{verb.level}] {verb.domain} {verb.name} → {', '.join(verb.tools)}",
    )


def _register_domains(reg: dict) -> None:
    for domain_key, spec in (reg.get("domains") or {}).items():
        group_name = spec.get("cli", domain_key)
        existing = cli.commands.get(group_name)
        if isinstance(existing, click.Group):
            group = existing
        else:
            group = click.Group(name=group_name, help=spec.get("title") or group_name)
            cli.add_command(group)
        for verb_name in (spec.get("verbs") or {}):
            verb = registry.find_verb(reg, domain_key, verb_name)
            if verb is None or verb_name in group.commands:
                continue
            group.add_command(_verb_command(verb))


# ---------------------------------------------------------------------------
# apply / verify / export
# ---------------------------------------------------------------------------

def _load_proposal(path: str) -> dict:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ToolError(f"No se pudo leer la propuesta: {exc}") from exc
    if payload.get("schemaVersion") != 1:
        raise ToolError("La propuesta debe declarar schemaVersion: 1.")
    operations = payload.get("operations")
    if not isinstance(operations, list) or not operations:
        raise ToolError("La propuesta no tiene 'operations'.")
    for index, op in enumerate(operations):
        if not isinstance(op, dict) or not op.get("tool"):
            raise ToolError(f"La operación {index} no declara 'tool'.")
        if op.get("level", "write") not in {"read", "write", "online", "danger"}:
            raise ToolError(f"La operación {index} tiene un level inválido.")
    return payload


@cli.command("apply")
@click.argument("proposal", type=click.Path(exists=True, dir_okay=False))
@click.option("--apply", is_flag=True, help="Ejecuta la propuesta; sin esto sólo se previsualiza.")
@click.option("--confirm-online", is_flag=True)
@click.option("--confirm-hardware", is_flag=True)
@click.option("--plc", default=None)
@click.option("--software", default=None)
@click.pass_obj
def apply_proposal(ctx: Cli, proposal: str, apply: bool, confirm_online: bool,
                   confirm_hardware: bool, plc: str | None, software: str | None) -> None:
    """Ejecuta una propuesta versionada: fail-stop, compuertas y evidencia."""
    started = begin(ctx)
    state = session.load_state()
    try:
        payload = _load_proposal(proposal)
    except TiaCliError as exc:
        raise SystemExit(fail(ctx, "apply", exc, started=started))
    operations = payload["operations"]
    roster = _roster(ctx)
    plan = [
        {"id": op.get("id") or f"op{index + 1}", "tool": op["tool"],
         "level": op.get("level", "write"), "available": op["tool"] in roster}
        for index, op in enumerate(operations)
    ]
    if not apply:
        emit(ctx, "apply", {"applied": False, "proposal": str(Path(proposal).resolve()),
                             "operations": plan}, started=started,
             human=[f"(preview) {len(plan)} operaciones; añade --apply para ejecutarlas"]
                   + [f"  {p['id']}: {p['tool']} [{p['level']}]" for p in plan])
        raise SystemExit(EXIT_GATE)

    missing = [p for p in plan if not p["available"]]
    if missing:
        raise SystemExit(fail(ctx, "apply", ToolError(
            "La propuesta usa herramientas que no están en el roster conectado.",
            hint="Ejecuta `tia capabilities --check` y ajusta la propuesta.",
            details={"missing": missing}), started=started))

    results = []
    hashes: dict[str, str] = {}
    evidence_dir = session.state_dir() / "evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    evidence_path = evidence_dir / f"{time.strftime('%Y%m%d-%H%M%S')}-apply.json"
    stopped_at = None
    status = "ok"
    try:
        for op, planned in zip(operations, plan):
            op_started = time.monotonic()
            declared_level = op.get("level", "write")
            # B2: la clasificación real procede de la política, no del JSON.
            # Si el JSON contradice, se rechaza.
            _reg_path = Path(__file__).resolve().parent / "capabilities.json"
            reg = json.loads(_reg_path.read_text(encoding="utf-8"))
            real_level = gates.classify_tool(op["tool"], declared_level, reg)
            if real_level != declared_level:
                raise SystemExit(fail(ctx, "apply", GateBlocked(
                    f"La operación {planned['id']} declara nivel '{declared_level}' pero "
                    f"la política asigna '{real_level}'.",
                    hint="No se puede autodeclarar un nivel de seguridad menor al real.",
                    details={"tool": op["tool"], "declared": declared_level, "real": real_level}),
                    started=started))
            level = real_level
            arguments = dict(op.get("args") or {})
            if any(isinstance(v, str) and "{softwarePath}" in v for v in arguments.values()):
                arguments = {k: (ensure_software(ctx, plc=plc, explicit=software)
                                 if v == "{softwarePath}" else v) for k, v in arguments.items()}
            if "softwarePath" in arguments:
                binding_mod.validate_software_argument(ctx.backend(), arguments["softwarePath"], project=ctx.project)
            gates.enforce(tool=op["tool"], level=level, apply=True,
                          confirm_online=confirm_online,
                          confirm_hardware=confirm_hardware, target=op.get("target"),
                          backup=state.get("backup"),
                          online=probe_online(ctx, arguments.get("softwarePath")) if level == "write" else None,
                          project=ctx.project)
            result = ctx.backend().call_tool(op["tool"], arguments)
            if level == "write":
                session.clear_last_compile()
            entry = {"id": planned["id"], "tool": op["tool"], "level": level,
                     "status": "ok", "durationMs": int((time.monotonic() - op_started) * 1000),
                     "result": result}
            expect = op.get("expect") or {}
            if expect.get("path"):
                readback = ctx.backend().call_tool("GetBlockSource", {
                    "softwarePath": arguments.get("softwarePath") or ensure_software(ctx, plc=plc, explicit=software),
                    "blockPath": expect["path"]})
                text = readback.get("text", "")
                digest = _sha256_bytes(text.encode("utf-8"))
                hashes[expect["path"]] = digest
                if expect.get("contains") and expect["contains"] not in text:
                    entry.update({"status": "verification_failed", "sha256": digest})
                    results.append(entry)
                    status, stopped_at = "verification_failed", planned["id"]
                    break
                entry.update({"verification": "ok", "sha256": digest})
            results.append(entry)
    except GateBlocked as exc:
        raise SystemExit(fail(ctx, "apply", exc, started=started))
    except TiaCliError as exc:
        status, stopped_at = "failed", planned["id"]
        results.append({"id": planned["id"], "tool": op["tool"], "status": "failed",
                        "error": exc.to_dict()})

    evidence = {
        "schemaVersion": 1,
        "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "proposal": str(Path(proposal).resolve()),
        "proposalSha256": _sha256_bytes(Path(proposal).read_bytes()),
        "project": ctx.project,
        "status": status,
        "stoppedAt": stopped_at,
        "operations": results,
        "backup": state.get("backup"),
    }
    evidence_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    session.set_last_apply({"at": evidence["at"], "evidence": str(evidence_path),
                            "status": status, "hashes": hashes})
    session.record("apply", status=status, project=ctx.project, detail={"evidence": str(evidence_path)})
    human = [f"{r['status']:<20} {r['id']}: {r['tool']}" for r in results]
    human.append(f"evidencia: {evidence_path}")
    emit(ctx, "apply", {"applied": status == "ok", "status": status, "proposal": evidence["proposal"],
                         "operations": results, "evidence": str(evidence_path),
                         "backup": state.get("backup")}, started=started, human=human)
    if status != "ok":
        raise SystemExit(EXIT_ERROR)


@cli.command()
@click.option("--path", "block_path", required=True, help="Ruta del bloque a verificar.")
@click.option("--expect-hash", default=None, help="sha256 esperado del texto leído.")
@click.option("--contains", default=None, help="Subcadena que debe aparecer en la fuente.")
@click.option("--plc", default=None)
@click.option("--software", default=None)
@click.pass_obj
def verify(ctx: Cli, block_path: str, expect_hash: str | None, contains: str | None,
           plc: str | None, software: str | None) -> None:
    """Relee el objeto y comprueba que el cambio está (readback, no fe)."""
    started = begin(ctx)
    software_path = ensure_software(ctx, plc=plc, explicit=software)
    result = ctx.backend().call_tool("GetBlockSource",
                                     {"softwarePath": software_path, "blockPath": block_path})
    text = result.get("text", "")
    fmt = result.get("format", "?")
    truncated = bool(result.get("truncated", False))
    digest = _sha256_bytes(text.encode("utf-8"))
    recorded = ((session.load_state().get("lastApply") or {}).get("hashes") or {}).get(block_path)
    checks = {
        "format_is_document": (fmt == "document"),
        "not_truncated": (not truncated),
        "contains": (contains in text) if contains else None,
        "expectHash": (digest == expect_hash) if expect_hash else None,
        "matchesLastApply": (digest == recorded) if recorded else None,
    }
    ok = all(value for value in checks.values() if value is not None)
    emit(ctx, "verify", {"path": block_path, "format": fmt, "truncated": truncated,
                         "sha256": digest, "recorded": recorded,
                         "checks": checks, "ok": ok}, started=started,
         human=[f"{'✓' if ok else '✗'} {block_path} [{fmt}{' (truncado)' if truncated else ''}]",
                f"sha256: {digest}"])
    if not ok:
        raise SystemExit(EXIT_ERROR)


def _manifest(root: Path) -> dict:
    files = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.name == "export-manifest.json":
            continue
        data = path.read_bytes()
        files[path.relative_to(root).as_posix()] = {"sha256": _sha256_bytes(data), "bytes": len(data)}
    return {"schemaVersion": 1, "files": files,
            "at": time.strftime("%Y-%m-%dT%H:%M:%S")}


def _export_tree(ctx: Cli, software: str, target: Path) -> dict:
    backend = ctx.backend()
    target.mkdir(parents=True, exist_ok=True)
    backend.call_tool("ExportBlocks", {"softwarePath": software,
                                       "exportPath": str(target / "blocks")})
    backend.call_tool("ExportTypes", {"softwarePath": software,
                                      "exportPath": str(target / "types")})
    tables = backend.call_tool("GetPlcTagTables", {"softwarePath": software}).get("tagTables") or []
    for table in tables:
        backend.call_tool("ExportPlcTagTable", {
            "softwarePath": software, "tagTableName": table.get("name"),
            "exportPath": str(target / "tags")})
    return _manifest(target)


@cli.command("export")
@click.option("--out", required=True, help="Carpeta destino del export textual (p.ej. src).")
@click.option("--check", is_flag=True, help="No escribe: compara el proyecto con el export y detecta deriva.")
@click.option("--plc", default=None)
@click.option("--software", default=None)
@click.pass_obj
def export_cmd(ctx: Cli, out: str, check: bool, plc: str | None, software: str | None) -> None:
    """Exporta bloques, tipos y tablas de tags a texto versionable + manifiesto sha256."""
    started = begin(ctx)
    software_path = ensure_software(ctx, plc=plc, explicit=software)
    target = Path(out).expanduser()
    if not check:
        manifest = _export_tree(ctx, software_path, target)
        (target / "export-manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        emit(ctx, "export", {"written": True, "out": str(target),
                             "files": len(manifest["files"]),
                             "manifest": str(target / "export-manifest.json")}, started=started,
             human=[f"export: {len(manifest['files'])} ficheros → {target}"])
        return

    manifest_path = target / "export-manifest.json"
    if not manifest_path.is_file():
        raise SystemExit(fail(ctx, "export", NotFoundError(
            f"No hay manifiesto en {target}.",
            hint="Ejecuta `tia export --out <carpeta>` primero."), started=started))
    previous = json.loads(manifest_path.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="tia-export-") as tmp:
        fresh = _export_tree(ctx, software_path, Path(tmp))
    old_files = previous.get("files") or {}
    new_files = fresh.get("files") or {}
    project_drift = sorted(k for k in new_files if k in old_files and new_files[k]["sha256"] != old_files[k]["sha256"])
    added = sorted(k for k in new_files if k not in old_files)
    removed = sorted(k for k in old_files if k not in new_files)
    local_edits = []
    for rel, meta in old_files.items():
        local = target / rel
        if not local.is_file():
            local_edits.append({"file": rel, "state": "missing"})
        elif _sha256_bytes(local.read_bytes()) != meta["sha256"]:
            local_edits.append({"file": rel, "state": "modified"})
    ok = not (project_drift or added or removed or local_edits)
    emit(ctx, "export", {"checked": True, "ok": ok, "out": str(target),
                         "projectDrift": project_drift, "addedInProject": added,
                         "removedInProject": removed, "localEdits": local_edits},
         started=started,
         human=[f"{'✓ sin deriva' if ok else '✗ deriva detectada'}",
                f"proyecto: {len(project_drift) + len(added) + len(removed)} ficheros",
                f"local: {len(local_edits)} ficheros"])
    if not ok:
        raise SystemExit(EXIT_ERROR)


# ---------------------------------------------------------------------------
# Daemon y REPL
# ---------------------------------------------------------------------------

@cli.group()
def daemon() -> None:
    """Sesión Openness persistente: un attach, muchos comandos."""


@daemon.command("start")
@click.option("--transport", "daemon_transport", type=click.Choice(["stdio", "mock"]), default="stdio",
              show_default=True)
@click.option("--wait", type=float, default=180.0, show_default=True, help="Segundos de espera del attach.")
@click.pass_obj
def daemon_start(ctx: Cli, daemon_transport: str, wait: float) -> None:
    """Arranca el daemon en segundo plano."""
    started = begin(ctx)
    current = daemon_mod.status()
    if current.get("running"):
        emit(ctx, "daemon start", {"started": False, "alreadyRunning": True, **current},
             started=started, human=[f"ya estaba vivo en el puerto {current.get('port')}"])
        return
    command, args = (ctx.server_cmd or "", ctx.server_args)
    if daemon_transport == "stdio" and not command:
        command, args = resolve_server(ctx.server)
    harness = Path(__file__).resolve().parents[2]
    env = os.environ.copy()
    env["PYTHONPATH"] = str(harness) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    log = session.state_dir() / "daemon.log"
    argv = [sys.executable, "-m", "cli_anything.tia.tia_cli", "daemon", "serve",
            "--transport", daemon_transport, "--server-cmd", command]
    for arg in args:
        argv += ["--server-arg", arg]
    flags = 0
    if os.name == "nt":
        flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    with log.open("a", encoding="utf-8") as handle:
        subprocess.Popen(argv, env=env, stdout=handle, stderr=handle, stdin=subprocess.DEVNULL,
                         creationflags=flags, close_fds=True)
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        time.sleep(0.5)
        info = daemon_mod.status()
        if info.get("running"):
            emit(ctx, "daemon start", {"started": True, **info}, started=started,
                 human=[f"daemon vivo en 127.0.0.1:{info.get('port')} (pid {info.get('pid')})"])
            return
    raise SystemExit(fail(ctx, "daemon start", TransportError(
        f"El daemon no respondió en {wait:.0f}s.",
        hint=f"Revisa {log} (attach inicial de Openness incluido)."), started=started))


@daemon.command("serve")
@click.option("--transport", "daemon_transport", type=click.Choice(["stdio", "mock"]), default="stdio")
@click.option("--server-cmd", default=None)
@click.option("--server-arg", "server_args", multiple=True)
def daemon_serve(daemon_transport: str, server_cmd: str | None, server_args: tuple[str, ...]) -> None:
    """(interno) Bucle del daemon en primer plano."""
    code = daemon_mod.serve(daemon_transport, command=server_cmd, args=list(server_args))
    raise SystemExit(code)


@daemon.command("status")
@click.pass_obj
def daemon_status(ctx: Cli) -> None:
    """¿Hay daemon vivo?"""
    started = begin(ctx)
    info = daemon_mod.status()
    emit(ctx, "daemon status", info, started=started,
         human=[f"daemon: {'vivo' if info.get('running') else 'parado'}"
                + (f" en 127.0.0.1:{info.get('port')}" if info.get("port") else "")])


@daemon.command("stop")
@click.pass_obj
def daemon_stop(ctx: Cli) -> None:
    """Para el daemon."""
    started = begin(ctx)
    stopped = daemon_mod.stop()
    emit(ctx, "daemon stop", {"stopped": stopped}, started=started,
         human=["daemon parado" if stopped else "no había daemon"])


@cli.command()
@click.pass_obj
def repl(ctx: Cli) -> None:
    """REPL: mismo CLI, una sola sesión, sin re-attach por comando."""
    click.echo("tia repl — 'help' para comandos, 'exit' para salir")
    while True:
        try:
            line = input("tia> ").strip()
        except (EOFError, KeyboardInterrupt):
            click.echo("")
            return
        if not line:
            continue
        if line in {"exit", "quit", ":q"}:
            return
        try:
            cli.main(args=shlex.split(line), prog_name="tia", standalone_mode=False, obj=ctx)
        except click.exceptions.Exit:
            pass
        except click.ClickException as exc:
            exc.show()
        except TiaCliError as exc:
            click.echo(f"✗ {exc.message}", err=True)


# ---------------------------------------------------------------------------
# change: operaciones de ingeniería SCL (plan, apply, verify, status)
# ---------------------------------------------------------------------------

@cli.group()
def change() -> None:
    """Operaciones de ingeniería SCL sobre bloques TIA Portal.

    Implementa el ciclo verificado contra TIA V20:

        ImportPlcExternalSource -> GenerateBlocksFromExternalSource ->
        DeletePlcExternalSource -> CompileSoftware -> SaveProject ->
        (close/reopen) -> verify persistence

    Cada operación pasa por las compuertas de seguridad del workspace.
    """


@change.command("plan")
@click.option("--project-path", required=True, help="Ruta al .ap20 del proyecto.")
@click.option("--software", default=None, help="softwarePath del PLC (opcional).")
@click.option("--plc", default=None, help="Nombre del PLC para resolver softwarePath.")
@click.option("--block", "block_path", required=True, help="Ruta del bloque objetivo (ej. PLC_1/Program blocks/Main).")
@click.option("--find", "find_text", required=True, help="Texto exacto a buscar (debe aparecer exactamente una vez).")
@click.option("--replace", "replace_text", required=True, help="Texto de reemplazo.")
@click.option("--output", "output_path", default=None, help="Ruta para guardar proposal.json (default: staged).")
@click.option("--objective", default="", help="Justificación del cambio.")
@click.pass_obj
def change_plan(ctx: Cli, project_path: str, software: str | None, plc: str | None,
                block_path: str, find_text: str, replace_text: str,
                output_path: str | None, objective: str) -> None:
    """Genera una propuesta de modificación SCL (solo lectura, no toca TIA)."""
    started = begin(ctx)

    # Resolver softwarePath
    backend = ctx.backend()
    sw = ensure_software(ctx, plc=plc, explicit=software, kind="plc")

    # Crear motor y inspeccionar
    reg_path = Path(__file__).resolve().parent / "capabilities.json"
    reg_data = json.loads(reg_path.read_text(encoding="utf-8"))
    engine = OperationEngine(backend, reg_data)

    ctx_obj = engine.inspect_project(project_path, sw)

    # Seleccionar bloque objetivo y validar seguridad
    identity = engine.select_target_block(block_path)

    # Siempre lee la fuente actual del bloque para contrastar el estado original.
    # Nunca se acepta replace_text como contenido completo sin leer primero el
    # bloque real: eso saltaría la verificación de identidad y permitiría aplicar
    # cambios sobre un bloque cuyo estado se desconoce.
    source = engine.read_block_source(block_path)

    # Solo fuente SCL editable autoriza planificación de modificación.
    # XML SimaticML (fallback de GetBlockSource) o fuente truncada no sirven.
    if not source.is_scl_editable:
        raise SystemExit(fail(ctx, "change plan", ToolError(
            f"El bloque '{block_path}' no tiene fuente SCL editable "
            f"(tipo: {source.source_type.value}, herramienta: {source.tool_used}). "
            "No se puede planificar un cambio sobre una fuente que no sea SCL editable. "
            "Nunca se importa XML SimaticML como archivo .scl.",
            details={"block_path": block_path, "source_type": source.source_type.value,
                     "tool_used": source.tool_used}),
            started=started))

    # Verificar que find_text aparezca exactamente una vez
    occurrences = source.content.count(find_text)
    if occurrences != 1:
        raise SystemExit(fail(ctx, "change plan", ToolError(
            f"El texto a buscar aparece {occurrences} veces en '{block_path}'. "
            "Debe aparecer exactamente una vez.",
            details={"block_path": block_path, "find_text": find_text, "occurrences": occurrences}),
            started=started))

    if find_text == replace_text:
        raise SystemExit(fail(ctx, "change plan", ToolError(
            "El texto de reemplazo es idéntico al original. No hay cambio que aplicar.",
            details={"block_path": block_path}), started=started))

    # Crear propuesta con evidencia de lectura previa
    proposal = EngineeringProposal(
        project_path=project_path,
        project_snapshot=ctx_obj.project_snapshot,
        software_path=sw,
        target_block=block_path,
        changes=(ProposedChange(
            block_path=block_path,
            find_text=find_text,
            replace_text=replace_text,
            expected_before_hash=sha256_text(source.content),
        ),),
        objective=objective,
    )

    # Determinar ruta de salida
    out_dir = Path(output_path) if output_path else session.state_dir() / "proposals"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    proposal_path = out_dir / f"proposal-{stamp}.json"
    proposal.to_json(proposal_path)

    emit(ctx, "change plan", {
        "proposal_path": str(proposal_path),
        "block_path": block_path,
        "block_identity": {
            "name": identity.name,
            "path": identity.path,
            "language": identity.programming_language,
            "type_name": identity.type_name,
            "is_failsafe": identity.is_failsafe,
            "is_know_how_protected": identity.is_know_how_protected,
            "is_consistent": identity.is_consistent,
        },
        "changes": 1,
    }, started=started,
        human=[
            f"Propuesta creada: {proposal_path}",
            f"Bloque: {block_path} ({identity.programming_language})",
            f"Cambio: '{find_text}' → '{replace_text}'",
            f"Objetivo: {objective or '(ninguno)'}",
        ])


@change.command("apply")
@click.argument("proposal", type=click.Path(exists=True, dir_okay=False))
@click.option("--apply", is_flag=True, help="Ejecuta la modificación en TIA Portal.")
@click.option("--software", default=None, help="softwarePath del PLC.")
@click.option("--plc", default=None, help="Nombre del PLC.")
@click.pass_obj
def change_apply(ctx: Cli, proposal: str, software: str | None, plc: str | None,
                 apply: bool) -> None:
    """Aplica una propuesta de modificación SCL al proyecto TIA.

    Ejecuta el ciclo verificado: ImportPlcExternalSource ->
    GenerateBlocksFromExternalSource -> DeletePlcExternalSource ->
    CompileSoftware -> SaveProject -> close/reopen -> verify persistence.

    Sin --apply solo muestra el plan de ejecución (preview).
    """
    started = begin(ctx)

    # Ruta original de la propuesta (separada del objeto deserializado).
    proposal_path = Path(proposal).resolve()

    # Cargar propuesta
    proposal_obj = EngineeringProposal.from_json(str(proposal_path))

    # Crear motor e inspeccionar el proyecto objetivo
    backend = ctx.backend()
    reg_path = Path(__file__).resolve().parent / "capabilities.json"
    reg_data = json.loads(reg_path.read_text(encoding="utf-8"))
    engine = OperationEngine(backend, reg_data)

    ctx_obj = engine.inspect_project(proposal_obj.project_path, software)

    # NO se sustituye el project_snapshot de la propuesta con el valor actual del contexto.
    # Si el snapshot cambió (TIA Portal modificó archivos al abrir el proyecto),
    # apply_proposal rechazará la propuesta por drift no autorizado (fail-closed).

    # Verificar que el bloque objetivo siga siendo válido
    identity = engine.select_target_block(proposal_obj.target_block)

    if not apply:
        # Preview
        emit(ctx, "change apply", {
            "proposal": str(proposal_path),
            "block_path": proposal_obj.target_block,
            "block_identity": {
                "name": identity.name,
                "path": identity.path,
                "language": identity.programming_language,
                "is_failsafe": identity.is_failsafe,
                "is_know_how_protected": identity.is_know_how_protected,
                "is_consistent": identity.is_consistent,
            },
            "changes": len(proposal_obj.changes),
            "applied": False,
        }, started=started,
            human=[
                f"Propuesta: {proposal_path}",
                f"Bloque: {proposal_obj.target_block}",
                f"Cambios: {len(proposal_obj.changes)}",
                f"Para aplicar: --apply",
            ])
        raise SystemExit(EXIT_GATE)

    # Ejecutar
    evidence = engine.apply_proposal(proposal_obj)

    emit(ctx, "change apply", {
        "proposal": str(proposal_path),
        "block_path": proposal_obj.target_block,
        "applied": engine._ctx.applied if engine._ctx else False,
        "compiled_ok": engine._ctx.compiled_ok if engine._ctx else False,
        "saved": engine._ctx.saved if engine._ctx else False,
        "persisted": engine._ctx.persisted if engine._ctx else False,
        "evidence": {
            "errors": evidence.compile_errors,
            "warnings": evidence.compile_warnings,
            "persisted_hash": evidence.persisted_hash,
        },
    }, started=started,
        human=[
            f"Aplicación completada: {proposal_obj.target_block}",
            f"Compilación: {evidence.compile_errors} errores, {evidence.compile_warnings} avisos",
            f"Guardado: {'sí' if evidence.saved else 'no'}",
            f"Persistencia: {'verificada' if evidence.persisted else 'no verificada'}",
        ])


@change.command("verify")
@click.argument("block_path")
@click.option("--software", default=None, help="softwarePath del PLC.")
@click.option("--plc", default=None, help="Nombre del PLC.")
@click.option("--expect-hash", default=None, help="SHA256 esperado del texto del bloque.")
@click.option("--contains", default=None, help="Subcadena que debe aparecer en el bloque.")
@click.pass_obj
def change_verify(ctx: Cli, block_path: str, software: str | None, plc: str | None,
                  expect_hash: str | None, contains: str | None) -> None:
    """Verifica que un cambio SCL persistió en el proyecto TIA.

    Relee el bloque y compara su hash y contenido contra lo esperado.
    """
    started = begin(ctx)

    backend = ctx.backend()
    sw = ensure_software(ctx, plc=plc, explicit=software, kind="plc")

    result = backend.call_tool("GetBlockSource", {
        "softwarePath": sw,
        "blockPath": block_path,
    })
    text = result.get("text", "")
    fmt = result.get("format", "?")
    truncated = bool(result.get("truncated", False))
    digest = sha256_text(text)

    checks = {}
    if expect_hash:
        checks["expectHash"] = digest == expect_hash
    if contains:
        checks["contains"] = contains in text
    checks["format_is_document"] = (fmt == "document")
    checks["not_truncated"] = (not truncated)

    ok = all(checks.values()) if checks else True

    emit(ctx, "change verify", {
        "block_path": block_path,
        "format": fmt,
        "truncated": truncated,
        "sha256": digest,
        "checks": checks,
        "ok": ok,
    }, started=started,
        human=[
            f"{'✓' if ok else '✗'} {block_path} [{fmt}{' (truncado)' if truncated else ''}]",
            f"SHA256: {digest}",
        ] + [f"  {k}: {'sí' if v else 'no'}" for k, v in checks.items()])

    if not ok:
        raise SystemExit(EXIT_ERROR)


@change.command("status")
@click.pass_obj
def change_status(ctx: Cli) -> None:
    """Muestra el estado de la sesión de ingeniería actual."""
    started = begin(ctx)
    state = session.load_state()

    emit(ctx, "change status", state, started=started,
        human=[
            f"Proyecto: {state.get('project') or '(ninguno)'}",
            f"Última compilación: {state.get('lastCompile') or '(ninguna)'}",
            f"Última aplicación: {state.get('lastApply') or '(ninguna)'}",
            f"Backup: {state.get('backup', {}).get('backup') or '(ninguno)'}",
        ])


# Los grupos de dominio se generan del registro, no se escriben a mano.
# Si el registro no se puede leer, el CLI sigue ofreciendo sus comandos núcleo.
try:
    _register_domains(registry.load())
except Exception as _exc:  # noqa: BLE001 - nunca impedir el arranque por el registro
    click.echo(f"aviso: registro de capacidades no cargado ({_exc})", err=True)


# ---------------------------------------------------------------------------
# Punto de entrada
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    try:
        # Con standalone_mode=False, Click *devuelve* el código de salida en vez de
        # lanzarlo: ignorarlo convertía cualquier exit 3/4 en un 0 silencioso.
        result = cli.main(args=argv, prog_name="tia", standalone_mode=False)
        return int(result) if isinstance(result, int) else EXIT_OK
    except SystemExit as exc:  # comandos que ya emitieron su sobre y fijan el código
        return int(exc.code) if isinstance(exc.code, int) else EXIT_ERROR
    except click.exceptions.Exit as exc:
        return int(exc.exit_code)
    except click.exceptions.ClickException as exc:
        exc.show()
        return int(getattr(exc, "exit_code", EXIT_USAGE) or EXIT_USAGE)
    except TiaCliError as exc:
        # Errores del backend que escapan del comando (arranque del servidor, handshake).
        ctx = _CURRENT.get("ctx")
        started = _CURRENT.get("started") or time.monotonic()
        command = _CURRENT.get("command") or ""
        if isinstance(ctx, Cli):
            return fail(ctx, command, exc, started=started)
        if os.environ.get("TIA_CLI_JSON") == "1":
            click.echo(json.dumps({"ok": False, "error": exc.to_dict()}, ensure_ascii=False, indent=2))
        else:
            click.echo(f"✗ {exc.message}", err=True)
            if exc.hint:
                click.echo(f"  → {exc.hint}", err=True)
        return exc.exit_code


if __name__ == "__main__":
    sys.exit(main())
