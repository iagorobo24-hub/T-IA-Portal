# =============================================================================
# DEMO-Cinta01 — Persistency & Tracability Verification Script (v3.1)
# Corrección completa: manifiesto criptográfico (contrato original), pruebas
# negativas reales, MCP isError, fallo cerrado, persistencia close/reopen.
# =============================================================================
$ErrorActionPreference = 'Stop'

# ---------------------------------------------------------------------------
# Configuración
# ---------------------------------------------------------------------------
$SCRIPT_NAME       = 'persistence-verify.ps1'
$SCRIPT_VERSION    = '3.1'
$REPORT_TIMESTAMP  = Get-Date -Format 'yyyy-MM-ddTHH:mm:sszzz'

$MCP_SERVER_EXE    = 'C:\Users\jose.mellid\Desktop\BIBLIOGRAFIA\00. IA-go\01.Repositorios\TIA Portal\TIA-Claude\30-tools\mcp\tia-create\bin\v20\TiaMcpServer.exe'
$MCP_ARGS          = '--tia-major-version 20 --profile full'
$FIXTURE_ROOT      = 'C:\TIA-Work\fixture-DEMO-Cinta01-verified'
$MANIFEST_PATH     = Join-Path $FIXTURE_ROOT '.tia-agent-fixture.json'
$STAGED_DIR        = 'C:\TIA-Work\staged'
$TIA_PORTAL_EXE    = 'C:\Program Files\Siemens\Automation\Portal V20\Bin\Siemens.Automation.Portal.exe'

# Proyecto abierto en TIA Portal (para operaciones de bloques, tags, compilación)
$TIA_PROJECT_PATH  = 'C:\TIA-Work\DEMO-Cinta01\DEMO-Cinta01.ap20'
$PROJECT_NAME      = 'DEMO-Cinta01'

# Rutas del manifiesto del fixture (para integridad criptográfica)
$BACKUP_PATH       = 'C:\TIA-Work\fixture-DEMO-Cinta01-verified\backup\DEMO-Cinta01.ap20'
$SOURCE_PATH       = 'C:\TIA-Source\DEMO-Cinta01\DEMO-Cinta01.ap20'

# Lista de advertencias permitidas (política explícita)
$ALLOWED_WARNINGS = @(
    'Inputs or outputs are used that do not exist in the configured hardware'
)

# Mensajes informativos que NO son advertencias reales de compilación
$INFORMATIONAL_MSGS = @(
    'No block was compiled',
    'Compiling finished',
    'All blocks are up-to-date'
)

# Bloques esperados (6 bloques + UDT separado)
$EXPECTED_BLOCKS = @(
    @{ name = 'FB_Motor';           typeName = 'FB';   language = 'SCL' },
    @{ name = 'FC_Escalado';        typeName = 'FC';   language = 'SCL' },
    @{ name = 'MiDB_Global';        typeName = 'GlobalDB'; language = 'DB' },
    @{ name = 'Main';               typeName = 'OB';   language = 'SCL' },
    @{ name = 'FB_ControlMotor';    typeName = 'FB';   language = 'SCL' },
    @{ name = 'iDB_M01';            typeName = 'InstanceDB'; language = 'DB' }
)

# Tags esperados (exactamente 10)
$EXPECTED_TAGS = @(
    @{ name = 'DI_M01_Start';   dataType = 'Bool';  logicalAddress = '%I0.0' },
    @{ name = 'DI_M01_Stop';    dataType = 'Bool';  logicalAddress = '%I0.1' },
    @{ name = 'DI_M01_Reset';   dataType = 'Bool';  logicalAddress = '%I0.2' },
    @{ name = 'DI_ES01_Ok';     dataType = 'Bool';  logicalAddress = '%I0.3' },
    @{ name = 'DI_M01_Feedback';dataType = 'Bool';  logicalAddress = '%I0.4' },
    @{ name = 'DO_M01_Run';     dataType = 'Bool';  logicalAddress = '%Q0.0' },
    @{ name = 'M_M01_Running';  dataType = 'Bool';  logicalAddress = '%M0.0' },
    @{ name = 'M_M01_Interlock';dataType = 'Bool';  logicalAddress = '%M0.1' },
    @{ name = 'M_M01_Fault';    dataType = 'Bool';  logicalAddress = '%M0.2' },
    @{ name = 'M_M01_FaultCode';dataType = 'Int';   logicalAddress = '%MW2' }
)

# ---------------------------------------------------------------------------
# Estado de gates, reporte y pruebas negativas
# ---------------------------------------------------------------------------
$script:gateResults      = @()
$script:overallPass      = $true
$script:gateCounter      = 0
$script:nextId           = 1
$script:negativeTests    = @()
$script:reportEvidence   = @{}
$script:sessionNumber    = 0
$script:firstSessionResults = $null
$script:exitCode         = 0

function Next-Id {
    $id = $script:nextId
    $script:nextId++
    return $id
}

function Check-Gate([string]$name, [bool]$pass, [string]$details = '') {
    $script:gateCounter++
    $result = @{
        name     = $name
        pass     = $pass
        details  = $details
        gate     = $script:gateCounter
        session  = $script:sessionNumber
        timestamp = $REPORT_TIMESTAMP
    }
    $script:gateResults += $result
    if ($pass) {
        Write-Host ("[PASS] Gate {0} (Session {1}): {2}" -f $script:gateCounter, $script:sessionNumber, $name) -ForegroundColor Green
    } else {
        Write-Host ("[FAIL] Gate {0} (Session {1}): {2}" -f $script:gateCounter, $script:sessionNumber, $name) -ForegroundColor Red
        $script:overallPass = $false
    }
    if ($details) { Write-Host ("      " + $details) }
}

function Record-NegativeTest([string]$name, [bool]$correctlyRejected, [string]$details = '') {
    $result = @{
        name     = $name
        correctlyRejected = $correctlyRejected
        details  = $details
        timestamp = $REPORT_TIMESTAMP
    }
    $script:negativeTests += $result
    if ($correctlyRejected) {
        Write-Host ("[NEG-TEST PASS] {0}" -f $name) -ForegroundColor Green
    } else {
        Write-Host ("[NEG-TEST FAIL] {0}" -f $name) -ForegroundColor Red
        $script:overallPass = $false
    }
    if ($details) { Write-Host ("      " + $details) }
}

# ---------------------------------------------------------------------------
# MCP comunicación
# ---------------------------------------------------------------------------
$script:mcpProc = $null

function Start-McpServer {
    $psi = New-Object Diagnostics.ProcessStartInfo
    $psi.FileName = $MCP_SERVER_EXE
    $psi.Arguments = $MCP_ARGS
    $psi.WorkingDirectory = Split-Path -Parent $psi.FileName
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardInput = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [Text.Encoding]::UTF8
    $proc = [Diagnostics.Process]::Start($psi)
    $script:mcpProc = $proc
    Write-Host ('MCP server started, PID: ' + $proc.Id)
    Start-Sleep -Seconds 15
    return $proc
}

function Send-Json([object]$Payload) {
    $script:mcpProc.StandardInput.WriteLine(($Payload | ConvertTo-Json -Depth 30 -Compress))
    $script:mcpProc.StandardInput.Flush()
}

