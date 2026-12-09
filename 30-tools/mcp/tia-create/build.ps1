<#
.SYNOPSIS
    Clona y compila el servidor MCP tia-create (bulaofen0036-coder/TIA_Portal_Openness_MCP)
    contra la version de Openness instalada en esta maquina.

.DESCRIPTION
    El upstream trae dos proyectos separados, no intercambiables (README del repo, seccion
    "Dual-version support"):
      - TiaMcpServer.csproj      -> TIA V21 (paquete Openness 21.0.x), salida en bin\Release\net48
      - TiaMcpServer.V20.csproj  -> TIA V20 (paquete Openness 20.0.x), salida en bin-v20\Release\net48

    El binario V20 instalado en este workspace (30-tools/mcp/tia-create/bin/v20) se genero a mano
    desde el ZIP de release 2.7.2, no con este script. Este script reproduce el mismo resultado
    desde fuente y añade la rama V21 sin haberla podido verificar en esta maquina: aqui solo hay
    V19/V20 instalados. Un companero con TIA V21 debe ejecutar `-TiaMajor 21` y contrastar contra
    `--doctor` antes de dar la rama V21 por buena. Ver
    00-meta/decisiones/ADR-014-version-v21.md.

.PARAMETER TiaMajor
    20 (por defecto, verificado en esta maquina) o 21 (documentado desde el README upstream,
    sin verificar aqui).

.EXAMPLE
    .\build.ps1                 # compila para TIA V20
    .\build.ps1 -TiaMajor 21    # compila para TIA V21 -- solo en una maquina con V21 instalado
    .\build.ps1 -Clean          # borra upstream/ y vuelve a empezar
#>
[CmdletBinding()]
param(
    [ValidateSet(20, 21)]
    [int]$TiaMajor = 20,
    [switch]$Clean,
    [switch]$CheckOpenness,
    [switch]$OpennessCheckOnly
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$upstream = Join-Path $root 'upstream'
$repoUrl = 'https://github.com/bulaofen0036-coder/TIA_Portal_Openness_MCP.git'
# Commit fijado en TIA-Claude_Portable/manifests/repositories.json (name: tia-create-reference).
# Si lo actualizas aqui, actualiza tambien ese manifest.
$pinnedCommit = '218e829df3f056b653d7831c60a6297818db72fd'

# --- instrumentacion de autorizacion Openness V20 -------------------------
# La ruta de la herramienta se resuelve desde $root (30-tools/mcp/tia-create)
# subiendo dos niveles hasta 30-tools/scripts. NO es 30-tools/mcp/scripts.
$opennessCheckScript = Join-Path $root '..\..\scripts\Invoke-TiaOpennessWhitelistCheck.ps1'

function Invoke-OpennessWhitelistCheck {
    <#
        Invoca la comprobacion de autorizacion y devuelve su codigo de salida.
        No lanza error por un estado NO-VALID: eso es informativo.
        Un codigo 2 significa que la herramienta no se pudo ejecutar, lo que si
        es un error real de la instrumentacion.
    #>
    param([string]$Executable, [string]$Json, [string]$Phase)
    if (-not (Test-Path -LiteralPath $opennessCheckScript -PathType Leaf)) {
        throw ("No se encuentra la herramienta de comprobacion Openness: " + $opennessCheckScript)
    }
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $opennessCheckScript -ExecutablePath $Executable -OutputPath $Json -Phase $Phase 2>&1 |
            ForEach-Object { Write-Host "    $_" }
        $code = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $prev
    }
    return $code
}

function Write-Step($msg) { Write-Host "==> $msg" -ForegroundColor Cyan }
function Write-Ok($msg)   { Write-Host "    OK  $msg" -ForegroundColor Green }

