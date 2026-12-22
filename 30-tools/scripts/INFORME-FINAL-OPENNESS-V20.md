> **Nota de distribución:** los volcados JSON completos de autorización/whitelist y validación de sesiones se excluyen del candidato público por contener rutas y huellas del equipo. Las referencias siguientes a dichos archivos corresponden a evidencia local generada por el operador; no están incluidas en un clon limpio. Los resultados históricos no se reinterpretan ni se reproducen por esta revisión.

# Informe Final — Autorizaciones Siemens TIA Portal Openness V20

**Repositorio:** `TIA-Claude-openness-v20-fix`
**Rama:** `fix/v20-openness-bootstrap-20261112`
**HEAD:** `c016c6b`
**Fecha:** 13/11/2026

---

## 1. Estado inicial y HEAD

| Elemento | Valor |
|----------|-------|
| Worktree | `TIA-Claude-openness-v20-fix` |
| Rama | `fix/v20-openness-bootstrap-20261112` |
| HEAD | `c016c6b` |
| TIA Portal | V20.0.0.0 (`C:\Program Files\Siemens\Automation\Portal V20`) |
| Registro Openness | `HKLM\SOFTWARE\Siemens\Automation\Openness\20.0\Whitelist` |
| Grupos / sub-entradas en whitelist | 10 / 41 |
| Procesos TIA Portal GUI activos | Ninguno (solo `TiaAdminNotifier` y servicios Siemens) |

---

## 2. Causa raíz de los errores anteriores

| # | Defecto | Causa raíz | Corrección |
|---|---------|-----------|------------|
| 1 | `validCount` se incrementaba dos veces; `missingCount` absorbía STALE | Contadores no mutuamente excluyentes, incrementados por condición solapada en lugar de por estado | `Get-TiaOpennessStatusSummary` cuenta **exactamente un estado por ejecutable** mediante `switch` sobre `authorizationStatus`. `notValidCount = stale + missing + unknown`. |
| 2 | Los tests tenían una copia de `Compare-Whitelist` | Lógica de producción no extraída | Módulo de producción `TiaOpennessWhitelist.psm1`. Comando y tests **importan el mismo módulo**. No queda copia de la lógica en los tests. |
| 3 | `-CheckOpenness` apuntaba a `30-tools/mcp/scripts` | Un solo nivel `..` desde `30-tools/mcp/<tool>` | `Join-Path $root '..\..\scripts\...'` → `30-tools/scripts`. Verificado que la ruta anterior no existe. |
| 4 | Diagnóstico ausente presentado como comprobación | El bloque solo hacía `if (Test-Path) {...} else { warning }` | `Invoke-TiaOpennessWhitelistCheck.ps1` exige la herramienta, ejecuta, **verifica que el JSON se generó y que audita el ejecutable esperado**, y devuelve código 2 si no pudo ejecutarse. |
| 5 | Comparación de fechas errónea | `DateModified` de Siemens es **UTC**, y se interpretaba como hora local (desplazamiento de 1–2 h) → todas las autorizaciones válidas se descartaban | `ConvertTo-UtcMillisecond` interpreta el valor del registro como UTC (`AssumeUniversal`) y trunca a milisegundos. Verificado contra 4 entradas reales. |
| 6 | Conclusión "ningún ejecutable autorizado" | Inventario limitado al worktree aislado + fecha mal comparada | Descubrimiento en los 3 worktrees → **4 clientes operativos `TiaMcpServer.exe` están VALID** (ruta + fecha UTC + SHA-256 verificados). |

---

## 3. Archivos modificados

### Nuevos

| Archivo | Descripción |
|---------|-------------|
| `30-tools/scripts/TiaOpennessWhitelist.psm1` | **Módulo de producción**: lectura de whitelist, identidad, comparación, contadores e invariantes. Única implementación. |
| `30-tools/scripts/Invoke-TiaOpennessWhitelistCheck.ps1` | Envoltura para `build.ps1`: invoca la auditoría y **verifica que se ejecutó**. Códigos 0/1/2. |
| `30-tools/scripts/Test-TiaOpennessWhitelist.ps1` | 20 pruebas de regresión sobre el módulo de producción. |
| `30-tools/scripts/INFORME-FINAL-OPENNESS-V20.md` | Este informe. |
| `30-tools/scripts/openness-p4-validation.json` | Evidencia consolidada de la validación real P4 (5 sesiones, veredicto PASS). |