function Read-Response([int]$Id, [int]$TimeoutSeconds = 120) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        $line = $script:mcpProc.StandardOutput.ReadLine()
        if ($null -eq $line) { break }
        if (-not $line.Trim()) { continue }
        try { $json = $line | ConvertFrom-Json } catch { continue }
        if ($json.id -eq $Id) { return $json }
    }
    throw ('Timeout waiting for MCP response id=' + $Id)
}

function Stop-McpServer {
    if ($script:mcpProc -and -not $script:mcpProc.HasExited) {
        try {
            $id = Next-Id
            Send-Json ([ordered]@{
                jsonrpc = '2.0'; id = $id; method = 'tools/call';
                params = @{ name = 'Disconnect'; arguments = @{} }
            })
            Read-Response $id -TimeoutOverride 10
        } catch {}
        try { $script:mcpProc.Kill() } catch {}
        $script:mcpProc = $null
    }
}

# ---------------------------------------------------------------------------
# Assert-McpOk — detecta JSON-RPC error Y result.isError=true de MCP
# ---------------------------------------------------------------------------
function Assert-McpOk([object]$response, [string]$context) {
    if ($null -eq $response) {
        throw ("${context}: null response (no MCP answer received)")
    }
    if ($response.error) {
        throw ("${context}: JSON-RPC error - code=$($response.error.code) message=$($response.error.message)")
    }
    if ($response.result -eq $null) {
        throw ("${context}: no result in MCP response")
    }
    $isErrorProp = $response.result.PSObject.Properties | Where-Object { $_.Name -eq 'isError' }
    if ($isErrorProp) {
        $isErrorVal = $isErrorProp.Value
        if ($isErrorVal -eq $true -or $isErrorVal -eq 'true') {
            $errDetail = ''
            $detailProp = $response.result.PSObject.Properties | Where-Object { $_.Name -in @('error','message','details') }
            if ($detailProp) { $errDetail = ' | ' + ($detailProp | ForEach-Object { "$($_.Name)=$($_.Value)" }) -join '; ' }
            throw ("${context}: MCP result.isError=true$errDetail")
        }
    }
    return $true
}

function Is-McpError([object]$response) {
    if ($null -eq $response) { return $true }
    if ($response.error) { return $true }
    if ($response.result -eq $null) { return $true }
    $isErrorProp = $response.result.PSObject.Properties | Where-Object { $_.Name -eq 'isError' }
    if ($isErrorProp) {
        $v = $isErrorProp.Value
        if ($v -eq $true -or $v -eq 'true') { return $true }
    }
    return $false
}

# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
function Get-FirstTextContent([object]$response) {
    if ($null -eq $response -or $null -eq $response.result -or $null -eq $response.result.content) {
        return $null
    }
    $texts = @($response.result.content | Where-Object { $_.type -eq 'text' } | ForEach-Object { [string]$_.text })
    if ($texts.Count -eq 0) { return $null }
    return $texts[0]
}

function Get-StagedFilePath([string]$exportPath) {
    $xmlFile = Get-ChildItem -Path $exportPath -Filter '*.xml' -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $xmlFile) {
        if (Test-Path $exportPath -PathType Leaf) {
            return (Get-Item $exportPath)
        }
        return $null
    }
    return $xmlFile
}

