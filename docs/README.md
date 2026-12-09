# Guía de navegación — TIA Portal Agéntico

> **Entrada única del proyecto:** [README principal](../README.md). Este índice organiza recorridos; **no redefine contratos ni declara nuevas capacidades**. Elaborado en DOC-V2 D2 (2026-11-12). Los enlaces a documentación de integración son locales hasta su consolidación Git.

## ¿Por dónde empiezo?

| Perfil | Seguridad y límites | Instalación o primer uso | Arquitectura | Capacidades y evidencias |
|---|---|---|---|---|
| **Ingeniería de automatización** | [Política de seguridad](../SECURITY.md) y [reglas de operación](../AGENTS.md) | [Inicio rápido](../README.md#inicio-rápido), [recetas](../10-kb/20-recetas/README.md) | [Visión general](../README.md#cómo-funciona) | [Capacidades por conexión](../10-kb/10-openness/capacidades-y-alcance-por-conexion.md) y [errores](../10-kb/50-errores/README.md) |
| **Usuario de agente** | [Contrato AGENTS](../AGENTS.md) y [privacidad](../SECURITY.md) | [Inicio rápido](../README.md#inicio-rápido), [adaptadores](../30-tools/harnesses/claude-code.md) | [Visión general](../README.md#cómo-funciona) | [Perfiles MCP](../10-kb/10-openness/capacidades-y-alcance-por-conexion.md), [estado contrastado](auditoria-documental/D1-estado-contrastado.md) |
| **Mantenedor / desarrollador** | [AGENTS](../AGENTS.md) y [CONTRIBUTING](../CONTRIBUTING.md) | [Servidores MCP](../30-tools/mcp/tia-inspect/README.md), [paquete portátil](../TIA-Claude_Portable/README-INSTALL.md) | [Visión general](../README.md#cómo-funciona) y [ADRs](../00-meta/decisiones/README.md) | [Contrato por conexión](../10-kb/10-openness/capacidades-y-alcance-por-conexion.md), [matriz por versión](tia/06-capacidades-por-version.md) |
| **Auditor de seguridad y evidencia** | [SECURITY](../SECURITY.md) y [contrato](../AGENTS.md) | [Requisitos del instalador](../TIA-Claude_Portable/README-INSTALL.md) | [Diagrama general](../README.md#cómo-funciona) y [índice ADR](../00-meta/decisiones/README.md) | [D1: evidencia y limitaciones](auditoria-documental/D1-estado-contrastado.md), [licencias](../50-examples/LICENCIAS.md) |

**Regla de lectura:** el código y los contratos gobiernan el comportamiento implementado; [AGENTS.md](../AGENTS.md) y [SECURITY.md](../SECURITY.md) contienen las restricciones operativas. Una guía o informe antiguo no puede rebajarlas. Una prueba de `mock`, compilación o presencia de software instalado **no equivale** a aceptación funcional en TIA/PLC.

## Encontrar una guía por tema

| Necesidad | Fuente adecuada | Qué no implica |
|---|---|---|
| Entender objetivo, alcance y límites | [README principal](../README.md) | No acredita todas las funcionalidades |
| Primer uso con TIA V20 / Windows | [Guía paso a paso y diagnóstico D3](guia-inicio.md), [inicio rápido](../README.md#inicio-rápido) y [paquete portátil](../TIA-Claude_Portable/README-INSTALL.md) | D3 prueba clon y CLI `mock`; TIA real y otro PC siguen sin verificar |
| Construir y configurar MCP de lectura | [`tia-inspect`](../30-tools/mcp/tia-inspect/README.md), [`tia-create`](../30-tools/mcp/tia-create/README.md), [adaptadores Claude](../30-tools/harnesses/claude-code.md), [Codex](../30-tools/harnesses/codex.md), [OpenCode](../30-tools/harnesses/opencode.md) | No es permiso para iniciar TIA ni modificar PLC |
| Recetas de Openness y PLC | [Base de conocimiento](../10-kb/README.md) y [recetas](../10-kb/20-recetas/README.md) | Los estados de cada receta tienen fecha/alcance |
| Estándares y nomenclatura | [`20-standards/`](../20-standards/README.md) | No reemplaza controles F/Safety |
| Ejemplos de terceros y procedencia | [Ejemplos](../50-examples/README.md) y [licencias](../50-examples/LICENCIAS.md) | Los proyectos no licenciados no viajan en Git |
| Decisiones de arquitectura, seguridad y perfiles | [Índice ADR](../00-meta/decisiones/README.md), [estado de ADR en D5](auditoria-documental/D5-adr.csv) y [fe de erratas de licencias](auditoria-documental/D5-errata-licencias.md) | Algunas decisiones son históricas/propuestas; no equivalen a ejecución live |
| Arquitectura más detallada | [Arquitectura y contratos contrastados D4](arquitectura-contratos.md), [propuesta histórica](../00-meta/01-arquitectura.md) y [borrador System Map](system-map/README.md) | La referencia D4 es estática; los otros dos documentos no prueban el estado live |
| Capacidades observadas por versión | [Matriz V17–V20](tia/06-capacidades-por-version.md) y [matriz por conexión](../10-kb/10-openness/capacidades-y-alcance-por-conexion.md) | Leer fecha, perfil y tipo de evidencia |
| Estado CLI y fix de identidad | [C1: corrección local](auditoria-documental/C1.md), [contratos C2](auditoria-documental/C2.md) y [arquitectura](arquitectura-contratos.md) | 87 verbos / 14 dominios **declarados**, no 87 operaciones aceptadas; fix C1 en **otro worktree**, no incluido en HEAD de integración |
| Auditorías y mejoras documentales | [Plan maestro DOC-V2](DOC-V2-PLAN-MAESTRO.md), [actas D0–D8](auditoria-documental/D8.md), [acta D9](auditoria-documental/D9.md), [reconciliación C2](auditoria-documental/C2.md), [lector C3](auditoria-documental/C3.md) y [privacidad C4](auditoria-documental/C4.md) y [preparación Git C5](auditoria-documental/C5.md), [aceptación](auditoria-documental/D9-aceptacion.csv) y [backlog](auditoria-documental/D9-backlog.csv) | Fases locales auditadas; **G9 bloqueado**, sin commit/push ni CI remota verificada |
| Handoffs / planes anteriores | [Carpeta de relevos](superpowers/handoffs/) y [planes históricos](superpowers/plans/) | Material de contexto, no autoridad vigente |
| Términos que cambian por capa o fecha | [Glosario operativo D6](glosario-operativo.md) | `mock`, `verified`, `accepted` o `full` no equivalen a aceptación live ni autorización |

## Subtemas que no deben quedar ocultos

- **HMI:** [guías Unified y Comfort/Advanced](../10-kb/40-hmi/README.md) y [preflight de simulación](../10-kb/40-hmi/simulation-readiness.md). Parte del texto conserva diagnósticos históricos; contrastar con [D1](auditoria-documental/D1-estado-contrastado.md), que verifica instalación de Unified PC V20, **no su ejecución**.
- **PLCSIM:** [procedimiento y compatibilidad](../30-tools/plcsim/README.md), [R17](../10-kb/20-recetas/R17-aceptacion-plcsim.md) y [R28](../10-kb/20-recetas/R28-aceptacion-plcsim.md). Distinguir pruebas de 2026-09 y aceptaciones específicas de 2026-10.
- **Herramientas y skills:** [guía de scripts](../30-tools/scripts/README.md) y [skills del workspace](../30-tools/skills/README.md); las skills marcadas **BORRADOR** no son aceptaciones live.
- **Evaluación del conocimiento:** [banco de preguntas y criterios](../00-meta/eval/README.md); sus resultados no sustituyen validación TIA.
- **Planes de operación previos:** [plan histórico](../00-meta/02-plan.md) y [revisión TDD](../00-meta/03-tdd.md), distintos del [plan documental DOC-V2](DOC-V2-PLAN-MAESTRO.md).

## Anexos históricos y documentación no canónica

La siguiente selección **conserva contexto fechado**, no actualiza retroactivamente sus conclusiones ni certifica funcionamiento TIA actual:

| Consulta | Documento | Clasificación |
|---|---|---|
| Decisiones tempranas | [Análisis inicial del repositorio](../00-meta/00-analisis-repos.md) | Diagnóstico histórico |
| Lenguajes | [Índice SCL, LAD, FBD, STL y GRAPH](../10-kb/30-lenguajes/README.md) | Material de referencia; FBD/STL no implican autoría automática soportada |
| Ejemplo propio | [DEMO-Cinta01](../50-examples/demo-cinta01/README.md) | Demo fechada; informe generado de compilación ausente, según D6 |
| Handoffs anteriores | [25/09](superpowers/handoffs/2026-09-25-tia-agent-operating-model-handoff.md), [21/10](superpowers/handoffs/2026-10-21-tia-plcsim-acceptance-handoff.md), [22/10 Unified](superpowers/handoffs/2026-10-22-simulacion-unified-handoff.md) | Fotografías de sesión; Unified V20 se instaló después del handoff |
| Inventarios y seguimiento | [Inventario inicial](superpowers/plans/2026-09-21-tia-agent-capability-inventory.md), [control máximo](tia/07-estado-control-maximo.md), [seguimiento de fases](tia/07-seguimiento-fases.md), [matriz original](../matriz-capacidades.md) | Estados históricos; contrastar con arquitectura D4 y evidencia D5 |
| Integración | [Informe candidato del 10/11](../INFORME_FINAL_INTEGRACION.md) | Candidato local, no prueba de merge ni publicación |
| Paquete portátil | [Arquitectura](../TIA-Claude_Portable/docs/arquitectura.md), [funcionamiento](../TIA-Claude_Portable/docs/funcionamiento.md), [harnesses](../TIA-Claude_Portable/docs/harnesses.md), [prompt de arranque](../TIA-Claude_Portable/docs/prompt-claude-code.md) | Documentos del paquete; comprobar contratos actuales y alcance antes de ejecutarlos |

**Fuera del índice general:** skills internos no distribuidos, cachés de pruebas y progresos locales no son documentación de primer uso. No se borran ni se enlazan por rutina para mejorar artificialmente una cifra de navegación.

**Advertencias vigentes (C2):** el renombrado de los tres worktrees a `T-IA-Portal*` **no** cambia el nombre interno de `TIA-Claude_Portable/` ni el directorio de estado `%LOCALAPPDATA%\\TIA-Claude`; no sustituir rutas funcionales por apariencia. [Fe de erratas ADR-005](auditoria-documental/D5-errata-licencias.md) prevalece frente a atribuciones MIT no acreditadas sobre terceros. Ver también [C2](auditoria-documental/C2.md).

**Cierre local DOC-V2 (13/11):** C0, C1 y C2 tienen comprobaciones locales. [C3](auditoria-documental/C3.md) sigue pendiente de un lector verdaderamente independiente; [C4](auditoria-documental/C4.md) bloquea la publicación hasta revisar datos privados e historial. **G9 no es PASS** y el ZIP temporal redactado de C3 no es un release autorizado.

## Paradas obligatorias al leer la documentación

| Duda real | Decisión segura | Fuente de contraste |
|---|---|---|
| **TIA V16 o V21** | **V16 no está cubierto ni verificado** por la [matriz V17–V20](tia/06-capacidades-por-version.md); V21 solo dispone de una receta no verificada. No extrapolar compatibilidad, herramientas Openness ni firmware: detener el uso operativo hasta verificar versión, contrato y evidencia para el caso exacto | [Matriz por versión](tia/06-capacidades-por-version.md), [ADR-014](../00-meta/decisiones/ADR-014-version-v21.md) |
| **Dos PLC posibles o destino simulado/físico ambiguo** | **Detenerse, asumir físico y exigir identificación inequívoca**. La mención «PLCSIM libre» de AGENTS solo aplica a un destino inequívocamente virtual con las compuertas correspondientes; nunca autoriza descargar a un PLC real sin confirmación explícita en ese momento | [AGENTS, apartado 3.1](../AGENTS.md), [guía segura](guia-inicio.md) |
| **Handoff antiguo o evidencia local ausente** | Verificar fecha y procedencia; no convertir instalación en aceptación y **no inventar archivos** para reparar una evidencia perdida | [Estado D1](auditoria-documental/D1-estado-contrastado.md), [evidencias D5](evidencias-historico.md) |
| **Binario MCP inexistente o CI remota sin ejecución observada** | No configurar ni ejecutar servidores por suposición; no afirmar que GitHub CI esté verde por haber pasado los tests locales | [Primer uso](guia-inicio.md), [validación D7](validacion-documental.md) |

Estas paradas son **ayudas de lectura**, no permisos nuevos: prevalecen [AGENTS](../AGENTS.md), [SECURITY](../SECURITY.md), los contratos del código y la autorización específica del operador.

## Fuente de verdad, mantenimiento y estado

**No duplicamos manuales:** el README raíz explica qué es el proyecto; este índice indica **dónde leer**. Cada receta conserva sus pasos en `10-kb/`; cada MCP mantiene instalación/flags en su carpeta; las decisiones mantienen su texto y fecha en ADR; las pruebas conservan procedencia en actas y evidencias. [CONTRIBUTING](../CONTRIBUTING.md) recoge el criterio editorial.

- **Arquitectura:** [la referencia D4](arquitectura-contratos.md) es la fuente editorial contrastada con código local y registra contratos, fechas y límites. El diagrama del README es introductorio; `00-meta/01-arquitectura.md` es histórico y `docs/system-map/` sigue en `draft` sin los gates para activar.
- **CLI:** el catálogo **87/14** y el fix local C1 proceden de `T-IA-Portal-cli-anything`; no están integrados al HEAD principal. El CLI se mantiene separado hasta C5; sus [nueve enlaces ordinarios defectuosos](auditoria-documental/C2-enlaces-cli.csv) se han inventariado pero no corregido en el worktree ajeno.
- **Evidencias:** [índice canónico D5](evidencias-historico.md), [catálogo de afirmaciones](auditoria-documental/D5-evidencias.csv) y [registro de ausencias](auditoria-documental/D5-ausencias.csv). `70-runs/`, `90-tmp/`, proyectos de cliente y ejemplos de terceros locales no se publican; D5 verifica disponibilidad y procedencia, no repite pruebas TIA.
- **Fases siguientes:** [D3 instalación/clon limpio](guia-inicio.md), [D4 arquitectura](arquitectura-contratos.md), [D5 evidencia/histórico](evidencias-historico.md), [D6 saneamiento](auditoria-documental/D6.md) y [D7 validación offline](validacion-documental.md), sin repetir TIA live; [D8 lectura guiada reproducible](auditoria-documental/D8.md) está cerrada documentalmente (no equivale a test humano/LLM independiente); [D9 auditoría final](auditoria-documental/D9.md) realizada con **G9 BLOCKED por identidad del PLC**; ver [matriz A-01–A-14](auditoria-documental/D9-aceptacion.csv), [backlog](auditoria-documental/D9-backlog.csv) y [política de mantenimiento](mantenimiento-documental.md). El [plan de cierre C0–C6](auditoria-documental/D9-plan-cierre.md) deja definidas las tareas y pruebas aún pendientes.

Si un enlace del índice deja de funcionar, actualizar **el enlace o la fuente**, no copiar el documento completo en otro lugar. No convertir un informe `REPORTED` en capacidad `VERIFIED` por un cambio editorial.


## Estado de cierre documental P4

[Reauditoria C6](auditoria-documental/C6.md) y [matriz A-01 a A-14](auditoria-documental/C6-reevaluacion-criterios.csv). Documentacion validada localmente con limites declarados, **G9 BLOCKED** hasta C1 integrado, lector C3 independiente, derechos y credenciales confirmados y CI del commit publicado.


## Estado C1 despu?s de P4 (13/11/2026)

[Integraci?n C1 preparada en Git](auditoria-documental/C1-integracion-index-20261113.md):
seguridad de identidad y validador de fixtures integrados en el ?ndice,
**201 tests offline PASS**. G9 sigue BLOCKED por aceptaci?n MCP,
lector C3 independiente, CI y derechos/credenciales. La referencia
anterior de P4 a C1 no integrado describe el corte hist?rico previo.
