<#
.SYNOPSIS
    Gestion de autorizaciones de Siemens TIA Portal Openness V20.
    Diagnostico y guia de autorizacion. SOLO LECTURA por defecto.

.DESCRIPTION
    Dos modos de operacion:
      1. -Audit: Analiza la whitelist y compara con los ejecutables cliente reales.
      2. -Guide: Muestra el procedimiento oficial de Siemens para autorizar
         ejecutables mediante el dialogo de confirmacion de TIA Portal.

    Delega la comparacion de identidad en el modulo compartido
    TiaOpennessWhitelist.psm1, igual que Invoke-TiaOpennessWhitelistAudit.ps1
    y que las pruebas de regresion.

.REGLA DE SEGURIDAD
    Solo lectura por defecto. No modifica el registro de Windows.
    Para autorizar un ejecutable se debe usar el dialogo oficial de Siemens
    en TIA Portal (clic en "Si" + "No preguntar de nuevo").

.PARAMETER OutputPath
    Ruta del archivo JSON de informe de salida.
.PARAMETER TiaPortalLocation
    Ruta de instalacion de TIA Portal.
.PARAMETER RegistryPath
    Ruta del registro de la whitelist de Openness V20.
.PARAMETER SearchRoot
    Repositorios donde buscar ejecutables cliente de Openness.
.PARAMETER AuditOnly
    Solo ejecutar diagnostico de auditoria.
.PARAMETER ShowGuide
    Mostrar guia de autorizacion oficial de Siemens.

.EXAMPLE
    .\Invoke-TiaOpennessAuthorization.ps1 -AuditOnly -OutputPath ./audit.json
.EXAMPLE
    .\Invoke-TiaOpennessAuthorization.ps1 -ShowGuide
#>
[CmdletBinding()]
param(
    [string]$OutputPath = (Join-Path $PSScriptRoot 'openness-authorization-audit.json'),
    [string]$TiaPortalLocation = 'C:\Program Files\Siemens\Automation\Portal V20',
    [string]$RegistryPath = 'HKLM:\SOFTWARE\Siemens\Automation\Openness\20.0\Whitelist',
    [string[]]$SearchRoot,
    [switch]$AuditOnly,
    [switch]$ShowGuide
)

$ErrorActionPreference = 'Stop'

$modulePath = Join-Path $PSScriptRoot 'TiaOpennessWhitelist.psm1'
if (-not (Test-Path -LiteralPath $modulePath -PathType Leaf)) {
    Write-Error -ErrorAction Continue ('No se encuentra el modulo compartido: ' + $modulePath)
    exit 2
}
Import-Module -Name $modulePath -Force -ErrorAction Stop

function Get-DefaultSearchRoot {
    $roots = @()
    $current = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
    $roots += $current
    $parent = Split-Path -Parent $current
    if (Test-Path -LiteralPath $parent -PathType Container) {
        foreach ($dir in @(Get-ChildItem -LiteralPath $parent -Directory -ErrorAction SilentlyContinue)) {
            if ($dir.FullName -eq $current) { continue }
            if (Test-Path -LiteralPath (Join-Path $dir.FullName '30-tools\mcp') -PathType Container) {
                $roots += $dir.FullName
            }
        }
    }
    return , $roots
}

function Get-TiaPortalVersionInfo {
    $assemblyPath = Join-Path $TiaPortalLocation 'PublicAPI\V20\Siemens.Engineering.dll'
    if (-not (Test-Path -LiteralPath $assemblyPath -PathType Leaf)) {
        return @{ found = $false; version = $null; path = $assemblyPath; error = 'No se encontro Siemens.Engineering.dll' }
    }
    try {
        $asmName = [Reflection.AssemblyName]::GetAssemblyName($assemblyPath)
        return @{ found = $true; version = $asmName.Version.ToString(); major = $asmName.Version.Major; path = $assemblyPath }
    }
    catch {
        return @{ found = $false; version = $null; path = $assemblyPath; error = $_.Exception.Message }
    }
}

