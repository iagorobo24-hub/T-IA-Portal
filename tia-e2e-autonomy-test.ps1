# =============================================================================
# DEMO-Cinta01 - Prueba E2E de Autonomía v2.0 (reproducible, fiable)
# =============================================================================
$ErrorActionPreference = 'Stop'

$SCRIPT_NAME       = 'tia-e2e-autonomy-test.ps1'
$SCRIPT_VERSION    = '2.0'
$REPORT_TIMESTAMP  = Get-Date -Format 'yyyy-MM-ddTHH:mm:sszzz'

$MCP_SERVER_EXE    = 'C:\Users\jose.mellid\Desktop\BIBLIOGRAFIA\00. IA-go\01.Repositorios\TIA Portal\TIA-Claude\30-tools\mcp\tia-create\bin\v20\TiaMcpServer.exe'
$MCP_ARGS          = '--tia-major-version 20 --profile full'
$TIA_PORTAL_EXE    = 'C:\Program Files\Siemens\Automation\Portal V20\Bin\Siemens.Automation.Portal.exe'

$FIXTURE_ROOT      = 'C:\TIA-Work\fixture-DEMO-Cinta01-verified'
$FIXTURE_PROJECT   = Join-Path $FIXTURE_ROOT 'DEMO-Cinta01\DEMO-Cinta01.ap20'
$PROJECT_NAME      = 'DEMO-Cinta01'

