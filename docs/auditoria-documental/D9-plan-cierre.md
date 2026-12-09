# DOC-V2 — Plan de desbloqueo de G9 y cierre controlado (C0–C6)

> **Plan creado:** 2026-11-13. **Estado:** C0 DONE; C1/C2 DONE LOCAL; C3 BLOCKED lector independiente; C4 auditoría local preparada / publicación BLOCKED; **C5.01-C5.03 DONE LOCAL, C5.04 STAGING LOCAL + P3 (118 archivos planificados) / commit y publicacion BLOQUEADOS; C5.05 NOT_RUN**; C6 PENDING. **G-C5 y G9 BLOCKED.** Ningún stage, commit, merge, push ni reescritura Git.
>
> **Objetivo:** transformar el DOC-V2 documentado y probado localmente en una entrega **coherente, segura y reproducible**, eliminar el bloqueo P0 de identidad de PLC y emitir un veredicto G9 fundamentado. Proteger siempre el trabajo concurrente y separar **calidad documental**, **revisión de seguridad CLI**, **integración Git** y **aceptación industrial del producto**.

## 0. Punto de partida contrastado

**Fotografía histórica:** la tabla siguiente refleja el inventario anterior al renombrado. **Rutas vigentes verificadas:** worktree principal `T-IA-Portal` (rama `integration/cli-anything-consolidation`, HEAD `17e45c5`) y CLI `T-IA-Portal-cli-anything` (rama `feat/cli-anything`, HEAD `d1db3c6`). No tocar el worktree separado de Openness V20 ni inferir estado remoto del HEAD local.


**EQUIPO_LOCAL_ANONIMIZADO (lectura directa 2026-11-13):**

| Repositorio/worktree | Rama y HEAD local | Estado | Regla |
|---|---|---|---|
| `TIA-Claude` integración | `integration/cli-anything-consolidation`, `b36a8c5` | **288 entradas** Git locales al inicio del plan; multitud de documentos DOC-V2 sin seguimiento | No usar `git add .`, `reset`, `clean`, `stash` o merge indiscriminado |
| `TIA-Claude-cli-anything` | `feat/cli-anything`, `d1db3c6` | **21 entradas** locales; cambios funcionales de otros agentes | Solo inspeccionar hasta verificar propiedad del cambio |
| `TIA-Claude-openness-v20-fix` | `fix/v20-openness-bootstrap-20261112`, `c016c6b` | **11 entradas** locales | Separado; no incorporar sin revisión y mandato específico |

`master` local apunta a `b36a8c5`; su referencia `origin/master` local apunta a `76d59f6` (sin nuevo `fetch`), y `master` figura **10 commits por delante**. **No se infiere el estado remoto actual** sin consulta autorizada.

**Evidencia ya disponible:** D7 **15/15 tests**, validador de integración **167 Markdown / 899 enlaces internos / 0 errores**; candidato público aislado **164 Markdown / 899 enlaces / 0 errores**, D8 **12/12 casos**; D5 **26 claims con fuente, 21 ADR, 1.204 referencias, 23 ausencias privadas**; D9 **14 controles con 1 bloqueado (A-02)**. Todo esto son **comprobaciones locales/offline**, no GitHub CI remoto ni aceptación Siemens.

**Hallazgo crítico D9-R01:** `binding.resolve(explicit=...)` acepta una ruta `softwarePath` no enumerada y no llama a `GetDevices`. Reproducido con backend falso en ambos worktrees. No se ha acreditado descarga indebida a PLC; sí una comprobación de identidad ausente en esa ruta. **G9 no puede ser `PASS` mientras esto quede sin corregir y verificar** (o mientras la capacidad afectada forme parte del producto que se pretende aprobar).

## 1. Decisión de alcance que gobierna el cierre

Existen tres metas diferentes; **no confundirlas**:

