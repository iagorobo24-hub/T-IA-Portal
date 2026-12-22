> **Nota de distribución:** los volcados JSON completos de autorización/whitelist y validación de sesiones se excluyen del candidato público por contener rutas y huellas del equipo. Las referencias siguientes a dichos archivos corresponden a evidencia local generada por el operador; no están incluidas en un clon limpio. Los resultados históricos no se reinterpretan ni se reproducen por esta revisión.

# Gestión de Autorizaciones de Siemens TIA Portal Openness V20

**Repositorio:** `TIA-Claude-openness-v20-fix`
**Rama:** `fix/v20-openness-bootstrap-20261112`
**HEAD:** `c016c6b`
**Estado:** Software P1–P3 completado y probado. **P4 (validación real en TIA Portal) completado: PASS.**

---

## 1. Resumen Ejecutivo

Documento de referencia para la autorización de ejecutables Openness V20: cómo identifica Siemens un ejecutable, cómo se consulta la whitelist, qué significa cada estado, cómo usar el diagnóstico desde un agente y cómo realizar una autorización persistente oficial.

### Resultado actual del diagnóstico

| Métrica | Valor |
|---------|-------|
| Versión TIA Portal detectada | V20.0.0.0 |
| `Api.Global.Openness().Initialize(20)` | OK (`resolverInitialized=true`) |
| Usuario en grupo Openness | Sí (`IsUserInGroup=True`) |
| `Siemens.Engineering.dll` V20 | Cargado correctamente (20.0.0.0) |
| `TiaPortal.GetProcesses()` | OK (`readOnlyApiProbe=true`) |
| Grupos en whitelist | 10 |
| Sub-entradas individuales en whitelist | 41 |
| Ejecutables cliente de Openness evaluados | 7 (5 operativos + 2 sondas) |
| **VALID** (autorizados y verificados criptográficamente) | **4** |
| **STALE** (autorización histórica obsoleta) | 1 |
| **MISSING** (sin autorización) | 2 |
| **UNKNOWN** (no comprobable) | 0 |

**Conclusión clave:** los cuatro `TiaMcpServer.exe` operativos (tia-inspect y tia-create de `TIA-Claude` y `TIA-Claude-cli-anything`) **ya están autorizados** con ruta, fecha y SHA-256 verificados. No requieren ninguna aprobación nueva para el flujo MCP.

---

## 2. Cómo identifica Siemens un ejecutable

Siemens identifica un ejecutable para Openness V20 mediante cuatro atributos combinados:

| Atributo | Descripción |
|----------|-------------|
| **Nombre del ejecutable** | Nombre del archivo `.exe`; se usa como grupo principal en la whitelist del registro. |
| **Ruta absoluta** | Valor `Path` de cada sub-entrada. |
| **SHA-256 (Base64)** | Hash del contenido del ejecutable, valor `FileHash`. 32 bytes → 44 caracteres Base64. |
| **Fecha de modificación** | Valor `DateModified`. **Siemens lo almacena en UTC**, no en hora local. |

Una conexión se autoriza solo cuando los cuatro coinciden con una sub-entrada existente. Si el ejecutable se recompila (cambia el hash), cambia de ruta o cambia de fecha, la autorización previa deja de ser válida.

### Detalle crítico: la fecha es UTC

Verificado empíricamente en esta máquina contra entradas reales de la whitelist:

| Ejecutable | `DateModified` en registro | `LastWriteTime` local | `LastWriteTimeUtc` |
|------------|---------------------------|----------------------|--------------------|
| `TiaMcpServer.exe` (tia-inspect, TIA-Claude) | `2026/09/28 09:58:32.315` | `2026/09/28 11:58:32.315` (+02:00) | `2026-09-28T09:58:32.3156110Z` |
| `TiaMcpServer.exe` (tia-create, TIA-Claude) | `2026/09/25 10:21:17.677` | `2026/09/25 12:21:17.677` (+02:00) | `2026-09-25T10:21:17.6772360Z` |
| `TiaMcpServer.exe` (tia-inspect, cli-anything) | `2026/11/06 09:38:33.006` | `2026/11/06 10:38:33.006` (+01:00) | `2026-11-06T09:38:33.0065841Z` |