# Modo sin compilacion: solo comprueba el estado de autorizacion del binario
# ya publicado. No clona upstream, no parchea y no compila.
if ($PSBoundParameters.ContainsKey('OpennessCheckOnly')) {
    Write-Step 'Modo solo comprobacion de autorizacion Openness V20 (no compila, no parchea)'
    $onlyOutDir = Join-Path $root "bin\v$TiaMajor"
    $onlyTarget = Join-Path $onlyOutDir 'TiaMcpServer.exe'
    if (-not (Test-Path -LiteralPath $onlyTarget -PathType Leaf)) {
        throw ('No existe el binario publicado que comprobar: ' + $onlyTarget)
    }
    $onlyJson = Join-Path $onlyOutDir 'openness-whitelist-check.json'
    $onlyCode = Invoke-OpennessWhitelistCheck -Executable $onlyTarget -Json $onlyJson -Phase 'post-build'
    if ($onlyCode -eq 2) {
        throw 'La comprobacion Openness no se pudo ejecutar.'
    }
    if ($onlyCode -eq 0) {
        Write-Host 'El ejecutable publicado esta autorizado y verificado.' -ForegroundColor Green
        exit 0
    }
    Write-Host 'El ejecutable publicado NO esta autorizado en vigor.' -ForegroundColor Yellow
    exit 1
}

function Invoke-Native {
    param([string]$What, [scriptblock]$Block)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try   { & $Block 2>&1 | ForEach-Object { "$_" } }
    finally { $ErrorActionPreference = $prev }
    if ($LASTEXITCODE -ne 0) { throw "$What fallo (exit $LASTEXITCODE)" }
}

$dotnet = Join-Path $env:ProgramFiles 'dotnet\dotnet.exe'
if (-not (Test-Path $dotnet)) {
    throw "No se encuentra dotnet en '$dotnet'. Instalalo con: winget install Microsoft.DotNet.SDK.10"
}

if ($Clean -and (Test-Path $upstream)) {
    Write-Step "Borrando upstream/"
    Remove-Item $upstream -Recurse -Force
}

if (-not (Test-Path $upstream)) {
    Write-Step "Clonando $repoUrl"
    Invoke-Native "git clone" { git clone $repoUrl $upstream }
    Write-Step "Fijando commit $pinnedCommit"
    Invoke-Native "git checkout" { git -C $upstream checkout $pinnedCommit }
} else {
    Write-Step "upstream/ ya existe, revirtiendo cambios locales"
    Invoke-Native "git checkout" { git -C $upstream checkout -- . }
    foreach ($relativePath in @(
        'tools\tiaportal-mcp\src\TiaMcpServer\Siemens\Portal.Safety.cs',
        'tools\tiaportal-mcp\src\TiaMcpServer\Siemens\SafetyClassification.cs'
    )) {
        $patchedFile = Join-Path $upstream $relativePath
        if (Test-Path -LiteralPath $patchedFile -PathType Leaf) {
            Remove-Item -LiteralPath $patchedFile -Force
        }
    }
}
$actualCommit = (git -C $upstream rev-parse HEAD)
if ($actualCommit -ne $pinnedCommit) {
    Write-Host "AVISO: upstream esta en $actualCommit, no en el commit fijado $pinnedCommit." -ForegroundColor Yellow
    Write-Host "       Ejecuta con -Clean para volver a clonar el commit exacto." -ForegroundColor Yellow
}
Write-Ok ("commit " + $actualCommit.Substring(0, 7))

$safetyPatch = Join-Path $root 'patches\0001-explicit-failsafe-and-safety-gates.patch'
if (-not (Test-Path -LiteralPath $safetyPatch -PathType Leaf)) {
    throw "Required local safety patch is missing: $safetyPatch"
}
Write-Step 'Aplicando la barrera F/Safety y la clasificación de tags del workspace'
$reverseCheck = & git -C $upstream -c core.whitespace=cr-at-eol apply --reverse --check $safetyPatch 2>&1
if ($LASTEXITCODE -eq 0) {
    Write-Ok 'el patch del workspace ya estaba aplicado'
}
else {
    Invoke-Native 'git apply safety patch' {
        git -C $upstream -c core.whitespace=cr-at-eol apply --check $safetyPatch
        if ($LASTEXITCODE -ne 0) { throw 'El patch ya no coincide con el commit upstream fijado.' }
        git -C $upstream -c core.whitespace=cr-at-eol apply $safetyPatch
    }
    Write-Ok 'patch aplicado'
}

$srcDir = Join-Path $upstream 'tools\tiaportal-mcp\src\TiaMcpServer'
if ($TiaMajor -eq 20) {
    $csproj = Join-Path $srcDir 'TiaMcpServer.V20.csproj'
    $framework = if (Test-Path 'C:\Program Files (x86)\Reference Assemblies\Microsoft\Framework\.NETFramework\v4.8') { 'net48' } else { 'net481' }
    $built = Join-Path $srcDir "bin-v20\Release\$framework"
} else {
    $csproj = Join-Path $srcDir 'TiaMcpServer.csproj'
    $built = Join-Path $srcDir 'bin\Release\net48'
    $framework = 'net48'
}
if (-not (Test-Path -LiteralPath $csproj)) {
    throw "No encuentro $csproj. El upstream ha podido reestructurarse; revisa tools/tiaportal-mcp/src/TiaMcpServer en $upstream."
}