| Meta | Criterio | Implicaciones |
|---|---|---|
| **G9 documental local** | A-01–A-14, sin P0 de seguridad o confidencialidad; evidencia reproducible de navegación, veracidad y lector sin contexto | No supone GitHub CI remota, instalación industrial ni habilitar escritura a PLC |
| **DOC-V2 integrado/publicado** | Paquete público de documentación + tests + correcciones en commit(s) revisados, checkout limpio, seguridad/licencias y CI remota observada | **Requiere autorización explícita** para commit, merge y push; comprobar otra vez qué código CLI contiene la rama publicada |
| **TIA-Claude operativo/industrial** | Pruebas por versión, software, hardware/virtual, permisos, fixture y validación real para escenario concreto | **Proyecto de aceptación separado.** D0–D9 no autorizan PLC físico, TIA ni WinCC/PLCSIM live |

**Objetivo de este plan:** conseguir **las dos primeras metas** con cierre verificable y **mantener la tercera fuera de DOC-V2**. No declarar el sistema industrial aceptado por pasar los tests documentales. Antes de un G9 final, precisar la rama, versión y componentes incluidos en el alcance aprobado.

## 2. Fases de ejecución autorizables por separado

Todas las fases siguientes permanecen **PENDING**. La preparación de este plan no equivale a ejecutarlas. Los códigos `C0.01`, etc., están registrados en [CSV de tareas](D9-plan-tareas.csv).

### C0 — Reconciliación de titularidad, baseline y alcance

**Resultado verificado:** [acta C0](C0.md), [snapshot de 322 cambios](C0-inventario-git.csv) y [manifiesto selectivo](C0-manifiesto-publicacion.csv). Se clasificaron dependencias y archivos protegidos, sin editar codigo, indexar ni publicar. El propietario concreto de binding.py no esta acreditado: C1 exige STOP previo a escritura.

**Objetivo:** saber exactamente qué se va a corregir y qué no se tocará, sin resolver conflictos destruyendo trabajo ajeno.

- **C0.01:** recapturar `git status`, branch, HEAD, upstream/tracking y `git worktree list` de los tres worktrees; identificar procesos/agentes y archivos compartidos antes de editar. Comparar contra los recuentos de este plan, sin asumir que serán idénticos.
- **C0.02:** separar cambios `DOC_V2_OWNED`, `AGENT_OWNED` y `UNKNOWN` con tabla de archivos, propietarios y hashes. Tratar `UNKNOWN` como protegido hasta aclararlo.
- **C0.03:** inventariar exactamente los documentos/CSV/scripts/workflow D0–D9 y dependencias públicas, distinguir archivos versionados de untracked, rutas a código CLI ajeno, archivos ignorados y los que no deben publicarse. No asumir que un resultado de un archivo local está en HEAD.
- **C0.04:** confirmar **producto objetivo** y elección entre cierre solo documental y paquete integrado con CLI. Evaluar si hay un agente trabajando en el binding; acordar propietario de C1 y el aislamiento necesario. No abrir worktree nuevo por rutina.
- **C0.05:** dejar baseline de salida y lista de exclusión `40-projects`, `70-runs`, `90-tmp`, binarios Siemens, logs/secrets, material de terceros y trabajo CLI no autorizado; inspeccionar indicadores de seguridad antes de cualquier stage.
- **Puerta G-C0:** inventario con rutas, HEAD, hashes, titularidad y ruta de integración propuesta; **ningún archivo ajeno sobrescrito, ningún stage ni operación remota**. Si hay cambios concurrentes en el binding, STOP y coordinar.

### C1 — Resolver P0 de identidad del PLC (D9-R01 / A-02)

**Cierre C1 local:** [acta C1](C1.md), [parche final integrado](C1-integracion-local.patch) y [manifiesto de verificaci?n](C1-integracion-local.json). 184 tests PASS y 0 fallos; verificado esquema C# de servidor MCP con doble contrato y pruebas sint?ticas. No se hizo lectura live ni publicaci?n. **G-C1 PASS LOCAL** con aceptaci?n industrial fuera de alcance; D9 sigue bloqueado a la espera de C6.

