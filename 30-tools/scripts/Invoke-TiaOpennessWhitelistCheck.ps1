<#
.SYNOPSIS
    Invoca la auditoria de whitelist de Openness V20 sobre un ejecutable concreto
    y verifica que la comprobacion se ha ejecutado de verdad.

.DESCRIPTION
    Envoltura de una sola responsabilidad para los build.ps1 de tia-inspect y
    tia-create:

      1. Resuelve el script de auditoria desde $PSScriptRoot (30-tools/scripts).
      2. Comprueba que el script existe ANTES de invocarlo.
      3. Lo invoca sobre el ejecutable indicado.
      4. Comprueba que el informe JSON se ha generado realmente y que es
         coherente con el ejecutable auditado.
      5. Devuelve el estado de autorizacion en codigos de salida.

    Un diagnostico ausente NO se reporta como comprobacion satisfactoria: si la
    herramienta no se pudo ejecutar, el codigo de salida es 2 y el build falla.

.CODIGOS DE SALIDA
    0 - la herramienta se ejecuto y el ejecutable esta VALID (autorizado)
    1 - la herramienta se ejecuto y el ejecutable NO esta VALID (STALE/MISSING/UNKNOWN)
    2 - la herramienta NO se pudo ejecutar (error de instrumentacion)

.PARAMETER ExecutablePath
    Ejecutable a auditar.
.PARAMETER OutputPath
    Ruta del JSON de salida de la auditoria.
.PARAMETER Phase
    Etapa informativa: 'pre-compile' o 'post-build'.
.PARAMETER RegistryPath
    Ruta del registro de la whitelist de Openness V20.

.EXAMPLE
    .\Invoke-TiaOpennessWhitelistCheck.ps1 -ExecutablePath ..\bin\v20\TiaMcpServer.exe -OutputPath ..\bin\v20\openness-whitelist-check.json -Phase post-build
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$ExecutablePath,
    [Parameter(Mandatory = $true)][string]$OutputPath,
    [string]$Phase = 'post-build',
    [string]$RegistryPath = 'HKLM:\SOFTWARE\Siemens\Automation\Openness\20.0\Whitelist'
)

$ErrorActionPreference = 'Stop'

$auditScript = Join-Path $PSScriptRoot 'Invoke-TiaOpennessWhitelistAudit.ps1'
if (-not (Test-Path -LiteralPath $auditScript -PathType Leaf)) {
    Write-Error -ErrorAction Continue ('[openness-check] No se encuentra el script de auditoria: ' + $auditScript)
    exit 2
}
if (-not (Test-Path -LiteralPath $ExecutablePath -PathType Leaf)) {
    Write-Error -ErrorAction Continue ('[openness-check] No se encuentra el ejecutable a auditar: ' + $ExecutablePath)
    exit 2
}

# Elimina el informe previo para que su presencia posterior pruebe la ejecucion.
if (Test-Path -LiteralPath $OutputPath) {
    Remove-Item -LiteralPath $OutputPath -Force -ErrorAction SilentlyContinue
}

$previousPreference = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & $auditScript -ExecutablePath $ExecutablePath -OutputPath $OutputPath -RegistryPath $RegistryPath 2>&1 |
        ForEach-Object { Write-Host ('    [openness-check] ' + $_) }
}
finally {
    $ErrorActionPreference = $previousPreference
}

# --- Comprobacion de que la herramienta se ha ejecutado de verdad ------------
if (-not (Test-Path -LiteralPath $OutputPath -PathType Leaf)) {
    Write-Error -ErrorAction Continue ('[openness-check] La auditoria no genero el informe esperado: ' + $OutputPath + '. La comprobacion NO se ha realizado.')
    exit 2
}

try {
    $report = Get-Content -LiteralPath $OutputPath -Raw | ConvertFrom-Json -ErrorAction Stop
}
catch {
    Write-Error -ErrorAction Continue ('[openness-check] El informe generado no es JSON valido: ' + $_.Exception.Message)
    exit 2
}

$comparison = @($report.comparison)
if ($comparison.Count -ne 1) {
    Write-Error -ErrorAction Continue ('[openness-check] El informe no contiene exactamente un ejecutable auditado (' + $comparison.Count + ').')
    exit 2
}

$entry = $comparison[0]
$expectedName = [System.IO.Path]::GetFileName($ExecutablePath)
if ($entry.exeName -ne $expectedName) {
    Write-Error -ErrorAction Continue ('[openness-check] El informe audita un ejecutable distinto: ' + $entry.exeName + ' (esperado ' + $expectedName + ').')
    exit 2
}

Write-Host ('    [openness-check] Ejecutable: ' + $entry.exeName)
Write-Host ('    [openness-check] Ruta: ' + $entry.path)
Write-Host ('    [openness-check] SHA-256 (Base64): ' + $entry.hashBase64)
Write-Host ('    [openness-check] Estado de autorizacion: ' + $entry.authorizationStatus)
Write-Host ('    [openness-check] Motivo: ' + $entry.statusReason)
Write-Host ('    [openness-check] Fase: ' + $Phase)

if ($entry.authorizationStatus -eq 'VALID') {
    Write-Host '    [openness-check] OK: el ejecutable esta autorizado y verificado (ruta + fecha UTC + SHA-256).' -ForegroundColor Green
    exit 0
}

Write-Host '    [openness-check] AVISO: el ejecutable NO esta autorizado en vigor. Al conectar se mostrara el dialogo de autorizacion de Siemens.' -ForegroundColor Yellow
exit 1
