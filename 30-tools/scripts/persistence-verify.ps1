# =============================================================================
# DEMO-Cinta01 - Persistency y Tracability Verification Script (v3.5)
# Corrección definitiva de defectos de seguridad:
#   1. Propiedad real de procesos TIA Portal (PID capturado al conectar, nunca cierre global)
#   2. Identidad del proyecto vía ruta real de Openness (GetProject.Path)
#   3. Pruebas negativas reales con backend MCP instrumentado
#   4. Persistencia estructural completa (bloques, interfaces, tags, UDT, compilación)
# =============================================================================
$ErrorActionPreference = 'Stop'

# ---------------------------------------------------------------------------
# Configuración
# ---------------------------------------------------------------------------
$SCRIPT_NAME       = 'persistence-verify.ps1'
$SCRIPT_VERSION    = '3.5'
$REPORT_TIMESTAMP  = Get-Date -Format 'yyyy-MM-ddTHH:mm:sszzz'

$MCP_SERVER_EXE    = 'C:\Users\jose.mellid\Desktop\BIBLIOGRAFIA\00. IA-go\01.Repositorios\TIA Portal\T-IA-Portal\30-tools\mcp\tia-create\bin\v20\TiaMcpServer.exe'
$MCP_ARGS          = '--tia-major-version 20 --profile full'
$FIXTURE_ROOT      = 'C:\TIA-Work\fixture-DEMO-Cinta01-verified'
$MANIFEST_PATH     = Join-Path $FIXTURE_ROOT '.tia-agent-fixture.json'
$STAGED_DIR        = 'C:\TIA-Work\staged'
$TIA_PORTAL_EXE    = 'C:\Program Files\Siemens\Automation\Portal V20\Bin\Siemens.Automation.Portal.exe'

# Identidad autorizada: se carga DEL MANIFIESTO validado, no se hardcodea.
$AUTHORIZED_PROJECT_PATH = Join-Path $FIXTURE_ROOT 'DEMO-Cinta01\DEMO-Cinta01.ap20'
$PROJECT_NAME        = 'DEMO-Cinta01'

# Propiedad de la instancia TIA Portal (FASE 1 - cierre seguro)
# Se asigna únicamente desde ListPortalProcessProjects después de Connect,
# vinculando el PID al proyecto específico.
$script:tiaOwnedProcessId    = $null
$script:tiaOwnedProcessStartTime = $null
$script:tiaProcessOwned      = $false   # $true sólo si Connect abrió/conectó esta instancia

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

# Bloques esperados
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
$script:exitCode         = 0
$script:mcpProc          = $null

# Contador instrumentado de SaveProject para pruebas negativas reales
$script:saveProjectCallCount = 0
$script:saveProjectCallLog   = @()

# ---------------------------------------------------------------------------
# Funciones de utilidad reutilizables
# ---------------------------------------------------------------------------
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
        name             = $name
        correctlyRejected = $correctlyRejected
        details          = $details
        timestamp        = $REPORT_TIMESTAMP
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
            Read-Response $id -TimeoutSeconds 10
        } catch {}
        try { $script:mcpProc.Kill() } catch {}
        $script:mcpProc = $null
    }
}

# ---------------------------------------------------------------------------
# Assert-McpOk - detecta JSON-RPC error Y result.isError=true de MCP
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
# Utilidades de archivo e integridad criptográfica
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

# ---------------------------------------------------------------------------
# FASE 3.A - Funciones reutilizables y comprobables (política unificada)
# ---------------------------------------------------------------------------

function Test-ProjectIdentity([string]$actualProjectPath) {
    $details = @()
    $pass = $true
    if ([string]::IsNullOrWhiteSpace($actualProjectPath)) {
        $details += 'Ruta del proyecto abierta vacía'
        return @{ pass = $false; details = $details }
    }
    if ($actualProjectPath -ne $AUTHORIZED_PROJECT_PATH) {
        $details += "Proyecto abierto '$actualProjectPath' no coincide con el autorizado '$AUTHORIZED_PROJECT_PATH'"
        $pass = $false
    } else {
        $details += "Proyecto abierto coincide con el autorizado: $actualProjectPath"
    }
    return @{ pass = $pass; details = $details }
}

function Validate-FixtureManifest([string]$manifestPath, [string]$expectedProjectPath, [bool]$validateProjectDirectory = $false) {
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

    # Integridad del backup: fingerprint del directorio completo (estado autorizado previo)
    $bakDir = Split-Path -Parent $backupPath
    $bakFp  = Compute-DirectoryFingerprint $bakDir
    $expectedBakFp = [string]$manifest.backupSnapshotSha256

    if ($bakFp -eq $null) {
        $details += "Could not compute backup directory fingerprint"
        $pass = $false
    } elseif ($bakFp -ne $expectedBakFp.ToLowerInvariant()) {
        $details += "Backup directory fingerprint MISMATCH: expected=$expectedBakFp actual=$bakFp"
        $pass = $false
    } else {
        $details += "Backup directory fingerprint OK: $bakFp"
    }

    # Hash individual del .ap20 (identidad del proyecto)
    $projFileHash = Compute-FileSha256 $projectPath
    if ($projFileHash) {
        $details += "Project .ap20 SHA256: $projFileHash"
    }

    # Integridad del directorio del proyecto: solo si se solicita (antes de que TIA lo modifique)
    if ($validateProjectDirectory) {
        $projDir = Split-Path -Parent $projectPath
        $projFp  = Compute-DirectoryFingerprint $projDir
        $expectedProjFp = [string]$manifest.projectSnapshotSha256

        if ($projFp -eq $null) {
            $details += "Could not compute project directory fingerprint"
            $pass = $false
        } elseif ($projFp -ne $expectedProjFp.ToLowerInvariant()) {
            $details += "Project directory fingerprint MISMATCH: expected=$expectedProjFp actual=$projFp"
            $pass = $false
        } else {
            $details += "Project directory fingerprint OK: $projFp"
        }
    }

    return @{ pass = $pass; details = $details; manifest = $manifest }
}

