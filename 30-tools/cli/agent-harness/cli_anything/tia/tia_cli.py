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
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import click

from .core import session
from .core.errors import GateBlocked, TiaCliError, ToolError, TransportError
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


def resolve_server(name: str) -> tuple[str, list[str]]:
    """Resuelve ejecutable y argumentos desde ``servers.json`` (fuente de verdad del repo)."""
    manifest = server_manifest().get("servers", {})
    entry = manifest.get(name)
    if not entry:
        raise TransportError(
            f"El servidor '{name}' no está en 30-tools/mcp/servers.json.",
            hint="Usa --server inspect|create o pasa --server-cmd.",
        )
    command = repo_root() / entry["commandRelative"]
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


@click.group(cls=TiaGroup, invoke_without_command=True,
             context_settings={"help_option_names": ["-h", "--help"]})
@click.option("--json", "json_mode", is_flag=True, default=False,
              help="Salida JSON con sobre {ok, data|error, meta}. Obligatoria para agentes.")
@click.option("--transport", type=click.Choice(["auto", "stdio", "daemon", "mock"]), default="auto",
              show_default=True, help="auto: daemon si está vivo, si no stdio.")
@click.option("--server", type=click.Choice(["inspect", "create"]), default="inspect", show_default=True,
              help="Servidor MCP del workspace a usar (sólo con --transport stdio).")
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
    result = ctx.backend().call_tool("GetBlocks", {"plcName": plc})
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
    result = ctx.backend().call_tool("GetTags", {"plcName": plc})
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
    result = ctx.backend().call_tool("GetBlockSource", {"path": block_path})
    emit(ctx, "block read", result, started=started,
         human=[f"// {block_path}  [{result.get('language', '?')}]", result.get("source", "")])


# ---------------------------------------------------------------------------
# Escritura (con compuertas)
# ---------------------------------------------------------------------------

@cli.command()
@click.option("--plc", default="PLC_1", show_default=True, help="Nombre del PLC.")
@click.pass_obj
def compile(ctx: Cli, plc: str) -> None:
    """Compila el software y registra el resultado para la compuerta de `save`."""
    started = begin(ctx)
    result = ctx.backend().call_tool("CompileSoftware", {"plcName": plc})
    errors = int(result.get("errors") or 0)
    warnings = int(result.get("warnings") or 0)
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
    """Descarga a CPU. Doble llave para hardware físico; PLCSIM es libre."""
    started = begin(ctx)
    simulated = "plcsim" in target.lower() or target.upper().startswith("SIM")
    if not simulated and not confirm_hardware:
        raise SystemExit(fail(ctx, "download", GateBlocked(
            f"'{target}' parece hardware físico y falta --confirm-hardware.",
            hint="Confirma PLC, bloques y riesgo en marcha antes de repetir el comando.",
            details={"target": target, "plc": plc}), started=started))
    if not apply:
        emit(ctx, "download", {"applied": False, "target": target, "plc": plc, "simulated": simulated},
             started=started, human=[f"(preview) se descargaría {plc} a {target}; añade --apply"])
        raise SystemExit(EXIT_GATE)
    result = ctx.backend().call_tool("DownloadToPlc", {"target": target, "plcName": plc})
    session.record("download", status="ok", project=ctx.project, detail={"target": target})
    emit(ctx, "download", {**result, "applied": True, "simulated": simulated}, started=started,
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
    mutating = any(marker in tool.lower() for marker in MUTATING_TOOL_MARKERS)
    if mutating and not apply:
        raise SystemExit(fail(ctx, "call", GateBlocked(
            f"'{tool}' parece mutar el proyecto y falta --apply.",
            hint="Previsualiza con `tia tools schema <tool>` y repite con --apply."), started=started))
    result = ctx.backend().call_tool(tool, arguments)
    session.record(f"call {tool}", status="ok", project=ctx.project)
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
