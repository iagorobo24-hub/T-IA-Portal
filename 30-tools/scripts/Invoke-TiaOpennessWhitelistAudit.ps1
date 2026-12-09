<#
.SYNOPSIS
    Diagnostico de solo lectura de la whitelist de Siemens TIA Portal Openness V20.

.DESCRIPTION
    Herramienta de diagnostico SOLO LECTURA. No inicia TIA Portal, no modifica
    el registro, no abre proyectos, no compila PLC.

    Delega toda la logica de comparacion de identidad en el modulo compartido
    TiaOpennessWhitelist.psm1, de modo que las pruebas de regresion ejercitan
    exactamente la misma implementacion que se despliega.

    Evalua unicamente los ejecutables cliente de Openness (servidores MCP,
    cliente CLI y sonda de diagnostico), no herramientas de compilacion ni
    ejecutables internos de Siemens.

.PARAMETER OutputPath
    Ruta del archivo JSON de informe de salida.
.PARAMETER TiaPortalLocation
    Ruta de instalacion de TIA Portal.
.PARAMETER RegistryPath
    Ruta del registro de la whitelist de Openness V20.
.PARAMETER SearchRoot
    Repositorios donde buscar ejecutables cliente de Openness.
    Por defecto: el worktree actual mas los worktrees hermanos detectados.
.PARAMETER ExecutablePath
    Auditar un ejecutable concreto en lugar de descubrir el inventario.
    Se usa desde los build.ps1 para verificar el binario recien publicado.

.EXAMPLE
    .\Invoke-TiaOpennessWhitelistAudit.ps1 -OutputPath ./reporte-whitelist.json

.NOTES
    Regla de seguridad: solo lectura. No modifica ni elimina entradas existentes.
    Compatible con PowerShell 5.1.
#>
[CmdletBinding()]
param(
    [string]$OutputPath = (Join-Path $PSScriptRoot 'openness-whitelist-audit.json'),
    [string]$TiaPortalLocation = 'C:\Program Files\Siemens\Automation\Portal V20',
    [string]$RegistryPath = 'HKLM:\SOFTWARE\Siemens\Automation\Openness\20.0\Whitelist',
    [string[]]$SearchRoot,
    [string]$ExecutablePath
)

$ErrorActionPreference = 'Stop'

$modulePath = Join-Path $PSScriptRoot 'TiaOpennessWhitelist.psm1'
if (-not (Test-Path -LiteralPath $modulePath -PathType Leaf)) {
    Write-Error -ErrorAction Continue ('No se encuentra el modulo compartido: ' + $modulePath)
    exit 2
}
Import-Module -Name $modulePath -Force -ErrorAction Stop