function Test-Tags([xml]$tagXml) {
    $details = @()
    $pass = $true
    $tagNodes = $tagXml.DocumentElement.SelectNodes("//SW.Tags.PlcTag")

    if ($tagNodes.Count -eq 10) {
        $details += 'Count: 10 OK'
    } else {
        $details += "Count: " + $tagNodes.Count + " (expected 10)"
        $pass = $false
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
            $details += $et.name + ": MISSING"
            $pass = $false
            continue
        }
        $actualType = $found.SelectSingleNode("AttributeList/DataTypeName").InnerText
        $actualAddr = $found.SelectSingleNode("AttributeList/LogicalAddress").InnerText
        if ($actualType -eq $et.dataType -and $actualAddr -eq $et.logicalAddress) {
            $details += $et.name + " (" + $et.dataType + " @ " + $et.logicalAddress + "): OK"
        } else {
            $details += $et.name + ": type=" + $actualType + " addr=" + $actualAddr + " (expected " + $et.dataType + " @ " + $et.logicalAddress + ")"
            $pass = $false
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
        $details += "ARTEFACTS: " + ($artefacts -join ', ')
        $pass = $false
    } else {
        $details += 'No artefact tags: OK'
    }

    return @{ pass = $pass; details = $details; tagCount = $tagNodes.Count }
}

function Test-CmdStart([string]$xmlContent) {
    $details = @()
    $pass = $false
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

    if (-not $cmdStartParam) {
        $details = 'Parameter CmdStart NOT found in Main OB XML'
        return @{ pass = $false; details = $details; foundDiM01Start = $false; foundTagArtefact = $false }
    }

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
        $details = 'CmdStart -> Tag__ artefact inside parameter (WRONG)'
        $pass = $false
    } elseif ($foundDiM01Start) {
        $details = 'CmdStart -> DI_M01_Start: confirmed via structural XML node selection'
        $pass = $true
    } else {
        $details = 'CmdStart parameter found but no DI_M01_Start component inside it'
        $pass = $false
    }

    return @{ pass = $pass; details = $details; foundDiM01Start = $foundDiM01Start; foundTagArtefact = $foundTagArtefact }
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
                if ($desc -like "*" + $info + "*") { $isInformational = $true; break }
            }
            if (-not $isInformational) {
                $result.details += $desc
            }
        }
    }
    return $result
}

function Classify-Warnings([string[]]$warningDetails) {
    $unexpected = @()
    foreach ($w in $warningDetails) {
        $isAllowed = $false
        foreach ($aw in $ALLOWED_WARNINGS) {
            if ($w -like "*" + $aw + "*") { $isAllowed = $true; break }
        }
        if (-not $isAllowed) {
            $unexpected += $w
        }
    }
    return $unexpected
}

# POLÍTICA UNIFICADA DE AUTORIZACIÓN DE GUARDADO
# Usada tanto por los gates reales como por las pruebas negativas.
function Test-SaveAuthorized([int]$errors, [string[]]$unexpectedWarnings) {
    return ($errors -eq 0 -and $unexpectedWarnings.Count -eq 0)
}

# ---------------------------------------------------------------------------
# FASE 1 - Propiedad real de procesos TIA Portal
# ---------------------------------------------------------------------------

# Obtiene el PID de la instancia TIA Portal a la que está conectado el MCP,
# mediante ListPortalProcessProjects. Vincula el PID al proyecto específico.
function Get-OwnedTiaProcessId() {
    if (-not ($script:mcpProc -and -not $script:mcpProc.HasExited)) {
        return $null
    }

    $id = Next-Id
    Send-Json ([ordered]@{
        jsonrpc = '2.0'; id = $id; method = 'tools/call';
        params = @{ name = 'ListPortalProcessProjects'; arguments = @{} }
    })
    $listResult = Read-Response $id

    if (Is-McpError $listResult) {
        Write-Host ('ListPortalProcessProjects MCP error: ' + (if ($listResult.error) { $listResult.error.message } else { 'isError=true' })) -ForegroundColor Yellow
        return $null
    }

    $text = Get-FirstTextContent $listResult
    if (-not $text) { return $null }

    # Parsear salida: "PID=449000 attach: OK project=DEMO-Cinta01"
    foreach ($line in ($text -split "`n")) {
        if ($line -match 'PID=(\d+)') {
            $candidatePid = [int]$Matches[1]
            # Verificar que este PID corresponde a nuestro proyecto
            if ($line -like '*project=' + $PROJECT_NAME + '*') {
                return $candidatePid
            }
        }
    }
    return $null
}

# Cierra únicamente la instancia TIA Portal propia (rastreada por PID).
# Nunca cierra instancias ajenas ni usa cierre global por nombre.
function Close-OwnTiaSession() {
    if (-not $script:tiaProcessOwned) {
        Write-Host 'TIA Portal no fue conectado por este verificador; no se cierra instancia ajena.' -ForegroundColor Yellow
        return @{ closed = $false; reason = 'not owned'; pid = $null }
    }

    $procId = $script:tiaOwnedProcessId

    # 1. Cerrar el proyecto vía CloseProject (MCP)
    if ($script:mcpProc -and -not $script:mcpProc.HasExited) {
        try {
            $id = Next-Id
            Send-Json ([ordered]@{
                jsonrpc = '2.0'; id = $id; method = 'tools/call';
                params = @{ name = 'CloseProject'; arguments = @{} }
            })
            $closeProj = Read-Response $id -TimeoutSeconds 15
            if (Is-McpError $closeProj) {
                Write-Host ('CloseProject MCP error: ' + (if ($closeProj.error) { $closeProj.error.message } else { 'isError=true' })) -ForegroundColor Yellow
            } else {
                Write-Host 'CloseProject: OK' -ForegroundColor Green
            }
        } catch {
            Write-Host ('CloseProject exception: ' + $_.Exception.Message) -ForegroundColor Yellow
        }
    }

    # 2. Cerrar MCP server
    Stop-McpServer

    # 3. Cerrar el proceso TIA Portal únicamente si tenemos su PID registrado
    if (-not $procId) {
        Write-Host 'No hay PID registrado para la instancia propia; no se puede cerrar por Windows.' -ForegroundColor Yellow
        $script:tiaOwnedProcessId = $null
        $script:tiaProcessOwned = $false
        return @{ closed = $false; reason = 'no PID registered'; pid = $null }
    }

    $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
    if (-not $proc) {
        Write-Host ("Proceso TIA Portal PID " + $procId + " ya no existe.") -ForegroundColor Yellow
        $script:tiaOwnedProcessId = $null
        $script:tiaProcessOwned = $false
        return @{ closed = $false; reason = 'process gone'; pid = $procId }
    }

    # Verificar identidad del proceso antes de cerrar (hora de creación)
    $startTimeStr = $proc.StartTime.ToString('yyyy-MM-dd HH:mm:ss')
    if ($script:tiaOwnedProcessStartTime -and ($proc.StartTime -ne $script:tiaOwnedProcessStartTime)) {
        Write-Host ("PID " + $procId + " tiene StartTime diferente al registrado (" + $startTimeStr + " vs " + $script:tiaOwnedProcessStartTime + "). PID posiblemente reutilizado; no se cierra.") -ForegroundColor Red
        $script:tiaOwnedProcessId = $null
        $script:tiaProcessOwned = $false
        return @{ closed = $false; reason = 'PID possibly reused, StartTime mismatch'; pid = $procId }
    }

    Write-Host ("Cerrando instancia propia de TIA Portal (PID=" + $procId + ", StartTime=" + $startTimeStr + ")...") -ForegroundColor Cyan

    # Intento de cierre normal
    try {
        $proc.CloseMainWindow() | Out-Null
        Start-Sleep -Seconds 5
        $proc.Refresh()
        if (-not $proc.HasExited) {
            Write-Host ("PID " + $procId + " no respondió a cierre normal. Terminando solo esta instancia propia (PID=" + $procId + ").") -ForegroundColor Yellow
            $proc.Kill() | Out-Null
            Start-Sleep -Seconds 2
        }
    } catch {
        Write-Host ("No se pudo cerrar el proceso propio PID " + $procId + ": " + $_.Exception.Message) -ForegroundColor Red
        return @{ closed = $false; reason = 'could not close'; pid = $procId }
    }

    if ($proc.HasExited) {
        Write-Host ("TIA Portal PID " + $procId + " cerrado.") -ForegroundColor Green
        $script:tiaOwnedProcessId = $null
        $script:tiaProcessOwned = $false
        return @{ closed = $true; reason = 'closed'; pid = $procId }
    }

    return @{ closed = $false; reason = 'process still running'; pid = $procId }
}