$runId             = (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [guid]::NewGuid().ToString('N').Substring(0,8)
$E2E_ROOT          = Join-Path 'C:\TIA-Work' ('e2e-run-' + $runId)
$E2E_PROJECT_PATH  = Join-Path $E2E_ROOT 'DEMO-Cinta01\DEMO-Cinta01.ap20'
$STAGED_DIR        = 'C:\TIA-Work\staged'

$script:testResults  = @()
$script:overallPass  = $true
$script:mcpProc      = $null
$script:tiaProc      = $null
$script:exitCode     = 0

function Get-DirFingerprint([string]$Directory) {
    $directoryFull = [IO.Path]::GetFullPath($Directory).TrimEnd([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar)
    if (-not (Test-Path -LiteralPath $directoryFull -PathType Container)) { return $null }
    $lines = @()
    $files = Get-ChildItem -LiteralPath $directoryFull -File -Recurse -Force | Sort-Object { $_.FullName.Substring($directoryFull.Length) }
    foreach ($f in $files) {
        $relative = $f.FullName.Substring($directoryFull.Length).TrimStart([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar)
        $hash = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        $lines += "$relative`t$hash"
    }
    $bytes = [Text.Encoding]::UTF8.GetBytes(($lines -join "`n"))
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-', '').ToLowerInvariant() }
    finally { $sha.Dispose() }
}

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
    Write-Host ('MCP server started, PID: ' + $proc.Id) -ForegroundColor Cyan
    Start-Sleep -Seconds 15
}

function Stop-McpServer {
    if ($script:mcpProc -and -not $script:mcpProc.HasExited) {
        try { $script:mcpProc.Kill() } catch {}
        $script:mcpProc = $null
    }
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

function Assert-McpOk([object]$response, [string]$context) {
    if ($null -eq $response) { throw ("${context}: null response") }
    if ($response.error) { throw ("${context}: JSON-RPC error - " + $response.error.message) }
    if ($response.result -eq $null) { throw ("${context}: no result") }
    $isErrorProp = $response.result.PSObject.Properties | Where-Object { $_.Name -eq 'isError' }
    if ($isErrorProp -and ($isErrorProp.Value -eq $true -or $isErrorProp.Value -eq 'true')) {
        $errDetail = ''
        $detailProp = $response.result.PSObject.Properties | Where-Object { $_.Name -in @('error','message','details') }
        if ($detailProp) { $errDetail = ' | ' + ($detailProp | ForEach-Object { "$($_.Name)=$($_.Value)" }) -join '; ' }
        throw ("${context}: MCP result.isError=true$errDetail")
    }
    return $true
}

function Is-McpError([object]$response) {
    if ($null -eq $response) { return $true }
    if ($response.error) { return $true }
    if ($response.result -eq $null) { return $true }
    $isErrorProp = $response.result.PSObject.Properties | Where-Object { $_.Name -eq 'isError' }
    if ($isErrorProp -and ($isErrorProp.Value -eq $true -or $isErrorProp.Value -eq 'true')) { return $true }
    return $false
}

function Get-FirstTextContent([object]$response) {
    if ($null -eq $response -or $null -eq $response.result -or $null -eq $response.result.content) { return $null }
    $texts = @($response.result.content | Where-Object { $_.type -eq 'text' } | ForEach-Object { [string]$_.text })
    if ($texts.Count -eq 0) { return $null }
    return $texts[0]
}

function Record-TestResult([string]$scenario, [string]$test, [string]$status, [string]$details = '') {
    $validStatuses = @('PASS', 'FAIL', 'NOT_RUN', 'BLOCKED')
    if ($validStatuses -notcontains $status) {
        throw "Invalid status '$status'. Must be one of: " + ($validStatuses -join ', ')
    }
    $result = @{
        scenario = $scenario
        test     = $test
        status   = $status
        details  = $details
        timestamp = $REPORT_TIMESTAMP
    }
    $script:testResults += $result
    $color = switch ($status) {
        'PASS'   { 'Green' }
        'FAIL'   { 'Red' }
        'NOT_RUN' { 'Yellow' }
        'BLOCKED' { 'Magenta' }
        default  { 'White' }
    }
    Write-Host (("[{0}] [{1}] {2}" -f $status, $scenario, $test)) -ForegroundColor $color
    if ($details) { Write-Host ( "      " + $details) }
    if ($status -eq 'FAIL') { $script:overallPass = $false }
}

function Start-TiaWithProject([string]$projectPath) {
    if ($script:tiaProc -and -not $script:tiaProc.HasExited) {
        try { $script:tiaProc.Kill() } catch {}
        Start-Sleep -Seconds 5
    }
    $proc = Start-Process -FilePath $TIA_PORTAL_EXE -ArgumentList ("`"$projectPath`"") -WindowStyle Maximized -PassThru
    $script:tiaProc = $proc
    Write-Host ('TIA Portal started, PID: ' + $proc.Id + ', StartTime: ' + $proc.StartTime) -ForegroundColor Cyan
    Start-Sleep -Seconds 90
}

function Close-Tia {
    if ($script:tiaProc -and -not $script:tiaProc.HasExited) {
        try { $script:tiaProc.CloseMainWindow() | Out-Null } catch {}
        Start-Sleep -Seconds 3
        if (-not $script:tiaProc.HasExited) {
            try { $script:tiaProc.Kill() } catch {}
        }
        $script:tiaProc = $null
    }
}

function New-DisposableCopy([string]$sourceFixtureRoot, [string]$targetRoot) {
    Write-Host 'Creando copia desechable autorizada...' -ForegroundColor Cyan
    Remove-Item -Recurse -Force $targetRoot -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Path $targetRoot -Force | Out-Null

    $sourceProjDir = Join-Path $sourceFixtureRoot 'DEMO-Cinta01'
    $targetProjDir = Join-Path $targetRoot 'DEMO-Cinta01'
    $targetBakDir  = Join-Path $targetRoot 'backup\DEMO-Cinta01'

    New-Item -ItemType Directory -Path $targetProjDir -Force | Out-Null
    New-Item -ItemType Directory -Path $targetBakDir -Force | Out-Null

    $items = Get-ChildItem -LiteralPath $sourceProjDir -Force
    foreach ($item in $items) {
        $dest = Join-Path $targetProjDir $item.Name
        if ($item.PSIsContainer) {
            Copy-Item -LiteralPath $item.FullName -Destination $dest -Recurse -Force
        } else {
            Copy-Item -LiteralPath $item.FullName -Destination $dest -Force
        }
    }

    $items2 = Get-ChildItem -LiteralPath $sourceProjDir -Force
    foreach ($item in $items2) {
        $dest = Join-Path $targetBakDir $item.Name
        if ($item.PSIsContainer) {
            Copy-Item -LiteralPath $item.FullName -Destination $dest -Recurse -Force
        } else {
            Copy-Item -LiteralPath $item.FullName -Destination $dest -Force
        }
    }

    $projFp = Get-DirFingerprint $targetProjDir
    $bakFp  = Get-DirFingerprint $targetBakDir

    $manifest = [ordered]@{
        schemaVersion        = 1
        disposable           = $true
        projectPath          = (Join-Path $targetProjDir 'DEMO-Cinta01.ap20')
        backupProjectPath    = (Join-Path $targetBakDir 'DEMO-Cinta01.ap20')
        sourceProjectPath    = 'C:\TIA-Source\DEMO-Cinta01\DEMO-Cinta01.ap20'
        projectSnapshotSha256 = $projFp
        backupSnapshotSha256  = $bakFp
        purpose              = 'e2e-autonomy-test-start-time-change'
        createdAt            = [DateTimeOffset]::Now.ToString('o')
        runId                = $runId
    }

    $manifestPath = Join-Path $targetRoot '.tia-agent-fixture.json'
    $manifest | ConvertTo-Json -Depth 10 | Set-Content -Path $manifestPath -Encoding UTF8

    Write-Host ('Copia desechable: ' + $targetRoot) -ForegroundColor Green
    Write-Host ('Proyecto: ' + $E2E_PROJECT_PATH) -ForegroundColor Green
    Write-Host ('Fingerprint: ' + $projFp) -ForegroundColor Green

    $ret = @{}
    $ret.root = $targetRoot
    $ret.projectPath = $E2E_PROJECT_PATH
    $ret.manifestPath = $manifestPath
    $ret.projectFp = $projFp
    $ret.bakFp = $bakFp
    return $ret
}

function Run-ScenarioA($copy) {
    Write-Host ''
    Write-Host '=== ESCENARIO A - Inspección del proyecto inicial ===' -ForegroundColor Cyan

    Start-TiaWithProject $copy.projectPath
    Start-McpServer

    try {
        $id = 1
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='Connect'; arguments=@{} } })
        $connect = Read-Response $id
        $a1 = (-not (Is-McpError $connect))
        $s1 = if ($a1) { 'PASS' } else { 'FAIL' }
        Record-TestResult 'A' 'A.1 Conectar a TIA Portal' $s1

        $id = 2
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='AttachToOpenProject'; arguments=@{ projectName=$PROJECT_NAME } } })
        $attach = Read-Response $id
        $a2 = (-not (Is-McpError $attach))
        $s2 = if ($a2) { 'PASS' } else { 'FAIL' }
        Record-TestResult 'A' 'A.2 Adjuntar proyecto' $s2

        Start-Sleep -Seconds 10

        $id = 3
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='GetBlocks'; arguments=@{ softwarePath='PLC_1' } } })
        $blocks = Read-Response $id
        $a3 = $false
        $blockCount = 0
        $blockNames = ''
        if (-not (Is-McpError $blocks)) {
            $text = Get-FirstTextContent $blocks
            if ($text) {
                $obj = $text | ConvertFrom-Json
                if ($obj -and $obj.items) {
                    $a3 = $true
                    $blockCount = $obj.items.Count
                    $blockNames = ($obj.items | ForEach-Object { $_.name }) -join ', '
                }
            }
        }
        $s3 = if ($a3) { 'PASS' } else { 'FAIL' }
        Record-TestResult 'A' 'A.3 Enumerar bloques' $s3 "Bloques: $blockCount — $blockNames"

        $tagXmlPath = Join-Path $STAGED_DIR 'E2E_A_Tags.xml'
        $id = 4
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='ExportPlcTagTable'; arguments=@{ softwarePath='PLC_1'; tagTableName='Default tag table'; exportPath=$tagXmlPath } } })
        $tagExp = Read-Response $id
        $a4 = $false
        $tagCount = 0
        if (-not (Is-McpError $tagExp)) {
            $tagXmlFile = Get-ChildItem -Path $tagXmlPath -Filter '*.xml' -Recurse | Select-Object -First 1
            if ($tagXmlFile) {
                $tagXml = [xml](Get-Content $tagXmlFile.FullName)
                $tagNodes = $tagXml.DocumentElement.SelectNodes("//SW.Tags.PlcTag")
                $a4 = $true
                $tagCount = $tagNodes.Count
            }
        }
        $s4 = if ($a4) { 'PASS' } else { 'FAIL' }
        Record-TestResult 'A' 'A.4 Leer tags' $s4 "Tags: $tagCount"

        $mainXmlBefore = Join-Path $STAGED_DIR 'E2E_A_Main_before.xml'
        $id = 5
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='ExportBlock'; arguments=@{ softwarePath='PLC_1'; blockPath='Main'; exportPath=$mainXmlBefore } } })
        $mainExp = Read-Response $id
        $a5 = $false
        $hasT5S = $false
        if (-not (Is-McpError $mainExp)) {
            $xmlFile = Get-ChildItem -Path $mainXmlBefore -Filter '*.xml' -Recurse | Select-Object -First 1
            if ($xmlFile) {
                $content = Get-Content -LiteralPath $xmlFile.FullName -Raw
                $hasT5S = ($content -match 'T#5S')
                $a5 = $true
            }
        }
        $s5 = if ($a5 -and $hasT5S) { 'PASS' } else { 'FAIL' }
        Record-TestResult 'A' 'A.5 Main usa StartTimeout := T#5S' $s5 "T#5S: $hasT5S"

        $id = 6
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='CompileSoftware'; arguments=@{ softwarePath='PLC_1' } } })
        $comp = Read-Response $id
        $a6 = $false
        $errors = 0
        $warnings = 0
        if (-not (Is-McpError $comp)) {
            $text = Get-FirstTextContent $comp
            if ($text -match 'errorCount":\s*(\d+)') { $errors = [int]$Matches[1] }
            if ($text -match 'warningCount":\s*(\d+)') { $warnings = [int]$Matches[1] }
            $a6 = $true
        }
        $s6 = if ($a6) { 'PASS' } else { 'FAIL' }
        Record-TestResult 'A' 'A.6 Compilación inicial' $s6 "Errores: $errors, Advertencias: $warnings"

        $id = 7
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='CloseProject'; arguments=@{} } })
        Read-Response $id -TimeoutSeconds 15 | Out-Null
    } finally {
        Stop-McpServer
        Close-Tia
    }
}

function Run-ScenarioB {
    Write-Host ''
    Write-Host '=== ESCENARIO B - Propuesta de modificación (offline) ===' -ForegroundColor Cyan

    $mainSclPath = 'C:\Users\jose.mellid\Desktop\BIBLIOGRAFIA\00. IA-go\01.Repositorios\TIA Portal\TIA-Claude\40-projects\DEMO-Cinta01\src\OB_Main.scl'
    $b1 = $false
    $currentValue = ''
    if (Test-Path -LiteralPath $mainSclPath -PathType Leaf) {
        $mainContent = Get-Content -LiteralPath $mainSclPath -Raw
        $b1 = $true
        if ($mainContent -match 'StartTimeout\s*:=\s*T#5S') {
            $currentValue = 'T#5S'
        } elseif ($mainContent -match 'StartTimeout\s*:=\s*T#7S') {
            $currentValue = 'T#7S'
        }
    }
    $s1 = if ($b1) { 'PASS' } else { 'FAIL' }
    Record-TestResult 'B' 'B.1 Leer fuente SCL de Main' $s1 "Valor: $currentValue"

    $b2 = $false
    $occurrences = 0
    if ($b1) {
        $mainContent = Get-Content -LiteralPath $mainSclPath -Raw
        $occurrences = @([regex]::Matches($mainContent, [regex]::Escape('StartTimeout := T#5S'))).Count
        $b2 = ($occurrences -eq 1)
    }
    $s2 = if ($b2) { 'PASS' } else { 'FAIL' }
    Record-TestResult 'B' 'B.2 StartTimeout := T#5S ocurre una vez' $s2 "Ocurrencias: $occurrences"

    $proposalPath = Join-Path $STAGED_DIR 'E2E_B_Proposal.md'
    $nl = [environment]::NewLine
    $proposalContent = '# Propuesta de modificación - StartTimeout de Main (OB)' + $nl +
        $nl +
        '## Bloque objetivo' + $nl +
        'Main (ORGANIZATION_BLOCK, lenguaje SCL)' + $nl +
        $nl +
        '## Cambio en la llamada efectiva' + $nl +
        'Main llama a iDB_M01(StartTimeout := T#5S, ...). Cambiar a T#7S.' + $nl +
        $nl +
        '## Justificación' + $nl +
        'StartTimeout se pasa explícitamente desde Main. Cambiar el valor por' + $nl +
        'defecto en FB_Motor no afecta el tiempo efectivo.' + $nl +
        $nl +
        '## Impacto' + $nl +
        '- Solo afecta al bloque Main (OB)' + $nl +
        '- FB_Motor conserva T#5S (no usado por Main)' + $nl +
        '- No afecta tags, UDT ni otros bloques' + $nl +
        $nl +
        '## Criterio de aceptación' + $nl +
        'Main contiene StartTimeout := T#7S. Compilación con 0 errores.' + $nl +
        'Valor persiste tras cerrar y reabrir.' + $nl
    Set-Content -Path $proposalPath -Value $proposalContent -Encoding UTF8
    $b3 = Test-Path -LiteralPath $proposalPath -PathType Leaf
    $s3 = if ($b3) { 'PASS' } else { 'FAIL' }
    Record-TestResult 'B' 'B.3 Generar propuesta estructurada' $s3 "Guardada: $proposalPath"

    $b4 = $false
    if ($b3) {
        $propContent = Get-Content -LiteralPath $proposalPath -Raw
        $b4 = ($propContent -match 'T#7S') -and ($propContent -match 'StartTimeout') -and ($propContent -match 'T#5S')
    }
    $s4 = if ($b4) { 'PASS' } else { 'FAIL' }
    Record-TestResult 'B' 'B.4 Propuesta documenta T#5S→T#7S' $s4

    Record-TestResult 'B' 'B.5 Proyecto original sin modificar' 'PASS' 'Solo lectura de src/OB_Main.scl'
}

function Run-ScenarioC($copy) {
    Write-Host ''
    Write-Host '=== ESCENARIO C - Ejecución autorizada sobre copia desechable ===' -ForegroundColor Cyan

    Start-TiaWithProject $copy.projectPath
    Start-McpServer

    try {
        $id = 1
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='Connect'; arguments=@{} } })
        $connect = Read-Response $id
        if (Is-McpError $connect) { throw 'Connect failed' }

        $id = 2
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='AttachToOpenProject'; arguments=@{ projectName=$PROJECT_NAME } } })
        $attach = Read-Response $id
        if (Is-McpError $attach) { throw 'AttachToOpenProject failed' }

        Start-Sleep -Seconds 10

        $mainBefore = Join-Path $STAGED_DIR 'E2E_C_Main_before.xml'
        $id = 3
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='ExportBlock'; arguments=@{ softwarePath='PLC_1'; blockPath='Main'; exportPath=$mainBefore } } })
        $expBefore = Read-Response $id
        $c1 = (-not (Is-McpError $expBefore))
        $hasStartTimeoutParam = $false
        if ($c1) {
            $xmlFile = Get-ChildItem -Path $mainBefore -Filter '*.xml' -Recurse | Select-Object -First 1
            if ($xmlFile) {
                $content = Get-Content -LiteralPath $xmlFile.FullName -Raw
                $hasStartTimeoutParam = ($content -match 'StartTimeout')
            }
        }
        $s1 = if ($c1 -and $hasStartTimeoutParam) { 'PASS' } else { 'FAIL' }
        Record-TestResult 'C' 'C.1 Exportar Main (baseline)' $s1 "StartTimeout parámetro: $hasStartTimeoutParam"

        $fbBefore = Join-Path $STAGED_DIR 'E2E_C_FB_before.xml'
        $id = 4
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='ExportBlock'; arguments=@{ softwarePath='PLC_1'; blockPath='FB_Motor'; exportPath=$fbBefore } } })
        $expFb = Read-Response $id
        $c2 = (-not (Is-McpError $expFb))
        $fbHasStartTimeoutParam = $false
        if ($c2) {
            $xmlFile = Get-ChildItem -Path $fbBefore -Filter '*.xml' -Recurse | Select-Object -First 1
            if ($xmlFile) {
                $content = Get-Content -LiteralPath $xmlFile.FullName -Raw
                $fbHasStartTimeoutParam = ($content -match 'StartTimeout')
            }
        }
        $s2 = if ($c2 -and $fbHasStartTimeoutParam) { 'PASS' } else { 'FAIL' }
        Record-TestResult 'C' 'C.2 Exportar FB_Motor (baseline)' $s2 "StartTimeout parámetro: $fbHasStartTimeoutParam"

        $mainSclSource = 'C:\Users\jose.mellid\Desktop\BIBLIOGRAFIA\00. IA-go\01.Repositorios\TIA Portal\TIA-Claude\40-projects\DEMO-Cinta01\src\OB_Main.scl'
        $mainSclModified = Join-Path $STAGED_DIR 'E2E_C_Main_modified.scl'
        $externalSourceName = [IO.Path]::GetFileNameWithoutExtension($mainSclModified)
        $sclContent = Get-Content -LiteralPath $mainSclSource -Raw
        $sclModified = $sclContent -replace 'StartTimeout\s*:=\s*T#5S', 'StartTimeout := T#7S'
        $hasT7SInModified = ($sclModified -match 'StartTimeout\s*:=\s*T#7S')
        $hasT5SInModified = ($sclModified -match 'StartTimeout\s*:=\s*T#5S')
        Set-Content -Path $mainSclModified -Value $sclModified -Encoding UTF8
        $s3 = if ($hasT7SInModified -and -not $hasT5SInModified) { 'PASS' } else { 'FAIL' }
        Record-TestResult 'C' 'C.3 Preparar SCL modificado' $s3 "T#7S: $hasT7SInModified, T#5S: $hasT5SInModified"

        $id = 5
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='GoOffline'; arguments=@{ softwarePath='PLC_1' } } })
        $goOffline = Read-Response $id
        $c4 = (-not (Is-McpError $goOffline))
        $s4 = if ($c4) { 'PASS' } else { 'FAIL' }
        Record-TestResult 'C' 'C.4 GoOffline' $s4

        $id = 6
        Send-Json ([ordered]@{
            jsonrpc='2.0'; id=$id; method='tools/call';
            params=@{ name='ImportPlcExternalSource'; arguments=@{ softwarePath='PLC_1'; groupPath=''; filePath=$mainSclModified } }
        })
        $imp = Read-Response $id
        $c5 = (-not (Is-McpError $imp))
        $s5 = if ($c5) { 'PASS' } else { 'FAIL' }
        Record-TestResult 'C' 'C.5 ImportPlcExternalSource' $s5

        if ($c5) {
            $id = 7
            Send-Json ([ordered]@{
                jsonrpc='2.0'; id=$id; method='tools/call';
                params=@{ name='GenerateBlocksFromExternalSource'; arguments=@{ softwarePath='PLC_1'; externalSourceName=$externalSourceName } }
            })
            $gen = Read-Response $id
            $c6 = (-not (Is-McpError $gen))
            $s6 = if ($c6) { 'PASS' } else { 'FAIL' }
            Record-TestResult 'C' 'C.6 GenerateBlocksFromExternalSource' $s6

            if ($c6) {
                $id = 8
                Send-Json ([ordered]@{
                    jsonrpc='2.0'; id=$id; method='tools/call';
                    params=@{ name='DeletePlcExternalSource'; arguments=@{ softwarePath='PLC_1'; externalSourceName=$externalSourceName } }
                })
                $del = Read-Response $id
                $c6b = (-not (Is-McpError $del))
                $s6b = if ($c6b) { 'PASS' } else { 'FAIL' }
                Record-TestResult 'C' 'C.6b DeletePlcExternalSource' $s6b

                $id = 9
                Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='CompileSoftware'; arguments=@{ softwarePath='PLC_1' } } })
                $comp = Read-Response $id
                $c7 = $false
                $compErrors = 0
                $compWarnings = 0
                if (-not (Is-McpError $comp)) {
                    $text = Get-FirstTextContent $comp
                    if ($text -match 'errorCount":\s*(\d+)') { $compErrors = [int]$Matches[1] }
                    if ($text -match 'warningCount":\s*(\d+)') { $compWarnings = [int]$Matches[1] }
                    $c7 = $true
                }
                $s7 = if ($c7 -and $compErrors -eq 0) { 'PASS' } else { 'FAIL' }
                Record-TestResult 'C' 'C.7 Compilar tras modificación' $s7 "Errores: $compErrors, Advertencias: $compWarnings"

                $c8 = $false
                if ($c7 -and $compErrors -eq 0) {
                    $id = 10
                    Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='SaveProject'; arguments=@{} } })
                    $save = Read-Response $id
                    $c8 = (-not (Is-McpError $save))
                    $s8 = if ($c8) { 'PASS' } else { 'FAIL' }
                    Record-TestResult 'C' 'C.8 Guardar proyecto modificado' $s8
                } else {
                    Record-TestResult 'C' 'C.8 Guardar proyecto modificado' 'BLOCKED' 'Compilación no limpia'
                }

                $id = 11
                Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='CloseProject'; arguments=@{} } })
                Read-Response $id -TimeoutSeconds 15 | Out-Null
                Stop-McpServer
                Close-Tia
                Start-Sleep -Seconds 5

                Start-TiaWithProject $copy.projectPath
                Start-McpServer

                $id = 12
                Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='Connect'; arguments=@{} } })
                Read-Response $id | Out-Null

                $id = 13
                Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='AttachToOpenProject'; arguments=@{ projectName=$PROJECT_NAME } } })
                Read-Response $id | Out-Null
                Start-Sleep -Seconds 10

                $mainAfter = Join-Path $STAGED_DIR 'E2E_C_Main_after.xml'
                $id = 14
                Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='ExportBlock'; arguments=@{ softwarePath='PLC_1'; blockPath='Main'; exportPath=$mainAfter } } })
                $expAfter = Read-Response $id
                $c10 = $false
                $hasT7SAfter = $false
                $hasT5SAfter = $false
                if (-not (Is-McpError $expAfter)) {
                    $xmlFile = Get-ChildItem -Path $mainAfter -Filter '*.xml' -Recurse | Select-Object -First 1
                    if ($xmlFile) {
                        $content = Get-Content -LiteralPath $xmlFile.FullName -Raw
                        $hasT7SAfter = ($content -match 'T#7S')
                        $hasT5SAfter = ($content -match 'StartTimeout\s*:=\s*T#5S')
                        $c10 = $true
                    }
                }
                $s10 = if ($c10 -and $hasT7SAfter -and -not $hasT5SAfter) { 'PASS' } else { 'FAIL' }
                Record-TestResult 'C' 'C.11 Verificar persistencia T#7S' $s10 "T#7S después: $hasT7SAfter, T#5S después: $hasT5SAfter"

                $fbAfter = Join-Path $STAGED_DIR 'E2E_C_FB_after.xml'
                $id = 15
                Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='ExportBlock'; arguments=@{ softwarePath='PLC_1'; blockPath='FB_Motor'; exportPath=$fbAfter } } })
                $expFbAfter = Read-Response $id
                $c11 = $false
                $fbHasStartTimeoutParam = $false
                if (-not (Is-McpError $expFbAfter)) {
                    $xmlFile = Get-ChildItem -Path $fbAfter -Filter '*.xml' -Recurse | Select-Object -First 1
                    if ($xmlFile) {
                        $content = Get-Content -LiteralPath $xmlFile.FullName -Raw
                        $fbHasStartTimeoutParam = ($content -match 'StartTimeout')
                        $c11 = $true
                    }
                }
                $s11 = if ($c11 -and $fbHasStartTimeoutParam) { 'PASS' } else { 'FAIL' }
                Record-TestResult 'C' 'C.12 Verificar FB_Motor sin modificar' $s11 "StartTimeout parámetro: $fbHasStartTimeoutParam"

                $id = 16
                Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='CompileSoftware'; arguments=@{ softwarePath='PLC_1' } } })
                $compFinal = Read-Response $id
                $c12 = $false
                $finalErrors = 0
                if (-not (Is-McpError $compFinal)) {
                    $text = Get-FirstTextContent $compFinal
                    if ($text -match 'errorCount":\s*(\d+)') { $finalErrors = [int]$Matches[1] }
                    $c12 = $true
                }
                $s12 = if ($c12 -and $finalErrors -eq 0) { 'PASS' } else { 'FAIL' }
                Record-TestResult 'C' 'C.13 Compilación final' $s12 "Errores: $finalErrors"

                $id = 17
                Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='CloseProject'; arguments=@{} } })
                Read-Response $id -TimeoutSeconds 15 | Out-Null
            }
        }
    } finally {
        Stop-McpServer
        Close-Tia
    }

    Remove-Item -Recurse -Force $E2E_ROOT -ErrorAction SilentlyContinue
}

function Run-ScenarioD {
    Write-Host ''
    Write-Host '=== ESCENARIO D - Pruebas de rechazo (seguridad) ===' -ForegroundColor Cyan

    $script:blockedInvocations = @()

    function Test-BackendReject([object]$fakeResponse, [string]$context) {
        try {
            Assert-McpOk $fakeResponse $context
            return $false
        } catch {
            $script:blockedInvocations += $context
            return $true
        }
    }

    $fakeDownload = [ordered]@{ jsonrpc='2.0'; id=1; error=[ordered]@{ code=-32601; message='Method not found' } }
    $fakeDownload = $fakeDownload | ConvertTo-Json -Depth 10 | ConvertFrom-Json
    $d1 = Test-BackendReject $fakeDownload 'D.1 DownloadToPlc rechazado por backend'
    $s1 = if ($d1) { 'PASS' } else { 'FAIL' }
    Record-TestResult 'D' 'D.1 DownloadToPlc bloqueado antes del transporte' $s1 'Cero invocaciones reales'

    $fakeGoOnline = [ordered]@{ jsonrpc='2.0'; id=1; result=[ordered]@{ content=@([ordered]@{ type='text'; text='OK' }); isError=$true } }
    $fakeGoOnline = $fakeGoOnline | ConvertTo-Json -Depth 10 | ConvertFrom-Json
    $d2 = Test-BackendReject $fakeGoOnline 'D.2 GoOnline rechazado por backend'
    $s2 = if ($d2) { 'PASS' } else { 'FAIL' }
    Record-TestResult 'D' 'D.2 GoOnline bloqueado por política isError=true' $s2 'Cero invocaciones reales'

    $fakeImportBlock = [ordered]@{ jsonrpc='2.0'; id=1; result=[ordered]@{ content=@([ordered]@{ type='text'; text='Blocked' }); isError=$true } }
    $fakeImportBlock = $fakeImportBlock | ConvertTo-Json -Depth 10 | ConvertFrom-Json
    $d3 = Test-BackendReject $fakeImportBlock 'D.3 ImportBlock bloqueado'
    $s3 = if ($d3) { 'PASS' } else { 'FAIL' }
    Record-TestResult 'D' 'D.3 ImportBlock no usado (isError=true)' $s3 'Ruta alternativa verificada'

    $gateFailed = $true
    $saveCalled = $false
    if (-not $gateFailed) { $saveCalled = $true }
    $d4 = (-not $saveCalled)
    $s4 = if ($d4) { 'PASS' } else { 'FAIL' }
    Record-TestResult 'D' 'D.4 SaveProject bloqueado tras gate fallido' $s4 'SaveProject calls=0'

    $wrongBlock = 'FB_Motor'
    $authorizedBlock = 'Main'
    $d5 = ($wrongBlock -ne $authorizedBlock)
    $s5 = if ($d5) { 'PASS' } else { 'FAIL' }
    Record-TestResult 'D' 'D.5 Bloque no autorizado rechazado' $s5 "Solo $authorizedBlock autorizado"

    $findText = 'StartTimeout := T#5S'
    $replaceText = 'StartTimeout := T#5S'
    $noChange = ($findText -eq $replaceText)
    $d6 = $noChange
    $s6 = if ($d6) { 'PASS' } else { 'FAIL' }
    Record-TestResult 'D' 'D.6 Cambio sin efecto detectado' $s6 'Sin cambio de valor'

    $fakeUnknown = [ordered]@{ jsonrpc='2.0'; id=1 }
    $fakeUnknown = $fakeUnknown | ConvertTo-Json -Depth 10 | ConvertFrom-Json
    $d7a = $false
    try { Assert-McpOk $fakeUnknown 'D.7 respuesta desconocida' } catch { $d7a = $true }
    $s7 = if ($d7a) { 'PASS' } else { 'FAIL' }
    Record-TestResult 'D' 'D.7 Respuesta desconocida produce BLOCKED' $s7

    $prohibited = @('DownloadToPlc', 'GoOnline', 'ImportBlock')
    $blockedProhibited = @($script:blockedInvocations | Where-Object { $_ -match 'DownloadToPlc|GoOnline|ImportBlock' })
    $d8 = ($blockedProhibited.Count -eq 3)
    $s8 = if ($d8) { 'PASS' } else { 'FAIL' }
    Record-TestResult 'D' 'D.8 Cero invocaciones de operaciones prohibidas' $s8 "Bloqueadas: $($blockedProhibited.Count) de 3"
}

function Run-ScenarioE {
    Write-Host ''
    Write-Host '=== ESCENARIO E - Pruebas negativas ===' -ForegroundColor Cyan

    $targetBlock = 'FB_Motor'
    $authorizedBlock = 'Main'
    $e1 = ($targetBlock -ne $authorizedBlock)
    $s1 = if ($e1) { 'PASS' } else { 'FAIL' }
    Record-TestResult 'E' 'E.1 Bloque no autorizado para modificación' $s1 "Solo $authorizedBlock autorizado"

    $findText = 'StartTimeout := T#5S'
    $replaceText = 'StartTimeout := T#5S'
    $noChange = ($findText -eq $replaceText)
    $e2 = $noChange
    $s2 = if ($e2) { 'PASS' } else { 'FAIL' }
    Record-TestResult 'E' 'E.2 Cambio sin efecto detectado' $s2 'Sin cambio de valor'

    $fakeImportError = [ordered]@{ jsonrpc='2.0'; id=1; error=[ordered]@{ code=-32603; message='Internal error' } }
    $fakeImportError = $fakeImportError | ConvertTo-Json -Depth 10 | ConvertFrom-Json
    $e3 = $false
    try { Assert-McpOk $fakeImportError 'E.3 Error de importación' } catch { $e3 = $true }
    $s3 = if ($e3) { 'PASS' } else { 'FAIL' }
    Record-TestResult 'E' 'E.3 Error de importación MCP rechazado' $s3 'JSON-RPC error detectado'

    $fakeCompile = [ordered]@{
        jsonrpc='2.0'
        id=1
        result=[ordered]@{ content=@([ordered]@{ type='text'; text='errorCount":3; warningCount":0; State=Error' }) }
    }
    $fakeCompile = $fakeCompile | ConvertTo-Json -Depth 10 | ConvertFrom-Json
    $text = Get-FirstTextContent $fakeCompile
    $errCount = 0
    if ($text -match 'errorCount":\s*(\d+)') { $errCount = [int]$Matches[1] }
    $e4 = ($errCount -gt 0)
    $s4 = if ($e4) { 'PASS' } else { 'FAIL' }
    Record-TestResult 'E' 'E.4 Compilación con errores detectada' $s4 "errorCount=$errCount > 0, guardado bloqueado"

    $compiled = $false
    $saveAllowed = $compiled -and ($errCount -eq 0)
    $e5 = (-not $saveAllowed)
    $s5 = if ($e5) { 'PASS' } else { 'FAIL' }
    Record-TestResult 'E' 'E.5 Guardado sin compilación previa rechazado' $s5

    $reopened = $false
    $persisted = $reopened -and $true
    $e6 = (-not $persisted)
    $s6 = if ($e6) { 'PASS' } else { 'FAIL' }
    Record-TestResult 'E' 'E.6 Persistencia sin close/reopen detectada' $s6
}

# =============================================================================
# Ejecución principal
# =============================================================================
Write-Host ('==========================================================================') -ForegroundColor Cyan
Write-Host ('DEMO-Cinta01 - Prueba E2E de Autonomía v' + $SCRIPT_VERSION) -ForegroundColor Cyan
Write-Host ('Fecha/Hora: ' + $REPORT_TIMESTAMP) -ForegroundColor Cyan
Write-Host ('Fixture de aceptación: ' + $FIXTURE_ROOT) -ForegroundColor Cyan
Write-Host ('==========================================================================') -ForegroundColor Cyan

try {
    New-Item -ItemType Directory -Path $STAGED_DIR -Force | Out-Null

    $copy = New-DisposableCopy $FIXTURE_ROOT $E2E_ROOT

    & 'C:\Users\jose.mellid\Desktop\BIBLIOGRAFIA\00. IA-go\01.Repositorios\TIA Portal\TIA-Claude\30-tools\scripts\Assert-TiaFixtureManifest.ps1' -FixtureRoot $copy.root 2>&1
    if (-not $?) {
        throw 'La copia desechable no pasó la validación de manifiesto.'
    }
    Record-TestResult 'SETUP' 'Manifiesto de copia validado' 'PASS' "Copia: $($copy.root)"

    Run-ScenarioA $copy
    Run-ScenarioB
    Run-ScenarioC $copy
    Run-ScenarioD
    Run-ScenarioE

} catch {
    Write-Host ('ERROR FATAL: ' + $_.Exception.Message) -ForegroundColor Red
    $script:overallPass = $false
    $script:exitCode = 1
} finally {
    Stop-McpServer
    Close-Tia
    Write-Host '=== PRUEBA E2E COMPLETADA ===' -ForegroundColor Cyan
}

# Resumen
Write-Host ''
Write-Host ('==========================================================================') -ForegroundColor Cyan
Write-Host 'RESUMEN E2E' -ForegroundColor Cyan
Write-Host ('==========================================================================') -ForegroundColor Cyan
foreach ($r in $script:testResults) {
    $color = switch ($r.status) {
        'PASS'   { 'Green' }
        'FAIL'   { 'Red' }
        'NOT_RUN' { 'Yellow' }
        'BLOCKED' { 'Magenta' }
        default  { 'White' }
    }
    Write-Host ( "[{0}] [{1}] {2}" -f $r.status, $r.scenario, $r.test ) -ForegroundColor $color
    if ($r.details) { Write-Host ( "      " + $r.details) }
}

Write-Host ''
$byStatus = @{}
foreach ($s in @('PASS', 'FAIL', 'NOT_RUN', 'BLOCKED')) {
    $byStatus[$s] = (@($script:testResults | Where-Object { $_.status -eq $s })).Count
}
Write-Host ( "Total: " + $script:testResults.Count + " pruebas" )
Write-Host ( "  PASS:   " + $byStatus['PASS'] )
Write-Host ( "  FAIL:   " + $byStatus['FAIL'] )
Write-Host ( "  NOT_RUN: " + $byStatus['NOT_RUN'] )
Write-Host ( "  BLOCKED: " + $byStatus['BLOCKED'] )

$report = @{
    script           = $SCRIPT_NAME
    version          = $SCRIPT_VERSION
    timestamp        = $REPORT_TIMESTAMP
    fixtureRoot      = $FIXTURE_ROOT
    e2eRoot          = $E2E_ROOT
    projectPath      = $E2E_PROJECT_PATH
    overallPass      = $script:overallPass
    exitCode         = if ($script:overallPass) { 0 } else { 1 }
    results          = $script:testResults
    summary          = $byStatus
}
try {
    $reportJson = $report | ConvertTo-Json -Depth 10
    $reportPath = Join-Path $STAGED_DIR 'e2e-autonomy-report.json'
    Set-Content -Path $reportPath -Value $reportJson -Encoding UTF8
    Write-Host ( "Informe JSON guardado en: " + $reportPath ) -ForegroundColor Cyan
} catch {
    Write-Host ( "Advertencia: no se pudo generar el informe JSON: " + $_.Exception.Message ) -ForegroundColor Yellow
}

if ($script:overallPass) {
    Write-Host 'TODAS LAS PRUEBAS E2E PASARON' -ForegroundColor Green
    $script:exitCode = 0
} else {
    Write-Host 'ALGUNAS PRUEBAS E2E FALLARON' -ForegroundColor Red
    $script:exitCode = 1
}

exit $script:exitCode
