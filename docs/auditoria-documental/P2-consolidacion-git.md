# P2 ` Consolidaci`n Git: revisi`n selectiva y prueba C1 aislada

> **Fecha:** 2026-11-13. Rama del repositorio principal: `integration/cli-anything-consolidation`, HEAD `17e45c5`. **P2 REVISI`N LOCAL PASADA, COMMIT/INTEGRACI`N FUNCIONAL/CI REMOTA NO EJECUTADOS.** No hay permiso para commit, push, merge, PR, despliegue ni reescritura de historia.

## 1. Integraci`n documental: lo comprobado

En el momento de la auditor`a exist`an 115 rutas staged verificadas con hashes por archivo y `git diff --cached --check` exit 0, sin cambios en HEAD ni en ramas remotas. [P1](P1-seguridad-informe.md) hab`a clasificado 103 apariciones RFC1918 (9 IP, 24 archivos), anonimizado 19 menciones del hostname en 16 documentos staged, y acreditado 15 tests + 12 D8 + wrapper local en un candidato limpio.

**Siete documentos compartidos fueron revisados por diff**, con estas conclusiones:

- `README.md`: recorrido DOC-V2, seguridad de PLCSIM y diferenciaci`n de mock/live; sin habilitaci`n de PLC f`sico.
- `CONTRIBUTING.md`: reglas de mantenimiento, Git y validaci`n documental.
- `00-meta/decisiones/ADR-017-runtime-unified-igual-version.md`: ajuste de referencia relativa.
- `10-kb/10-openness/capacidades-y-alcance-por-conexion.md`: precisi`n editorial sobre alcance de conexiones y tipos de pruebas.
- `10-kb/50-errores/README.md`: diff masivo de formato provocado por normalizaci`n de fin de l`nea y cambio localizado del `nico car`cter NUL a su forma textual en una l`nea de diagn`stico; las 837 l`neas siguen presentes. No se debe declarar que es solo una sustituci`n de NUL: hay adem`s normalizaci`n de l`neas.
- `50-examples/demo-cinta01/README.md`: enlace de nomenclatura y advertencia expl`cita sobre el informe de compilaci`n hist`rico ausente.
- `docs/superpowers/handoffs/2026-10-22-simulacion-unified-handoff.md`: referencias y limitaciones de evidencia hist`rica.

**Veredicto de hunks:** los siete son admisibles en una entrega documental controlada seg`n la revisi`n local. No implica aprobaci`n legal de distribuci`n ni atribuir a Siemens pruebas nuevas. Los dem`s cambios de P1 y C4 mantienen su trazabilidad con los manifiestos anteriores. Se preservan los scripts y pruebas industriales anteriores.

## 2. Estado Git y divergencia real

- Principal: `integration/cli-anything-consolidation` HEAD `17e45c5`, **11 commits delante de `origin/master` y ninguno por detr`s**. No hay un conflicto de tipo non-fast-forward con el remoto de referencia en el instante verificado. **S` arrastrar`a historia antigua** si se publicase mediante push/merge normal.
- Rama local `master`: principal 1 commit por delante. La estrategia hist`rica es objeto de P3.
- `feat/cli-anything`: respecto al principal, **8 commits exclusivos del principal y 13 del CLI**; el merge-base es `3cd2bd6b...`. No fusionar ramas indiscriminadamente.
- `fix/v20-openness-bootstrap-20261112` contin`a independiente; no se ha inspeccionado ni modificado su working tree.

La coincidencia de rutas documentales entre worktrees aparece en [C5-colisiones-worktrees.csv](C5-colisiones-worktrees.csv): 21 rutas, 16 con contenido diferente y cinco iguales en el corte anterior. Esta matriz es una fotograf`a del momento, no autorizaci`n para sobrescribir fuentes.

## 3. C1 funcional: no incluido en el stage documental

Los m`dulos `utils/binding.py`, `core/engine.py` y `tia_cli.py` **difieren entre el `rbol principal no versionado y el CLI de trabajo**. `utils/tia_backend.py` coincide en contenido, pero tampoco est` incluido en HEAD del principal. La nueva prueba `tests/test_c1_binding_identity.py` existe solo en CLI. Otros tests y scripts CLI siguen editados y el worktree CLI mantiene **24 entradas dirty/no trackeadas**.

Se cre` una **copia aislada** de `30-tools/cli/agent-harness` en `90-tmp/doc-v2-p2/cli-snapshot-20261113` sin modificar ni ejecutar sobre el worktree original ni TIA/PLC. Se ejecutaron los tests de l`gica de identidad, core, engine, control y regresiones (**160 PASS**) y e2e mock/contrato/ejecuci`n reproducible (**24 PASS**): **184 pruebas offline PASS**. No se han corrido pruebas Siemens reales ni toda la bater`a de fixtures binarias del worktree CLI. La prueba offline verde no acredita permisos Openness, escritura PLC ni integraci`n con main.

**Decisi`n:** no copiar ni versionar en bloque el CLI durante P2; la consolidaci`n de C1 requiere revisi`n de propietario y una propuesta Git separada con c`digo + tests, evitando integrar los scripts y parches concurrentes por accidente.

## 4. Validaciones y puerta de cierre

**Aceptado para preparaci`n local:** conjunto DOC-V2/P1 en `ndice, checks documentales locales, hashes del candidato, revisi`n de diffs compartidos y copy-test CLI.

**No acreditado:** commit local, CI GitHub sobre un commit exacto, pruebas Siemens live, revocaci`n cloud, derechos de contenido derivado, lector independiente C3 ni aceptaci`n C6/G9. El staging no revoca informaci`n del historial p`blico. **G-C5 publicado y G9 siguen BLOCKED**.

Se debe revisar el manifiesto local de staging en C5-preflight.json como registro de control (no a`adirlo al commit). Cuando el propietario autorice una operaci`n Git concreta, regenerar hashes, confirmar el alcance y validar de nuevo el `rbol resultante; una autorizaci`n para stage no equivale a autorizaci`n para commit, merge o push.

## 5. Siguiente paso acordado

**P3 ` Historial y publicaci`n:** resolver una v`a que no arrastre las 101 referencias personales de los blobs antiguos ni la credencial cloud del reflog; verificar revocaci`n por propietario y derechos de distribuci`n. Mantener el bloque de integraci`n C1 por separado hasta contar con autorizaci`n para llevar cambios funcionales a la rama destino.

**P4** seguir` con el lector independiente C3 y la aceptaci`n C6/G9; no puede declarar PASS en esta fase.
