# C1 ` Integraci`n selectiva en `ndice Git principal (13/11/2026)

> **STAGED LOCAL VALIDADO; no hay commit, push, merge, PR ni despliegue.**
> Rama `integration/cli-anything-consolidation`, HEAD `17e45c5`. Sin PLC real.

## Trabajo aplicado

Se integraron al **`ndice Git principal** 30 archivos CLI (fuentes, arn`s y
tests) y el validador existente de fixtures
`30-tools/scripts/Assert-TiaFixtureManifest.ps1`, sobre la base de
122 rutas DOC-V2 ya preparadas. Se us` exclusivamente
`git apply --cached` para preservar los archivos locales de otros agentes.

La selecci`n parte de `feat/cli-anything` HEAD `d1db3c6` e incorpora la
validaci`n C1 de identidad del software PLC/HMI. Se preservaron las dos suites
locales que contienen **20 tests de regresi`n adicionales**:
`test_fixture_manifest_regression.py` y `test_regression_defects.py`.
El test antiguo que aceptaba un PLC inexistente ahora exige `TIA_NOT_FOUND`.
El validador de fixtures conserva **la correcci`n escrita previamente por
otro agente**: `StringComparer.Ordinal` y exigencia de
`backupSnapshotSha256` v`lido. No se debilit` ning`n test.

Antes del staging se guardaron copias exactas de 30 archivos locales afectados
y del `ndice anterior, en el directorio ignorado
`90-tmp/doc-v2-c1-integration-20261113/`. El `nico test C1 que no exist`a
todav`a en el directorio principal se cre` a partir de su blob Git.
**No se sobrescribieron otros archivos.** Varias versiones sin seguimiento
de la carpeta de trabajo difieren de las preparadas en Git:
**no usar `git add -A` ni ejecutar CI desde el directorio de trabajo
como si reprodujese el `ndice**.

## Evidencias verificadas

- `rbol t`cnico exacto: `527d4d86021dd01a6be26cb211420c7aeb9a75af`,
  antes de actualizar esta acta y las reglas de exclusi`n de cach`s.
- **201 pruebas CLI PASS, 5 SKIP, 0 FAIL** sobre el `rbol Git exacto.
  Cuatro casos omitidos requieren `70-runs` privado y uno el binario
  `TiaMcpServer.exe` compilado; no se ha conectado a Siemens en vivo.
- **PowerShell 5.1 y PowerShell 7.6.10:** compatibilidad bidireccional
  de manifiestos PASS. PS7 port`til, verificado con SHA-256 oficial,
  almacenado `nicamente bajo `90-tmp/`, sin instalaci`n global.
- Validaci`n documental D7: **181 Markdown / 1.059 enlaces internos / 0 errores**,
  15/15 unittest, D8 guiado 12/12, wrappers PowerShell PASS.
- Comprobaci`n de perfiles, nombres de equipos, PEM y tokens por patrones:
  cero coincidencias en el candidato aislado. Esto no demuestra ausencia
  universal de secretos.

## Aceptaci`n y l`mites

**A-02 / D9-R01 P0:** mitigado en el c`digo staged y validado con mocks y
fixtures, pero **no cerrado** hasta comprobar la identidad con MCP compilado,
un proyecto/dispositivo autorizado y las barreras de escritura reales.
La ausencia del binario explica la quinta prueba omitida.

**G9 BLOCKED** adem`s por lector C3 independiente, CI GitHub sobre commit
autorizado, derechos y revocaci`n cloud. La URL del repositorio debe seguir
p`blica y no se reescribe su historial; un nuevo commit no borrar`a los
objetos hist`ricos sensibles. **No realizar commit, merge, push ni publicaci`n
por esta acta.**

[Reauditor`a C6](C6.md) ` [Criterios A-01`A-14](C6-reevaluacion-criterios.csv)
` [Riesgos](C6-riesgos-actualizados.csv) ` [Plan D9](D9-plan-cierre.md).
