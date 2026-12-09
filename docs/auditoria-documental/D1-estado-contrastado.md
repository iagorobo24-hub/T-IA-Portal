# DOC-V2 D1 — Estado contrastado, alcance de las pruebas y erratas pendientes

> **Fecha de referencia:** 2026-11-12 (EQUIPO_LOCAL_ANONIMIZADO). **Carácter:** fotografía probatoria, no política operativa ni aceptación nueva de TIA. Este texto complementa el [acta D1](D1.md) y la [matriz de afirmaciones](D1-matriz.csv), pero **no sustituye AGENTS.md, SECURITY.md, el código ni los ADR válidos**.
>
> **Estado de la documentación:** se corrigieron siete Markdown limpios en integración. Algunos documentos activos permanecen sin editar por protección del trabajo concurrente. Consulte el acta antes de atribuir estado cerrado a cada hallazgo.

## 1. Qué significa cada nivel de evidencia

- **VERIFIED — sistema de archivos/registro/código:** observado en la inspección del 2026-11-12. Puede probar existencia, contrato estático o coincidencia de hash, no que una operación live funcione.
- **VERIFIED — exportación SCL:** contenido y hash calculados directamente sobre cuatro archivos de prueba. No reproduce la sesión histórica.
- **REPORTED — TIA LIVE:** evento relatado en R28, ADR-015 o P2-C, con su alcance y fecha. No se reinterpretará como prueba ejecutada hoy.
- **MOCK_VERIFIED / IMPLEMENTED:** evidencia de prueba sintética o implementación; no acredita TIA live.
- **FUNCTIONAL_ACCEPTED:** solo para el escenario exacto, entradas/salidas y versión demostrados; nunca es una declaración global implícita.
- **BLOCKED / UNKNOWN:** faltan datos, una barrera operativa o la titularidad de un archivo. No son estados de éxito.

## 2. Software constatado en EQUIPO_LOCAL_ANONIMIZADO (registro Windows, 2026-11-12)

| Producto | Lo comprobado directamente | Lo que NO queda demostrado |
|---|---|---|
| TIA Portal / STEP 7 / Openness | V20, **Update 7** registrado; V19 instalado | Compatible con cualquier proyecto ni que una sesión MCP nueva funcione |
| TIA Portal V21 | No se observaron bundles ni la carpeta estándar Portal V21 | Que no exista por otra ruta no inspeccionada |
| S7-PLCSIM Advanced | V7.0 instalado (aparece también controlador/SimRT V7) | Que todos los modelos y firmware del proyecto sean compatibles ni que se haya descargado un PLC |
| S7-PLCSIM Standard | V19 y V20 presentes en registro | Ciclo funcional live actual |
| WinCC Unified PC Runtime | **V20** instalado; también componentes históricos de V19 | Activación de licencia, funcionamiento de Runtime, aceptación HMI o interfaz con un PLC |
| Openness V20 | Componentes registrados de V20 Update 7 | El roster exacto de una sesión hoy: necesita tools/list y versión/perfil reales |