### Modificados

| Archivo | Cambio |
|---------|--------|
| `30-tools/scripts/Invoke-TiaOpennessWhitelistAudit.ps1` | Reescrito: importa el módulo, PS 5.1, SHA-256 real, fechas UTC, estados de 4 valores, invariantes, parámetro `-ExecutablePath`. |
| `30-tools/scripts/Invoke-TiaOpennessAuthorization.ps1` | Reescrito: importa el módulo, guía de autorización con evidencia por estado. |
| `30-tools/scripts/AUTORIZACION-OPENNESS-V20.md` | Reescrito con los datos verificados (UTC, matriz real, herramientas). |
| `30-tools/mcp/tia-inspect/build.ps1` | `-CheckOpenness` (pre y post build) y `-OpennessCheckOnly`. |
| `30-tools/mcp/tia-create/build.ps1` | Ídem. |

### Eliminados

| Archivo | Motivo |
|---------|--------|
| `30-tools/scripts/INFORME-FINAL-AUTORIZACION-OPENNESS.md` | Contenía el informe antiguo de GitHub Discovery. |
| `30-tools/scripts/openness-whitelist-audit-final.json` | Datos de la versión anterior (fechas mal comparadas). |
| `30-tools/scripts/openness-authorization-audit-final.json` | Ídem. |

---

## 4. Pruebas y resultados observados

### Análisis sintáctico PowerShell 5.1 (`[Parser]::ParseFile`)

| Archivo | Resultado |
|---------|-----------|
| `TiaOpennessWhitelist.psm1` | SINTAXIS OK |
| `Invoke-TiaOpennessWhitelistAudit.ps1` | SINTAXIS OK |
| `Invoke-TiaOpennessAuthorization.ps1` | SINTAXIS OK |
| `Invoke-TiaOpennessWhitelistCheck.ps1` | SINTAXIS OK |
| `Test-TiaOpennessWhitelist.ps1` | SINTAXIS OK |
| `30-tools/mcp/tia-inspect/build.ps1` | SINTAXIS OK |
| `30-tools/mcp/tia-create/build.ps1` | SINTAXIS OK |

### Pruebas de regresión (20/20, sobre el módulo de producción)

| # | Caso | Resultado |
|---|------|-----------|
| 1 | Cero ejecutables, whitelist vacía | PASSED |
| 2 | Un ejecutable, sin whitelist → MISSING | PASSED |
| 3 | Autorización válida completa → VALID | PASSED |
| 4 | Ruta correcta, hash incorrecto → STALE | PASSED |
| 5 | Ruta correcta, fecha incorrecta → STALE | PASSED |
| 6 | Múltiples entradas históricas, una válida → VALID | PASSED |
| 7 | Autorización en ruta distinta → STALE (no MISSING) | PASSED |
| 8 | Entrada incompleta sin hash → STALE | PASSED |
| 9 | Registro ilegible → UNKNOWN | PASSED |
| 10 | Whitelist `$null` → UNKNOWN | PASSED |
| 11 | Ejecutable inexistente → UNKNOWN | PASSED |
| 12 | Fecha Siemens en UTC frente a hora local → VALID | PASSED |
| 13 | `ConvertTo-UtcMillisecond` interpreta el registro como UTC | PASSED |
| 14 | Hash incorrecto de igual longitud (44 chars) → STALE | PASSED |
| 15 | Nombres duplicados con rutas distintas | PASSED |
| 16 | Varios ejecutables, conteo correcto | PASSED |
| 17 | Combinación real VALID+STALE+MISSING+UNKNOWN | PASSED |
| 18 | Contadores por estado sin solape (recuento manual independiente) | PASSED |
| 19 | `FileHash` con formato no Base64 → STALE (nunca VALID) | PASSED |
| 20 | Descubrimiento distingue sonda de cliente operativo | PASSED |

**Resultado: 20 aprobadas, 0 fallidas.** Cada test comprueba además las invariantes `VALID+STALE+MISSING+UNKNOWN=TOTAL` y `VALID+NO_VALID=TOTAL`.