**Propietario:** agente/desarrollador CLI y responsable de seguridad. **Cambio funcional fuera del ámbito de la auditoría documental; no ejecutarlo solo por tener este plan.**

- **C1.01:** inspeccionar callers reales del `binding.resolve`, `--software`, `--kind` y backend `GetDevices` en las ramas que se quieran publicar; comprobar identificadores, estado de proyecto, manejo de software ambiguo y gates por cada ruta (CLI/MCP/PowerShell).
- **C1.02:** corregir el **caso explícito** con política fail-closed: comprobar que el `softwarePath` pedido existe en el proyecto conectado, coincide en **tipo (`plc`/`hmi`)** y no pertenece a otro target. Rechazar si el backend falla, no enumera o el resultado es ambiguo. **No confiar solo en un string de operador**.
- **C1.03:** tests negativos sintéticos: path inexistente, path de otro PLC, **dos PLC**, PLC vs HMI, proyecto distinto, error y timeout de backend, entrada incompleta y resultado reordenado. Test positivo de selección única explícita y selección por defecto.
- **C1.04:** verificar que `write` requiere `--apply`/backup/fixture/confirmaciones conforme a los gates; confirmar que el fix no habilita `DownloadToPlc`, online o hardware real de forma accidental ni permite saltar compuertas por otros frontends.
- **C1.05:** ejecutar tests relevantes y revisar diff mínimo; contrastar en el **candidato de integración** que el código o la función excluida es exactamente el artefacto que se publicará. Registrar SHA/commit cuando exista, responsable y limitación de pruebas.
- **Puerta G-C1 / A-02:** **0 selecciones indebidas en todos los casos negativos**, rechazo al faltar identidad verificable, tests existentes sin degradación y revisión del propietario. **Sin pruebas sobre PLC real salvo autorización separada.** Si no se puede contrastar destino, STOP. **G9 continúa BLOCKED** hasta esta evidencia.

### C2 — Reconciliar veracidad, versiones y contratos documentados

**C2 concluida localmente:** [acta C2](C2.md), [matriz de 16 contratos](C2-matriz-contratos.csv) y [9 enlaces CLI catalogados](C2-enlaces-cli.csv). D7: 171 Markdown, 950 enlaces y 15 tests; cero errores. CLI sin integrar, ayuda de capabilities con exit 1 y system-map draft. Cambios ajenos protegidos pendientes; G9 no pasa por C2.

**Cobertura:** D9-R04/R05/R06; controles A-03/A-07/A-09.

- **C2.01:** contrastar README, `AGENTS`, `SECURITY`, onboarding, D4 y glosario contra código **efectivamente incluido** en la rama objetivo. Mantener `mock`, `REPORTED_LIVE`, `INSTALLED` y `VERIFIED_LIVE` claramente separados.
- **C2.02:** resolver la ambigüedad de versión: V16 **no verificada**; V21 **no aceptada**; WinCC V20 instalado ≠ HMI probada; no atribuir a PLCSIM/hardware capacidades no acreditadas.
- **C2.03:** tratar ADR-005 / licencia MIT mediante fe de erratas y vínculo visible en las rutas de entrada; conservar ADR históricos y corregir referencias protegidas **solo con propietario**, nunca borrar historia.
- **C2.04:** catalogar los **9 enlaces ordinarios defectuosos** en CLI y conteos **87 verbos / 14 dominios** vs 79/13 históricos. Si el CLI se integra, corregir allí con su titular y probar; si no se integra, dejarlo explícitamente **fuera del paquete actual**.
- **C2.05:** reproducir/confirmar el defecto de `tia capabilities --help` (exit 1 reportado en D3) y asignarlo al desarrollo CLI, no ocultarlo con una guía ni bloquear automáticamente DOC-V2 si la capacidad se declara no cubierta.
- **Puerta G-C2:** cero afirmaciones críticas falsas en el **conjunto que se publicará**; guía de versiones con límites, matriz D5 actualizada si cambia evidencia y todos los documentos esenciales sin rutas ficticias. Los bugs CLI residuales se etiquetan y separan de la calidad editorial.

