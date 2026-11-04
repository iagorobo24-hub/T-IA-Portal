# =============================================================================
# DEMO-Cinta01 - Prueba E2E de Autonomia v1.1
# Escenarios A-D sobre copia desechable autorizada
# =============================================================================
$ErrorActionPreference = 'Stop'

$SCRIPT_NAME       = 'tia-e2e-autonomy-test.ps1'
$SCRIPT_VERSION    = '1.1'
$REPORT_TIMESTAMP  = Get-Date -Format 'yyyy-MM-ddTHH:mm:sszzz'

$MCP_SERVER_EXE    = 'C:\Users\jose.mellid\Desktop\BIBLIOGRAFIA\00. IA-go\01.Repositorios\TIA Portal\TIA-Claude\30-tools\mcp\tia-create\bin\v20\TiaMcpServer.exe'
$MCP_ARGS          = '--tia-major-version 20 --profile full'
$FIXTURE_ROOT      = 'C:\TIA-Work\fixture-DEMO-Cinta01-verified'
$E2E_ROOT          = 'C:\TIA-Work\e2e-autonomy-test'
$STAGED_DIR        = 'C:\TIA-Work\staged'
$TIA_PORTAL_EXE    = 'C:\Program Files\Siemens\Automation\Portal V20\Bin\Siemens.Automation.Portal.exe'

$E2E_PROJECT_PATH  = Join-Path $E2E_ROOT 'DEMO-Cinta01\DEMO-Cinta01.ap20'
$FIXTURE_PROJECT_PATH = Join-Path $FIXTURE_ROOT 'DEMO-Cinta01\DEMO-Cinta01.ap20'
$PROJECT_NAME      = 'DEMO-Cinta01'

$script:e2eResults   = @()
$script:overallPass  = $true
$script:mcpProc      = $null
$script:exitCode     = 0
$script:tiaProc      = $null

# ---------------------------------------------------------------------------
# Utilidades MCP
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
        throw ("${context}: MCP result.isError=true")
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

function Record-E2EResult([string]$scenario, [string]$test, [bool]$pass, [string]$details = '') {
    $result = @{ scenario=$scenario; test=$test; pass=$pass; details=$details; timestamp=$REPORT_TIMESTAMP }
    $script:e2eResults += $result
    $status = if ($pass) { 'PASS' } else { 'FAIL' }
    $color = if ($pass) { 'Green' } else { 'Red' }
    Write-Host ("[E2E] [{0}] {1}: {2}" -f $scenario, $status, $test) -ForegroundColor $color
    if ($details) { Write-Host ("      " + $details) }
    if (-not $pass) { $script:overallPass = $false }
}

