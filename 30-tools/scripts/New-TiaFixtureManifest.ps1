[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$FixtureRoot,
    [Parameter(Mandatory = $true)]
    [string]$ProjectPath,
    [Parameter(Mandatory = $true)]
    [string]$BackupProjectPath,
    [Parameter(Mandatory = $true)]
    [string]$SourceProjectPath,
    [Parameter(Mandatory = $true)]
    [switch]$ConfirmedDisposable
)

$ErrorActionPreference = 'Stop'
if (-not $ConfirmedDisposable) { throw 'Pass -ConfirmedDisposable only for a throwaway copy, never for a client or production project.' }

$rootFull = [IO.Path]::GetFullPath($FixtureRoot).TrimEnd([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar)
$projectFull = [IO.Path]::GetFullPath($ProjectPath)
$backupFull = [IO.Path]::GetFullPath($BackupProjectPath)
$sourceFull = [IO.Path]::GetFullPath($SourceProjectPath)
if (-not (Test-Path -LiteralPath $rootFull -PathType Container)) { throw "Fixture root does not exist: $rootFull" }
if (-not (Test-Path -LiteralPath $projectFull -PathType Leaf)) { throw "Fixture project file does not exist: $projectFull" }
if ([IO.Path]::GetExtension($projectFull) -ine '.ap20') { throw 'Only a V20 .ap20 fixture is accepted by this manifest generator.' }
if (-not (Test-Path -LiteralPath $backupFull -PathType Leaf)) { throw "Backup project file does not exist: $backupFull" }
if (-not (Test-Path -LiteralPath $sourceFull -PathType Leaf)) { throw "Source project file does not exist: $sourceFull" }

$rootPrefix = $rootFull + [IO.Path]::DirectorySeparatorChar
if (-not $projectFull.StartsWith($rootPrefix, [StringComparison]::OrdinalIgnoreCase)) { throw 'The project path must be below FixtureRoot.' }
if (-not $backupFull.StartsWith($rootPrefix, [StringComparison]::OrdinalIgnoreCase)) { throw 'The backup project path must be below FixtureRoot.' }
if ($sourceFull.StartsWith($rootPrefix, [StringComparison]::OrdinalIgnoreCase)) { throw 'The source project must remain outside FixtureRoot.' }
if ($projectFull -eq $backupFull -or $projectFull -eq $sourceFull) { throw 'Fixture, backup, and source project paths must be distinct.' }

function Get-FileSha256([string]$Path) {
    # Get-FileHash está disponible en este host, pero se usa .NET SHA256 directamente
    # por dos razones: (1) determinismo total entre PowerShell 5.1 (NLS) y PowerShell 7
    # (ICU) en clasificación ordinal de nombres de archivo, y (2) evitar dependencia del
    # cmdlet en contextos de subproceso donde su resolución puede fallar. Mismo algoritmo
    # SHA256, mismo valor hexadecimal.
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $stream = [System.IO.File]::OpenRead($Path)
        $bytes = $sha.ComputeHash($stream)
        $stream.Close()
    } finally {
        $sha.Dispose()
    }
    return [BitConverter]::ToString($bytes).Replace("-", "").ToLowerInvariant()
}

function Get-DirectoryFingerprint([string]$Directory) {
    $directoryFull = [IO.Path]::GetFullPath($Directory).TrimEnd([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar)
    # Orden ordinal, nunca cultural: .NET Framework (NLS) y PowerShell 7 (ICU) clasifican
    # distinto nombres como '_4d.cfs' o 'B.txt', y el manifiesto debe validar igual en ambos.
    $entries = @(Get-ChildItem -LiteralPath $directoryFull -File -Recurse -Force | ForEach-Object {
        $relative = $_.FullName.Substring($directoryFull.Length).TrimStart([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar)
        $hash = Get-FileSha256 $_.FullName
        "$relative`t$hash"
    })
    $sorted = [string[]]$entries
    [Array]::Sort($sorted, [StringComparer]::Ordinal)
    $bytes = [Text.Encoding]::UTF8.GetBytes(($sorted -join "`n"))
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-', '').ToLowerInvariant() }
    finally { $sha.Dispose() }
}

$projectDirectory = Split-Path -Parent $projectFull
$backupDirectory = Split-Path -Parent $backupFull
$projectFingerprint = Get-DirectoryFingerprint $projectDirectory
$backupFingerprint = Get-DirectoryFingerprint $backupDirectory
if ($projectFingerprint -ne $backupFingerprint) { throw 'The fixture clone and pre-write backup do not match; refusing to authorize the project.' }

$manifestPath = Join-Path $rootFull '.tia-agent-fixture.json'
if (Test-Path -LiteralPath $manifestPath) { throw "Fixture manifest already exists: $manifestPath" }
$manifest = [ordered]@{
    schemaVersion = 1
    disposable = $true
    createdAtUtc = [DateTimeOffset]::UtcNow.ToString('o')
    projectPath = $projectFull
    backupProjectPath = $backupFull
    sourceProjectPath = $sourceFull
    projectSnapshotSha256 = $projectFingerprint
    backupSnapshotSha256 = $backupFingerprint
    purpose = 'T-IA-Portal disposable Openness acceptance fixture'
}
$json = $manifest | ConvertTo-Json -Depth 5
[IO.File]::WriteAllText($manifestPath, $json, [Text.UTF8Encoding]::new($false))
Write-Output ([pscustomobject]@{ ManifestPath = $manifestPath; ProjectPath = $projectFull; ProjectSnapshotSha256 = $projectFingerprint })
