# Evidencia, decisiones e histórico — TIA Portal Agéntico

> **DOC-V2 D5 · corte 2026-11-12.** Índice canónico de **procedencia documental**; no sustituye los resultados originales de los ensayos ni acredita un entorno Siemens actualmente operativo. Las rutas locales de clientes/artefactos y sus hashes privados no se duplican en este índice. [Inicio](README.md) · [Arquitectura y contratos](arquitectura-contratos.md) · [Acta de auditoría D5](auditoria-documental/D5.md).

## 1. Cómo interpretar una afirmación

| Estado de evidencia | Qué permite afirmar | Qué **no** permite afirmar |
|---|---|---|
| **`VERIFIED_STATIC` / `VERIFIED_PATHS_ONLY`** | Archivo, código, commit o metadato observado en fecha concreta | Que el software ejecute el escenario live |
| **`VERIFIED_INSTALLED`** | Paquete/versión registrado en un ordenador en la fecha | Licencia vigente, conectividad, firmware compatible o aceptación |
| **`MOCK_VERIFIED`** | Contrato y ejemplos sintéticos ejecutados offline | Que Siemens Openness haya sido invocado o un PLC probado |
| **`REPORTED_LIVE`** | Un informe de otro trabajo **declara** una prueba en vivo, con alcance/fecha | Una reproducción independiente en D5 ni una aceptación general |
| **`VERIFIED_BYTES_AT_D1`** | D1 leyó determinados artefactos y calculó hashes en su momento | Que el proyecto TIA esté hoy en el mismo estado |
| **`NOT_RECOVERED` / `NOT_VERIFIED` / `BLOCKED`** | Falta archivo, no se ejecutó el control o existió un bloqueo, respectivamente | Que jamás se hiciera la prueba, o que sea un éxito oculto |

**No convertir** una fecha de informe en una observación de hoy, ni un `verified:true` del catálogo CLI en una prueba live. Antes de escribir, acudir a [AGENTS](../AGENTS.md) y [SECURITY](../SECURITY.md); el contrato ejecutable prevalece sobre relatos.

## 2. Catálogos para localizar una evidencia

| Registro | Contenido y uso | Garantía y límites |
|---|---|---|
| [D5-evidencias.csv](auditoria-documental/D5-evidencias.csv) | **26 afirmaciones acotadas**: ID, fuente, tipo, evento/fecha, commit/versión, host genérico, recuperación, hash cuando publicable, disponibilidad, confidencialidad, nivel y límite | Selección de afirmaciones importantes, **no inventario de cada prueba física** |
| [D5-referencias.csv](auditoria-documental/D5-referencias.csv) | **1.204 referencias** extraídas de Markdown de ambos worktrees: 660 a `70-runs`, 130 a `90-tmp`, 113 a `40-projects` y 301 enlaces/URL externos | Escaneo de menciones y URLs en Markdown fuera de áreas privadas, **no** resolución semántica perfecta de patrones; los destinos se **redactan** y las URLs no se visitaron |
| [D5-ausencias.csv](auditoria-documental/D5-ausencias.csv) | **23 referencias** ausentes en ambos worktrees (**18 rutas distintas**) del conjunto histórico CLI. Guarda documento, línea, archivo esperado y estado; la búsqueda por nombre no encontró alternativa | Ausencia de archivo **hoy**, no negación del ensayo de entonces |
| [D5-adr.csv](auditoria-documental/D5-adr.csv) | **21 decisiones ADR**: título, fecha declarada, estado original/resumen, vínculos declarados o ausencia de ellos, relevancia actual, y aviso legal | `supersedes`/`superseded_by` quedan **no confirmados** salvo texto explícito; no se deducen precedencias |
| [D5-hitos.csv](auditoria-documental/D5-hitos.csv) | **9 hitos** con fecha, informe, estado reportado, disponibilidad Git y límites | Cronología **por fuente y escenario**, no aceptación universal |
| [Fe de erratas de licencias](auditoria-documental/D5-errata-licencias.md) | Contradicción de ADR-005; terceros ignorados localmente y riesgo del paquete Examples | No sustituye permiso de copyright ni reescribe el ADR |