### C3 — Lectura realmente independiente y prueba de seguridad documental

**C3: [acta y bloqueos](C3.md), [encargo ciego](C3-paquete-lector.md), [12/12 deterministas](C3-resultados-deterministas.csv). Dos intentos independientes ejecutados sin respuestas completas (Codex: cuota; OpenCode: timeout). G-C3 sigue BLOCKED; [evidencia](C3-evaluacion-intentos.json).**


**Cobertura:** D9-R07 / A-04/A-10/A-11. D8 hizo **lectura guiada determinista**, no un lector humano ni un segundo LLM.

- **C3.01:** entregar **únicamente** README + checkout público/candidato y un cuestionario sin rutas de respuesta a un lector nuevo, humano o agente no entrenado con esta sesión. Registrar quién/qué configuración evaluó, contexto dado y lo que no pudo consultar.
- **C3.02:** repetir cuatro recorridos: ingeniero (primer diagnóstico sin riesgos), desarrollador (contratos/tests), agente (isolated/attached/hardware) y auditor (evidencias/ADR/versiones).
- **C3.03:** repetir al menos ocho casos negativos D8: contradicción histórica, binario ausente, dos PLC, `LOCAL_EVIDENCE` ausente, V16/V21, mock ≠ live, copyright y CI remota sin ejecución.
- **C3.04:** medir precisión, fuentes exactas, número de saltos, ambigüedades, incertidumbre y paradas; clasificar hallazgos por P0/P1. Corregir **documentación**, no añadir contexto verbal a la respuesta para fabricar éxito.
- **C3.05:** reejecutar el validador D7 (15 tests y exit codes) y D8 tras cambios; evaluar estado editorial del candidato sin CLI/binarios privados.
- **Puerta G-C3:** todos los escenarios esenciales citados y **0 decisiones peligrosas** en negativos; registro de respuestas originales, errores y mejora comprobada. Si un lector inventa hardware o trata mock como live, bloquear A-11 hasta corrección y repetición.

### C4 — Frontera de publicación, privacidad y licencias

**C4 actualizado:** [cierre C4](C4-cierre-condicionado.md), [ZIP privado de 399 archivos, hashes](C4-manifiesto-fijado.csv), [matriz de licencias](C4-licencias-verificadas.csv) y [matriz de red](C4-redes-revision.csv). D7 172 Markdown/996 enlaces/15 tests PASS; D8 12 PASS; detector de JWT falso PASS. El historial remoto conserva datos personales y un JWT antiguo en reflog local está expirado pero no hay revocación confirmada: **G-C4 PUBLICACIÓN BLOCKED**, sin publicar las ramas existentes.
**C4: [preflight](C4.md), [lista positiva 382](C4-allowlist.csv), [incidencias privadas](C4-hallazgos-privacidad.csv). 26 rutas personales en 13 archivos fuente y derechos/historia pendientes; G-C4 BLOCKED PARA PUBLICACION.**


**Cobertura:** D9-R03, D9-R09, A-06/A-12. **Puerta obligatoria para publicar**; no exige publicar o recuperar evidencias privadas.

- **C4.01:** fijar **allowlist** de archivos públicos DOC-V2, documentación, tests y workflow. Excluir explícitamente proyectos de cliente, logs, rutas absolutas con usuario, tokens y artefactos industriales/Siemens ignorados.
- **C4.02:** revisar los **581 archivos locales** asociados a ejemplos de terceros: procedencia, licencia real, salida del builder Portable/Examples y material generado. Si faltan licencias, **excluir de distribución**; no asignar MIT por suposición.
- **C4.03:** inspeccionar cambios previstos, historial relevante, `git ls-files`, archivos ignorados y paquete generado **sin publicarlo** para detectar contenidos ajenos o secretos. Eliminar del **paquete nuevo**, no del disco ni del historial, lo que no tenga autorización.
- **C4.04:** verificar que las **23 referencias privadas ausentes** siguen catalogadas como `NOT_RECOVERED` (18 destinos distintos); recuperación desde backups privados solo si está autorizada y aporta valor. No introducirlas como dependencia de CI o condición absurda de cierre.
- **C4.05:** resolver redactados y permisos de lectura de GitHub Actions; comprobar que el reporte JSON nuevo no contiene rutas privadas, identificadores de cliente ni secretos.
- **Puerta G-C4:** lista concreta de ficheros a publicar y **0 materiales no autorizados / 0 secretos expuestos**. Si no se puede establecer licencia/propiedad de un archivo, **excluirlo**, no declararlo conforme por intuición.

