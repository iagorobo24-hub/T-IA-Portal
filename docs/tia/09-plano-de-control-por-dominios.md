# 09 — Plano de control: 79 verbos, 13 dominios, cobertura honesta

> Estado: **implementado y verificado con motor sintético + roster real volcado; live pendiente** ·
> Fecha: 2026-11-04 · Rama: `feat/cli-anything` · Continúa [08](08-cli-anything-tia-portal.md).

## 1. El hallazgo que obligó a rediseñar

La v0.1 era un CLI de 15 comandos con firmas **inventadas**: llamaba `GetBlocks {plcName: "PLC_1"}`.
El roster real dice otra cosa:

```json
GetBlocks:            required ["softwarePath"]
GetBlockSource:       required ["softwarePath", "blockPath"]
DownloadToPlc:        required ["softwarePath"]   (+ targetIpAddress, consistentBlocksOnly…)
```

`softwarePath` es una ruta de ingeniería (`PLC_1`, `PC-System_1/Software PLC_1`) que **sólo** puede
salir de `GetDevices`/`GetProjectTree`. Un CLI que la inventa falla dentro de Openness con un error
opaco — exactamente lo que este proyecto intenta evitar. Y el perfil `full` expone **223
herramientas**: escribirlas como 223 comandos a mano es insostenible y deriva a la primera versión.

## 2. Decisión de diseño

1. **Registro declarativo, no catálogo hardcodeado.** `cli_anything/tia/capabilities.json` declara
   dominio → verbo → herramientas (en orden de preferencia), argumentos, nivel y `verified`.
2. **Resolución contra el roster vivo.** En ejecución, el CLI pide `tools/list` y elige la primera
   herramienta del verbo que exista. Si no hay ninguna, falla con `TIA_TOOL_ERROR` y código 1; nunca
   llama a ciegas.
3. **Binding explícito y fail-closed.** `tia bind` resuelve `softwarePath` desde los devices tipados
   (`Plc` vs `Hmi`) y lo guarda en la sesión. Dos PLC → `TIA_BINDING_AMBIGUOUS`, nunca "el primero".
4. **Cuatro niveles con compuertas acumulativas**: `read` < `write` < `online` < `danger`.
5. **Plan → apply → verify.** Toda escritura pasa por `--apply`, deja evidencia JSON con sha256 y se
   relee. El "ha funcionado" no es la respuesta del servidor: es el readback.
6. **Deriva detectable.** `tia export --check` reexporta a temporal y compara manifiestos: separa
   *deriva del proyecto* (alguien tocó TIA) de *edición local* (alguien tocó `src/`).

## 3. Mapa de dominios

| Dominio | CLI | Verbos | Niveles | Verificados |
|---|---|---:|---|---:|
| project | `tia project` | 7 | 3 read, 4 write | 5 |
| device | `tia device` | 10 | 7 read, 3 write | 2 |
| software | `tia software` | 7 | 6 read, 1 write | 2 |
| block | `tia block` | 11 | 8 read, 3 write | 5 |
| tag | `tia tag` | 8 | 4 read, 4 write | 3 |
| type | `tia type` | 5 | 4 read, 1 write | 3 |
| watch | `tia watch` | 6 | 4 read, 1 online, 1 danger | 0 |
| xref | `tia xref` | 3 | 3 read | 0 |
| hmi | `tia hmi` | 9 | 7 read, 2 write | 0 |
| online | `tia online` | 7 | 1 read, 6 online | 0 |
| download | `tia cpu` | 2 | 1 read, 1 danger | 0 |
| library | `tia library` | 2 | 1 read, 1 write | 0 |
| tech | `tia tech` | 2 | 2 read | 0 |
| **Total** | | **79** | | **20** |

`verified: true` significa hoy que **el nombre de la herramienta aparece en los rosters reales** de
`70-runs/`. No significa que sus argumentos coincidan: la auditoría de fase 0
([10-auditoria-fase-0.md](10-auditoria-fase-0.md)) encontró 16 verbos con argumentos que no casan con
el esquema del servidor. `verified: false` significa "declarado, sin evidencia de nombre". El CLI los
ejecuta igual y `tia capabilities` los marca; la cobertura no se maquilla.

## 4. Superficie para el agente

```bash
tia bind --plc PLC_1                  # fija softwarePath (una vez)
tia capabilities --check              # ¿qué puedo hacer aquí? ¿hay deriva?
tia block list                        # roster real, no catálogo
tia block source --path "PLC_1/Program blocks/FB_Motor"
tia export --out src                  # bloques+tipos+tags + manifiesto sha256
tia export --out src --check          # deriva proyecto vs copia local
tia apply propuesta.json --apply      # fail-stop + evidencia + readback
tia verify --path "…/FB_Motor" --contains "Motor_Fault"
```

Todos los verbos comparten diez flags (`--apply`, `--confirm-online`, `--confirm-hardware`,
`--target`, `--path`, `--out`, `--plc`, `--ip`, `--software`, `--args`). Se aprenden una vez.

### Niveles y compuertas

