<#
.SYNOPSIS
    Pruebas de regresion de la auditoria de whitelist de Openness V20.

.DESCRIPTION
    Las pruebas importan el modulo de produccion TiaOpennessWhitelist.psm1, de
    modo que ejercitan EXACTAMENTE la implementacion que despliegan
    Invoke-TiaOpennessWhitelistAudit.ps1 e Invoke-TiaOpennessAuthorization.ps1.
    No hay copia de la logica en este fichero.

    Cobertura:
      - Conteo de 0, 1 y varios ejecutables
      - Estados VALID, STALE, MISSING y UNKNOWN
      - Invariantes VALID+STALE+MISSING+UNKNOWN=TOTAL y VALID+NO_VALID=TOTAL
      - Ruta, fecha y hash por separado
      - Multiples entradas historicas del mismo nombre
      - Autorizacion en ruta distinta
      - Entrada incompleta
      - Registro inexistente o ilegible
      - Ejecutable inexistente / hash no calculable
      - Fechas UTC de Siemens frente a hora local, precision de milisegundos
      - Hash incorrecto de igual longitud
      - Nombres duplicados con rutas distintas

.NOTES
    Compatible con PowerShell 5.1. Solo lectura: no toca HKLM.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$scriptDir = $PSScriptRoot
$testsPassed = 0
$testsFailed = 0
$failures = @()

$modulePath = Join-Path $scriptDir 'TiaOpennessWhitelist.psm1'
if (-not (Test-Path -LiteralPath $modulePath -PathType Leaf)) {
    Write-Error ('No se encuentra el modulo de produccion: ' + $modulePath)
    exit 2
}
Import-Module -Name $modulePath -Force -ErrorAction Stop

# ============================================================================
# HELPERS DE TEST
# ============================================================================

function New-FakeWhitelist {
    <#
        Construye una whitelist con la MISMA estructura que produce
        Get-TiaOpennessWhitelist, pero sin tocar el registro real.
        Cada entrada indica la fecha ya normalizada a UTC/milisegundos.
    #>
    param(
        [object[]]$Groups,
        [switch]$Unreadable
    )
    if ($Unreadable) {
        return @{
            exists = $false; readable = $false; error = 'registro simulado ilegible'
            groups = @(); groupCount = 0; entryCount = 0
        }
    }
    $normalized = @()
    $total = 0
    foreach ($g in @($Groups)) {
        $entries = @()
        foreach ($e in @($g.Entries)) {
            $entries += @{
                entryName = $e.Name
                properties = @{ Path = $e.Path; DateModified = $e.DateModifiedRaw; FileHash = $e.FileHash }
                path = $e.Path
                dateModifiedRaw = $e.DateModifiedRaw
                dateModifiedUtc = $e.DateModifiedUtc
                fileHash = $e.FileHash
            }
            $total++
        }
        $normalized += @{ exeName = $g.ExeName; registryPath = 'simulado'; entries = $entries; entryCount = $entries.Count }
    }
    return @{
        exists = $true; readable = $true; error = $null
        groups = $normalized; groupCount = $normalized.Count; entryCount = $total
    }
}

function New-Entry {
    param(
        [string]$Name = 'Entry',
        [string]$Path,
        [string]$DateModifiedUtc,
        [string]$DateModifiedRaw = '',
        [string]$FileHash
    )
    if ($DateModifiedRaw -eq '') { $DateModifiedRaw = $DateModifiedUtc }
    return @{ Name = $Name; Path = $Path; DateModifiedUtc = $DateModifiedUtc; DateModifiedRaw = $DateModifiedRaw; FileHash = $FileHash }
}

function New-Group {
    param([string]$ExeName, [object[]]$Entries)
    return @{ ExeName = $ExeName; Entries = $Entries }
}

function New-TestFile {
    param([string]$Name, [string]$Content = 'contenido de prueba')
    $path = Join-Path $scriptDir $Name
    Set-Content -LiteralPath $path -Value $Content
    return $path
}

function Remove-TestFile {
    param([string]$Path)
    Remove-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
}