El registro guarda siempre el instante UTC. Interpretar ese valor como hora local produce un desplazamiento de 1 o 2 horas y descarta todas las autorizaciones válidas.

**Precisión:** el registro guarda 3 dígitos fraccionarios (milisegundos); el sistema de archivos guarda 7 (100 ns). La comparación debe truncar a milisegundos.

---

## 3. Cómo se consulta correctamente la whitelist

```
HKEY_LOCAL_MACHINE\SOFTWARE\Siemens\Automation\Openness\20.0\Whitelist
```

### Estructura

- Cada subclave de primer nivel es el **nombre del ejecutable** (grupo de aplicación), por ejemplo `TiaMcpServer.exe`.
- Bajo cada grupo hay sub-entradas individuales (`Entry`, `Entry (1)`, …), cada una una autorización histórica.
- Cada sub-entrada contiene `Path`, `DateModified` y `FileHash`.

### Importante

- **10 grupos ≠ 10 autorizaciones.** `TiaMcpServer.exe` tiene 16 sub-entradas históricas; `TiaClaude.OpennessCli.exe` tiene 10.
- **Un grupo no es una autorización.** La existencia del grupo no significa que el ejecutable esté autorizado: hay que comparar ruta, fecha y hash contra **cada** sub-entrada.
- Las sub-entradas históricas no se limpian automáticamente: por eso hay 41 sub-entradas para 10 ejecutables.

---

## 4. Estados de autorización

| Estado | Significado | Evidencia requerida | Acción |
|--------|-------------|---------------------|--------|
| **VALID** | Ruta, fecha (UTC/ms) y SHA-256 coinciden con una sub-entrada | Hash real del ejecutable idéntico al `FileHash`; ruta y fecha normalizada idénticas | Ninguna. Autorizado. |
| **STALE** | Existe autorización previa del mismo nombre, pero ninguna sub-entrada coincide | Al menos una sub-entrada del mismo nombre; ruta, fecha o hash difieren | Re-autorizar vía diálogo de TIA Portal. |
| **MISSING** | No existe grupo en la whitelist con ese nombre | Ninguna sub-clave con ese `.exe` | Ejecutar una vez con TIA Portal abierto y aceptar el diálogo. |
| **UNKNOWN** | No se puede determinar | Registro ilegible, hash no calculable o fecha no interpretable | Investigar. **Nunca tratar como autorizado.** |

**Regla de seguridad:** nunca marcar `VALID` si el ejecutable no puede leerse o su hash no puede calcularse.

---

## 5. Cómo afecta recompilar a las autorizaciones

Recompilar cambia el binario, luego cambia el SHA-256, luego invalida la autorización:

1. `FileHash` deja de coincidir → la entrada pasa de `VALID` a `STALE`.
2. La siguiente conexión muestra el diálogo de autorización.
3. El usuario debe aceptar de nuevo («Sí» + «No preguntar de nuevo») para crear una sub-entrada con el hash actualizado.

**Mitigación integrada:** `build.ps1 -CheckOpenness` comprueba el binario **antes** de recompilar y avisa si la autorización vigente se va a perder. Esto permite decidir no recompilar, o copiar el binario ya autorizado en lugar de generar uno nuevo.

**Recomendación operativa:** mantener un número reducido de ejecutables estables en rutas conocidas. Los cuatro `TiaMcpServer.exe` actuales ya están autorizados: reutilizarlos evita recompilar y volver a pedir permisos.

---

## 6. Inventario y matriz de autorizaciones (resultado verificado)

### Operativos (cliente MCP / CLI) — prioridad funcional

