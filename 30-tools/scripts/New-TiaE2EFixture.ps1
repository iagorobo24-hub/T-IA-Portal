<#
.SYNOPSIS
    Crea una fixture E2E desechable con copia de trabajo, backup independiente y el
    manifiesto canonico .tia-agent-fixture.json.

.DESCRIPTION
    Este helper ya no fabrica el manifiesto por su cuenta ni abre TIA sin aislamiento.
    Delega en New-TiaFixtureManifest.ps1 (unico productor del contrato) y verifica el
    resultado con Assert-TiaFixtureManifest.ps1 antes de devolver nada.

    Layout resultante (el proyecto NO puede quedar en la raiz: el manifiesto vive en la
    raiz y no debe formar parte del fingerprint del proyecto):

        <DestinationDirectory>\
            .tia-agent-fixture.json
            baseline.json
            project\<stem>\<stem>.ap20  (+ archivos auxiliares)
            backup\<stem>\<stem>.ap20   (+ copia identica)

    La fuente debe estar fuera de DestinationDirectory y debe ser un proyecto de
    demostracion o una copia ya desechable; nunca un proyecto de cliente.

.PARAMETER SourceProjectDirectory
    Directorio que contiene exactamente un .ap20. Se copia completo.

.PARAMETER DestinationDirectory
    Raiz nueva de la fixture. Debe no existir.

.PARAMETER SkipMcp
    No arranca la instancia aislada de tia-inspect. Solo copia, manifiesto y validacion.

.EXAMPLE
    .\New-TiaE2EFixture.ps1 -SourceProjectDirectory C:\TIA-Work\DEMO-Cinta01 `
        -DestinationDirectory C:\TIA-Work\e2e-p0-20261106
#>
[CmdletBinding()]
param(
    [string]$WorkspaceRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path,
    [Parameter(Mandatory = $true)]
    [string]$SourceProjectDirectory,
    [Parameter(Mandatory = $true)]
    [string]$DestinationDirectory,
    [switch]$SkipMcp
)

$ErrorActionPreference = 'Stop'
$WorkspaceRoot = [IO.Path]::GetFullPath($WorkspaceRoot)
$SourceProjectDirectory = [IO.Path]::GetFullPath($SourceProjectDirectory).TrimEnd([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar)
$DestinationDirectory = [IO.Path]::GetFullPath($DestinationDirectory).TrimEnd([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar)

if (-not (Test-Path -LiteralPath $SourceProjectDirectory -PathType Container)) {
    throw "Source project directory does not exist: $SourceProjectDirectory"
}
if (Test-Path -LiteralPath $DestinationDirectory) {
    throw "Destination already exists; refusing to overwrite: $DestinationDirectory"
}

$sourceFiles = @(Get-ChildItem -LiteralPath $SourceProjectDirectory -File -Filter '*.ap20')
if ($sourceFiles.Count -eq 0) {
    throw "Source directory does not contain an .ap20 project: $SourceProjectDirectory"
}
if ($sourceFiles.Count -gt 1) {
    throw "Source directory contains more than one .ap20; pass a directory with exactly one project: $SourceProjectDirectory"
}
$sourceProject = $sourceFiles[0].FullName
$projectStem = [IO.Path]::GetFileNameWithoutExtension($sourceProject)
$projectLeaf = [IO.Path]::GetFileName($sourceProject)

$rootPrefix = $DestinationDirectory + [IO.Path]::DirectorySeparatorChar
if ($sourceProject.StartsWith($rootPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'The source project must remain outside the new fixture root.'
}

$projectDirectory = Join-Path $DestinationDirectory ('project\' + $projectStem)
$backupDirectory = Join-Path $DestinationDirectory ('backup\' + $projectStem)
$projectPath = Join-Path $projectDirectory $projectLeaf
$backupPath = Join-Path $backupDirectory $projectLeaf

New-Item -ItemType Directory -Path $projectDirectory -Force | Out-Null
New-Item -ItemType Directory -Path $backupDirectory -Force | Out-Null

# Copia completa e independiente: clon de trabajo y backup identico antes de autorizar.
foreach ($item in Get-ChildItem -LiteralPath $SourceProjectDirectory -Force) {
    Copy-Item -LiteralPath $item.FullName -Destination $projectDirectory -Recurse -Force
    Copy-Item -LiteralPath $item.FullName -Destination $backupDirectory -Recurse -Force
}

$manifestScript = Join-Path $WorkspaceRoot '30-tools\scripts\New-TiaFixtureManifest.ps1'
$assertScript = Join-Path $WorkspaceRoot '30-tools\scripts\Assert-TiaFixtureManifest.ps1'
if (-not (Test-Path -LiteralPath $manifestScript -PathType Leaf)) { throw "Manifest generator is missing: $manifestScript" }
if (-not (Test-Path -LiteralPath $assertScript -PathType Leaf)) { throw "Manifest validator is missing: $assertScript" }

$manifestResult = & $manifestScript `
    -FixtureRoot $DestinationDirectory `
    -ProjectPath $projectPath `
    -BackupProjectPath $backupPath `
    -SourceProjectPath $sourceProject `
    -ConfirmedDisposable
$validated = & $assertScript -FixtureRoot $DestinationDirectory

$mcp = [ordered]@{ skipped = [bool]$SkipMcp; results = @() }
if (-not $SkipMcp) {
    $invoke = Join-Path $WorkspaceRoot '30-tools\scripts\Invoke-TiaMcp.ps1'
    # Solo inventario: la ruta de software depende del proyecto, asi que no se adivina.
    $calls = @(
        @{ name = 'Doctor' },
        @{ name = 'Connect' },
        @{ name = 'OpenProject'; args = @{ path = $projectPath } },
        @{ name = 'GetProjectTree' }
    )
    $results = & $invoke -Calls $calls -TiaMajor 20 -Isolated -FixtureRoot $DestinationDirectory -TimeoutSeconds 300
    $mcp.results = @($results | ForEach-Object {
        [ordered]@{
            tool = $_.Tool
            isError = [bool]$_.IsError
            seconds = $_.Seconds
            text = $_.Text
        }
    })
    $failed = @($results | Where-Object IsError)
    if ($failed.Count -gt 0) { throw "MCP inventory failed on $($failed[0].Tool): $($failed[0].Text)" }
}

$baseline = [ordered]@{
    schemaVersion = 1
    sourceProjectDirectory = $SourceProjectDirectory
    sourceProjectPath = $sourceProject
    fixtureDirectory = $DestinationDirectory
    projectFile = $projectPath
    backupProjectFile = $backupPath
    manifestPath = $validated.manifestPath
    projectSnapshotSha256 = $validated.projectSnapshotSha256
    backupSnapshotSha256 = $validated.backupSnapshotSha256
    createdAt = [DateTimeOffset]::Now.ToString('o')
    mcp = $mcp
}
$baseline | ConvertTo-Json -Depth 15 | Set-Content -LiteralPath (Join-Path $DestinationDirectory 'baseline.json') -Encoding UTF8

Write-Output ([pscustomobject]@{
    FixtureRoot = $DestinationDirectory
    ProjectPath = $projectPath
    BackupProjectPath = $backupPath
    ManifestPath = $validated.manifestPath
    ProjectSnapshotSha256 = $validated.projectSnapshotSha256
})
