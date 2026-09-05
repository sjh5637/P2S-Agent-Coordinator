[CmdletBinding()]
param(
    [ValidateSet('CurrentUser')][string]$Scope = 'CurrentUser',
    [switch]$Update,
    [switch]$TestFailAfterStage,
    [string]$InstallRoot = "$env:USERPROFILE\.p2s-agent-coordinator",
    [string]$ClaudeSkillsRoot = "$env:USERPROFILE\.claude\skills",
    [string]$CodexPluginRoot = "$env:USERPROFILE\.codex\plugins\p2s-agent-coordination"
)

$ErrorActionPreference = 'Stop'

function Assert-SafeOwnedRoot([string]$Value, [string]$Label) {
    if ([string]::IsNullOrWhiteSpace($Value)) { throw "$Label must not be empty" }
    $Full = [IO.Path]::GetFullPath($Value).TrimEnd('\')
    $DriveRoot = [IO.Path]::GetPathRoot($Full).TrimEnd('\')
    $UserRoot = [IO.Path]::GetFullPath([Environment]::GetFolderPath('UserProfile')).TrimEnd('\')
    if ($Full -eq $DriveRoot -or $Full -eq $UserRoot) {
        throw "$Label is too broad for recursive operations: $Full"
    }
    return $Full
}

function Assert-ChildPath([string]$Child, [string]$Parent, [string]$Label) {
    $ChildFull = [IO.Path]::GetFullPath($Child)
    $ParentFull = [IO.Path]::GetFullPath($Parent).TrimEnd('\') + '\'
    if (-not $ChildFull.StartsWith($ParentFull, [StringComparison]::OrdinalIgnoreCase)) {
        throw "$Label escapes its owned root: $ChildFull"
    }
    return $ChildFull
}

$InstallRoot = Assert-SafeOwnedRoot $InstallRoot 'InstallRoot'
$ClaudeSkillsRoot = Assert-SafeOwnedRoot $ClaudeSkillsRoot 'ClaudeSkillsRoot'
$CodexPluginRoot = Assert-SafeOwnedRoot $CodexPluginRoot 'CodexPluginRoot'
$Version = '1.0.0'
$SourceRoot = Split-Path -Parent $PSScriptRoot
$VersionsRoot = Assert-ChildPath (Join-Path $InstallRoot 'versions') $InstallRoot 'versions path'
$Staging = Assert-ChildPath (Join-Path $VersionsRoot "$Version.staging") $VersionsRoot 'staging path'
$Target = Assert-ChildPath (Join-Path $VersionsRoot $Version) $VersionsRoot 'version target'

New-Item -ItemType Directory -Path $VersionsRoot -Force | Out-Null
if (Test-Path -LiteralPath $Staging) { Remove-Item -LiteralPath $Staging -Recurse -Force }
New-Item -ItemType Directory -Path $Staging -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $SourceRoot 'src') -Destination $Staging -Recurse
Copy-Item -LiteralPath (Join-Path $SourceRoot 'pyproject.toml') -Destination $Staging
if ($TestFailAfterStage) { throw 'injected update failure after staging' }
if (-not (Test-Path -LiteralPath $Target)) {
    Move-Item -LiteralPath $Staging -Destination $Target
} else {
    Remove-Item -LiteralPath $Staging -Recurse -Force
}

New-Item -ItemType Directory -Path $ClaudeSkillsRoot -Force | Out-Null
Get-ChildItem -LiteralPath (Join-Path $SourceRoot 'templates\claude\skills') -Directory | ForEach-Object {
    $Destination = Assert-ChildPath (Join-Path $ClaudeSkillsRoot $_.Name) $ClaudeSkillsRoot 'Claude skill'
    if (Test-Path -LiteralPath $Destination) { Remove-Item -LiteralPath $Destination -Recurse -Force }
    Copy-Item -LiteralPath $_.FullName -Destination $Destination -Recurse
}
if (Test-Path -LiteralPath $CodexPluginRoot) { Remove-Item -LiteralPath $CodexPluginRoot -Recurse -Force }
New-Item -ItemType Directory -Path $CodexPluginRoot -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $SourceRoot '.codex-plugin') -Destination $CodexPluginRoot -Recurse
Copy-Item -LiteralPath (Join-Path $SourceRoot 'skills') -Destination $CodexPluginRoot -Recurse

$BinRoot = Assert-ChildPath (Join-Path $InstallRoot 'bin') $InstallRoot 'bin path'
New-Item -ItemType Directory -Path $BinRoot -Force | Out-Null
$Launcher = Assert-ChildPath (Join-Path $BinRoot 'p2s-coord.cmd') $BinRoot 'launcher path'
@'
@echo off
for /f "usebackq tokens=*" %%i in (`powershell -NoProfile -Command "(Get-Content -Raw '%~dp0..\current.json' | ConvertFrom-Json).runtime"`) do set "P2S_RUNTIME=%%i"
set "PYTHONPATH=%P2S_RUNTIME%\src"
py -3 -m p2s_coord %*
'@ | Set-Content -LiteralPath $Launcher -Encoding ascii

$Current = @{ version = $Version; runtime = $Target } | ConvertTo-Json
$CurrentPath = Assert-ChildPath (Join-Path $InstallRoot 'current.json') $InstallRoot 'current path'
$TemporaryCurrent = Assert-ChildPath "$CurrentPath.tmp" $InstallRoot 'temporary current path'
Set-Content -LiteralPath $TemporaryCurrent -Value $Current -Encoding utf8NoBOM
Move-Item -LiteralPath $TemporaryCurrent -Destination $CurrentPath -Force
Write-Output "Installed P2S Agent Coordinator $Version"
Write-Output 'PATH was not modified. Add the bin directory manually if desired.'
