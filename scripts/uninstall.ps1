[CmdletBinding()]
param(
    [ValidateSet('CurrentUser')][string]$Scope = 'CurrentUser',
    [string]$InstallRoot = "$env:USERPROFILE\.p2s-agent-coordinator",
    [string]$ClaudeSkillsRoot = "$env:USERPROFILE\.claude\skills",
    [string]$CodexPluginRoot = "$env:USERPROFILE\.codex\plugins\p2s-agent-coordination",
    [string]$CodexSkillsRoot = "$env:USERPROFILE\.agents\skills",
    [Parameter(DontShow)][ValidateSet(
        'CodexPlugin', 'InstallManifest', 'InstallManifestRestoreCollision',
        'InstallManifestRestoreDirectoryCollision',
        'InstallManifestRestoreJunctionCollision'
    )][string]$TestFailurePoint,
    [Parameter(DontShow)][string]$TestCollisionTarget
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSScriptRoot 'P2S.Install.psm1') -Force

function Test-P2SSamePath([string]$Left, [string]$Right) {
    return [string]::Equals(
        [IO.Path]::GetFullPath($Left).TrimEnd('\'),
        [IO.Path]::GetFullPath($Right).TrimEnd('\'),
        [StringComparison]::OrdinalIgnoreCase
    )
}

function Remove-P2SValidatedPath([string]$Path, [string]$Label) {
    try {
        if ($TestFailurePoint -in @(
            'InstallManifestRestoreDirectoryCollision',
            'InstallManifestRestoreJunctionCollision'
        ) -and $Label -eq 'install manifest') {
            if ($TestFailurePoint -eq 'InstallManifestRestoreDirectoryCollision') {
                [IO.Directory]::CreateDirectory($ManifestPath) | Out-Null
                [IO.File]::WriteAllText(
                    (Join-Path $ManifestPath 'foreign.txt'),
                    'preserve',
                    [Text.UTF8Encoding]::new($false)
                )
            } else {
                New-Item -ItemType Junction -Path $ManifestPath -Target $TestCollisionTarget | Out-Null
            }
            throw [IO.IOException]::new('injected filesystem failure')
        }
        if ($TestFailurePoint -eq 'InstallManifestRestoreCollision' -and
            $Label -eq 'install manifest') {
            [IO.File]::WriteAllText(
                $CurrentPath, 'foreign concurrent metadata', [Text.UTF8Encoding]::new($false)
            )
            throw [IO.IOException]::new('injected filesystem failure')
        }
        if (($TestFailurePoint -eq 'CodexPlugin' -and $Label -eq 'Codex plugin') -or
            ($TestFailurePoint -eq 'InstallManifest' -and $Label -eq 'install manifest')) {
            throw [IO.IOException]::new('injected filesystem failure')
        }
        Remove-Item -LiteralPath $Path -Recurse -Force
    } catch {
        throw "Failed to remove $Label at ${Path}: $($_.Exception.Message)"
    }
}

function Assert-P2SRegularMetadataFile([string]$Path, [string]$Label) {
    $Item = Get-Item -LiteralPath $Path -Force -ErrorAction Stop
    if ($Item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw "$Label must not be a link or reparse point: $Path"
    }
    if ($Item.PSIsContainer) { throw "$Label is not a file: $Path" }
}

function Assert-P2SMetadataAvailable([string[]]$Paths) {
    $Streams = [Collections.Generic.List[IDisposable]]::new()
    try {
        foreach ($Path in $Paths) {
            $Streams.Add([IO.File]::Open($Path, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::None))
        }
    } catch {
        throw "P2S metadata is in use; refusing to uninstall: $($_.Exception.Message)"
    } finally {
        foreach ($Stream in $Streams) { $Stream.Dispose() }
    }
}

function Remove-P2SMetadata(
    [hashtable[]]$Entries, [string]$OwnedRoot, [string]$VersionsRoot
) {
    $Nonce = [guid]::NewGuid().ToString('N')
    foreach ($Entry in $Entries) {
        $Entry.staged = Assert-P2SChildPath (
            Join-Path $OwnedRoot ".p2s-uninstall-$Nonce-$($Entry.name)"
        ) $OwnedRoot 'staged uninstall metadata'
        $Entry.moved = $false
        if ($null -ne (Get-Item -LiteralPath $Entry.staged -Force -ErrorAction SilentlyContinue)) {
            throw "Refusing to overwrite staged uninstall metadata: $($Entry.staged)"
        }
    }

    try {
        foreach ($Entry in $Entries) {
            try {
                [IO.File]::Move($Entry.path, $Entry.staged)
                $Entry.moved = $true
            } catch {
                throw "Failed to stage $($Entry.label) at $($Entry.path): $($_.Exception.Message)"
            }
        }
        foreach ($Entry in $Entries) {
            Remove-P2SValidatedPath $Entry.staged $Entry.label
        }
        Remove-P2SEmptyDirectory $VersionsRoot 'versions directory'
        Remove-P2SEmptyDirectory $OwnedRoot 'InstallRoot'
    } catch {
        $Failure = $_.Exception.Message
        $RestoreFailures = [Collections.Generic.List[string]]::new()
        foreach ($Entry in $Entries) {
            if (-not $Entry.moved) { continue }
            try {
                if ($null -ne (Get-Item -LiteralPath $Entry.staged -Force -ErrorAction SilentlyContinue)) {
                    [IO.File]::Move($Entry.staged, $Entry.path)
                } else {
                    $Bytes = [byte[]]$Entry.bytes
                    $Stream = [IO.File]::Open(
                        $Entry.path, [IO.FileMode]::CreateNew,
                        [IO.FileAccess]::Write, [IO.FileShare]::None
                    )
                    try {
                        $Stream.Write($Bytes, 0, $Bytes.Length)
                        $Stream.Flush($true)
                    } finally {
                        $Stream.Dispose()
                    }
                }
            } catch {
                $RestoreFailures.Add("$($Entry.label): $($_.Exception.Message)")
            }
        }
        if ($RestoreFailures.Count) {
            throw "$Failure; metadata restoration failed: $($RestoreFailures -join '; ')"
        }
        throw $Failure
    }
}

function Remove-P2SEmptyDirectory([string]$Path, [string]$Label) {
    if (-not (Test-Path -LiteralPath $Path -PathType Container)) { return }
    if (@(Get-ChildItem -LiteralPath $Path -Force).Count -ne 0) { return }
    try {
        Remove-Item -LiteralPath $Path -Force
    } catch {
        throw "Failed to remove empty $Label at ${Path}: $($_.Exception.Message)"
    }
}

$InstallRoot = Assert-P2SSafeRoot $InstallRoot 'InstallRoot'
$ClaudeSkillsRoot = Assert-P2SSafeRoot $ClaudeSkillsRoot 'ClaudeSkillsRoot'
$CodexPluginRoot = Assert-P2SSafeRoot $CodexPluginRoot 'CodexPluginRoot'
$CodexSkillsRoot = Assert-P2SSafeRoot $CodexSkillsRoot 'CodexSkillsRoot'
$AllRoots = @($InstallRoot, $ClaudeSkillsRoot, $CodexPluginRoot, $CodexSkillsRoot)
for ($I = 0; $I -lt $AllRoots.Count; $I++) {
    for ($J = 0; $J -lt $AllRoots.Count; $J++) {
        if ($I -ne $J -and ($AllRoots[$I] -eq $AllRoots[$J] -or
            $AllRoots[$I].StartsWith($AllRoots[$J] + '\', [StringComparison]::OrdinalIgnoreCase))) {
            throw 'Installation component roots must not overlap'
        }
    }
}

$ManifestPath = Assert-P2SChildPath (Join-Path $InstallRoot 'install-manifest.json') $InstallRoot 'install manifest'
$CurrentPath = Assert-P2SChildPath (Join-Path $InstallRoot 'current.json') $InstallRoot 'current pointer'
$VersionsRoot = Assert-P2SChildPath (Join-Path $InstallRoot 'versions') $InstallRoot 'versions'
$ExpectedLauncher = Assert-P2SChildPath (Join-Path $InstallRoot 'bin') $InstallRoot 'launcher'
$VersionsRoot = Assert-P2SSafeRoot $VersionsRoot 'versions'
$ExpectedLauncher = Assert-P2SSafeRoot $ExpectedLauncher 'launcher'
$ManifestItem = Get-Item -LiteralPath $ManifestPath -Force -ErrorAction SilentlyContinue
if ($null -eq $ManifestItem) {
    if (Test-Path -LiteralPath $InstallRoot) {
        throw "P2S install manifest is missing; refusing to guess what to delete: $ManifestPath"
    }
    throw "P2S installation is already absent; install manifest is missing: $ManifestPath"
}
Assert-P2SRegularMetadataFile $ManifestPath 'install manifest'
$CurrentItem = Get-Item -LiteralPath $CurrentPath -Force -ErrorAction SilentlyContinue
if ($null -ne $CurrentItem) { Assert-P2SRegularMetadataFile $CurrentPath 'current installation pointer' }

# Phase 1: fully validate the complete manifest inventory before deleting anything.
$Manifest = Read-P2SManifest $ManifestPath
$ExpectedRuntime = Assert-P2SChildPath (Join-Path $VersionsRoot $Manifest.packageVersion) $VersionsRoot 'runtime'
$ExpectedRuntime = Assert-P2SSafeRoot $ExpectedRuntime 'runtime'
if (-not (Test-P2SSamePath $Manifest.components.launcher.path $ExpectedLauncher) -or
    -not (Test-P2SSamePath $Manifest.components.runtime.path $ExpectedRuntime) -or
    -not (Test-P2SSamePath $Manifest.components.codexPlugin.path $CodexPluginRoot)) {
    throw 'Manifest component paths do not match installation roots'
}

$SkillEntries = @($Manifest.components.claudeSkills)
$CodexSkillEntries = @($Manifest.components.codexSkills)
$ValidatedEntries = [Collections.Generic.List[hashtable]]::new()
$ValidatedEntries.Add(@{label = 'launcher'; path = $ExpectedLauncher; entry = $Manifest.components.launcher})
$ValidatedEntries.Add(@{label = 'runtime'; path = $ExpectedRuntime; entry = $Manifest.components.runtime})
$ValidatedEntries.Add(@{label = 'Codex plugin'; path = $CodexPluginRoot; entry = $Manifest.components.codexPlugin})
foreach ($Entry in $SkillEntries) {
    $SkillPath = Assert-P2SSafeRoot $Entry.path 'Claude skill'
    $SkillPath = Assert-P2SChildPath $SkillPath $ClaudeSkillsRoot 'Claude skill'
    $ValidatedEntries.Add(@{label = 'Claude skill'; path = $SkillPath; entry = $Entry})
}
foreach ($Entry in $CodexSkillEntries) {
    $SkillPath = Assert-P2SSafeRoot $Entry.path 'Codex standalone skill'
    $SkillPath = Assert-P2SChildPath $SkillPath $CodexSkillsRoot 'Codex standalone skill'
    $ValidatedEntries.Add(@{label = 'Codex standalone skill'; path = $SkillPath; entry = $Entry})
}

$SeenPaths = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
foreach ($Validated in $ValidatedEntries) {
    if (-not $SeenPaths.Add($Validated.path)) {
        throw "Manifest contains a duplicate component path: $($Validated.path)"
    }
}
foreach ($Left in $ValidatedEntries) {
    foreach ($Right in $ValidatedEntries) {
        if ($Left -eq $Right) { continue }
        if ($Left.path.StartsWith($Right.path.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) {
            throw "Manifest component paths overlap: $($Left.path) and $($Right.path)"
        }
    }
}
foreach ($Validated in $ValidatedEntries) {
    Assert-P2SOwnedDirectory $Validated.path $Manifest.installationId $Validated.entry.payloadHash
}

$MetadataEntries = [Collections.Generic.List[hashtable]]::new()
if ($null -ne $CurrentItem) {
    $MetadataEntries.Add(@{
        name = 'current.json'; label = 'current installation pointer'; path = $CurrentPath
        bytes = [IO.File]::ReadAllBytes($CurrentPath)
    })
}
$MetadataEntries.Add(@{
    name = 'install-manifest.json'; label = 'install manifest'; path = $ManifestPath
    bytes = [IO.File]::ReadAllBytes($ManifestPath)
})
Assert-P2SMetadataAvailable @($MetadataEntries | ForEach-Object { $_.path })

# Phase 2: commit the bounded removal set. Diagnostic metadata is removed as a
# recoverable pair only after all owned component removals have succeeded.
foreach ($Validated in $ValidatedEntries) {
    Remove-P2SValidatedPath $Validated.path $Validated.label
}
Remove-P2SMetadata @($MetadataEntries) $InstallRoot $VersionsRoot

Write-Output 'Uninstalled P2S Agent Coordinator; project records were not touched.'