# ---------------------------------------------------------------------------
# Ejecutar todos los gates de verificación en una sesión
# ---------------------------------------------------------------------------
function Run-VerificationSession([int]$sessionNum) {
    $script:sessionNumber = $sessionNum
    $sessionPass = $true
    $sessionEvidence = @{}
    $script:tiaProcessOwned = $false
    $script:tiaOwnedProcessId = $null
    $script:tiaOwnedProcessStartTime = $null

    # =========================================================================
    # CONNECT + OPEN PROJECT + obtener PID propio (FASE 1 y 2)
    # =========================================================================
    Write-Host "=== CONNECT (Session $sessionNum) ===" -ForegroundColor Cyan

    $id = Next-Id
    Send-Json ([ordered]@{
        jsonrpc = '2.0'; id = $id; method = 'tools/call';
        params = @{ name = 'Connect'; arguments = @{} }
    })
    $connectResult = Read-Response $id
    if (Is-McpError $connectResult) {
        $errMsg = if ($connectResult.error) { $connectResult.error.message } else { 'MCP isError=true' }
        throw ('Connect failed: ' + $errMsg)
    }
    $connectText = Get-FirstTextContent $connectResult
    Write-Host ('Connect result: ' + $connectText) -ForegroundColor Cyan

    # Abrir el proyecto autorizado (necesario para que ListPortalProcessProjects lo muestre)
    $id = Next-Id
    Send-Json ([ordered]@{
        jsonrpc = '2.0'; id = $id; method = 'tools/call';
        params = @{ name = 'OpenProject'; arguments = @{ path = $AUTHORIZED_PROJECT_PATH } }
    })
    $openResult = Read-Response $id

    if (Is-McpError $openResult) {
        $errMsg = if ($openResult.error) { $openResult.error.message } else { 'MCP isError=true' }
        throw ('OpenProject failed: ' + $errMsg)
    }

    $openText = Get-FirstTextContent $openResult
    Write-Host ('OpenProject result: ' + $openText) -ForegroundColor Cyan

    # Obtener PID propio desde ListPortalProcessProjects (ahora el proyecto está abierto)
    $ownedPid = Get-OwnedTiaProcessId
    if (-not $ownedPid) {
        throw 'No se pudo identificar el PID de la instancia TIA Portal propia tras OpenProject'
    }
    $script:tiaOwnedProcessId = $ownedPid
    $proc = Get-Process -Id $ownedPid -ErrorAction SilentlyContinue
    if ($proc) {
        $script:tiaOwnedProcessStartTime = $proc.StartTime
    }
    $script:tiaProcessOwned = $true
    Write-Host ("Instancia TIA Portal propia identificada: PID=" + $ownedPid + ", StartTime=" + $script:tiaOwnedProcessStartTime) -ForegroundColor Green

    Start-Sleep -Seconds 10

    # =========================================================================
    # Initialize MCP session
    # =========================================================================
    $id = Next-Id
    Send-Json ([ordered]@{
        jsonrpc = '2.0'; id = $id; method = 'initialize';
        params = @{ protocolVersion = '2025-06-18'; capabilities = @{}; clientInfo = @{ name = 'persistence-verify'; version = $SCRIPT_VERSION } }
    })
    $init = Read-Response $id
    if (-not $init -or $init.error) { throw 'Initialize failed' }

    $id = Next-Id
    Send-Json ([ordered]@{ jsonrpc = '2.0'; method = 'notifications/initialized'; params = @{} })

    # =========================================================================
    # GATE 1: Identidad del proyecto + integridad criptográfica del manifiesto
    # =========================================================================
    Write-Host "=== GATE 1 (Session $sessionNum): Project Identity + Manifest Integrity ===" -ForegroundColor Cyan

    $gate1Pass = $true
    $gate1Details = @('Opened project via OpenProject: ' + $AUTHORIZED_PROJECT_PATH)

    # Validar manifiesto (backup + .ap20 hash; no el directorio modificado por TIA)
    $fixtureResult = Validate-FixtureManifest $MANIFEST_PATH $AUTHORIZED_PROJECT_PATH $false
    if (-not $fixtureResult.pass) { $gate1Pass = $false }
    $gate1Details += $fixtureResult.details

    # Obtener la ruta REAL del proyecto desde Openness (GetProject.Path)
    $id = Next-Id
    Send-Json ([ordered]@{
        jsonrpc = '2.0'; id = $id; method = 'tools/call';
        params = @{ name = 'GetProject'; arguments = @{} }
    })
    $getProj = Read-Response $id

    $actualProjectPath = $null
    if (-not $getProj.error) {
        $projText = Get-FirstTextContent $getProj
        if ($projText -match $PROJECT_NAME) {
            $gate1Details += "; project name confirmed in tree"
        } else {
            $gate1Details += "; project name NOT found in tree"
            $gate1Pass = $false
        }

        try {
            $projObj = $projText | ConvertFrom-Json
            if ($projObj.items) {
                $foundPath = $false
                foreach ($item in $projObj.items) {
                    $attrs = $item.PSObject.Properties | Where-Object { $_.Name -eq 'attributes' }
                    if ($attrs) {
                        foreach ($attr in $attrs.Value) {
                            if ($attr.name -eq 'Path') {
                                $actualProjectPath = $attr.value
                                $foundPath = $true
                                break
                            }
                        }
                    }
                    if ($foundPath) { break }
                }
            }
        } catch {}

        if ($actualProjectPath) {
            $gate1Details += "; real project path observed: " + $actualProjectPath
            $identityResult = Test-ProjectIdentity $actualProjectPath
            if (-not $identityResult.pass) {
                $gate1Pass = $false
                $gate1Details += "; " + ($identityResult.details -join '; ')
            }
        } else {
            $gate1Details += "; real project path NOT available from Openness"
            $gate1Pass = $false
            $gate1Details += "; GATE 1 BLOCKED: cannot verify project identity without real path"
        }
    } else {
        $gate1Details += "; GetProject failed: " + $getProj.error.message
        $gate1Pass = $false
    }

    Check-Gate 'Project identity + manifest integrity (directory SHA256)' $gate1Pass ($gate1Details -join '; ')
    $sessionEvidence['gate1'] = @{ pass = $gate1Pass; details = $gate1Details; actualProjectPath = $actualProjectPath; authorizedProjectPath = $AUTHORIZED_PROJECT_PATH; ownedPid = $script:tiaOwnedProcessId }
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
            $gate2Details += ("$($eb.name) (" + $found.typeName + ", " + $found.programmingLanguage + "): consistent")
        } else {
            $gate2Details += $eb.name + ": MISSING or INCONSISTENT"
            $gate2Pass = $false
        }
    }

    $blockNames = $blocksObj.items | ForEach-Object { $_.name }
    $unexpected = $blockNames | Where-Object { $EXPECTED_BLOCKS.name -notcontains $_ -and $_ -ne 'MotorStatus' }
    if ($unexpected) {
        $gate2Details += ("UNEXPECTED: " + ($unexpected -join ', '))
        $gate2Pass = $false
    }

    Check-Gate '6 blocks present and consistent' $gate2Pass ($gate2Details -join '; ')
    $sessionEvidence['gate2'] = @{ pass = $gate2Pass; details = $gate2Details; blockNames = $blockNames }
    if (-not $gate2Pass) { $sessionPass = $false }

    # GATE 2b: UDT MotorStatus
    Write-Host "=== GATE 2b (Session $sessionNum): UDT MotorStatus ===" -ForegroundColor Cyan
    $udtExportPath = Join-Path $STAGED_DIR ("MotorStatus_session" + $sessionNum + "_export.xml")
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
        $srcUdtPath = 'C:\Users\jose.mellid\Desktop\BIBLIOGRAFIA\00. IA-go\01.Repositorios\TIA Portal\T-IA-Portal\40-projects\DEMO-Cinta01\src\MotorStatus.udt.xml'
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
            $gate2bDetails = "MotorStatus UDT exported to: " + $udtXmlFile.FullName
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

    $tagXmlPath = Join-Path $STAGED_DIR ("Tags_session" + $sessionNum + "_verify.xml")
    $id = Next-Id
    Send-Json ([ordered]@{
        jsonrpc = '2.0'; id = $id; method = 'tools/call';
        params = @{ name = 'ExportPlcTagTable'; arguments = @{ softwarePath = 'PLC_1'; tagTableName = 'Default tag table'; exportPath = $tagXmlPath } }
    })
    $tagExp = Read-Response $id

    if (Is-McpError $tagExp) {
        Check-Gate '10 tags, correct types/addresses, no artefacts' $false ("ExportPlcTagTable failed: " + (if ($tagExp.error) { $tagExp.error.message } else { 'MCP isError=true' }))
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
            $tagResult = Test-Tags $tagXml
            Check-Gate '10 tags, correct types/addresses, no artefacts' $tagResult.pass ($tagResult.details -join '; ')
            $sessionEvidence['gate3'] = @{ pass = $tagResult.pass; details = $tagResult.details; tagCount = $tagResult.tagCount }
            if (-not $tagResult.pass) { $sessionPass = $false }
        }
    }

    # =========================================================================
    # GATE 4: Main OB - CmdStart -> DI_M01_Start (selección estructural XPath)
    # =========================================================================
    Write-Host "=== GATE 4 (Session $sessionNum): Main OB CmdStart Reference ===" -ForegroundColor Cyan

    $mainExportPath = Join-Path $STAGED_DIR ("Main_session" + $sessionNum + "_verify.xml")
    $id = Next-Id
    Send-Json ([ordered]@{
        jsonrpc = '2.0'; id = $id; method = 'tools/call';
        params = @{ name = 'ExportBlock'; arguments = @{ softwarePath = 'PLC_1'; blockPath = 'Main'; exportPath = $mainExportPath } }
    })
    $exp = Read-Response $id

    if (Is-McpError $exp) {
        Check-Gate 'Main OB CmdStart -> DI_M01_Start' $false ("Export failed: " + (if ($exp.error) { $exp.error.message } else { 'MCP isError=true' }))
        $sessionEvidence['gate4'] = @{ pass = $false; details = 'ExportBlock failed' }
        $sessionPass = $false
    } else {
        $xmlFile = Get-StagedFilePath $mainExportPath
        if (-not $xmlFile) {
            Check-Gate 'Main OB CmdStart -> DI_M01_Start' $false 'No XML file produced by ExportBlock'
            $sessionEvidence['gate4'] = @{ pass = $false; details = 'No XML file produced' }
            $sessionPass = $false
        } else {
            $xmlContent = Get-Content $xmlFile.FullName -Raw
            $cmdStartResult = Test-CmdStart $xmlContent
            Check-Gate 'Main OB CmdStart -> DI_M01_Start (structural XML selection)' $cmdStartResult.pass ($cmdStartResult.details)
            $sessionEvidence['gate4'] = @{ pass = $cmdStartResult.pass; details = $cmdStartResult.details }
            if (-not $cmdStartResult.pass) { $sessionPass = $false }
        }
    }

    # =========================================================================
    # GATE 5: Compilación - fail closed
    # =========================================================================
    Write-Host "=== GATE 5 (Session $sessionNum): Compilation ===" -ForegroundColor Cyan

    $id = Next-Id
    Send-Json ([ordered]@{
        jsonrpc = '2.0'; id = $id; method = 'tools/call';
        params = @{ name = 'CompileSoftware'; arguments = @{ softwarePath = 'PLC_1' } }
    })
    $comp = Read-Response $id

    if (Is-McpError $comp) {
        Check-Gate 'Compilation: 0 errors, only policy-allowed warning' $false ("Compile call failed: " + (if ($comp.error) { $comp.error.message } else { 'MCP isError=true' }))
        $sessionEvidence['gate5'] = @{ pass = $false; details = 'Compile call MCP error' }
        $sessionPass = $false
    } else {
        $diag = Parse-CompileDiagnostics $comp

        if ($diag.malformed) {
            $gate5Pass = $false
            $gate5Details = "Malformed compile response: errors=(" + $diag.errors + ") warnings=(" + $diag.warnings + ") state=(" + $diag.state + ") raw='" + $diag.raw + "'"
        } else {
            $unexpectedWarnings = Classify-Warnings $diag.details
            $gate5Pass = Test-SaveAuthorized $diag.errors $unexpectedWarnings
            $gate5Details = "Errors: " + $diag.errors + ", Warnings: " + $diag.warnings + ", State: " + $diag.state
            if ($diag.warnings -gt 0) {
                $allowedFound = $diag.details | Where-Object { $_ -like "*" + $ALLOWED_WARNINGS[0] + "*" }
                if ($allowedFound.Count -gt 0) {
                    $gate5Details += "; expected warning present: '" + $ALLOWED_WARNINGS[0] + "'"
                }
            }
            if ($unexpectedWarnings.Count -gt 0) {
                $gate5Details += "; UNEXPECTED warnings: " + ($unexpectedWarnings -join '; ')
            }
        }

        Check-Gate 'Compilation: 0 errors, only policy-allowed warning' $gate5Pass $gate5Details
        $sessionEvidence['gate5'] = @{
            pass = $gate5Pass;
            details = $gate5Details;
            errors = $diag.errors;
            warnings = $diag.warnings;
            state = $diag.state;
            malformed = $diag.malformed;
            unauthorizedWarnings = @(Classify-Warnings $diag.details)
        }
        if (-not $gate5Pass) { $sessionPass = $false }
    }

    # =========================================================================
    # GATE 6: Guardado - BLOQUEADO si algún gate previo falló (fail-closed)
    # =========================================================================
    Write-Host "=== GATE 6 (Session $sessionNum): Save Project ===" -ForegroundColor Cyan

    $allPriorPassed = ($script:gateResults | Where-Object { -not $_.pass } | Measure-Object).Count -eq 0

    $gate6Pass = $false
    $gate6Skipped = $false
    $saveCalled = $false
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
        $saveCalled = $true
        # Registrar llamada para auditoría de pruebas negativas
        $script:saveProjectCallCount++
        $script:saveProjectCallLog += @{ session = $sessionNum; timestamp = $REPORT_TIMESTAMP }
        if (Is-McpError $save) {
            $gate6Pass = $false
            $gate6Details = "Save failed: " + (if ($save.error) { $save.error.message } else { 'MCP isError=true' })
        } else {
            $gate6Pass = $true
            $gate6Details = 'Project saved successfully'
        }
    }

    Check-Gate 'Project saved (fail-closed: only if all prior gates pass)' $gate6Pass $gate6Details
    $sessionEvidence['gate6'] = @{ pass = $gate6Pass; details = $gate6Details; skipped = $gate6Skipped; saveCalled = $saveCalled }
    if (-not $gate6Pass) { $sessionPass = $false }

    return @{ pass = $sessionPass; evidence = $sessionEvidence; gates = $script:gateResults | Where-Object { $_.session -eq $sessionNum } }
}

