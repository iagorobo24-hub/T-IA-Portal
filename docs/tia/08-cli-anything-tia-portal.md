# 08 — CLI-Anything aplicado a TIA Portal: investigación y diseño

> Estado: **contrato y arnés verificados con motor sintético; corrida contra TIA real pendiente** ·
> Fecha: 2026-11-04 · Rama: `feat/cli-anything` · Ámbito: TIA Portal V20, Openness, servidores MCP del
> workspace, cualquier agente con shell.
>
> **Este documento describe la v0.1 (15 comandos).** El rediseño por dominios —79 verbos, registro de
> capacidades, binding, apply/verify y detección de deriva— está en
> [09-plano-de-control-por-dominios.md](09-plano-de-control-por-dominios.md).

## 1. La pregunta

¿Se puede poner TIA Portal detrás de una CLI para que **cualquier** agente lo controle por completo,
aplicando el método de [CLI-Anything](https://github.com/HKUDS/CLI-Anything)?

Respuesta corta: **sí, pero no como un CLI que "abra TIA" por comando.** TIA Portal no se deja envolver
como GIMP o Blender. Lo que sí se puede —y es lo que hace este diseño— es poner una CLI delgada sobre
la infraestructura Openness que ya existe, con un dueño único de la sesión y las compuertas del
workspace intactas. El valor no está en reimplementar Openness: está en **una superficie estable,
autodescriptible y con códigos de salida fiables** para agentes que hoy no pueden hablar MCP.

## 2. Qué aporta el método CLI-Anything

CLI-Anything no es una librería: es un **procedimiento de 7 fases** para convertir el API de un
programa en un CLI que un agente pueda manejar sin GUI. Sus reglas duras relevantes aquí:

- `--json` en **todos** los comandos, además de la salida humana.
- El REPL es el comportamiento por defecto (sesión interactiva con el mismo CLI).
- "Usa el software real; no lo reimplementes" es la regla nº 1.
- Para software **sin CLI nativo**, el backend sancionado es **envolver un servidor MCP** con un
  cliente stdio en `utils/<software>_backend.py`, con modo daemon opcional
  ([`guides/mcp-backend.md`](https://raw.githubusercontent.com/HKUDS/CLI-Anything/main/cli-anything-plugin/guides/mcp-backend.md)).
- Cada CLI publica un `SKILL.md` (autodescubrimiento) y un `TEST.md` con plan y resultados.

Ese punto cuarto es exactamente nuestro caso: **ya tenemos dos servidores MCP**. El CLI no sustituye
a MCP; lo hace accesible a cualquier agente que sepa ejecutar un comando.

### Mapeo de las fases al proyecto

| Fase CLI-Anything | Artefacto en este repo | Estado |
|---|---|---|
| 1. Analizar el software | este documento (§3–4) | hecho |
| 2. Diseñar el CLI | contrato §6, taxonomía §7 | hecho |
| 3. Implementar | `30-tools/cli/agent-harness/` | hecho (transporte mock + stdio) |
| 4. Plan de tests | `tests/TEST.md` §Inventario | hecho |
| 5. Implementar tests | `tests/test_core.py`, `tests/test_cli_e2e.py` | hecho (20 tests) |
| 6. Documentar resultados | `tests/TEST.md` §Resultados | hecho |
| 6.5 Generar `SKILL.md` | `cli_anything/tia/skills/SKILL.md` | hecho |
| 7. Publicar | no aplica todavía (arnés interno, no CLI-Hub) | aplazado |

## 3. Las restricciones que mandan el diseño

Cuatro hechos de Openness convierten el CLI "ingenuo" (un proceso por comando) en inviable:

1. **Openness es .NET Framework 4.8 y usa .NET Remoting** (`IpcChannel`, `typeFilterLevel=Full`).
   No existe en .NET Core/5+, así que ni Python ni un host moderno pueden cargar
   `Siemens.Engineering.dll` de forma fiable. Siemens exige "Visual Studio 2017 o posterior con
   .NET Framework SDK 4.8" para desarrollar con Openness
   ([requisitos](https://docs.tia.siemens.cloud/r/en-us/v20/tia-portal-openness-api-for-automation-of-engineering-workflows/basics/installation/requirements-for-tia-portal-openness)).
2. **El attach es caro y hay que esperarlo.** El manual obliga a esperar antes de conectar ("TIA
   Portal requires a certain amount of time to start up before you can connect"); conectar a una
   instancia abierta se enumera con `TiaPortal.GetProcesses()`
   ([conexión](https://docs.tia.siemens.cloud/r/en-us/v20/tia-portal-openness-api-for-automation-of-engineering-workflows/tia-portal-openness-api/general-functions/connecting-to-the-tia-portal)).
   En la práctica son decenas de segundos por arranque, no milisegundos; el coste por *llamada* sí es
   bajo. Un CLI que arranca el servidor MCP en cada comando paga el arranque siempre.
3. **Un proyecto no puede estar abierto a la vez en dos instancias**: `Projects.Open` exige que "the
   project to be opened is not open in any other instance of the TIA Portal"
   ([abrir proyecto](https://docs.tia.siemens.cloud/r/en-us/v20/tia-portal-openness-api-for-automation-of-engineering-workflows/tia-portal-openness-api/functions-for-projects-and-project-data/opening-a-project)).
   `AttachedSessions` permite ver quién está conectado, pero el diseño seguro es **serializar** todo
   el trabajo Openness en un solo dueño.
4. **Un servicio de Windows no puede adjuntarse a la instancia abierta del ingeniero.** Sólo puede
   crear instancias headless
   ([Windows Service](https://docs.tia.siemens.cloud/r/en-us/v20/tia-portal-openness-api-for-automation-of-engineering-workflows/basics/installation/using-windows-service)).
   Además el firewall de Openness pregunta por **aplicación**; si el binario cambia (recompila, otra
   ruta), vuelve la pregunta y un daemon desatendido se queda colgado.

Corroboración externa de la misma arquitectura: el proyecto abierto
[`Czarnak/tia-portal-mcp`](https://github.com/Czarnak/tia-portal-mcp) usa host moderno + **worker
`net48`** que mantiene un único attach de por vida y serializa las peticiones, exactamente por (1) y (2).

Antecedente en este repo: `30-tools/mcp/tia-create-openness-cli/Program.cs` (486 líneas, sin
seguimiento en `master`) ya expone verbos one-shot (`connect-isolated`, `get-blocks`, `compile`…).
Es útil como mapa de la API, pero paga un attach por invocación: por eso aquí no se usa como base del
CLI, sino como referencia de verbos.

## 4. Arquitectura

```
agente (Claude Code, Codex, Cursor, script, CI)
   │  shell
   ▼
tia  (Python 3.10+, Click)                       ← superficie agent-native
   │  JSON-RPC 2.0 / stdio, framing por líneas
   ▼
TiaMcpServer.exe  (net48, ya existe)             ← único que carga Siemens.Engineering
   │  Openness (remoting)
   ▼
TIA Portal V20  (instancia abierta o headless)

         ▲
         │ 127.0.0.1 + token, peticiones serializadas
   tia daemon (opcional, proceso del usuario)     ← un attach, muchos comandos
```

Tres decisiones estructurales:

- **El CLI no es el motor.** No hay Python que toque Openness. El motor siguen siendo los servidores
  MCP verificados; el CLI traduce intención a `tools/call`.
- **El daemon no es un servicio.** Corre en la sesión del usuario porque un servicio no ve la
  instancia abierta (§3.4). Mantiene el attach, serializa con un lock y muere con el usuario.
- **Nada de GUI por defecto.** El scraping de ventanas queda para lo que Openness no cubre (§9), y
  este CLI no lo expone: la ruta GUI sigue siendo el playbook con candado de clic, manual.

## 5. Por qué un CLI si ya hay MCP

| | MCP | CLI |
|---|---|---|
| Requiere cliente MCP en el agente | sí | **no** (sólo shell) |
| Descubrimiento | `tools/list` | `--help` + `tia tools list` + `SKILL.md` |
| Encadenar con `grep`/`jq`/`xargs` | difícil | **nativo** |
| Códigos de salida distintos de "falló" | no | **sí (0/1/2/3/4)** |
| Coste de sesión | depende del cliente | daemon reutilizable |
| Compuertas del workspace | en el servidor | en el servidor **y** aviso temprano |

El CLI no reemplaza a MCP: `tia tools list` lee el roster real del servidor conectado, así que si el
servidor gana una herramienta, el CLI la ve sin cambios. Es una capa fina, no un catálogo paralelo.

## 6. Contrato del CLI

### 6.1 Sobre JSON

Éxito:

```json
{
  "ok": true,
  "command": "tree",
  "data": { "project": "MiProyecto", "tree": { } },
  "meta": { "schemaVersion": 1, "durationMs": 320, "transport": "daemon", "repoRoot": "C:/.../TIA-Claude" }
}
```

Error:

```json
{
  "ok": false,
  "command": "save",
  "error": { "code": "TIA_GATE_BLOCKED", "message": "…", "hint": "…", "details": { } },
  "meta": { "schemaVersion": 1, "durationMs": 4, "transport": "stdio", "repoRoot": "…" }
}
```

`data` y `error` son mutuamente excluyentes. `meta.schemaVersion` permite evolucionar sin romper
agentes.

### 6.2 Códigos de salida

| Código | Significado | Acción esperada del agente |
|---|---|---|
| 0 | éxito | continuar |
| 1 | error de herramienta o de negocio (compilación con errores, ruta inexistente) | leer `error.code`; no reintentar igual |
| 2 | uso incorrecto | corregir argumentos |
| 3 | **compuerta de seguridad** | corregir la precondición; no hay `--force` |
| 4 | transporte/sesión (binario ausente, daemon caído, timeout) | `tia doctor`, `tia daemon start` |

Esta tabla es una desviación deliberada de CLI-Anything, que no especifica códigos: un `1` para todo
obliga al agente a interpretar lenguaje natural, que es justo lo que el CLI intenta evitar.

### 6.3 Sesión y estado

- `%LOCALAPPDATA%\TIA-Claude\tia-cli\session.json` (override `TIA_CLI_HOME`): proyecto, última
  compilación, historial de 200 entradas. Escritura atómica (`os.replace`) con lock entre procesos.
- El attach **no** se persiste en ese fichero: lo sostiene el proceso servidor. Para reutilizarlo,
  `tia daemon`.
- **No hay undo/redo.** Una escritura de Openness no se revierte en memoria; el "undo" real es
  `tia backup` (copia del `.ap20` + sha256) más no guardar. Fingir una pila de snapshots daría una
  falsa sensación de seguridad sobre un binario que no se ha tocado.

## 7. Taxonomía de comandos

| Comando | Mutación | Compuerta |
|---|---|---|
| `doctor` | — | exit 1 si algún check falla |
| `tree`, `blocks`, `tags`, `block read` | lectura | — |
| `tools list`, `tools schema`, `call` | según herramienta | `call` exige `--apply` si el nombre parece mutar |
| `attach` | adjunta sesión | nombre explícito; nunca "el primero que encuentre" |
| `compile` | compila | exit 1 si ≠ 0/0; registra el resultado |
| `save` | **persiste** | exige compilación 0/0 en la sesión + `--apply` |
| `backup` | copia | — |
| `download` | **mueve CPU** | `--apply`; hardware exige además `--confirm-hardware` |
| `session show/reset`, `daemon *`, `repl`, `skill` | local | — |

Lo que **no** debe ser un comando, aunque se pueda: `start/stop` de CPU por API no sancionada, generación
de LAD a mano, importación opaca sin propuesta versionada (ADR-018/019), y cualquier cosa que evite el
manifiesto de fixture. Si aparece, el agente lo llama "capacidad" y el workspace pierde su garantía.

## 8. Desviaciones conscientes del método

| CLI-Anything | Aquí | Motivo |
|---|---|---|
| Undo/redo con snapshots | `backup` + no guardar | Openness no ofrece transacción reversible |
| REPL con `prompt_toolkit` y skin copiado | REPL con `input()` y mismo `Cli` | cero dependencias extra; el skin es cosmético |
| `--dry-run` con auto-save de sesión | gates explícitas (`--apply`) | en TIA un "dry run" ambiguo es peor que ninguno |
| Publicación PyPI / CLI-Hub | instalación local `-e` | arnés interno del workspace, no producto |
| `cli_anything/` namespace sin `__init__` | mantenido | permite publicar más adelante sin renombrar |

## 9. Cobertura: qué queda fuera del CLI

Openness cubre más de lo que suele creerse: cross-references por `GetService` en objetos Step7
([doc](https://docs.tia.siemens.cloud/r/en-us/v20/tia-portal-openness-api-for-automation-of-engineering-workflows/tia-portal-openness-api/functions-for-accessing-the-data-of-a-plc-device/functions-for-accessing-plc-service/accessing-cross-reference-service-on-step7))
y descarga por `DownloadProvider`. Lo que el manual sí restringe: **con la interfaz de TIA abierta no
se puede usar el editor HMI**, y la cobertura varía por versión/opción instalada (Openness no tiene
modo de compatibilidad). Quedan fuera, por tanto:

- Edición HMI/WinCC clásico con la UI abierta → camino GUI (playbook + candado).
- Control online run/stop: no hay API sancionada; no se expone.
- Cualquier opción/HSP no instalado: el proyecto no abre; no es un problema del CLI.

## 10. Riesgos

| Riesgo | Mitigación |
|---|---|
| Firewall de Openness re-pregunta al cambiar el binario | no recompilar sin avisar; documentar y pre-aprobar por política del host |
| Daemon con attach obsoleto tras reiniciar TIA | `status` hace probe real; `daemon stop/start`; el comando falla con `TIA_TRANSPORT`, no con datos falsos |
| Token del daemon legible por otro proceso del usuario | loopback + token en `%LOCALAPPDATA%`; misma frontera de confianza que la sesión del usuario, documentado |
| Timeouts en operaciones largas (compilar, guardar) | `--timeout` por comando; el daemon serializa y reporta |
| Agente que "arregla" una compuerta | las compuertas viven también en el servidor/runner; el CLI sólo avisa antes |
| Deriva entre CLI y roster real | `tools list` es dinámico; no hay lista de herramientas hardcodeada |

## 11. Plan por fases

| Fase | Entrega | Criterio de aceptación |
|---|---|---|
| **F0 (hecha)** | contrato, arnés, motor sintético, 20 tests | `pytest` verde; exit 0/1/2/3/4 verificados en consola |
| **F1** | `tia` contra `tia-inspect` real sobre proyecto desechable | `doctor/tree/blocks/tags/block read` con datos reales; medir attach vs daemon |
| **F2** | `compile`/`save`/`backup` live | 0/0 → guarda; compilación sucia → exit 3; sha256 del backup citado |
| **F3** | daemon endurecido | lock de instancia única, reattach, log estructurado, timeout verificado |
| **F4** | escritura (propuesta + apply + readback) | reutiliza ADR-018/019, sin ruta opaca |
| **F5** | `SKILL.md` exportada al harness | `Sync-HarnessConfigs` la copia; agente la encuentra sin leer el repo |

## 12. Checklist para la corrida en host real

```bash
cd 30-tools/cli/agent-harness && ./.venv/Scripts/python.exe -m pip install -e ".[test]"
tia --json doctor                      # serverBinary ok, openness V20
tia daemon start                       # mide el attach inicial (una vez)
tia --json tree                        # compara rutas con GetProjectTree del MCP
time tia --json tree                   # debe ser ~llamada, no ~arranque
tia compile                            # 0/0 en el proyecto de prueba
tia save --apply
tia backup --project-path <copia>.ap20 # cita sha256
```

Si `doctor` falla en `serverBinary`: compilar `30-tools/mcp/tia-inspect/build.ps1`. Si falla en
`openness`: membresía del grupo "Siemens TIA Openness" (requiere re-login) y firewall de Openness.

## 13. Referencias

- CLI-Anything — método: <https://raw.githubusercontent.com/HKUDS/CLI-Anything/main/cli-anything-plugin/HARNESS.md>
- CLI-Anything — backend MCP: <https://raw.githubusercontent.com/HKUDS/CLI-Anything/main/cli-anything-plugin/guides/mcp-backend.md>
- Siemens — requisitos de Openness: <https://docs.tia.siemens.cloud/r/en-us/v20/tia-portal-openness-api-for-automation-of-engineering-workflows/basics/installation/requirements-for-tia-portal-openness>
- Siemens — conexión a TIA Portal: <https://docs.tia.siemens.cloud/r/en-us/v20/tia-portal-openness-api-for-automation-of-engineering-workflows/tia-portal-openness-api/general-functions/connecting-to-the-tia-portal>
- Siemens — Windows Service: <https://docs.tia.siemens.cloud/r/en-us/v20/tia-portal-openness-api-for-automation-of-engineering-workflows/basics/installation/using-windows-service>
- Siemens — abrir proyecto: <https://docs.tia.siemens.cloud/r/en-us/v20/tia-portal-openness-api-for-automation-of-engineering-workflows/tia-portal-openness-api/functions-for-projects-and-project-data/opening-a-project>
- `Czarnak/tia-portal-mcp` (host moderno + worker net48): <https://github.com/Czarnak/tia-portal-mcp>
