# C4 — Cierre de auditoría local y entrega preparada para C5

> **Fecha de cierre:** 13/11/2026 · **Equipo:** EQUIPO_LOCAL_ANONIMIZADO · **Repositorio:** T-IA-Portal · **Rama:** `integration/cli-anything-consolidation` · **HEAD verificado:** `17e45c5`. **Veredicto:** **C4 AUDITORÍA Y CANDIDATO PRIVADO COMPLETADOS; G-C4 PUBLICACIÓN BLOQUEADA**. No hacer stage, commit, merge, force-push ni publicar sin decisión expresa y verificación del release exacto. **G9 permanece BLOCKED.**

**Nota P3 sobre la matriz C4:** [C4-historial-reachable.csv](C4-historial-reachable.csv) contiene solo IDs an`nimos, sin OIDs SHA ni rutas reales. El original `ntegro est` en `90-tmp/doc-v2-p3-private`, ignorado por Git. [Auditor`a P3](P3-publicacion-historial.md).

## 1. Lo que puede considerarse cerrado

1. **Inventario y saneamiento local.** [13 archivos modificados y verificados](C4-saneamiento-aplicado.csv); las 26 rutas personales de esos archivos han quedado eliminadas. Se conservaron originales exactos en `90-tmp/`, ignorados por Git. Los tres PowerShell se comprobaron **sintácticamente, no contra Siemens**; los JSON continúan parseando correctamente. Los cambios son locales y no se han commiteado.
2. **Fuentes de terceros.** [Licencias verificadas](C4-licencias-verificadas.csv) contra los repositorios GitHub originales. El código propio usa MIT; tres integraciones externas tienen MIT verificable pero **no van incluidas como fuentes upstream**. Los proyectos `npatel221/PLC_Projects` y `RobertOrsin/TIAPortalGames` no mostraron archivos LICENSE en las rutas habituales, por lo que sus aproximadamente 581 archivos de código, proyectos y binarios **están excluidos**. Siemens tiene una licencia específica, no MIT: **no se incluye código externo de snippets**. Se conservan las cinco fichas descriptivas propias.
3. **Historial inventariado sin alterarlo.** [Análisis de blobs alcanzables](C4-historial-reachable.csv): **60 blobs** de texto con **101 apariciones de rutas de perfiles Windows** en **19 rutas históricas**. Existen ramas públicas/remotas anteriores con rutas de usuario. Sanear los archivos actuales **no** elimina el contenido de esas ramas o sus ancestros.
4. **Incidente de credencial histórica.** La ficha IoT ya advertía de un token de nube histórico. Se confirmó **un objeto JSON solo accesible mediante el reflog local**, no incluido en el HEAD ni en el archivo ZIP de C4, con JWT estructuralmente válido y firma. La marca de expiración ya ha pasado, **pero no está confirmada la revocación/invalidación del tenant o las credenciales relacionadas**. No se imprimió, copió ni publicó el valor. La ausencia de credenciales detectables en la rama actual no revoca las históricas.
5. **Evidencias privadas:** las 23 referencias a 18 destinos no recuperados siguen declaradas como `NOT_RECOVERED`. No se han inventado evidencias.
6. **CI local y prevención:** comprobado en copia extraída del ZIP el linter D7, los 15 tests unitarios, los 12 escenarios deterministas D8 y el test que detecta **un JWT ficticio** sin incluirlo en la salida. No se ha ejecutado GitHub Actions del commit final y los tests no equivalen a Siemens/Openness.

## 2. Candidato congelado sin historial: únicamente privado

Se ha preparado una copia de 399 archivos en la carpeta privada, ignorada por Git:

`90-tmp/doc-v2-c4/C4-candidato-curado-sin-git-20261113/`

Y un ZIP exacto:

`90-tmp/doc-v2-c4/C4-candidato-curado-sin-historial-20261113.zip`

**SHA-256 ZIP:** `d80ba823b40f9b0a28d1c1a29055c0082683555828e82e4aa0c35ab491550f2b`.

