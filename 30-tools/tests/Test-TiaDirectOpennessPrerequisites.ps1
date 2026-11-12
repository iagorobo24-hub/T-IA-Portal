<#
.SYNOPSIS
    Prueba regresiva de solo lectura para el contrato de Openness V20.
.DESCRIPTION
    No inicia TIA, no conecta, no compila PLC. Solo inspecciona un csproj real
    y dos copias temporales deliberadamente incompatibles.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$workspace = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$preflight = Join-Path $workspace '30-tools\scripts\Test-TiaDirectOpennessPrerequisites.ps1'
$projectFile = Join-Path $workspace '30-tools\openness\TiaClaude.DirectOpennessProbe.csproj'
$original = Get-Content -LiteralPath $projectFile -Raw -Encoding UTF8

$ready = & $preflight -ProjectFile $projectFile -TiaMajorVersion 20
if ($ready.status -ne 'READY') {
    throw ('El proyecto real debe estar READY: ' + ($ready.checks | ConvertTo-Json -Depth 3))
}
if ($ready.resolverVersion -notmatch '^1\.') {
    throw ('Se esperaba resolver 1.x para V20, obtenido ' + $ready.resolverVersion)
}
Write-Output 'PASS: V20 + resolver V1 compatible'

$testFiles = New-Object 'System.Collections.Generic.List[string]'
try {
    $badResolver = Join-Path $env:TEMP ('tia-openness-bad-resolver-' + [guid]::NewGuid().ToString('N') + '.csproj')
    $testFiles.Add($badResolver)
    $changed = $original.Replace('Version="1.1.1725480302"', 'Version="2.0.1765367256"')
    if ($changed -eq $original) { throw 'Fixture negativo de resolver no modificado' }
    [IO.File]::WriteAllText($badResolver, $changed, [Text.Encoding]::UTF8)
    $blocked = & $preflight -ProjectFile $badResolver -TiaMajorVersion 20
    if ($blocked.status -ne 'BLOCKED' -or @($blocked.checks | Where-Object { $_.name -eq 'resolver-major' -and $_.status -eq 'FAIL' }).Count -ne 1) {
        throw 'El preflight aceptó incorrectamente resolver 2.x con TIA V20'
    }
    Write-Output 'PASS: incompatibilidad V20 + resolver V2 detectada'

    $badPackage = Join-Path $env:TEMP ('tia-openness-bad-package-' + [guid]::NewGuid().ToString('N') + '.csproj')
    $testFiles.Add($badPackage)
    $changed = $original.Replace('<OpennessPackageVersion>20.0.1744190253</OpennessPackageVersion>', '<OpennessPackageVersion>21.0.1765368043</OpennessPackageVersion>')
    if ($changed -eq $original) { throw 'Fixture negativo de paquete no modificado' }
    [IO.File]::WriteAllText($badPackage, $changed, [Text.Encoding]::UTF8)
    $blocked = & $preflight -ProjectFile $badPackage -TiaMajorVersion 20
    if ($blocked.status -ne 'BLOCKED' -or @($blocked.checks | Where-Object { $_.name -eq 'openness-package-major' -and $_.status -eq 'FAIL' }).Count -ne 1) {
        throw 'El preflight aceptó incorrectamente paquete Openness V21 con TIA V20'
    }
    Write-Output 'PASS: paquete Openness de otra major detectado'
}
finally {
    foreach ($f in $testFiles) { Remove-Item -LiteralPath $f -Force -ErrorAction SilentlyContinue }
}
Write-Output 'PASS: Test-TiaDirectOpennessPrerequisites'
