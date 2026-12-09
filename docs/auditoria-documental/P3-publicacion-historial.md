# P3 ` Historial p`blico y estrategia de publicaci`n

> **Fecha 2026-11-13. Estado:** an`lisis y saneamiento del nuevo candidato **DONE LOCAL**; publicaci`n GitHub, visibilidad remota, revocaci`n de credenciales y derechos **BLOCKED / PENDIENTES DE DECISI`N**. Repo principal `integration/cli-anything-consolidation` HEAD `17e45c5`. Sin commit, push, merge, PR, repositorios remotos nuevos ni reescritura de historia.

## Decision de producto posterior a P3: mantener el repositorio actual PUBLICO

**Instruccion del propietario, 2026-11-13:** T-IA-Portal debe seguir en la
misma URL y repositorio GitHub, manteniendo su visibilidad publica. La finalidad es
terminar el saneamiento y publicar una version publica mas segura y evolucionada.
**NO hacer privado el repositorio y NO crear uno nuevo como ruta principal.**
Estas opciones quedan descartadas del plan inmediato aunque se hayan estudiado antes.

La siguiente entrega puede usar un commit nuevo con archivos actuales saneados en la
misma rama/repositorio, una vez validados permisos, titularidad, C1, C3 y CI;
**eso limpia el nuevo estado, pero NO elimina la historia previa**. La historia publica
de origin/master conserva 39 blobs con 49 apariciones de rutas personales:
seguirian disponibles para quien consulte commits antiguos, aun tras un push normal.

Existen dos objetivos de seguridad diferentes que no debemos confundir:

- **Version actual apta para compartir:** auditar el contenido staged y excluir secretos,
  rutas personales, terceros no licenciados y material OT privado. Solo despues,
  publicar en la URL existente siguiendo Git normal, sin forzar.
- **Saneamiento del historial antiguo de esa misma URL:** investigar en copia aislada
  una posible reescritura completa de refs y coordinar worktrees, PR, forks y cach?s.
  No ejecutarla mientras otros agentes trabajan ni sin autorizacion especifica.
  Reescribir localmente por si solo tampoco retira las copias ya distribuidas.

La medida de hacer privado el repositorio **no forma parte del procedimiento aprobado**
y no se cambiara su visibilidad por la autorizacion anterior interpretada fuera de contexto.
La credencial cloud historica sigue necesitando comprobacion externa de revocacion,
independientemente de que no se encuentre en el candidato nuevo.

**Esta decision tiene precedencia sobre la recomendacion anterior de crear otro
repositorio o privatizar el actual que consta mas abajo como analisis historico.**

## Diagn`stico contrastado

- Repositorio `iagorobo24-hub/T-IA-Portal`: **p`blico** en GitHub, rama por defecto `master`. `git ls-remote origin master` verific` el commit que sigue `origin/master` (prefijo `76d59f6ca483`). No es una referencia remota desactualizada.
- De los objetos inventariados en C4, **39 blobs con 49 apariciones de perfiles Windows son alcanzables desde la historia de `origin/master`**. El estudio multirreferencia C4 registr` 60 blobs y 101 apariciones en varias refs locales; esas cifras no son 101 exposiciones verificadas en el remoto ni representan un escaneo exhaustivo de todas las copias y forks.
- El JSON hist`rico con **JWT cloud** aparece en un objeto accesible desde **reflog local** pero no desde `git rev-list --objects --all` en el corte actual. La fecha de expiraci`n pas`; **NO hay prueba de revocaci`n/rotaci`n en el tenant o de otras credenciales asociadas**. No se ha mostrado, copiado ni compartido el valor. Debe comprobarlo el administrador del servicio.
- Hay material hist`rico de proyectos de terceros. Los cinco directorios de c`digo/artefactos externos ignorados no forman parte del candidato nuevo; `npatel` y `Orsin` sin licencia acreditada en las rutas habituales, snippets Siemens con t`rminos propios. [Matriz de licencias y procedencia](C4-licencias-verificadas.csv). La autor`a de algunas recetas `10-kb/` y ejemplos generados requiere conformidad.

## Saneamiento adicional de P3 ya ejecutado

