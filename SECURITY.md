# Seguridad y confidencialidad

Este repositorio contiene herramientas y conocimiento genérico para TIA Portal. Se considera
público. Los proyectos de cliente, `.ap20`, documentación eléctrica, contraseñas, safety y
know-how protegido deben permanecer fuera del repositorio y en un repositorio privado separado.

Antes de publicar o compartir un paquete:

1. Ejecuta `30-tools/scripts/Audit-PublicBoundary.ps1`.
2. Comprueba que no hay archivos prohibidos rastreados por Git.
3. Revisa manualmente los nombres y comentarios de ejemplos para eliminar datos de cliente.
4. No incluyas credenciales, passwords de Openness, licencias ni configuraciones de red reales.

Un agente puede leer y modificar proyectos dentro del alcance del usuario, pero no debe copiar
automáticamente contenido de `40-projects/` a la base de conocimiento, librería o paquete público.

## Frontera de las pruebas y evidencias

- El primer uso se limita al modo MOCK, con estado temporal aislado. No seleccionar auto, stdio, daemon, ni servidores nativos para una demostración pública. Las pruebas mock no prueban comportamiento de TIA Portal, PLC ni HMI.
- Los informes de registro de Windows, autorización Openness, listas de ejecutables, hashes de instalación, rutas locales y reportes de sesiones son evidencia del operador. No deben versionarse; conserva solo resultados anonimizados que hayan sido revisados.
- Un reporte JSON generado puede contener metadatos de rutas. Revisa antes de compartir, incluso si las fuentes de ejemplo son ficticias.
- La limpieza del árbol actual no elimina datos de commits anteriores, ramas, etiquetas, clones o cachés. No reescribir ni borrar historial sin plan y autorización explícita.
- Reporta vulnerabilidades de forma privada; no subas credenciales, proyectos reales ni detalles de seguridad de instalaciones a issues.
