<#
.SYNOPSIS
    Cliente MCP genérico para probar cualquier TiaMcpServer.exe.
    Usa el mismo patrón de lectura asíncrona que Invoke-TiaMcp.ps1.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$ExecutablePath,

    [Parameter(Mandatory = $true)]
    [array]$Calls,

    [int]$TimeoutSeconds = 60
)

$ErrorActionPreference = 'Stop'

$exe = [System.IO.Path]::GetFullPath($ExecutablePath)
if (-not (Test-Path $exe)) {
    throw "No existe $exe"
}

$serverArgs = "--tia-major-version 20"

$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName               = $exe
$psi.Arguments              = $serverArgs
$psi.RedirectStandardInput  = $true
$psi.RedirectStandardOutput = $true
$psi.RedirectStandardError  = $true
$psi.UseShellExecute        = $false
$psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
$psi.StandardErrorEncoding  = [System.Text.Encoding]::UTF8
$psi.CreateNoWindow         = $true

$proc = [System.Diagnostics.Process]::Start($psi)
$stderrTask = $proc.StandardError.ReadToEndAsync()

Write-Host ("Probando: " + $exe) -ForegroundColor Cyan
Write-Host ("PID: " + $proc.Id) -ForegroundColor Yellow

function Send-Line([string]$json) {
    $script:proc.StandardInput.Write($json + "`n")
    $script:proc.StandardInput.Flush()
}

# Lee lineas hasta encontrar la respuesta con este id.
function Read-Response([int]$id, [int]$timeoutSec) {
    $deadline = (Get-Date).AddSeconds($timeoutSec)
    while ((Get-Date) -lt $deadline) {
        $task = $script:proc.StandardOutput.ReadLineAsync()
        $remaining = [int]((($deadline) - (Get-Date)).TotalMilliseconds)
        if ($remaining -le 0) { break }
        if (-not $task.Wait($remaining)) { break }
        $line = $task.Result
        if ($null -eq $line) { throw "El servidor cerro stdout inesperadamente" }
        if (-not $line.Trim()) { continue }
        try { $obj = $line | ConvertFrom-Json } catch { continue }
        if ($obj.PSObject.Properties.Name -contains 'id' -and $obj.id -eq $id) { return $obj }
    }
    throw "Timeout de ${timeoutSec}s esperando la respuesta id=$id"
}

try {
    # --- handshake -------------------------------------------------------
    $init = @{
        jsonrpc = '2.0'; id = 1; method = 'initialize'
        params  = @{
            protocolVersion = '2025-06-18'
            capabilities    = @{}
            clientInfo      = @{ name = 'Invoke-TiaMcp-generic'; version = '1.0' }
        }
    } | ConvertTo-Json -Depth 10 -Compress
    Send-Line $init
    $r = Read-Response 1 30
    Write-Host ("Conectado a {0} v{1} (MCP {2})" -f `
        $r.result.serverInfo.name, $r.result.serverInfo.version, $r.result.protocolVersion) -ForegroundColor DarkGray

    Send-Line (@{ jsonrpc = '2.0'; method = 'notifications/initialized' } | ConvertTo-Json -Compress)

    # --- llamadas --------------------------------------------------------
    $id = 10
    $results = @()
    foreach ($call in $Calls) {
        $id++
        $params = @{ name = $call.name }
        if ($call.ContainsKey('args') -and $call.args) { $params.arguments = $call.args }

        $req = @{ jsonrpc = '2.0'; id = $id; method = 'tools/call'; params = $params } |
               ConvertTo-Json -Depth 20 -Compress

        Write-Host "-> $($call.name)" -ForegroundColor Cyan
        $sw = [Diagnostics.Stopwatch]::StartNew()
        Send-Line $req
        $resp = Read-Response $id $TimeoutSeconds
        $sw.Stop()

        $isError = $false
        $text = $null
        if ($resp.PSObject.Properties.Name -contains 'error') {
            $isError = $true
            $text = $resp.error.message
        } else {
            $isError = [bool]$resp.result.isError
            $text = ($resp.result.content | Where-Object { $_.type -eq 'text' } |
                     ForEach-Object { $_.text }) -join "`n"
        }

        $color = if ($isError) { 'Red' } else { 'Green' }
        Write-Host ("   {0}  {1:n1}s" -f $(if ($isError) { 'ERROR' } else { 'ok' }), $sw.Elapsed.TotalSeconds) -ForegroundColor $color

        $results += [pscustomobject]@{
            Tool    = $call.name
            IsError = $isError
            Seconds = [math]::Round($sw.Elapsed.TotalSeconds, 1)
            Text    = $text
            Raw     = $resp.result
        }

        if ($isError -and -not $call.ContainsKey('ContinueOnError')) {
            Write-Host "   Se detiene la cadena tras el fallo." -ForegroundColor Yellow
            break
        }
    }
    return $results
}
finally {
    try { $proc.StandardInput.Close() } catch {}
    if (-not $proc.WaitForExit(5000)) { try { $proc.Kill() } catch {} }
    try {
        if ($stderrTask.Wait(5000)) { $null = $stderrTask.Result }
    }
    catch {}
}