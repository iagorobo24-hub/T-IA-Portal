# Pruebas negativas para Assert-TiaFixtureManifest y verificación de integridad
$ErrorActionPreference = 'Stop'
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
$temp = Join-Path ([IO.Path]::GetTempPath()) ('tia-verify-neg-' + [guid]::NewGuid().ToString('N'))
$null = New-Item -ItemType Directory -Path $temp -Force
$null = New-Item -ItemType Directory -Path (Join-Path $temp 'source') -Force

$assertions = 0
function Assert-NegTrue([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw "NEGATIVE ASSERT FAILED: $Message" }
    $assertions++; Write-Output "  PASS: $Message"
}

# --- Extraer Assert-TiaFixtureManifest como función ---
$valPath = Join-Path $root '30-tools\scripts\Assert-TiaFixtureManifest.ps1'
$valLines = Get-Content -LiteralPath $valPath
$valScript = 'function Assert-TiaFixtureManifestWrapper { param([string]$FixtureRoot) ' + ($valLines[8..($valLines.Count-1)] -join "`n") + ' }'
$valScript | Set-Content -LiteralPath (Join-Path $temp 'assert-wrapper.ps1')
. (Join-Path $temp 'assert-wrapper.ps1')

# --- Setup base ---
$content = [Text.Encoding]::UTF8.GetBytes('original-project-content-v1')
$rootFull = Join-Path $temp 'fixture'
$null = New-Item -ItemType Directory -Path (Join-Path $rootFull 'project\Target_V20') -Force
$null = New-Item -ItemType Directory -Path (Join-Path $rootFull 'backup\Target_V20') -Force
$projectFile = Join-Path $rootFull 'project\Target_V20\Target_V20.ap20'
$backupFile = Join-Path $rootFull 'backup\Target_V20\Target_V20.ap20'
[IO.File]::WriteAllBytes($projectFile, $content)
[IO.File]::WriteAllBytes($backupFile, $content)

function Get-Fingerprint([string]$Directory) {
    $directoryFull = [IO.Path]::GetFullPath($Directory).TrimEnd([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar)
    $lines = @(Get-ChildItem -LiteralPath $directoryFull -File -Recurse -Force | Sort-Object { $_.FullName.Substring($directoryFull.Length) } | ForEach-Object {
        $relative = $_.FullName.Substring($directoryFull.Length).TrimStart([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar)
        $hash = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        "$relative`t$hash"
    })
    $bytes = [Text.Encoding]::UTF8.GetBytes(($lines -join "`n"))
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-', '').ToLowerInvariant() }
    finally { $sha.Dispose() }
}

$projHash = Get-Fingerprint (Split-Path -Parent $projectFile)
$bakHash = Get-Fingerprint (Split-Path -Parent $backupFile)

# Crear manifiesto válido
$manifestPath = Join-Path $rootFull '.tia-agent-fixture.json'
[ordered]@{
    schemaVersion = 1; disposable = $true;
    projectPath = $projectFile; backupProjectPath = $backupFile;
    sourceProjectPath = Join-Path $temp 'source\Source.ap20';
    projectSnapshotSha256 = $projHash; backupSnapshotSha256 = $bakHash;
    purpose = 'test'
} | ConvertTo-Json | Set-Content -LiteralPath $manifestPath
[IO.File]::WriteAllBytes((Join-Path $temp 'source\Source.ap20'), $content)

# --- Test 1: Manifiesto válido pasa ---
Write-Output "Test 1: Manifiesto válido pasa Assert-TiaFixtureManifest"
Assert-TiaFixtureManifestWrapper -FixtureRoot $rootFull 2>&1 | Out-Null
$assertions++; Write-Output "  PASS: Valid manifest accepted"

# --- Test 2: Alterar proyecto después del manifiesto ---
Write-Output "Test 2: Alteración de proyecto detectada"
[IO.File]::AppendAllText($projectFile, 'tampered', (New-Object Text.UTF8Encoding($false)))
try {
    Assert-TiaFixtureManifestWrapper -FixtureRoot $rootFull 2>&1 | Out-Null
    throw 'Should have failed'
} catch {
    $msg = $_.Exception.Message
    Write-Output "  Exception message: $msg"
    Assert-NegTrue ($msg -match 'snapshot') "Project tampering detected (msg: $msg)"
}

# --- Test 3: Alterar backup ---
Write-Output "Test 3: Alteración de backup detectada"
[IO.File]::WriteAllBytes($projectFile, $content)
$projHash2 = Get-Fingerprint (Split-Path -Parent $projectFile)
[ordered]@{
    schemaVersion = 1; disposable = $true;
    projectPath = $projectFile; backupProjectPath = $backupFile;
    sourceProjectPath = Join-Path $temp 'source\Source.ap20';
    projectSnapshotSha256 = $projHash2; backupSnapshotSha256 = $bakHash;
    purpose = 'test'
} | ConvertTo-Json | Set-Content -LiteralPath $manifestPath
[IO.File]::AppendAllText($backupFile, 'tampered-backup', (New-Object Text.UTF8Encoding($false)))
try {
    Assert-TiaFixtureManifestWrapper -FixtureRoot $rootFull 2>&1 | Out-Null
    throw 'Should have failed'
} catch {
    Assert-NegTrue ($_.Exception.Message -match 'snapshot does not match') 'Backup tampering detected'
}

# --- Test 4: Backup original no se modifica por la verificación ---
Write-Output "Test 4: Backup permanece intacto tras verificación"
[IO.File]::WriteAllBytes($projectFile, $content)
[IO.File]::WriteAllBytes($backupFile, $content)
$bakContentBefore = [IO.File]::ReadAllBytes($backupFile)
$projHash3 = Get-Fingerprint (Split-Path -Parent $projectFile)
$bakHashBefore = Get-Fingerprint (Split-Path -Parent $backupFile)
[ordered]@{
    schemaVersion = 1; disposable = $true;
    projectPath = $projectFile; backupProjectPath = $backupFile;
    sourceProjectPath = Join-Path $temp 'source\Source.ap20';
    projectSnapshotSha256 = $projHash3; backupSnapshotSha256 = $bakHashBefore;
    purpose = 'test'
} | ConvertTo-Json | Set-Content -LiteralPath $manifestPath
Assert-TiaFixtureManifestWrapper -FixtureRoot $rootFull 2>&1 | Out-Null
$bakContentAfter = [IO.File]::ReadAllBytes($backupFile)
if ([Convert]::ToBase64String($bakContentBefore) -ne [Convert]::ToBase64String($bakContentAfter)) {
    throw 'NEGATIVE ASSERT FAILED: Backup content changed by verification'
}
$assertions++; Write-Output "  PASS: Backup content unchanged by verification"

Write-Output ("=== NEGATIVE TESTS (fixture manifest integrity): {0} assertions PASSED ===" -f $assertions)
Write-Output "Tests 5-7 (path containment) are covered by Test-TiaFixtureManifest.ps1 (Invoke-McpToolSequence rejection of malformed isolated fixtures)."