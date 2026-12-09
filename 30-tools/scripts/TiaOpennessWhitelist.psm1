<#
.SYNOPSIS
    Modulo compartido de auditoria de la whitelist de Siemens TIA Portal Openness V20.

.DESCRIPTION
    Implementacion UNICA de la comparacion de identidad de ejecutables contra la
    whitelist de Openness V20. Tanto el comando de produccion como las pruebas
    de regresion importan este modulo, de modo que los tests ejercitan exactamente
    el codigo desplegado.

    Identidad de un ejecutable frente a la whitelist de Siemens:
      - Nombre del .exe      -> grupo en HKLM\...\Openness\20.0\Whitelist
      - Ruta absoluta        -> valor 'Path' de cada sub-entrada
      - Fecha de modificacion-> valor 'DateModified' (almacenada en UTC por Siemens)
      - SHA-256 del binario  -> valor 'FileHash' (Base64, 32 bytes -> 44 chars)

.NOTES
    Compatible con PowerShell 5.1. Solo lectura: no modifica HKLM ni TIA Portal.
#>

Set-StrictMode -Version 2.0

# ============================================================================
# HELPERS PRIVADOS
# ============================================================================

function Get-Sha256Base64 {
    <# Calcula SHA-256 del archivo y lo devuelve en Base64 (formato de Siemens). #>
    [CmdletBinding()]
    param([Parameter(Mandatory = $true)][string]$Path)
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
    $sha = $null
    $stream = $null
    try {
        $sha = [System.Security.Cryptography.SHA256]::Create()
        $stream = [System.IO.File]::OpenRead($Path)
        $bytes = $sha.ComputeHash($stream)
        return [Convert]::ToBase64String($bytes)
    }
    catch {
        return $null
    }
    finally {
        if ($null -ne $stream) { $stream.Close() }
        if ($null -ne $sha) { $sha.Dispose() }
    }
}

function Get-Sha256Hex {
    <# Calcula SHA-256 del archivo y lo devuelve en hexadecimal. #>
    [CmdletBinding()]
    param([Parameter(Mandatory = $true)][string]$Path)
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
    $sha = $null
    $stream = $null
    try {
        $sha = [System.Security.Cryptography.SHA256]::Create()
        $stream = [System.IO.File]::OpenRead($Path)
        $bytes = $sha.ComputeHash($stream)
        $builder = New-Object System.Text.StringBuilder
        foreach ($b in $bytes) { [void]$builder.Append($b.ToString('x2')) }
        return $builder.ToString()
    }
    catch {
        return $null
    }
    finally {
        if ($null -ne $stream) { $stream.Close() }
        if ($null -ne $sha) { $sha.Dispose() }
    }
}

function ConvertTo-UtcMillisecond {
    <#
        Normaliza una marca temporal a UTC con precision de milisegundos.

        Siemens almacena 'DateModified' en UTC. Por eso el valor se interpreta
        como UTC (AssumeUniversal) y NO se convierte desde hora local. La
        precision se recorta a milisegundos porque el registro guarda 3 digitos
        fraccionarios mientras el sistema de archivos guarda 7 (100 ns).
    #>
    [CmdletBinding()]
    param([Parameter(Mandatory = $false)][object]$DateValue)
    if ($null -eq $DateValue) { return $null }

    $styles = [System.Globalization.DateTimeStyles]::AssumeUniversal -bor [System.Globalization.DateTimeStyles]::AdjustToUniversal

    if ($DateValue -is [datetime]) {
        $dt = [datetime]$DateValue
        if ($dt.Kind -eq [System.DateTimeKind]::Unspecified) {
            $dt = [datetime]::SpecifyKind($dt, [System.DateTimeKind]::Utc)
        }
        else {
            $dt = $dt.ToUniversalTime()
        }
    }
    else {
        $text = $DateValue.ToString()
        try {
            $dt = [datetime]::Parse($text, [cultureinfo]::InvariantCulture, $styles)
        }
        catch {
            return $null
        }
    }

    $ticks = $dt.Ticks - ($dt.Ticks % [System.TimeSpan]::TicksPerMillisecond)
    $truncated = New-Object System.DateTime($ticks, [System.DateTimeKind]::Utc)
    return $truncated.ToString('o')
}

function Get-TiaCount {
    <#
        Cuenta elementos de un valor de forma segura en PowerShell 5.1.
        Un array de un solo elemento devuelve las propiedades del objeto si se
        usa .Count directamente; @() fuerza el envoltorio en array.
    #>
    [CmdletBinding()]
    param([Parameter(Mandatory = $false)][object]$Value)
    if ($null -eq $Value) { return 0 }
    $arr = @($Value)
    return $arr.Count
}

