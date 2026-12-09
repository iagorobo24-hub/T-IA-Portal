# Contribuir a TIA-Claude

Lee `AGENTS.md` antes de cambiar un proyecto o una herramienta.

- Mantén la documentación y los identificadores conforme a `20-standards/`.
- Para SCL, prueba importación y compilación en TIA V20; para LAD usa recetas o bloques probados.
- No subas `.ap20`, temporales, logs ni clones de `_ref/`.
- Ejecuta `30-tools/scripts/Run-WorkspaceChecks.ps1` antes de entregar cambios.
- Un cambio de comportamiento debe incluir evidencia en `70-runs/` o una referencia a un informe
  reproducible; los informes temporales no se publican por defecto.

## Mantener la documentación

- **Entrada y ubicación:** el [README](README.md) es la puerta de entrada; [docs/README.md](docs/README.md) orienta por público. Conserva procedimientos junto al código o en `10-kb/`, referencias de interfaz junto al subsistema y decisiones fechadas en `00-meta/decisiones/`. No dupliques un procedimiento en varios sitios.
- **Responsable:** quien cambie una capacidad es responsable de actualizar su documentación y enlaces, con revisión del mantenedor del área. Los roles del [catálogo D2](docs/auditoria-documental/D2-catalogo.csv) son provisionales, no asignaciones a personas.
- **Evidencia y vigencia:** toda afirmación de compatibilidad, herramienta disponible o aceptación debe incluir versión, alcance, fecha y fuente verificable. Separa código implementado, prueba mock, prueba live y aceptación funcional. Una instalación no prueba el comportamiento.
- **Históricos y ADR:** no reescribas resultados ni decisiones antiguas. Indica supersesión o fe de erratas con enlace cruzado y fecha cuando corresponda; no declares `active` un mapa en `draft`.
- **Comprobación antes de entregar:** revisa los enlaces relativos, el documento fuente, las rutas de lectura de [docs/README.md](docs/README.md), `git diff --check` y que no haya datos privados. Los controles documentales automatizados y su integración en CI corresponden a DOC-V2 D7.
- **Concurrencia y publicación:** comprueba Git y quién edita antes de cambiar un archivo; no sobrescribas trabajo ajeno. Nunca publiques automáticamente `40-projects/`, `70-runs/`, `90-tmp/` ni materiales de terceros sin licencia clara.