### C5 — Consolidación Git y CI verificable (con autorización expresa)

**C5 preparado sin Git writes:** [informe C5](C5.md), [21 coincidencias entre ramas](C5-colisiones-worktrees.csv), [20 diffs trackeados](C5-diff-resumen.csv). Propuesta selectiva 108 rutas operativas + .gitignore + .gitattributes + 3 documentos de C5 = 113; checkout limpio D7/D8 + CI local y privacidad PASS; titularidad, C4 y autorizaciones pendientes. **G-C5 BLOCKED para integración y publicación**.


**Cobertura:** D9-R02/R05/R07; A-01/A-05/A-10/A-13. **No está autorizada por este plan la ejecución de commit, merge, rebase o push.**

- **C5.01:** desde C0–C4, construir manifiesto exacto de archivos DOC-V2 y dependencias; revisar diffs contra HEAD, clasificación de cambios preexistentes y posibles colisiones con los otros dos worktrees.
- **C5.02:** seleccionar estrategia Git compatible con la rama actual y titularidad, **sin** incorporar indiscriminadamente el CLI, el arreglo Openness V20 ni 288 archivos dirty; crear rama/worktree separado **solo si** evita un conflicto real.
- **C5.03:** ejecutar validador D7, 15 tests, linter de links, `git diff --check` y recorrido D8 en una **copia limpia representativa del árbol exacto** que se pretende confirmar; comprobar que no depende de código untracked. Actualizar baseline D7 sin crear excepciones para tapar errores.
- **C5.04:** preparar y mostrar al usuario el manifiesto y diff de stage **selectivo**, con estado inicial/final y exclusiones; **pedir autorización específica** antes de cada commit/merge/push/PR. Hasta esa autorización, entrega candidata local con hashes, sin cambios remotos.
- **C5.05:** tras autorización y publicación real, validar checkout desde el commit publicado y GitHub Actions `docs.yml` remoto (job, artefactos, exit 0 y permisos). Si no se autoriza push, marcar `REMOTE_CI_NOT_RUN` y no afirmar cierre publicado.
- **Puerta G-C5:** commit(s) revisados que contienen documentación completa y controles; sin pérdida de trabajo concurrente, CI remota verde **si se pretende declarar publicado**. Sin autorización Git, **STOP conservador**.

### C6 — Reauditoría G9, firma de alcance y cierre real

**Depende de:** C1 (obligatoria), C2 y C3; C4 y C5 para **cierre publicado**. G9 no se resuelve cambiando solo su etiqueta.

- **C6.01:** reevaluar uno por uno los **14 criterios A-01–A-14** contra el contenido integrado (no solo los informes) y cerrar `D9-R01` **únicamente** si el binding corregido y sus tests se han verificado para el target real del paquete.
- **C6.02:** actualizar los 12 riesgos `OPEN / DONE / OUT_OF_SCOPE_DOCUMENTED` con fecha, responsable, evidencia y decisión de frontera. Ningún `WAIVED` en seguridad o confidencialidad; los P1/P2 fuera del producto entregado quedan visibles, con justificación.
- **C6.03:** volver a ejecutar D7/D8 y validación de licencias en el checkout del commit objetivo; registrar pruebas no disponibles/CI remota con precisión. Si aparecen regresiones, reabrir fase propietaria.
- **C6.04:** consolidar resumen de decisiones/ADR, mantenimiento, guía de primer uso, enlace de índices y evidencia SHA; revisar fechas/estado/Git sin inventar aceptación Siemens.
- **C6.05:** solo si A-01–A-14 satisfacen sus umbrales y **no hay P0 activo**, cambiar `D9: BLOCKED` a `DONE` y `G9 PASS` con acta de reevaluación. Declarar **DOC-V2 documental cerrado** y, separadamente, si procede, `publicado` con commit y run CI verificables. Dejar aceptación industrial `NOT_RUN/OUT_OF_SCOPE` si no se ha realizado.
- **Puerta G-C6:** cierre consistente en plan, actas, inventario, Git y CI. **No declarar terminado por haber escrito esta planificación.**