function Get-DefaultSearchRoot {
    <#
        Worktree actual + worktrees hermanos que contienen la carpeta 30-tools\mcp.
        Solo lectura: no se modifica ningun worktree.
    #>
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

try {
    Write-Host '=== DIAGNOSTICO DE WHITELIST DE OPENNESS V20 ===' -ForegroundColor Cyan

    Write-Host ''
    Write-Host '[1/6] Detectando version de TIA Portal...' -ForegroundColor Cyan
    $tiaInfo = Get-TiaPortalVersionInfo
    if ($tiaInfo.found) { $tiaVersionText = $tiaInfo.version } else { $tiaVersionText = 'NO ENCONTRADA' }
    Write-Host ('      Version: ' + $tiaVersionText) -ForegroundColor Yellow
    Write-Host ('      Ruta: ' + $tiaInfo.path) -ForegroundColor Yellow

    Write-Host ''
    Write-Host '[2/6] Leyendo whitelist de Openness V20...' -ForegroundColor Cyan
    $whitelist = Get-TiaOpennessWhitelist -RegistryPath $RegistryPath
    if ($whitelist.readable) {
        Write-Host ('      Grupos encontrados: ' + $whitelist.groupCount) -ForegroundColor Yellow
        Write-Host ('      Sub-entradas individuales: ' + $whitelist.entryCount) -ForegroundColor Yellow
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
    if (-not [string]::IsNullOrEmpty($ExecutablePath)) {
        if (-not (Test-Path -LiteralPath $ExecutablePath -PathType Leaf)) {
            Write-Error -ErrorAction Continue ('El ejecutable indicado no existe: ' + $ExecutablePath)
            exit 2
        }
        $relevance = 'operativo-mcp'
        if ([System.IO.Path]::GetFileName($ExecutablePath) -like '*DirectOpennessProbe*') { $relevance = 'sonda-diagnostico' }
        $executables = @(
            Get-TiaOpennessExecutableIdentity -Path $ExecutablePath -Source 'build-check' -Relevance $relevance
        )
    }
    else {
        $executables = Find-TiaOpennessClientExecutable -SearchRoot $roots
    }
    $exeCount = Get-TiaCount $executables
    $operational = 0
    $probe = 0
    foreach ($e in $executables) {
        if ($e.relevance -eq 'sonda-diagnostico') { $probe++ } else { $operational++ }
    }
    Write-Host ('      Ejecutables cliente encontrados: ' + $exeCount) -ForegroundColor Yellow
    Write-Host ('        operativos (MCP/CLI): ' + $operational) -ForegroundColor Yellow
    Write-Host ('        sonda de diagnostico: ' + $probe) -ForegroundColor Yellow

    Write-Host ''
    Write-Host '[5/6] Comparando identidad contra la whitelist...' -ForegroundColor Cyan
    $comparison = Compare-TiaOpennessAuthorization -Whitelist $whitelist -Executables $executables
    $summary = Get-TiaOpennessStatusSummary -Results $comparison

    Write-Host ('      VALID   (autorizado y verificado): ' + $summary.validCount) -ForegroundColor Green
    Write-Host ('      STALE   (autorizacion historica obsoleta): ' + $summary.staleCount) -ForegroundColor Yellow
    Write-Host ('      MISSING (sin autorizacion): ' + $summary.missingCount) -ForegroundColor Red
    Write-Host ('      UNKNOWN (no comprobable): ' + $summary.unknownCount) -ForegroundColor Magenta
    Write-Host ('      Invariante VALID+STALE+MISSING+UNKNOWN=TOTAL: ' + $summary.invariants.statusSumEqualsTotal) -ForegroundColor DarkGray
    Write-Host ('      Invariante VALID+NO_VALID=TOTAL: ' + $summary.invariants.validPlusNotValidEqualsTotal) -ForegroundColor DarkGray

    Write-Host ''
    Write-Host '[6/6] Generando informe JSON...' -ForegroundColor Cyan

    $recommendations = @()
    if ($summary.missingCount -gt 0) {
        $recommendations += ('Ejecutables sin autorizacion (MISSING): ' + $summary.missingCount + '. Provocaran dialogo de autorizacion al conectar.')
    }
    if ($summary.staleCount -gt 0) {
        $recommendations += ('Ejecutables con autorizacion historica obsoleta (STALE): ' + $summary.staleCount + '. Requieren re-autorizacion mediante el dialogo de TIA Portal.')
    }
    if ($summary.unknownCount -gt 0) {
        $recommendations += ('Ejecutables no comprobables (UNKNOWN): ' + $summary.unknownCount + '. No se deben tratar como autorizados.')
    }
    if (-not $whitelist.readable) {
        $recommendations += 'La whitelist no se pudo leer: todos los ejecutables quedan en estado UNKNOWN.'
    }
    if ($tiaInfo.found -and ($null -ne $tiaInfo.version)) {
        $verStart = $tiaInfo.version.Substring(0, [Math]::Min(3, $tiaInfo.version.Length))
        if ($verStart -ne '20.') {
            $recommendations += ('Version de TIA Portal detectada (' + $tiaInfo.version + ') no es V20. Verificar compatibilidad del resolver.')
        }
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
            operationalCount = $operational
            probeCount = $probe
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
    Write-Host ('VALID=' + $summary.validCount + ' STALE=' + $summary.staleCount + ' MISSING=' + $summary.missingCount + ' UNKNOWN=' + $summary.unknownCount + ' TOTAL=' + $summary.totalExecutables) -ForegroundColor Cyan

    if ($summary.notValidCount -gt 0) { exit 1 }
    exit 0
}
catch {
    Write-Error -ErrorAction Continue $_.Exception.Message
    exit 2
}