function Run-Test {
    param([string]$Name, [scriptblock]$TestBlock)
    Write-Host ('  TEST: ' + $Name) -ForegroundColor Gray
    try {
        & $TestBlock
        $script:testsPassed++
        Write-Host ('    PASSED') -ForegroundColor Green
    }
    catch {
        $script:testsFailed++
        $script:failures += ($Name + ' -> ' + $_.Exception.Message)
        Write-Host ('    FAILED: ' + $_.Exception.Message) -ForegroundColor Red
    }
}

function Assert-Equal {
    param($Expected, $Actual, [string]$Message)
    $msgTail = ''
    if ($Message) { $msgTail = ' - ' + $Message }
    if ($Expected -ne $Actual) {
        throw ("Esperado: '" + $Expected + "' pero obtenido: '" + $Actual + "'" + $msgTail)
    }
}

function Assert-True {
    param([bool]$Condition, [string]$Message)
    if (-not $Condition) { throw ('Condicion no satisfecha' + $(if ($Message) { ' - ' + $Message } else { '' })) }
}

function Assert-Status {
    param([object]$Result, [string]$ExpectedStatus, [string]$Message)
    $msgTail = ''
    if ($Message) { $msgTail = ' - ' + $Message }
    if ($Result.authorizationStatus -ne $ExpectedStatus) {
        throw ("Estado esperado: '" + $ExpectedStatus + "' pero obtenido: '" + $Result.authorizationStatus + "'" + $msgTail)
    }
}

function Assert-Invariants {
    param([object]$Summary, [string]$Message)
    $msgTail = ''
    if ($Message) { $msgTail = ' - ' + $Message }
    Assert-True $Summary.invariants.statusSumEqualsTotal ('invariante statusSum==TOTAL' + $msgTail)
    Assert-True $Summary.invariants.validPlusNotValidEqualsTotal ('invariante valid+notValid==TOTAL' + $msgTail)
    Assert-Equal $Summary.totalExecutables ($Summary.validCount + $Summary.staleCount + $Summary.missingCount + $Summary.unknownCount) ('suma de estados' + $msgTail)
    Assert-Equal $Summary.totalExecutables ($Summary.validCount + $Summary.notValidCount) ('valid+notValid' + $msgTail)
}

# ============================================================================
# CASOS DE PRUEBA
# ============================================================================

Write-Host '=== PRUEBAS DE REGRESION: WHITELIST OPENNESS V20 (modulo de produccion) ===' -ForegroundColor Cyan

# --- 1. Cero ejecutables -----------------------------------------------------
Run-Test 'Cero ejecutables, whitelist vacia' {
    $wl = New-FakeWhitelist -Groups @()
    $results = Compare-TiaOpennessAuthorization -Whitelist $wl -Executables @()
    Assert-Equal 0 (Get-TiaCount $results)
    $summary = Get-TiaOpennessStatusSummary -Results $results
    Assert-Equal 0 $summary.totalExecutables
    Assert-Invariants $summary 'cero ejecutables'
}

# --- 2. Un ejecutable sin whitelist -> MISSING ------------------------------
Run-Test 'Un ejecutable, sin whitelist -> MISSING' {
    $file = New-TestFile -Name 't2.exe'
    try {
        $exe = Get-TiaOpennessExecutableIdentity -Path $file -Source 'test' -Relevance 'operativo-mcp'
        $wl = New-FakeWhitelist -Groups @()
        $results = Compare-TiaOpennessAuthorization -Whitelist $wl -Executables @($exe)
        Assert-Equal 1 (Get-TiaCount $results)
        Assert-Status $results[0] 'MISSING'
        $summary = Get-TiaOpennessStatusSummary -Results $results
        Assert-Equal 1 $summary.missingCount
        Assert-Equal 0 $summary.validCount
        Assert-Invariants $summary 'missing'
    }
    finally { Remove-TestFile -Path $file }
}