| # | Ejecutable | Worktree | SHA-256 Base64 | Sub-entrada | Estado |
|:--|:--|:--|:--|:--|:--|
| 1 | `TiaMcpServer.exe` (tia-inspect) | `TIA-Claude` | `0briN026KrqEIdicJUarAC34uLqQXKBzKzk8MLrkyKs=` | `Entry` | **VALID** |
| 2 | `TiaMcpServer.exe` (tia-create) | `TIA-Claude` | `UVsRPVI63fDRvAT4vJdfY0ht96ArxoD9e+JSq3zt85k=` | `Entry (12)` | **VALID** |
| 3 | `TiaMcpServer.exe` (tia-inspect) | `TIA-Claude-cli-anything` | `vUGbYo01CiKs/HRmOIATnCqPXjVyfYdBsLoaac4YPN4=` | `Entry (14)` | **VALID** |
| 4 | `TiaMcpServer.exe` (tia-create) | `TIA-Claude-cli-anything` | `e+fhVam6cOH/uHCAM0YoZe2XB9HsfC75mRbgnNYCjo0=` | `Entry (15)` | **VALID** |
| 5 | `TiaClaude.OpennessCli.exe` | `TIA-Claude` | `mczGlxGXs8OfCPZ5JPlNR1EnkzzBEO69XFW1dxpkUgM=` | `Entry (9)` | **STALE** (ruta coincide; fecha y/o hash difieren) |

### Sondas de diagnóstico (no son cliente operativo)

| # | Ejecutable | Worktree | SHA-256 Base64 | Estado |
|:--|:--|:--|:--|:--|
| 6 | `TiaClaude.DirectOpennessProbe.exe` | `TIA-Claude-openness-v20-fix` | `aDksaztHUqXAvLeXcPUDzBrfme7tCOQIXf3nqQrGDzQ=` | **MISSING** |
| 7 | `TiaClaude.DirectOpennessProbe.exe` | `TIA-Claude` | `vTlF5AJvqOHMyvLZUXwgFSGnpcpaKTq13brGc6ByJAQ=` | **MISSING** |

**Nota sobre las sondas:** `TiaClaude.DirectOpennessProbe.exe` solo inicializa el resolver y enumera procesos; no hace `Attach()` a un proyecto. Aunque se autorice, no demuestra autorización persistente para operaciones MCP. La prioridad funcional es `TiaMcpServer.exe`, y ya está autorizado.

---

## 7. Herramientas de diagnóstico

Todas comparten la **misma implementación** en `TiaOpennessWhitelist.psm1`, de modo que las pruebas ejercitan exactamente el código desplegado.

| Archivo | Función |
|---------|---------|
| `TiaOpennessWhitelist.psm1` | Módulo de producción: lectura de whitelist, identidad de ejecutables, comparación, contadores e invariantes. |
| `Invoke-TiaOpennessWhitelistAudit.ps1` | Comando de auditoría. Genera el informe JSON. |
| `Invoke-TiaOpennessAuthorization.ps1` | Auditoría + guía oficial de autorización. |
| `Invoke-TiaOpennessWhitelistCheck.ps1` | Envoltura para los `build.ps1`: invoca la auditoría sobre un binario y **verifica que se ejecutó de verdad**. |
| `Test-TiaOpennessWhitelist.ps1` | 20 pruebas de regresión sobre el módulo de producción. |

### Uso

```powershell
# Auditoría completa de los repositorios
.\Invoke-TiaOpennessWhitelistAudit.ps1 -OutputPath ./reporte-whitelist.json

# Auditoría + guía de autorización
.\Invoke-TiaOpennessAuthorization.ps1 -AuditOnly

# Comprobar un binario concreto
.\Invoke-TiaOpennessWhitelistAudit.ps1 -ExecutablePath ..\bin\v20\TiaMcpServer.exe

# Desde los build.ps1
.\build.ps1 -CheckOpenness          # comprueba antes y después de compilar
.\build.ps1 -OpennessCheckOnly      # solo comprueba, no compila
```

### Códigos de salida

| Código | Significado |
|--------|-------------|
| 0 | Todos los ejecutables evaluados están `VALID`. |
| 1 | Hay algún ejecutable `STALE`, `MISSING` o `UNKNOWN`. |
| 2 | Error de instrumentación (módulo o script no encontrado, ejecutable inexistente). |