| Nivel | Ejemplo | Exige | Exit si falta |
|---|---|---|---|
| read | `block list`, `xref object` | nada | — |
| write | `tag create`, `block import`, `project save` | `--apply` + backup registrado + proyecto offline | 3 |
| online | `online go-online`, `watch read-values` | `--apply` + `--confirm-online` | 3 |
| danger | `cpu download`, `watch modify` | `--apply`; hardware exige además `--confirm-hardware` | 3 |

El estado online se **consulta en vivo** (`GetOnlineState`) antes de una escritura; si el proyecto
está online, la escritura se rechaza (§5: Siemens exige offline para compilar).

## 5. Qué cubre Openness de verdad (y qué no)

| Área | Estado | Nota |
|---|---|---|
| Proyectos (abrir, guardar, archivar/recuperar) | cubierto | archivar exige proyecto guardado; recuperar sólo comprimidos |
| Devices / hardware / IO | cubierto con matices | plug/unplug y direcciones existen; el modelo es jerárquico y a veces exige el padre |
| Software PLC: bloques, tags, tipos, fuentes externas | cubierto | import/export XML y texto; importar exige esquema válido |
| Compilación | cubierto | **exige offline**; F-CPU con password pide login de safety |
| Descarga | cubierto | `DownloadProvider`; menos opciones que la GUI; PLCSIM vía `PlcSimulationAdvanced` |
| Cross-references | cubierto | `CrossReferenceService`; no cubre *members* (miembros de DB, tags) |
| HMI / WinCC Unified | parcial | con UI abierta **no** se puede usar el editor HMI |
| Librerías / master copies | cubierto | `CreateFrom` sólo acepta master copies de un objeto |
| Multiuser / Project Server | parcial | V20 añade marking service; operaciones terminales limitadas |
| **RUN/STOP de CPU** | **no existe** | sin API sancionada; no se expone (verificado en el roster) |
| **Aplicar/limpiar fuerzas** | **no existe** | sólo definición de force tables |
| **Descarga selectiva por bloque** | **no documentado** | `DownloadSelectionConfiguration` sin filtro público |
| **Edición estructural LAD/FBD** | **no** | sólo XML/texto; el round-trip por red no está en la API |
| **Safety / know-how protegido** | limitado | requiere preparación; el CLI no lo finge |

Por eso el CLI **no** inventa verbos para run/stop ni para fuerzas: no están. Lo que no existe se
documenta, no se simula.

## 6. Modelo de evidencia

`tia apply` escribe `%LOCALAPPDATA%\TIA-Claude\tia-cli\evidence\<fecha>-apply.json` con:

- `proposalSha256` (la propuesta exacta que se ejecutó),
- resultado y duración por operación,
- `status`: `ok` | `failed` | `verification_failed`,
- `stoppedAt` (fail-stop, no continúa tras el primer fallo),
- `backup` usado (ruta + sha256).

`tia verify` compara el sha256 del texto releído con el registrado en `lastApply`. Es la diferencia
entre "el servidor dijo ok" y "el proyecto contiene el cambio".

## 7. Límites conocidos

| Límite | Consecuencia | Siguiente paso |
|---|---|---|
| Motor sintético ≠ Openness | los 79 verbos no están probados contra TIA | F1–F2 en host |
| `GetDevices` sin esquema verificado | heuristic de binding por tipo/cadena | parseo tipado tras F1 |
| `verified` 20/79 | 59 verbos pueden fallar por firma | verificar por lotes en F1 |
| HMI clásico | cobertura real incierta | probar `hmi *` en F2 |
| `--args` genérico | el agente necesita leer `tools schema` | publicar esquemas por verbo en `capabilities --json` |
| Daemon sin reattach automático | tras reiniciar TIA hay que reiniciarlo | F3 |

## 8. Plan actualizado

| Fase | Entrega | Criterio |
|---|---|---|
| **F0 (hecha)** | registro, binding, 79 verbos, apply/verify/export, 44 tests | `pytest` verde; `capabilities --check` sin deriva |
| **F1** | live sobre proyecto desechable | `bind`, `block list/source`, `tag tables`, `export` reales; medir attach vs daemon |
| **F2** | escritura live | `apply` con propuesta real (tag + bloque), readback, `export --check` = sin deriva |
| **F3** | daemon endurecido | reattach tras reinicio, log estructurado, lock verificado |
| **F4** | cobertura ampliada | subir `verified` a ≥60 verbos con evidencia por lote |
| **F5** | integración workspace | `SKILL.md` exportada; AGENTS.md con la sección CLI (decisión del usuario) |

## 9. Preguntas abiertas

1. ¿El `softwarePath` real de un PLC en un proyecto con PC-System es `PLC_1` o
   `PC-System_1/Software PLC_1`? Afecta al resolver; se fija en F1.
2. ¿`GetDevices` devuelve `type` estable (`Plc`/`Hmi`)? Si no, el desambiguador por tipo se cae y
   queda sólo `--software` explícito.
3. ¿Compilar con avisos debe bloquear `save` (compuerta actual 0/0) o sólo con errores? Decisión de
   política del workspace, no del CLI.