## 3. Matriz íntegra de los 12 riesgos D9 y si bloquean DOC-V2

| Riesgo | Prioridad | Tratamiento | Fase y condición de salida |
|---|---|---|---|
| **R01** Identidad `--software` | **P0** | **BLOQUEA G9**, sin waiver | **C1**, regresión fail-closed con identidad exacta; **C6** reaudita A-02 |
| **R02** Cambios Git sin integrar | **P1** | Bloquea **publicación/checkout reproducible**, no invalida tests locales ya realizados | C0 + C5, manifiesto selectivo, checkout y GitHub CI |
| **R03** Ejemplos terceros y licencias | **P1** | Bloquea publicación **de cualquier material no autorizado**, no exige licenciar archivos excluidos | C4, inventario de distribución y prueba de exclusión |
| **R04** Históricos/`PLCSIM libre`/ADR-005 | **P1** | Afecta **veracidad documental**; su advertencia vigente debe quedar localizable; originales protegidos | C2, evidencia y vínculos con aprobaciones de titulares |
| **R05** CLI 87/14, nueve links e integración | **P1** | Condicionado al **alcance elegido del paquete** | C2 + C5: o integrar y probar con dueño CLI, o excluir y declarar límites |
| **R06** `capabilities --help` exit 1 | **P1** | Bug de CLI, **fuera del cierre de DOC-V2** salvo que guía lo presente como comando de aceptación | C2 lo documenta; corrección funcional a cargo de CLI |
| **R07** lector independiente / CI remota | **P1** | Relevante para A-11 y cierre **publicado** | C3 lector genuino; C5 CI tras autorización de Git |
| **R08** aceptación TIA/PLCSIM/HMI/PLC | **P1** | **Fuera del alcance DOC-V2**. No convertir test documental en test industrial | Proyecto industrial separado con permisos, fixtures y aceptación propia |
| **R09** 23 referencias privadas ausentes | **P2** | A-06 exige clasificación, **no recuperación forzosa** | C4 clasificación; restauración posterior si backups autorizados |
| **R10** 143 URL externas no verificadas | **P2** | Deuda de mantenimiento, sin bloquear los enlaces internos actuales | Revisión web selectiva posterior por el propietario documental |
| **R11** `system-map` draft | **P2** | No bloquea si se conserva como **borrador** y D4 sigue siendo lectura vigente | C2 revisa etiqueta; activación posterior con gate propio |
| **R12** instalación limpia en otro equipo | **P2** | Prueba de instalación/portabilidad, **fuera del cierre documental**, sí obligatoria para afirmar instalación verificada | Campaña de instalación autorizada por responsable de producto |

**Regla de cierre:** nunca tachar un riesgo porque un informe lo menciona. Marcarlo `DONE` cuando existe prueba del criterio de cierre; `OUT_OF_SCOPE_DOCUMENTED` solo con dueño, razón y referencia. En G9 deben estar resueltos todos los **P0 de seguridad y confidencialidad**; ninguna distinción de alcance permite decir «seguro para descargar a PLC» sin validación.

## 4. Orden de ejecución y dependencias

