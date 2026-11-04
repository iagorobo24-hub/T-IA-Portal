---
name: tia-cli
description: Operar Siemens TIA Portal V20 desde cualquier agente mediante el CLI `tia` (leer árbol y bloques, leer/compilar/guardar, backup del .ap20, tags, descarga a PLCSIM). Usar cuando la tarea implique inspeccionar o modificar un proyecto TIA, o cuando el agente no tenga cliente MCP.
---

# tia — CLI agent-native sobre TIA Portal V20

## Cuándo usarla

- El agente **no tiene** cliente MCP (Cursor, Codex, OpenCode, scripts, CI, un LLM con shell).
- Hay que encadenar muchas lecturas del mismo proyecto sin pagar un attach por comando.
- Se quiere un resultado con forma estable (`--json`) y códigos de salida fiables.

## Precondiciones

1. `tia doctor --json` → `data.ok == true`. Si no, **para** y reporta el check en rojo.
2. TIA Portal V20 abierto con el proyecto (ruta `Attach`) o el servidor MCP compilado
   (`30-tools/mcp/tia-inspect/bin/v20/TiaMcpServer.exe`).
3. Lee el contrato del workspace (`AGENTS.md`); este CLI **no relaja** ninguna regla.

## Arranque

```bash
tia daemon start          # un attach, muchos comandos (recomendado)
tia --json doctor
tia --json tree           # las rutas SOLO salen de aquí
```

## Comandos

| Comando | Para qué |
|---|---|
| `tia doctor` | entorno, binario, daemon y Openness |
| `tia tree [--depth N]` | árbol de objetos; fuente única de rutas |
| `tia blocks [--plc PLC_1]` | bloques + `isFailsafe` |
| `tia tags [--plc PLC_1]` | tags + `isSafety` |
| `tia block read --path RUTA` | fuente de un bloque |
| `tia compile [--plc PLC_1]` | compila y registra el resultado |
| `tia save --apply` | guarda (exige 0/0 previo) |
| `tia backup --project-path X.ap20` | copia + sha256 |
| `tia attach --name PROYECTO` | adjuntar a la instancia abierta |
| `tia download --target PLCSIM --apply` | descarga; hardware exige `--confirm-hardware` |
| `tia tools list` / `tia tools schema NOMBRE` | roster real y esquema |
| `tia call TOOL --args JSON [--apply]` | válvula de escape tipada |
| `tia session show` | proyecto, última compilación, historial |
| `tia repl` | sesión interactiva con un solo attach |

## Contrato de salida

Éxito:

```json
{"ok": true, "command": "tree", "data": {"project": "…", "tree": {}}, "meta": {"schemaVersion": 1, "durationMs": 320, "transport": "daemon", "repoRoot": "…"}}
```

Error:

```json
{"ok": false, "command": "save", "error": {"code": "TIA_GATE_BLOCKED", "message": "…", "hint": "…"}, "meta": {}}
```

| Código | Significado | Qué hace el agente |
|---|---|---|
| 0 | éxito | seguir |
| 1 | error de herramienta o de negocio | leer `error.code`; **no reintentar igual** |
| 2 | uso incorrecto | corregir argumentos (`--help`) |
| 3 | compuerta de seguridad | **no** saltarla; corregir la precondición |
| 4 | transporte/sesión | `tia daemon start` o revisar `doctor` |

## Reglas que el CLI hace cumplir

- `save` sin compilación 0/0 en la sesión → exit 3.
- `call` con herramienta que muta sin `--apply` → exit 3.
- `download` a algo que no sea PLCSIM sin `--confirm-hardware` → exit 3.
- `compile` con errores o avisos → exit 1 y `saveAllowed: false`.
- Rutas de bloque: solo las de `tia tree`; inventar una devuelve `TIA_TOOL_ERROR`.

## Errores

Antes de reintentar, busca el síntoma en `10-kb/50-errores/README.md`. Si no está y lo
resuelves, añádelo. Un `TIA_TRANSPORT` repetido suele ser firewall de Openness o binario
recompilado (la whitelist va por identidad del ejecutable).
