# Validación documental automática — DOC-V2 D7

> **Fecha:** 2026-11-12 · **Estado:** probado localmente y en un candidato documental aislado sin binarios Siemens. La CI remota **no se ha observado**. [Acta D7](auditoria-documental/D7.md) · [Contribución](../CONTRIBUTING.md).

## 1. Alcance y límites

- [Validador Python](../30-tools/doc_quality/check_documents.py): Python estándar, sin instalar paquetes. Analiza enlaces Markdown inline, HTML sencillo, anclas, límites del workspace, documentos obligatorios, perfil MCP de solo lectura y metadatos de evidencia.
- [15 tests positivos/negativos](../30-tools/doc_quality/tests/test_check_documents.py): directorios temporales; ningún Siemens/Openness.
- [Wrapper PowerShell](../30-tools/scripts/Invoke-DocumentationChecks.ps1): ejecuta opcionalmente las pruebas y luego el validador; error bloqueante si cualquiera falla.
- [Workflow de documentación](../.github/workflows/docs.yml): Windows, Python 3.12, permisos de lectura y un reporte JSON redactado. **Nuevo workflow independiente**: no altera la CI de producto.
- [Baseline D7](../30-tools/doc_quality/baseline.json): 11 defectos históricos de HEAD `b36a8c5`, **todos BLOCKING**, ninguno suprimido (`exceptions: []`).

La CI **no usa** [`Test-DocumentationState.ps1`](../30-tools/tests/Test-DocumentationState.ps1), que exige `70-runs/environment/latest.json`; ni [`Test-HarnessConfigDocs.ps1`](../30-tools/tests/Test-HarnessConfigDocs.ps1), que exige configuración local y binarios MCP. [`Run-WorkspaceChecks.ps1`](../30-tools/scripts/Run-WorkspaceChecks.ps1) permanece intacto, porque está bajo modificaciones concurrentes.

## 2. Ejecución local

Desde la raíz del workspace con Python 3.10+ y PowerShell:

```powershell
# Unit tests + verificador offline (sin TIA):
.\30-tools\scripts\Invoke-DocumentationChecks.ps1 -WithTests

# Verificador solo, con reporte local:
python .\30-tools\doc_quality\check_documents.py --root . --baseline .\30-tools\doc_quality\baseline.json --report .\70-runs\checks\documentation-manual.json
```

**Exit 0** = ningún error documental no permitido. **Exit no cero** = error real, tests rojos o incumplimiento de contrato. El JSON informa `passed`, recuentos, deuda tolerada y errores por ID estable. `70-runs` es únicamente un **destino de salida creado automáticamente**; la comprobación no necesita que exista ni lee allí artefactos industriales.

`--core-only` permite diagnosticar documentación histórica sin los requisitos modernos; **no se usa en CI** porque omitiría los documentos obligatorios.

## 3. Baseline de deuda y tests negativos

El archivo [baseline.json](../30-tools/doc_quality/baseline.json) registra 11 defectos en el `git archive HEAD` anterior a D6: 7 enlaces de ficheros rotos, 2 rutas fuera del root, 1 NUL y 1 destino con ancla ilegible. **No hay excepciones activas**. La CI falla ante esos defectos si reaparecen, y los IDs registrados ayudan a seguir el saneamiento hasta que se incorporen las correcciones D6.

El HEAD actual carece además de siete documentos del plan D2–D6 y del inventario D5: **8 requisitos de publicación ausentes**. Por tanto **un pipeline nuevo aislado sobre ese HEAD debe fallar**, en lugar de ocultar la ausencia de archivos mediante una allowlist. Se requiere publicar el paquete documental coherente y completo en el mismo commit autorizado.

Las 15 pruebas incluyen: fichero eliminado, salida del root, ancla inexistente, excepción antigua que no tapa error nuevo, snippet en código fence no analizado como enlace, `LOCAL_EVIDENCE` mal etiquetado, script inexistente, parámetro de Sync ausente, perfil `read` inseguro y aceptación `REPORTED_LIVE` sin fecha.

Las referencias bajo `70-runs/`, `90-tmp/` y `40-projects/` se clasifican como `local_evidence`, sin leer sus contenidos ni exigirlos en un clon limpio. Una anotación `LOCAL_EVIDENCE` aplicada a otra ruta se considera error. No se copian proyectos ni se distribuyen ejemplos de terceros.

El metadato de aceptación se controla en [D5-evidencias.csv](auditoria-documental/D5-evidencias.csv) y, cuando se empleen, en anotaciones `<!-- ACCEPTANCE: date=YYYY-MM-DD evidence=EV-... -->`. No se pretende verificar con regex la verdad de cualquier afirmación en prosa.

## 4. Verificado y no verificado

| Control | Verificado | Límite |
|---|---|---|
| Enlaces | Markdown inline/HTML simple, rutas locales y anclas de encabezados | No se cubren todos los formatos Markdown, ni URLs externas o JS |
| Documentación obligatoria | README, AGENTS, SECURITY, CONTRIBUTING, índice ADR, onboarding, arquitectura, evidencia, glosario, plan | Su presencia no prueba funcionamiento |
| Contrato de scripts | `Sync-HarnessConfigs.ps1`, parámetros y `servers.json` con read=`tia-inspect` y fixture en write/full | No ejecuta scripts ni herramientas |
| Aceptación | Filas de evidencia live con fecha y anotaciones estructuradas | No auditoría semántica ni tests PLC |
| Integración | Local: 15/15 tests, 161 Markdown, 796 enlaces internos, 219 privados, 0 errores. Candidato aislado: 158 Markdown, 770 internos, 219 privados, exit 0 | **GitHub Actions remoto NO RUN** |

La copia temporal de aceptación se generó desde `git archive HEAD` y se le superpusieron **solo archivos públicos del candidato**; se excluyó el código CLI no versionado, los binarios y `40-projects`/`70-runs`/`90-tmp`. Fue eliminada tras las pruebas. El HEAD publicado sigue siendo `b36a8c5`.

**Siguiente proceso de integración (fuera de D7):** incluir juntos validadores, documentación D2–D7 y correcciones D6 en un commit expresamente autorizado y ejecutar GitHub Actions sobre ese commit. Hasta entonces **no afirmar CI remoto verde**. No se hizo commit, push, merge, ejecución Siemens ni modificación del runner compartido.

[Plan maestro](DOC-V2-PLAN-MAESTRO.md) · [D4 contratos](arquitectura-contratos.md) · [D5 evidencias](evidencias-historico.md).
