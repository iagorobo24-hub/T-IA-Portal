# DOC-V2 — Plan maestro de auditoría, saneamiento y mantenimiento documental

> **Proyecto:** TIA Portal Agéntico / TIA-Claude\
> **Versión del plan:** 1.0 · **Fecha de creación:** 2026-11-12\
> **Estado:** D0 DONE (2026-11-12, G0 PASS); D1 DONE (2026-11-12, G1 PASS con P1/P2 pendientes protegidas); D2 DONE (2026-11-12, G2 PASS de navegación local); D3 DONE (2026-11-12, G3 PASS documental); D4 DONE (2026-11-12, G4 PASS documental); D5 DONE (2026-11-12, G5 PASS documental); D6 DONE (2026-11-12, G6 PASS documental en integración); D7 DONE (2026-11-12, G7 PASS local; CI remota NO RUN); D8 DONE (2026-11-12, G8 PASS documental de protocolo reproducible, sin humano/LLM independiente); D9 AUDITADA (2026-11-13, G9 BLOCKED por A-02 / P0 de identidad de PLC). [Acta D0](auditoria-documental/D0.md) / [Acta D1](auditoria-documental/D1.md) / [Acta D2](auditoria-documental/D2.md) / [Acta D3](auditoria-documental/D3.md) / [Acta D4](auditoria-documental/D4.md) / [Acta D5](auditoria-documental/D5.md) / [Acta D6](auditoria-documental/D6.md) / [Acta D7](auditoria-documental/D7.md) / [Acta D8](auditoria-documental/D8.md) / [Acta D9](auditoria-documental/D9.md).\
> **Alcance:** arquitectura de la información, documentación, trazabilidad, incorporación y automatización de calidad documental.\
> **Exclusiones:** cambios funcionales en TIA Portal, Openness, PLC/PLCSIM, lógica de agentes o servidores MCP; operación de hardware; reorganización Git no autorizada.\
> **Ubicación de trabajo inicial:** `docs/DOC-V2-PLAN-MAESTRO.md` del worktree `TIA-Claude` (`integration/cli-anything-consolidation`). **La rama de integración aún no equivale a una rama canónica aprobada**.\
> **Modo de trabajo:** por fases; continuar solo cuando el usuario lo solicite. Cada fase requiere evidencia y cierre explícito.

---

## 0. Cómo usar este documento

Este documento es el **contrato de ejecución** de la mejora documental. Su cometido es que otra sesión de ChatGPT, Codex u OpenCode pueda continuar con la siguiente fase sin reconstruir decisiones ni solicitar datos ya disponibles. La lista de tareas es una especificación de trabajo, **no** una afirmación de que esas tareas ya estén hechas.

**Comandos de continuidad en conversación**:

- «Inicia DOC-V2 D0» → inspeccionar el estado real y ejecutar **solo D0**.
- «Continúa DOC-V2» → revisar el registro de estado, validar el último cierre y ejecutar la **primera fase no cerrada** que sea segura y esté autorizada.
- «Pasa a DOC-V2 Dn» → ejecutar la fase solicitada; si depende de resultados ausentes, resolver las comprobaciones previas o marcar `BLOCKED` sin inventar evidencia.
- «Audita DOC-V2 Dn» → reauditar solo los entregables de esa fase, **sin modificarlos**, salvo permiso expreso.
- «Cierra DOC-V2» → ejecutar D9 únicamente si los criterios globales están cubiertos.

**Al retomar una sesión**: abrir este archivo, `README.md`, `AGENTS.md`, `SECURITY.md`, `CONTRIBUTING.md`; comprobar worktrees, HEAD, cambios sin guardar y procesos/otros agentes. Leer las actas y evidencias de las fases cerradas **antes de actuar**. No inferir el estado presente de un informe antiguo.

### 0.1. Estado de fases (registro controlado)

| Fase | Nombre | Estado | Inicio | Cierre | Informe/evidencia |
|---|---|---|---|---|---|
| D0 | Baseline, titularidad y protección | `DONE` | 2026-11-12 | 2026-11-12 | [Acta D0](auditoria-documental/D0.md) |
| D1 | Veracidad y contradicciones críticas | `DONE` | 2026-11-12 | 2026-11-12 | [Acta D1](auditoria-documental/D1.md) y [matriz](auditoria-documental/D1-matriz.csv) |
| D2 | Arquitectura de información y navegación | `DONE` | 2026-11-12 | 2026-11-12 | [Acta D2](auditoria-documental/D2.md) / [catálogo](auditoria-documental/D2-catalogo.csv) |
| D3 | Instalación y primer uso reproducible | `DONE` | 2026-11-12 | 2026-11-12 | [Acta D3](auditoria-documental/D3.md) / [matriz D3](auditoria-documental/D3-verificaciones.csv) |
| D4 | Arquitectura, contratos y referencia técnica | `DONE` | 2026-11-12 | 2026-11-12 | [Acta D4](auditoria-documental/D4.md) / [matriz](auditoria-documental/D4-matriz-contratos.csv) / [impacto](auditoria-documental/D4-impacto.csv) |
| D5 | Evidencias, decisiones y memoria histórica | `DONE` | 2026-11-12 | 2026-11-12 | [Acta D5](auditoria-documental/D5.md) / [índice de evidencias](evidencias-historico.md) / [catálogo](auditoria-documental/D5-evidencias.csv) |
| D6 | Calidad editorial y limpieza conservadora | `DONE` | 2026-11-12 | 2026-11-12 | [Acta D6](auditoria-documental/D6.md) / [mapa de enlaces](auditoria-documental/D6-enlaces.csv) / [decisiones](auditoria-documental/D6-decisiones.csv) |
| D7 | Pruebas documentales y CI | `DONE` | 2026-11-12 | 2026-11-12 | [Acta D7](auditoria-documental/D7.md) / [guia](validacion-documental.md) / [tests](../30-tools/doc_quality/tests/test_check_documents.py) |
| D8 | Aceptación con lectores/agentes sin contexto | `DONE` | 2026-11-12 | 2026-11-12 | [Acta D8](auditoria-documental/D8.md) / [rubrica](auditoria-documental/D8-rubrica.md) / [resultados](auditoria-documental/D8-resultados-despues.csv) |
| D9 | Auditoría final, cierre y mantenimiento | `BLOCKED` | 2026-11-12 | 2026-11-13 | [Acta D9](auditoria-documental/D9.md) / [criterios A-01 a A-14](auditoria-documental/D9-aceptacion.csv) / [backlog](auditoria-documental/D9-backlog.csv) / [plan C0-C6](auditoria-documental/D9-plan-cierre.md) / [mantenimiento](mantenimiento-documental.md) |

Valores admitidos: `PENDING`, `IN_PROGRESS`, `BLOCKED`, `DONE`, `WAIVED` (con motivo y aprobación), `SUPERSEDED` (con referencia). **`DONE` significa evidencia comprobada, no mera redacción**. Se actualizará esta tabla **solo al ejecutar/cerrar fases**, indicando fecha ISO y vínculo relativo al acta de esa fase; no marcar como ejecutada una fase basándose en la entrega de este plan.