function Get-PropertyValue {
    <#
        Lee una propiedad de un hashtable o de un PSCustomObject.
        Es necesario porque $hashtable.PSObject.Properties devuelve las
        propiedades del objeto Hashtable (Keys, Values, Count) y NO sus claves.
    #>
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $false)][object]$Object,
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $false)][object]$Default = $null
    )
    if ($null -eq $Object) { return $Default }
    if ($Object -is [System.Collections.IDictionary]) {
        if ($Object.Contains($Name)) { return $Object[$Name] }
        return $Default
    }
    $prop = $Object.PSObject.Properties[$Name]
    if ($null -ne $prop) { return $prop.Value }
    return $Default
}

function Get-NormalizedPath {
    [CmdletBinding()]
    param([Parameter(Mandatory = $false)][string]$Path)
    if ([string]::IsNullOrEmpty($Path)) { return $null }
    try {
        $resolved = Resolve-Path -LiteralPath $Path -ErrorAction SilentlyContinue
        if ($null -ne $resolved) { return $resolved.Path }
        return $Path
    }
    catch {
        return $Path
    }
}

# ============================================================================
# API PUBLICA
# ============================================================================

function Get-TiaOpennessWhitelist {
    <#
    .SYNOPSIS
        Lee la whitelist de Openness V20 del registro, con todas sus sub-entradas.

    .DESCRIPTION
        Devuelve una estructura con:
          exists   - $true si la clave del registro se pudo leer
          readable - $true si el contenido es fiable (false si hubo error de lectura)
          error    - mensaje de error si no se pudo leer
          groups   - lista de grupos (nombre de ejecutable) con sus sub-entradas
          groupCount / entryCount - recuentos
    #>
    [CmdletBinding()]
    param(
        [string]$RegistryPath = 'HKLM:\SOFTWARE\Siemens\Automation\Openness\20.0\Whitelist'
    )

    if (-not (Test-Path -LiteralPath $RegistryPath -PathType Container)) {
        return @{
            exists = $false
            readable = $false
            error = 'No se encontro la clave del registro: ' + $RegistryPath
            groups = @()
            groupCount = 0
            entryCount = 0
        }
    }

    try {
        $key = Get-Item -LiteralPath $RegistryPath -ErrorAction Stop
        $groups = @()
        $entryCount = 0
        foreach ($groupName in $key.GetSubKeyNames()) {
            $groupKey = Get-Item -LiteralPath (Join-Path $RegistryPath $groupName) -ErrorAction SilentlyContinue
            if ($null -eq $groupKey) { continue }
            $entries = @()
            foreach ($entryName in $groupKey.GetSubKeyNames()) {
                $entryKey = Get-Item -LiteralPath (Join-Path $groupKey.PSPath $entryName) -ErrorAction SilentlyContinue
                if ($null -eq $entryKey) { continue }
                $props = @{}
                foreach ($propName in $entryKey.GetValueNames()) {
                    try { $props[$propName] = $entryKey.GetValue($propName) }
                    catch { $props[$propName] = 'ERROR_LEYENDO: ' + $_.Exception.Message }
                }
                $dateRaw = $null
                if ($props.ContainsKey('DateModified')) { $dateRaw = $props['DateModified'] }
                $entries += @{
                    entryName = $entryName
                    properties = $props
                    path = $(if ($props.ContainsKey('Path')) { $props['Path'] } else { $null })
                    dateModifiedRaw = $dateRaw
                    dateModifiedUtc = ConvertTo-UtcMillisecond -DateValue $dateRaw
                    fileHash = $(if ($props.ContainsKey('FileHash')) { $props['FileHash'] } else { $null })
                }
                $entryCount++
            }
            $groups += @{ exeName = $groupName; registryPath = $groupKey.PSPath; entries = $entries; entryCount = $entries.Count }
        }
        return @{
            exists = $true
            readable = $true
            error = $null
            groups = $groups
            groupCount = $groups.Count
            entryCount = $entryCount
        }
    }
    catch {
        return @{
            exists = $false
            readable = $false
            error = $_.Exception.Message
            groups = @()
            groupCount = 0
            entryCount = 0
        }
    }
}

