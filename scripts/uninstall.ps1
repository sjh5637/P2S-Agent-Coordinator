[CmdletBinding()]
param(
    [ValidateSet('CurrentUser')][string]$Scope = 'CurrentUser',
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
    if ($Full -eq $DriveRoot -or $Full -eq $UserRoot) { throw "$Label is too broad for recursive operations: $Full" }
    return $Full
}
function Assert-ChildPath([string]$Child, [string]$Parent, [string]$Label) {
    $ChildFull = [IO.Path]::GetFullPath($Child)
    $ParentFull = [IO.Path]::GetFullPath($Parent).TrimEnd('\') + '\'
    if (-not $ChildFull.StartsWith($ParentFull, [StringComparison]::OrdinalIgnoreCase)) { throw "$Label escapes its owned root: $ChildFull" }
    return $ChildFull
}
$InstallRoot = Assert-SafeOwnedRoot $InstallRoot 'InstallRoot'
$ClaudeSkillsRoot = Assert-SafeOwnedRoot $ClaudeSkillsRoot 'ClaudeSkillsRoot'
$CodexPluginRoot = Assert-SafeOwnedRoot $CodexPluginRoot 'CodexPluginRoot'
$SkillNames = @('p2s-coordination-setup','p2s-coordination-start','p2s-coordination-docs-route','p2s-coordination-handoff','p2s-coordination-consume','p2s-coordination-doctor')
foreach ($SkillName in $SkillNames) {
    $SkillPath = Assert-ChildPath (Join-Path $ClaudeSkillsRoot $SkillName) $ClaudeSkillsRoot 'Claude skill'
    if (Test-Path -LiteralPath $SkillPath) { Remove-Item -LiteralPath $SkillPath -Recurse -Force }
}
if (Test-Path -LiteralPath $CodexPluginRoot) { Remove-Item -LiteralPath $CodexPluginRoot -Recurse -Force }
if (Test-Path -LiteralPath $InstallRoot) { Remove-Item -LiteralPath $InstallRoot -Recurse -Force }
Write-Output 'Uninstalled P2S Agent Coordinator; project records were not touched.'