function Show-SiemensAuthorizationGuide {
    param([object]$Comparison, [object]$Summary)

    Write-Host ''
    Write-Host '========================================================================' -ForegroundColor Cyan
    Write-Host '  PROCEDIMIENTO OFICIAL DE SIEMENS PARA AUTORIZAR EJECUTABLES DE OPENNESS V20' -ForegroundColor Cyan
    Write-Host '========================================================================' -ForegroundColor Cyan
    Write-Host ''
    Write-Host 'Cuando un ejecutable no autorizado intenta conectar via Openness V20,' -ForegroundColor Yellow
    Write-Host 'TIA Portal muestra un cuadro de dialogo de autorizacion.' -ForegroundColor Yellow
    Write-Host ''
    Write-Host 'PROCEDIMIENTO:' -ForegroundColor Yellow
    Write-Host '  1. Inicie TIA Portal V20 normalmente (interfaz de usuario).' -ForegroundColor White
    Write-Host '  2. Ejecute el ejecutable que desee autorizar.' -ForegroundColor White
    Write-Host '  3. Cuando aparezca el dialogo de autorizacion de Openness:' -ForegroundColor White
    Write-Host '     a. Lea el nombre del ejecutable y su origen.' -ForegroundColor White
    Write-Host '     b. Verifique que sea el ejecutable legitimo de T-IA Portal.' -ForegroundColor White
    Write-Host '     c. Marque la casilla ''No preguntar de nuevo'' (autorizacion persistente).' -ForegroundColor White
    Write-Host '     d. Haga clic en ''Si'' o ''Aceptar''.' -ForegroundColor White
    Write-Host ''
    Write-Host 'DIFERENCIA ENTRE "Si" Y "Si a todas":' -ForegroundColor Red
    Write-Host '  - "Si" de una sola conexion: autoriza unicamente esa sesion.' -ForegroundColor White
    Write-Host '  - "Si a todas" (casilla marcada): crea la entrada persistente en el registro.' -ForegroundColor White
    Write-Host ''
    Write-Host 'EJECUTABLES QUE REQUIEREN AUTORIZACION NUEVA:' -ForegroundColor Yellow

    # Prioridad funcional: primero el cliente operativo (MCP/CLI), despues las
    # sondas de diagnostico, que no hacen Attach ni sustituyen al cliente.
    $operationalPending = @($Comparison | Where-Object { $_.authorizationStatus -eq 'MISSING' -and $_.relevance -ne 'sonda-diagnostico' })
    $probePending = @($Comparison | Where-Object { $_.authorizationStatus -eq 'MISSING' -and $_.relevance -eq 'sonda-diagnostico' })

    if ($operationalPending.Count -gt 0) {
        Write-Host ''
        Write-Host '  Cliente OPERATIVO (bloquea el flujo MCP/CLI):' -ForegroundColor Red
        foreach ($exe in $operationalPending) {
            Write-Host ('   - ' + $exe.exeName + '  [' + $exe.relevance + ']') -ForegroundColor Yellow
            Write-Host ('     Ruta: ' + $exe.path) -ForegroundColor Gray
            Write-Host ('     SHA-256 (Base64): ' + $exe.hashBase64) -ForegroundColor Gray
        }
    }

    $operationalStale = @($Comparison | Where-Object { $_.authorizationStatus -eq 'STALE' -and $_.relevance -ne 'sonda-diagnostico' })
    if ($operationalStale.Count -gt 0) {
        Write-Host ''
        Write-Host '  Cliente OPERATIVO con autorizacion historica OBSOLETA:' -ForegroundColor Yellow
        foreach ($exe in $operationalStale) {
            Write-Host ('   - ' + $exe.exeName + '  [' + $exe.relevance + ']') -ForegroundColor Yellow
            Write-Host ('     Ruta: ' + $exe.path) -ForegroundColor Gray
            Write-Host ('     Motivo: ' + $exe.statusReason) -ForegroundColor DarkGray
        }
    }

    if ($probePending.Count -gt 0) {
        Write-Host ''
        Write-Host '  Sondas de diagnostico (no son cliente operativo, no bloquean el flujo MCP):' -ForegroundColor DarkGray
        foreach ($exe in $probePending) {
            Write-Host ('   - ' + $exe.exeName) -ForegroundColor DarkGray
            Write-Host ('     Ruta: ' + $exe.path) -ForegroundColor DarkGray
        }
    }

    $nonePending = ($operationalPending.Count -eq 0) -and ($operationalStale.Count -eq 0)
    if ($nonePending) {
        Write-Host ''
        Write-Host '  Ningun cliente OPERATIVO necesita autorizacion nueva.' -ForegroundColor Green
    }

    $unknown = @($Comparison | Where-Object { $_.authorizationStatus -eq 'UNKNOWN' })
    if ($unknown.Count -gt 0) {
        Write-Host ''
        Write-Host 'NO COMPROBABLES (UNKNOWN - no tratar como autorizados):' -ForegroundColor Magenta
        foreach ($exe in $unknown) {
            Write-Host ('  - ' + $exe.exeName + ' : ' + $exe.statusReason) -ForegroundColor Magenta
        }
    }

    Write-Host ''
    Write-Host 'PARA REVERTIR UNA AUTORIZACION:' -ForegroundColor Yellow
    Write-Host '  regedit -> HKEY_LOCAL_MACHINE\SOFTWARE\Siemens\Automation\Openness\20.0\Whitelist' -ForegroundColor White
    Write-Host '  Elimine la sub-entrada correspondiente. Requiere permisos administrativos.' -ForegroundColor White
    Write-Host ''
}