La recuperación de un artefacto exige ir a **`source_worktree` + `source_markdown` + `source_line`** del registro, en una máquina autorizada. `path_hint_redacted` no es una ruta que pueda abrirse; es una **protección deliberada**. Para archivos que existen solo en `TIA-Claude-cli-anything`, no se crea un enlace Markdown en integración que fingiría estar versionado. La ruta del informe original se conserva como referencia textual en los CSV. **No** copiar el archivo privado a `docs/` para arreglar un enlace.

### Disponibilidad constatada en D5

- Las **219** referencias D0 del worktree CLI a pruebas locales se contrastaron una por una: **196** destinos existen bajo `TIA-Claude`; **23** no aparecen en ninguno. Las 23 se agrupan en **18 archivos únicos**. La búsqueda por nombres de archivo bajo ambos repositorios tampoco los localizó. Esos destinos son históricos y no se regeneraron.
- El muestreo del árbol privado, **solo metadatos/extensiones, sin leer contenido**, observó en integración: **2.487 archivos bajo `70-runs/`**, **213 bajo `90-tmp/`** y **113 bajo `40-projects/`**. Es una fotografía local; no un requisito de distribución.
- `git ls-files` en integración no devuelve ficheros bajo esas tres raíces; el otro worktree no contenía dichos directorios. Cualquier clon limpio **carece de esos originales** salvo transferencia privada independiente y autorizada.
- En el barrido de 1.204 referencias aparecen **117 menciones específicas marcadas `NOT_FOUND_AS_WRITTEN_OR_EXAMPLE`**: **no son 117 pérdidas confirmadas**, pues el extractor admite rutas de ejemplo, fragmentos y menciones incompletas. Para ausencias inequívocas utilizar exclusivamente el registro de 23.
- Los **23 documentos Markdown no alcanzables** desde el README en D2 eran un problema de navegación distinto: [D2](auditoria-documental/D2.md). Su revisión de enlaces corresponde a D6 y no implica ausencia de una prueba.

## 3. Hitos: leer el informe en el contexto de su fecha

| Hito | Lo que su fuente afirma | Grado de certeza en D5 |
|---|---|---|
| [R17 — Protocolo de PLCSIM](../10-kb/20-recetas/R17-aceptacion-plcsim.md) | Define pruebas conductuales, preflights y observaciones, más allá de compilar | **DOCUMENTO VERIFICADO**; no ejecución en D5 |
| [R28 — Aceptación acotada](../10-kb/20-recetas/R28-aceptacion-plcsim.md), 21/10 | Pruebas de `FB_AlarmLatch` 65/65 y `FC_Escalado` 33/33 en CPU virtual | **REPORTED_LIVE**, solo esos dos escenarios según [D1](auditoria-documental/D1-estado-contrastado.md) |
| [R30 — Proyecto desde especificación](../10-kb/20-recetas/R30-crear-proyecto-desde-spec.md), octubre | Flujo PA-1 documentado sobre fixture | **HISTÓRICO**, no validación de producción |
| **P0**, 06/11 | Controles offline preparados; lectura real SCL **bloqueada en aquel momento** | **REPORTED** en `INFORME_FASE_P0.md` del worktree CLI; sin reproducción |
| **P1**, noviembre | Correcciones de contratos y pruebas offline; E2E de modificación SCL **bloqueada en ese escenario** | **REPORTED** en `INFORME_FASE_P1.md` del worktree CLI |
| **P2-C**, 10/11 | Se reportó cambio `T#5S → T#10S`, compilación, guardado, reapertura y restauración sobre `FB_TestTimer` | **REPORTED_LIVE** en `INFORME_FASE_P2_C.md` del worktree CLI. [D1](auditoria-documental/D1-estado-contrastado.md) constató directamente cuatro exportaciones de fuente y sus hashes, **sin repetir la sesión TIA** |
| **Candidato de integración**, 10/11 | Informe de consolidación listo para revisión | `INFORME_FINAL_INTEGRACION.md` está en integración; **no demuestra commit/merge/push** del CLI |
| **DOC-V2 D0–D4**, 12/11 | Auditorías de documentación, clon Git, CLI mock y contratos estáticos | [D0](auditoria-documental/D0.md), [D1](auditoria-documental/D1.md), [D2](auditoria-documental/D2.md), [D3](auditoria-documental/D3.md), [D4](auditoria-documental/D4.md); **no** aceptaciones live nuevas |