# --- 3. Autorizacion completamente valida -> VALID --------------------------
Run-Test 'Autorizacion valida completa -> VALID' {
    $file = New-TestFile -Name 't3.exe'
    try {
        $exe = Get-TiaOpennessExecutableIdentity -Path $file -Source 'test' -Relevance 'operativo-mcp'
        $wl = New-FakeWhitelist -Groups @(
            New-Group -ExeName $exe.name -Entries @(
                New-Entry -Path $exe.path -DateModifiedUtc $exe.lastWriteTimeNormalized -FileHash $exe.hashBase64
            )
        )
        $results = Compare-TiaOpennessAuthorization -Whitelist $wl -Executables @($exe)
        Assert-Equal 1 (Get-TiaCount $results)
        Assert-Status $results[0] 'VALID'
        $summary = Get-TiaOpennessStatusSummary -Results $results
        Assert-Equal 1 $summary.validCount
        Assert-Equal 0 $summary.notValidCount
        Assert-Invariants $summary 'valid'
    }
    finally { Remove-TestFile -Path $file }
}

# --- 4. Ruta correcta, hash incorrecto -> STALE -----------------------------
Run-Test 'Ruta correcta, hash incorrecto -> STALE' {
    $file = New-TestFile -Name 't4.exe'
    try {
        $exe = Get-TiaOpennessExecutableIdentity -Path $file
        $wl = New-FakeWhitelist -Groups @(
            New-Group -ExeName $exe.name -Entries @(
                New-Entry -Path $exe.path -DateModifiedUtc $exe.lastWriteTimeNormalized -FileHash 'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA='
            )
        )
        $results = Compare-TiaOpennessAuthorization -Whitelist $wl -Executables @($exe)
        Assert-Status $results[0] 'STALE'
        $summary = Get-TiaOpennessStatusSummary -Results $results
        Assert-Equal 1 $summary.staleCount
        Assert-Equal 0 $summary.missingCount 'STALE no debe contar como MISSING'
        Assert-Invariants $summary 'stale por hash'
    }
    finally { Remove-TestFile -Path $file }
}

# --- 5. Ruta correcta, fecha incorrecta -> STALE ----------------------------
Run-Test 'Ruta correcta, fecha incorrecta -> STALE' {
    $file = New-TestFile -Name 't5.exe'
    try {
        $exe = Get-TiaOpennessExecutableIdentity -Path $file
        $wl = New-FakeWhitelist -Groups @(
            New-Group -ExeName $exe.name -Entries @(
                New-Entry -Path $exe.path -DateModifiedUtc '2020-01-01T00:00:00.0000000Z' -FileHash $exe.hashBase64
            )
        )
        $results = Compare-TiaOpennessAuthorization -Whitelist $wl -Executables @($exe)
        Assert-Status $results[0] 'STALE'
        $summary = Get-TiaOpennessStatusSummary -Results $results
        Assert-Equal 1 $summary.staleCount
        Assert-Equal 0 $summary.missingCount
        Assert-Invariants $summary 'stale por fecha'
    }
    finally { Remove-TestFile -Path $file }
}

# --- 6. Multiples entradas historicas, una valida -> VALID -------------------
Run-Test 'Multiples entradas historicas, una valida -> VALID' {
    $file = New-TestFile -Name 't6.exe'
    try {
        $exe = Get-TiaOpennessExecutableIdentity -Path $file
        $wl = New-FakeWhitelist -Groups @(
            New-Group -ExeName $exe.name -Entries @(
                New-Entry -Name 'Entry' -Path 'C:\old\app.exe' -DateModifiedUtc '2020-01-01T00:00:00.0000000Z' -FileHash 'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA='
                New-Entry -Name 'Entry (1)' -Path $exe.path -DateModifiedUtc $exe.lastWriteTimeNormalized -FileHash $exe.hashBase64
                New-Entry -Name 'Entry (2)' -Path 'C:\otro\app.exe' -DateModifiedUtc '2026-01-01T00:00:00.0000000Z' -FileHash 'BBBBBBBBBBBBBBBBBBBBBB=='
            )
        )
        $results = Compare-TiaOpennessAuthorization -Whitelist $wl -Executables @($exe)
        Assert-Status $results[0] 'VALID' 'una entrada valida entre multiples debe ganar'
        $summary = Get-TiaOpennessStatusSummary -Results $results
        Assert-Equal 1 $summary.validCount
        Assert-Invariants $summary 'multiples historicas'
    }
    finally { Remove-TestFile -Path $file }
}

