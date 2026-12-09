# Glosario operativo — contratos y evidencia

> **DOC-V2 D6 · 2026-11-12.** Aclara términos que tienen significados diferentes entre scripts, CLI, MCP e informes históricos. **No concede permisos ni sustituye [AGENTS](../AGENTS.md) o [SECURITY](../SECURITY.md)**. Fuentes: [arquitectura D4](arquitectura-contratos.md) y [registro de evidencia D5](evidencias-historico.md).

| Término | Significado para leer este repositorio | No confundir con |
|---|---|---|
| **`fixture`** | Copia de proyecto **desechable y declarada**, con manifiesto, origen y backup controlados para un ensayo | Proyecto original o de cliente; escribir un marcador «disposable» no demuestra autorización |
| **`mock`** | Respuesta sintética de arnés o transporte offline, sin llamadas reales a Siemens | Prueba Openness/PLC/PLCSIM real, ni compatibilidad de versión |
| **`isolated`** | Modalidad que usa instancia/proyecto aislado y exige condiciones de fixture según servidor o runner | Seguridad absoluta, permiso automático de escritura o PLC físico |
| **`attached`** | Sesión asociada a una instancia de TIA existente, cuya propiedad, estado y concurrencia deben verificarse | Proyecto desechable automáticamente; `Connect` no equivale siempre a `Attach` ([ADR-012](../00-meta/decisiones/ADR-012-connect-no-es-attach.md)) |
| **`read`** | Perfil MCP por defecto que configura `tia-inspect`; a nivel CLI, categoría de herramienta del registro | Demostración de que cualquier operación etiquetada «lectura» esté libre de efectos sobre el servidor |
| **`write`** | Perfil/operación con preflights de fixture, backup, estado y autorización según ruta de entrada | Un `--apply` solo; las compuertas CLI y PowerShell no son intercambiables |
| **`full`** | Perfil de configuración MCP que incluye más servidores/herramientas bajo condiciones expresas | Modo libre, privilegio sobre PLC físico o bypass de seguridad |
| **`online`** | Estado/interacción que puede involucrar dispositivo virtual o real; exige destino inequívoco y restricciones | Equivalencia entre CPU virtual y hardware de producción |
| **`verified: true`** | Marca declarativa en `capabilities.json` del CLI para un verbo, con alcance de la fuente que la asignó | Que los 22 verbos marcados estén aceptados live, ni permiso de usar todos los verbos |
| **`VERIFIED_STATIC`** | Archivo, manifest o implementación inspeccionados en una fecha concreta | Comportamiento vivo, resultado de fábrica ni revisión de datos de cliente |
| **`REPORTED_LIVE`** | Informe fechado que declara haber ejecutado una prueba contra TIA/PLCSIM en un caso concreto | Ejecución **nueva** e independiente durante la fase documental |
| **`accepted / aceptado`** | Aceptación con **criterio, target, versión, fechas y resultados definidos** en el informe específico | Aceptación del producto entero, certificación industrial ni autorización de descarga |
| **`snapshot`** | Fotografía fechada del entorno, script o decisión histórica | Fuente actual sin revalidar; los cambios posteriores deben agregarse con procedencia |
| **`NOT RECOVERED` / `NOT VERIFIED`** | Respectivamente un archivo no localizado hoy o una prueba no realizada/verificada en el alcance declarado | Negación de que alguna vez existiera o se ejecutara la prueba |

**Regla de precedencia:** política de seguridad y código/contrato real de cada ruta → evidencia reproducible con fecha → informes fechados → guías conceptuales. La orden concreta del operador y el alcance de la autorización siguen siendo obligatorios. Un resultado `mock` jamás se renombra a `accepted live` para que pase una auditoría.

**Al actualizar:** revisar la [matriz de impacto D4](auditoria-documental/D4-impacto.csv), el [catálogo de evidencia D5](auditoria-documental/D5-evidencias.csv) y [CONTRIBUTING](../CONTRIBUTING.md). Evitar glosarios alternativos en los README de MCP, en el CLI o en ADR históricos.
