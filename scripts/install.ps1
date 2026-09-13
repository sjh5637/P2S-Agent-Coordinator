[CmdletBinding()]
param(
    [ValidateSet('CurrentUser')][string]$Scope = 'CurrentUser',
    [switch]$Update,
    [switch]$Recover,
    [Parameter(DontShow)][ValidateSet('AfterStage', 'AfterPluginSwap')][string]$TestFailurePoint,
    [string]$PythonLauncher = 'py',
    [string]$InstallRoot = "$env:USERPROFILE\.p2s-agent-coordinator",
    [string]$ClaudeSkillsRoot = "$env:USERPROFILE\.claude\skills",
    [string]$CodexPluginRoot = "$env:USERPROFILE\.codex\plugins\p2s-agent-coordination",
    [string]$CodexSkillsRoot = "$env:USERPROFILE\.agents\skills"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSScriptRoot 'P2S.Install.psm1') -Force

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
if ($Update -and $Recover) { throw '-Update and -Recover cannot be used together' }
$SourceRoot = Split-Path -Parent $PSScriptRoot
$Version = Get-P2SPackageVersion $SourceRoot
$Python = Resolve-P2SPython $PythonLauncher
$ManifestPath = Join-Path $InstallRoot 'install-manifest.json'
$CurrentPath = Join-Path $InstallRoot 'current.json'
$VersionsRoot = Assert-P2SChildPath (Join-Path $InstallRoot 'versions') $InstallRoot 'versions'
$RuntimeTarget = Assert-P2SChildPath (Join-Path $VersionsRoot $Version) $VersionsRoot 'runtime'
$BinTarget = Assert-P2SChildPath (Join-Path $InstallRoot 'bin') $InstallRoot 'launcher'
$Skills = @(Get-ChildItem -LiteralPath (Join-Path $SourceRoot 'templates\claude\skills') -Directory | Sort-Object Name)
if ($Skills.Count -ne 6) { throw 'The package must contain exactly six Claude skills' }
$SkillTargets = @($Skills | ForEach-Object { Assert-P2SChildPath (Join-Path $ClaudeSkillsRoot $_.Name) $ClaudeSkillsRoot 'Claude skill' })
$CodexSkills = @(Get-ChildItem -LiteralPath (Join-Path $SourceRoot 'skills') -Directory | Sort-Object Name)
if ($CodexSkills.Count -ne 5) { throw 'The package must contain exactly five Codex standalone skills' }
$CodexSkillTargets = @($CodexSkills | ForEach-Object { Assert-P2SChildPath (Join-Path $CodexSkillsRoot $_.Name) $CodexSkillsRoot 'Codex standalone skill' })
$Prior = $null
$InstallState = Get-P2SInstallationState $InstallRoot $ManifestPath $CurrentPath $CodexPluginRoot $SkillTargets $CodexSkillTargets
if ($InstallState.state -eq 'complete') {
    $Prior = Read-P2SManifest $ManifestPath
    if (-not $Update) { throw 'An installation already exists; use -Update' }
    if ($Recover) { throw '-Recover requires a partial P2S installation' }
    if ([version]$Version -le [version]$Prior.packageVersion) { throw 'Update requires a strictly greater package version' }
    if ($Prior.components.launcher.path -ne $BinTarget -or $Prior.components.codexPlugin.path -ne $CodexPluginRoot -or
        $Prior.components.runtime.path -ne (Join-Path $VersionsRoot $Prior.packageVersion)) {
        throw 'Manifest component paths do not match installation roots'
    }
    $PriorSkills = @($Prior.components.claudeSkills)
    if ($PriorSkills.Count -ne $SkillTargets.Count -or
        @(Compare-Object @($PriorSkills | ForEach-Object { $_.path } | Sort-Object) @($SkillTargets | Sort-Object)).Count) {
        throw 'Manifest Claude skill paths do not match installation roots'
    }
    $PriorCodexSkills = @($Prior.components.codexSkills)
    if ($PriorCodexSkills.Count -ne $CodexSkillTargets.Count -or
        @(Compare-Object @($PriorCodexSkills | ForEach-Object { $_.path } | Sort-Object) @($CodexSkillTargets | Sort-Object)).Count) {
        throw 'Manifest Codex standalone skill paths do not match installation roots'
    }
    foreach ($Entry in @($Prior.components.launcher, $Prior.components.runtime, $Prior.components.codexPlugin) + $PriorSkills + $PriorCodexSkills) {
        Assert-P2SSafeRoot $Entry.path 'owned component' | Out-Null
        Assert-P2SOwnedDirectory $Entry.path $Prior.installationId $Entry.payloadHash
    }
    if (-not (Test-Path -LiteralPath $CurrentPath -PathType Leaf)) { throw 'Missing current installation pointer' }
} elseif ($InstallState.state -eq 'fresh') {
    if ($Update) { throw '-Update requires an existing installation manifest' }
    if ($Recover) { throw '-Recover requires a partial P2S installation' }
    foreach ($Destination in @($CodexPluginRoot) + $SkillTargets + $CodexSkillTargets) {
        if (Test-Path -LiteralPath $Destination) { throw "Foreign component has no matching P2S owner manifest: $Destination" }
    }
} elseif ($InstallState.state -eq 'recoverable-partial') {
    if ($Update) { throw '-Update requires a complete installation manifest' }
    if (-not $Recover) { throw 'A recoverable partial P2S installation exists; use -Recover after explicit approval' }
} else {
    throw "Unsafe P2S installation state: $($InstallState.reason)"
}
if (Test-Path -LiteralPath $RuntimeTarget) { throw "Runtime target already exists: $RuntimeTarget" }
$InstallationId = if ($Prior) { $Prior.installationId } else { [guid]::NewGuid().ToString() }
$CreatedDirectories = [Collections.Generic.List[string]]::new()
$Operations = [Collections.Generic.List[hashtable]]::new()
$Transaction = Assert-P2SChildPath (Join-Path (Split-Path -Parent $InstallRoot) ('.p2s-transaction-' + [guid]::NewGuid().ToString('N'))) (Split-Path -Parent $InstallRoot) 'transaction'
$RetainTransaction = $false
try {
    New-P2SDirectory $Transaction $CreatedDirectories
    $StageArguments = @{
        SourceRoot = $SourceRoot; Transaction = $Transaction; RuntimeTarget = $RuntimeTarget
        BinTarget = $BinTarget; CodexPluginRoot = $CodexPluginRoot; InstallationId = $InstallationId
        Python = $Python; Version = $Version
        OldRuntime = $(if ($Prior) { $Prior.components.runtime.path } else { '' })
        CurrentPath = $CurrentPath; ManifestPath = $ManifestPath
        Skills = $Skills; SkillTargets = $SkillTargets
        CodexSkills = $CodexSkills; CodexSkillTargets = $CodexSkillTargets
        Operations = $Operations
    }
    New-P2SInstallationStage @StageArguments
    Write-P2SJsonAtomic (Join-Path $Transaction 'transaction.json') @{ operations = @($Operations.ToArray()); installationId = $InstallationId }
    if ($TestFailurePoint -eq 'AfterStage') { throw 'injected failure AfterStage' }
    foreach ($Operation in $Operations) {
        Invoke-P2SSwap $Operation $CreatedDirectories
        Write-P2SJsonAtomic (Join-Path $Transaction 'transaction.json') @{ operations = @($Operations.ToArray()); installationId = $InstallationId }
        if ($TestFailurePoint -eq 'AfterPluginSwap' -and $Operation.target -eq $CodexPluginRoot) { throw 'injected failure AfterPluginSwap' }
    }
} catch {
    $InstallFailure = $_.Exception.Message
    try { Undo-P2SSwaps $Operations } catch {
        $RetainTransaction = $true
        throw "Installation failed: $InstallFailure; rollback failed: $($_.Exception.Message). Backups retained at $Transaction"
    }
    throw "Installation failed: $InstallFailure"
} finally {
    if (-not $RetainTransaction) {
        if (Test-Path -LiteralPath $Transaction) { Remove-Item -LiteralPath $Transaction -Recurse -Force }
        for ($Index = $CreatedDirectories.Count - 1; $Index -ge 0; $Index--) {
            $Directory = $CreatedDirectories[$Index]
            if ((Test-Path -LiteralPath $Directory -PathType Container) -and
                @(Get-ChildItem -LiteralPath $Directory -Force).Count -eq 0) { Remove-Item -LiteralPath $Directory }
        }
    }
}
Write-Output "Installed P2S Agent Coordinator $Version"
Write-Output 'PATH was not modified. Add the bin directory manually if desired.'