try {
    Write-Host '=== DIAGNOSTICO DE AUTORIZACION DE OPENNESS V20 ===' -ForegroundColor Cyan

    Write-Host ''
    Write-Host '[1/6] Detectando version de TIA Portal...' -ForegroundColor Cyan
    $tiaInfo = Get-TiaPortalVersionInfo
    if ($tiaInfo.found) { $tiaVersionText = $tiaInfo.version } else { $tiaVersionText = 'NO ENCONTRADA' }
    Write-Host ('      Version: ' + $tiaVersionText) -ForegroundColor Yellow

    Write-Host ''
    Write-Host '[2/6] Leyendo whitelist de Openness V20...' -ForegroundColor Cyan
    $whitelist = Get-TiaOpennessWhitelist -RegistryPath $RegistryPath
    if ($whitelist.readable) {
        Write-Host ('      Grupos: ' + $whitelist.groupCount + ' | Sub-entradas: ' + $whitelist.entryCount) -ForegroundColor Yellow
    }
    else {
        Write-Host ('      No se pudo leer la whitelist: ' + $whitelist.error) -ForegroundColor Red
    }

    Write-Host ''
    Write-Host '[3/6] Resolviendo repositorios donde buscar clientes Openness...' -ForegroundColor Cyan
    if ($null -eq $SearchRoot -or @($SearchRoot).Count -eq 0) {
        $roots = Get-DefaultSearchRoot
    }
    else {
        $roots = @($SearchRoot)
    }
    foreach ($r in $roots) { Write-Host ('      ' + $r) -ForegroundColor DarkGray }

    Write-Host ''
    Write-Host '[4/6] Identificando ejecutables cliente de Openness...' -ForegroundColor Cyan
    $executables = Find-TiaOpennessClientExecutable -SearchRoot $roots
    $exeCount = Get-TiaCount $executables
    Write-Host ('      Ejecutables cliente encontrados: ' + $exeCount) -ForegroundColor Yellow

    Write-Host ''
    Write-Host '[5/6] Comparando identidad contra la whitelist...' -ForegroundColor Cyan
    $comparison = Compare-TiaOpennessAuthorization -Whitelist $whitelist -Executables $executables
    $summary = Get-TiaOpennessStatusSummary -Results $comparison
    Write-Host ('      VALID=' + $summary.validCount + ' STALE=' + $summary.staleCount + ' MISSING=' + $summary.missingCount + ' UNKNOWN=' + $summary.unknownCount + ' TOTAL=' + $summary.totalExecutables) -ForegroundColor Cyan
    Write-Host ('      Invariante statusSum==TOTAL: ' + $summary.invariants.statusSumEqualsTotal) -ForegroundColor DarkGray
    Write-Host ('      Invariante valid+notValid==TOTAL: ' + $summary.invariants.validPlusNotValidEqualsTotal) -ForegroundColor DarkGray

    Write-Host ''
    Write-Host '[6/6] Generando informe JSON...' -ForegroundColor Cyan

    $recommendations = @()
    if ($summary.missingCount -gt 0) {
        $recommendations += ('Ejecutables sin autorizacion (MISSING): ' + $summary.missingCount)
    }
    if ($summary.staleCount -gt 0) {
        $recommendations += ('Ejecutables con autorizacion historica obsoleta (STALE): ' + $summary.staleCount)
    }
    if ($summary.unknownCount -gt 0) {
        $recommendations += ('Ejecutables no comprobables (UNKNOWN): ' + $summary.unknownCount)
    }
    if (-not $whitelist.readable) {
        $recommendations += 'La whitelist no se pudo leer: todos los ejecutables quedan en estado UNKNOWN.'
    }

    $report = [ordered]@{
        schemaVersion = 2
        generatedAtUtc = (Get-Date).ToUniversalTime().ToString('o')
        tiaPortalLocation = $TiaPortalLocation
        registryPath = $RegistryPath
        searchRoots = $roots
        tiaPortal = $tiaInfo
        whitelist = [ordered]@{
            exists = $whitelist.exists
            readable = $whitelist.readable
            error = $whitelist.error
            groupCount = $whitelist.groupCount
            entryCount = $whitelist.entryCount
            groups = $whitelist.groups
        }
        inventory = $executables
        comparison = $comparison
        summary = [ordered]@{
            totalExecutables = $summary.totalExecutables
            validCount = $summary.validCount
            staleCount = $summary.staleCount
            missingCount = $summary.missingCount
            unknownCount = $summary.unknownCount
            notValidCount = $summary.notValidCount
            whitelistedCount = $summary.whitelistedCount
            notWhitelistedCount = $summary.notWhitelistedCount
            allWhitelisted = $summary.allWhitelisted
            invariants = $summary.invariants
        }
        recommendations = $recommendations
    }

    $parent = Split-Path -Parent $OutputPath
    if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
    $report | ConvertTo-Json -Depth 12 | Set-Content -Encoding UTF8 -LiteralPath $OutputPath

    Write-Host ''
    Write-Host '=== INFORME GUARDADO ===' -ForegroundColor Cyan
    Write-Host ('Ruta: ' + $OutputPath) -ForegroundColor Cyan

    if ($ShowGuide -or $summary.notValidCount -gt 0) {
        Show-SiemensAuthorizationGuide -Comparison $comparison -Summary $summary
    }

    if ($summary.notValidCount -gt 0) { exit 1 }
    exit 0
}
catch {
    Write-Error -ErrorAction Continue $_.Exception.Message
    exit 2
}
