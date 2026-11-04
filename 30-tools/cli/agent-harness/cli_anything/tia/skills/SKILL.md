---
name: tia-cli
description: Operar Siemens TIA Portal V20 desde cualquier agente mediante el CLI `tia` (79 verbos sobre 13 dominios: proyecto, hardware, bloques, tags, tipos, watch, xref, HMI, online, descarga, librerías, objetos tecnológicos). Usar cuando la tarea implique inspeccionar o modificar un proyecto TIA, revisar deriva con src/, o cuando el agente no tenga cliente MCP.
---

# tia — CLI agent-native sobre TIA Portal V20

## Cuándo usarla

- El agente **no tiene** cliente MCP (Cursor, Codex, OpenCode, scripts, CI).
- Hay que encadenar muchas lecturas del mismo proyecto sin pagar un attach por comando.
- Se necesita un resultado con forma estable (`--json`) y códigos de salida fiables.
- Se quiere comprobar que `src/` sigue reflejando el proyecto (`tia export --check`).

## Precondiciones

1. `tia doctor --json` → `data.ok == true`. Si no, **para** y reporta el check en rojo.
2. `tia bind` (o `--software RUTA`) para fijar el `softwarePath`; `tia bind --kind hmi` para HMI.
3. Lee `AGENTS.md`: este CLI **no relaja** ninguna regla del workspace.

## Arranque

```bash
tia daemon start          # un attach, muchos comandos (instancia única)
tia --json doctor
tia --json bind --plc PLC_1
tia --json capabilities --check      # qué verbos están disponibles aquí
tia --json tree                      # las rutas SOLO salen de aquí
```

## Comandos núcleo

| Comando | Para qué |
|---|---|
| `tia doctor` | entorno, binario, daemon y Openness |
| `tia bind [--plc|--software] [--kind plc\|hmi]` | fija el software objetivo |
| `tia capabilities [--check] [--domain X]` | cobertura real y deriva contra el roster |
| `tia tree [--depth N]` | árbol de objetos |
| `tia blocks` / `tia tags` | atajos de `block list` / `tag list` |
| `tia block source --path RUTA` | fuente de un bloque |
| `tia compile` | compila y registra 0/0 |
| `tia save --apply` | guarda (exige 0/0 previo) |
| `tia export --out src [--check]` | export textual + manifiesto / detección de deriva |
| `tia apply PROP.json --apply` | propuesta versionada con fail-stop y evidencia |
| `tia verify --path RUTA [--contains X]` | readback del cambio |
| `tia backup --project-path X.ap20` | copia + sha256 |
| `tia tools list` / `tia tools schema N` | roster real y esquema |
| `tia call TOOL --args JSON [--apply]` | válvula de escape tipada |
| `tia repl` | sesión interactiva con un solo attach |

## Dominios generados (mismos 10 flags en todos)

`tia project`, `tia device`, `tia software`, `tia block`, `tia tag`, `tia type`, `tia watch`,
`tia xref`, `tia hmi`, `tia online`, `tia cpu`, `tia library`, `tia tech`.

Flags: `--path`, `--out`, `--plc`, `--ip`, `--software`, `--target`, `--args JSON`,
`--apply`, `--confirm-online`, `--confirm-hardware`.
Ejemplo: `tia tag tables`, `tia xref where-used --path "PLC_1/Program blocks/FB_Motor"`.

## Contrato de salida

```json
{"ok": true, "command": "block list", "data": {"verb": "block list", "tool": "GetBlocks", "arguments": {}, "result": {}}, "meta": {"schemaVersion": 1, "durationMs": 120, "transport": "daemon", "repoRoot": "…"}}
```

| Código | Significado | Qué hace el agente |
|---|---|---|
| 0 | éxito | seguir |
| 1 | error de herramienta, binding ambiguo, verificación fallida | leer `error.code`; **no reintentar igual** |
| 2 | falta un dato (`TIA_USAGE`) | aportar el `--path`/`--args` que falta |
| 3 | compuerta de seguridad | corregir la precondición; no hay `--force` |
| 4 | transporte/sesión | `tia daemon start` o revisar `doctor` |

## Compuertas

- `write`: `--apply` + backup registrado + proyecto **offline**.
- `online`: además `--confirm-online`.
- `danger`: hardware exige `--confirm-hardware`; PLCSIM no.
- Sin `--apply`, todo verbo no-read devuelve **preview** y exit 3.
- `apply` se detiene en el primer fallo y escribe evidencia con sha256.

## Errores

Antes de reintentar, busca el síntoma en `10-kb/50-errores/README.md`. `TIA_BINDING_AMBIGUOUS`
significa que hay varios PLC/HMI: pasa `--plc` o `--software`. Un `TIA_TRANSPORT` repetido suele ser
firewall de Openness o binario recompilado (la whitelist va por identidad del ejecutable).