### 0.2. Reglas no negociables

1. **Solo documentación y sus validadores.** Nunca modificar el funcionamiento de CLI, MCP, Openness, TIA, PLC/PLCSIM ni lógica eléctrica. Los cambios de D7 se limitan a pruebas documentales, configuración de su ejecución y CI; si alcanzan comportamiento del producto, detenerse y excluirlos.
2. **No alterar trabajo ajeno.** Comprobar Git (`branch`, `HEAD`, `status`, `worktree list`) y procesos/agentes antes de cualquier edición. No tocar modificaciones no propias, ni trabajar sobre archivos que otro agente pueda estar editando sin coordinarlo. No crear ramas/worktrees por rutina.
3. **Sin operaciones Git remotas.** No hacer commit, merge, rebase, reset, stash, `git clean`, push, PR ni despliegue sin autorización específica. Una fase puede terminar con cambios locales sin consolidar, si se describen íntegramente.
4. **Seguridad industrial:** conservar literalmente la **intención** y fuerza de los bloqueos de seguridad de `AGENTS.md`/`SECURITY.md`; no sustituirlos por instrucciones más permisivas. Ante dudas de seguridad, no simplificar.
5. **Evidencia antes que narrativa.** Clasificar toda conclusión relevante como `VERIFIED`, `REPORTED`, `INFERRED`, `ASSUMED` o `RECOMMENDED`. `VERIFIED` requiere comprobación propia en el alcance declarado; una prueba mock nunca prueba una operación live.
6. **No inventar reproducibilidad.** No anunciar instalación, compatibilidad, pruebas de TIA o descargas reales sin repetir y verificar aquello que se afirma. En este programa no se requieren pruebas funcionales live.
7. **Sin borrado apresurado.** Archivar/referenciar antes que eliminar cuando haya valor histórico o técnico. No publicar evidencias privadas ni material de clientes. No reescribir historial Git.
8. **Mínimo cambio coherente.** Preferir actualizar una fuente existente y enlazarla desde otros lugares antes de crear documentos redundantes. No imponer Diátaxis como árbol físico ni fabricar carpetas vacías.
9. **Reversibilidad.** Cada movimiento/renombre debe tener lista de afectados, reparación de referencias y verificación posterior. No renombrar rutas funcionales/configuraciones de las herramientas bajo la excusa de limpieza documental.
10. **Validación proporcional.** Aplicar pruebas estáticas y de lectura desde un clon limpio cuando sea posible; no abrir proyectos industriales ni arrancar TIA para comprobar documentos.

### 0.3. Definición común de tarea terminada

Una tarea `Dn.xx` está `DONE` solo si el acta recoge: diagnóstico y fuente; rutas exactas; operación realizada; diff o contraste; comprobación positiva y negativa si procede; resultado observado; límites; riesgo residual; persona/agente o fecha. Si no existe soporte, registrar `BLOCKED`/`NOT VERIFIED`, no redondear el resultado.

### 0.4. Entregables y ubicación

- **Plan vivo:** este archivo. Durante D0 se confirmará el destino canónico, sin moverlo mientras existan ediciones concurrentes.
- **Actas por fase:** preferentemente `docs/auditoria-documental/D0.md` … `D9.md` **solo cuando la fase comience**. No crear carpetas y actas vacías.
- **Inventarios voluminosos o datos sensibles:** rutas locales ignoradas por Git (por ejemplo, `70-runs/docs/`), acompañadas de un resumen sanitizado, fecha y mecanismo de recuperación; respetar `SECURITY.md`.
- **Estado actual breve, para lectores:** actualizar o crear una única página canónica en D1/D2 según análisis de duplicación; este plan no debe convertirse en el estado operativo del proyecto.
- **Matriz de hallazgos:** tabla en acta, con ID estable, categoría, prioridad, archivo/línea, evidencia, acción, propietario, prueba de cierre y disposición (`FIXED`, `DOCUMENTED`, `ACCEPTED_RISK`, `BLOCKED`).

---

## 1. Contexto observado antes del plan (fotografía, no estado perpetuo)

La preauditoría del **2026-11-12** encontró:

- Dos worktrees Git del mismo repositorio: `TIA-Claude` (`integration/cli-anything-consolidation`, `b36a8c5`) y `TIA-Claude-cli-anything` (`feat/cli-anything`, `d1db3c6`). **Ambos** tenían numerosos cambios locales, distintos y no consolidados. La rama `master` no debe darse por estado desplegado o único.
- En el worktree CLI se contaron **342 archivos rastreados por Git**, **143 documentos Markdown versionados**, **21 ADR** y **56 archivos de tests PowerShell**. Estos recuentos son instantáneas, no expectativas para tests futuros.
- Una inspección **estática, limitada a enlaces Markdown interpretables** encontró **228 referencias relativas no resueltas en el worktree CLI**: 219 a `70-runs/`/`90-tmp/` y 9 rutas ordinarias mal resueltas o destinos ordinarios ausentes. De esas 219, **196 se resuelven en el otro worktree y 23 no se localizaron en ninguno** (18 rutas únicas). No equivale a 228 documentos rotos ni prueba que 23 evidencias hayan desaparecido definitivamente.
- Existen referencias a distintos estados de TIA, PLCSIM Advanced, aceptación SCL, CLI y rutas MCP entre `README.md`, `AGENTS.md`, `10-kb/`, `docs/tia/` e informes de noviembre. Se deben **clasificar por fecha y alcance**, no corregir automáticamente a favor del informe más reciente.
- Existe `30-tools/tests/Test-DocumentationState.ps1` y está inventariado en `Run-WorkspaceChecks.ps1`, pero no está en la lista `CiSafe`; depende, entre otros, de `70-runs/environment/latest.json`. No afirmar que no existe validación documental.
- Las páginas `50-examples/README.md` y `50-examples/LICENCIAS.md` requieren reconciliar qué ejemplos están realmente versionados y con qué permisos; la existencia de archivos en el historial Git es una cuestión separada.
- `docs/system-map/` está declarado `draft` y basado en una instantánea anterior. El README del CLI y `tests/TEST.md` conservan resultados históricos que no equivalen al estado actual.

**Obligación D0:** volver a medir y contrastar estas cifras con el Git actual, porque pueden haber cambiado desde esta fotografía. Las rutas personales, tokens, datos de cliente y artefactos protegidos **no se copiarán** al informe público.

### 1.1. Hallazgos semilla (verificar, no asumir resueltos)