### Validación de la invocación de `-CheckOpenness`

| Prueba | Resultado |
|--------|-----------|
| Resolución `..\..\scripts` desde `30-tools/mcp/tia-inspect` | existe=True |
| Resolución `..\..\scripts` desde `30-tools/mcp/tia-create` | existe=True |
| Ruta anterior `..\scripts` (`30-tools/mcp/scripts`) | existe=False (confirmado que no era válida) |
| `build.ps1 -OpennessCheckOnly` real, tia-inspect | Invoca la herramienta, genera JSON, propaga exit 1 |
| `build.ps1 -OpennessCheckOnly` real, tia-create | Invoca la herramienta, genera JSON, propaga exit 1 |
| Helper sobre ejecutable en ruta registrada | exit 0, VALID |
| Helper sobre ejecutable no registrado | exit 1, JSON generado |
| Helper sin herramienta disponible | exit 2, **JSON NO generado** |
| Helper con ejecutable inexistente | exit 2 |

### Validación real P4 (ejecutada contra TIA Portal V20 real)

| Prueba | Resultado |
|--------|-----------|
| TIA Portal V20 GUI arrancado de forma controlada | OK, PID 15572, ventana visible, 15 s hasta la ventana |
| `--doctor` del ejecutable autorizado | OK: V20 detectada, Engineering OK, Portal OK, `User in 'Siemens TIA Openness' user group: True`, read-only, exit 0 |
| `tools/list` del servidor MCP | 53 herramientas publicadas, `serverInfo` correcto |
| Sesión 1 tia-inspect (GUI) | `Connect` 0,4 s → `isConnected=true`; `GetState`, `GetProject` ok; `Disconnect` ok |
| Sesión 2 tia-inspect (GUI, proceso MCP nuevo) | idéntica, sin aviso repetido |
| Sesión 3 tia-inspect (fixture aislado) | `OpenProject` 24,8 s + `GetProjectTree` 6,8 s → árbol real; `isConnected=true`, `project=IOT2050_S7_CompleteProject_V20` |
| Sesión 4 tia-create (GUI) | `Connect` 0,4 s → `isConnected=true`; hash `UVsRPVI63fDRvAT4vJdf...` = `Entry (12)` |
| Sesión 5 tia-create (fixture aislado) | `OpenProject` 23,6 s + `GetProjectTree` 9,2 s → árbol real |
| Monitor de ventanas en las 5 sesiones | 0 ventanas de autorización (11-18 ventanas top-level por sesión, todas técnicas o de carga de proyecto) |
| Whitelist antes/después | 10 grupos / 41 sub-entradas en ambos momentos: **no se pidió autorización nueva** |
| Ejecutables MCP residuales | 0 |
| Instancias TIA Portal al final | 0 (cerrada con `Stop-TiaPortal.ps1`) |
| Integridad del proyecto original | `git status` limpio en esa ruta; 0 ficheros modificados en 2 h |
| Manifiesto del fixture | validado por `Assert-TiaFixtureManifest.ps1` (el validador real del proyecto) |

---

## 5. Inventario definitivo de ejecutables relevantes

7 ejecutables cliente de Openness evaluados (5 operativos + 2 sondas). Se excluyen herramientas de compilación y ejecutables internos de Siemens.

| # | Ejecutable | Worktree | Relevancia | SHA-256 Base64 |
|:--|:--|:--|:--|:--|
| 1 | `TiaMcpServer.exe` (tia-inspect) | TIA-Claude | operativo-mcp | `0briN026KrqEIdicJUarAC34uLqQXKBzKzk8MLrkyKs=` |
| 2 | `TiaMcpServer.exe` (tia-create) | TIA-Claude | operativo-mcp | `UVsRPVI63fDRvAT4vJdfY0ht96ArxoD9e+JSq3zt85k=` |
| 3 | `TiaMcpServer.exe` (tia-inspect) | TIA-Claude-cli-anything | operativo-mcp | `vUGbYo01CiKs/HRmOIATnCqPXjVyfYdBsLoaac4YPN4=` |
| 4 | `TiaMcpServer.exe` (tia-create) | TIA-Claude-cli-anything | operativo-mcp | `e+fhVam6cOH/uHCAM0YoZe2XB9HsfC75mRbgnNYCjo0=` |
| 5 | `TiaClaude.OpennessCli.exe` | TIA-Claude | operativo-cli | `mczGlxGXs8OfCPZ5JPlNR1EnkzzBEO69XFW1dxpkUgM=` |
| 6 | `TiaClaude.DirectOpennessProbe.exe` | TIA-Claude-openness-v20-fix | sonda-diagnostico | `aDksaztHUqXAvLeXcPUDzBrfme7tCOQIXf3nqQrGDzQ=` |
| 7 | `TiaClaude.DirectOpennessProbe.exe` | TIA-Claude | sonda-diagnostico | `vTlF5AJvqOHMyvLZUXwgFSGnpcpaKTq13brGc6ByJAQ=` |

