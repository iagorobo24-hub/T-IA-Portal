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

## Qué hay dentro

- **79 verbos en 13 dominios** (`project`, `device`, `software`, `block`, `tag`, `type`, `watch`,
  `xref`, `hmi`, `online`, `cpu`, `library`, `tech`) generados desde un **registro declarativo**
  (`cli_anything/tia/capabilities.json`) con las firmas reales del roster de 223 herramientas.
- **Resolución contra el roster vivo**: si la herramienta no existe en el servidor conectado, el
  verbo falla cerrado y `tia capabilities --check` lo reporta.
- **Binding explícito** de `softwarePath` (PLC o HMI) desde `GetDevices`; nunca "el primero".
- **Niveles y compuertas**: `read` < `write` < `online` < `danger`, con backup obligatorio,
  proyecto offline, `--confirm-online` y `--confirm-hardware`.
- **Plan → apply → verify** con evidencia JSON y sha256.
- **`export` + `export --check`** para detectar deriva proyecto ↔ `src/`.

## Instalación (desarrollo)

```bash
cd 30-tools/cli/agent-harness
python -m venv .venv
./.venv/Scripts/python.exe -m pip install -e ".[test]"
```

Sin instalar, desde el repo:

```bash
PYTHONPATH=30-tools/cli/agent-harness python -m cli_anything.tia.tia_cli --transport mock block list
```

## Primer recorrido: MOCK solamente

El [ejemplo reproducible](../../../50-examples/portfolio-mock/README.md) ejecuta inspección de árbol y bloques, inventario de capacidades sintéticas y preview de una propuesta. No cambia tags. No utilices el transporte auto ni los comandos siguientes con TIA real hasta superar su propia revisión y aceptación.

## Uso típico (documentación de interfaz; no ejecutar en el primer recorrido)

```bash
tia doctor                          # entorno + Openness
tia daemon start                    # un attach, muchos comandos
tia bind --plc PLC_1                # softwarePath real, guardado en sesión
tia capabilities --check            # qué puedo hacer y si hay deriva
tia block list
tia block source --path "PLC_1/Program blocks/FB_Motor"
tia export --out src                # bloques + tipos + tags + manifiesto sha256
tia export --out src --check        # ¿sigue mi src/ igual que el proyecto?
tia backup --project-path MiProyecto.ap20
tia apply propuesta.json --apply    # fail-stop, evidencia y readback
tia verify --path "PLC_1/Program blocks/FB_Motor" --contains "Motor_Fault"
```

`--json` en todos los comandos; códigos de salida 0/1/2/3/4 (ver `tia skill --print`).
Antes de usar el CLI, un agente debería leer `tia skill --print`.

## Transportes

| `--transport` | Qué hace | Cuándo |
|---|---|---|
| `auto` (defecto) | daemon si está vivo, si no stdio | uso normal |
| `stdio` | arranca el servidor MCP y hace un attach por comando | un comando suelto |
| `daemon` | reutiliza la sesión del daemon (instancia única) | bucles de trabajo |
| `mock` | proyecto sintético persistente en `TIA_CLI_HOME` | tests y demos sin TIA |

## Qué NO hace

- RUN/STOP de CPU, aplicar fuerzas o descarga selectiva por bloque: **no existe** en Openness; no se
  simula.
- Descargar a hardware físico sin `--apply --confirm-hardware`.
- Guardar sin compilación 0/0 registrada.
- Inventar rutas: sólo acepta las que devuelve `tia tree` / `tia block list`.
- Deshacer. El undo real es `tia backup` + no guardar.

## Tests

```bash
./.venv/Scripts/python.exe -m pytest tests -q     # suite offline; pruebas nativas opt-in
```

Las pruebas del binario requieren opt-in TIA_TEST_NATIVE=1 y binario local. En CI y en el primer uso sin Siemens mantenerlas desactivadas; los contratos sin fixtures reales se omiten, no se cuentan como aprobados.

El estado (sesión, daemon, mock, backups, evidencia) vive en `%LOCALAPPDATA%\TIA-Claude\tia-cli`
(override: `TIA_CLI_HOME`). Diseño: `docs/tia/09-plano-de-control-por-dominios.md`.