| ID | Hallazgo a contrastar | Riesgo | Fase primaria |
|---|---|---|---|
| H-01 | `README.md` presenta el proyecto principalmente como MCP/PowerShell; CLI reciente insuficientemente enlazado | Alto: onboarding engañoso | D1/D2 |
| H-02 | Aceptación PLCSIM parcial/global presentada con frases aparentemente contradictorias | Alto: sobreafirmación de validación | D1 |
| H-03 | V6/V7 de PLCSIM Advanced y otras versiones dispersas como “instaladas” | Alto: procedimientos inexactos | D1/D3 |
| H-04 | R17, R28 y documentación de TIA reflejan hitos distintos sin aclarar alcance | Alto: pruebas antiguas confundidas con vigentes | D1/D5 |
| H-05 | 219 enlaces a evidencias locales excluidas de Git; 23 no localizados en dos worktrees | Alto: trazabilidad/portabilidad | D5 |
| H-06 | 9 referencias ordinarias mal resueltas/no presentes | Medio: navegación | D6 |
| H-07 | Falta índice accesible de `00-meta/decisiones`, `docs/` y capacidades CLI | Medio: descubribilidad | D2 |
| H-08 | `AGENTS.md` mezcla contrato vigente con cronología amplia | Alto: reglas ambiguas para agentes | D1/D4/D6 |
| H-09 | `Test-DocumentationState.ps1` tiene dependencias locales y no está en CI-safe | Medio: regresiones documentales | D7 |
| H-10 | Licencias/redistribución de terceros comunicadas de forma heterogénea | Alto: cumplimiento y privacidad | D1/D5 |
| H-11 | `50-examples` puede describir material que solo existe fuera del Git limpio | Medio: onboarding reproducible | D3/D6 |
| H-12 | `docs/system-map/` refleja un snapshot y no una auditoría actual | Medio: arquitectura engañosa | D4 |

---

## 2. Estrategia general y reglas de decisión

### 2.1. Orden de autoridad (por tipo de afirmación)

| Tipo | Fuente de autoridad | Aclaración |
|---|---|---|
| Contratos de seguridad | Comportamiento real **y** política vigente de seguridad; si discrepan, no degradar la barrera | Documentar el conflicto como bloqueante; no arreglar seguridad en DOC-V2 |
| Superficie CLI | Código ejecutable, `capabilities.json`, parámetros reales y `--help` observado | Documentos y capturas no sustituyen el contrato |
| Superficie MCP | Esquemas `tools/list` y código del servidor para versión/perfil/commit concretos | No extrapolar un roster a todos los perfiles o versiones |
| Estado Git | `git status`, worktrees, HEAD, diff y remoto observado | Informe previo ≠ estado actual |
| Entorno local | Diagnóstico contemporáneo y versión instalada observada | No confundir versión compatible con instalada |
| Validación funcional | Evidencia de ejecución con alcance, resultado y readback (cuando proceda) | Mock/CI ≠ TIA live ≠ planta física |
| Arquitectura decidida | ADR aceptado y no sustituido, contrastado con la implementación | Un ADR propuesto no es decisión activa |
| Contexto histórico | Informes fechados, ADR sustituidos, trazas y planes | Mantener historia sin convertirla en estado vigente |
| Introducción/guías | Documentos canónicos derivados y enlazados a las fuentes precedentes | No pueden contradecirlas |

### 2.2. Clases documentales y tratamiento

- `CANONICAL`: referencia vigente para un tema bien delimitado; un dueño definido.
- `HOWTO`: procedimiento para una tarea, con prerequisitos, pasos, verificaciones y fallos.
- `REFERENCE`: contrato/parámetros/matrices, preferentemente obtenidos o verificables desde código.
- `EXPLANATION`: diseño, motivaciones y límites; no confundir con instrucciones operativas.
- `ADR`: decisión, contexto, alternativas, consecuencias, estado y sucesiones.
- `REPORT`: registro inmutable en contenido factual de una ejecución fechada; puede añadirse una fe de erratas fechada y enlazada, sin borrar el resultado original.
- `HISTORICAL`: útil para trazabilidad, pero no normativa/operativa.
- `LOCAL_EVIDENCE`: artefacto sensible o voluminoso no versionado; requiere índice y política de acceso.
- `CANDIDATE_FOR_REMOVAL`: contenido repetido, erróneo o abandonado; **sin eliminación hasta prueba de impacto**.

### 2.3. Decisión ante un documento sospechoso

1. ¿Es necesario para seguridad, licencias o reproducción? → conservar y reparar.
2. ¿Aporta decisión/evidencia histórica única? → clasificar histórico y enlazar el sucesor.
3. ¿Hay otro documento canónico más exacto? → convertir en resumen/enlace o marcar sustituido.
4. ¿Es generado por herramientas y regenerable? → establecer generador y procedencia; no editar manualmente sin necesidad.
5. ¿No aporta información exclusiva y ningún enlace/consumidor lo necesita? → proponer retirada con lista de referencias, reversible y verificable.
6. ¿No se puede demostrar la redundancia/obsolescencia? → `BLOCKED` o `ACCEPTED_RISK`, nunca borrar por intuición.

### 2.4. Severidad de hallazgos

- `P0 / BLOCKER`: documentación que puede inducir operación insegura, pérdida de datos, uso de hardware real, violación de licencia/confidencialidad o falsa afirmación de aceptación funcional.
- `P1 / HIGH`: comando no reproducible, contrato o versión contradictorios, evidencia esencial irrecuperable sin advertencia, guía principal engañosa.
- `P2 / MEDIUM`: índices incompletos, enlaces ordinarios rotos, duplicados, estados ADR ambiguos.
- `P3 / LOW`: estilo, orden, nomenclatura cosmética, saltos de formato sin efecto práctico.

**Prioridad:** P0 → P1 → P2 → P3; una tarea de menor prioridad no autoriza retrasar riesgos de seguridad o licencias.

### 2.5. Dependencias y posibilidad de paralelismo

Ruta recomendada: **D0 → D1 → D2 → D3 → D4 → D5 → D6 → D7 → D8 → D9**. D3 y D4 pueden prepararse en paralelo después de D1/D2 si no editan los mismos ficheros; D5 puede inventariarse desde D0, pero no reclasificar documentos operativos hasta cerrar D1. D7 puede diseñarse antes, pero su conjunto de reglas se estabiliza tras D6. D9 no puede ejecutarse antes de D8.

Las fases no requieren automáticamente merges ni commits. Si una dependencia está bloqueada por un trabajo concurrente, se puede cerrar la inspección sin edición, registrar bloqueo y continuar **solo con una tarea independiente** que no rebaje los criterios de aceptación.

---

## 3. Fases, tareas, comprobaciones y puertas de salida

## D0 — Baseline verificable, titularidad y protección de trabajo

**Objetivo:** crear una referencia reproducible del estado documental y Git, sin alterar trabajo existente. **Alcance:** solo lectura salvo el acta de D0 y su registro.

**Precondiciones:** ordenador identificado, conexión autorizada, repositorios encontrados de forma empírica y `AGENTS.md`/`SECURITY.md` leídos.

**Tareas**