---

## 6. Matriz de autorizaciones y evidencias

| # | Ejecutable | Sub-entradas del grupo | Ruta | Fecha (UTC/ms) | SHA-256 | Estado | Evidencia |
|:--|:--|:--|:--|:--|:--|:--|:--|
| 1 | `TiaMcpServer.exe` tia-inspect (TIA-Claude) | 16 | coincide | `2026-09-28T09:58:32.315Z` | coincide | **VALID** | `Entry` |
| 2 | `TiaMcpServer.exe` tia-create (TIA-Claude) | 16 | coincide | `2026-09-25T10:21:17.677Z` | coincide | **VALID** | `Entry (12)` |
| 3 | `TiaMcpServer.exe` tia-inspect (cli-anything) | 16 | coincide | `2026-11-06T09:38:33.006Z` | coincide | **VALID** | `Entry (14)` |
| 4 | `TiaMcpServer.exe` tia-create (cli-anything) | 16 | coincide | `2026-11-09T13:01:46.289Z` | coincide | **VALID** | `Entry (15)` |
| 5 | `TiaClaude.OpennessCli.exe` | 10 | coincide | difiere | difiere | **STALE** | `Entry (9)` |
| 6 | `TiaClaude.DirectOpennessProbe.exe` (openness-v20-fix) | 0 (grupo `DirectOpennessProbe.exe` con 2 sub-entradas en otra ruta) | no coincide | — | — | **MISSING** | Sin grupo homónimo |
| 7 | `TiaClaude.DirectOpennessProbe.exe` (TIA-Claude) | 0 | no coincide | — | — | **MISSING** | Sin grupo homónimo |

**Resumen:** `TOTAL=7`, `VALID=4`, `STALE=1`, `MISSING=2`, `UNKNOWN=0`.
Invariantes en el JSON: `statusSumEqualsTotal=true`, `validPlusNotValidEqualsTotal=true`.

**Autorización nueva necesaria:** ninguna para el flujo MCP operativo (los 4 `TiaMcpServer.exe` ya están autorizados).
**Re-autorización necesaria:** `TiaClaude.OpennessCli.exe` (STALE) — requiere aprobación humana.
**Sondas MISSING:** no son cliente operativo; no bloquean el flujo MCP.

---

## 7. Resultado de las dos conexiones — **PASS**

**Criterio P4:** una conexión real mediante `tia-inspect`, seguida de una segunda conexión independiente con el mismo ejecutable y sin solicitudes repetitivas de autorización.

**CUMPLIDO.** Cinco sesiones MCP independientes (procesos `TiaMcpServer.exe` distintos) contra TIA Portal V20 con interfaz gráfica. Evidencia consolidada en `openness-p4-validation.json`.

| Comprobación | Sesión 1 (tia-inspect) | Sesión 2 (tia-inspect) | Evidencia |
|---|---|---|---|
| Identidad del ejecutable | `TIA-Claude\30-tools\mcp\tia-inspect\bin\v20\TiaMcpServer.exe` | misma ruta, proceso MCP nuevo | `sessions[].executable` |
| Hash SHA-256 | `0briN026KrqEIdicJUarAC34uLqQXKBzKzk8MLrkyKs=` | idéntico | `sessions[].hashBase64` |
| Estado whitelist | **VALID** (`Entry`) | **VALID** (`Entry`) | `sessions[].whitelistStatusBefore` |
| PID TIA Portal | 15572 | 15572 (misma instancia viva) | `sessions[].tiaPidsBefore` |
| Conexión Openness | `Connect` ok 0,4 s → `isConnected=true` | `Connect` ok 0,4 s → `isConnected=true` | `sessions[].toolResults` |
| Operación read-only | `GetState` + `GetProject` | `GetState` + `GetProject` | `sessions[].toolResults` |
| Diálogo de autorización | **ninguno** (0 de 11 ventanas) | **ninguno** (0 de 11) | `sessions[].authorizationDialogShown=false` |
| Cierre limpio | `Disconnect` ok, 0 MCP residuales | `Disconnect` ok, 0 MCP residuales | `p4-final-state.json` |

