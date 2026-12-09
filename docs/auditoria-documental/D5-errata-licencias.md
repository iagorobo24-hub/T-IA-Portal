# D5 — Fe de erratas documental sobre licencias de terceros

> **Fecha:** 2026-11-12. **Estado:** fe de erratas **separada** de ADR-005; no modifica ni sustituye silenciosamente la decisión histórica. **No es asesoramiento legal ni una nueva auditoría jurídica de los repositorios upstream.** [Volver al índice de evidencia](../evidencias-historico.md).

## Afirmación histórica que NO se debe aplicar

[ADR-005 — Estrategia de versionado](../../00-meta/decisiones/ADR-005-git.md), fechado 2026-09-14, afirma que los proyectos de `npatel` y `Orsin` son MIT. El [registro local de licencias](../../50-examples/LICENCIAS.md), revisado el 25/10/2026, **no identificó licencia declarada** en los repositorios de origen. El [NOTICE](../../TIA-Claude_Portable/docs/NOTICE-THIRD-PARTY.md) distingue además la licencia específica de Siemens frente a MIT. **No interpretar una ausencia de licencia declarada como permiso de reutilización o distribución.**

### Estado Git y archivos locales comprobados el 12/11/2026

- `git ls-files` recoge **solo las cinco fichas `FICHA.md` propias** de las cuatro carpetas npatel y la carpeta Orsin.
- Aun así, el sistema de archivos conserva **581 archivos locales** bajo cinco carpetas asociadas a ejemplos de terceros (76 + 61 + 67 + 181 + 196). **No se auditó la autoría individual de esos ficheros.** Se contaron **nombres/extensiones**, no se copiaron ni inspeccionaron contenidos privados, ni se calcularon hashes.
- El commit histórico `a7aba0a` **existe** en el repositorio (`git cat-file -t` devuelve `commit`). Esto verifica el identificador, **no** que el historial Git esté libre de contenido ajeno; [LICENCIAS](../../50-examples/LICENCIAS.md) advierte de blobs del historial.
- [Build-PortablePackage.ps1](../../TIA-Claude_Portable/build/Build-PortablePackage.ps1) tiene una salida de `Examples` que copia el contenido local de `50-examples`. Por ello **no construir, enviar ni publicar automáticamente ese paquete** sin inspección de licencia, privacidad y del manifiesto de salida. La separación de Core y Examples no elimina este riesgo.
- `50-examples/siemens-snippets` solo versiona un README propio; los snippets externos están sometidos a los términos específicos Siemens, **no** a la licencia MIT general de este repositorio.

### Disposición segura

**CONFIRMED DOCUMENT CONFLICT (P1 de publicación):** el texto de ADR-005 no puede utilizarse como base para atribuir licencias ni aprobar redistribución. Conservar el ADR intacto como documento histórico; esta nota es su corrección visible y fechada, mientras un responsable autorizado decide si procede un ADR sucesor.

**NOT VERIFIED:** que haya cambiado la licencia upstream después del 25/10/2026, que un determinado archivo local permita redistribución, que todos los objetos del historial Git estén depurados o que el paquete Examples sea seguro. Cualquier futura publicación exige revisión de contenido y permisos, **no** borrado ciego, `git filter-repo`, `force-push` ni copia a Git durante DOC-V2.

**Protección de cliente:** el material que pueda contener datos de planta, proyectos industriales, configuraciones, nombres de cliente o secretos queda en el entorno local autorizado. No se incluirá en una versión pública por estar físicamente dentro de la carpeta de un ejemplo.

[Fuente de políticas de seguridad](../../SECURITY.md) · [Tabla de licencias](../../50-examples/LICENCIAS.md) · [Registro de evidencias D5](D5-evidencias.csv).