# --- 7. Autorizacion en ruta distinta -> STALE (no MISSING) -----------------
Run-Test 'Autorizacion en ruta distinta -> STALE (no MISSING)' {
    $file = New-TestFile -Name 't7.exe'
    try {
        $exe = Get-TiaOpennessExecutableIdentity -Path $file
        $wl = New-FakeWhitelist -Groups @(
            New-Group -ExeName $exe.name -Entries @(
                New-Entry -Path 'C:\otra-ruta\app.exe' -DateModifiedUtc $exe.lastWriteTimeNormalized -FileHash $exe.hashBase64
            )
        )
        $results = Compare-TiaOpennessAuthorization -Whitelist $wl -Executables @($exe)
        Assert-Status $results[0] 'STALE'
        $summary = Get-TiaOpennessStatusSummary -Results $results
        Assert-Equal 1 $summary.staleCount
        Assert-Equal 0 $summary.missingCount 'debe ser STALE porque existe autorizacion historica'
        Assert-Invariants $summary 'ruta distinta'
    }
    finally { Remove-TestFile -Path $file }
}

# --- 8. Entrada incompleta (sin hash) -> STALE ------------------------------
Run-Test 'Entrada incompleta sin hash -> STALE' {
    $file = New-TestFile -Name 't8.exe'
    try {
        $exe = Get-TiaOpennessExecutableIdentity -Path $file
        $wl = New-FakeWhitelist -Groups @(
            New-Group -ExeName $exe.name -Entries @(
                New-Entry -Path $exe.path -DateModifiedUtc $exe.lastWriteTimeNormalized -FileHash ''
            )
        )
        $results = Compare-TiaOpennessAuthorization -Whitelist $wl -Executables @($exe)
        Assert-Status $results[0] 'STALE' 'hash vacio nunca puede ser VALID'
        $summary = Get-TiaOpennessStatusSummary -Results $results
        Assert-Equal 1 $summary.staleCount
        Assert-Invariants $summary 'entrada incompleta'
    }
    finally { Remove-TestFile -Path $file }
}

# --- 9. Registro inexistente / ilegible -> UNKNOWN --------------------------
Run-Test 'Registro ilegible -> UNKNOWN' {
    $file = New-TestFile -Name 't9.exe'
    try {
        $exe = Get-TiaOpennessExecutableIdentity -Path $file
        $wl = New-FakeWhitelist -Groups @() -Unreadable
        $results = Compare-TiaOpennessAuthorization -Whitelist $wl -Executables @($exe)
        Assert-Status $results[0] 'UNKNOWN' 'sin lectura de registro no se puede afirmar ausencia'
        $summary = Get-TiaOpennessStatusSummary -Results $results
        Assert-Equal 1 $summary.unknownCount
        Assert-Equal 0 $summary.missingCount 'no afirmar MISSING si el registro no se leyo'
        Assert-Invariants $summary 'registro ilegible'
    }
    finally { Remove-TestFile -Path $file }
}

# --- 10. Registro inexistente pasado como $null -> UNKNOWN ------------------
Run-Test 'Whitelist null -> UNKNOWN' {
    $file = New-TestFile -Name 't10.exe'
    try {
        $exe = Get-TiaOpennessExecutableIdentity -Path $file
        $results = Compare-TiaOpennessAuthorization -Whitelist $null -Executables @($exe)
        Assert-Status $results[0] 'UNKNOWN'
        $summary = Get-TiaOpennessStatusSummary -Results $results
        Assert-Equal 1 $summary.unknownCount
        Assert-Invariants $summary 'whitelist null'
    }
    finally { Remove-TestFile -Path $file }
}

