<#
.SYNOPSIS
    Cliente MCP para probar tia-create (TiaMcpServer.exe).
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [array]$Calls,

    [ValidateSet(20, 21)]
    [int]$TiaMajor = 20,

    [switch]$ContinueOnError,

    [int]$TimeoutSeconds = 60
)

$ErrorActionPreference = 'Stop'

$exe = Join-Path $PSScriptRoot "..\mcp\tia-create\bin\v$TiaMajor\TiaMcpServer.exe"
$exe = [System.IO.Path]::GetFullPath($exe)
if (-not (Test-Path $exe)) {
    throw "No existe $exe"
}

$serverArgs = "--tia-major-version $TiaMajor"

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

Write-Host ("Conectado a TiaMcpServer (tia-create) v" + $TiaMajor + " (PID " + $proc.Id + ")") -ForegroundColor Cyan

function Send-Json([object]$Payload) {
    $json = $Payload | ConvertTo-Json -Depth 30 -Compress
    $script:proc.StandardInput.Write(($json + "`n"))
    $script:proc.StandardInput.Flush()
}

function Read-Response([int]$Id, [int]$TimeoutMs) {
    $deadline = [DateTime]::Now.AddMilliseconds($TimeoutMs)
    while ((Get-Date) -lt $deadline) {
        if ($script:proc.StandardOutput.Peek() -ge 0) {
            $line = $script:proc.StandardOutput.ReadLine()
            if ($line -and $line.Trim()) {
                try {
                    $obj = $line | ConvertFrom-Json
                    if ($obj.id -eq $Id) {
                        return $obj
                    }
                } catch {}
            }
        }
        Start-Sleep -Milliseconds 50
    }
    return $null
}

$results = @()

foreach ($call in $Calls) {
    $name = $call.name
    $args = if ($call.ContainsKey('args')) { $call.args } else { @{} }
    $id = [int]::Parse([Guid]::NewGuid().ToString("N").Substring(0, 8), [System.Globalization.NumberStyles]::HexNumber)

    Write-Host ("-> " + $name) -ForegroundColor Gray

    $payload = @{ jsonrpc = '2.0'; id = $id; method = 'tools/call'; params = @{ name = $name; arguments = $args } }
    Send-Json $payload

    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $r = Read-Response -Id $id -TimeoutMs ($TimeoutSeconds * 1000)
    $sw.Stop()

    $isError = $false
    $text = ''
    if ($null -eq $r) {
        $text = 'TIMEOUT after ' + $TimeoutSeconds + 's'
        $isError = $true
    }
    elseif ($r.error) {
        $text = $r.error.message
        $isError = $true
    }
    elseif ($r.result -and $r.result.success -eq $false) {
        $text = ($r.result | ConvertTo-Json)
        $isError = $true
    }
    else {
        $text = ($r.result | ConvertTo-Json -Depth 10)
    }

    $status = if ($isError) { 'ERROR' } else { 'ok' }
    $color = if ($isError) { 'Red' } else { 'Green' }
    Write-Host ("   " + $status + "  " + ([Math]::Round($sw.Elapsed.TotalSeconds, 1)) + "s") -ForegroundColor $color

    $results += @{
        name = $name
        isError = $isError
        seconds = [Math]::Round($sw.Elapsed.TotalSeconds, 2)
        text = $text
    }

    if ($isError -and -not $ContinueOnError) {
        break
    }
}

try { $proc.StandardInput.Close() } catch {}
try { $proc.Kill() } catch {}
$proc.WaitForExit(5000)

Write-Host ""
Write-Host "=== RESULTADOS ===" -ForegroundColor Cyan
foreach ($res in $results) {
    $color = if ($res.isError) { 'Red' } else { 'Green' }
    Write-Host ("Tool : " + $res.name) -ForegroundColor Gray
    Write-Host ("IsError : " + $res.isError) -ForegroundColor $color
    Write-Host ("Seconds : " + $res.seconds) -ForegroundColor Gray
    Write-Host ("Text : " + $res.text) -ForegroundColor Gray
    Write-Host ""
}