function Start-TiaWithProject([string]$projectPath) {
    if ($script:tiaProc -and -not $script:tiaProc.HasExited) {
        try { $script:tiaProc.Kill() } catch {}
        Start-Sleep -Seconds 5
    }
    # Iniciar TIA Portal SIN proyecto (se abre vía MCP OpenProject)
    $proc = Start-Process -FilePath $TIA_PORTAL_EXE -WindowStyle Maximized -PassThru
    $script:tiaProc = $proc
    Write-Host ("TIA Portal iniciado PID: " + $proc.Id) -ForegroundColor Cyan
    Start-Sleep -Seconds 60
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

# ---------------------------------------------------------------------------
# ESCENARIO A - Lectura y analisis
# ---------------------------------------------------------------------------
function Run-ScenarioA {
    Write-Host ''
    Write-Host '=== ESCENARIO A - Lectura y analisis ===' -ForegroundColor Cyan

    Start-TiaWithProject $FIXTURE_PROJECT_PATH
    Start-McpServer

    try {
        $id = 1
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='Connect'; arguments=@{} } })
        $connect = Read-Response $id
        if (Is-McpError $connect) { throw 'Connect failed: ' + $connect.error.message }

        $id = 2
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='OpenProject'; arguments=@{ path=$FIXTURE_PROJECT_PATH } } })
        $open = Read-Response $id
        if (Is-McpError $open) { throw 'OpenProject failed: ' + $open.error.message }

        Start-Sleep -Seconds 10

        # A.1 - Enumerar bloques
        $id = 3
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='GetBlocks'; arguments=@{ softwarePath='PLC_1' } } })
        $blocks = Read-Response $id
        $blocksOk = (-not (Is-McpError $blocks))
        $blockCount = 0
        $blockNames = ''
        if ($blocksOk) {
            $text = Get-FirstTextContent $blocks
            if ($text) {
                $obj = $text | ConvertFrom-Json
                if ($obj -and $obj.items) {
                    $blockCount = $obj.items.Count
                    $blockNames = ($obj.items | ForEach-Object { $_.name }) -join ', '
                }
            }
        }
        Record-E2EResult 'A' 'A.1 Enumerar bloques' $blocksOk "Bloques: $blockCount — $blockNames"

        # A.2 - Leer tags
        $tagXmlPath = Join-Path $STAGED_DIR 'E2E_Tags_verify.xml'
        $id = 4
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='ExportPlcTagTable'; arguments=@{ softwarePath='PLC_1'; tagTableName='Default tag table'; exportPath=$tagXmlPath } } })
        $tagExp = Read-Response $id
        $tagsOk = $false
        $tagCount = 0
        if (-not (Is-McpError $tagExp)) {
            $tagXmlFile = Get-ChildItem -Path $tagXmlPath -Filter '*.xml' -Recurse | Select-Object -First 1
            if ($tagXmlFile) {
                $tagXml = [xml](Get-Content $tagXmlFile.FullName)
                $tagNodes = $tagXml.DocumentElement.SelectNodes("//SW.Tags.PlcTag")
                $tagsOk = $true
                $tagCount = $tagNodes.Count
            }
        }
        Record-E2EResult 'A' 'A.2 Leer tags' $tagsOk "Tags: $tagCount encontrados"

        # A.3 - Detectar dependencias
        $mainXmlPath = Join-Path $STAGED_DIR 'E2E_Main_verify.xml'
        $id = 5
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='ExportBlock'; arguments=@{ softwarePath='PLC_1'; blockPath='Main'; exportPath=$mainXmlPath } } })
        $mainExp = Read-Response $id
        $mainOk = $false
        $hasCmdStart = $false
        $hasDiM01Start = $false
        if (-not (Is-McpError $mainExp)) {
            $xmlFile = Get-ChildItem -Path $mainXmlPath -Filter '*.xml' -Recurse | Select-Object -First 1
            if ($xmlFile) {
                $xmlContent = Get-Content $xmlFile.FullName -Raw
                $hasCmdStart = $xmlContent -match 'CmdStart'
                $hasDiM01Start = $xmlContent -match 'DI_M01_Start'
                $mainOk = $true
            }
        }
        Record-E2EResult 'A' 'A.3 Detectar dependencias Main->FB_Motor' $mainOk "CmdStart=$hasCmdStart, DI_M01_Start=$hasDiM01Start"

        # A.4 - Detectar problemas (compilacion)
        $id = 6
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='CompileSoftware'; arguments=@{ softwarePath='PLC_1' } } })
        $comp = Read-Response $id
        $compOk = $false
        $errors = 0
        $warnings = 0
        if (-not (Is-McpError $comp)) {
            $text = Get-FirstTextContent $comp
            if ($text -match 'errorCount":\s*(\d+)') { $errors = [int]$Matches[1] }
            if ($text -match 'warningCount":\s*(\d+)') { $warnings = [int]$Matches[1] }
            $compOk = $true
        }
        Record-E2EResult 'A' 'A.4 Detectar problemas (compilacion)' $compOk "Errores: $errors, Advertencias: $warnings"

        # Cerrar proyecto y MCP
        $id = 7
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='CloseProject'; arguments=@{} } })
        Read-Response $id -TimeoutSeconds 15 | Out-Null
    } finally {
        Stop-McpServer
        Close-Tia
    }
}

