[CmdletBinding()]
param(
    [string]$WorkspaceRoot
)

$ErrorActionPreference = 'Stop'
# El valor por defecto se resuelve en el cuerpo: $PSScriptRoot no esta disponible
# en el bloque param de Windows PowerShell 5.1.
if ([string]::IsNullOrWhiteSpace($WorkspaceRoot)) {
    $WorkspaceRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
}
$WorkspaceRoot = [IO.Path]::GetFullPath($WorkspaceRoot)
$scriptPath = Join-Path $WorkspaceRoot '30-tools\scripts\New-TiaE2EFixture.ps1'
$assertPath = Join-Path $WorkspaceRoot '30-tools\scripts\Assert-TiaFixtureManifest.ps1'
$tempRoot = Join-Path ([IO.Path]::GetTempPath()) ('tia-claude-fixture-test-' + [guid]::NewGuid().ToString('N'))
$source = Join-Path $tempRoot 'source\Demo'
$destination = Join-Path $tempRoot 'fixture'

try {
    if (-not (Test-Path -LiteralPath $scriptPath)) { throw "Expected fixture script does not exist: $scriptPath" }
    if (-not (Test-Path -LiteralPath $assertPath)) { throw "Expected fixture validator does not exist: $assertPath" }

    # Proyecto sintetico: el helper solo copia, hashea y valida; no abre TIA con -SkipMcp.
    New-Item -ItemType Directory -Path (Join-Path $source 'IM') -Force | Out-Null
    [IO.File]::WriteAllBytes((Join-Path $source 'Demo.ap20'), [Text.Encoding]::UTF8.GetBytes('AP20' + [char]0 + 'fixture-payload'))
    [IO.File]::WriteAllText((Join-Path $source 'IM\data.idx'), 'index-bytes')

    & $scriptPath -WorkspaceRoot $WorkspaceRoot -SourceProjectDirectory $source -DestinationDirectory $destination -SkipMcp | Out-Null

    $manifestPath = Join-Path $destination '.tia-agent-fixture.json'
    $baselinePath = Join-Path $destination 'baseline.json'
    $project = Join-Path $destination 'project\Demo\Demo.ap20'
    $backup = Join-Path $destination 'backup\Demo\Demo.ap20'

    if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) { throw 'Fixture manifest is missing.' }
    if (-not (Test-Path -LiteralPath $baselinePath -PathType Leaf)) { throw 'Fixture baseline.json is missing.' }
    if (-not (Test-Path -LiteralPath $project -PathType Leaf)) { throw 'Fixture project copy is missing.' }
    if (-not (Test-Path -LiteralPath $backup -PathType Leaf)) { throw 'Fixture backup copy is missing.' }

    $manifest = Get-Content -Raw -LiteralPath $manifestPath | ConvertFrom-Json
    if ($manifest.disposable -ne $true) { throw 'Fixture manifest must declare disposable=true.' }
    if ([IO.Path]::GetFullPath([string]$manifest.sourceProjectPath) -ne [IO.Path]::GetFullPath((Join-Path $source 'Demo.ap20'))) {
        throw 'Fixture manifest sourceProjectPath does not name the original project.'
    }
    if ([string]::IsNullOrWhiteSpace([string]$manifest.backupSnapshotSha256)) {
        throw 'Fixture manifest lacks the backup snapshot hash.'
    }

    $validated = & $assertPath -FixtureRoot $destination
    if ([IO.Path]::GetFullPath([string]$validated.projectPath) -ne [IO.Path]::GetFullPath($project)) {
        throw 'Fixture validator returned the wrong authorized project path.'
    }

    $data = Get-Content -Raw -LiteralPath $baselinePath | ConvertFrom-Json
    foreach ($property in @('sourceProjectDirectory', 'fixtureDirectory', 'createdAt', 'mcp')) {
        if (-not ($data.PSObject.Properties.Name -contains $property)) { throw "Baseline missing '$property'." }
    }
    if ($data.mcp.skipped -ne $true) { throw 'SkipMcp fixture must record mcp.skipped=true.' }

    Write-Output 'PASS: disposable E2E fixture contract (copy + independent backup + canonical manifest)'
}
finally {
    $resolvedTempRoot = [IO.Path]::GetFullPath($tempRoot)
    $tempPrefix = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd([IO.Path]::DirectorySeparatorChar) + [IO.Path]::DirectorySeparatorChar
    if ($resolvedTempRoot.StartsWith($tempPrefix, [StringComparison]::OrdinalIgnoreCase) -and (Test-Path -LiteralPath $resolvedTempRoot)) {
        Remove-Item -LiteralPath $resolvedTempRoot -Recurse -Force
    }
}