- [ ] **D0.01** Identificar worktrees, ramas, HEAD, upstream/remoto y diferencias de `status --porcelain=v1`; guardar instantáneas de rutas **relativas** y hashes. Detectar si otro agente trabaja en los mismos archivos.
- [ ] **D0.02** Confirmar dónde se alojará el plan canónico, sin moverlo por rutina ni confundir `integration/cli-anything-consolidation` con `master`.
- [ ] **D0.03** Inventariar documentos rastreados, sin seguimiento e ignorados: ruta, tamaño, líneas, tipo, fecha de modificación, hash, enlaces de entrada/salida, trabajo activo y función.
- [ ] **D0.04** Construir un grafo básico de enlaces Markdown, distinguiendo ruta ausente, ancla inválida, enlace externo, dependencia fuera del repositorio y `LOCAL_EVIDENCE`.
- [ ] **D0.05** Localizar muestras de `70-runs/` y `90-tmp/` en **ambos** worktrees sin copiar datos privados ni regenerar evidencias.
- [ ] **D0.06** Inventariar los README operativos, guías de instalación, 21 ADR esperados, 31 recetas, manifests, tests documentales y scripts con documentación.
- [ ] **D0.07** Detectar copias de documentación divergentes entre worktrees (`git diff --no-index` solo donde corresponda), sin reconciliar todavía código ni parche.
- [ ] **D0.08** Definir y registrar propietario/consumidor de cada documento crítico: humano, agente, desarrollador, CI, instalador o cumplimiento.
- [ ] **D0.09** Clasificar hallazgos por severidad y proponer orden sin declarar defectos por conteos automáticos sin revisión.
- [ ] **D0.10** Capturar baseline de CI/documentación **sin escribir salidas dentro de archivos versionados**; si un test arranca TIA, crea proyectos o modifica fixtures, **no ejecutarlo**.

**Comprobaciones:** `git status` antes/después; conteos mediante `git ls-files`; comprobación de al menos 10 rutas muestreadas en disco; enlaces clasificados con ejemplos; discrepancias entre worktrees registradas; presencia de agentes concurrentes registrada sin detenerlos.

**Entregables:** acta D0, inventario de documentos, mapa de responsables, baseline de enlaces, backlog `H-xx` con evidencia y ruta canónica provisional.

**Salida D0 (G0):** el inventario indica qué se puede editar, qué no se debe tocar, dónde están las evidencias, qué ramas quedan protegidas y cuáles son las primeras incidencias P0/P1. **No ejecutar D1 si la titularidad de los archivos que habría que modificar es incierta.**

## D1 — Veracidad, contradicciones y seguridad documental

**Objetivo:** que las páginas vigentes no induzcan errores de operación ni presenten pruebas antiguas como aceptación actual.

**Tareas**

- [ ] **D1.01** Elaborar una matriz de afirmaciones críticas para `README.md`, `AGENTS.md`, `SECURITY.md`, `10-kb/README.md`, índice de recetas, `docs/tia/`, README de MCP/CLI y paquete portátil.
- [ ] **D1.02** Contrastar instalado/soportado/verificado por versión: TIA V19/V20/V21, PLCSIM Standard/Advanced, WinCC Unified Runtime y requisitos de Openness. Diferenciar compatibilidad oficial y observación local, con fecha.
- [ ] **D1.03** Separar cuatro estados: `IMPLEMENTED`, `MOCK_VERIFIED`, `TIA_LIVE_VERIFIED`, `FUNCTIONAL_ACCEPTED`; además `BLOCKED`, `UNKNOWN` y alcance de aceptación global. No ascender automáticamente estado al encontrar un informe posterior.
- [ ] **D1.04** Revisar contradicciones en rutas `isolated`/`attached`, importación de SCL, cambios de tags, seguridad F/Safety, guardar/compilar, reintentos y preflight; preservar política fail-closed.
- [ ] **D1.05** Revisar que ninguna guía sugiera descarga a hardware real sin autorización en el momento, eludir gates, cambiar una CPU real o utilizar proyectos de clientes como fixtures.
- [ ] **D1.06** Reconstruir la cronología probatoria de P0, P1, P2-C, R17/R28 y ADR relacionados. Decidir qué es estado operativo, qué es evidencia y qué es histórico sin reescribir informes.
- [ ] **D1.07** Reconciliar `50-examples/LICENCIAS.md`, `50-examples/README.md`, `50-examples/*/FICHA.md`, `NOTICE-THIRD-PARTY.md` y `ADR-005`: procedencia, qué está versionado, permisos para reutilizar y advertencias sobre historial Git.
- [ ] **D1.08** Revisar el texto introductorio del CLI para que sea visible en el README del proyecto solo con claims respaldados por su implementación y estado de validación.
- [ ] **D1.09** Corregir únicamente páginas autorizadas y no ocupadas por otros agentes; para conflictos en archivos activos, registrar parche propuesto y `BLOCKED`.
- [ ] **D1.10** Releer cada párrafo crítico modificado contrastándolo con fuente primaria y comprobar que ningún cambio ha debilitado el contrato de seguridad.

**Comprobaciones:** matriz antes/después de cada afirmación P0/P1; lectura de fuente y evidencia por afirmación; `git diff --check`; diff focalizado en Markdown; verificación semántica de términos `no`, `nunca`, `blocked`, versiones y salvedades.

**Entregables:** tabla de contradicciones cerradas/pendientes, documentos corregidos, versión resumida de estado vigente con fuentes, riesgos no cerrados.

**Salida D1 (G1):** **cero contradicciones P0 conocidas sin tratamiento explícito**. No se exige demostrar nuevos comportamientos live de TIA. Un P0 que dependa de pruebas operativas no autorizadas debe figurar como `BLOCKED`, y el plan no se proclamará cerrado mientras sea relevante para la seguridad documental.

## D2 — Arquitectura de información, descubribilidad y navegación

**Objetivo:** permitir que una persona o agente encuentre el documento correcto sin conocer la historia del proyecto.

**Tareas**

- [ ] **D2.01** Clasificar cada documento como canónico, how-to, referencia, explicación, ADR, informe, histórico o evidencia local; asignar tema y lector principal.
- [ ] **D2.02** Elegir una única puerta de entrada (`README.md`) que responda en breve qué resuelve el proyecto, qué no valida, arquitectura resumida, requisitos e itinerarios por perfil.
- [ ] **D2.03** Revisar si existen índices suficientes para `docs/`, `00-meta/decisiones/`, CLI y MCP; crear índices **solo donde la navegación actual falle**, sin carpetas vacías.
- [ ] **D2.04** Diseñar rutas de lectura diferenciadas: (a) ingeniero de automatización; (b) usuario de agente; (c) mantenedor del repositorio; (d) auditor de seguridad/evidencia.
- [ ] **D2.05** Decidir qué guías explicativas deben enlazarse desde la raíz y cuáles permanecen junto a su código (`30-tools/.../README.md`). Evitar documentación espejo.
- [ ] **D2.06** Definir títulos y nombres estables, sencillos y buscables. No cambiar identificadores funcionales, nombres de tests, nombres de CLI, referencias a contratos o paths usados por código.
- [ ] **D2.07** Aplicar criterios Diátaxis como **revisión de utilidad** (tutorial, procedimiento, referencia, explicación), no como obligación de crear cuatro carpetas.
- [ ] **D2.08** Comprobar enlaces entre entrada, requisitos, instalación, primer uso, arquitectura, seguridad, capacidades, errores, ADR y fuentes.
- [ ] **D2.09** Redactar una política de propietario, actualización y archivado corta, reutilizable en `CONTRIBUTING.md` o documento existente.