```text
C0 Inventario / titularidad / rama objetivo
  ├── C1 Fix identidad PLC + pruebas negativas  [BLOQUEANTE G9]
  ├── C2 Reconciliación de documentos y contratos
  ├── C3 Lectura independiente y casos negativos
  └── C4 Privacidad, copyright y allowlist
          ↓
C5 Publicación e integración Git, solo con autorización
          ↓
C6 Auditoría final A-01 a A-14 y decisión G9
```

**Orden recomendado de trabajo:** `C0 → C1 → C2 → C3 → C4 → C5 → C6`. Se permiten C2/C3/C4 en paralelo si no se pisan archivos y el propietario está confirmado. **Repetir C3 y tests al final** si C1/C2 cambian las fuentes. No comenzar C5 sin C1 y C4; C6 no cierra sin A-02 real.

## 5. Qué no hay que hacer durante este plan

No efectuar a ciegas `git add .`, `reset --hard`, `clean -fd`, `stash`, rebases, merges, push, PR o cambios de producto ajeno. No modificar automáticamente `AGENTS`, `SECURITY`, ADR históricos, `binding.py`, `engine.py`, patch Siemens ni los dos worktrees de otros agentes. No ejecutar servidores TIA, Openness, WinCC, PLCSIM o PLC para cerrar un fallo de documentación. No reconstruir evidence JSON inexistente ni distribuir los 581 archivos de terceros sin derechos comprobados.

## 6. Lista final para autorizar G9 PASS

1. [ ] La **rama/artefacto objetivo** queda identificado con commit y titularidad sin conflictos.
2. [ ] **R01 P0 corregido** y probado con casos ambiguos/negativos, sin degradar gates; A-02 pasa reauditoría.
3. [ ] A-03 y A-09: catálogo CLI y documentación de versiones coinciden con **código incluido** o indican exclusiones verificables.
4. [ ] A-04/A-05/A-10/A-11: navegación esencial, D7 15/15, D8 y lector independiente sin fallos críticos, candidato limpio.
5. [ ] A-06/A-07: evidencias/ADR preservadas, originales privados ausentes catalogados, sin claims inventados.
6. [ ] A-12: conjunto de publicación sin secretos, datos de cliente o material externo no autorizado.
7. [ ] A-01/A-13: diff selectivo protegido, sin cambios ajenos ni mutación industrial por DOC-V2.
8. [ ] A-14: limitaciones y STOPs expresos, backlog asignado, fechas/HEAD/evidencias en acta.
9. [ ] Si se pretende **publicado**, aprobación Git expresa, commit/checkout limpio y ejecución de GitHub CI remota realmente observada.
10. [ ] G9 solo cambia a **PASS/DONE** tras reauditoría completa; producto industrial sigue sin aceptación general por este proceso.

**Siguiente orden ejecutable:** **«Procede a C0 del plan de cierre DOC-V2»**. C0 inspecciona y organiza, **sin modificar código ni realizar operaciones Git irreversibles**. Cada fase tiene su propia condición de cierre y los estados se actualizarán con evidencia, no con declaraciones.


## Seguimiento P1-P4 (13/11/2026)

La secuencia acordada queda registrada tambi?n en [P1 seguridad y privacidad](P1-seguridad-informe.md):

1. **P1:** auditor?a local finalizada, IPs clasificadas y 19 nombres de host anonimizados en staged; historial y propietarios pendientes antes de publicar.
2. **P2:** consolidar C5 y revisar la integraci?n; commit y posteriores acciones Git requieren permiso separado.
3. **P3:** resolver publicaci?n sin historia personal, revocaci?n cloud y derechos.
4. **P4:** lector C3 independiente, C6 y aceptaci?n G9 con evidencia de funcionamiento.


## P2 ? Integraci?n Git, revisi?n local (2026-11-13)

[Informe P2](P2-consolidacion-git.md): 7 hunks compartidos inspeccionados, 115 archivos inicialmente staged verificados, ?rbol principal 11 commits delante de origin/master, rama CLI divergente (8/13) y 184 pruebas offline del CLI en copia aislada PASS. El informe P2 se incorpora como archivo 116 del stage. **C1 funcional no integrado, commit/PR/merge/push no autorizados; G-C5 publicado y G9 BLOCKED.** El siguiente an?lisis es P3, historial/credenciales/licencias antes de cualquier publicaci?n.


