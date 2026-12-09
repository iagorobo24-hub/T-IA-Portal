# C4 — Saneamiento local aplicado e historial pendiente

> **Fecha:** 2026-11-13 · **Estado:** 13/13 archivos fuente saneados y validados estáticamente. **Publicación Git BLOQUEADA** por datos que aún constan en historia alcanzable y ramas remotas. Ningún commit, stage, merge, reescritura, force push ni modificación del worktree Openness V20.
**Actualización de cierre:** [cierre C4](C4-cierre-condicionado.md), [matriz de licencias](C4-licencias-verificadas.csv), [revisión de direcciones de red](C4-redes-revision.csv). El paquete privado final contiene **399 archivos**; se han validado 996 enlaces y 15/15 tests sobre un ZIP extraído. La publicación y el historial siguen sujetos a aprobaciones.
**Nota P3 sobre la matriz C4:** [C4-historial-reachable.csv](C4-historial-reachable.csv) contiene solo IDs an`nimos, sin OIDs SHA ni rutas reales. El original `ntegro est` en `90-tmp/doc-v2-p3-private`, ignorado por Git. [Auditor`a P3](P3-publicacion-historial.md).



## 1. Cambios aplicados

La [matriz de 13 archivos](C4-saneamiento-aplicado.csv) incluye rutas relativas, SHA-256 anterior y posterior, tipo de transformación y alcance de verificación. Las 26 coincidencias con perfiles personales de Windows detectadas en esos archivos han pasado a **0**.

- **Tres scripts PowerShell:** sustitución de rutas rígidas por rutas resueltas desde `$PSScriptRoot` y, cuando procede, `$WORKSPACE_ROOT`. Todos se analizaron con `System.Management.Automation.Language.Parser` usando la codificación UTF-8/BOM del archivo. **No se ejecutaron scripts contra Siemens, PLC o proyectos industriales.**
- **Seis JSON de la demo:** rutas de ejemplo de Windows sustituidas por ubicaciones neutras `C:\T-IA-Portal` o `C:\EXAMPLE_PROFILE`. El formato y claves JSON siguen siendo válidos. **Son datos de muestra históricos y no deben ejecutarse sin adaptar las rutas al entorno real y regenerar las evidencias.** Ningún informe histórico queda nuevamente aceptado por el cambio.
- **Cuatro Markdown históricos:** las rutas de usuario se sustituyeron por marcadores editoriales de workspace o perfil privado; se conservaron los contenidos y fechas.

Antes de tocar el working tree se guardaron **copias exactas de los 13 originales en una carpeta local ignorada por Git dentro de `90-tmp/`**. No se añadieron al índice ni se enviaron fuera del ordenador. No deben publicarse esos originales.

## 2. Auditoría de historia Git con recuentos verificables

Se revisaron **seis referencias Git locales** mediante `git rev-list --objects --all` y `git cat-file --batch`: **2.163 objetos con nombre**, **1.122 blobs**, de los cuales **1.041 blobs de texto** (13.544.998 bytes, límite 1 MB/archivo, excluidos binarios/vendor) fueron inspeccionados por patrones.

| Evidencia | Resultado |
|---|---:|
| Blobs históricos alcanzables con rutas personales | **60** |
| Coincidencias de rutas personales en esos blobs | **101** |
| Rutas de archivo distintas afectadas en historia | **19** |
| Archivos del HEAD actual que conservan referencias antiguas | **12** |
| Coincidencias personales en esos archivos del HEAD | **23** |
| Posibles asignaciones de secretos detectadas por patrón | 0 |
| Claves privadas PEM detectadas por patrón | 0 |

[Inventario histórico de objetos sin valores privados](C4-historial-reachable.csv) y [resumen de alcance](C4-historial-resumen.json). El resultado **no es una auditoría criptográfica integral**: la ausencia de patrones no descarta credenciales en otros formatos, blobs grandes, binarios o ficheros excluidos.

La consulta **`git ls-remote --heads origin`**, de solo lectura, mostró las ramas remotas `master` y `local-master-oct2026`; sus snapshots actuales contienen también rutas personales. **Sanear el working tree y hacer un commit nuevo no borra esas referencias previas de GitHub ni de los ancestros.**

Respecto a ejemplos de terceros, un parent del commit histórico `a7aba0a` contiene **77 rutas** de fuentes externas. Ese parent está disponible en reflog/objetos locales, pero **no es ancestro de ninguna de las seis referencias Git locales examinadas**. No se ha analizado el contenido completo de esos 77 archivos ni se ha descartado la existencia de otras referencias remotas o copias históricas.

## 3. Candidato de documentación sin historial

Se reconstruyó una **copia temporal externa al worktree y sin carpeta `.git`**, incorporando las correcciones de los 13 archivos y las actas DOC-V2, pero sin los directorios privados o ejemplos externos ignorados.

- **394 archivos**, **171 Markdown**, **982 enlaces internos** correctos, **0 errores documentales**.
- **15/15 tests documentales PASS**.
- Detector local: **0 rutas de perfiles Windows, 0 identificadores de usuario conocidos y 0 asignaciones de secretos del patrón aplicado**. Diez coincidencias de formato correo corresponden a decoradores de pytest en parches C1, **no** a correos auténticos.
- Manifiesto de hash de contenido y pruebas: [C4-candidato-sin-historial.json](C4-candidato-sin-historial.json).

Ese candidato queda **en almacenamiento temporal privado**, no distribuido ni convertido en commit. La revisión de licencias de todos los materiales incluidos y los procesos editoriales de C5 siguen siendo requisitos antes de publicación.

## 4. Decisiones pendientes

**No se ha reescrito Git, hecho push ni eliminado material histórico.** Las opciones futuras son: preparar un árbol limpio sin historia en un nuevo proyecto autorizado, sanear historia mediante una migración destructiva expresamente aprobada y coordinada, o mantener el trabajo privado hasta resolver los riesgos. Ninguna opción se ha ejecutado por iniciativa propia.

**C4.03 está saneado en la fuente actual, pero la puerta global `G-C4` sigue BLOQUEADA** para cualquier publicación de las ramas que arrastren esos commits. No reinterpretar el archivo [C4-preflight.json](C4-preflight.json), que representa el estado anterior a este saneamiento, como un escaneo vigente.

[Preflight inicial C4](C4.md) · [C3 independiente](C3.md) · [Plan de cierre](D9-plan-cierre.md).
