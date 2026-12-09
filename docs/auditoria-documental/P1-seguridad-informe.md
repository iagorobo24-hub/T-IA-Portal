# P1 ` Seguridad y privacidad: auditor`a y saneamiento local

> **Fecha:** 2026-11-13. **Repositorio:** T-IA-Portal, rama `integration/cli-anything-consolidation`, HEAD `17e45c5`. **P1: DONE LOCAL; publicaci`n no autorizada**. No implica aceptar un PLC f`sico ni limpiar Git remoto.

## Redes de laboratorio y posibles datos OT

Se revisaron los textos visibles para Git: **103 apariciones de 9 IPv4 privadas, todas `192.168.x.x`, en 24 archivos**. [Matriz de clasificaci`n sin IP literales](P1-redes-inventario.csv). El inventario C4 (98/21) correspond`a a otro corte anterior y no es el total de este an`lisis.

Las fuentes las relacionan con PLCSIM, adaptador virtual, mocks de CLI, tests con fallos de IP deliberados, documentaci`n hist`rica de laboratorio, plantillas PROFINET y una ficha de ejemplo de terceros. **No se encontr` vinculaci`n expl`cita a redes de clientes ni a PLC productivos**, aunque la procedencia exacta de todo material externo no est` demostrada.

**Correcci`n del diagn`stico anterior:** hay **11 IP en tres archivos staged**, pero las once est`n ya en los mismos archivos de HEAD: **0 direcciones nuevas** a`adidas. Se mantienen constantes de prueba y referencias hist`ricas para no romper pruebas ni falsear evidencia. La matriz clasifica fuentes y confianza; ninguna cifra de red est` incluida en la matriz.

## Datos personales y nombres de equipos

El nombre del equipo real de pruebas aparec`a **20 veces en 17 documentos Markdown**. Se anonimizaron **19 menciones en 16 archivos del staging** usando `EQUIPO_LOCAL_ANONIMIZADO`, preservando el resto de los contenidos y copias de los originales en `90-tmp/`.

La vig`sima aparici`n est` en una **modificaci`n local preexistente ajena** de `TIA-Claude_Portable/README-INSTALL.md`. Ni el blob de HEAD ni el `ndice contienen esa menci`n. El fichero local se preserv` sin alterarlo y **queda se`alado para la revisi`n de la pr`xima persona que lo integre**; no se debe incorporar tal cual.

En los textos examinados no se identificaron nombres de clientes conocidos, correos electr`nicos reales, CIF, IBAN, tel`fonos espa`oles, direcciones MAC completas ni claves privadas. Cuatro patrones de DNI provienen de etiquetas de fixtures en `INFORME_FINAL_INTEGRACION.md`, no de documentos de identidad. Las coincidencias `.local.json` y `.local.xml` no son FQDN empresariales acreditados.

## Escaneo adicional de secretos con detect-secrets

Sobre una copia aislada de **406 archivos construida desde el `ndice Git**, se ejecut` **detect-secrets 1.5.0 --no-verify** (sin consulta externa). Resultado: **45 alertas en 15 archivos**, clasificadas tras revisar el contexto:
- **42** identificadores/hash de Git, SHA-256 y evidencia.
- **1** JWT deliberadamente ficticio en el test del detector.
- **1** ruta de fixture interpretada como cadena codificada.
- **1** clave documental `Synthetic_secret_detector` con estado PASS, no un secreto.

No se confirm` ninguna credencial activa en el candidato con estos m`todos. **La credencial cloud hist`rica del reflog s` exige comprobar revocaci`n externa aunque est` expirada**; sigue fuera del snapshot limpio, pero P1 no borra ni reescribe su historia.

## Alcance, limitaciones y cierre

Se revisaron archivos de texto visibles para Git y el candidato exacto del `ndice. No se inspeccionaron proyectos industriales privados, binarios excluidos, backups, toda la historia remota o configuraciones de proveedores externos. Los **16 archivos E2E locales con 74 referencias personales** est`n intactos e ignorados por Git; no se alteraron procesos PLC ni worktrees de otros agentes.

**P1 DONE LOCAL:** IP clasificadas por contexto, hostname saneado en el `ndice, evidencias externas protegidas y alertas de secretos revisadas. **No significa G-C4/G9 PASS ni autoriza publicar.**

## Orden de las cuatro tareas acordadas

1. **P1 ` Privacidad y seguridad:** DONE LOCAL en el alcance actual; reauditar si cambia el candidato.
2. **P2 ` Consolidaci`n C5 Git:** siguiente tarea, revisar integraci`n, aprobar expl`citamente commit y despu`s pruebas exactas.
3. **P3 ` Historial y publicaci`n:** elegir v`a sin historial sensible, confirmar revocaci`n cloud y revisar derechos antes de distribuci`n.
4. **P4 ` C3 independiente y C6/G9:** terminar lector independiente y aceptaci`n real final.

[Seguimiento D9](D9-plan-cierre.md) ` [Informe C5](C5.md) ` [Riesgos C4](C4-riesgos-decision.csv).