### Sesiones adicionales

| Sesión | Herramienta | Modo | Resultado | Diálogo |
|---|---|---|---|---|
| 3 | tia-inspect | fixture aislado | `OpenProject` 24,8 s + `GetProjectTree` 6,8 s → árbol real del proyecto; `isConnected=true` | ninguno |
| 4 | tia-create | instancia GUI | `Connect` ok → `isConnected=true`; hash `UVsRPVI63fDRvAT4vJdf...` = `Entry (12)` | ninguno |
| 5 | tia-create | fixture aislado | `OpenProject` 23,6 s + `GetProjectTree` 9,2 s → árbol real | ninguno |

### La whitelist no cambió

10 grupos / 41 sub-entradas antes y después. **No se pidió ninguna autorización nueva**: los ejecutables ya estaban autorizados.

### Procesos iniciales y finales

| Momento | Instancias TIA Portal | Servidores MCP residuales |
|---|---|---|
| Inicial | 0 | 0 |
| Durante las pruebas | 1 (PID 15572, GUI, arrancada por esta sesión) | 1 por sesión, cerrado al terminar |
| Final | 0 (cerrada con `Stop-TiaPortal.ps1`) | 0 |

### Distinción de diálogos

La única ventana no esperada fue **"Project has been modified. (0100:000200)"** al cerrar el fixture: aviso de guardado de TIA Portal, **no** autorización de Openness. `CloseProject` devolvió `Failed closing project` por ese diálogo. Ninguna sesión mostró un diálogo de autorización de Siemens.

### Intervención humana ya no necesaria para el flujo MCP

Ninguno de los cuatro ejecutables operativos requiere autorización nueva. Solo queda `TiaClaude.OpennessCli.exe` en STALE, que es un cliente CLI secundario y no bloquea el flujo MCP.

---

## 8. Correcciones de documentación de Awesome (P5)

**Conflicto detectado en `awesome-tia-portal` (rama `feat/github-research-templates`), sin cambios:**

5 archivos sustituyen `TIA-Claude` / `TIA-Claude-McpSession` / `TIAClaudeAcceptance_1513` por `T-IA-Portal` / `TIA-Portal-McpSession` / `TIA-PortalAcceptance_1513`:

1. `bloques-de-funcion/fb-alarm-latch/README.md` — URL `T-IA-Portal-ARCHIVE-REDACTED` → `T-IA-Portal`
2. `bloques-de-funcion/fb-alarm-latch/informe-ejecucion-2026-10-19.md` — lease `Local\TIA-Claude-McpSession` → `Local\TIA-Portal-McpSession`; instancia `TIAClaudeAcceptance_1513` → `TIA-PortalAcceptance_1513`
3. `bloques-de-funcion/fb-alarm-latch/matriz-compatibilidad.md` — `workspace TIA-Claude` → `workspace T-IA-Portal`
4. `ia-tia-portal/README.md` — `workspace TIA-Claude` → `workspace T-IA-Portal`
5. `ia-tia-portal/guias/conexion-profesional-v20.md` — `workspace TIA-Claude` → `workspace T-IA-Portal`

**Evaluación:** el remoto Git verificado es `https://github.com/iagorobo24-hub/T-IA-Portal-ARCHIVE-REDACTED.git`; `T-IA-Portal` no es un remoto comprobable. Los cambios alteran nombres históricos de workspaces y de fixtures de ejecución. No se revirtieron (pueden ser trabajo de otro agente) ni se tocaron fuentes SCL/XML ni evidencias de ensayos.

---

## 9. Estado Git final

```
Rama: fix/v20-openness-bootstrap-20261112
HEAD: c016c6b  (sin commits de esta misión)
```

