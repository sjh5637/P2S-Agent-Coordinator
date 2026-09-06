[CmdletBinding()]
param(
    [ValidateSet('CurrentUser')][string]$Scope = 'CurrentUser',
    [string]$InstallRoot = "$env:USERPROFILE\.p2s-agent-coordinator",
    [string]$ClaudeSkillsRoot = "$env:USERPROFILE\.claude\skills",
    [string]$CodexPluginRoot = "$env:USERPROFILE\.codex\plugins\p2s-agent-coordination",
    [Parameter(DontShow)][ValidateSet('CodexPlugin')][string]$TestFailurePoint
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
        if ($TestFailurePoint -eq 'CodexPlugin' -and $Label -eq 'Codex plugin') {
            throw [IO.IOException]::new('injected filesystem failure')
        }
        Remove-Item -LiteralPath $Path -Recurse -Force
    } catch {
        throw "Failed to remove $Label at ${Path}: $($_.Exception.Message)"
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
$AllRoots = @($InstallRoot, $ClaudeSkillsRoot, $CodexPluginRoot)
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
if (-not (Test-Path -LiteralPath $ManifestPath -PathType Leaf)) {
    if (Test-Path -LiteralPath $InstallRoot) {
        throw "P2S install manifest is missing; refusing to guess what to delete: $ManifestPath"
    }
    throw "P2S installation is already absent; install manifest is missing: $ManifestPath"
}

# Phase 1: fully validate the complete manifest inventory before deleting anything.
$Manifest = Read-P2SManifest $ManifestPath
$ExpectedRuntime = Assert-P2SChildPath (Join-Path $VersionsRoot $Manifest.packageVersion) $VersionsRoot 'runtime'
if (-not (Test-P2SSamePath $Manifest.components.launcher.path $ExpectedLauncher) -or
    -not (Test-P2SSamePath $Manifest.components.runtime.path $ExpectedRuntime) -or
    -not (Test-P2SSamePath $Manifest.components.codexPlugin.path $CodexPluginRoot)) {
    throw 'Manifest component paths do not match installation roots'
}

$SkillEntries = @($Manifest.components.claudeSkills)
$ValidatedEntries = [Collections.Generic.List[hashtable]]::new()
$ValidatedEntries.Add(@{label = 'launcher'; path = $ExpectedLauncher; entry = $Manifest.components.launcher})
$ValidatedEntries.Add(@{label = 'runtime'; path = $ExpectedRuntime; entry = $Manifest.components.runtime})
$ValidatedEntries.Add(@{label = 'Codex plugin'; path = $CodexPluginRoot; entry = $Manifest.components.codexPlugin})
foreach ($Entry in $SkillEntries) {
    $SkillPath = Assert-P2SSafeRoot $Entry.path 'Claude skill'
    $SkillPath = Assert-P2SChildPath $SkillPath $ClaudeSkillsRoot 'Claude skill'
    $ValidatedEntries.Add(@{label = 'Claude skill'; path = $SkillPath; entry = $Entry})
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
if ((Test-Path -LiteralPath $CurrentPath) -and
    -not (Test-Path -LiteralPath $CurrentPath -PathType Leaf)) {
    throw "Current installation pointer is not a file: $CurrentPath"
}

# Phase 2: commit the bounded removal set. The manifest is retained until all
# owned component removals and the current pointer have succeeded.
foreach ($Validated in $ValidatedEntries) {
    Remove-P2SValidatedPath $Validated.path $Validated.label
}
if (Test-Path -LiteralPath $CurrentPath -PathType Leaf) {
    Remove-P2SValidatedPath $CurrentPath 'current installation pointer'
}
Remove-P2SValidatedPath $ManifestPath 'install manifest'
Remove-P2SEmptyDirectory $VersionsRoot 'versions directory'
Remove-P2SEmptyDirectory $InstallRoot 'InstallRoot'

Write-Output 'Uninstalled P2S Agent Coordinator; project records were not touched.'
