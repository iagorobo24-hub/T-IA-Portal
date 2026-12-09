# Mantenimiento documental — T-IA-Portal

> **Política operativa DOC-V2 D9 · 2026-11-12.** Aplica a la documentación técnica y contratos de agentes. Este documento no concede permisos sobre TIA, proyectos o PLC ni sustituye [AGENTS](../AGENTS.md) y [SECURITY](../SECURITY.md). [Auditoría final D9](auditoria-documental/D9.md) · [backlog residual](auditoria-documental/D9-backlog.csv).

**Reconciliación del renombrado 13/11/2026:** las carpetas de trabajo usan `T-IA-Portal*`. Mantener identificadores internos de componentes (por ejemplo `TIA-Claude_Portable` o variables de estado) mientras el código los utilice; las referencias históricas quedan fechadas. [C2](auditoria-documental/C2.md).

## Quién actualiza qué

**Responsable del cambio = responsable de actualizar la documentación afectada en ese mismo cambio.** El dueño de cada subsistema debe mantener sus guías, contrato y pruebas; el revisor editorial verifica coherencia transversal. Si un fichero pertenece a un agente concurrente, no se reescribe sin coordinar su titularidad. La [matriz de impacto D4](auditoria-documental/D4-impacto.csv) indica los consumidores principales; [CONTRIBUTING](../CONTRIBUTING.md) establece el proceso de contribución.

| Evento | Documentación o prueba que debe acompañarlo |
|---|---|
| Nuevo verbo CLI/MCP, perfil o modificación de binding, backend o gate | Actualizar arquitectura D4 o sucesora, README del componente, tabla de capacidades y tests negativos. **Bloquear aceptación del cambio** si no se ha comprobado la identidad del target o faltan metadatos Safety |
| Cambios de seguridad, permissions, descarga a PLC, integración `attached` o fixture `isolated` | Revisar AGENTS, SECURITY, glosario, entrada de la guía y tests de STOP. **No degradar compuertas para que un test pase** |
| Nueva versión TIA/Openness/WinCC/PLCSIM | Anotar versión, build, fuente, fecha, host genérico, limitaciones, compatibilidad de CPU y estado `INSTALLED`/`MOCK`/`REPORTED_LIVE`/`ACCEPTED`. No extrapolar de V20 a V16/V21 |
| Instalación, publicación o modificación del paquete portable | Reproducir clon limpio, binarios requeridos, licencias, frontera público/privado, hash, rutas, readme de instalación y revisión del contenido de `Examples` |
| Nueva aceptación o informe | Registrar escenario, fecha de ejecución, fuente, rama/commit, target virtual o físico, resultado y evidencia consultable. No llamar `VERIFIED_LIVE` a informe ajeno o prueba mock |
| ADR, arquitectura o material histórico corregido | Preservar el original, añadir corrección/sucesor fechado e indexado; no convertir `draft` en vigente por cambiar el índice |
| Cambios de navegación y guías | Ejecutar checker D7, pruebas D8 relevantes y `git diff --check`; corregir la fuente, no duplicar documentos para ocultar enlaces rotos |

## Puertas y frecuencia

1. **En cada cambio material:** autor y revisor comprueban el diff, contratos, enlaces, evidencias, compatibilidad y tests relevantes. No publicar solo un workflow mientras falten guías o archivos de dependencia.
2. **Antes de cada merge, release, instalación en otro ordenador o distribución:** revisar primero Git/autoría concurrida, ejecutar el validador en un **checkout público limpio**; validar lo que no sea reproducible e indicar `NOT_RUN`. Evaluar licencias y secretos también en artefactos generados, historial y paquete de ejemplos.
3. **Antes de escribir o descargar a cualquier PLC:** la política de seguridad del operador prevalece. Comprobar destino exacto, autorización actual cuando corresponde, fixture/backup, rosters, lectura completa y Safety. **La auditoría D9 mantiene abierto un P0 de binding explícito y bloquea su aceptación**: consultar [D9-backlog.csv](auditoria-documental/D9-backlog.csv).
4. **Revisión periódica opcional:** trimestral **solo si se designa responsable**; no dar por realizada una revisión por el paso del tiempo. Revisar incidencias P0/P1, URL externas y cambios de versiones upstream.

## Comprobación local sin Siemens

```powershell
.\30-tools\scripts\Invoke-DocumentationChecks.ps1 -WithTests
git diff --check
```

El wrapper D7 emplea Python y PowerShell, sin TIA. Una salida local PASS no certifica GitHub Actions ni una prueba funcional industrial. Leer [guía D7](validacion-documental.md), [acta D8](auditoria-documental/D8.md) y [auditoría D9](auditoria-documental/D9.md).

## Criterios de publicación y custodia de deuda

- Publicar los cambios de **una unidad coherente** (guías D2–D9, correcciones D6, validador D7 y tests) solo tras inspeccionar el estado Git y obtener autorización. No añadir automáticamente `40-projects/`, `70-runs/`, `90-tmp/`, software Siemens ni material externo sin licencia.
- Un fallo P0 de identificación de PLC, Safety, descarga o privacidad no se convierte en `WAIVED`. **Conservar G9 BLOCKED** hasta evidencia de corrección y prueba. Las limitaciones locales D7/D8 tampoco se deben llamar CI o aceptación humana independiente.
- Una entrada del [backlog D9](auditoria-documental/D9-backlog.csv) solo se cierra por su **criterio verificable**, con test, diff, rol responsable y fecha; actualizar entonces la evidencia, el estado del plan y los índices. No eliminar tareas únicamente por haber escrito una advertencia.
- Si faltan archivos de evidencia privada, registrar `NOT_RECOVERED` sin inventar pruebas ni copiar datos sensibles. Las 23 referencias D5 no son una excusa para publicar ficheros privados.

**Fuente de decisiones:** [ADR](../00-meta/decisiones/README.md) · [evidencia histórica](evidencias-historico.md) · [tabla de versionado](tia/06-capacidades-por-version.md) · [seguridad](../SECURITY.md).