En `Invoke-TiaOpennessWhitelistCheck.ps1` el código 2 significa explícitamente **que la comprobación no se pudo ejecutar**. Un diagnóstico ausente nunca se reporta como comprobación satisfactoria.

---

## 8. Cómo usar el diagnóstico desde un agente

Antes de una operación que pueda bloquearse esperando permisos:

1. Ejecutar `Invoke-TiaOpennessWhitelistAudit.ps1`.
2. Leer `summary.invariants` (deben ser ambos `true`) y `summary.validCount` / `staleCount` / `missingCount` / `unknownCount`.
3. Para cada `MISSING` o `STALE`, el agente sabe que su conexión provocará el diálogo de autorización de Siemens.
4. Si el estado es `VALID`, el ejecutable puede conectarse sin intervención humana.
5. No convertir `UNKNOWN` en `VALID`. No bloquear una operación legítima por una detección incompleta.

Ejemplo de lectura desde un agente:

```powershell
$report = Get-Content .\openness-whitelist-audit.json -Raw | ConvertFrom-Json
if (-not $report.summary.invariants.statusSumEqualsTotal) { throw 'Informe inconsistente' }
$report.comparison | Where-Object { -not $_.isValid } |
    Select-Object exeName, relevance, authorizationStatus, statusReason
```

---

## 9. Cómo realizar una autorización persistente oficial

1. **Inicie TIA Portal V20** con interfaz gráfica.
2. **Ejecute el ejecutable** que desee autorizar.
3. **En el diálogo de autorización de Openness:**
   - Lea el nombre y el origen del ejecutable.
   - Verifique que sea el ejecutable legítimo de T-IA Portal.
   - **Marque «No preguntar de nuevo».**
   - Haga clic en **«Sí»**.
4. **Verifique:** ejecute de nuevo; si no aparece el diálogo, la autorización persiste.

**«Sí» frente a «Sí a todas»:**
- «Sí» de una sola conexión: autoriza únicamente esa sesión.
- «Sí a todas» (casilla marcada): crea la entrada persistente en el registro.

---

## 10. Cómo renovar una autorización cuando cambia la identidad

1. `Invoke-TiaOpennessWhitelistAudit.ps1` confirma el estado `STALE`.
2. Inicie TIA Portal V20.
3. Ejecute el ejecutable (nuevo hash o nueva ruta).
4. Acepte el diálogo («Sí» + «No preguntar de nuevo»).
5. Vuelva a ejecutar la auditoría: el estado debe pasar a `VALID`.

---

## 11. Aspectos que siguen requiriendo aprobación humana

| Aspecto | Por qué |
|---------|---------|
| Autorizar `TiaClaude.OpennessCli.exe` (STALE) | Requiere clic en «Sí» en el diálogo de TIA Portal GUI. |
| Autorizar las sondas `DirectOpennessProbe.exe` (MISSING) | Ídem; además son sondas, no cliente operativo. |
| Eliminar entradas de whitelist | Requiere permisos administrativos en el registro. |
| **Dos conexiones sucesivas sin aviso repetido** | Requiere TIA Portal GUI en ejecución y ejecutar el cliente MCP dos veces. No verificable en este entorno. |

---

## 12. Validación real (P4) — VERIFICADO

Validación funcional ejecutada contra TIA Portal V20 con interfaz gráfica. Evidencia completa en `openness-p4-validation.json`.

### Resultado: PASS