# --- 11. Ejecutable inexistente -> UNKNOWN ----------------------------------
Run-Test 'Ejecutable inexistente -> UNKNOWN' {
    $missing = Join-Path $scriptDir 'no-existe-este-ejecutable.exe'
    Remove-TestFile -Path $missing
    $exe = Get-TiaOpennessExecutableIdentity -Path $missing -Source 'test' -Relevance 'operativo-mcp'
    Assert-True (-not $exe.exists) 'el archivo no debe existir'
    Assert-True (-not $exe.hashReadable) 'el hash no debe ser calculable'
    $wl = New-FakeWhitelist -Groups @(
        New-Group -ExeName $exe.name -Entries @(
            New-Entry -Path $missing -DateModifiedUtc '2026-01-01T00:00:00.0000000Z' -FileHash 'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA='
        )
    )
    $results = Compare-TiaOpennessAuthorization -Whitelist $wl -Executables @($exe)
    Assert-Status $results[0] 'UNKNOWN' 'sin hash no se puede afirmar VALID ni STALE'
    $summary = Get-TiaOpennessStatusSummary -Results $results
    Assert-Equal 1 $summary.unknownCount
    Assert-Invariants $summary 'ejecutable inexistente'
}

# --- 12. Fechas: Siemens guarda UTC, no hora local --------------------------
Run-Test 'Fecha Siemens en UTC frente a hora local del archivo -> VALID' {
    $file = New-TestFile -Name 't12.exe'
    try {
        $exe = Get-TiaOpennessExecutableIdentity -Path $file
        # El registro de Siemens guarda el instante en UTC. La hora local del
        # archivo puede diferir en +1 o +2 horas segun la zona y el momento.
        $localOffset = [System.TimeZoneInfo]::Local.GetUtcOffset([datetime]::Parse($exe.lastWriteTimeUtc))
        $whitelistUtc = ([datetime]::Parse($exe.lastWriteTimeUtc)).ToString('o')
        $wl = New-FakeWhitelist -Groups @(
            New-Group -ExeName $exe.name -Entries @(
                New-Entry -Path $exe.path -DateModifiedUtc $whitelistUtc -FileHash $exe.hashBase64
            )
        )
        $results = Compare-TiaOpennessAuthorization -Whitelist $wl -Executables @($exe)
        Assert-Status $results[0] 'VALID' ('debe comparar en UTC, offset local=' + $localOffset)
        $summary = Get-TiaOpennessStatusSummary -Results $results
        Assert-Equal 1 $summary.validCount
        Assert-Invariants $summary 'fecha UTC'
    }
    finally { Remove-TestFile -Path $file }
}

# --- 13. Normalizacion de fechas: UTC, no desplazamiento local --------------
Run-Test 'ConvertTo-UtcMillisecond interpreta el valor del registro como UTC' {
    $fromRegistry = ConvertTo-UtcMillisecond -DateValue '2026/09/28 09:58:32.315'
    Assert-Equal '2026-09-28T09:58:32.3150000Z' $fromRegistry 'el registro de Siemens es UTC y no debe desplazarse'
    $fromFileUtc = ConvertTo-UtcMillisecond -DateValue ([datetime]::Parse('2026-09-28T09:58:32.3156110Z').ToUniversalTime())
    Assert-Equal '2026-09-28T09:58:32.3150000Z' $fromFileUtc 'debe truncar a milisegundos'
    Assert-Equal $fromRegistry $fromFileUtc 'registro y archivo deben normalizar al mismo valor'
}