[Manifiesto de los 399 SHA-256](C4-manifiesto-fijado.csv) · [resultado estructurado](C4-resultado-final.json) · [matriz de riesgos](C4-riesgos-decision.csv). El manifiesto externo está creado después de congelar el ZIP y no es uno de sus archivos; se debe comprobar contra el ZIP al recibirlo.

**Validación sobre extracción independiente del ZIP:**

| Prueba | Resultado |
|---|---|
| Tamaño del candidato | 399 archivos; 1.347.420 bytes ZIP |
| Linter D7 | 172 Markdown, 996 enlaces internos, 0 errores |
| Tests de documentación | 15 PASS / 0 FAIL |
| D8 determinista | 12 PASS / 0 FAIL / 0 decisiones críticas fallidas |
| Wrapper PowerShell D7 | PASS, exit 0 |
| Test del detector de secretos (JWT falso) | PASS, exit 0 |
| Rutas de perfiles Windows / Linux y usuario conocido | 0 patrones |
| Claves privadas PEM / tokens GitHub / claves OpenAI / secretos asignados por patrón | 0 patrones |
| Falso positivo JWT | 1 fixture sintético bajo `30-tools/tests/` |
| Falsos positivos de correo | 10 decoradores `@pytest.mark.parametrize` en dos parches C1 |

La detección está basada en **patrones y revisión acotada**, no es una garantía absoluta contra todos los secretos ni una certificación legal.

## 3. Pendientes bien delimitados

**P1 — Confidencialidad de red industrial.** El ZIP incluye **98 coincidencias de direcciones IPv4 privadas en 21 archivos**. Se ha generado [la matriz de revisión de red](C4-redes-revision.csv) con ubicación, recuentos y contexto, **sin incluir valores de IP**. Un responsable debe confirmar cuáles son meros datos de ejemplo y cuáles revelan redes reales de ingeniería/OT; los verdaderos no deben publicarse. No sustituirlas automáticamente por otras IP en scripts o tests: podría invalidar procedimientos y dar falsa evidencia.

**P1 — Historial público y credencial antigua.** La publicación en el repositorio GitHub actual **heredaría historia previa** si se hace un merge normal a `master`. Hay que decidir expresamente entre (a) **publicar un nuevo proyecto/canal de distribución desde una instantánea sin historia** (recomendado para la primera entrega; no borra el histórico antiguo), (b) conservar privadamente, o (c) planificar una migración coordinada con reescritura de historia y fuerza de push. Esta última es destructiva y **no está autorizada**. El propietario de la antigua integración cloud debe verificar revocación/rotación aunque el JWT esté expirado.

**P2 — Autoría y derechos derivados.** El propietario debe revisar que las recetas de `10-kb/` y los ejemplos generados sean material propio o paráfrasis permitidas, sin incorporar fragmentos licenciados por Siemens u otros proveedores. Los repositorios externos con MIT requieren conservar avisos si alguna vez se distribuyen; **no basta el LICENSE general del proyecto**.

**P2 — C3/C5/C6.** El lector independiente C3 no completó los 12 escenarios (Codex sin cuota y OpenCode timeout); el ZIP de C4 no lo sustituye. C5 tendrá que integrar por rutas y hashes los cambios de las ramas, solucionar enlaces CLI y ejecutar CI del artefacto exacto. C6 emitirá la aceptación global; G9 continúa bloqueado.

## 4. Entrega a la fase siguiente

**Trabajo técnico de C4 realizado:** pruebas y manifiesto están listos para que C5 valore la **estrategia de integración y publicación** en una fase posterior. No equivale a autorizar C5 a subir el ZIP ni a marcar G-C4 PUBLIC PASS.

**Criterios antes de publicar:** aprobación de derechos y redes, estrategia que no arrastre historial sensible, revisión de la antigua credencial cloud y verificación de CI sobre el contenido definitivo. La sesión independiente de C3 sigue teniendo su gate separado.

No se modificó el worktree `T-IA-Portal-openness-v20-fix` de OpenCode ni se iniciaron TIA, MCP o PLC.

[Acta histórica y saneamiento](C4-saneamiento-informe.md) · [plan de tareas](D9-plan-tareas.csv) · [plan general](D9-plan-cierre.md) · [backlog](D9-backlog.csv).