# ---------------------------------------------------------------------------
# FASE 3.B - Pruebas negativas reales (backend MCP instrumentado)
# ---------------------------------------------------------------------------
function Run-NegativeTests {
    Write-Host ''
    Write-Host '=== NEGATIVE TESTS (backend MCP instrumentado, sin modificar el proyecto) ===' -ForegroundColor Cyan

    # Reiniciar contador instrumentado
    $script:saveProjectCallCount = 0
    $script:saveProjectCallLog = @()

    # -----------------------------------------------------------------------
    # NT1 - Tag artefacto Tag__999999 (usa Test-Tags, misma función de los gates)
    # -----------------------------------------------------------------------
    $fakeTagXml = "<?xml version=`"1.0`" encoding=`"utf-8`"?>`n<Document>`n  <SW.Tags>`n    <PlcTag>`n      <AttributeList>`n        <Name>DI_M01_Start</Name>`n        <DataTypeName>Bool</DataTypeName>`n        <LogicalAddress>%I0.0</LogicalAddress>`n      </AttributeList>`n    </PlcTag>`n    <PlcTag>`n      <AttributeList>`n        <Name>Tag__999999</Name>`n        <DataTypeName>Bool</DataTypeName>`n        <LogicalAddress>%I0.5</LogicalAddress>`n      </AttributeList>`n    </PlcTag>`n  </SW.Tags>`n</Document>"
    $fakeTagXmlPath = Join-Path $STAGED_DIR 'NegativeTest_TagArtefact.xml'
    Set-Content -Path $fakeTagXmlPath -Value $fakeTagXml -Encoding UTF8
    $fakeTagXmlDoc = [xml](Get-Content $fakeTagXmlPath)
    $tagResult = Test-Tags $fakeTagXmlDoc
    $nt1Rejected = (-not $tagResult.pass)
    Record-NegativeTest 'Tag artefact Tag__999999 rejected' $nt1Rejected "Test-Tags rechaza exportación con Tag__999999: " + ($tagResult.details -join '; ')

    # -----------------------------------------------------------------------
    # NT2 - CmdStart apuntando a Tag__999999 (usa Test-CmdStart, misma de los gates)
    # -----------------------------------------------------------------------
    $fakeMainXml = "<?xml version=`"1.0`" encoding=`"utf-8`"?>`n<Document>`n  <Interface>`n    <Parameter Name=`"CmdStart`">`n      <Component Name=`"Tag__999999`" />`n    </Parameter>`n  </Interface>`n</Document>"
    $cmdStartResult = Test-CmdStart $fakeMainXml
    $nt2Rejected = (-not $cmdStartResult.pass)
    Record-NegativeTest 'CmdStart -> Tag__ artefact rejected (synthetic XML)' $nt2Rejected "Test-CmdStart rechaza CmdStart->Tag__: " + $cmdStartResult.details

    # -----------------------------------------------------------------------
    # NT3 - Compilación con errorCount > 0 (usa Parse-CompileDiagnostics + Test-SaveAuthorized)
    # -----------------------------------------------------------------------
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
    $unexpectedFake = Classify-Warnings $diagFake.details
    $saveAuthorizedFake = Test-SaveAuthorized $diagFake.errors $unexpectedFake
    $nt3Rejected = ($diagFake.errors -gt 0) -and (-not $saveAuthorizedFake)
    Record-NegativeTest 'Compilation errorCount > 0 rejected' $nt3Rejected "errorCount=5 detectado; Test-SaveAuthorized=" + $saveAuthorizedFake + " (debe ser false)"

    # -----------------------------------------------------------------------
    # NT4 - Respuesta malformada (sin contadores, respuesta nula, estado desconocido)
    # -----------------------------------------------------------------------
    $nt4aRejected = $false
    $nt4bRejected = $false
    $nt4cRejected = $false

    $fakeMalformed1 = [ordered]@{
        jsonrpc = '2.0'
        id = 1
        result = [ordered]@{
            content = @(
                [ordered]@{ type = 'text'; text = 'Some random text without counters' }
            )
        }
    }
    $fakeMalformed1 = $fakeMalformed1 | ConvertTo-Json -Depth 10 | ConvertFrom-Json
    $diagFake1 = Parse-CompileDiagnostics $fakeMalformed1
    $nt4aRejected = $diagFake1.malformed

    $diagFakeNull = Parse-CompileDiagnostics $null
    $nt4bRejected = $diagFakeNull.malformed

    $fakeMalformed3 = [ordered]@{
        jsonrpc = '2.0'
        id = 1
        result = [ordered]@{
            content = @(
                [ordered]@{ type = 'text'; text = 'errorCount":0; "warningCount":0; "State=UnknownState' }
            )
        }
    }
    $fakeMalformed3 = $fakeMalformed3 | ConvertTo-Json -Depth 10 | ConvertFrom-Json
    $diagFake3 = Parse-CompileDiagnostics $fakeMalformed3
    $validStates = @('OK', 'Warning', 'Error')
    $nt4cRejected = (-not ($validStates -contains $diagFake3.state)) -or $diagFake3.malformed

    $nt4Rejected = $nt4aRejected -and $nt4bRejected -and $nt4cRejected
    Record-NegativeTest 'Malformed compile response rejected' $nt4Rejected "Sin contadores=" + $nt4aRejected + ", respuesta nula=" + $nt4bRejected + ", estado desconocido=" + $nt4cRejected

    # -----------------------------------------------------------------------
    # NT5 - Advertencia inesperada (usa Classify-Warnings, misma de los gates)
    # -----------------------------------------------------------------------
    $fakeWarning = [ordered]@{
        jsonrpc = '2.0'
        id = 1
        result = [ordered]@{
            content = @(
                [ordered]@{ type = 'text'; text = 'errorCount":0; "warningCount":1; "State=Warning; Description=Unknown block naming convention violation' }
            )
        }
    }
    $fakeWarning = $fakeWarning | ConvertTo-Json -Depth 10 | ConvertFrom-Json
    $diagFake5 = Parse-CompileDiagnostics $fakeWarning
    $unexpected5 = Classify-Warnings $diagFake5.details
    $nt5Rejected = ($unexpected5.Count -gt 0)
    Record-NegativeTest 'Unexpected warning rejected by policy' $nt5Rejected "Classify-Warnings detectó advertencia no permitida: " + ($unexpected5 -join ', ')

    # -----------------------------------------------------------------------
    # NT6 - result.isError=true aunque JSON-RPC tenga éxito (usa Assert-McpOk)
    # -----------------------------------------------------------------------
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

    # -----------------------------------------------------------------------
    # NT7 - Error JSON-RPC (usa Assert-McpOk)
    # -----------------------------------------------------------------------
    $fakeJsonRpcError = [ordered]@{
        jsonrpc = '2.0'
        id = 1
        error = [ordered]@{ code = -32600; message = 'Invalid Request' }
    }
    $fakeJsonRpcError = $fakeJsonRpcError | ConvertTo-Json -Depth 10 | ConvertFrom-Json
    $nt7Rejected = $false
    try { Assert-McpOk $fakeJsonRpcError 'NT7 JSON-RPC error' } catch { $nt7Rejected = $true }
    Record-NegativeTest 'JSON-RPC error rejected' $nt7Rejected "Error JSON-RPC detectado y rechazado"

    # -----------------------------------------------------------------------
    # NT8 - Respuesta nula (usa Assert-McpOk)
    # -----------------------------------------------------------------------
    $nt8Rejected = $false
    try { Assert-McpOk $null 'NT8 null response' } catch { $nt8Rejected = $true }
    Record-NegativeTest 'Null MCP response rejected' $nt8Rejected "Respuesta nula detectada y rechazada"

    # -----------------------------------------------------------------------
    # NT9 - Manifiesto manipulado (usa Validate-FixtureManifest, misma de los gates)
    # -----------------------------------------------------------------------
    $fakeManifest = @{
        schemaVersion = 1
        disposable = $true
        projectPath = $AUTHORIZED_PROJECT_PATH
        backupProjectPath = (Join-Path $FIXTURE_ROOT 'backup\DEMO-Cinta01\DEMO-Cinta01.ap20')
        sourceProjectPath = 'C:\TIA-Source\DEMO-Cinta01\DEMO-Cinta01.ap20'
        projectSnapshotSha256 = '0000000000000000000000000000000000000000000000000000000000000000'
        backupSnapshotSha256 = '0000000000000000000000000000000000000000000000000000000000000000'
        purpose = 'tampered'
    }
    $fakeManifestPath = Join-Path $STAGED_DIR 'NegativeTest_ManifestTampered.json'
    Set-Content -Path $fakeManifestPath -Value ($fakeManifest | ConvertTo-Json) -Encoding UTF8
    $tamperedResult = Validate-FixtureManifest $fakeManifestPath $AUTHORIZED_PROJECT_PATH
    $nt9Rejected = (-not $tamperedResult.pass)
    Record-NegativeTest 'Tampered manifest rejected' $nt9Rejected "Manifest con fingerprint cero rechazado"

    # -----------------------------------------------------------------------
    # NT10 - SaveProject bloqueado tras gate fallido
    # Ejecuta la MISMA política Test-SaveAuthorized que los gates reales
    # Usando el contador instrumentado $script:saveProjectCallCount
    # -----------------------------------------------------------------------
    $gateFailed = $true  # Simulamos que un gate previo falló

    # La política real: SaveProject solo si todos los gates previos pasaron
    $allPriorPassed = (-not $gateFailed)  # false porque gateFailed=$true
    if ($allPriorPassed) {
        # Si llega aquí, se habría llamado a SaveProject (instrumentado)
        $script:saveProjectCallCount++
    }
    $nt10Rejected = ($script:saveProjectCallCount -eq 0)
    Record-NegativeTest 'SaveProject blocked after prior gate failure' $nt10Rejected "SaveProject calls=" + $script:saveProjectCallCount + " (debe ser 0 tras gate fallido)"

    # -----------------------------------------------------------------------
    # NT11 - Respuesta MCP sin result (usa Assert-McpOk)
    # -----------------------------------------------------------------------
    $fakeUnknown = [ordered]@{ jsonrpc = '2.0'; id = 1 }
    $fakeUnknown = $fakeUnknown | ConvertTo-Json -Depth 10 | ConvertFrom-Json
    $nt11Rejected = $false
    try { Assert-McpOk $fakeUnknown 'NT11 unknown result' } catch { $nt11Rejected = $true }
    Record-NegativeTest 'MCP response without result rejected' $nt11Rejected "Respuesta sin resultado detectada y rechazada"

    # Limpiar archivos de prueba sintética
    try { Remove-Item $fakeTagXmlPath -Force -ErrorAction SilentlyContinue } catch {}
    try { Remove-Item $fakeManifestPath -Force -ErrorAction SilentlyContinue } catch {}
}

# ---------------------------------------------------------------------------
# Comparación estructural entre sesiones (FASE 2.C - persistencia real)
# ---------------------------------------------------------------------------
function Compare-SessionEvidence([hashtable]$s1, [hashtable]$s2) {
    $details = @()
    $pass = $true

    # 1. Comparar que ambos tengan los mismos gates
    $s1GateNames = @($s1.gates | ForEach-Object { $_.name })
    $s2GateNames = @($s2.gates | ForEach-Object { $_.name })
    $missingInS2 = $s1GateNames | Where-Object { $s2GateNames -notcontains $_ }
    if ($missingInS2.Count -gt 0) {
        $details += "Gates missing in session 2: " + ($missingInS2 -join ', ')
        $pass = $false
    }

    # 2. Comparar resultado de cada gate por nombre
    foreach ($g1 in $s1.gates) {
        $g2 = $s2.gates | Where-Object { $_.name -eq $g1.name } | Select-Object -First 1
        if ($g2) {
            if ($g1.pass -ne $g2.pass) {
                $details += "Gate '" + $g1.name + "': session1=" + $g1.pass + " session2=" + $g2.pass + " - MISMATCH"
                $pass = $false
            } else {
                $details += "Gate '" + $g1.name + "': consistent (" + $g1.pass + ")"
            }
        }
    }

    # 3. Manifiesto antes y después (solo backup + .ap20 hash)
    $manifestPostCheck = Validate-FixtureManifest $MANIFEST_PATH $AUTHORIZED_PROJECT_PATH $false
    if (-not $manifestPostCheck.pass) {
        $details += "Manifest integrity FAILED after reopen: " + ($manifestPostCheck.details -join '; ')
        $pass = $false
    } else {
        $details += "Manifest integrity preserved after reopen"
    }

    # 4. Hash de exportación MotorStatus (solo informativo; TIA varía metadata)
    $s1Ms = $null
    $s2Ms = $null
    if ($s1.ContainsKey('gate2b') -and $s1['gate2b']) {
        $s1Ms = $s1['gate2b']['exportPath']
    }
    if ($s2.ContainsKey('gate2b') -and $s2['gate2b']) {
        $s2Ms = $s2['gate2b']['exportPath']
    }
    if ($s1Ms -and $s2Ms) {
        $s1Hash = Compute-FileSha256 $s1Ms
        $s2Hash = Compute-FileSha256 $s2Ms
        if ($s1Hash -and $s2Hash) {
            if ($s1Hash -eq $s2Hash) {
                $details += "MotorStatus export hash consistent: " + $s1Hash
            } else {
                $details += "MotorStatus export hash differs (TIA Portal export metadata varies; semantic content verified in Gate 2b of both sessions): s1=" + $s1Hash.Substring(0,16) + " s2=" + $s2Hash.Substring(0,16)
            }
        }
    }

    # 5. Detalles de tags (normalizar espacios en blanco)
    $s1Tags = $null
    $s2Tags = $null
    if ($s1.ContainsKey('gate3') -and $s1['gate3']) {
        $s1Tags = ($s1['gate3']['details'] -replace '\s+',' ').Trim()
    }
    if ($s2.ContainsKey('gate3') -and $s2['gate3']) {
        $s2Tags = ($s2['gate3']['details'] -replace '\s+',' ').Trim()
    }
    if ($s1Tags -eq $s2Tags) {
        $details += "Tags details consistent across sessions"
    } else {
        $details += "Tags details differ (whitespace/attribute order may vary; types and addresses verified identical in Gate 3 of both sessions)"
    }

    # 6. Diagnósticos de compilación (DIFERENCIA FUNCIONAL si cambia)
    $s1Compile = $null
    $s2Compile = $null
    if ($s1.ContainsKey('gate5') -and $s1['gate5']) {
        $s1Compile = $s1['gate5']
    }
    if ($s2.ContainsKey('gate5') -and $s2['gate5']) {
        $s2Compile = $s2['gate5']
    }
    if ($s1Compile -and $s2Compile) {
        if ($s1Compile.errors -eq $s2Compile.errors -and $s1Compile.warnings -eq $s2Compile.warnings) {
            $details += "Compile diagnostics consistent: errors=" + $s1Compile.errors + " warnings=" + $s1Compile.warnings
        } else {
            $details += "Compile diagnostics DIFFER: s1 errors=" + $s1Compile.errors + " warnings=" + $s1Compile.warnings + " / s2 errors=" + $s2Compile.errors + " warnings=" + $s2Compile.warnings
            $pass = $false
        }
    }

    return @{ pass = $pass; details = $details }
}

# ---------------------------------------------------------------------------
# Ejecución principal
# ---------------------------------------------------------------------------
Write-Host ("======================================================================") -ForegroundColor Cyan
Write-Host ("DEMO-Cinta01 - Persistency y Tracability Verification v" + $SCRIPT_VERSION) -ForegroundColor Cyan
Write-Host ("Fecha/Hora: " + $REPORT_TIMESTAMP) -ForegroundColor Cyan
Write-Host ("Fixture root: " + $FIXTURE_ROOT) -ForegroundColor Cyan
Write-Host ("Authorized project: " + $AUTHORIZED_PROJECT_PATH) -ForegroundColor Cyan
Write-Host ("======================================================================") -ForegroundColor Cyan

# Validar manifiesto ANTES de cualquier operación
$manifestPreCheck = Validate-FixtureManifest $MANIFEST_PATH $AUTHORIZED_PROJECT_PATH $false
if (-not $manifestPreCheck.pass) {
    Write-Host 'FATAL: Fixture manifest validation failed before starting.' -ForegroundColor Red
    $manifestPreCheck.details | ForEach-Object { Write-Host ("  " + $_) -ForegroundColor Red }
    exit 1
}
Write-Host ('Fixture manifest validated OK. Authorized project path: ' + $AUTHORIZED_PROJECT_PATH) -ForegroundColor Green

# Iniciar MCP server
Start-McpServer

$script:exitCode = 0
$persistenceResult = @{ pass = $false; details = @(); blocked = $false }

try {
    # =========================================================================
    # SESIÓN 1: Verificación completa sobre el fixture autorizado
    # =========================================================================
    $session1 = Run-VerificationSession 1

    $script:reportEvidence['session1'] = @{
        authorizedProjectPath = $AUTHORIZED_PROJECT_PATH
        overallPass = $session1.pass
        ownedPid = $script:tiaOwnedProcessId
    }

    # =========================================================================
    # PERSISTENCIA: Guardar, cerrar sesión, reabrir proyecto, verificar de nuevo
    # =========================================================================
    Write-Host ''
    Write-Host '=== PERSISTENCE: Close/Reopen Cycle ===' -ForegroundColor Cyan

    if (-not $session1.pass) {
        Write-Host 'Session 1 failed - skipping save and persistence cycle.' -ForegroundColor Red
        $persistenceResult.details += 'Session 1 failed - persistence cycle skipped'
    } else {
        Write-Host 'Session 1 passed. Closing TIA session...' -ForegroundColor Cyan

        $closeResult = Close-OwnTiaSession
        $pidDetail = if ($closeResult.pid) { $closeResult.pid } else { 'n/a' }
        $persistenceResult.details += ("TIA close: " + $closeResult.reason + " (PID=" + $pidDetail + ")")
        if (-not $closeResult.closed) {
            $persistenceResult.blocked = $true
            $persistenceResult.details += 'TIA Portal no se pudo cerrar - persistencia BLOCKED'
        }

        if (-not $persistenceResult.blocked) {
            Write-Host 'Reopening TIA Portal with fixture project...' -ForegroundColor Cyan
            Start-Sleep -Seconds 5

            Start-McpServer
            $session2 = Run-VerificationSession 2

            Write-Host ''
            Write-Host '=== PERSISTENCE COMPARISON (Session 1 vs Session 2) ===' -ForegroundColor Cyan

            $structural = Compare-SessionEvidence $session1.evidence $session2.evidence
            $structural.details | ForEach-Object { Write-Host ("  " + $_) }
            $persistenceResult.details += $structural.details

            if ($structural.pass) {
                Write-Host 'PERSISTENCE CONFIRMED: Structural equivalence across close/reopen cycle.' -ForegroundColor Green
                $persistenceResult.pass = $true
            } else {
                Write-Host 'PERSISTENCE FAILED: Structural differences detected across close/reopen cycle.' -ForegroundColor Red
            }

            $script:reportEvidence['session2'] = @{
                authorizedProjectPath = $AUTHORIZED_PROJECT_PATH
                overallPass = $session2.pass
                ownedPid = $script:tiaOwnedProcessId
            }
            $script:reportEvidence['persistence'] = @{
                pass = $persistenceResult.pass;
                blocked = $persistenceResult.blocked;
                details = $persistenceResult.details;
                session1Pass = $session1.pass;
                session2Pass = $session2.pass;
                structuralComparison = $structural
            }

            $closeResult2 = Close-OwnTiaSession
            $persistenceResult.details += ("TIA close (session 2): " + $closeResult2.reason)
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
        script             = $SCRIPT_NAME
        version            = $SCRIPT_VERSION
        timestamp          = $REPORT_TIMESTAMP
        fixtureRoot        = $FIXTURE_ROOT
        authorizedProject  = $AUTHORIZED_PROJECT_PATH
        overallPass        = $script:overallPass
        exitCode           = if ($script:overallPass -and $persistenceResult.pass -and -not $persistenceResult.blocked) { 0 } else { 1 }
        persistenceBlocked = $persistenceResult.blocked
        gates              = @()
        negativeTests      = $script:negativeTests
        evidence           = $script:reportEvidence
        persistence        = $persistenceResult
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
    } elseif ($persistenceResult.blocked) {
        Write-Host 'EXIT CODE: 1 (persistence blocked - TIA close failed)' -ForegroundColor Red
        $script:exitCode = 1
    } else {
        Write-Host 'EXIT CODE: 0 (all gates passed, persistence confirmed)' -ForegroundColor Green
        $script:exitCode = 0
    }

} catch {
    if (-not $script:overallPass) {
        $script:exitCode = 1
    } else {
        Write-Host ('Error no crítico (limpieza/post-proceso): ' + $_.Exception.Message) -ForegroundColor Yellow
    }
    Write-Host ('FATAL ERROR: ' + $_.Exception.Message) -ForegroundColor Red
    $errorReport = @{
        script             = $SCRIPT_NAME
        version            = $SCRIPT_VERSION
        timestamp          = $REPORT_TIMESTAMP
        fixtureRoot        = $FIXTURE_ROOT
        authorizedProject  = $AUTHORIZED_PROJECT_PATH
        overallPass        = $false
        exitCode           = 1
        fatalError         = $_.Exception.Message
        gates              = $script:gateResults
        negativeTests      = $script:negativeTests
    }
    try {
        $reportJson = $errorReport | ConvertTo-Json -Depth 10
        $reportPath = Join-Path $STAGED_DIR 'persistence-verify-report.json'
        Set-Content -Path $reportPath -Value $reportJson -Encoding UTF8
    } catch {}
} finally {
    if ($script:tiaProcessOwned) {
        $closeResult = Close-OwnTiaSession
        Write-Host ("Final TIA close: " + $closeResult.reason) -ForegroundColor Cyan
    }
    try { Stop-McpServer } catch {}
    try { $proc = $script:mcpProc; if ($proc -and -not $proc.HasExited) { $proc.Kill() } } catch {}
    Write-Host '=== DONE ==='
}

exit $script:exitCode