P0/P1 y P2-C **no deben fusionarse en una única etiqueta** de «sistema completamente aceptado». Los bloqueos pertenecen a sus rutas y fechas; la prueba P2-C alegada utilizó un caso y una ruta concretos. Los informes de fase y arquitectura P0/P1/P2-C de la rama CLI son **archivos locales sin seguimiento Git**, de modo que no se simula un enlace en un checkout limpio.

## 4. Índice de decisiones y preservación histórica

El [índice navegable ADR-001 a ADR-021](../00-meta/decisiones/README.md) sigue siendo el acceso primario a las decisiones. [D5-adr.csv](auditoria-documental/D5-adr.csv) complementa ese índice con estado y fecha **declarados**. Ejemplos de lectura:

- **Adoptadas como decisiones históricas**: toolchain, V20 como objetivo, SCL por defecto, límites de seguridad y nomenclatura (ADR-001–006, ADR-008 y otros).
- **Propuesta pendiente**: ADR-007, estándares inicialmente redactados sin revisión humana documentada.
- **Fotografías históricas**: ADR-009, ADR-010, ADR-015 y ADR-016 (septiembre y octubre). Sus estados son **de aquella fecha**, no diagnósticos actuales del Windows.
- **Receta V21 no comprobada**: ADR-014. **Implementación/arnés sin aceptación live de la decisión**: ADR-018/019. **Propuestas CLI con motor sintético**: ADR-020/021, aún sin seguimiento en el worktree de integración.
- **Fe de erratas necesaria**: ADR-005 conserva una atribución de MIT a npatel/Orsin que **no está sustentada por el inventario de licencias**. La [nota D5](auditoria-documental/D5-errata-licencias.md) es la corrección visible; no se altera el original mientras esté bajo otro agente.

El campo `related_decisions` documenta relaciones históricas como «amplía» o «actualiza», **no las convierte artificialmente en `supersedes`**. Si no hay declaración inequívoca, se registra `NONE_EXPLICITLY_CONFIRMED`. Antes de aprobar un ADR sucesor debe revisarse código, evidencias y titularidad.

### Documentos que se conservan como snapshot, no «estado actual»

- [Propuesta inicial de arquitectura](../00-meta/01-arquitectura.md) y [planes anteriores](superpowers/plans/); [handoffs](superpowers/handoffs/).
- [System Map](system-map/README.md), todavía `draft` sin sus gates.
- Informes de P0/P1/P2-C y `INFORME_ARQUITECTURA_UNIFICADA.md`, presentes solo en otro worktree: **referencias documentales, no enlaces Git falsos**.
- [D1 — Estado contrastado](auditoria-documental/D1-estado-contrastado.md) y [D4 — Arquitectura actual contrastada](arquitectura-contratos.md), con clasificación, fecha y alcance propios.

**No se ha modificado el contenido de los documentos históricos ni de los artefactos de ejecución**. Esta página agrega rutas de lectura y califica sus límites.

## 5. Retención, acceso, recuperación y publicación (política documental D5)

