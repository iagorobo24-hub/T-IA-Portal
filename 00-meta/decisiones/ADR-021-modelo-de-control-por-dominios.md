# ADR-021 — Modelo de control por dominios con registro de capacidades

> Estado: **propuesto; implementado con motor sintético, E2E live pendiente** · Fecha: 2026-11-04 ·
> Ámbito: `30-tools/cli/agent-harness`, servidores `tia-inspect`/`tia-create`, roster `full` (223 tools).

## Contexto

ADR-020 fijó que el CLI es una capa sobre Openness/MCP. La primera implementación (v0.1) tenía dos
defectos que sólo se ven al comparar con el roster real:

1. **Firmas inventadas**: usaba `plcName` donde el servidor exige `softwarePath`, y `path` donde exige
   `blockPath`. Contra TIA real habría fallado en cada llamada.
2. **Cobertura plana**: 15 comandos para un perfil que expone 223 herramientas. Todo lo demás
   (hardware, HMI, online, watch, tipos, librerías) quedaba sólo en MCP.

Además, un CLI con 223 comandos escritos a mano deriva en la primera actualización del servidor.

## Decisión

1. **Un registro declarativo** (`cli_anything/tia/capabilities.json`) con dominio → verbo →
   herramientas ordenadas + argumentos + nivel + `verified`. Los nombres y firmas salen de los
   volcados reales de `70-runs/` (roster de 223 y 84 herramientas, 222 esquemas de entrada).
2. **Resolución en caliente contra `tools/list`**: si la herramienta no está, el verbo falla cerrado
   (`TIA_TOOL_ERROR`, exit 1) y `tia capabilities --check` reporta la deriva.
3. **Binding explícito por tipo** (`plc`/`hmi`) resuelto desde `GetDevices`; ambigüedad = error, nunca
   primer match.
4. **Cuatro niveles acumulativos**: `read`, `write`, `online`, `danger`, con compuertas que exigen
   `--apply`, backup registrado, proyecto offline, `--confirm-online` o `--confirm-hardware`.
5. **Plan → apply → verify**: propuesta versionada, fail-stop, evidencia JSON con sha256 y relectura
   obligatoria cuando la propuesta declara `expect`.
6. **Deriva medible**: `tia export` + `tia export --check` separan cambios del proyecto de ediciones
   locales.

## Alternativas descartadas

| Alternativa | Por qué no |
|---|---|
| 223 comandos generados uno a uno | deriva y mantenimiento imposible; el roster cambia por versión/perfil |
| Sólo `tia call TOOL --args` | el agente vuelve a necesitar el esquema exacto y no hay compuertas por nivel |
| Cobertura sólo donde hay `verified: true` (20/79) | dejaría fuera hardware/HMI/online que sí existen y son necesarios para "control completo" |
| Binding "el primer PLC que aparezca" | escribir en el PLC equivocado es el peor fallo posible |

## Consecuencias

- **A favor**: cobertura amplia sin inflar el código; la deriva es un dato (`capabilities --check`);
  toda escritura deja evidencia y readback; el agente aprende 10 flags, no 79 firmas.
- **En contra**: dos capas de verdad (registro y roster) que hay que mantener sincronizadas; los
  verbos no verificados pueden fallar por firma; `--args` sigue siendo una válvula genérica.
- **Deuda**: verificar por lotes los 59 verbos no verificados contra TIA real y promover
  `verified: true` sólo con evidencia; sustituir la heurística de binding por parseo tipado cuando se
  confirme el esquema de `GetDevices`.

## Evidencia

- Diseño y mapa: [`docs/tia/09-plano-de-control-por-dominios.md`](../../docs/tia/09-plano-de-control-por-dominios.md).
- Registro y pruebas: `30-tools/cli/agent-harness/` (79 verbos, 44 tests).
- Firmas reales: `70-runs/simulation/mcp-tool-schemas-all.json` (222 esquemas) y
  `70-runs/e2e/20260928-objective-resume-hardware-compile/tia-create-full-roster-20260928.json`
  (223 herramientas). Auditoría de contraste: `tests/audit_roster.py`.