**Fuentes oficiales:** [Instalación de Openness V20](https://docs.tia.siemens.cloud/r/es-es/v20/tia-portal-openness-api-para-la-automatizacion-de-flujos-de-trabajo-de-ingenieria/principios-basicos/instalacion/instalacion-de-tia-portal-openness), [compatibilidad de proyectos TIA V20](https://docs.tia.siemens.cloud/r/es-es/v20/editar-proyectos/compatibilidad-de-proyectos/compatibilidad-entre-versiones-del-tia-portal), [compatibilidad del Runtime Unified PC](https://docs.tia.siemens.cloud/r/en-us/v20/wincc-unified-rt-unified/using-wincc-version-compatibility-rt-unified/basics-on-version-compatibility-rt-unified/installed-runtime-version-for-unified-pc-rt-unified), [requisitos Siemens con Advanced V7 para V20](https://docs.tia.siemens.cloud/r/en-us/v3.0/automation-framework/automation-framework-v3.0/2.-introduction/2.3.-hardware-and-software-requirements).

**Corrección de época:** los informes de octubre con Advanced V6.0, falta de Unified PC V20 o TIA V20 anterior describen otra fecha y **no son diagnosis vigentes**. La evidencia del registro de hoy tampoco demuestra funcionamiento, ni anula por sí sola una incidencia del pasado.

## 3. Superficies técnicas y restricciones

| Superficie | Estado/contrato observado | Clasificación |
|---|---|---|
| Servidor `tia-inspect` | Lectura por defecto; la ruta aislada de escritura exige fixture y manifiesto. La vieja afirmación de importadores ausentes corresponde a un perfil y fecha concretos | Código y documentos; sin roster live repetido |
| Servidor `tia-create` | Puede exponer herramientas distintas según perfil. El P2-C histórico usó `tia-create/full` con una ruta distinta de la de `tia-inspect` | Reportado en P2-C; no reejecutado |
| CLI `cli-anything-tia` | En `30-tools/cli/agent-harness` de integración: `pyproject.toml` versión 0.2.0 y registro declarativo con **87 verbos en 14 dominios**; flags del JSON: 22 true y 65 false | VERIFIED en código local, no publicado ni aceptación 87/87 |
| Descargas CLI | `core/gates.py` prohíbe `DownloadToPlc`, `GoOnline`, `GoOfflineAll` y `SetWatchTableModifyValue`, incluso con flags de confirmación; `danger` bloqueado | VERIFIED en código, no revalidado por test funcional |
| Seguridad general | La política de `AGENTS.md` y `SECURITY.md` prevalece; una CPU virtual exige identificación y preflights, y un PLC físico nunca recibe descarga sin confirmación explícita del usuario en ese momento | Contrato leído, no prueba de que toda vía lo cumpla |
| Fixtures | Aplicadores PowerShell exigen ruta, copia, manifiesto, comprobaciones y restricciones. No se debe inferir autorización para todas las rutas de una demostración manual P2-C | Código inspeccionado; pruebas de aplicación no repetidas |

**No equiparar:** verbos declarados, `verified=true` en un JSON, herramienta de un roster MCP, tests mock, compilación, aceptación en CPU virtual, aceptación industrial y descarga física. Son categorías distintas.

## 4. Cronología de la aceptación y prueba independiente de archivos

| Fecha/hito | Afirmación registrada | Alcance que puede citarse |
|---|---|---|
| 2026-09 / R17 | Preflight, requisitos, runner/protocolo PLCSIM; varias pruebas quedaron bloqueadas | Procedimiento general, **no aceptación E2E universal** |
| 2026-10-21 / R28 + ADR-015 | `FB_AlarmLatch` 65/65 pasos y `FC_Escalado` 33/33 contra CPU virtual | **REPORTED:** aceptación funcional de dos escenarios específicos, no HMI ni hardware |
| 2026-11-06 / P0 y P1 | Bloqueos por fixture, origen SCL y contratos; se fueron corrigiendo | Estado histórico de esas fases, no veredicto del repositorio actual |
| 2026-11-10 / P2-C | Escritura `T#5S` → `T#10S`, compilación 0/0, guardado, reapertura y restauración; suite 177 passed | **REPORTED:** operación TIA y pytest. **VERIFIED 2026-11-12:** cuatro archivos SCL exportados y sus hashes |
| 2026-11-12 / D1 | Registro Windows; fuente de CLI, inventario Git, cuatro archivos `.s7dcl`; siete docs corregidos | **VERIFIED estático/documental**, sin reinicio de TIA ni nueva aceptación funcional |

Las cuatro exportaciones de la fixture sintética P2-C se comprobaron directamente por contenido y SHA-256:

| Artefacto | Valor SCL | SHA-256 |
|---|---|---|
| Original | `T#5S` | `6980320AA4163C9830A1355B8CC40368CE5ED3ABE5CB4C74FF00B8F655DBF438` |
| Modificado | `T#10S` | `649FF8162E9B813C78BAF86AF4C1C733F355873F635B54E18474491FD6BC42A6` |
| Tras reapertura | `T#10S` | `649FF8162E9B813C78BAF86AF4C1C733F355873F635B54E18474491FD6BC42A6` |
| Restaurado | `T#5S` | `6980320AA4163C9830A1355B8CC40368CE5ED3ABE5CB4C74FF00B8F655DBF438` |

**Limitación:** los hashes coincidentes demuestran identidad de esos archivos, no por sí solos que el estado del TIA Portal actual o del proyecto original sea el mismo. El informe P2-C advierte que la fixture histórica **no tiene manifiesto canónico** y no está autorizada para nuevas escrituras por los runners de fixtures; no se ha creado un manifiesto retroactivo.

**Aceptación global:** el último estado narrado en README/R21 es `accepted=false`; D1 no ha ejecutado el flujo que determina actualmente ese indicador. En particular, no se han probado HMI ni descargas físicas. El hecho de tener WinCC Runtime V20 instalado **no convierte la HMI en aceptada**.

## 5. Licencias, materiales de tercero y advertencias de publicación

- Comprobación actual `git ls-files`: las carpetas `npatel-*` y `orsin-wincc-games` solo llevan `FICHA.md` propio; no contienen proyectos ni binarios externos versionados.
- El [inventario de licencias](../../50-examples/LICENCIAS.md) y [NOTICE](../../TIA-Claude_Portable/docs/NOTICE-THIRD-PARTY.md) describen la falta de licencia declarada de los dos repositorios de terceros. Su presencia pública en GitHub **no equivale** a permiso general de copiar/redistribuir. Véase [GitHub Docs](https://docs.github.com/es/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository).
- Los snippets Siemens tienen una [licencia específica de Siemens](https://github.com/siemens/tia-portal-openness-code-snippets/blob/main/LICENSE.md), no MIT genérica; se corrigió el NOTICE.
- `ADR-005-git.md` contiene todavía la afirmación histórica errónea de que los proyectos npatel/Orsin son MIT. **No usar esa frase como autorización de publicación**: el ADR está modificado en el worktree ajeno. La corrección se ha dejado documentada para reconciliar en D5 sin sobrescribir cambios.
- El historial Git puede conservar material retirado; verificar su alcance y decidir tratamiento con el usuario en D5. **No** hacer `git filter-repo`, force-push, borrado de historiales ni redistribuir material de clientes por efecto colateral de DOC-V2.

## 6. Rectificaciones pendientes en archivos ocupados

Estos puntos están **identificados pero no editados** en D1. Resolverlos después de comprobar de nuevo Git y quién está trabajando en esos ficheros.

1. **`AGENTS.md` (P1):** mantiene snapshots de V19 Runtime/V20 requerido y otras afirmaciones históricas; anotar la fecha explícita junto a ese contenido y enlazar este snapshot de 2026-11-12, sin tocar barreras F/Safety ni instrucciones de PLC físico. La frase breve «PLCSIM: libre» necesita aclarar que es libertad de confirmación humana adicional, **no** exención de gates ni de validación de target.
2. **`ADR-005-git.md` (P1):** su afirmación MIT para npatel/Orsin no se sostiene. Mantener historia con fe de erratas fechada o ADR sucesor, no sobrescribir sin más el registro de decisión.
3. **`docs/tia/08…`, `docs/tia/09…` y README CLI (P1):** describen fase de 15 comandos y registro de 79 verbos/13 dominios; el código no consolidado de integración contiene 87/14. El texto también debe explicitar que el CLI actual **prohíbe descargar**, aunque la operación figure declarada como capacidad. No publicar una matriz como si 87/87 fueran operaciones live verificadas.
4. **`CLAUDE.md` + `AGENTS.md` (P2):** la única diferencia textual entre worktrees es un bloque GitNexus agregado a ambos en integración. No es una divergencia del contrato de seguridad previo. Evaluar su titularidad, duplicación y frescura antes de consolidar en D4/D6.
5. **Instalación/paquete (P1 de reproducibilidad):** el paquete portable y la CLI tienen caminos diferentes; una instalación local con binarios ignorados por Git no prueba un clon limpio. D3 probará la ruta exacta e indicará las dependencias externas.

**Condiciones de no intervención:** ninguno de los documentos anteriores se ha tocado si figuraba modificado o no rastreado por trabajo concurrente. Las correcciones quedan especificadas en la matriz para tratarse sin perder trazabilidad.

## 7. Uso recomendado por fases

- **D2:** incorporar rutas de lectura hacia las páginas correctas sin crear otro estado canónico; no publicar enlaces a archivos locales no integrados sin indicar su carácter provisional.
- **D3:** instalación y mock desde clon limpio; diagnosticar Runtime V20 sin inferir licencia/aceptación.
- **D4:** sustituir cifras y afirmaciones de CLI con referencia auto-verificable al catálogo real y a las barreras; revisión AGENTS/CLAUDE con dueño identificado.
- **D5:** clasificación de informes históricos, licencias, ADR-005 y la frontera público/privado.
- **D6/D7:** reparar enlaces antiguos y añadir controles que detecten estos errores antes de repetirlos.

Este documento **no debe interpretarse como permiso para ejecutar cambios PLC, operar en producción o conectar a TIA Portal**. Cualquier decisión de modificar hardware requiere el procedimiento específico y las autorizaciones vigentes.