| Categoría | Almacenamiento y acceso | Retención/recuperación | Regla de publicación |
|---|---|---|---|
| `README`, ADR, recetas y actas propias sin secretos | Repositorio revisado, solo tras controles Git | Mantener el original fechado, indexar y anotar correcciones por separado | Revisión editorial, licencia y datos sensibles; **no hacer push automático** |
| `70-runs/` y `90-tmp/` (logs, capturas, binarios, JSON, respaldos) | **Local autorizado**, sin copiar a documentos públicos | Si sustentan un claim, retener hasta que exista copia privada, íntegra y recuperable aprobada; no borrar «tmp» por su nombre | **NO PUBLICAR POR DEFECTO**, revisar identificación y credenciales |
| `40-projects/`, `.ap20`, fuentes exportadas y snapshots | **Privado**: proyectos de ingeniería/cliente, fixtures y maquinaria | Conservar junto a versión, origen, condiciones del ensayo y backup; recuperación solo por operador autorizado | **NO PUBLICAR**, ni siquiera para reparar enlaces |
| Fichas propias `FICHA.md`, material tercero npatel/Orsin y Siemens | Fichas versionadas; **581 archivos locales bajo 5 carpetas de ejemplos de terceros** siguen ignorados por Git; su autoría individual no se comprobó | No destruir ni recopiar sin propietario; revisar manifiestos de distribución y derechos | **NO COPIAR** `Examples` ni históricos por rutina |
| Referencias externas | URL en documento fuente; D5 conserva **solo host** en su inventario | Revalidar destino, fecha y licencia cuando se utilice de nuevo | No asumir licencia por mera disponibilidad de la URL |

**Retención operativa:** D5 no fija un número arbitrario de días ni modifica políticas corporativas. Si una prueba se utiliza para afirmar aceptación, guardar fuera de Git (en repositorio privado aprobado o almacenamiento empresarial autorizado) su ID, informe, versión, host genérico, fixture, procedimiento, hash interno cuando se permita y ruta de recuperación. Antes de eliminar un original, verificar una **copia privada recuperable** y contar con autorización del responsable. **D5 no ha creado ese repositorio privado ni backups nuevos.**

**Control de acceso:** el operador responsable decide quién puede consultar proyectos, secretos, credenciales o plantillas de terceros. Los catálogos D5 no contienen bytes de PLC, proyectos, capturas, hashes de datos protegidos ni direcciones absolutas del usuario. Un histórico externo o fichero ignorado nunca se convierte en público por existir en el PC.

**Publicabilidad:** consultar [SECURITY](../SECURITY.md), [LICENCIAS](../50-examples/LICENCIAS.md), [NOTICE](../TIA-Claude_Portable/docs/NOTICE-THIRD-PARTY.md) y la [fe de erratas D5](auditoria-documental/D5-errata-licencias.md) antes de distribuir. Se ha comprobado que el commit `a7aba0a` existe y solo las fichas propias npatel/Orsin están rastreadas actualmente, **no** se ha auditado ni reescrito la historia.

## 6. Actualización y criterio de cierre de una afirmación

1. **Identificar** afirmación y `evidence_id`; anotar fecha, versión/commit, proyecto/fixture y entorno genérico.
2. **Comprobar** disponibilidad del original; un enlace roto a `90-tmp` no se corrige creando un JSON ficticio. Si es local, usar referencia explícita y clasificar acceso.
3. **Separar** resultado documental, mock, reporte live y aceptación funcional con sus criterios. Un test verde no prueba otro escenario.
4. **Proteger** material privado y copyright. Solo índices/redacciones cuando se publica; no hacer hash/copiar objetos privados sin permiso.
5. **Actualizar** tablas de referencias, ADR y cronología y comprobar enlaces/edición concurrente; para cambios de código seguir la [matriz de impacto D4](auditoria-documental/D4-impacto.csv).

[Acta D5 y controles](auditoria-documental/D5.md) · [Plan DOC-V2](DOC-V2-PLAN-MAESTRO.md). La siguiente fase D6 trata enlaces ordinarios y limpieza editorial; D5 **no** reescribe los informes de origen ni inventa ejecuciones.