| Archivo | Estado |
|---------|--------|
| `30-tools/mcp/tia-create/build.ps1` | modificado |
| `30-tools/mcp/tia-inspect/build.ps1` | modificado |
| `30-tools/scripts/TiaOpennessWhitelist.psm1` | nuevo |
| `30-tools/scripts/Invoke-TiaOpennessWhitelistAudit.ps1` | nuevo |
| `30-tools/scripts/Invoke-TiaOpennessAuthorization.ps1` | nuevo |
| `30-tools/scripts/Invoke-TiaOpennessWhitelistCheck.ps1` | nuevo |
| `30-tools/scripts/Test-TiaOpennessWhitelist.ps1` | nuevo |
| `30-tools/scripts/AUTORIZACION-OPENNESS-V20.md` | nuevo |
| `30-tools/scripts/INFORME-FINAL-OPENNESS-V20.md` | nuevo |
| `30-tools/scripts/openness-whitelist-audit.json` | nuevo (salida) |
| `30-tools/scripts/openness-authorization-audit.json` | nuevo (salida) |
| `30-tools/scripts/openness-p4-validation.json` | nuevo (evidencia P4) |

No se realizó `git push`, `git merge`, PR, release ni reescritura de historial. Worktrees ajenos intactos.

---

## 10. Propuesta de integración en la rama principal de T-IA

Los cambios viven únicamente en `TIA-Claude-openness-v20-fix` (`fix/v20-openness-bootstrap-20261112`). **No se ha hecho merge, push ni PR.** Worktrees ajenos intactos.

### Cambios necesarios (para integrar)

| # | Archivo | Acción | Dependencia |
|---|---------|--------|-------------|
| 1 | `30-tools/scripts/TiaOpennessWhitelist.psm1` | **Añadir** (nuevo) | Ninguna |
| 2 | `30-tools/scripts/Invoke-TiaOpennessWhitelistAudit.ps1` | **Añadir** (nuevo) | #1 |
| 3 | `30-tools/scripts/Invoke-TiaOpennessAuthorization.ps1` | **Añadir** (nuevo) | #1 |
| 4 | `30-tools/scripts/Invoke-TiaOpennessWhitelistCheck.ps1` | **Añadir** (nuevo) | #1, #2 |
| 5 | `30-tools/scripts/Test-TiaOpennessWhitelist.ps1` | **Añadir** (nuevo) | #1 |
| 6 | `30-tools/mcp/tia-inspect/build.ps1` | **Fusionar** el bloque `-CheckOpenness` / `-OpennessCheckOnly` | #4 |
| 7 | `30-tools/mcp/tia-create/build.ps1` | **Fusionar** el bloque `-CheckOpenness` / `-OpennessCheckOnly` | #4 |
| 8 | `30-tools/scripts/AUTORIZACION-OPENNESS-V20.md` | **Añadir** (nuevo) | — |
| 9 | `30-tools/scripts/openness-p4-validation.json` | **Añadir** (nuevo, evidencia P4) | — |

### Cambios opcionales (mejoras, no bloquean)

- Exponer `-CheckOpenness` en `Invoke-TiaMcp.ps1` para que el cliente MCP pueda avisar antes de una operación bloqueante.
- Reutilizar `Get-TiaOpennessExecutableIdentity` en los scripts de preflight existentes (`Test-TiaAttachedRoutePreflight.ps1`).
- Documentar en `00-meta/decisiones/` una ADR sobre la política de autorizaciones Openness (cuándo recompilar y cuándo reutilizar un binario ya autorizado).

### Deuda técnica conocida

- `TiaClaude.OpennessCli.exe` sigue STALE: requiere re-autorización manual («Sí» + «No preguntar de nuevo») si se quiere usar como cliente.
- Las sondas `TiaClaude.DirectOpennessProbe.exe` siguen MISSING: no son cliente operativo y no bloquean nada.
- `Invoke-TiaOpennessWhitelistAudit.ps1` descubre por defecto los worktrees hermanos. En un entorno con muchos repositorios vecinos puede anadir ruido; se controla con `-SearchRoot`.
- La comparacion de whitelist no cubre la variacion de la **ruta** cuando cambian las mayusculas o los separadores; se normaliza con `Resolve-Path` pero no se contrastan las sub-claves del registro.

