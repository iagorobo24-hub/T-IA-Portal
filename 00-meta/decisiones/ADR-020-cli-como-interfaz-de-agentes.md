# ADR-020 — CLI agent-native sobre los servidores Openness

> Estado: **propuesto; arnés verificado con motor sintético, E2E live pendiente** · Fecha: 2026-11-04 ·
> Ámbito: TIA Portal V20, Openness, `tia-inspect`/`tia-create`, cualquier agente con shell.

## Contexto

Hoy un agente sólo puede operar TIA Portal si su harness habla MCP. Eso deja fuera a Cursor/Codex en
modo shell, scripts, CI y agentes sin cliente MCP, y obliga a cada uno a descubrir el roster por su
cuenta. Además, un attach de Openness cuesta decenas de segundos: un invocación = un attach hace que
cualquier bucle de lectura sea inmanejable.

Ya existen dos servidores MCP verificados y un prototipo de CLI C# one-shot
(`30-tools/mcp/tia-create-openness-cli`, sin seguimiento). Lo que falta no es acceso a Openness: es una
**interfaz estable para agentes**.

## Decisión

1. **Capa CLI delgada, no motor nuevo.** `tia` (Python 3.10+, Click) traduce intención a `tools/call`
   contra los servidores MCP existentes. Ningún proceso Python carga `Siemens.Engineering.dll`:
   Openness es .NET Framework 4.8 con remoting y no es cargable de forma fiable fuera de `net48`.
2. **Daemon de sesión en la sesión del usuario, no servicio de Windows.** Mantiene un único attach,
   serializa las peticiones y expone loopback + token. Un servicio sólo crea instancias headless y no
   puede adjuntarse al TIA abierto del ingeniero.
3. **Contrato de agente explícito**: sobre `{ok, data|error, meta}`, `--json` en todos los comandos y
   códigos de salida 0/1/2/3/4 (3 = compuerta, 4 = transporte). El código 3 existe para que un agente
   no confunda "me falta un permiso" con "el comando estaba mal".
4. **Las compuertas no se relajan en el CLI**: `save` exige compilación 0/0 registrada y `--apply`;
   `call` exige `--apply` si la herramienta parece mutar; `download` a hardware exige
   `--confirm-hardware`. Son avisos tempranos, no la autoridad: la autoridad sigue en el servidor y en
   los runners.
5. **Sin undo/redo.** El reverso real es `backup` del `.ap20` (con sha256) más no guardar. Se rechaza
   una pila de snapshots que no revierte el binario.

## Alternativas descartadas

| Alternativa | Por qué no |
|---|---|
| Sólo MCP | Excluye agentes sin cliente MCP y no da códigos de salida ni composición con shell |
| CLI one-shot (un attach por comando) | Decenas de segundos por comando; inaceptable para bucles de lectura |
| Python.NET / cargar Openness desde Python | Requiere .NET Framework 4.8 + remoting; frágil y no soportado |
| GUI automation como ruta principal | Cara, frágil, y ya tiene su propio playbook con candado de clic |

## Consecuencias

- **A favor**: cualquier agente con shell opera TIA con un contrato aprendible; un attach sirve a N
  comandos; el roster se descubre en vivo (`tia tools list`), sin catálogo paralelo que derive.
- **En contra**: una capa más que mantener y probar; el daemon añade estado local (token, puerto) y
  necesita política de reinicio; la whitelist del firewall de Openness va por identidad del ejecutable,
  así que recompilar el servidor puede reabrir un diálogo humano.
- **Deuda**: falta la corrida contra TIA real (F1–F2) y el endurecimiento del daemon (F3).

## Evidencia

- Diseño y restricciones: [`docs/tia/08-cli-anything-tia-portal.md`](../../docs/tia/08-cli-anything-tia-portal.md).
- Arnés y contrato: `30-tools/cli/agent-harness/` (20 tests verdes, `tests/TEST.md`).
- Restricción .NET/remoting: requisitos de Openness V20 de Siemens (enlace en §13 del documento).
- Servicio Windows sin acceso a la UI abierta: página "Using Windows Service" de Siemens.