# --- verificacion opcional de autorizacion Openness V20 ----------------
if ($PSBoundParameters.ContainsKey('CheckOpenness')) {
    $preOutDir = Join-Path $root "bin\v$TiaMajor"
    $preTargetExe = Join-Path $preOutDir 'TiaMcpServer.exe'

    # --- Fase 1: ANTES de compilar (informativa) -------------------------
    # Si el binario actual esta autorizado, recompilar cambia su SHA-256 y
    # destruye esa autorizacion. Se avisa antes de que ocurra.
    if (Test-Path -LiteralPath $preTargetExe -PathType Leaf) {
        Write-Step 'Estado de autorizacion Openness V20 del binario ACTUAL (antes de recompilar)'
        $preJson = Join-Path $preOutDir 'openness-whitelist-pre-compile.json'
        $preCode = Invoke-OpennessWhitelistCheck -Executable $preTargetExe -Json $preJson -Phase 'pre-compile'
        if ($preCode -eq 2) {
            throw 'La comprobacion Openness previa a la compilacion no se pudo ejecutar.'
        }
        if ($preCode -eq 0) {
            Write-Host '    AVISO: recompilar cambiara el SHA-256 y esta autorizacion quedara obsoleta.' -ForegroundColor Yellow
        }
    }
    else {
        Write-Step 'No hay binario previo en esta carpeta; no hay autorizacion previa que conservar.'
    }
}

$outDir = Join-Path $root "bin\v$TiaMajor"
Write-Step "Compilando para TIA V$TiaMajor ($(Split-Path $csproj -Leaf))"
Invoke-Native "dotnet build" {
    & $dotnet restore $csproj --nologo -p:TargetFramework=$framework
}
Invoke-Native "dotnet build" {
    & $dotnet build $csproj -c Release --no-restore --nologo -p:TargetFramework=$framework
}

if (-not (Test-Path (Join-Path $built 'TiaMcpServer.exe'))) {
    throw "Compilo pero no encuentro TiaMcpServer.exe en $built"
}
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
Copy-Item (Join-Path $built '*') $outDir -Recurse -Force
Write-Ok "binarios en $outDir"

Write-Step "Verificando con --doctor"
& (Join-Path $outDir 'TiaMcpServer.exe') --tia-major-version $TiaMajor --doctor

Write-Host ""
Write-Host "Listo. Registra este comando en tu cliente MCP (perfil create/full):" -ForegroundColor Yellow
Write-Host "  $outDir\TiaMcpServer.exe --tia-major-version $TiaMajor --profile lite" -ForegroundColor Yellow

# --- verificacion opcional de autorizacion Openness V20 (post-build) -----
if ($PSBoundParameters.ContainsKey('CheckOpenness')) {
    Write-Step "Verificando autorizacion Openness V20 del binario publicado"
    $postJson = Join-Path $outDir 'openness-whitelist-check.json'
    $postCode = Invoke-OpennessWhitelistCheck -Executable (Join-Path $outDir 'TiaMcpServer.exe') -Json $postJson -Phase 'post-build'
    if ($postCode -eq 2) {
        throw 'La comprobacion Openness posterior al build no se pudo ejecutar. Revise la ruta de la herramienta.'
    }
    Write-Host ("    Informe de whitelist: " + $postJson) -ForegroundColor Gray
}

if ($TiaMajor -eq 21) {
    Write-Host ""
    Write-Host "Rama V21 sin verificar contra un proyecto real todavia. Antes de fiarte:" -ForegroundColor Yellow
    Write-Host "  1. Confirma que --doctor de arriba dio V21 Engineering/Portal OK." -ForegroundColor Yellow
    Write-Host "  2. Corre un scaffold desechable (ver 30-tools/scripts/Invoke-TiaProjectFromSpec.ps1)." -ForegroundColor Yellow
    Write-Host "  3. Actualiza 00-meta/decisiones/ADR-014-version-v21.md con la evidencia real." -ForegroundColor Yellow
}