### Cómo verificar la integración

```powershell
# 1. Sintaxis PS 5.1 de todo lo integrado
powershell -NoProfile -Command "$e=$null;[System.Management.Automation.Language.Parser]::ParseFile('<fichero>',[ref]$null,[ref]$e)|Out-Null;$e.Count"

# 2. Regresión
.\30-tools\scripts\Test-TiaOpennessWhitelist.ps1        # espera 20/20

# 3. Estado real
.\30-tools\scripts\Invoke-TiaOpennessWhitelistAudit.ps1  # espera VALID=4, invariantes true

# 4. Comprobación desde el build
.\30-tools\mcp\tia-inspect\build.ps1 -OpennessCheckOnly  # exit 0 si el binario esta autorizado
```

---

## 11. Bloqueos y acciones pendientes

| Fase | Estado | Bloqueo / acción |
|------|--------|------------------|
| P1 Reparación de scripts | ✅ COMPLETADO | — |
| P2 Pruebas | ✅ COMPLETADO | 20/20 sobre el módulo de producción |
| P3 Integración | ✅ COMPLETADO | `-CheckOpenness` invocado y verificado en ejecución real |
| P4 Validación real | ✅ **PASS** | Dos conexiones independientes con `tia-inspect` sin solicitud repetitiva de autorización; lectura real de contenido; `tia-create` validado igual |
| P5 Awesome | ⚠️ DOCUMENTADO | Revisión por el autor de los 5 archivos señalados en §8 |
| P6 Documentación | ✅ COMPLETADO | — |

### Acción pendiente que sí requiere intervención humana

| Acción | Detalle |
|---|---|
| Re-autorizar `TiaClaude.OpennessCli.exe` (opcional) | Está STALE. Requiere TIA Portal GUI y clic en «Sí» + «No preguntar de nuevo». **No bloquea el flujo MCP** |
| Cerrar/descartar cambios del fixture | Si quedó abierto en la instancia de TIA, el fixture es una copia en `Temp`; se puede descartar sin consecuencias |

---

## 12. Clasificación de evidencias

| Clasificación | Contenido |
|---------------|-----------|
| **VERIFICADO** | Sintaxis PS 5.1 de los 7 ficheros; 20/20 pruebas; ejecución real de ambos comandos contra HKLM (10 grupos, 41 sub-entradas); hash SHA-256 Base64 de los 7 ejecutables; coincidencia ruta+fecha+sha256 con `Entry`, `Entry (12)`, `Entry (14)`, `Entry (15)`; `DateModified` en UTC confirmado en 4 entradas reales; invariantes de contadores en el JSON; invocación real de `-CheckOpenness` desde ambos `build.ps1` con JSON generado y códigos 0/1/2 correctos; ruta `..\..\scripts` existe y `..\scripts` no. **P4: dos conexiones MCP independientes con `tia-inspect` (`isConnected=true`, `GetState`+`GetProject`), tercera sesión con `OpenProject`+`GetProjectTree` leyendo el árbol real de un fixture desechable, dos sesiones adicionales con `tia-create` idénticas, 0 ventanas de autorización de Siemens en 5 sesiones (11-18 ventanas top-level observadas por sesión), whitelist sin cambios (10/41) antes y después, 0 MCP residuales, 0 instancias TIA al final, hashes de los ejecutables usados idénticos antes y después, proyecto original del worktree sin modificar (`git status` limpio).** |
| **REPORTADO** | Conflictos P5 en `awesome-tia-portal`; ruta y hashes de los ejecutables de los worktrees `TIA-Claude` y `TIA-Claude-cli-anything`. |
| **INFERIDO** | Que `TiaClaude.OpennessCli.exe` requerirá re-autorización solo cuando se recompile o cambie de ruta. |
| **NO COMPROBADO** | Que `TiaClaude.OpennessCli.exe` (STALE) se comporte sin diálogo tras re-autorizar: no se ha re-autorizado. Que la autorización resista a un reinicio del equipo o a una actualización de TIA Portal: la whitelist es local. |

---

**Cierre técnico P1–P3 completado y probado. P4 completado: PASS (dos conexiones MCP independientes sin solicitud repetitiva de autorización, con lectura real de contenido de proyecto).**