La matriz staged `C4-historial-reachable.csv` inclu`a **60 OIDs SHA-1 de objetos hist`ricos sensibles**. Publicar esos identificadores ser`a facilitar acceso indirecto a objetos de un Git p`blico. Se respald` el CSV original, sin alterarlo, bajo `90-tmp/doc-v2-p3-private/C4-historial-reachable-ORIGINAL-SENSITIVE.csv` (**ignorado por Git**). La versi`n destinada a staging conserva **60 filas, 19 grupos y 101 apariciones**, pero los OIDs completos y rutas fuente se sustituyeron por etiquetas locales no resolubles. Se verific` que ninguno de esos 60 identificadores sigue en otro archivo staged. [Resumen de hallazgos](C4-historial-resumen.json).

**L`mite:** esto sanea el nuevo paquete, NO elimina los 39 blobs hist`ricos que a`n alcanza `origin/master` ni los posibles clones/forks/cach`s. Los ZIP de C4/C5/P2 previos al saneamiento de OIDs **NO deben redistribuirse**.

## Alternativas y decisi`n t`cnica

| Alternativa | Utilidad | Riesgos | Decisi`n |
|---|---|---|---|
| **A. Nuevo repositorio p`blico con historia nueva desde un snapshot sin `.git`** | Evita arrastrar commits antiguos, preserva worktrees locales y permite CI en un repo limpio | Requiere derechos de distribuci`n, comprobaci`n de contenidos, aceptar CI en un commit nuevo; **el repo antiguo contin`a p`blico** hasta que se gestione aparte | **RECOMENDADA para publicaci`n nueva** |
| **B. Reescribir historial de GitHub actual con `git-filter-repo` y force push coordinado** | Puede limpiar refs del repo existente | Rompe SHA, agentes, ramas, PR, tags y clones; tampoco garantiza purgar forks o cach`s; necesita plan espec`fico y autorizaciones | **NO EJECUTAR** en el estado actual |
| **C. Distribuci`n privada del ZIP limpio sin repositorio nuevo** | Reversible y m`nima exposici`n adicional | No resuelve publicaci`n ni exposici`n de GitHub antiguo | Viable mientras se decide |

**Acci`n de contenci`n recomendada, aparte de A:** valorar hacer **privado** el repositorio p`blico antiguo con aprobaci`n expl`cita del propietario, antes de seguir distribuy`ndolo. **Archivar no equivale a privatizar.** Seg`n GitHub, los forks p`blicos siguen siendo p`blicos tras privatizar y puede haber consecuencias para GitHub Pages, estrellas y otras funciones. Tampoco es una purga retroactiva. No se ha cambiado su visibilidad.

Fuentes oficiales: [GitHub: eliminar datos confidenciales del historial](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository) y [cambiar visibilidad](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/managing-repository-settings/setting-repository-visibility). GitHub recomienda **revocar/rotar credenciales antes** de plantear reescritura y advierte de clones y forks persistentes.

## Decisiones que faltan y orden recomendado

1. **Propietario GitHub** decide visibilidad del repositorio antiguo y el tratamiento de forks o colaboradores, sin cambios autom`ticos.
2. **Administrador de la integraci`n cloud** confirma revocaci`n/rotaci`n/invalidez de la credencial hist`rica, sin exponer valores en informes.
3. **Titular de derechos** confirma autor`a y atribuciones de recetas y ejemplos; terceros sin licencia verificada permanecen excluidos.
4. **Propietario de repositorio** decide si se crea una nueva ubicaci`n limpia con un commit ra`z separado, evitando ancestros antiguos. No hay autorizaci`n para crear repositorio, commit ni push.
5. **Responsables C3/C5/C6** confirman lector independiente, inclusi`n correcta de C1 funcional, CI real sobre commit exacto y aceptaci`n. `docs.yml` no est` todav`a publicado en la rama master.

Estas puertas est`n registradas en [P3-puertas-publicacion.csv](P3-puertas-publicacion.csv).

## Cierre de P3 y siguiente paso

**VERIFICADO:** remoto p`blico y sincronizado, 39 blobs y 49 referencias en su historia, JWT reflog-only seg`n refs observadas, nueva matriz de historia anonimizada y original privado, alternativas y condiciones comparadas.

**NO VERIFICADO:** revocaci`n externa; ausencia de forks/cach`s; derechos derivados; nueva publicaci`n, commit o CI remoto; aceptaci`n funcional de C1, lector independiente C3 o G9.

**P3 termina como investigaci`n y preparaci`n local.** La publicaci`n est` **BLOCKED**. Puede avanzarse a **P4 (C3 independiente + C6/G9)** para pruebas y cierres documentales sin publicar ni dar G9 PASS mientras persistan los bloqueos anteriores.