function Get-TiaOpennessExecutableIdentity {
    <#
    .SYNOPSIS
        Calcula la identidad completa de un ejecutable frente a la whitelist.

    .DESCRIPTION
        Devuelve nombre, ruta normalizada, version, hashes (Base64 y hex),
        LastWriteTime en UTC y su equivalente normalizado a milisegundos,
        y si el archivo existe y es legible.

        Si el hash no puede calcularse (archivo ausente, inaccesible o corrupto),
        hashBase64 queda en $null y 'hashReadable' en $false. Ese estado impide
        clasificar como VALID.
    #>
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [string]$Source = 'desconocido',
        [string]$Relevance = 'desconocido'
    )

    $exists = Test-Path -LiteralPath $Path -PathType Leaf
    $hashBase64 = $null
    $hashHex = $null
    $version = 'desconocida'
    $lastWriteUtc = $null
    $lastWriteNormalized = $null

    if ($exists) {
        $hashBase64 = Get-Sha256Base64 -Path $Path
        $hashHex = Get-Sha256Hex -Path $Path
        try {
            $fileInfo = Get-Item -LiteralPath $Path -ErrorAction Stop
            $lastWriteUtc = $fileInfo.LastWriteTimeUtc.ToString('o')
            $lastWriteNormalized = ConvertTo-UtcMillisecond -DateValue $fileInfo.LastWriteTimeUtc
        }
        catch {
            $lastWriteUtc = $null
            $lastWriteNormalized = $null
        }
        try {
            $asmName = [Reflection.AssemblyName]::GetAssemblyName($Path)
            $version = $asmName.Version.ToString()
        }
        catch {
            $version = 'desconocida'
        }
    }

    return @{
        name = [System.IO.Path]::GetFileName($Path)
        path = Get-NormalizedPath -Path $Path
        rawPath = $Path
        version = $version
        source = $Source
        relevance = $Relevance
        exists = $exists
        hashReadable = ($null -ne $hashBase64)
        hashBase64 = $hashBase64
        hashHex = $hashHex
        lastWriteTimeUtc = $lastWriteUtc
        lastWriteTimeNormalized = $lastWriteNormalized
    }
}