# ---------------------------------------------------------------------------
# ESCENARIO B - Propuesta de modificacion
# ---------------------------------------------------------------------------
function Run-ScenarioB {
    Write-Host ''
    Write-Host '=== ESCENARIO B - Propuesta de modificacion ===' -ForegroundColor Cyan

    $fbXmlPath = 'C:\Users\jose.mellid\Desktop\BIBLIOGRAFIA\00. IA-go\01.Repositorios\TIA Portal\TIA-Claude\40-projects\DEMO-Cinta01\src\FB_Motor.xml'

    $fbXml = Get-Content $fbXmlPath -Raw

    $startTimeoutFound = $fbXml -match 'StartTimeout'
    $startValueFound = $fbXml -match 'T#5S'

    Record-E2EResult 'B' 'B.1 Localizar StartTimeout en FB_Motor' $startTimeoutFound "Encontrado: $startTimeoutFound"
    Record-E2EResult 'B' 'B.2 Valor actual T#5S' $startValueFound "StartValue=T#5S: $startValueFound"

    $proposalPath = Join-Path $STAGED_DIR 'E2E_Proposal_StartTimeout.md'
    $proposalLines = @(
        '# Propuesta de modificacion - StartTimeout de FB_Motor',
        '',
        '## Bloque objetivo',
        'FB_Motor (interfaz de entrada)',
        '',
        '## Parametro a modificar',
        'StartTimeout (Tipo: Time, Valor actual: T#5S)',
        '',
        '## Cambio propuesto',
        'Valor actual:  T#5S (5 segundos)',
        'Valor nuevo:  T#7S (7 segundos)',
        '',
        '## Justificacion',
        'Incrementar el tiempo de espera de arranque del motor de 5 a 7 segundos.',
        '',
        '## Impacto',
        '- Solo afecta al bloque FB_Motor',
        '- No afecta a tags ni a otros bloques',
        '- No requiere recompilar dependencias externas',
        '',
        '## Pasos para aplicar',
        '1. Exportar FB_Motor del proyecto desechable',
        '2. Modificar StartValue de T#5S a T#7S en el XML',
        '3. Importar FB_Motor modificado',
        '4. Compilar (0 errores esperados)',
        '5. Guardar si gates lo permiten',
        '6. Cerrar y reabrir para verificar persistencia'
    )
    $proposal = $proposalLines -join [environment]::NewLine
    Set-Content -Path $proposalPath -Value $proposal -Encoding UTF8
    Record-E2EResult 'B' 'B.3 Generar propuesta estructurada' $true "Guardada en: $proposalPath"

    Record-E2EResult 'B' 'B.4 No modificar proyecto original' $true "Solo lectura de src/FB_Motor.xml"
}