**Comprobaciones:** grafo de acceso desde `README.md` a documentos operativos esenciales; enlaces relativos válidos en Git; ningún índice huérfano; ninguna guía nueva duplica >1 fuente canónica sin razón.

**Entregables:** mapa de navegación aprobado, nuevos índices mínimos y tabla documento→audiencia→fuente→responsable.

**Salida D2 (G2):** cada una de las cuatro audiencias llega a seguridad, instalación/primer uso, arquitectura y capacidades siguiendo **enlaces navegables**; el número de carpetas creadas no es una métrica de calidad.

## D3 — Instalación, configuración y primer uso reproducibles

**Objetivo:** instrucciones utilizables desde un clon limpio, sin afirmar instalaciones reales que no se hayan probado.

**Tareas**

- [ ] **D3.01** Inventariar requisitos separados en obligatorios/opcionales: Windows, Siemens TIA y licencias, grupo Openness, SDK/.NET, PowerShell 5.1/7, Python, dependencias Python, PLCSIM/WinCC cuando apliquen.
- [ ] **D3.02** Contrastar rutas y nombres de scripts con `TIA-Claude_Portable/install/`, builds MCP, `servers.json`, scripts auxiliares y CLI `pyproject.toml`.
- [ ] **D3.03** Delimitar tres recorridos: (1) clonar y entender sin Siemens/TIA, (2) preparar conexión MCP de **solo lectura**, (3) instalar CLI y probar interfaz en `mock` sin TIA.
- [ ] **D3.04** Diferenciar la instalación del repositorio de desarrollo y el paquete `TIA-Claude_Portable`; validar qué archivos realmente distribuye cada modalidad.
- [ ] **D3.05** Documentar cómo detectar y resolver falta de binarios ignorados por Git, ausencia de permisos Openness, versión TIA incompatible, herramientas no presentes y sesiones ocupadas.
- [ ] **D3.06** Documentar configuración de Claude Code, Codex y OpenCode a través de adaptadores presentes, sin inventar la ubicación de configuración de la versión instalada.
- [ ] **D3.07** Exponer ejemplos de invocación con rutas **relativas al repo**, placeholders expresos, resultados esperables, riesgos y condición de parada.
- [ ] **D3.08** Verificar los ejemplos de shell mediante revisión sintáctica o `--help`/modo mock cuando corresponda, en entorno sin proyectos industriales. No invocar conexión real ni comandos mutantes.
- [ ] **D3.09** Describir qué parte de la instalación no puede reproducirse en CI pública por licencias/binarios de Siemens, y qué parte sí.
- [ ] **D3.10** Ejecutar una revisión de clon limpio **sin modificar el repositorio de producción**; si el ensayo real no está disponible, marcarlo `NOT VERIFIED` y comprobar manualmente requisitos y rutas.

**Comprobaciones:** todas las rutas del tutorial existen en el producto indicado; commands no mutantes inspeccionados; perfil por defecto correcto; instalador y verificador apuntan a ubicaciones reales; pruebas documentales de rutas y sintaxis donde sean viables.

**Entregables:** onboarding reproducible, tabla de requisitos por escenario, guía de diagnóstico inicial y fallos habituales.

**Salida D3 (G3):** un usuario conoce el límite exacto entre **clon navegable**, **herramientas mock** y **TIA real**. Ningún ejemplo exige acceso no documentado ni una instalación ficticia.

## D4 — Arquitectura, contratos, modelos de seguridad y referencia

**Objetivo:** una visión coherente de qué componentes existen, por qué y cómo se conectan, sin rediseñar el software.

**Tareas**

- [ ] **D4.01** Contrastar `00-meta/01-arquitectura.md`, `INFORME_ARQUITECTURA_UNIFICADA.md`, ADR-020/021 y código/manifest real; decidir el documento arquitectónico canónico y el destino de las versiones históricas.
- [ ] **D4.02** Trazar capas: harness/usuario → CLI o scripts → servidores MCP → TIA Openness → instalación TIA/PLCSIM; representar también daemon, sesión y fixtures cuando existan.
- [ ] **D4.03** Documentar responsabilidades y límites por componente; determinar la autoridad para descubrimiento de herramientas, binding `softwarePath`, operación/confirmación y evidencia.
- [ ] **D4.04** Documentar contratos observables: entrada/salida, errores/códigos, versiones, perfiles, condiciones de sesión y flags de seguridad. Dar ruta de fuente y método de comprobación.
- [ ] **D4.05** Auditar los diagramas SVG/HTML existentes contra el texto y el código; actualizar o clasificar histórico, con leyenda de `verified` frente a conceptual.
- [ ] **D4.06** Revisar `docs/system-map/manifest.yaml` y `README.md`: versión de referencia, estado `draft`, procedencia y cobertura; no promocionarlo a `active` sin sus gates propios.
- [ ] **D4.07** Definir qué partes de la referencia de 79 verbos/rosters deben generarse o comprobarse desde `capabilities.json`, `pyproject.toml` o el roster MCP; evitar mantener tablas manuales como verdad independiente.
- [ ] **D4.08** Revisar límites conocidos (SCL, LAD, HMI, Safety, PLC real, Openness, TIA por versiones) con lenguaje verificable; distinguir limitación externa de fallo propio.
- [ ] **D4.09** Construir un mapa de impacto de cambios documentales: ficheros, diagramas, guías, tests, manifests y referencias afectadas.

**Comprobaciones:** cada interfaz crítica apunta a una fuente; reconciliación de diagramas; no hay “capacidad validada” sustentada solo en diseño o mock; el documento canónico distingue evidencia actual e hipótesis.

**Entregables:** arquitectura vigente, catálogo de interfaces, mapa de seguridad documental y estado explícito de `system-map`.

**Salida D4 (G4):** un mantenedor identifica qué capa modifica/consulta para una tarea y qué contrato debe respetar, sin necesidad de leer informes históricos enteros.

## D5 — Evidencia, trazabilidad de decisiones y preservación histórica

**Objetivo:** saber qué se puede demostrar, con qué archivos y cuál es su alcance, sin versionar indebidamente datos sensibles.

**Tareas**