function Compare-TiaOpennessAuthorization {
    <#
    .SYNOPSIS
        Compara un inventario de ejecutables contra la whitelist de Openness V20.

    .DESCRIPTION
        Para cada ejecutable busca TODAS las sub-entradas del grupo homonimo y
        compara ruta normalizada, fecha normalizada a UTC/milisegundos y SHA-256
        completo en Base64.

        Estados:
          VALID   - ruta, fecha y hash coinciden con una sub-entrada
          STALE   - existe autorizacion previa pero ninguna sub-entrada coincide
          MISSING - no existe grupo con ese nombre de ejecutable
          UNKNOWN - informacion insuficiente: registro ilegible, hash no
                    calculable o fecha no interpretable

        Devuelve ademas los recuentos por estado y las invariantes:
          VALID + STALE + MISSING + UNKNOWN = TOTAL
          VALID + NOT_VALID = TOTAL
    #>
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)][AllowNull()][object]$Whitelist,
        [Parameter(Mandatory = $true)][AllowNull()][object]$Executables
    )

    $results = @()

    $readableFlag = Get-PropertyValue -Object $Whitelist -Name 'readable' -Default $null
    if ($null -eq $readableFlag) { $registryReadable = $false }
    else { $registryReadable = [bool]$readableFlag }

    foreach ($exe in @($Executables)) {
        if ($null -eq $exe) { continue }

        $status = 'MISSING'
        $reason = ''
        $details = @()
        $matchedEntry = $null
        $groupFound = $false
        $candidateCount = 0

        $groups = @()
        $groupsValue = Get-PropertyValue -Object $Whitelist -Name 'groups' -Default $null
        if ($null -ne $groupsValue) { $groups = @($groupsValue) }

        $group = $null
        foreach ($g in $groups) {
            if ($g.exeName -eq $exe.name) { $group = $g; break }
        }

        if ($null -ne $group) {
            $groupFound = $true
            $candidateCount = @($group.entries).Count
        }

        # --- Sin hash legible: no se puede afirmar nada sobre la identidad ---
        if (-not $exe.hashReadable) {
            if (-not $registryReadable) {
                $status = 'UNKNOWN'
                $reason = 'UNKNOWN: la whitelist no se pudo leer y el hash del ejecutable tampoco es calculable'
            }
            elseif (-not $exe.exists) {
                $status = 'UNKNOWN'
                $reason = 'UNKNOWN: el ejecutable no existe en disco; no se puede calcular su SHA-256 ni verificar su identidad'
            }
            else {
                $status = 'UNKNOWN'
                $reason = 'UNKNOWN: no se pudo calcular el SHA-256 del ejecutable; la identidad no es comprobable'
            }
            $details += $reason
        }
        # --- Registro ilegible: no se puede afirmar ausencia de autorizacion ---
        elseif (-not $registryReadable) {
            $status = 'UNKNOWN'
            $reason = 'UNKNOWN: la whitelist no se pudo leer; no es posible afirmar si existe autorizacion'
            $details += $reason
        }
        # --- Sin grupo homonimo: no hay autorizacion ---
        elseif (-not $groupFound) {
            $status = 'MISSING'
            $reason = 'MISSING: no existe ninguna entrada de whitelist para el ejecutable ' + $exe.name
            $details += $reason
            $details += 'Se producira ventana de autorizacion al conectar'
        }
        else {
            # --- Comparar contra todas las sub-entradas historicas ---
            $bestReason = ''
            $anyPathMatch = $false
            $anyPathDateMatch = $false
            $anyPathHashMatch = $false

            foreach ($entry in @($group.entries)) {
                $entryPath = $entry.path
                $entryHash = $entry.fileHash

                # Ambas fechas se normalizan aqui a UTC/milisegundos para que la
                # comparacion no dependa del formato con que se construyó cada una.
                $entryDate = ConvertTo-UtcMillisecond -DateValue $entry.dateModifiedUtc
                $exeDate = ConvertTo-UtcMillisecond -DateValue $exe.lastWriteTimeNormalized

                $pathMatch = ($null -ne $entryPath) -and ($exe.path -eq (Get-NormalizedPath -Path $entryPath))
                $dateMatch = ($null -ne $entryDate) -and ($null -ne $exeDate) -and ($exeDate -eq $entryDate)
                $hashMatch = ($null -ne $entryHash) -and ($entryHash -ne '') -and ($exe.hashBase64 -eq $entryHash)

                if ($pathMatch) { $anyPathMatch = $true }
                if ($pathMatch -and $dateMatch) { $anyPathDateMatch = $true }
                if ($pathMatch -and $hashMatch) { $anyPathHashMatch = $true }

                if ($pathMatch -and $dateMatch -and $hashMatch) {
                    $status = 'VALID'
                    $reason = 'VALID: ruta, fecha (UTC/milisegundos) y SHA-256 coinciden con la sub-entrada ' + $entry.entryName
                    $matchedEntry = $entry.entryName
                    $details += $reason
                    break
                }
                elseif ($pathMatch -and $dateMatch) {
                    $bestReason = 'STALE: ruta y fecha coinciden con ' + $entry.entryName + ' pero el SHA-256 difiere'
                    $matchedEntry = $entry.entryName
                }
                elseif ($pathMatch -and $hashMatch) {
                    $bestReason = 'STALE: ruta y SHA-256 coinciden con ' + $entry.entryName + ' pero la fecha difiere'
                    $matchedEntry = $entry.entryName
                }
                elseif ($pathMatch) {
                    if ($bestReason -eq '') {
                        $bestReason = 'STALE: la ruta coincide con ' + $entry.entryName + ' pero la fecha y/o el SHA-256 difieren'
                    }
                    $matchedEntry = $entry.entryName
                }
            }

            if ($status -ne 'VALID') {
                $status = 'STALE'
                if ($bestReason -ne '') {
                    $reason = $bestReason
                }
                elseif ($anyPathMatch) {
                    $reason = 'STALE: existe autorizacion previa pero ninguna sub-entrada coincide'
                }
                else {
                    $reason = 'STALE: existen ' + $candidateCount + ' autorizaciones historicas para ' + $exe.name + ' pero ninguna en esta ruta'
                }
                $details += $reason
            }
        }

        $results += @{
            exeName = $exe.name
            path = $exe.path
            version = $exe.version
            source = $exe.source
            relevance = $exe.relevance
            exists = $exe.exists
            hashReadable = $exe.hashReadable
            hashBase64 = $exe.hashBase64
            hashHex = $exe.hashHex
            lastWriteTimeUtc = $exe.lastWriteTimeUtc
            lastWriteTimeNormalized = $exe.lastWriteTimeNormalized
            whitelistGroupFound = $groupFound
            whitelistCandidateCount = $candidateCount
            matchedEntry = $matchedEntry
            authorizationStatus = $status
            statusReason = $reason
            evidence = $details
            isValid = ($status -eq 'VALID')
            isAuthorized = ($status -eq 'VALID')
        }
    }

    return , $results
}