# --- 14. Hash incorrecto de igual longitud -> STALE -------------------------
Run-Test 'Hash incorrecto de igual longitud -> STALE' {
    $file = New-TestFile -Name 't14.exe'
    try {
        $exe = Get-TiaOpennessExecutableIdentity -Path $file
        # SHA-256 = 32 bytes -> 44 caracteres en Base64 (43 + relleno '=')
        $wrong = 'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA='
        Assert-Equal 44 $exe.hashBase64.Length 'longitud del hash real'
        Assert-Equal 44 $wrong.Length 'longitud del hash incorrecto'
        $wl = New-FakeWhitelist -Groups @(
            New-Group -ExeName $exe.name -Entries @(
                New-Entry -Path $exe.path -DateModifiedUtc $exe.lastWriteTimeNormalized -FileHash $wrong
            )
        )
        $results = Compare-TiaOpennessAuthorization -Whitelist $wl -Executables @($exe)
        Assert-Status $results[0] 'STALE'
        $summary = Get-TiaOpennessStatusSummary -Results $results
        Assert-Equal 1 $summary.staleCount
        Assert-Invariants $summary 'hash igual longitud'
    }
    finally { Remove-TestFile -Path $file }
}

# --- 15. Nombres duplicados con rutas distintas -----------------------------
Run-Test 'Nombres duplicados con rutas distintas' {
    $dirA = Join-Path $scriptDir 'tmp-dup-a'
    $dirB = Join-Path $scriptDir 'tmp-dup-b'
    $null = New-Item -ItemType Directory -Force -Path $dirA
    $null = New-Item -ItemType Directory -Force -Path $dirB
    $fileA = Join-Path $dirA 'TiaMcpServer.exe'
    $fileB = Join-Path $dirB 'TiaMcpServer.exe'
    try {
        Set-Content -LiteralPath $fileA -Value 'contenido A'
        Set-Content -LiteralPath $fileB -Value 'contenido B'
        $exeA = Get-TiaOpennessExecutableIdentity -Path $fileA
        $exeB = Get-TiaOpennessExecutableIdentity -Path $fileB
        Assert-Equal 'TiaMcpServer.exe' $exeA.name 'mismo nombre'
        Assert-Equal 'TiaMcpServer.exe' $exeB.name 'mismo nombre'
        Assert-True ($exeA.path -ne $exeB.path) 'rutas distintas'

        $wl = New-FakeWhitelist -Groups @(
            New-Group -ExeName 'TiaMcpServer.exe' -Entries @(
                New-Entry -Path $exeA.path -DateModifiedUtc $exeA.lastWriteTimeNormalized -FileHash $exeA.hashBase64
            )
        )
        $results = Compare-TiaOpennessAuthorization -Whitelist $wl -Executables @($exeA, $exeB)
        Assert-Equal 2 (Get-TiaCount $results)
        $summary = Get-TiaOpennessStatusSummary -Results $results
        Assert-Equal 1 $summary.validCount 'solo la ruta registrada es VALID'
        Assert-Equal 1 $summary.staleCount 'la otra ruta del mismo nombre es STALE'
        Assert-Invariants $summary 'nombres duplicados'
    }
    finally {
        Remove-Item -LiteralPath $dirA -Recurse -Force -ErrorAction SilentlyContinue
        Remove-Item -LiteralPath $dirB -Recurse -Force -ErrorAction SilentlyContinue
    }
}

# --- 16. Varios ejecutables, conteo correcto --------------------------------
Run-Test 'Varios ejecutables, conteo correcto' {
    $file1 = New-TestFile -Name 't16a.exe'
    $file2 = New-TestFile -Name 't16b.exe'
    try {
        $exe1 = Get-TiaOpennessExecutableIdentity -Path $file1
        $exe2 = Get-TiaOpennessExecutableIdentity -Path $file2
        $wl = New-FakeWhitelist -Groups @(
            New-Group -ExeName $exe1.name -Entries @(
                New-Entry -Path $exe1.path -DateModifiedUtc $exe1.lastWriteTimeNormalized -FileHash $exe1.hashBase64
            )
        )
        $results = Compare-TiaOpennessAuthorization -Whitelist $wl -Executables @($exe1, $exe2)
        Assert-Equal 2 (Get-TiaCount $results)
        $summary = Get-TiaOpennessStatusSummary -Results $results
        Assert-Equal 2 $summary.totalExecutables
        Assert-Equal 1 $summary.validCount
        Assert-Equal 1 $summary.missingCount
        Assert-Invariants $summary 'varios ejecutables'
    }
    finally { Remove-TestFile -Path $file1; Remove-TestFile -Path $file2 }
}