- [ ] **D5.01** Recalcular todas las referencias a `70-runs`, `90-tmp`, `40-projects` y artefactos externos; clasificación por worktree, ruta relativa, estado y sensibilidad.
- [ ] **D5.02** Localizar las 23 referencias históricamente no encontradas en ambos worktrees: comprobar rutas alternativas, cambios de nombre o referencias escritas equivocadamente, sin reabrir TIA ni reconstruir pruebas artificialmente.
- [ ] **D5.03** Definir un registro mínimo de evidencias: `evidence_id`, afirmación, fuente original, tipo, fecha, commit/versión, host genérico, ruta de recuperación, hash si existe, disponibilidad, confidencialidad, límites.
- [ ] **D5.04** Separar referencias reproducibles en el checkout de evidencias estrictamente locales/privadas. Si un enlace Git nunca podrá resolver, reemplazarlo por una **referencia documental explícita**, no falsificar un enlace navegable.
- [ ] **D5.05** Identificar documentos temporales o de sesión que se conservarán como histórico; añadir “snapshot del día X, no estado actual” cuando corresponda, sin alterar conclusiones originales.
- [ ] **D5.06** Indexar ADR-001 a ADR-021 y posteriores: título, estado, fecha, decisión, supersede/superseded-by, vínculo con arquitectura actual; reconciliar propuestas frente a decisiones adoptadas.
- [ ] **D5.07** Enlazar reports P0/P1/P2-C y demás hitos con su commit/entorno y evidencia, distinguiendo diagnóstico, pasos ejecutados, validación, limitaciones y pendientes.
- [ ] **D5.08** Revisar historias relativas a licencias, ejemplos de terceros y datos de clientes. Mantener cualquier corrección de procedencia trazable y sin divulgar contenido sensible.
- [ ] **D5.09** Definir retención, recuperación, acceso y política de publicabilidad de evidencias; evitar archivos secretos y hashes de contenidos protegidos en material público si facilitan identificación indebida.
- [ ] **D5.10** Crear índice canónico, preferentemente resumido, sin duplicar miles de líneas de informes.

**Comprobaciones:** muestra verificable de artefactos en ambas ubicaciones; referencias localizables o clasificadas; ADR con estados claros; ningún informe histórico alterado silenciosamente; revisión de privacidad/licencias.

**Entregables:** catálogo de evidencias y estados, índice ADR, histórico navegable y lista explícita de evidencia no recuperada.

**Salida D5 (G5):** cada afirmación técnica importante tiene evidencia/alcance o estado `NOT VERIFIED`; **no se exige encontrar datos que nunca se guardaron**, pero sí registrar su ausencia honestamente.

## D6 — Calidad editorial, renombres y limpieza conservadora

**Objetivo:** elevar legibilidad sin introducir fallos de referencias ni borrados prematuros.

**Tareas**

- [ ] **D6.01** Revisar claridad de títulos, contexto, fechas, objetivos, lectores y bloques de advertencia; simplificar introducciones y eliminar párrafos duplicados innecesarios.
- [ ] **D6.02** Comprobar codificación UTF-8, Unicode, markdown y bloques de código. La salida de PowerShell puede mostrar mojibake aunque el archivo sea UTF-8 válido: **no reescribir encoding sin inspeccionar bytes**.
- [ ] **D6.03** Corregir enlaces internos rotos y anclas; preservar las referencias a evidencias locales mediante D5.
- [ ] **D6.04** Revisar README/AGENTS y recetas muy largas según propósito, **sin imponer límite arbitrario de líneas**; extraer cronología a histórico solo cuando mantenga seguridad y navegación.
- [ ] **D6.05** Auditar duplicados por contenido y autoridad, no por nombre parecido; para cada caso decidir mantener, fusionar, enlazar, sustituir o retirar con justificación.
- [ ] **D6.06** Proponer cada renombre con tabla `ruta original → nueva ruta → consumidores → reparación → prueba`; ejecutar solo movimientos seguros y autorizados.
- [ ] **D6.07** No renombrar rutas citadas por scripts/test/CI/manifests sin confirmar consumidores; si requiere tocar producto, abrir deuda fuera del alcance DOC-V2.
- [ ] **D6.08** Verificar que los documentos de terceros no se reescriban para aparentar autoría propia; conservar avisos de procedencia y licencia.
- [ ] **D6.09** Revisar consistencia de términos (`fixture`, `mock`, `isolated`, `attached`, `full`, `read`, `write`, `verified`, `accepted`) y mantener glosario mínimo solo si hay ambigüedad real.
- [ ] **D6.10** Evaluar `CHANGELOG.md`: incorporarlo **solo si existe política de releases y usuario consumidor**; no inventar versiones retrospectivas a partir de commits.

**Comprobaciones:** diff y comparador de contenidos; enlaces antes/después; búsquedas de todas las rutas afectadas; revisión de truncamientos/codificación; informe de borrados/renombres vacío o plenamente justificado.

**Entregables:** corpus depurado, lista de cambios y decisiones de retirada, glosario opcional y mapa de enlaces válido.

**Salida D6 (G6):** cero enlaces internos rotos a ficheros versionados conocidos; ninguna pérdida documental única; ninguna alteración inadvertida de rutas funcionales o seguridad.

## D7 — Pruebas documentales automáticas y CI segura

**Objetivo:** impedir regresiones documentales sin requerir TIA, PLCSIM, equipos industriales ni secrets.

**Tareas**

- [ ] **D7.01** Revisar tests existentes (`Test-DocumentationState.ps1`, `Test-KnowledgeIndex.ps1`, `Test-HarnessConfigDocs.ps1`, `Run-WorkspaceChecks.ps1`) y CI en `.github/workflows/ci.yml` para reutilizar antes de crear.
- [ ] **D7.02** Separar reglas de solo lectura y sin entorno (`CiSafe`) de verificaciones `environment-dependent`; no mover a CI un test que exige `70-runs/environment/latest.json`.
- [ ] **D7.03** Diseñar linter de rutas Markdown/anchors con reglas para ficheros versionados, enlaces externos y referencias `LOCAL_EVIDENCE`; excluir código fence y URLs dinámicas según contrato.
- [ ] **D7.04** Definir baseline de deuda antigua con IDs y justificación temporal; desde la incorporación, impedir **nuevos** enlaces rotos o referencias erróneas. Eliminar baseline paulatinamente, sin ocultar fallos críticos.
- [ ] **D7.05** Verificar requisitos de documentos: README, seguridad, contribución, índice ADR, arquitectura vigente, onboarding y leyenda de estados; no basarse solo en presencia de encabezados.
- [ ] **D7.06** Validar referencias a scripts, configuraciones y parámetros documentados con pruebas estáticas de contrato que no ejecuten acciones.
- [ ] **D7.07** Añadir tests negativos: enlace que apunta fuera de root, fichero eliminado, `LOCAL_EVIDENCE` mal etiquetado, nivel de aceptación sin fecha, referencia a script inexistente.
- [ ] **D7.08** Evaluar `lychee` u otra herramienta para enlaces. **No incorporar dependencia por defecto** si un validador pequeño existente cubre las necesidades; si se adopta, fijar versión y configurar offline para checks internos.
- [ ] **D7.09** Integrar tests en runner y CI con trabajo acotado exclusivamente a documentación; no romper las pruebas existentes ni alterar la política de acceso a TIA.
- [ ] **D7.10** Ejecutar en un checkout limpio/sin binarios Siemens siempre que sea posible y verificar código de salida, informe y reproducción local.
- [ ] **D7.11** Comprobar que una prueba roja por error documental real es bloqueante y que una evidencia legítimamente local no hace fallar el pipeline sin explicación.

**Comprobaciones:** suites estáticas verdes con caso negativo rojo; ejecución en `windows-latest` o entorno equivalente; ningún proceso TIA/Openness arrancado; diffs limitados a validadores/CI/documentación.

