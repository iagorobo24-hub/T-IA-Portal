# Índice de decisiones — ADR

[Inicio del repositorio](../../README.md) · [Mapa documental](../../docs/README.md) · [Seguridad](../../SECURITY.md)

Los ADR preservan **qué se decidió, cuándo y con qué limitaciones**. No son una tabla de capacidades actuales ni sustituyen al código, a `AGENTS.md` o a `SECURITY.md`. Este índice organiza el acceso sin cambiar el estado ni el texto de ningún ADR.

**Inventario temporal de los 21 ADR (D5):** [fecha, estado declarado, propuesta/adoptado/snapshot y relación histórica sin supersesión inventada](../../docs/auditoria-documental/D5-adr.csv). [Índice de evidencias y reportes](../../docs/evidencias-historico.md). La reconciliación formal de estados, sucesiones y autoridad corresponde a **DOC-V2 D4/D5**.

## Herramientas, arquitectura y prioridades

- [ADR-001 — Toolchain](ADR-001-toolchain.md)
- [ADR-002 — Versión objetivo de TIA](ADR-002-version-tia.md)
- [ADR-003 — Lenguajes de programación](ADR-003-lenguajes.md)
- [ADR-004 — Prioridades de la base de conocimiento](ADR-004-prioridades.md)
- [ADR-007 — Estándares iniciales](ADR-007-estandares.md)
- [ADR-008 — Nomenclatura](ADR-008-nomenclatura-cerrada.md)

## Seguridad, publicación y conexión

- [ADR-005 — Git y frontera pública](ADR-005-git.md) — **advertencia:** contiene una afirmación histórica errónea sobre licencia MIT de proyectos npatel/Orsin. Consultar la [fe de erratas D5](../../docs/auditoria-documental/D5-errata-licencias.md), [LICENCIAS.md](../../50-examples/LICENCIAS.md) y [D1](../../docs/auditoria-documental/D1-estado-contrastado.md); no interpretar el ADR como autorización de redistribución.
- [ADR-006 — Límites de seguridad del agente](ADR-006-limites-seguridad.md) — verificar con [AGENTS](../../AGENTS.md) y [SECURITY](../../SECURITY.md).
- [ADR-011 — Perfiles y proyectos abiertos](ADR-011-perfiles-y-proyectos-abiertos.md)
- [ADR-012 — Connect frente a Attach](ADR-012-connect-no-es-attach.md)
- [ADR-013 — Evidencia de tags por exportación](ADR-013-evidencia-tags-por-exportacion.md)
- [ADR-018 — Ruta adjunta de propuestas SCL](ADR-018-ruta-adjunta-para-proposal-apply.md)
- [ADR-019 — Contrato de escritura de tags PLC](ADR-019-escritura-tags-plc.md)

## Versiones, compatibilidad, estados y aceptaciones fechadas

- [ADR-009 — Estado real de septiembre de 2026](ADR-009-estado-real-2026-09.md) — fotografía histórica.
- [ADR-010 — Estado real del 15 de septiembre](ADR-010-estado-real-2026-09-15.md) — fotografía histórica.
- [ADR-014 — V21 preparada, no verificada](ADR-014-version-v21.md)
- [ADR-015 — Estado de 21 de octubre](ADR-015-estado-real-2026-10-21.md) — aceptación acotada, no estado global actual.
- [ADR-016 — PA-1 cumplida](ADR-016-pa1-cumplida.md) — alcance concreto documentado.
- [ADR-017 — Runtime Unified de la misma versión](ADR-017-runtime-unified-igual-version.md)

## CLI de agente y control por dominios

- [ADR-020 — CLI como interfaz de agentes](ADR-020-cli-como-interfaz-de-agentes.md) — **no rastreado todavía** en el worktree de integración a fecha 2026-11-12.
- [ADR-021 — Modelo de control por dominios](ADR-021-modelo-de-control-por-dominios.md) — **no rastreado todavía** en el worktree de integración a fecha 2026-11-12.

Las últimas propuestas de CLI describen hitos no necesariamente integrados; el [estado contrastado D1](../../docs/auditoria-documental/D1-estado-contrastado.md) registra la diferencia local entre cifras documentadas y catálogo real del código.

## Cómo mantener las decisiones

1. En un cambio de arquitectura o seguridad, consultar el ADR pertinente y contrastarlo con código y tests. **No** convertir un resultado histórico en estado vigente por editar este índice.
2. No reescribir el pasado para corregir un hecho posterior; añadir una fe de erratas fechada o un ADR sucesor cuando esté coordinado con el mantenedor, con enlace cruzado y motivo.
3. Conservar IDs y nombres existentes. Evitar mover o renombrar los ADR si no es imprescindible y no se actualizan sus referencias.
4. Si un documento está modificado por otro agente, registrar la propuesta de corrección sin sobrescribirla; ver [CONTRIBUTING](../../CONTRIBUTING.md).

> **Titularidad:** el responsable editorial de ADR es un **rol** por asignar, no una persona/autor acreditado. Este índice es un mapa de lectura; no certifica estados `accepted`, `superseded` ni veracidad operativa de cada decisión.
