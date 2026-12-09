# DOC-V2 D7 standalone CI-safe runner. Does not invoke TIA, MCP or project checks.
[CmdletBinding()]
param(
    [string]$WorkspaceRoot = '',
    [string]$OutputPath = '',
    [switch]$WithTests
)
$ErrorActionPreference = 'Stop'
if (-not $WorkspaceRoot) {
    $WorkspaceRoot = [IO.Path]::GetFullPath((Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) '..\..'))
}
$WorkspaceRoot = [IO.Path]::GetFullPath($WorkspaceRoot)
if (-not $OutputPath) {
    $OutputPath = Join-Path $WorkspaceRoot '70-runs\checks\documentation-latest.json'
}
$python = (Get-Command python -ErrorAction Stop).Source
$checker = Join-Path $WorkspaceRoot '30-tools\doc_quality\check_documents.py'
$tests = Join-Path $WorkspaceRoot '30-tools\doc_quality\tests'
$baseline = Join-Path $WorkspaceRoot '30-tools\doc_quality\baseline.json'
foreach ($item in @($checker, $baseline)) {
    if (-not (Test-Path -LiteralPath $item -PathType Leaf)) { throw "Missing checker component: $item" }
}
$previousNoByteCode = $env:PYTHONDONTWRITEBYTECODE
$env:PYTHONDONTWRITEBYTECODE = '1'
try {
    if ($WithTests) {
        & $python -m unittest discover -s $tests -v
        if ($LASTEXITCODE -ne 0) { throw "Documentation unit tests failed ($LASTEXITCODE)" }
    }
    & $python $checker --root $WorkspaceRoot --baseline $baseline --report $OutputPath
    if ($LASTEXITCODE -ne 0) { throw "Documentation validation failed ($LASTEXITCODE). Report: $OutputPath" }
    Write-Output "PASS: DOC-V2 D7 offline checks; report: $OutputPath"
}
finally {
    $env:PYTHONDONTWRITEBYTECODE = $previousNoByteCode
}
