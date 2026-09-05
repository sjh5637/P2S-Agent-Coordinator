Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Get-P2SPackageVersion([string]$SourceRoot) {
    $Text = Get-Content -Raw -LiteralPath (Join-Path $SourceRoot 'pyproject.toml')
    $Project = [regex]::Match($Text, '(?ms)^\[project\]\s*(.*?)(?=^\[|\z)')
    $Match = [regex]::Match($Project.Groups[1].Value, '(?m)^version\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"\s*$')
    if (-not $Match.Success) { throw 'Invalid project version in pyproject.toml' }
    return $Match.Groups[1].Value
}

function Write-P2SJsonAtomic([string]$Path, $Value) {
    $Temporary = "$Path.$([guid]::NewGuid().ToString('N')).tmp"
    try {
        $Value | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $Temporary -Encoding utf8NoBOM
        Move-Item -LiteralPath $Temporary -Destination $Path -Force
    } finally {
        if (Test-Path -LiteralPath $Temporary) { Remove-Item -LiteralPath $Temporary -Force }
    }
}

function Get-P2SDirectoryHash([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path -PathType Container)) { throw "Missing owned directory: $Path" }
    $Root = [IO.Path]::GetFullPath($Path)
    $Files = @(Get-ChildItem -LiteralPath $Root -Recurse -Force)
    if ((Get-Item -LiteralPath $Root -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw "Owned directory must not be a link: $Path"
    }
    $Entries = [Collections.Generic.List[string]]::new()
    foreach ($File in $Files) {
        if ($File.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Owned content must not contain links: $($File.FullName)" }
        if ($File.PSIsContainer) { continue }
        $Relative = [IO.Path]::GetRelativePath($Root, $File.FullName).Replace('\', '/')
        if ($Relative -eq '.p2s-owner.json') { continue }
        $Hash = (Get-FileHash -LiteralPath $File.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        $Entries.Add("$Relative" + [char]0 + "$Hash" + [char]10)
    }
    $Entries.Sort([StringComparer]::Ordinal)
    $Bytes = [Text.Encoding]::UTF8.GetBytes(($Entries -join ''))
    return [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($Bytes)).ToLowerInvariant()
}

function Write-P2SOwnerMarker([string]$Path, [string]$InstallationId, [string]$PayloadHash) {
    Write-P2SJsonAtomic (Join-Path $Path '.p2s-owner.json') @{
        schemaVersion = 1; installationId = $InstallationId; payloadHash = $PayloadHash
    }
}

function Assert-P2SOwnedDirectory([string]$Path, [string]$InstallationId, [string]$ExpectedHash) {
    $MarkerPath = Join-Path $Path '.p2s-owner.json'
    try {
        $Marker = Get-Content -Raw -LiteralPath $MarkerPath | ConvertFrom-Json -AsHashtable
        if ($Marker.schemaVersion -ne 1 -or $Marker.installationId -ne $InstallationId -or
            $Marker.payloadHash -ne $ExpectedHash -or $ExpectedHash -notmatch '^[a-f0-9]{64}$') {
            throw 'owner marker does not match manifest'
        }
    } catch { throw "Invalid P2S owner marker at ${Path}: $($_.Exception.Message)" }
    if ((Get-P2SDirectoryHash $Path) -ne $ExpectedHash) { throw "Owned content was modified: $Path" }
}

function Read-P2SManifest([string]$Path) {
    try {
        $Manifest = Get-Content -Raw -LiteralPath $Path | ConvertFrom-Json -AsHashtable
        $Guid = [guid]::Empty
        if ($Manifest.schemaVersion -ne 1 -or
            -not [guid]::TryParse($Manifest.installationId, [ref]$Guid) -or
            $Guid -eq [guid]::Empty -or $Manifest.packageVersion -notmatch '^\d+\.\d+\.\d+$') {
            throw 'invalid schema, version, or installation ID'
        }
        $Components = $Manifest.components
        if ($Components.Count -ne 4 -or
            @('launcher', 'runtime', 'codexPlugin', 'claudeSkills' | Where-Object { -not $Components.ContainsKey($_) }).Count) {
            throw 'invalid components'
        }
        $Entries = @($Components.launcher, $Components.runtime, $Components.codexPlugin) + @($Components.claudeSkills)
        if (@($Components.claudeSkills).Count -eq 0) { throw 'missing Claude skills' }
        foreach ($Entry in $Entries) {
            if (-not [IO.Path]::IsPathFullyQualified($Entry.path) -or $Entry.payloadHash -notmatch '^[a-f0-9]{64}$') {
                throw 'invalid component path or payload hash'
            }
        }
        return $Manifest
    } catch { throw "Invalid P2S install manifest at ${Path}: $($_.Exception.Message)" }
}

Export-ModuleMember -Function *-P2S*