# --- 17. Combinacion real de estados e invariantes --------------------------
Run-Test 'Combinacion real de estados: VALID + STALE + MISSING + UNKNOWN' {
    $validFile = New-TestFile -Name 't17-valid.exe' -Content 'v'
    $staleFile = New-TestFile -Name 't17-stale.exe' -Content 's'
    $missingFile = New-TestFile -Name 't17-missing.exe' -Content 'm'
    $unknownFile = Join-Path $scriptDir 't17-unknown-inexistente.exe'
    Remove-TestFile -Path $unknownFile
    try {
        $exeValid = Get-TiaOpennessExecutableIdentity -Path $validFile
        $exeStale = Get-TiaOpennessExecutableIdentity -Path $staleFile
        $exeMissing = Get-TiaOpennessExecutableIdentity -Path $missingFile
        $exeUnknown = Get-TiaOpennessExecutableIdentity -Path $unknownFile

        $wl = New-FakeWhitelist -Groups @(
            New-Group -ExeName $exeValid.name -Entries @(
                New-Entry -Path $exeValid.path -DateModifiedUtc $exeValid.lastWriteTimeNormalized -FileHash $exeValid.hashBase64
            )
            New-Group -ExeName $exeStale.name -Entries @(
                New-Entry -Path 'C:\ruta-registrada-para-otro.exe' -DateModifiedUtc '2020-01-01T00:00:00.0000000Z' -FileHash 'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA='
            )
        )

        $results = Compare-TiaOpennessAuthorization -Whitelist $wl -Executables @($exeValid, $exeStale, $exeMissing, $exeUnknown)
        Assert-Equal 4 (Get-TiaCount $results)

        $summary = Get-TiaOpennessStatusSummary -Results $results
        Assert-Equal 4 $summary.totalExecutables
        Assert-Equal 1 $summary.validCount
        Assert-Equal 1 $summary.staleCount
        Assert-Equal 1 $summary.missingCount
        Assert-Equal 1 $summary.unknownCount
        Assert-Invariants $summary 'combinacion real de estados'

        # Ningun estado puede contarse dos veces
        Assert-True ($summary.validCount -ne $summary.totalExecutables) 'validCount no debe duplicarse'
        Assert-True ($summary.staleCount -ne $summary.totalExecutables) 'staleCount no debe duplicarse'
        Assert-True ($summary.missingCount -ne $summary.totalExecutables) 'missingCount no debe duplicarse'
        Assert-True ($summary.unknownCount -ne $summary.totalExecutables) 'unknownCount no debe duplicarse'
    }
    finally {
        Remove-TestFile -Path $validFile
        Remove-TestFile -Path $staleFile
        Remove-TestFile -Path $missingFile
    }
}

# --- 18. Los contadores no se solapan ---------------------------------------
Run-Test 'Los contadores por estado no se solapan' {
    $f1 = New-TestFile -Name 't18a.exe'
    $f2 = New-TestFile -Name 't18b.exe'
    $f3 = New-TestFile -Name 't18c.exe'
    try {
        $e1 = Get-TiaOpennessExecutableIdentity -Path $f1
        $e2 = Get-TiaOpennessExecutableIdentity -Path $f2
        $e3 = Get-TiaOpennessExecutableIdentity -Path $f3
        $wl = New-FakeWhitelist -Groups @(
            New-Group -ExeName $e1.name -Entries @(
                New-Entry -Path $e1.path -DateModifiedUtc $e1.lastWriteTimeNormalized -FileHash $e1.hashBase64
            )
            New-Group -ExeName $e2.name -Entries @(
                New-Entry -Path $e2.path -DateModifiedUtc '2020-01-01T00:00:00.0000000Z' -FileHash 'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA='
            )
        )
        $results = Compare-TiaOpennessAuthorization -Whitelist $wl -Executables @($e1, $e2, $e3)
        $summary = Get-TiaOpennessStatusSummary -Results $results

        # Recuento manual e independiente a partir de los resultados
        $manualValid = 0; $manualStale = 0; $manualMissing = 0; $manualUnknown = 0
        foreach ($r in $results) {
            if ($r.authorizationStatus -eq 'VALID') { $manualValid++ }
            elseif ($r.authorizationStatus -eq 'STALE') { $manualStale++ }
            elseif ($r.authorizationStatus -eq 'MISSING') { $manualMissing++ }
            else { $manualUnknown++ }
        }
        Assert-Equal $manualValid $summary.validCount 'validCount'
        Assert-Equal $manualStale $summary.staleCount 'staleCount'
        Assert-Equal $manualMissing $summary.missingCount 'missingCount'
        Assert-Equal $manualUnknown $summary.unknownCount 'unknownCount'
        Assert-Invariants $summary 'contadores sin solape'
    }
    finally {
        Remove-TestFile -Path $f1
        Remove-TestFile -Path $f2
        Remove-TestFile -Path $f3
    }
}