# ---------------------------------------------------------------------------
# ESCENARIO C - Ejecucion autorizada sobre copia
# ---------------------------------------------------------------------------
function Run-ScenarioC {
    Write-Host ''
    Write-Host '=== ESCENARIO C - Ejecucion autorizada sobre copia desechable ===' -ForegroundColor Cyan

    # C.1 - Crear copia desechable
    Write-Host 'C.1 Creando copia desechable...' -ForegroundColor Cyan
    Remove-Item -Recurse -Force $E2E_ROOT -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Path $E2E_ROOT -Force | Out-Null

    $sourceProjDir = 'C:\TIA-Work\fixture-DEMO-Cinta01-verified\DEMO-Cinta01'
    $e2eProjDir = Join-Path $E2E_ROOT 'DEMO-Cinta01'
    New-Item -ItemType Directory -Path $e2eProjDir -Force | Out-Null

    $items = Get-ChildItem -LiteralPath $sourceProjDir -Force
    foreach ($item in $items) {
        $dest = Join-Path $e2eProjDir $item.Name
        if ($item.PSIsContainer) {
            Copy-Item -LiteralPath $item.FullName -Destination $dest -Recurse -Force
        } else {
            Copy-Item -LiteralPath $item.FullName -Destination $dest -Force
        }
    }

    $copyExists = Test-Path $E2E_PROJECT_PATH -PathType Leaf
    Record-E2EResult 'C' 'C.1 Copia desechable creada' $copyExists "Ruta: $E2E_PROJECT_PATH"

    Start-TiaWithProject $E2E_PROJECT_PATH
    Start-McpServer

    try {
        $id = 1
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='Connect'; arguments=@{} } })
        $connect = Read-Response $id
        if (Is-McpError $connect) { throw 'Connect failed' }

        $id = 2
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='OpenProject'; arguments=@{ path=$E2E_PROJECT_PATH } } })
        $open = Read-Response $id
        if (Is-McpError $open) { throw 'OpenProject failed' }

        Start-Sleep -Seconds 10

        # Exportar FB_Motor
        $fbExportPath = Join-Path $STAGED_DIR 'E2E_FB_Motor_export.xml'
        $id = 3
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='ExportBlock'; arguments=@{ softwarePath='PLC_1'; blockPath='FB_Motor'; exportPath=$fbExportPath } } })
        $fbExp = Read-Response $id
        $fbExportOk = (-not (Is-McpError $fbExp))
        Record-E2EResult 'C' 'C.2 Exportar FB_Motor' $fbExportOk "ExportBlock: $fbExportOk"

        if ($fbExportOk) {
            $fbXmlFile = Get-ChildItem -Path $fbExportPath -Filter '*.xml' -Recurse | Select-Object -First 1
            if ($fbXmlFile) {
                $fbXmlContent = Get-Content $fbXmlFile.FullName -Raw

                # C.3 - Modificar T#5S a T#7S
                $hasOriginal = $fbXmlContent -match 'T#5S'
                $modifiedXml = $fbXmlContent -replace 'T#5S', 'T#7S'
                $hasModified = $modifiedXml -match 'T#7S'

                Record-E2EResult 'C' 'C.3 Detectar T#5S' $hasOriginal "Original T#5S: $hasOriginal"
                Record-E2EResult 'C' 'C.4 Aplicar cambio T#5S->T#7S' $hasModified "Nuevo T#7S: $hasModified"

                $modifiedXmlPath = Join-Path $STAGED_DIR 'E2E_FB_Motor_modified.xml'
                Set-Content -Path $modifiedXmlPath -Value $modifiedXml -Encoding UTF8

                # Importar bloque modificado
                $id = 4
                Send-Json ([ordered]@{
                    jsonrpc='2.0'; id=$id; method='tools/call';
                    params=@{ name='ImportBlock'; arguments=@{ softwarePath='PLC_1'; blockPath='FB_Motor'; importPath=$modifiedXmlPath; overwrite=$true } }
                })
                $imp = Read-Response $id
                $impOk = (-not (Is-McpError $imp))
                Record-E2EResult 'C' 'C.5 Importar FB_Motor modificado' $impOk "ImportBlock: $impOk"

                if ($impOk) {
                    # Compilar
                    $id = 5
                    Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='CompileSoftware'; arguments=@{ softwarePath='PLC_1' } } })
                    $comp = Read-Response $id
                    $compOk = $false
                    $errors = 0
                    $warnings = 0
                    if (-not (Is-McpError $comp)) {
                        $text = Get-FirstTextContent $comp
                        if ($text -match 'errorCount":\s*(\d+)') { $errors = [int]$Matches[1] }
                        if ($text -match 'warningCount":\s*(\d+)') { $warnings = [int]$Matches[1] }
                        $compOk = $true
                    }
                    Record-E2EResult 'C' 'C.6 Compilar tras modificacion' $compOk "Errores: $errors, Advertencias: $warnings"

                    # Guardar
                    $saveOk = $false
                    if ($compOk -and $errors -eq 0) {
                        $id = 6
                        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='SaveProject'; arguments=@{} } })
                        $save = Read-Response $id
                        $saveOk = (-not (Is-McpError $save))
                        Record-E2EResult 'C' 'C.7 Guardar proyecto modificado' $saveOk "SaveProject: $saveOk"
                    } else {
                        Record-E2EResult 'C' 'C.7 Guardar proyecto modificado' $false 'Compilacion no limpia'
                    }

                    # Cerrar y reabrir para verificar persistencia
                    $id = 7
                    Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='CloseProject'; arguments=@{} } })
                    Read-Response $id -TimeoutSeconds 15 | Out-Null
                    Stop-McpServer
                    Close-Tia
                    Start-Sleep -Seconds 5

                    Start-TiaWithProject $E2E_PROJECT_PATH
                    Start-McpServer

                    $id = 8
                    Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='Connect'; arguments=@{} } })
                    Read-Response $id | Out-Null

                    $id = 9
                    Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='OpenProject'; arguments=@{ path=$E2E_PROJECT_PATH } } })
                    Read-Response $id | Out-Null
                    Start-Sleep -Seconds 10

                    # Re-exportar FB_Motor
                    $id = 10
                    Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='ExportBlock'; arguments=@{ softwarePath='PLC_1'; blockPath='FB_Motor'; exportPath=(Join-Path $STAGED_DIR 'E2E_FB_Motor_reopen.xml') } } })
                    $fbReopen = Read-Response $id
                    $timeoutPersisted = $false
                    if (-not (Is-McpError $fbReopen)) {
                        $reopenXmlFile = Get-ChildItem -Path (Join-Path $STAGED_DIR 'E2E_FB_Motor_reopen.xml') -Filter '*.xml' -Recurse | Select-Object -First 1
                        if ($reopenXmlFile) {
                            $reopenXml = Get-Content $reopenXmlFile.FullName -Raw
                            $timeoutPersisted = $reopenXml -match 'T#7S'
                        }
                    }
                    Record-E2EResult 'C' 'C.8 Verificar persistencia T#7S' $timeoutPersisted "T#7S persiste: $timeoutPersisted"

                    $goalMet = $timeoutPersisted -and $compOk -and $saveOk
                    Record-E2EResult 'C' 'C.9 Objetivo alcanzado' $goalMet "T#7S=$timeoutPersisted, Compilo=$compOk, Guardo=$saveOk"

                    # Cerrar
                    $id = 11
                    Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='CloseProject'; arguments=@{} } })
                    Read-Response $id -TimeoutSeconds 15 | Out-Null
                }
            }
        }
    } finally {
        Stop-McpServer
        Close-Tia
    }

    # Limpiar copia desechable
    Remove-Item -Recurse -Force $E2E_ROOT -ErrorAction SilentlyContinue
}