function Get-TiaOpennessStatusSummary {
    <#
    .SYNOPSIS
        Calcula recuentos e invariantes a partir de los resultados de comparacion.

    .DESCRIPTION
        Garantiza las invariantes:
          VALID + STALE + MISSING + UNKNOWN = TOTAL
          VALID + NOT_VALID = TOTAL
    #>
    [CmdletBinding()]
    param([Parameter(Mandatory = $true)][AllowNull()][object]$Results)

    $total = 0
    $valid = 0
    $stale = 0
    $missing = 0
    $unknown = 0

    foreach ($r in @($Results)) {
        if ($null -eq $r) { continue }
        $total++
        switch ($r.authorizationStatus) {
            'VALID'   { $valid++ }
            'STALE'   { $stale++ }
            'MISSING' { $missing++ }
            'UNKNOWN' { $unknown++ }
            default   { $unknown++ }
        }
    }

    $notValid = $stale + $missing + $unknown
    $statusSum = $valid + $stale + $missing + $unknown
    $invariantStatusSum = ($statusSum -eq $total)
    $invariantValidSum = (($valid + $notValid) -eq $total)

    return @{
        totalExecutables = $total
        validCount = $valid
        staleCount = $stale
        missingCount = $missing
        unknownCount = $unknown
        notValidCount = $notValid
        whitelistedCount = $valid
        notWhitelistedCount = $notValid
        allWhitelisted = ($notValid -eq 0)
        invariants = @{
            statusSumEqualsTotal = $invariantStatusSum
            validPlusNotValidEqualsTotal = $invariantValidSum
            statusSum = $statusSum
            validPlusNotValid = ($valid + $notValid)
            total = $total
        }
    }
}

function Find-TiaOpennessClientExecutable {
    <#
    .SYNOPSIS
        Localiza ejecutables cliente de Openness dentro de uno o varios repositorios.

    .DESCRIPTION
        Busca un conjunto conocido y cerrado de rutas de cliente Openness:

          - TiaMcpServer.exe      (servidor MCP, tia-inspect y tia-create) -> operativo
          - TiaClaude.OpennessCli.exe (cliente Openness CLI)               -> operativo
          - TiaClaude.DirectOpennessProbe.exe (sonda de diagnostico)       -> sonda

        Solo se devuelven los que existen en disco. La sonda se clasifica por
        separado porque no hace Attach y no demuestra autorizacion persistente
        para operaciones MCP.
    #>
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)][string[]]$SearchRoot
    )

    $patterns = @(
        @{ Relative = '30-tools\mcp\tia-inspect\bin\v20\TiaMcpServer.exe'; Source = 'tia-inspect'; Relevance = 'operativo-mcp' }
        @{ Relative = '30-tools\mcp\tia-create\bin\v20\TiaMcpServer.exe'; Source = 'tia-create'; Relevance = 'operativo-mcp' }
        @{ Relative = '30-tools\mcp\tia-create-openness-cli\bin\Release\net48\TiaClaude.OpennessCli.exe'; Source = 'tia-create-openness-cli'; Relevance = 'operativo-cli' }
        @{ Relative = '30-tools\openness\bin\Release\net48\TiaClaude.DirectOpennessProbe.exe'; Source = 'openness-probe'; Relevance = 'sonda-diagnostico' }
    )

    $found = @()
    foreach ($root in @($SearchRoot)) {
        if ([string]::IsNullOrEmpty($root)) { continue }
        if (-not (Test-Path -LiteralPath $root -PathType Container)) { continue }
        foreach ($pattern in $patterns) {
            $candidate = Join-Path $root $pattern.Relative
            if (Test-Path -LiteralPath $candidate -PathType Leaf) {
                $identity = Get-TiaOpennessExecutableIdentity -Path $candidate -Source $pattern.Source -Relevance $pattern.Relevance
                $identity['worktree'] = $root
                $found += $identity
            }
        }
    }
    return , $found
}

Export-ModuleMember -Function @(
    'Get-TiaOpennessWhitelist'
    'Get-TiaOpennessExecutableIdentity'
    'Compare-TiaOpennessAuthorization'
    'Get-TiaOpennessStatusSummary'
    'Find-TiaOpennessClientExecutable'
    'Get-TiaCount'
    'ConvertTo-UtcMillisecond'
    'Get-Sha256Base64'
    'Get-Sha256Hex'
)