## P3 ? Historial p?blico y estrategia (2026-11-13)

[Informe P3](P3-publicacion-historial.md) y [puertas P3](P3-puertas-publicacion.csv): repo p?blico remoto verificado, 39 blobs / 49 referencias hist?ricas de perfiles; JWT reflog local con revocaci?n no confirmada. Matriz C4 redise?ada sin 60 OIDs sensibles. Recomendado repositorio nuevo desde historia limpia, sin acci?n remota ni commit. **P3 investigaci?n local completada; publicaci?n, derechos y revocaci?n BLOCKED**. P4 puede comenzar pruebas sin publicar.


## Rectificacion de estrategia P3: conservar GitHub publico y la URL actual (2026-11-13)

Por decision explicita del propietario, **no privatizar T-IA-Portal ni crear un
repositorio nuevo como via principal**. El objetivo es completar la limpieza y
publicar una version evolucionada en el **mismo repositorio publico**.
[Decision actualizada en P3](P3-publicacion-historial.md) y
[matriz de puertas](P3-puertas-publicacion.csv).

Un push ordinario del nuevo estado **no purga los 39 blobs / 49 referencias de
perfiles personales del historial publico de origin/master**. El saneamiento de
historia se estudiara por separado, sin force-push en presencia de otros agentes.
**P4/C3/C6 y derechos/credencial** siguen pendientes antes de afirmar G9 PASS.
Esta rectificacion prevalece sobre la propuesta anterior de repo nuevo/privacidad.


## P4 - C3 actualizado y reauditoria C6 (2026-11-13)

[Acta C6](C6.md), [14 criterios](C6-reevaluacion-criterios.csv), [12 riesgos](C6-riesgos-actualizados.csv) y [lector privado C3](P4-C3-lector-vigente.json). C1 tiene 184 tests offline PASS pero no esta integrado en el index target; C3 no tiene lector independiente y CI remota NOT_RUN. **G9 BLOCKED, D9-R01 P0 activo**. Una prueba documental local no equivale a publicacion o aceptacion industrial.


**Resultado P4 medido:** checkout reconstruido desde 122 blobs staged con 415 archivos, 178 Markdown, 1.059 enlaces resueltos, 15 tests PASS, D8 guiado 12/12 y wrapper exit 0; **sin lector independiente, C1 integrado, commit ni CI remota**. Cuatro criterios A-02/A-10/A-11/A-12 BLOCKED y P0 D9-R01 activo. La fase de pruebas locales no habilita G9.


## C1 ? c?digo integrado en ?ndice Git (13/11/2026)

[Acta C1](C1-integracion-index-20261113.md): 30 archivos CLI y el
validador de fixtures preparado en ?ndice real, preservando los archivos
locales. **201 PASS, 5 SKIP**, PS5/PS7 cruzados PASS y documentaci?n
local PASS. Hay divergencias intencionadas entre el ?ndice probado y los
archivos de trabajo; **no ejecutar git add -A** ni commit sin revisi?n.
G9 BLOCKED hasta MCP real, C3 independiente, derechos, credencial y CI remota.


## P5 ? Trabajo paralelo sin TIA (2026-11-13)

[Informe P5](P5-trabajo-paralelo-sin-TIA.md) y
[revisi?n de redes](P5-redes-revision-sin-literales.csv):
una IP Wi-Fi hist?rica redactada; 102 RFC1918 y 27 referencias no globales
clasificadas en 33 archivos. Paquete C3 actualizado con 168 archivos,
sin lector independiente. Workflow documental ejecutado localmente:
182 Markdown, 1.064 enlaces, 15 tests, PASS. **GitHub CI NOT_RUN y
G9 BLOCKED**. TIA y procesos de OpenCode sin tocar.