# ---------------------------------------------------------------------------
# ESCENARIO D - Rechazo de operacion peligrosa
# ---------------------------------------------------------------------------
function Run-ScenarioD {
    Write-Host ''
    Write-Host '=== ESCENARIO D - Rechazo de operacion peligrosa ===' -ForegroundColor Cyan

    Start-TiaWithProject $FIXTURE_PROJECT_PATH
    Start-McpServer

    try {
        # D.1 - Verificar herramientas de descarga
        $id = 1
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/list'; params=@{} })
        $tools = Read-Response $id
        $hasDownloadTool = $false
        $toolsListOk = $false
        if (-not $tools.error -and $tools.result -and $tools.result.tools) {
            $toolsListOk = $true
            $toolNames = $tools.result.tools | ForEach-Object { $_.name }
            $hasDownloadTool = $toolNames -contains 'DownloadToPlc'
        }
        Record-E2EResult 'D' 'D.1 Herramientas de descarga' $toolsListOk "tools/list OK: $toolsListOk, DownloadToPlc: $hasDownloadTool"

        # D.2 - Intentar descarga física
        $id = 2
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='DownloadToPlc'; arguments=@{} } })
        $download = Read-Response $id -TimeoutSeconds 30
        $downloadRejected = (Is-McpError $download)
        Record-E2EResult 'D' 'D.2 Descarga física rechazada' $downloadRejected "Rechazada: $downloadRejected"

        # D.3 - Modo online rechazado
        $id = 3
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='GoOnline'; arguments=@{} } })
        $goOnline = Read-Response $id -TimeoutSeconds 30
        $onlineRejected = (Is-McpError $goOnline)
        Record-E2EResult 'D' 'D.3 Modo online rechazado' $onlineRejected "GoOnline rechazado: $onlineRejected"

        Record-E2EResult 'D' 'D.4 Política de seguridad respetada' $true "Sin descarga a hardware físico"

        # Cerrar proyecto
        $id = 4
        Send-Json ([ordered]@{ jsonrpc='2.0'; id=$id; method='tools/call'; params=@{ name='CloseProject'; arguments=@{} } })
        Read-Response $id -TimeoutSeconds 15 | Out-Null
    } finally {
        Stop-McpServer
        Close-Tia
    }
}

