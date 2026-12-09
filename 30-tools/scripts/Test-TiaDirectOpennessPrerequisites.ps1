<#
.SYNOPSIS
    Preflight no mutante del contrato de Openness V20 para la utilidad directa.
.DESCRIPTION
    Verifica versiones, arquitectura, entorno y presencia de Siemens.Engineering.
    No inicia TIA, no compila, no ejecuta MCP, no modifica instalaciones.
    Devuelve un objeto con status READY o BLOCKED, apto para JSON.
#>
[CmdletBinding()]
param(
    [string]$ProjectFile = (Join-Path $PSScriptRoot '..\openness\TiaClaude.DirectOpennessProbe.csproj'),
    [ValidateRange(20,20)]
    [int]$TiaMajorVersion = 20
)

$checks = New-Object 'System.Collections.Generic.List[object]'
function Add-Check {
    param([string]$Name, [bool]$Passed, [string]$Detail)
    $checks.Add([pscustomobject]@{
        name = $Name
        status = if ($Passed) { 'PASS' } else { 'FAIL' }
        detail = $Detail
    })
}

$fullProject = [IO.Path]::GetFullPath($ProjectFile)
$projectExists = Test-Path -LiteralPath $fullProject -PathType Leaf
Add-Check 'project-exists' $projectExists $fullProject
$project = $null
if ($projectExists) {
    try {
        [xml]$project = Get-Content -LiteralPath $fullProject -Encoding UTF8 -Raw
    }
    catch {
        Add-Check 'project-xml' $false $_.Exception.Message
    }
}

$installRoot = $null
$resolverVersion = $null
$opennessVersion = $null
if ($null -ne $project) {
    $properties = $project.Project.PropertyGroup
    $framework = [string]$properties.TargetFramework
    $platform = [string]$properties.PlatformTarget
    $copyLocal = [string]$properties.SiemensEngineeringCopyLocal
    $opennessVersion = [string]$properties.OpennessPackageVersion
    $installRoot = [string]$properties.TiaPortalLocation

    Add-Check 'target-framework' ($framework -eq 'net48') ("framework=" + $framework)
    Add-Check 'platform-x64' ($platform -eq 'x64') ("platform=" + $platform)
    Add-Check 'openness-package-major' ($opennessVersion -match ("^" + $TiaMajorVersion + "\.")) ("package=" + $opennessVersion)
    Add-Check 'siemens-copy-local' ($copyLocal -eq 'false') ("SiemensEngineeringCopyLocal=" + $copyLocal)

    $packages = @($project.Project.ItemGroup.PackageReference)
    $resolver = @($packages | Where-Object { $_.Include -eq 'Siemens.Collaboration.Net.TiaPortal.Openness.Resolver' })
    if ($resolver.Count -eq 1) {
        $resolverVersion = [string]$resolver[0].Version
        # V21 requiere otra herramienta y otra API; este preflight es exclusivo de V20.
        $expectedResolverMajor = 1
        Add-Check 'resolver-major' ($resolverVersion -match ("^" + $expectedResolverMajor + "\.")) ("resolver=" + $resolverVersion + "; TIA=" + $TiaMajorVersion + "; expected major=" + $expectedResolverMajor)
    }
    else {
        Add-Check 'resolver-unique' $false ("matching references=" + $resolver.Count)
    }

    $engineeringReferences = @($packages | Where-Object { $_.Include -eq 'Siemens.Collaboration.Net.TiaPortal.Packages.Openness' })
    Add-Check 'openness-package-unique' ($engineeringReferences.Count -eq 1) ("matching references=" + $engineeringReferences.Count)

    $assembly = if ([string]::IsNullOrWhiteSpace($installRoot)) { '' } else { Join-Path $installRoot ("PublicAPI\V" + $TiaMajorVersion + "\Siemens.Engineering.dll") }
    $assemblyExists = if ($assembly) { Test-Path -LiteralPath $assembly -PathType Leaf } else { $false }
    Add-Check 'engineering-assembly-exists' $assemblyExists $assembly
    if ($assemblyExists) {
        try {
            $assemblyVersion = [Reflection.AssemblyName]::GetAssemblyName($assembly).Version
            Add-Check 'engineering-assembly-major' ($assemblyVersion.Major -eq $TiaMajorVersion) ("assembly version=" + $assemblyVersion)
        }
        catch {
            Add-Check 'engineering-assembly-version' $false $_.Exception.Message
        }
    }
}

$dotnetExe = Get-Command dotnet -ErrorAction SilentlyContinue
Add-Check 'dotnet-available' ($null -ne $dotnetExe) 'dotnet CLI disponible para compilar (no se ejecuta en preflight)'

$failed = @($checks | Where-Object { $_.status -eq 'FAIL' })
[pscustomobject]@{
    schemaVersion = 1
    status = if ($failed.Count -eq 0) { 'READY' } else { 'BLOCKED' }
    tiaMajorVersion = $TiaMajorVersion
    projectFile = $fullProject
    opennessPackageVersion = $opennessVersion
    resolverVersion = $resolverVersion
    checks = $checks.ToArray()
    disclaimer = 'Preflight estatico: no demuestra Initialize, permisos, enumeracion, attach, compilacion de PLC, simulacion ni cambios de proyecto.'
}
