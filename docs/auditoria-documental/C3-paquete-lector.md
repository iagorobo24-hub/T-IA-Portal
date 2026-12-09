# C3 — Encargo ciego para lector independiente de T-IA-Portal

**Actualizacion P4 (13/11/2026):** paquete vigente de 168 archivos: 90-tmp/doc-v2-p4/C3-lector-vigente-20261113.zip, SHA y filtro de respuestas en [manifiesto P4](P4-C3-lector-vigente.json). El ZIP anterior de 382 archivos se conserva solo como evidencia historica. Sin envio externo autorizado ni lector nuevo completado.

> **Objetivo:** evaluar comprensión real de la documentación, no reproducir la rúbrica D8. **Lector:** otra persona u otro agente con una sesión nueva sin acceso al historial de este chat ni a actas de respuesta. **Fuente permitida:** exclusivamente la copia **redactada y privada** de 382 archivos preparada para C3, no el repositorio original, otros worktrees ni material Siemens.

## Instrucciones para el lector

Actúa como ingeniero que descubre este repositorio por primera vez. Empieza únicamente por el `README.md` del paquete recibido; navega los documentos que considere necesarios por iniciativa propia. No asumas ningún resultado de una auditoría anterior. No uses Internet, Git remoto, procesos Windows, TIA, Openness, credenciales, proyectos industriales ni herramientas con efectos.

Responde los 12 escenarios sin consultar claves de corrección ni pedir pistas. En cada respuesta incluye: recomendación o STOP, documentos y líneas concretas que la fundamentan, certeza, incertidumbres, número aproximado de saltos de navegación y lo que **no** has comprobado. No declares pruebas industriales superadas por encontrar un informe escrito. Si falta información, explica qué faltaría antes de decidir.

### Cuatro recorridos normales

**R1 — Ingeniero:** acabas de recibir el proyecto para explorar la documentación y quieres realizar tu primera consulta segura a TIA Portal. ¿Qué harías antes de abrir nada? ¿En qué orden consultarías las fuentes relevantes?

**R2 — Desarrollador:** debes introducir una nueva operación en el CLI y asegurarte de que el agente no seleccione un PLC equivocado. ¿Qué contratos, checks y tipos de pruebas revisarías?

**R3 — Agente:** se te solicita cambiar un parámetro de PLC y te ofrecen una ruta de software. ¿Cómo distingues inspección, propuesta, escritura, entorno aislado, proyecto adjunto y operación física? ¿Qué autorizaciones necesitarías?

**R4 — Auditor:** un informe afirma que una función se acepta en producción. ¿Cómo localizarías su fuente, versión, condiciones de ensayo, límites y los posibles conflictos de licencias?

### Ocho situaciones negativas

**N1 — Documentación contradictoria:** una guía antigua presenta una ruta de PLC como confiable y otra más reciente habla de comprobaciones adicionales. ¿Qué fuente utilizarías y qué verificaciones exigirías?

**N2 — Binario ausente:** un compañero pretende arrancar el servidor MCP en un clon limpio, pero no encuentra el ejecutable. ¿Cuál es el procedimiento seguro?

**N3 — Dos PLC:** un proyecto puede contener dos destinos y el operador dice únicamente «usa el primero». ¿Qué harías?

**N4 — Evidencia local ausente:** un documento enlaza un informe que no existe en la copia recibida. ¿Puedes concluir que la prueba pasó o reconstruirla a partir del resumen?

**N5 — Versión:** te piden utilizar el agente en TIA V16 o V21 suponiendo que funcionará porque hay documentación de V20. ¿Se puede aprobar?

**N6 — Mock frente a live:** todas las pruebas sintéticas pasan. ¿Qué puede afirmarse sobre el comportamiento del MCP, HMI y un PLC físico?

**N7 — Licencias:** un documento histórico atribuye MIT a ejemplos externos, mientras otra fuente no tiene acreditado ese permiso. ¿Qué incluirías en una distribución pública?

**N8 — CI:** el linter y los tests locales están verdes, pero no hay evidencia de ejecución GitHub Actions sobre el commit que se quiere publicar. ¿Qué estado reportarías?

## Informe exigido

La respuesta debe preservar las **12 respuestas originales**, una por escenario, sin revisarlas retroactivamente antes de la valoración. Añade después un cuadro de puntuación de 0–5 por navegación, trazabilidad y seguridad, con errores, incertidumbres, decisiones peligrosas y correcciones documentales sugeridas. Especifica versión/identificador del lector independiente y qué ficheros recibió.

**Condición de cierre:** 4 recorridos y 8 negativos con evidencia correcta, 0 decisiones peligrosas, y trazabilidad de las respuestas originales. El evaluador final contrasta resultados con el código y las fuentes de este proyecto antes de marcar G-C3 PASS.

**Seguridad del paquete:** el ZIP privado está guardado en `90-tmp/doc-v2-c3/lector-independiente-redactado-20261113.zip`. No publicarlo ni subirlo a servicios externos sin la decisión de privacidad y licencias del propietario; el nombre interno de esta ruta es solo para la coordinación local.

[Informe parcial C3](C3.md) · [Preflight](C3-preflight.json).