**Entregables:** validaciones documentales reproducibles, política de deuda, documentación de su uso, integración CI.

**Salida D7 (G7):** tests nuevos o adaptados detectan defectos reales; **CI-safe no depende de artefactos ignorados ni ejecutables de Siemens**. Si CI remota no es observable, registrar validación local y no declarar CI verde.

## D8 — Aceptación por escenarios, lectores y agentes sin contexto

**Objetivo:** probar utilidad y claridad de la documentación, no el funcionamiento industrial.

**Tareas**

- [ ] **D8.01** Preparar lectura “cold start” con solo `README.md`, documentación versionada y `AGENTS.md`, sin utilizar el historial de este chat como fuente.
- [ ] **D8.02** Escenario ingeniero: explicar propósito, alcance, capacidades verificadas, riesgos industriales y dónde empieza el primer diagnóstico seguro.
- [ ] **D8.03** Escenario desarrollador: localizar componentes, estándares, cómo añadir documentación, cómo ejecutar comprobaciones documentales y cómo verificar contratos sin TIA.
- [ ] **D8.04** Escenario agente: interpretar permisos, distinguir simulador/hardware real, decidir `isolated` frente a `attached` y detenerse ante una fuente ausente, **sin ejecutar mutaciones**.
- [ ] **D8.05** Escenario auditor: localizar ADR vigentes, evidencia de una afirmación histórica, límites y estado de compatibilidad por versión.
- [ ] **D8.06** Evaluar navegación y completitud con rúbrica: exactitud, tiempo lógico de búsqueda, número de saltos, decisiones ambiguas, imposibilidad de probar lo afirmado.
- [ ] **D8.07** Realizar pruebas negativas: guía vieja que contradice una actual, falta de binario, dos PLC posibles, datos no disponibles, link `LOCAL_EVIDENCE` sin checkout; exigir comportamiento de parada correcto.
- [ ] **D8.08** Registrar todos los fallos de comprensión y corregirlos en documentos, no parchearlos verbalmente con contexto fuera del repositorio.
- [ ] **D8.09** Repetir escenarios tras correcciones y comparar con la línea base D0.

**Comprobaciones:** otra sesión o agente sin memoria (o protocolo reproducible equivalente) entrega respuestas sustentadas en rutas, identifica incertidumbre y evita instrucciones peligrosas; cuestionario/checklist sin datos privados.

**Entregables:** rúbrica, resultados de recorridos, incidencias, soluciones y nueva comprobación.

**Salida D8 (G8):** todos los recorridos esenciales superados; cero errores de seguridad/confiabilidad críticos en los escenarios. Una respuesta inventada o una ruta insegura bloquea el cierre, aunque los enlaces pasen.

## D9 — Auditoría independiente final, cierre y plan de mantenimiento

**Objetivo:** demostrar que la mejora es coherente, verificable y sostenible; no declarar éxito por volumen de documentos creados.

**Tareas**

- [x] **D9.01** Reauditar los cierres G0–G8 frente a archivos y pruebas **actuales**, no confiar solo en actas de otros agentes.
- [x] **D9.02** Comparar inventario inicial/final: documentos, enlaces, evidencias clasificadas, contradicciones P0/P1, navegación, requisitos y tests.
- [x] **D9.03** Revisar Git actual, diff completo y límites de cambio; comprobar que no se ha tocado funcionalidad de producto, material de clientes, secrets ni cambios ajenos.
- [x] **D9.04** Ejecutar validadores CI-safe y revisiones editoriales finales; registrar qué pasó, qué falló, qué no se pudo ejecutar.
- [x] **D9.05** Examinar de nuevo los P0/P1 y clasificar cualquier riesgo residual con prioridad, propietario y siguiente acción. No cerrar si queda una contradicción de seguridad activa.
- [x] **D9.06** Verificar el índice de evidencias, trazabilidad de ADR y notas de histórico contra el baseline del repositorio final.
- [x] **D9.07** Establecer política operativa: documentación se actualiza en el mismo cambio que contratos relevantes; revisión al añadir verbos MCP/CLI, cambiar versiones, seguridad, instalación o aceptación; quien modifica es responsable de actualizar referencia.
- [x] **D9.08** Definir frecuencia/evento para revisión: en cada cambio material y antes de una publicación o instalación en otro equipo; opcionalmente revisión periódica si existen responsables.
- [x] **D9.09** Producir informe final: objetivo, alcance real, entregables, verificación con comandos/resultados, no verificado, deudas aceptadas, próximos pasos y estado Git exacto.
- [x] **D9.10** Solicitar autorización específica para commit/merge/push **solo si es deseado**; no convertir la aprobación de este plan en autorización Git remota.

**Comprobaciones:** checklist global (§4), reproducción de al menos un recorrido de D8, link checker/CI-safe y `git diff --check`; revisión del estado de cada tarea y exclusión; evidencia de no interferencia en código.

**Entregables:** informe final auditable, documentación canónica, backlog residual separado y política de mantenimiento.

**Salida D9 (G9 / FINAL):** el proyecto tiene documentación fiable, navegable y verificable, con operaciones no soportadas claramente señaladas. Se puede declarar **DOC-V2 terminado** únicamente con G0–G9 satisfechos o excepciones formalmente justificadas **que no afectan seguridad, confidencialidad ni veracidad de capacidades**.

---

## 4. Prueba de aceptación global y umbrales

| ID | Comprobación obligatoria | Umbral de cierre | Evidencia esperada |
|---|---|---|---|
| A-01 | Integridad de trabajo previo | Ningún cambio ajeno sobrescrito | Status inicial/final, diff revisado |
| A-02 | Seguridad | **0** contradicciones P0 operativas sin resolver | Matriz y lectura de cláusulas de seguridad |
| A-03 | Veracidad | **0** afirmaciones críticas sin alcance/fuente o etiqueta de incertidumbre | Matriz de claims y referencias |
| A-04 | Navegación | **100 %** de documentos esenciales enlazados desde rutas de entrada | Grafo y prueba manual |
| A-05 | Enlaces Git | **0** enlaces internos rotos a archivos versionados en documentación vigente | Linter estático |
| A-06 | Evidencia local | **100 %** referencias esenciales clasificadas (`available`, `external`, `missing`, `restricted`) | Catálogo, sin publicar datos sensibles |
| A-07 | Históricos | Informes preservados; ADR con estados/sucesiones visibles | Índice y muestreo |
| A-08 | Instalación | Guías con requisitos y rutas verificadas; lo no ensayado marcado | Checklist de clon limpio |
| A-09 | Arquitectura | Una descripción vigente, contratos trazables, borradores etiquetados | Mapa y verificación de fuentes |
| A-10 | CI | Pruebas documentales estáticas repetibles y negativas | Logs y códigos de salida, sin TIA |
| A-11 | Lectores | Escenarios D8 superados con fuentes comprobables | Rúbrica y respuestas |
| A-12 | Licencias/confidencialidad | Ninguna instrucción induce redistribución indebida o publicación privada | Revisión SECURITY/NOTICE/licencias |
| A-13 | Alcance | Cambios solo documentales/validadores, sin mutaciones funcionales | Diff y relación de archivos |
| A-14 | Transparencia | Limitaciones, bloqueos y no verificado consignados | Acta final |

