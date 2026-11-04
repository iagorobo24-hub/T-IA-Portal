# cli-anything-tia — CLI agent-native para TIA Portal V20

Arnés construido con la metodología de [CLI-Anything](https://github.com/HKUDS/CLI-Anything)
sobre la infraestructura que ya existe en este workspace: los servidores MCP de Openness.
**No** reimplementa Openness ni habla con TIA directamente (no puede: Openness es
.NET Framework 4.8 con remoting).

```
agente ──shell──▶ tia (Python) ──JSON-RPC/stdio──▶ TiaMcpServer.exe (net48) ──▶ TIA Portal
                      │
                      └──daemon──▶ un único attach reutilizado por todos los comandos
```

## Instalación (desarrollo)

```bash
cd 30-tools/cli/agent-harness
python -m venv .venv
./.venv/Scripts/python.exe -m pip install -e ".[test]"
```

Sin instalar nada, desde el repo:

```bash
PYTHONPATH=30-tools/cli/agent-harness python -m cli_anything.tia.tia_cli --transport mock tree
```

## Uso

```bash
tia doctor                      # entorno + Openness
tia daemon start                # un attach, muchos comandos
tia --json tree                 # rutas reales
tia --json blocks
tia block read --path "PLC_1/Program blocks/FB_Motor"
tia compile                     # registra 0/0
tia save --apply                # se niega si la última compilación no fue 0/0
tia backup --project-path MiProyecto.ap20
```

`--json` en todos los comandos; códigos de salida 0/1/2/3/4 (ver `tia --help` y el SKILL).
Para que el agente se autodescubra: `tia skill --print`.

## Transportes

| `--transport` | Qué hace | Cuándo |
|---|---|---|
| `auto` (defecto) | daemon si está vivo, si no stdio | uso normal |
| `stdio` | arranca el servidor MCP y hace un attach por comando | un comando suelto |
| `daemon` | reutiliza la sesión del daemon | bucles de trabajo |
| `mock` | proyecto sintético en memoria | tests y demos sin TIA |

## Qué NO hace

- Descargar a hardware físico sin `--apply --confirm-hardware`.
- Guardar sin compilación 0/0 registrada en la sesión.
- Inventar rutas de objeto: sólo acepta las que devuelve `tia tree`.
- Deshacer. El undo real es `tia backup` + no guardar.

## Tests

```bash
./.venv/Scripts/python.exe -m pytest tests -q
```

El estado (sesión, daemon, backups) vive en `%LOCALAPPDATA%\TIA-Claude\tia-cli`
(override: `TIA_CLI_HOME`).
