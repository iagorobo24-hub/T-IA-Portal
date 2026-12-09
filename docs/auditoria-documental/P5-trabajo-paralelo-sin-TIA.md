# P5 ` Trabajo paralelo sin TIA Portal (2026-11-13)

> **Alcance:** seguridad del candidato Git, C3 y CI documental, todo offline.
> OpenCode conserva TIA Portal; no se ha abierto TIA, Openness, PLCSIM,
> MCP o procesos del otro agente. Sin commit, merge, push o publicaci`n.

## 1. Auditor`a de redes y cambio aplicado

El candidato C1 de 154 rutas staged conten`a **103 apariciones RFC1918**
y **27 referencias a direcciones no globales** en 33 archivos. Se
identific` **una `nica IP privada correspondiente a la interfaz Wi-Fi real**
en la evidencia hist`rica de `30-tools/plcsim/README.md`. Se ha omitido
solo esa IP, conservando el prefijo /24 y la explicaci`n de la
incompatibilidad de subredes. Original exacto privado, fuera de Git, en
`90-tmp/doc-v2-c1-integration-20261113/`.

Tras la correcci`n quedan **102 RFC1918 y 27 otras no globales**.
[Inventario contextual sin literales](P5-redes-revision-sin-literales.csv):
33 rutas clasificadas en fixtures, c`digo funcional, demostraciones, recetas,
registros hist`ricos y documentaci`n. Hay al menos un falso positivo de
versi`n de software y direcciones loopback/enlace local.
**Las direcciones RFC1918 no son autom`ticamente secretos**; tampoco
puede afirmarse que todas las redes hist`ricas sean simuladas sin
confirmaci`n de procedencia. No se han cambiado direcciones en PLC,
adaptadores, scripts, C++, tests o proyectos de terceros.

## 2. Paquete independiente C3 preparado

Se regener` el paquete privado
`90-tmp/doc-v2-c1-integration-20261113/P5-C3-lector-155-saneado-20261113.zip`
con **168 archivos**: 167 del candidato Git actual y un marcador neutral
que oculta el acta de evaluaci`n. **128 archivos** cambiaron respecto al
paquete ciego anterior. ZIP y manifiesto verificados por SHA-256 y CRC.
Patrones de datos personales, PEM, tokens, email y 60 OIDs hist`ricos:
cero coincidencias en el paquete.

**No** se ha transferido el ZIP a un proveedor externo ni se han
obtenido las doce respuestas de un lector nuevo. **G-C3 BLOCKED**.

## 3. Workflow de GitHub reproducido localmente

Se ejecut`, en copia aislada y con PowerShell 7 port`til, el comando
del workflow `.github/workflows/docs.yml`, incluida la misma ruta
relativa de artefacto. Resultado **PASS**: **182 Markdown**,
**1.064 enlaces internos**, **15 tests documentales**, cero errores,
cero deuda. Las **144 URL externas permanecen sin comprobar**.
El JSON de informe generado supera los patrones de seguridad examinados.
Workflow: `windows-latest`, Python 3.12, permisos `contents: read`.

**La CI remota en GitHub permanece NOT_RUN**: no existe un commit
autorizado que contenga el candidato actual.

## 4. Estado y l`mites

C1 mantiene **201 pruebas offline PASS, 5 SKIP** en el `rbol anterior
de 154 rutas; faltan MCP compilado y validaci`n Siemens autorizada.
C3 independiente, revisi`n de derechos/credenciales, historial p`blico
sensible y CI remota siguen pendientes. **G9 BLOCKED**.

No se ha alterado ning`n archivo de los worktrees CLI/Openness ni
procesos de OpenCode. Esta fase no autoriza publicar.

[Acta C1](C1-integracion-index-20261113.md) `
[Reauditor`a C6](C6.md) ` [Seguimiento](D9-plan-cierre.md).