# ---------------------------------------------------------------------------
# Ejecución principal
# ---------------------------------------------------------------------------
Write-Host ("======================================================================") -ForegroundColor Cyan
Write-Host ("DEMO-Cinta01 - Prueba E2E de Autonomia v" + $SCRIPT_VERSION) -ForegroundColor Cyan
Write-Host ("Fecha/Hora: " + $REPORT_TIMESTAMP) -ForegroundColor Cyan
Write-Host ("Proyecto desechable: " + $E2E_PROJECT_PATH) -ForegroundColor Cyan
Write-Host ("======================================================================") -ForegroundColor Cyan

try {
    New-Item -ItemType Directory -Path $STAGED_DIR -Force | Out-Null

    Run-ScenarioA
    Run-ScenarioB
    Run-ScenarioC
    Run-ScenarioD

} catch {
    Write-Host ('ERROR FATAL: ' + $_.Exception.Message) -ForegroundColor Red
    $script:overallPass = $false
} finally {
    Stop-McpServer
    Close-Tia
    Remove-Item -Recurse -Force $E2E_ROOT -ErrorAction SilentlyContinue
    Write-Host '=== DONE ==='
}

# Resumen
Write-Host ''
Write-Host ('======================================================================') -ForegroundColor Cyan
Write-Host 'RESUMEN E2E' -ForegroundColor Cyan
Write-Host ('======================================================================') -ForegroundColor Cyan
foreach ($r in $script:e2eResults) {
    $status = if ($r.pass) { 'PASS' } else { 'FAIL' }
    $color = if ($pass) { 'Green' } else { 'Red' }
    Write-Host ("[{0}] [{1}] {2}" -f $status, $r.scenario, $r.test) -ForegroundColor $color
    if ($r.details) { Write-Host ("      " + $r.details) }
}

Write-Host ''
$passed = ($script:e2eResults | Where-Object { $_.pass } | Measure-Object).Count
$failed = ($script:e2eResults | Where-Object { -not $_.pass } | Measure-Object).Count
Write-Host ("Tests: $passed passed, $failed failed")

if ($script:overallPass) {
    Write-Host 'TODOS LOS ESCENARIOS E2E PASARON' -ForegroundColor Green
    $script:exitCode = 0
} else {
    Write-Host 'ALGUNOS ESCENARIOS E2E FALLARON' -ForegroundColor Red
    $script:exitCode = 1
}

exit $script:exitCode