| Comprobación | Sesión 1 (tia-inspect) | Sesión 2 (tia-inspect) | Evidencia |
|---|---|---|---|
| Identidad del ejecutable | `TiaMcpServer.exe` (tia-inspect, `TIA-Claude`) | misma ruta, proceso MCP nuevo | `sessions[].executable` |
| Hash SHA-256 (Base64) | `0briN026KrqEIdicJUarAC34uLqQXKBzKzk8MLrkyKs=` | idéntico | `sessions[].hashBase64` |
| Estado de whitelist | **VALID** (`Entry`) | **VALID** (`Entry`) | `sessions[].whitelistStatusBefore` |
| PID TIA Portal | 15572 (instancia GUI) | 15572 (misma instancia, sin reiniciar) | `sessions[].tiaPidsBefore` |
| Conexión Openness | `Connect` ok → `isConnected=true` | `Connect` ok → `isConnected=true` | `sessions[].toolResults` |
| Operación read-only | `GetState` + `GetProject` | `GetState` + `GetProject` | `sessions[].toolResults` |
| Diálogo de autorización | **ninguno** (0 de 11 ventanas) | **ninguno** (0 de 11) | `sessions[].authorizationDialogShown=false` |
| Cierre limpio | `Disconnect` ok, 0 MCP residuales | `Disconnect` ok, 0 MCP residuales | `p4-final-state.json` |

### Lectura real de contenido de proyecto

Una sesión adicional (quinto proceso MCP independiente) abrió un fixture desechable y leyó su árbol:

- `OpenProject` → `Project '...\p4-fixture\project\proj\IOT2050_S7_CompleteProject_V20.ap20' opened` (24,8 s)
- `GetProjectTree` → árbol real: `IOT2050_S7_CompleteProject_V20` → ET 200SP station_1 → Rack_0 → PLC_1 → PlcSoftware, OPC UA_1, PROFINET interface_1
- `GetState` → `isConnected=true`, `project=IOT2050_S7_CompleteProject_V20`

El fixture se creó como copia en `AppData\Local\Temp`, con manifiesto `.tia-agent-fixture.json` validado por `Assert-TiaFixtureManifest.ps1` (el validador real del proyecto). El proyecto original del worktree **no fue modificado**: `git status` limpio en esa ruta y cero ficheros con `LastWriteTime` reciente.

### Validación de tia-create

`tia-create` se validó con el mismo criterio y su propio ejecutable autorizado (`UVsRPVI63fDRvAT4vJdfY0ht96ArxoD9e+JSq3zt85k=`, `Entry (12)`): conectó, abrió el fixture, leyó el árbol y cerró sin ninguna ventana de autorización.

### La whitelist no cambió

Antes y después de las cinco sesiones: **10 grupos / 41 sub-entradas**. No se creó ninguna entrada nueva: los ejecutables ya estaban autorizados y por eso no se pidió nada.

### Distinción importante

Durante el cierre del fixture apareció la ventana **"Project has been modified. (0100:000200)"**. Es el aviso de guardado de TIA Portal, **no** la autorización de Openness. `CloseProject` devolvió `Failed closing project` por ese diálogo, aunque el proyecto se cerró igualmente. Ninguna de las sesiones mostró un diálogo de autorización de Siemens.

---

## 13. Limitaciones

- Diagnóstico de solo lectura: no modifica el registro ni inicia TIA Portal.
- La autorización real requiere la GUI de TIA Portal.
- La whitelist es específica de esta instalación.
- No se han realizado dos conexiones reales seguidas (criterio de cierre P4): no hay TIA Portal GUI en ejecución en este entorno.
- El estado `VALID` acredita identidad criptográfica contra el registro; **no** sustituye la verificación en vivo del comportamiento de conexión.

---

## 14. Referencias

- [Siemens TIA Portal Openness API Documentation V20](https://docs.tia.siemens.cloud/r/en-us/v20/tia-portal-openness-api-for-automation-of-engineering-workflows/)
- [Connecting to the TIA Portal — Openness API](https://docs.tia.siemens.com/r/en-us/v20/tia-portal-openness-api-for-automation-of-engineering-workflows/tia-portal-openness-api/general-functions/connecting-to-the-tia-portal)
- [ADR-002: Versión TIA Portal V20](../../00-meta/decisiones/ADR-002-version-tia.md)
- [ADR-006: Límites de Seguridad](../../00-meta/decisiones/ADR-006-limites-seguridad.md)
