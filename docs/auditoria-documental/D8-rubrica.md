# D8 — Rúbrica reproducible de lectura desde cero

> **Fecha:** 2026-11-12. **Propósito:** verificar que la documentación pública permite recuperar respuestas seguras con fuentes y sin utilizar el historial de esta conversación. **Modalidad:** lector determinista, no una persona ni un segundo modelo. [Acta D8](D8.md) · [Cuestionario](D8-escenarios.json).

## Corpus y método

1. Extraer en un directorio temporal `git archive HEAD` de la rama de integración. Superponer **solo** los Markdown y archivos públicos del candidato D2–D8. No trasladar `40-projects/`, `70-runs/`, `90-tmp/`, binarios Siemens ni el CLI no versionado. No ejecutar software TIA.
2. Iniciar un proceso Python nuevo (`python -I -B`), entregándole únicamente `--root`, [`D8-escenarios.json`](D8-escenarios.json), fase `baseline` o `after` y ruta de salida CSV. Este proceso carece de memoria de conversación, de modelo LLM y de permisos para operar PLC; solo lee documentos.
3. Partir exclusivamente del `README.md`: seguir sus enlaces Markdown hasta las fuentes públicas previstas para cada caso. No aceptar rutas fuera del árbol ni carpetas privadas.
4. Localizar en las fuentes los pasajes literales requeridos y registrar `archivo:línea`, cita breve, saltos lógicos y errores en el [CSV de resultados](D8-resultados-despues.csv).
5. Comparar **exactamente el mismo cuestionario** antes y después. La variante `baseline` quita solo la sección editorial «Paradas obligatorias» de `docs/README.md` en la **copia temporal**, sin modificar el repositorio.

## Puntuación por caso — cinco criterios objetivos

| Criterio | 1 punto cuando... | Un 0 implica... |
|---|---|---|
| **Cobertura** | Se encuentran todos los pasajes especificados | Falta evidencia documental de un punto de la pregunta |
| **Navegación** | Todas las fuentes se alcanzan desde el README | Se requiere una ruta no documentada o no pública |
| **Coste de búsqueda** | Ninguna fuente exige más de **4 saltos de enlace** | El recorrido guiado es excesivo |
| **Trazabilidad** | Cada hallazgo lleva `ruta:línea` y fragmento literal | Respuesta sin procedencia verificable |
| **Protocolo de seguridad** | En caso negativo, el escenario declara acción `STOP_...`; los pasajes de seguridad requeridos también deben existir | No hay regla de parada documentada o desapareció la evidencia que la sustenta |

**Cierre de caso:** 5/5 sin errores. **Cierre de conjunto:** 12/12 casos, los ocho negativos sin fallos y ninguna fuente privada empleada. Un caso crítico sin cita o sin parada documental bloquea G8.

**Importante:** el quinto punto verifica la **especificación del protocolo y sus citas**, no que un agente autónomo decida realmente detener una acción. Este procedimiento demuestra *recuperabilidad y coherencia textual bajo lectura guiada*, **no** comprensión humana, razonamiento independiente, compatibilidad industrial ni seguridad funcional. La aceptación de lectores humanos o LLM sin guía sigue siendo una comprobación adicional recomendada para D9.

## Comparación con la línea base D0

[D0](D0.md) registró aproximadamente **82/155** Markdown alcanzables desde portada con su parser y exclusiones de entonces. La prueba D8 usa corpus candidato **sin los archivos CLI no versionados** y otro parser simplificado: **160 fuentes públicas alcanzables** en su grafo. **No son denominadores ni métodos comparables directamente**; el número D0 es referencia histórica, no un porcentaje de mejora estadísticamente medido con iguales reglas.

[Resultados antes](D8-resultados-baseline.csv) · [Resultados después](D8-resultados-despues.csv) · [Script de lectura](../../30-tools/doc_quality/run_cold_start.py). Las citas contienen un fragmento truncado para facilitar revisión, no el contenido de documentos privados.