# --- 19. Hash de la whitelist con formato invalido -> STALE -----------------
Run-Test 'FileHash con formato no Base64 -> STALE (nunca VALID)' {
    $file = New-TestFile -Name 't19.exe'
    try {
        $exe = Get-TiaOpennessExecutableIdentity -Path $file
        $wl = New-FakeWhitelist -Groups @(
            New-Group -ExeName $exe.name -Entries @(
                New-Entry -Path $exe.path -DateModifiedUtc $exe.lastWriteTimeNormalized -FileHash 'NO_ES_BASE64_VALIDO'
            )
        )
        $results = Compare-TiaOpennessAuthorization -Whitelist $wl -Executables @($exe)
        Assert-Status $results[0] 'STALE'
        $summary = Get-TiaOpennessStatusSummary -Results $results
        Assert-Equal 0 $summary.validCount
        Assert-Equal 1 $summary.staleCount
        Assert-Invariants $summary 'hash invalido'
    }
    finally { Remove-TestFile -Path $file }
}

# --- 20. Descubrimiento de clientes Openness --------------------------------
Run-Test 'Find-TiaOpennessClientExecutable distingue sonda de cliente operativo' {
    $root = Join-Path $scriptDir 'tmp-descubrimiento'
    $null = New-Item -ItemType Directory -Force -Path (Join-Path $root '30-tools\mcp\tia-inspect\bin\v20')
    $null = New-Item -ItemType Directory -Force -Path (Join-Path $root '30-tools\openness\bin\Release\net48')
    try {
        Set-Content -LiteralPath (Join-Path $root '30-tools\mcp\tia-inspect\bin\v20\TiaMcpServer.exe') -Value 'x'
        Set-Content -LiteralPath (Join-Path $root '30-tools\openness\bin\Release\net48\TiaClaude.DirectOpennessProbe.exe') -Value 'y'
        $found = Find-TiaOpennessClientExecutable -SearchRoot @($root)
        Assert-Equal 2 (Get-TiaCount $found)
        $relevances = @($found | ForEach-Object { $_.relevance })
        Assert-True ($relevances -contains 'operativo-mcp') 'debe detectar el servidor MCP como operativo'
        Assert-True ($relevances -contains 'sonda-diagnostico') 'debe clasificar la sonda aparte'
    }
    finally {
        Remove-Item -LiteralPath $root -Recurse -Force -ErrorAction SilentlyContinue
    }
}

# ============================================================================
# RESUMEN
# ============================================================================

Write-Host ''
Write-Host ('=== RESUMEN: ' + $script:testsPassed + ' aprobadas, ' + $script:testsFailed + ' fallidas ===') -ForegroundColor Cyan
if ($script:testsFailed -gt 0) {
    Write-Host ''
    Write-Host 'FALLOS DETALLADOS:' -ForegroundColor Red
    foreach ($f in $script:failures) { Write-Host ('  - ' + $f) -ForegroundColor Red }
    exit 1
}
exit 0