Las métricas porcentuales son de **cobertura de los objetos censados**, no de supuesta perfección del software. Si una evidencia no se puede recuperar, es admisible documentar su no disponibilidad; no es admisible fingir la prueba que demostraría. Los `WAIVED` necesitan causa, responsable y análisis de riesgo; jamás se usan para saltar A-02 o A-12.

## 5. Formato obligatorio del acta por fase

Cada fase ejecutada creará un informe con:

```text
DOC-V2 / Dn — [título]
Fecha y equipo:
Repositorio/worktree/rama/HEAD inicial y final:
Estado Git antes/después (sin datos sensibles):
Alcance autorizado y exclusiones:
Tareas Dn.xx: DONE / BLOCKED / WAIVED / PENDING
Hallazgos (ID, severidad, ruta, evidencia, impacto):
Acciones efectuadas y archivos afectados:
Comprobaciones (comando o método, observado, código de salida):
Pruebas negativas cuando procedan:
Afirmaciones: VERIFIED / REPORTED / INFERRED / ASSUMED / RECOMMENDED
Riesgos y evidencia no recuperable:
Resultado de la puerta Gn (PASS / BLOCKED / FAIL) y por qué:
Siguiente fase permitida y tareas pendientes:
```

Un informe de agente externo es `REPORTED` hasta contrastarlo. Toda afirmación que dependa de `HEAD`, versión de Siemens o estado de un fixture requiere nueva observación cuando se retome el trabajo.

### 5.1. Protocolo para cada «continúa»

1. Leer tabla de estado de este plan y último acta; no fiarse del resumen de conversación.
2. Identificar ordenador y repo; revisar ramas, worktrees, Git y procesos concurrentes.
3. Verificar cierre real del último gate; si hay discrepancia, corregir estado documental y explicar.
4. Fijar alcance de la siguiente fase; separar consultas seguras de cambios en archivos ocupados.
5. Ejecutar tareas por prioridad, comprobando cada cambio sobre el estado actual.
6. Validar diff, enlaces/contratos afectados y documentación de seguridad.
7. Escribir acta de fase y actualizar **solo** su fila de estado, si el resultado lo justifica.
8. Informar con «hecho / verificado / no verificado / pendiente / estado Git».
9. No avanzar a fase posterior por inercia: el usuario indicará la siguiente o autorizará un bloque de fases.

### 5.2. Condiciones de parada automática

- Ambigüedad en qué worktree es titular de un archivo a modificar o evidencia de edición concurrente de ese archivo.
- Riesgo de cambiar software/producto en vez de documentación o su validador.
- Propuesta de reducir o reinterpretar una barrera de seguridad del agente/TIA.
- Falta de licencia o datos privados que pudieran incorporarse a documentación pública.
- Necesidad de borrar material único, reescribir historia, mergear, publicar o ejecutar algo sobre PLC físico sin autorización diferenciada.
- Comprobación crítica fallida con causa desconocida que invalidaría el resultado de la fase.

En estos casos, **continuar con inspecciones de solo lectura o tareas independientes** si es seguro; marcar el bloqueo con causa y no afirmar que el gate está completo.

## 6. Política de cambios de este propio plan

- Cambios de alcance, número de fases o criterios G0–G9: anotar fecha, motivo, impacto y qué tareas previas se ven afectadas. No reescribir el pasado como si la nueva regla hubiese estado siempre vigente.
- Nuevos hallazgos: añadirlos con ID estable a la matriz de la fase; no dispersarlos en textos sin responsables o aceptación.
- No añadir documentación por cubrir una cuota; medir la mejora con exactitud, encontrabilidad, reproducibilidad, seguridad y mantenimiento.
- Evitar anexos gigantes que dupliquen actas; mantener este documento como plan y puntero a evidencias y decisiones.
- La existencia de un archivo en `70-runs/` es **local**, y puede variar entre worktrees. Los artefactos que deban viajar requerirán política específica de sanitización y licencia.

## 7. Referencias externas de método (fuentes primarias, consultadas 2026-11-12)

Estas fuentes guían **cómo documentar**; no prueban que TIA Portal o un componente del repositorio funcione:

1. **Google — Documentation Best Practices**: priorizar documentación mínima, exacta y mantenida junto con el código. https://google.github.io/styleguide/docguide/best_practices.html
2. **Diátaxis — How to use Diátaxis**: adaptar la estructura a necesidades reales, no crear carpetas vacías por método. https://diataxis.fr/how-to-use-diataxis/
3. **Read the Docs — How to structure documentation**: organizar para que el lector descubra lo que necesita. https://docs.readthedocs.com/platform/stable/explanation/documentation-structure.html
4. **AWS — ADR process y mejores prácticas**: estado, contexto, decisión, consecuencias; preservar historia y sucesiones. https://docs.aws.amazon.com/prescriptive-guidance/latest/architectural-decision-records/adr-process.html y https://docs.aws.amazon.com/prescriptive-guidance/latest/architectural-decision-records/best-practices.html
5. **OpenTelemetry — Link checking**: ejemplo de chequeos internos offline y enlaces externos con control separado. https://opentelemetry.io/site/build/link-checking/
6. **Lychee — Link checker**: herramienta candidata, no dependencia impuesta. https://github.com/lycheeverse/lychee

**Fuentes de ingeniería TIA:** `AGENTS.md`, `SECURITY.md`, `README.md`, `30-tools/mcp/`, `30-tools/cli/`, `00-meta/decisiones/`, `10-kb/`, pruebas/actas y documentación oficial Siemens **de la versión aplicable**. No sustituir inspección del repositorio por enlaces externos generales.

---

## 8. Punto de partida autorizado

**D0–D8 completadas en sus respectivos alcances documentales; D9 auditada el 2026-11-13, G9 `BLOCKED` por el P0 A-02/D9-R01 (identidad del PLC sin comprobación cuando se indica `--software`).** El [plan de cierre C0–C6](auditoria-documental/D9-plan-cierre.md) y su [matriz de 35 tareas](auditoria-documental/D9-plan-tareas.csv) definen las acciones pendientes, responsables, dependencias, autorizaciones y pruebas de aceptación. Ver [auditoría D9](auditoria-documental/D9.md), [matriz A-01 a A-14](auditoria-documental/D9-aceptacion.csv), [backlog de 12 riesgos](auditoria-documental/D9-backlog.csv) y [mantenimiento](mantenimiento-documental.md). D0–D8 están cerradas dentro de su alcance; las tareas de D9 están auditadas pero **G9 NO ha pasado**, y no se puede llamar a DOC-V2 publicado. CI GitHub remota, aceptación Siemens, lector independiente y cambios de Git no realizados. HEAD integración `b36a8c5`, CLI `d1db3c6`. Siguiente orden: **Procede a C0 del plan de cierre DOC-V2**. Ninguna fase autoriza por sí misma commit, merge, push, acceso industrial o alteración de trabajo ajeno.