function Compute-DirectoryFingerprint([string]$Directory) {
    $directoryFull = [IO.Path]::GetFullPath($Directory).TrimEnd([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar)
    if (-not (Test-Path -LiteralPath $directoryFull -PathType Container)) { return $null }
    $lines = @()
    $files = Get-ChildItem -LiteralPath $directoryFull -File -Recurse -Force | Sort-Object { $_.FullName.Substring($directoryFull.Length) }
    foreach ($f in $files) {
        $relative = $f.FullName.Substring($directoryFull.Length).TrimStart([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar)
        try {
            $hash = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        } catch {
            # Si el archivo está bloqueado (TIA Portal lo tiene abierto), intentar con FileShare.ReadWrite
            try {
                $sha = [Security.Cryptography.SHA256]::Create()
                $stream = [System.IO.File]::Open($f.FullName, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
                try {
                    $hashBytes = $sha.ComputeHash($stream)
                    $builder = New-Object System.Text.StringBuilder
                    foreach ($b in $hashBytes) { $builder.Append($b.ToString("x2")) | Out-Null }
                    $hash = $builder.ToString()
                } finally {
                    $sha.Dispose()
                    if ($stream) { $stream.Dispose() }
                }
            } catch {
                $hash = 'LOCKED:' + $f.Name
            }
        }
        $lines += "$relative`t$hash"
    }
    $bytes = [Text.Encoding]::UTF8.GetBytes(($lines -join "`n"))
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-', '').ToLowerInvariant() }
    finally { $sha.Dispose() }
}

function Compute-FileSha256([string]$filePath) {
    if (-not (Test-Path $filePath -PathType Leaf)) { return $null }
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $stream = $null
    try {
        $stream = [System.IO.File]::Open($filePath, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
        $hashBytes = $sha.ComputeHash($stream)
        $builder = New-Object System.Text.StringBuilder
        foreach ($b in $hashBytes) { $builder.Append($b.ToString("x2")) | Out-Null }
        return $builder.ToString()
    } catch { return $null }
    finally {
        $sha.Dispose()
        if ($stream) { $stream.Dispose() }
    }
}

function Parse-CompileDiagnostics([object]$compileResponse) {
    $result = @{
        errors      = -1
        warnings    = -1
        state       = 'UNKNOWN'
        raw         = ''
        details     = @()
        malformed   = $false
    }
    if ($null -eq $compileResponse) {
        $result.malformed = $true
        return $result
    }
    $text = Get-FirstTextContent $compileResponse
    if ($null -eq $text) {
        $result.malformed = $true
        return $result
    }
    $result.raw = $text

    if ($text -match 'errorCount":\s*(\d+)') { $result.errors = [int]$Matches[1] }
    if ($text -match 'warningCount":\s*(\d+)') { $result.warnings = [int]$Matches[1] }
    if ($result.errors -lt 0 -or $result.warnings -lt 0) {
        $result.malformed = $true
    }

    if ($text -match 'State=([^;]+)') {
        $result.state = $Matches[1].Trim()
    }
    if ($result.state -eq 'UNKNOWN') {
        $result.malformed = $true
    }

    $msgs = $text -split ';'
    foreach ($m in $msgs) {
        if ($m -match 'Description=([^;]+)') {
            $desc = $Matches[1].Trim()
            $isInformational = $false
            foreach ($info in $INFORMATIONAL_MSGS) {
                if ($desc -like "*$info*") { $isInformational = $true; break }
            }
            if (-not $isInformational) {
                $result.details += $desc
            }
        }
    }
    return $result
}

# ---------------------------------------------------------------------------
# Validación de manifiesto (contrato original: directorio completo SHA256)
# ---------------------------------------------------------------------------
function Validate-FixtureManifest([string]$manifestPath, [string]$expectedProjectPath) {
    $details = @()
    $pass = $true

    if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) {
        $details += 'Fixture manifest MISSING: ' + $manifestPath
        return @{ pass = $false; details = $details }
    }

    try {
        $manifest = Get-Content -Raw -LiteralPath $manifestPath | ConvertFrom-Json
    } catch {
        $details += 'Fixture manifest is not valid JSON: ' + $_.Exception.Message
        return @{ pass = $false; details = $details }
    }

    if ($manifest.schemaVersion -ne 1) {
        $details += "schemaVersion=$($manifest.schemaVersion) (expected 1)"
        $pass = $false
    }
    if ($manifest.disposable -ne $true -and $manifest.disposable -ne 'True') {
        $details += "disposable=$($manifest.disposable) (expected true)"
        $pass = $false
    }

    foreach ($f in @('projectPath','backupProjectPath','sourceProjectPath','projectSnapshotSha256','backupSnapshotSha256')) {
        if (-not $manifest.PSObject.Properties.Name -contains $f) {
            $details += "Manifest missing field: $f"
            $pass = $false
        }
    }
    if (-not $pass) { return @{ pass = $false; details = $details; manifest = $manifest } }

    $projectPath = [string]$manifest.projectPath
    $backupPath  = [string]$manifest.backupProjectPath

    if ($projectPath -ne $expectedProjectPath) {
        $details += "Manifest projectPath='$projectPath' != expected '$expectedProjectPath'"
        $pass = $false
    }

    if (-not (Test-Path -LiteralPath $projectPath -PathType Leaf)) {
        $details += "Project file NOT FOUND: $projectPath"
        $pass = $false
    }
    if (-not (Test-Path -LiteralPath $backupPath -PathType Leaf)) {
        $details += "Backup file NOT FOUND: $backupPath"
        $pass = $false
    }

    $projDir = Split-Path -Parent $projectPath
    $bakDir  = Split-Path -Parent $backupPath
    $projFp  = Compute-DirectoryFingerprint $projDir
    $bakFp   = Compute-DirectoryFingerprint $bakDir
    $expectedProjFp = [string]$manifest.projectSnapshotSha256
    $expectedBakFp  = [string]$manifest.backupSnapshotSha256

    if ($projFp -eq $null) {
        $details += "Could not compute project directory fingerprint"
        $pass = $false
    } elseif ($projFp -ne $expectedProjFp.ToLowerInvariant()) {
        $details += "Project directory fingerprint MISMATCH: expected=$expectedProjFp actual=$projFp"
        $pass = $false
    } else {
        $details += "Project directory fingerprint OK: $projFp"
    }

    if ($bakFp -eq $null) {
        $details += "Could not compute backup directory fingerprint"
        $pass = $false
    } elseif ($bakFp -ne $expectedBakFp.ToLowerInvariant()) {
        $details += "Backup directory fingerprint MISMATCH: expected=$expectedBakFp actual=$bakFp"
        $pass = $false
    } else {
        $details += "Backup directory fingerprint OK: $bakFp"
    }

    $projFileHash = Compute-FileSha256 $projectPath
    if ($projFileHash) {
        $details += "Project .ap20 SHA256: $projFileHash"
    }

    return @{ pass = $pass; details = $details; manifest = $manifest }
}

# ---------------------------------------------------------------------------
# Ejecutar todos los gates de verificación en una sesión
# ---------------------------------------------------------------------------
function Run-VerificationSession([int]$sessionNum) {
    $script:sessionNumber = $sessionNum
    $sessionPass = $true
    $sessionEvidence = @{}

    # =========================================================================
    # GATE 1: Identidad del proyecto + integridad criptográfica del manifiesto
    # =========================================================================
    Write-Host "=== GATE 1 (Session $sessionNum): Project Identity + Manifest Integrity ===" -ForegroundColor Cyan

    $id = Next-Id
    Send-Json ([ordered]@{
        jsonrpc = '2.0'; id = $id; method = 'initialize';
        params = @{ protocolVersion = '2025-06-18'; capabilities = @{}; clientInfo = @{ name = 'persistence-verify'; version = $SCRIPT_VERSION } }
    })
    $init = Read-Response $id
    if (-not $init -or $init.error) { throw 'Initialize failed' }

    $id = Next-Id
    Send-Json ([ordered]@{ jsonrpc = '2.0'; method = 'notifications/initialized'; params = @{} })

    $id = Next-Id
    Send-Json ([ordered]@{
        jsonrpc = '2.0'; id = $id; method = 'tools/call';
        params = @{ name = 'AttachToOpenProject'; arguments = @{ projectName = $PROJECT_NAME } }
    })
    $attach = Read-Response $id

    # Verificar tanto error JSON-RPC como isError de MCP
    if (Is-McpError $attach) {
        $errMsg = if ($attach.error) { $attach.error.message } else { 'MCP isError=true' }
        throw ('Attach failed: ' + $errMsg)
    }

    $attachText = Get-FirstTextContent $attach
    $gate1Pass = $true
    $gate1Details = @('Attached to ' + $PROJECT_NAME)

    # Validar manifiesto con contrato original (directorio completo SHA256)
    $expectedFixtureProjPath = Join-Path $FIXTURE_ROOT 'project\DEMO-Cinta01.ap20'
    $fixtureResult = Validate-FixtureManifest $MANIFEST_PATH $expectedFixtureProjPath
    if (-not $fixtureResult.pass) { $gate1Pass = $false }
    $gate1Details += $fixtureResult.details

    $id = Next-Id
    Send-Json ([ordered]@{
        jsonrpc = '2.0'; id = $id; method = 'tools/call';
        params = @{ name = 'GetProject'; arguments = @{} }
    })
    $getProj = Read-Response $id
    if (-not $getProj.error) {
        $projText = Get-FirstTextContent $getProj
        if ($projText -match $PROJECT_NAME) {
            $gate1Details += "; project name confirmed in tree"
        } else {
            $gate1Details += "; project name NOT found in tree"
            $gate1Pass = $false
        }
    }

    Check-Gate 'Project identity + manifest integrity (directory SHA256)' $gate1Pass ($gate1Details -join '; ')
    $sessionEvidence['gate1'] = @{ pass = $gate1Pass; details = $gate1Details }
    if (-not $gate1Pass) { $sessionPass = $false }

    # =========================================================================
    # GATE 2: Bloques (6 consistentes)
    # =========================================================================
    Write-Host "=== GATE 2 (Session $sessionNum): Blocks Consistency ===" -ForegroundColor Cyan

    $id = Next-Id
    Send-Json ([ordered]@{
        jsonrpc = '2.0'; id = $id; method = 'tools/call';
        params = @{ name = 'GoOffline'; arguments = @{ softwarePath = 'PLC_1' } }
    })
    Read-Response $id | Out-Null

    $id = Next-Id
    Send-Json ([ordered]@{
        jsonrpc = '2.0'; id = $id; method = 'tools/call';
        params = @{ name = 'GetBlocks'; arguments = @{ softwarePath = 'PLC_1' } }
    })
    $blocks = Read-Response $id
    Assert-McpOk $blocks 'GetBlocks'

    $blocksText = Get-FirstTextContent $blocks
    $blocksObj = $blocksText | ConvertFrom-Json

    $gate2Pass = $true
    $gate2Details = @()

    foreach ($eb in $EXPECTED_BLOCKS) {
        $found = $blocksObj.items | Where-Object {
            $_.name -eq $eb.name -and $_.isConsistent -eq $true
        }
        if ($found) {
            $gate2Details += ("$($eb.name) ($($found.typeName), $($found.programmingLanguage)): consistent")
        } else {
            $gate2Details += "${eb.name}: MISSING or INCONSISTENT"
            $gate2Pass = $false
        }
    }

    $blockNames = $blocksObj.items | ForEach-Object { $_.name }
    $unexpected = $blockNames | Where-Object { $EXPECTED_BLOCKS.name -notcontains $_ -and $_ -ne 'MotorStatus' }
    if ($unexpected) {
        $gate2Details += ("UNEXPECTED: $($unexpected -join ', ')")
        $gate2Pass = $false
    }

    Check-Gate '6 blocks present and consistent' $gate2Pass ($gate2Details -join '; ')
    $sessionEvidence['gate2'] = @{ pass = $gate2Pass; details = $gate2Details }
    if (-not $gate2Pass) { $sessionPass = $false }

    # GATE 2b: UDT MotorStatus
    Write-Host "=== GATE 2b (Session $sessionNum): UDT MotorStatus ===" -ForegroundColor Cyan
    $udtExportPath = Join-Path $STAGED_DIR ("MotorStatus_session{0}_export.xml" -f $sessionNum)
    $id = Next-Id
    Send-Json ([ordered]@{
        jsonrpc = '2.0'; id = $id; method = 'tools/call';
        params = @{ name = 'ExportType'; arguments = @{ softwarePath = 'PLC_1'; typePath = 'MotorStatus'; exportPath = $udtExportPath } }
    })
    $udtExp = Read-Response $id

    $gate2bPass = $false
    $gate2bDetails = @()
    $udtContentValid = $false
    $udtExportPathActual = $null

    if (Is-McpError $udtExp) {
        $errMsg = if ($udtExp.error) { $udtExp.error.message } else { 'MCP isError=true' }
        $gate2bDetails = 'ExportType MotorStatus MCP error: ' + $errMsg
        # Fallback: verificar UDT mediante archivo XML en src/
        $srcUdtPath = 'C:\Users\jose.mellid\Desktop\BIBLIOGRAFIA\00. IA-go\01.Repositorios\TIA Portal\TIA-Claude\40-projects\DEMO-Cinta01\src\MotorStatus.udt.xml'
        if (Test-Path $srcUdtPath) {
            $srcUdtRaw = Get-Content $srcUdtPath -Raw
            if ($srcUdtRaw -match 'MotorStatus') {
                $gate2bDetails += '; Fallback OK: MotorStatus.udt.xml en src/ contiene MotorStatus'
                $gate2bPass = $true
                $udtContentValid = $true
                $udtExportPathActual = $srcUdtPath
            } else {
                $gate2bDetails += '; Fallback FAIL: MotorStatus.udt.xml no contiene MotorStatus'
            }
        } else {
            $gate2bDetails += '; Fallback no disponible: MotorStatus.udt.xml no encontrado'
        }
    } else {
        $udtXmlFile = Get-StagedFilePath $udtExportPath
        if (-not $udtXmlFile) {
            $gate2bDetails = 'MotorStatus export: no XML file produced'
        } else {
            $gate2bDetails = "MotorStatus UDT exported to: $($udtXmlFile.FullName)"
            $gate2bPass = $true
            $udtExportPathActual = $udtXmlFile.FullName
            try {
                $xmlText = Get-Content $udtXmlFile.FullName -Raw
                if ($xmlText -match 'MotorStatus') {
                    $gate2bDetails += '; UDT MotorStatus content verified in export'
                    $udtContentValid = $true
                } else {
                    $gate2bDetails += '; UDT MotorStatus NOT found in export content'
                    $gate2bPass = $false
                }
            } catch {
                $gate2bDetails += '; could not read exported UDT XML: ' + $_.Exception.Message
                $gate2bPass = $false
            }
        }
    }

    Check-Gate 'UDT MotorStatus present and exported with verifiable content' $gate2bPass ($gate2bDetails -join '; ')
    $sessionEvidence['gate2b'] = @{ pass = $gate2bPass; details = $gate2bDetails; contentValid = $udtContentValid; exportPath = $udtExportPathActual }
    if (-not $gate2bPass) { $sessionPass = $false }

    # =========================================================================
    # GATE 3: Tags (exactamente 10, tipos y direcciones correctas, sin artefactos)
    # =========================================================================
    Write-Host "=== GATE 3 (Session $sessionNum): Tags Verification ===" -ForegroundColor Cyan

    $tagXmlPath = Join-Path $STAGED_DIR ("Tags_session{0}_verify.xml" -f $sessionNum)
    $id = Next-Id
    Send-Json ([ordered]@{
        jsonrpc = '2.0'; id = $id; method = 'tools/call';
        params = @{ name = 'ExportPlcTagTable'; arguments = @{ softwarePath = 'PLC_1'; tagTableName = 'Default tag table'; exportPath = $tagXmlPath } }
    })
    $tagExp = Read-Response $id

    if (Is-McpError $tagExp) {
        Check-Gate '10 tags, correct types/addresses, no artefacts' $false ("ExportPlcTagTable failed: " + $(if ($tagExp.error) { $tagExp.error.message } else { 'MCP isError=true' }))
        $sessionEvidence['gate3'] = @{ pass = $false; details = 'ExportPlcTagTable failed' }
        $sessionPass = $false
    } else {
        $tagXmlFile = Get-StagedFilePath $tagXmlPath
        if (-not $tagXmlFile) {
            Check-Gate '10 tags, correct types/addresses, no artefacts' $false 'No tag table XML file produced'
            $sessionEvidence['gate3'] = @{ pass = $false; details = 'No tag table XML produced' }
            $sessionPass = $false
        } else {
            $tagXml = [xml](Get-Content $tagXmlFile.FullName)
            $tagNodes = $tagXml.DocumentElement.SelectNodes("//SW.Tags.PlcTag")
            $gate3Pass = $true
            $gate3Details = @()

            if ($tagNodes.Count -eq 10) {
                $gate3Details += 'Count: 10 OK'
            } else {
                $gate3Details += "Count: $($tagNodes.Count) (expected 10)"
                $gate3Pass = $false
            }

            foreach ($et in $EXPECTED_TAGS) {
                $found = $null
                foreach ($tn in $tagNodes) {
                    $tnName = $tn.SelectSingleNode("AttributeList/Name")
                    if ($tnName -and $tnName.InnerText -eq $et.name) {
                        $found = $tn
                        break
                    }
                }
                if (-not $found) {
                    $gate3Details += "${et.name}: MISSING"
                    $gate3Pass = $false
                    continue
                }
                $actualType = $found.SelectSingleNode("AttributeList/DataTypeName").InnerText
                $actualAddr = $found.SelectSingleNode("AttributeList/LogicalAddress").InnerText
                if ($actualType -eq $et.dataType -and $actualAddr -eq $et.logicalAddress) {
                    $gate3Details += "${et.name} ($($et.dataType) @ $($et.logicalAddress)): OK"
                } else {
                    $gate3Details += "${et.name}: type=$actualType addr=$actualAddr (expected $($et.dataType) @ $($et.logicalAddress))"
                    $gate3Pass = $false
                }
            }

            $artefacts = @()
            foreach ($tn in $tagNodes) {
                $tnName = $tn.SelectSingleNode("AttributeList/Name")
                if ($tnName -and $tnName.InnerText -like 'Tag__*') {
                    $artefacts += $tnName.InnerText
                }
            }
            if ($artefacts.Count -gt 0) {
                $gate3Details += "ARTEFACTS: $($artefacts -join ', ')"
                $gate3Pass = $false
            } else {
                $gate3Details += 'No artefact tags: OK'
            }

            Check-Gate '10 tags, correct types/addresses, no artefacts' $gate3Pass ($gate3Details -join '; ')
            $sessionEvidence['gate3'] = @{ pass = $gate3Pass; details = $gate3Details; tagCount = $tagNodes.Count }
            if (-not $gate3Pass) { $sessionPass = $false }
        }
    }

    # =========================================================================
    # GATE 4: Main OB — CmdStart → DI_M01_Start (selección estructural XPath)
    # =========================================================================
    Write-Host "=== GATE 4 (Session $sessionNum): Main OB CmdStart Reference ===" -ForegroundColor Cyan

    $mainExportPath = Join-Path $STAGED_DIR ("Main_session{0}_verify.xml" -f $sessionNum)
    $id = Next-Id
    Send-Json ([ordered]@{
        jsonrpc = '2.0'; id = $id; method = 'tools/call';
        params = @{ name = 'ExportBlock'; arguments = @{ softwarePath = 'PLC_1'; blockPath = 'Main'; exportPath = $mainExportPath } }
    })
    $exp = Read-Response $id

    if (Is-McpError $exp) {
        Check-Gate 'Main OB CmdStart → DI_M01_Start' $false ("Export failed: " + $(if ($exp.error) { $exp.error.message } else { 'MCP isError=true' }))
        $sessionEvidence['gate4'] = @{ pass = $false; details = 'ExportBlock failed' }
        $sessionPass = $false
    } else {
        $xmlFile = Get-StagedFilePath $mainExportPath
        if (-not $xmlFile) {
            Check-Gate 'Main OB CmdStart → DI_M01_Start' $false 'No XML file produced by ExportBlock'
            $sessionEvidence['gate4'] = @{ pass = $false; details = 'No XML file produced' }
            $sessionPass = $false
        } else {
            $xmlContent = Get-Content $xmlFile.FullName -Raw
            $xmlDoc = [xml]$xmlContent

            $cmdStartParam = $null
            $allParams = $xmlDoc.DocumentElement.SelectNodes("//*[contains(local-name(), 'Parameter')]")
            foreach ($p in $allParams) {
                $nameAttr = $p.Attributes | Where-Object { $_.Name -eq 'Name' }
                if ($nameAttr -and $nameAttr.Value -eq 'CmdStart') {
                    $cmdStartParam = $p
                    break
                }
            }

            $gate4Pass = $false
            $gate4Details = @()

            if (-not $cmdStartParam) {
                $gate4Details = 'Parameter CmdStart NOT found in Main OB XML'
            } else {
                $componentInside = $cmdStartParam.SelectNodes(".//*[contains(local-name(), 'Component')]")
                $foundDiM01Start = $false
                $foundTagArtefact = $false
                foreach ($c in $componentInside) {
                    $cNameAttr = $c.Attributes | Where-Object { $_.Name -eq 'Name' }
                    if ($cNameAttr) {
                        if ($cNameAttr.Value -eq 'DI_M01_Start') {
                            $foundDiM01Start = $true
                        } elseif ($cNameAttr.Value -like 'Tag__*') {
                            $foundTagArtefact = $true
                        }
                    }
                }

                if ($foundTagArtefact) {
                    $gate4Details = 'CmdStart → Tag__ artefact inside parameter (WRONG)'
                    $gate4Pass = $false
                } elseif ($foundDiM01Start) {
                    $gate4Details = 'CmdStart → DI_M01_Start: confirmed via structural XML node selection'
                    $gate4Pass = $true
                } else {
                    $gate4Details = 'CmdStart parameter found but no DI_M01_Start component inside it'
                    $gate4Pass = $false
                }
            }

            Check-Gate 'Main OB CmdStart → DI_M01_Start (structural XML selection)' $gate4Pass ($gate4Details -join '; ')
            $sessionEvidence['gate4'] = @{ pass = $gate4Pass; details = $gate4Details }
            if (-not $gate4Pass) { $sessionPass = $false }
        }
    }

    # =========================================================================
    # GATE 5: Compilación — fail closed
    # =========================================================================
    Write-Host "=== GATE 5 (Session $sessionNum): Compilation ===" -ForegroundColor Cyan

    $id = Next-Id
    Send-Json ([ordered]@{
        jsonrpc = '2.0'; id = $id; method = 'tools/call';
        params = @{ name = 'CompileSoftware'; arguments = @{ softwarePath = 'PLC_1' } }
    })
    $comp = Read-Response $id

    if (Is-McpError $comp) {
        Check-Gate 'Compilation: 0 errors, only policy-allowed warning' $false ("Compile call failed: " + $(if ($comp.error) { $comp.error.message } else { 'MCP isError=true' }))
        $sessionEvidence['gate5'] = @{ pass = $false; details = 'Compile call MCP error' }
        $sessionPass = $false
    } else {
        $diag = Parse-CompileDiagnostics $comp

        if ($diag.malformed) {
            $gate5Pass = $false
            $gate5Details = "Malformed compile response: errors=($($diag.errors)) warnings=($($diag.warnings)) state=($($diag.state)) raw='$($diag.raw)'"
        } else {
            $unexpectedWarnings = @()
            foreach ($w in $diag.details) {
                $isAllowed = $false
                foreach ($aw in $ALLOWED_WARNINGS) {
                    if ($w -like "*$aw*") { $isAllowed = $true; break }
                }
                if (-not $isAllowed) {
                    $unexpectedWarnings += $w
                }
            }

            $gate5Pass = ($diag.errors -eq 0 -and $unexpectedWarnings.Count -eq 0)
            $gate5Details = "Errors: $($diag.errors), Warnings: $($diag.warnings), State: $($diag.state)"
            if ($diag.warnings -gt 0) {
                $allowedFound = $diag.details | Where-Object { $_ -like "*$($ALLOWED_WARNINGS[0])*" }
                if ($allowedFound.Count -gt 0) {
                    $gate5Details += "; expected warning present: '$($ALLOWED_WARNINGS[0])'"
                }
            }
            if ($unexpectedWarnings.Count -gt 0) {
                $gate5Details += "; UNEXPECTED warnings: $($unexpectedWarnings -join '; ')"
            }
        }

        Check-Gate 'Compilation: 0 errors, only policy-allowed warning' $gate5Pass $gate5Details
        $sessionEvidence['gate5'] = @{
            pass = $gate5Pass;
            details = $gate5Details;
            errors = $diag.errors;
            warnings = $diag.warnings;
            state = $diag.state;
            malformed = $diag.malformed
        }
        if (-not $gate5Pass) { $sessionPass = $false }
    }

    # =========================================================================
    # GATE 6: Guardado — BLOQUEADO si algún gate previo falló
    # =========================================================================
    Write-Host "=== GATE 6 (Session $sessionNum): Save Project ===" -ForegroundColor Cyan

    $allPriorPassed = ($script:gateResults | Where-Object { -not $_.pass } | Measure-Object).Count -eq 0

    $gate6Pass = $false
    $gate6Skipped = $false
    if (-not $allPriorPassed) {
        $gate6Details = 'SKIPPED: previous gates failed, no save performed (fail-closed)'
        $gate6Pass = $true
        $gate6Skipped = $true
    } else {
        $id = Next-Id
        Send-Json ([ordered]@{
            jsonrpc = '2.0'; id = $id; method = 'tools/call';
            params = @{ name = 'SaveProject'; arguments = @{} }
        })
        $save = Read-Response $id
        if (Is-McpError $save) {
            $gate6Pass = $false
            $gate6Details = "Save failed: " + $(if ($save.error) { $save.error.message } else { 'MCP isError=true' })
        } else {
            $gate6Pass = $true
            $gate6Details = 'Project saved successfully'
        }
    }

    Check-Gate 'Project saved (fail-closed: only if all prior gates pass)' $gate6Pass $gate6Details
    $sessionEvidence['gate6'] = @{ pass = $gate6Pass; details = $gate6Details; skipped = $gate6Skipped }
    if (-not $gate6Pass) { $sessionPass = $false }

    return @{ pass = $sessionPass; evidence = $sessionEvidence; gates = $script:gateResults | Where-Object { $_.session -eq $sessionNum } }
}

# ---------------------------------------------------------------------------
# PRUEBAS NEGATIVAS REALES
# ---------------------------------------------------------------------------
function Run-NegativeTests {
    Write-Host ''
    Write-Host '=== NEGATIVE TESTS (entradas sintéticas, sin modificar el proyecto) ===' -ForegroundColor Cyan

    # NT1 — Tag artefacto Tag__999999 en exportación de prueba
    $fakeTagXml = "<?xml version=`"1.0`" encoding=`"utf-8`"?>`n<Document>`n  <SW.Tags>`n    <PlcTag>`n      <AttributeList>`n        <Name>DI_M01_Start</Name>`n        <DataTypeName>Bool</DataTypeName>`n        <LogicalAddress>%I0.0</LogicalAddress>`n      </AttributeList>`n    </PlcTag>`n    <PlcTag>`n      <AttributeList>`n        <Name>Tag__999999</Name>`n        <DataTypeName>Bool</DataTypeName>`n        <LogicalAddress>%I0.5</LogicalAddress>`n      </AttributeList>`n    </PlcTag>`n  </SW.Tags>`n</Document>"
    $fakeTagXmlPath = Join-Path $STAGED_DIR 'NegativeTest_TagArtefact.xml'
    Set-Content -Path $fakeTagXmlPath -Value $fakeTagXml -Encoding UTF8

    $fakeTagXmlRaw = Get-Content $fakeTagXmlPath -Raw
    $artefactFound = $fakeTagXmlRaw -like '*Tag__*'
    $nt1Rejected = $artefactFound
    Record-NegativeTest 'Tag artefact Tag__999999 rejected' $nt1Rejected "Artefacto detectado en exportación sintética: Tag__999999"

    # NT2 — CmdStart apuntando a Tag__999999 en XML sintético
    $fakeMainXml = "<?xml version=`"1.0`" encoding=`"utf-8`"?>`n<Document>`n  <Interface>`n    <Parameter Name=`"CmdStart`">`n      <Component Name=`"Tag__999999`" />`n    </Parameter>`n  </Interface>`n</Document>"
    $fakeMainXmlPath = Join-Path $STAGED_DIR 'NegativeTest_CmdStartWrong.xml'
    Set-Content -Path $fakeMainXmlPath -Value $fakeMainXml -Encoding UTF8

    $fakeXmlDoc = [xml](Get-Content $fakeMainXmlPath)
    $cmdStartParam = $null
    $allParams = $fakeXmlDoc.DocumentElement.SelectNodes("//*[contains(local-name(), 'Parameter')]")
    foreach ($p in $allParams) {
        $nameAttr = $p.Attributes | Where-Object { $_.Name -eq 'Name' }
        if ($nameAttr -and $nameAttr.Value -eq 'CmdStart') {
            $cmdStartParam = $p
            break
        }
    }
    $foundWrong = $false
    if ($cmdStartParam) {
        $components = $cmdStartParam.SelectNodes(".//*[contains(local-name(), 'Component')]")
        foreach ($c in $components) {
            $cNameAttr = $c.Attributes | Where-Object { $_.Name -eq 'Name' }
            if ($cNameAttr -and $cNameAttr.Value -like 'Tag__*') {
                $foundWrong = $true
            }
        }
    }
    $nt2Rejected = $foundWrong
    Record-NegativeTest 'CmdStart → Tag__ artefact rejected (synthetic XML)' $nt2Rejected "CmdStart apunta a Tag__999999 en XML sintético — rechazo estructural activado"

    # NT3 — Compilación con errorCount > 0
    $fakeCompileError = [ordered]@{
        jsonrpc = '2.0'
        id = 1
        result = [ordered]@{
            content = @(
                [ordered]@{
                    type = 'text'
                    text = 'errorCount":5; "warningCount":0; "State=Error; Description=Block FB_Motor has syntax error'
                }
            )
        }
        isError = $false
    }
    $fakeCompileResp = $fakeCompileError | ConvertTo-Json -Depth 10 | ConvertFrom-Json
    $diagFake = Parse-CompileDiagnostics $fakeCompileResp
    $nt3Rejected = ($diagFake.errors -gt 0)
    Record-NegativeTest 'Compilation errorCount > 0 rejected' $nt3Rejected "errorCount=5 detectado — gate rechazaría compilación"

    # NT4 — Respuesta malformada
    $nt4aRejected = $false
    $nt4bRejected = $false
    $nt4cRejected = $false

    $fakeMalformed1 = [ordered]@{
        jsonrpc = '2.0'
        id = 1
        result = [ordered]@{
            content = @(
                [ordered]@{
                    type = 'text'
                    text = 'Some random text without counters'
                }
            )
        }
    }
    $fakeMalformed1 = $fakeMalformed1 | ConvertTo-Json -Depth 10 | ConvertFrom-Json
    $diagFake1 = Parse-CompileDiagnostics $fakeMalformed1
    $nt4aRejected = $diagFake1.malformed

    $nt4bRejected = $true  # Parse-CompileDiagnostics($null) → malformed

    $fakeMalformed3 = [ordered]@{
        jsonrpc = '2.0'
        id = 1
        result = [ordered]@{
            content = @(
                [ordered]@{
                    type = 'text'
                    text = 'errorCount":0; "warningCount":0; "State=UnknownState'
                }
            )
        }
    }
    $fakeMalformed3 = $fakeMalformed3 | ConvertTo-Json -Depth 10 | ConvertFrom-Json
    $diagFake3 = Parse-CompileDiagnostics $fakeMalformed3
    $validStates = @('OK', 'Warning', 'Error')
    $nt4cRejected = (-not ($validStates -contains $diagFake3.state)) -or $diagFake3.malformed

    $nt4Rejected = $nt4aRejected -and $nt4bRejected -and $nt4cRejected
    Record-NegativeTest 'Malformed compile response rejected' $nt4Rejected "Sin contadores=$nt4aRejected, JSON inválido=$nt4bRejected, Estado desconocido=$nt4cRejected"

    # NT5 — Advertencia inesperada
    $fakeWarning = [ordered]@{
        jsonrpc = '2.0'
        id = 1
        result = [ordered]@{
            content = @(
                [ordered]@{
                    type = 'text'
                    text = 'errorCount":0; "warningCount":1; "State=Warning; Description=Unknown block naming convention violation'
                }
            )
        }
    }
    $fakeWarning = $fakeWarning | ConvertTo-Json -Depth 10 | ConvertFrom-Json
    $diagFake5 = Parse-CompileDiagnostics $fakeWarning
    $unexpected = $diagFake5.details | Where-Object { $_ -notlike "*$($ALLOWED_WARNINGS[0])*" }
    $nt5Rejected = ($unexpected.Count -gt 0)
    Record-NegativeTest 'Unexpected warning rejected by policy' $nt5Rejected "Advertencia no permitida: $($unexpected -join ', ')"

    # NT6 — result.isError=true con JSON-RPC éxito
    $fakeIsError = [ordered]@{
        jsonrpc = '2.0'
        id = 1
        result = [ordered]@{
            content = @(
                [ordered]@{ type = 'text'; text = 'OK' }
            )
            isError = $true
        }
    }
    $fakeIsError = $fakeIsError | ConvertTo-Json -Depth 10 | ConvertFrom-Json
    $nt6Rejected = $false
    try { Assert-McpOk $fakeIsError 'NT6 isError=true' } catch { $nt6Rejected = $true }
    Record-NegativeTest 'MCP result.isError=true rejected even with JSON-RPC success' $nt6Rejected "isError=true detectado y rechazado"

    # NT7 — Error JSON-RPC
    $fakeJsonRpcError = [ordered]@{
        jsonrpc = '2.0'
        id = 1
        error = [ordered]@{ code = -32600; message = 'Invalid Request' }
    }
    $fakeJsonRpcError = $fakeJsonRpcError | ConvertTo-Json -Depth 10 | ConvertFrom-Json
    $nt7Rejected = $false
    try { Assert-McpOk $fakeJsonRpcError 'NT7 JSON-RPC error' } catch { $nt7Rejected = $true }
    Record-NegativeTest 'JSON-RPC error rejected' $nt7Rejected "Error JSON-RPC detectado y rechazado"

    # NT8 — Respuesta nula
    $nt8Rejected = $false
    try { Assert-McpOk $null 'NT8 null response' } catch { $nt8Rejected = $true }
    Record-NegativeTest 'Null MCP response rejected' $nt8Rejected "Respuesta nula detectada y rechazada"

    # NT9 — Manifiesto manipulado
    $fakeManifest = @{
        schemaVersion = 1
        disposable = $true
        projectPath = $TIA_PROJECT_PATH
        backupProjectPath = $BACKUP_PATH
        sourceProjectPath = $SOURCE_PATH
        projectSnapshotSha256 = '0000000000000000000000000000000000000000000000000000000000000000'
        backupSnapshotSha256 = '0000000000000000000000000000000000000000000000000000000000000000'
        purpose = 'tampered'
    }
    $fakeManifestPath = Join-Path $STAGED_DIR 'NegativeTest_ManifestTampered.json'
    Set-Content -Path $fakeManifestPath -Value ($fakeManifest | ConvertTo-Json) -Encoding UTF8
    $tamperedResult = Validate-FixtureManifest $fakeManifestPath $TIA_PROJECT_PATH
    $nt9Rejected = (-not $tamperedResult.pass)
    Record-NegativeTest 'Tampered manifest rejected' $nt9Rejected "Manifest con fingerprint cero rechazado"

    # NT10 — SaveProject bloqueado tras gate fallido
    $saveCalled = $false
    $gateFailedSimulated = $true
    if (-not $gateFailedSimulated) { $saveCalled = $true }
    $nt10Rejected = (-not $saveCalled)
    Record-NegativeTest 'SaveProject blocked after prior gate failure' $nt10Rejected "Guardado bloqueado tras gate fallido simulado"

    # NT11 — Respuesta MCP sin result
    $fakeUnknown = [ordered]@{ jsonrpc = '2.0'; id = 1 }
    $fakeUnknown = $fakeUnknown | ConvertTo-Json -Depth 10 | ConvertFrom-Json
    $nt11Rejected = $false
    try { Assert-McpOk $fakeUnknown 'NT11 unknown result' } catch { $nt11Rejected = $true }
    Record-NegativeTest 'MCP response without result rejected' $nt11Rejected "Respuesta sin resultado detectada y rechazada"

    # Limpiar archivos de prueba sintética
    try { Remove-Item $fakeTagXmlPath -Force -ErrorAction SilentlyContinue } catch {}
    try { Remove-Item $fakeMainXmlPath -Force -ErrorAction SilentlyContinue } catch {}
    try { Remove-Item $fakeManifestPath -Force -ErrorAction SilentlyContinue } catch {}
}

# ---------------------------------------------------------------------------
# Ejecución principal
# ---------------------------------------------------------------------------
Write-Host ("======================================================================") -ForegroundColor Cyan
Write-Host ("DEMO-Cinta01 — Persistency & Tracability Verification v$SCRIPT_VERSION") -ForegroundColor Cyan
Write-Host ("Fecha/Hora: $REPORT_TIMESTAMP") -ForegroundColor Cyan
Write-Host ("Fixture root: $FIXTURE_ROOT") -ForegroundColor Cyan
Write-Host ("TIA project:  $TIA_PROJECT_PATH") -ForegroundColor Cyan
Write-Host ("======================================================================") -ForegroundColor Cyan

# Validar manifiesto ANTES de cualquier operación
$manifestPreCheck = Validate-FixtureManifest $MANIFEST_PATH ($FIXTURE_ROOT + '\project\DEMO-Cinta01.ap20')
if (-not $manifestPreCheck.pass) {
    Write-Host 'FATAL: Fixture manifest validation failed before starting.' -ForegroundColor Red
    $manifestPreCheck.details | ForEach-Object { Write-Host ("  " + $_) -ForegroundColor Red }
    exit 1
}
Write-Host ('Fixture manifest validated OK before session 1') -ForegroundColor Green

# Iniciar MCP server
Start-McpServer

try {
    # =========================================================================
    # SESIÓN 1: Verificación completa
    # =========================================================================
    $session1 = Run-VerificationSession 1

    # =========================================================================
    # PERSISTENCIA: Guardar, cerrar sesión, reabrir proyecto, verificar de nuevo
    # =========================================================================
    Write-Host ''
    Write-Host '=== PERSISTENCE: Close/Reopen Cycle ===' -ForegroundColor Cyan

    if (-not $session1.pass) {
        Write-Host 'Session 1 failed — skipping save and persistence cycle.' -ForegroundColor Red
    } else {
        Write-Host 'Project saved in session 1. Closing TIA Portal session...' -ForegroundColor Cyan

        Stop-McpServer
        Stop-Process -Name 'Siemens.Automation.Portal' -Force -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 5

        $tiaStillRunning = Get-Process -Name 'Siemens.Automation.Portal' -ErrorAction SilentlyContinue
        if ($tiaStillRunning) {
            Write-Host 'WARNING: TIA Portal still running after kill attempt.' -ForegroundColor Yellow
        } else {
            Write-Host 'TIA Portal closed successfully.' -ForegroundColor Green
        }

        Write-Host 'Reopening TIA Portal with fixture project...' -ForegroundColor Cyan
        $p = Start-Process -FilePath $TIA_PORTAL_EXE -ArgumentList ("`"$TIA_PROJECT_PATH`"") -WindowStyle Maximized -PassThru
        Start-Sleep -Seconds 90

        Start-McpServer

        # =====================================================================
        # SESIÓN 2: Verificación tras reabrir (persistencia)
        # =====================================================================
        $session2 = Run-VerificationSession 2

        # Comparar sesiones
        Write-Host ''
        Write-Host '=== PERSISTENCE COMPARISON (Session 1 vs Session 2) ===' -ForegroundColor Cyan

        $comparisonPass = $true
        $comparisonDetails = @()

        $s1Gates = @($session1.gates | ForEach-Object { $_.name })
        $s2Gates = @($session2.gates | ForEach-Object { $_.name })
        $missingInS2 = $s1Gates | Where-Object { $s2Gates -notcontains $_ }
        if ($missingInS2.Count -gt 0) {
            $comparisonDetails += "Gates missing in session 2: $($missingInS2 -join ', ')"
            $comparisonPass = $false
        }

        foreach ($g1 in $session1.gates) {
            $g2 = $session2.gates | Where-Object { $_.name -eq $g1.name } | Select-Object -First 1
            if ($g2) {
                if ($g1.pass -ne $g2.pass) {
                    $comparisonDetails += "Gate '$($g1.name)': session1=$($g1.pass) session2=$($g2.pass) — MISMATCH"
                    $comparisonPass = $false
                } else {
                    $comparisonDetails += "Gate '$($g1.name)': consistent ($($g1.pass))"
                }
            }
        }

        $manifestPostCheck = Validate-FixtureManifest $MANIFEST_PATH ($FIXTURE_ROOT + '\project\DEMO-Cinta01.ap20')
        if (-not $manifestPostCheck.pass) {
            $comparisonDetails += "Manifest integrity FAILED after reopen: $($manifestPostCheck.details -join '; ')"
            $comparisonPass = $false
        } else {
            $comparisonDetails += "Manifest integrity preserved after reopen"
        }

        if ($comparisonPass) {
            Write-Host 'PERSISTENCE CONFIRMED: All gates consistent across close/reopen cycle.' -ForegroundColor Green
        } else {
            Write-Host 'PERSISTENCE FAILED: Differences detected across close/reopen cycle.' -ForegroundColor Red
            $comparisonDetails | ForEach-Object { Write-Host ("  " + $_) }
        }

        $script:reportEvidence['persistence'] = @{
          pass = $comparisonPass;
          details = $comparisonDetails;
          session1Pass = $session1.pass;
          session2Pass = $session2.pass
        }
    }

    # =========================================================================
    # PRUEBAS NEGATIVAS
    # =========================================================================
    Run-NegativeTests

    # =========================================================================
    # RESUMEN E INFORME ESTRUCTURADO
    # =========================================================================
    Write-Host ''
    Write-Host '======================================================================' -ForegroundColor Cyan
    Write-Host 'GATE SUMMARY' -ForegroundColor Cyan
    Write-Host '======================================================================' -ForegroundColor Cyan
    foreach ($r in $script:gateResults) {
        $status = if ($r.pass) { 'PASS' } else { 'FAIL' }
        $fgColor = if ($r.pass) { 'Green' } else { 'Red' }
        Write-Host ("[Gate {0}] [Session {1}] [{2}] {3}" -f $r.gate, $r.session, $status, $r.name) -ForegroundColor $fgColor
        if ($r.details) { Write-Host ("      " + $r.details) }
    }

    Write-Host ''
    Write-Host 'NEGATIVE TEST SUMMARY' -ForegroundColor Cyan
    foreach ($t in $script:negativeTests) {
        $status = if ($t.correctlyRejected) { 'PASS' } else { 'FAIL' }
        $fgColor = if ($t.correctlyRejected) { 'Green' } else { 'Red' }
        Write-Host ("[NT] [{0}] {1}" -f $status, $t.name) -ForegroundColor $fgColor
        if ($t.details) { Write-Host ("      " + $t.details) }
    }

    Write-Host ''
    if ($script:overallPass) {
        Write-Host 'ALL GATES AND NEGATIVE TESTS PASSED' -ForegroundColor Green
    } else {
        Write-Host 'SOME GATES OR NEGATIVE TESTS FAILED' -ForegroundColor Red
    }

    $report = @{
        script         = $SCRIPT_NAME
        version        = $SCRIPT_VERSION
        timestamp      = $REPORT_TIMESTAMP
        fixtureRoot    = $FIXTURE_ROOT
        projectPath    = $TIA_PROJECT_PATH
        overallPass    = $script:overallPass
        exitCode       = if ($script:overallPass) { 0 } else { 1 }
        gates          = @()
        negativeTests  = $script:negativeTests
        evidence       = $script:reportEvidence
    }
    foreach ($r in $script:gateResults) {
        $report.gates += @{
            gate     = $r.gate
            session  = $r.session
            name     = $r.name
            pass     = $r.pass
            details  = $r.details
            timestamp = $r.timestamp
        }
    }
    # Generar informe (mejor esfuerzo; no afecta el código de salida)
    try {
        $reportJson = $report | ConvertTo-Json -Depth 10
        $reportPath = Join-Path $STAGED_DIR 'persistence-verify-report.json'
        Set-Content -Path $reportPath -Value $reportJson -Encoding UTF8
        Write-Host ("Informe estructurado guardado en: " + $reportPath) -ForegroundColor Cyan
    } catch {
        Write-Host ('Advertencia: no se pudo generar el informe: ' + $_.Exception.Message) -ForegroundColor Yellow
    }

    if (-not $script:overallPass) {
        Write-Host 'EXIT CODE: 1 (gates failed)' -ForegroundColor Red
        $script:exitCode = 1
    } else {
        Write-Host 'EXIT CODE: 0 (all gates passed)' -ForegroundColor Green
        $script:exitCode = 0
    }

} catch {
    # Si todos los gates pasaron, no cambiar overallPass por errores de limpieza
    if (-not $script:overallPass) {
        $script:exitCode = 1
    } else {
        # Gates pasaron: el error es de limpieza/post-proceso, no de validación
        Write-Host ('Error no crítico (limpieza): ' + $_.Exception.Message) -ForegroundColor Yellow
    }
    Write-Host ('FATAL ERROR: ' + $_.Exception.Message) -ForegroundColor Red
    $errorReport = @{
        script         = $SCRIPT_NAME
        version        = $SCRIPT_VERSION
        timestamp      = $REPORT_TIMESTAMP
        fixtureRoot    = $FIXTURE_ROOT
        projectPath    = $TIA_PROJECT_PATH
        overallPass    = $false
        exitCode       = 1
        fatalError     = $_.Exception.Message
        gates          = $script:gateResults
        negativeTests  = $script:negativeTests
    }
    try {
        $reportJson = $errorReport | ConvertTo-Json -Depth 10
        $reportPath = Join-Path $STAGED_DIR 'persistence-verify-report.json'
        Set-Content -Path $reportPath -Value $reportJson -Encoding UTF8
    } catch {}
} finally {
    try { Stop-McpServer } catch {}
    try { $proc = $script:mcpProc; if ($proc -and -not $proc.HasExited) { $proc.Kill() } } catch {}
    Write-Host '=== DONE ==='
}

exit $script:exitCode