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
    $Items = @(Get-ChildItem -LiteralPath $Root -Recurse -Force)
    if ((Get-Item -LiteralPath $Root -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw "Owned directory must not be a link: $Path"
    }
    $Entries = [Collections.Generic.List[string]]::new()
    foreach ($Item in $Items) {
        if ($Item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Owned content must not contain links: $($Item.FullName)" }
        $Relative = [IO.Path]::GetRelativePath($Root, $Item.FullName).Replace('\', '/')
        if ($Item.PSIsContainer) {
            $Entries.Add("$Relative" + [char]0 + "directory" + [char]10)
            continue
        }
        if ($Relative -eq '.p2s-owner.json') { continue }
        $Hash = (Get-FileHash -LiteralPath $Item.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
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
        $Marker = Get-Content -Raw -LiteralPath $MarkerPath | ConvertFrom-Json -AsHashtable -NoEnumerate
        if (-not (Test-P2SExactObjectKeys $Marker @(
            'schemaVersion', 'installationId', 'payloadHash'
        ))) { throw 'owner marker must contain exactly the required fields' }
        $MarkerGuid = [guid]::Empty
        if ($Marker.schemaVersion -isnot [long] -or $Marker.schemaVersion -ne 1 -or
            $Marker.installationId -isnot [string] -or
            [string]::IsNullOrWhiteSpace($Marker.installationId) -or
            -not [guid]::TryParse($Marker.installationId, [ref]$MarkerGuid) -or
            $MarkerGuid -eq [guid]::Empty -or
            $Marker.payloadHash -isnot [string] -or
            [string]::IsNullOrWhiteSpace($Marker.payloadHash) -or
            $Marker.payloadHash -notmatch '^[a-f0-9]{64}$' -or
            $ExpectedHash -notmatch '^[a-f0-9]{64}$' -or
            $Marker.installationId -ne $InstallationId -or
            $Marker.payloadHash -ne $ExpectedHash) {
            throw 'owner marker does not match manifest'
        }
    } catch { throw "Invalid P2S owner marker at ${Path}: $($_.Exception.Message)" }
    if ((Get-P2SDirectoryHash $Path) -ne $ExpectedHash) { throw "Owned content was modified: $Path" }
}

function Get-P2SOwnedMarker([string]$Path) {
    $MarkerPath = Join-Path $Path '.p2s-owner.json'
    try {
        $Marker = Get-Content -Raw -LiteralPath $MarkerPath | ConvertFrom-Json -AsHashtable -NoEnumerate
        if (-not (Test-P2SExactObjectKeys $Marker @(
            'schemaVersion', 'installationId', 'payloadHash'
        ))) { throw 'owner marker must contain exactly the required fields' }
        $MarkerGuid = [guid]::Empty
        if ($Marker.schemaVersion -isnot [long] -or $Marker.schemaVersion -ne 1 -or
            $Marker.installationId -isnot [string] -or
            [string]::IsNullOrWhiteSpace($Marker.installationId) -or
            -not [guid]::TryParse($Marker.installationId, [ref]$MarkerGuid) -or
            $MarkerGuid -eq [guid]::Empty -or
            $Marker.payloadHash -isnot [string] -or
            $Marker.payloadHash -notmatch '^[a-f0-9]{64}$') {
            throw 'owner marker has an invalid schema, installation ID, or payload hash'
        }
        Assert-P2SOwnedDirectory $Path $Marker.installationId $Marker.payloadHash
        return $Marker
    } catch { throw "Invalid P2S owner marker at ${Path}: $($_.Exception.Message)" }
}

function Get-P2SInstallationState(
    [string]$InstallRoot,
    [string]$ManifestPath,
    [string]$CurrentPath,
    [string]$CodexPluginRoot,
    [string[]]$SkillTargets,
    [string[]]$CodexSkillTargets
) {
    if (Test-Path -LiteralPath $ManifestPath -PathType Leaf) {
        return @{ state = 'complete'; reason = ''; installationId = ''; ownedTargets = @() }
    }
    if (Test-Path -LiteralPath $InstallRoot) {
        return @{ state = 'unsafe'; reason = 'InstallRoot exists without a valid P2S install manifest'; installationId = ''; ownedTargets = @() }
    }
    $ExistingTargets = @(@($CodexPluginRoot) + @($SkillTargets) + @($CodexSkillTargets) | Where-Object {
        Test-Path -LiteralPath $_
    })
    if ($ExistingTargets.Count -eq 0) {
        return @{ state = 'fresh'; reason = ''; installationId = ''; ownedTargets = @() }
    }
    $Markers = [Collections.Generic.List[hashtable]]::new()
    try {
        foreach ($Target in $ExistingTargets) {
            $Markers.Add((Get-P2SOwnedMarker $Target))
        }
    } catch {
        return @{ state = 'unsafe'; reason = $_.Exception.Message; installationId = ''; ownedTargets = @() }
    }
    $InstallationIds = @($Markers | ForEach-Object { $_.installationId } | Select-Object -Unique)
    if ($InstallationIds.Count -ne 1) {
        return @{ state = 'unsafe'; reason = 'P2S-owned partial components have different installation IDs'; installationId = ''; ownedTargets = @() }
    }
    return @{ state = 'recoverable-partial'; reason = 'P2S-owned components remain without an installation manifest'; installationId = $InstallationIds[0]; ownedTargets = $ExistingTargets }
}

function Test-P2SExactObjectKeys($Value, [string[]]$RequiredKeys) {
    if ($Value -isnot [Collections.IDictionary] -or $Value.Count -ne $RequiredKeys.Count) {
        return $false
    }
    foreach ($Key in $RequiredKeys) {
        if (-not $Value.Contains($Key)) { return $false }
    }
    return $true
}

function Assert-P2SManifestComponent($Entry, [string]$Label) {
    if (-not (Test-P2SExactObjectKeys $Entry @('path', 'payloadHash'))) {
        throw "$Label must be an object with exactly path and payloadHash"
    }
    if ($Entry.path -isnot [string] -or [string]::IsNullOrWhiteSpace($Entry.path) -or
        -not [IO.Path]::IsPathFullyQualified($Entry.path)) {
        throw "$Label path must be a nonblank fully qualified string"
    }
    if ($Entry.payloadHash -isnot [string] -or [string]::IsNullOrWhiteSpace($Entry.payloadHash) -or
        $Entry.payloadHash -notmatch '^[a-f0-9]{64}$') {
        throw "$Label payloadHash must be a lowercase SHA-256 string"
    }
}

function Read-P2SManifest([string]$Path) {
    try {
        $Manifest = Get-Content -Raw -LiteralPath $Path | ConvertFrom-Json -AsHashtable -NoEnumerate
        if (-not (Test-P2SExactObjectKeys $Manifest @(
            'schemaVersion', 'packageVersion', 'installationId', 'components'
        ))) { throw 'manifest must contain exactly the required top-level fields' }
        $Guid = [guid]::Empty
        if ($Manifest.schemaVersion -isnot [long] -or $Manifest.schemaVersion -ne 1 -or
            $Manifest.packageVersion -isnot [string] -or
            [string]::IsNullOrWhiteSpace($Manifest.packageVersion) -or
            $Manifest.installationId -isnot [string] -or
            [string]::IsNullOrWhiteSpace($Manifest.installationId) -or
            -not [guid]::TryParse($Manifest.installationId, [ref]$Guid) -or
            $Guid -eq [guid]::Empty -or $Manifest.packageVersion -notmatch '^\d+\.\d+\.\d+$') {
            throw 'invalid schema, version, or installation ID'
        }
        $Components = $Manifest.components
        $HasCodexSkills = Test-P2SExactObjectKeys $Components @('launcher', 'runtime', 'codexPlugin', 'claudeSkills', 'codexSkills')
        $IsLegacyInventory = Test-P2SExactObjectKeys $Components @('launcher', 'runtime', 'codexPlugin', 'claudeSkills')
        if (-not $HasCodexSkills -and -not $IsLegacyInventory) {
            throw 'invalid components'
        }
        Assert-P2SManifestComponent $Components.launcher 'launcher component'
        Assert-P2SManifestComponent $Components.runtime 'runtime component'
        Assert-P2SManifestComponent $Components.codexPlugin 'Codex plugin component'
        $Skills = $Components.claudeSkills
        if ($Skills -isnot [object[]] -or $Skills.Count -eq 0) {
            throw 'claudeSkills must be a nonempty array'
        }
        foreach ($Entry in @($Skills)) {
            Assert-P2SManifestComponent $Entry 'Claude skill component'
        }
        if ($HasCodexSkills) {
            $CodexSkills = $Components.codexSkills
            if ($CodexSkills -isnot [object[]] -or $CodexSkills.Count -eq 0) {
                throw 'codexSkills must be a nonempty array'
            }
            foreach ($Entry in @($CodexSkills)) {
                Assert-P2SManifestComponent $Entry 'Codex standalone skill component'
            }
        } else {
            $Components.codexSkills = @()
        }
        return $Manifest
    } catch { throw "Invalid P2S install manifest at ${Path}: $($_.Exception.Message)" }
}


function New-P2SInstallationStage {
    param(
        [string]$SourceRoot, [string]$Transaction, [string]$RuntimeTarget,
        [string]$BinTarget, [string]$CodexPluginRoot, [string]$InstallationId,
        [string]$Python, [string]$Version, [string]$OldRuntime,
        [string]$CurrentPath, [string]$ManifestPath, $Skills, $SkillTargets,
        $CodexSkills, $CodexSkillTargets, $Operations
    )
    $StagedRuntime = Join-Path $Transaction 'runtime'
    New-Item -ItemType Directory -Path $StagedRuntime | Out-Null
    Copy-Item -LiteralPath (Join-Path $SourceRoot 'src') -Destination $StagedRuntime -Recurse
    Copy-Item -LiteralPath (Join-Path $SourceRoot 'pyproject.toml') -Destination $StagedRuntime
    # Do not ship interpreter caches; launcher invocations must not mutate owned payloads.
    Get-ChildItem -LiteralPath $StagedRuntime -Directory -Recurse -Filter __pycache__ | ForEach-Object {
        $CachePath = Assert-P2SChildPath $_.FullName $StagedRuntime 'staged cache'
        Remove-Item -LiteralPath $CachePath -Recurse -Force
    }
    $PriorPythonPath = $env:PYTHONPATH
    try {
        $StagedSource = Join-Path $StagedRuntime 'src'
        $env:PYTHONPATH = $StagedSource
        $StageProbe = 'import pathlib,runpy,sys; root=pathlib.Path(sys.argv[1]).resolve(); import p2s_coord; origin=pathlib.Path(p2s_coord.__file__).resolve(); origin.is_relative_to(root) or sys.exit("staged package origin mismatch"); sys.argv=["p2s-coord","version"]; runpy.run_module("p2s_coord",run_name="__main__")'
        $RuntimeVersion = & $Python -P -B -c $StageProbe $StagedSource
        if ($LASTEXITCODE -ne 0 -or $RuntimeVersion -ne $Version) { throw 'Staged runtime version validation failed' }
    } finally { $env:PYTHONPATH = $PriorPythonPath }
    $StagedPlugin = Join-Path $Transaction 'plugin'
    New-Item -ItemType Directory -Path $StagedPlugin | Out-Null
    Copy-Item -LiteralPath (Join-Path $SourceRoot '.codex-plugin') -Destination $StagedPlugin -Recurse
    Copy-Item -LiteralPath (Join-Path $SourceRoot 'skills') -Destination $StagedPlugin -Recurse
    $PluginMetadataPath = Join-Path $StagedPlugin '.codex-plugin\plugin.json'
    $PluginMetadata = Get-Content -Raw -LiteralPath $PluginMetadataPath | ConvertFrom-Json -AsHashtable
    $PluginMetadata.version = $Version
    Write-P2SJsonAtomic $PluginMetadataPath $PluginMetadata
    $StagedBin = Join-Path $Transaction 'bin'
    New-Item -ItemType Directory -Path $StagedBin | Out-Null
    $LauncherText = @'
@echo off
setlocal DisableDelayedExpansion
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONPATH="
set "P2S_PYTHON_RELATIVE="
set /p "P2S_PYTHON_RELATIVE="<"%~dp0python-relative.txt"
if not defined P2S_PYTHON_RELATIVE (
  echo P2S launcher failed: installed Python relative path is missing 1>&2
  exit /b 1
)
:prepare_alias
set "P2S_PYTHON_ALIAS=p2s-python-%RANDOM%-%RANDOM%-%RANDOM%"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0p2s-coord.ps1" Prepare
if errorlevel 75 goto prepare_alias
if errorlevel 1 exit /b %ERRORLEVEL%
"%TEMP%\%P2S_PYTHON_ALIAS%\%P2S_PYTHON_RELATIVE%" -P -B "%~dp0p2s-coord.py" "%~dp0..\current.json" %*
set "P2S_EXIT_CODE=%ERRORLEVEL%"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0p2s-coord.ps1"
if errorlevel 1 exit /b %ERRORLEVEL%
exit /b %P2S_EXIT_CODE%
'@
    $LauncherHelperText = @'
[CmdletBinding()]
param([ValidateSet('Prepare', 'Cleanup')][string]$Action = 'Cleanup')

$ErrorActionPreference = 'Stop'

function Assert-P2SPythonAlias([string]$AliasPath, [string]$ExpectedTarget) {
    $Alias = Get-Item -LiteralPath $AliasPath -Force
    if (-not ($Alias.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        $Alias.LinkType -ne 'Junction') {
        throw 'Python alias is not a junction'
    }
    $AliasTargets = @($Alias.Target)
    if ($AliasTargets.Count -ne 1 -or [string]::IsNullOrWhiteSpace([string]$AliasTargets[0])) {
        throw 'Python alias target is invalid'
    }
    $AliasTarget = [IO.Path]::GetFullPath([string]$AliasTargets[0]).TrimEnd('\')
    if (-not [string]::Equals($AliasTarget, $ExpectedTarget, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Python alias target does not match installed Python target'
    }
}

try {
    $AliasName = $env:P2S_PYTHON_ALIAS
    if ($AliasName -cnotmatch '^p2s-python-[0-9]+-[0-9]+-[0-9]+$') {
        throw 'invalid Python alias name'
    }
    $Temp = [string]$env:TEMP
    if ([string]::IsNullOrWhiteSpace($Temp) -or $Temp -notmatch '^[A-Za-z]:\\' -or
        -not (Test-Path -LiteralPath $Temp -PathType Container)) {
        throw 'invalid temporary directory'
    }
    $TempRoot = [IO.Path]::GetFullPath($Temp).TrimEnd('\') + '\'
    $AliasPath = [IO.Path]::GetFullPath((Join-Path $TempRoot $AliasName))
    if (-not $AliasPath.StartsWith($TempRoot, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'invalid Python alias path'
    }
    $ExistingAlias = Get-Item -LiteralPath $AliasPath -Force -ErrorAction SilentlyContinue
    if ($Action -eq 'Prepare' -and $null -ne $ExistingAlias) { exit 75 }
    $PythonRelative = (Get-Content -Raw -Encoding ascii -LiteralPath (Join-Path $PSScriptRoot 'python-relative.txt')).TrimEnd([char]13, [char]10)
    $RelativeParts = @($PythonRelative -split '\\')
    if ($PythonRelative -notmatch '^[A-Za-z0-9._-]+(?:\\[A-Za-z0-9._-]+)*$' -or
        @($RelativeParts | Where-Object { $_ -eq '.' -or $_ -eq '..' }).Count -ne 0) {
        throw 'installed Python relative path is invalid'
    }
    $PythonTarget = (Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $PSScriptRoot 'python-target.txt')).TrimEnd([char]13, [char]10)
    $Python = (Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $PSScriptRoot 'python-path.txt')).TrimEnd([char]13, [char]10)
    if ([string]::IsNullOrWhiteSpace($PythonTarget) -or $PythonTarget -notmatch '^[A-Za-z]:\\' -or
        [string]::IsNullOrWhiteSpace($Python) -or $Python -notmatch '^[A-Za-z]:\\') {
        throw 'installed Python path is invalid'
    }
    $PythonTargetFull = [IO.Path]::GetFullPath($PythonTarget).TrimEnd('\')
    $PythonFull = [IO.Path]::GetFullPath($Python)
    $PythonCandidate = [IO.Path]::GetFullPath((Join-Path $PythonTargetFull $PythonRelative))
    $PythonTargetRoot = $PythonTargetFull + '\'
    if (-not (Test-Path -LiteralPath $PythonTargetFull -PathType Container) -or
        -not (Test-Path -LiteralPath $PythonFull -PathType Leaf) -or
        -not $PythonCandidate.StartsWith($PythonTargetRoot, [StringComparison]::OrdinalIgnoreCase) -or
        -not [string]::Equals($PythonCandidate, $PythonFull, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'installed Python relative path or target is invalid'
    }
    $Current = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $PSScriptRoot '..\current.json') | ConvertFrom-Json
    $CurrentPython = [string]$Current.python
    if ([string]::IsNullOrWhiteSpace($CurrentPython) -or $CurrentPython -notmatch '^[A-Za-z]:\\') {
        throw 'current.json python is missing or invalid'
    }
    $CurrentPythonFull = [IO.Path]::GetFullPath($CurrentPython)
    if (-not (Test-Path -LiteralPath $CurrentPythonFull -PathType Leaf)) {
        throw 'current.json python executable does not exist'
    }
    if (-not [string]::Equals($CurrentPythonFull, $PythonFull, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'current.json python does not match exact interpreter metadata'
    }
    if ($Action -eq 'Cleanup') {
        if ($null -eq $ExistingAlias) { exit 0 }
        Assert-P2SPythonAlias $AliasPath $PythonTargetFull
        [IO.Directory]::Delete($AliasPath)
        exit 0
    }
    try {
        New-Item -ItemType Junction -Path $AliasPath -Target $PythonTargetFull | Out-Null
    } catch {
        if ($null -ne (Get-Item -LiteralPath $AliasPath -Force -ErrorAction SilentlyContinue)) { exit 75 }
        throw
    }
    Assert-P2SPythonAlias $AliasPath $PythonTargetFull
    exit 0
} catch {
    [Console]::Error.WriteLine("P2S launcher failed: $($_.Exception.Message)")
    exit 1
}
'@
    $LauncherShimText = @'
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tomllib


def required_text(current: object, name: str) -> str:
    if not isinstance(current, dict):
        raise ValueError("current.json must contain an object")
    value = current.get(name)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"current.json {name} is missing")
    return value


def main(argv: list[str]) -> int:
    try:
        if not argv:
            raise ValueError("current.json path is missing")
        current_path = Path(argv[0])
        user_argv = argv[1:]
        current = json.loads(current_path.read_text(encoding="utf-8"))
        runtime = Path(required_text(current, "runtime"))
        python = Path(required_text(current, "python"))
        version = required_text(current, "version")
        if not runtime.is_dir():
            raise ValueError("current.json runtime directory does not exist")
        if not python.is_file():
            raise ValueError("current.json python executable does not exist")
        actual_python = os.path.normcase(os.path.realpath(sys.executable))
        expected_python = os.path.normcase(os.path.realpath(python))
        if actual_python != expected_python:
            raise ValueError("current.json python does not match exact interpreter")
        source_root = (runtime / "src").resolve()
        package_init = source_root / "p2s_coord" / "__init__.py"
        project_path = runtime / "pyproject.toml"
        if not package_init.is_file():
            raise ValueError("installed runtime package is missing")
        if not project_path.is_file():
            raise ValueError("installed runtime pyproject.toml is missing")
        with project_path.open("rb") as stream:
            project_version = tomllib.load(stream).get("project", {}).get("version")
        if project_version != version:
            raise ValueError("current.json version does not match installed runtime")
        sys.path.insert(0, str(source_root))
        import p2s_coord
        package_file = getattr(p2s_coord, "__file__", None)
        if package_file is None or not Path(package_file).resolve().is_relative_to(source_root):
            raise ValueError("imported p2s_coord is outside installed runtime")
        if p2s_coord.__version__ != version:
            raise ValueError("imported p2s_coord version does not match current.json")
        from p2s_coord.cli import main as cli_main
        return cli_main(user_argv)
    except Exception as error:
        print(f"P2S launcher failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
'@
    $LauncherText | Set-Content -LiteralPath (Join-Path $StagedBin 'p2s-coord.cmd') -Encoding ascii
    $LauncherHelperText | Set-Content -LiteralPath (Join-Path $StagedBin 'p2s-coord.ps1') -Encoding ascii
    $LauncherShimText | Set-Content -LiteralPath (Join-Path $StagedBin 'p2s-coord.py') -Encoding ascii
    $Python | Set-Content -LiteralPath (Join-Path $StagedBin 'python-path.txt') -Encoding utf8NoBOM
    $PythonDirectory = Split-Path -Parent $Python
    $PythonParent = Split-Path -Parent $PythonDirectory
    if (Test-Path -LiteralPath (Join-Path $PythonParent 'pyvenv.cfg') -PathType Leaf) {
        $PythonTarget = $PythonParent
        $PythonRelative = Join-Path ([IO.Path]::GetFileName($PythonDirectory)) ([IO.Path]::GetFileName($Python))
    } else {
        $PythonTarget = $PythonDirectory
        $PythonRelative = [IO.Path]::GetFileName($Python)
    }
    if ($PythonRelative -notmatch '^[A-Za-z0-9._-]+(?:\\[A-Za-z0-9._-]+)*$') {
        throw 'Python executable relative path must contain only ASCII-safe path components'
    }
    $PythonTarget | Set-Content -LiteralPath (Join-Path $StagedBin 'python-target.txt') -Encoding utf8NoBOM
    $PythonRelative | Set-Content -LiteralPath (Join-Path $StagedBin 'python-relative.txt') -Encoding ascii
    $Components = @{
        runtime = New-P2SStagedComponent $StagedRuntime $RuntimeTarget $InstallationId
        launcher = New-P2SStagedComponent $StagedBin $BinTarget $InstallationId
        codexPlugin = New-P2SStagedComponent $StagedPlugin $CodexPluginRoot $InstallationId
        claudeSkills = @()
        codexSkills = @()
    }
    Add-P2SSwap $Operations $StagedRuntime $RuntimeTarget $OldRuntime $Transaction
    Add-P2SSwap $Operations $StagedBin $BinTarget $BinTarget $Transaction
    Add-P2SSwap $Operations $StagedPlugin $CodexPluginRoot $CodexPluginRoot $Transaction
    for ($Index = 0; $Index -lt $Skills.Count; $Index++) {
        $StagedSkill = Join-Path $Transaction ("skill-" + $Index)
        Copy-Item -LiteralPath $Skills[$Index].FullName -Destination $StagedSkill -Recurse
        if (-not (Test-Path -LiteralPath (Join-Path $StagedSkill 'SKILL.md') -PathType Leaf)) { throw 'Missing staged SKILL.md' }
        $Components.claudeSkills += New-P2SStagedComponent $StagedSkill $SkillTargets[$Index] $InstallationId
        Add-P2SSwap $Operations $StagedSkill $SkillTargets[$Index] $SkillTargets[$Index] $Transaction
    }
    for ($Index = 0; $Index -lt $CodexSkills.Count; $Index++) {
        $StagedSkill = Join-Path $Transaction ("codex-skill-" + $Index)
        Copy-Item -LiteralPath $CodexSkills[$Index].FullName -Destination $StagedSkill -Recurse
        if (-not (Test-Path -LiteralPath (Join-Path $StagedSkill 'SKILL.md') -PathType Leaf)) { throw 'Missing staged Codex SKILL.md' }
        $Components.codexSkills += New-P2SStagedComponent $StagedSkill $CodexSkillTargets[$Index] $InstallationId
        Add-P2SSwap $Operations $StagedSkill $CodexSkillTargets[$Index] $CodexSkillTargets[$Index] $Transaction
    }
    $StagedCurrent = Join-Path $Transaction 'current.json'
    Write-P2SJsonAtomic $StagedCurrent @{ version = $Version; runtime = $RuntimeTarget; python = $Python }
    $StagedManifest = Join-Path $Transaction 'install-manifest.json'
    Write-P2SJsonAtomic $StagedManifest @{ schemaVersion = 1; packageVersion = $Version; installationId = $InstallationId; components = $Components }
    Read-P2SManifest $StagedManifest | Out-Null
    Add-P2SSwap $Operations $StagedCurrent $CurrentPath $CurrentPath $Transaction
    Add-P2SSwap $Operations $StagedManifest $ManifestPath $ManifestPath $Transaction
}

function Assert-P2SSafeRoot([string]$Value, [string]$Label) {
    if ([string]::IsNullOrWhiteSpace($Value)) { throw "$Label must not be empty" }
    $Full = [IO.Path]::GetFullPath($Value).TrimEnd('\')
    $DriveRoot = [IO.Path]::GetPathRoot($Full).TrimEnd('\')
    $UserRoot = [IO.Path]::GetFullPath([Environment]::GetFolderPath('UserProfile')).TrimEnd('\')
    if ($Full -eq $DriveRoot -or $Full -eq $UserRoot) { throw "$Label is too broad for recursive operations: $Full" }
    $Ancestor = $Full
    while ($Ancestor) {
        if ((Test-Path -LiteralPath $Ancestor) -and
            ((Get-Item -LiteralPath $Ancestor -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "$Label must not traverse a link: $Ancestor"
        }
        $Ancestor = Split-Path -Parent $Ancestor
    }
    return $Full
}

function Assert-P2SChildPath([string]$Child, [string]$Parent, [string]$Label) {
    $ChildFull = [IO.Path]::GetFullPath($Child)
    $ParentFull = [IO.Path]::GetFullPath($Parent).TrimEnd('\') + '\'
    if (-not $ChildFull.StartsWith($ParentFull, [StringComparison]::OrdinalIgnoreCase)) {
        throw "$Label escapes its owned root: $ChildFull"
    }
    return $ChildFull
}

function Resolve-P2SPython([string]$Launcher = 'py') {
    try {
        $global:LASTEXITCODE = 0
        $Result = & $Launcher -3 -c 'import json,sys; print(json.dumps({"executable":sys.executable,"version":list(sys.version_info[:3])}))' 2>&1
        if ($LASTEXITCODE -ne 0) { throw 'Python launcher failed' }
        $Info = ($Result -join [Environment]::NewLine) | ConvertFrom-Json
        $Version = [version]::new([int]$Info.version[0], [int]$Info.version[1], [int]$Info.version[2])
        if ($Version -lt [version]'3.11.0' -or
            -not [IO.Path]::IsPathFullyQualified($Info.executable) -or
            -not (Test-Path -LiteralPath $Info.executable -PathType Leaf)) { throw 'unsupported Python' }
        return [string]$Info.executable
    } catch { throw "Python 3.11 or newer is required. $($_.Exception.Message)" }
}

function New-P2SDirectory([string]$Path, $CreatedDirectories) {
    if (Test-Path -LiteralPath $Path -PathType Container) { return }
    if (Test-Path -LiteralPath $Path) { throw "Directory path is occupied: $Path" }
    $Parent = Split-Path -Parent $Path
    if ($Parent) { New-P2SDirectory $Parent $CreatedDirectories }
    New-Item -ItemType Directory -Path $Path | Out-Null
    $CreatedDirectories.Add($Path)
}

function Add-P2SSwap($Operations, [string]$Staged, [string]$Target, [string]$OldPath, [string]$Transaction) {
    $Operations.Add(@{
        staged = $Staged; target = $Target; oldPath = $OldPath
        backup = Join-Path $Transaction ("backup-" + $Operations.Count)
        movedOld = $false; movedNew = $false
    })
}

function Invoke-P2SSwap($Operation, $CreatedDirectories) {
    New-P2SDirectory (Split-Path -Parent $Operation.target) $CreatedDirectories
    if ($Operation.oldPath -and (Test-Path -LiteralPath $Operation.oldPath)) {
        Move-Item -LiteralPath $Operation.oldPath -Destination $Operation.backup
        $Operation.movedOld = $true
    }
    if (Test-Path -LiteralPath $Operation.target) { throw "Swap target is occupied: $($Operation.target)" }
    Move-Item -LiteralPath $Operation.staged -Destination $Operation.target
    $Operation.movedNew = $true
}

function Undo-P2SSwaps($Operations) {
    $Failures = [Collections.Generic.List[string]]::new()
    for ($Index = $Operations.Count - 1; $Index -ge 0; $Index--) {
        $Operation = $Operations[$Index]
        try {
            if ($Operation.movedNew) {
                # Move the new payload back into the private transaction, preserving it if rollback fails.
                Move-Item -LiteralPath $Operation.target -Destination $Operation.staged
            }
            if ($Operation.movedOld) { Move-Item -LiteralPath $Operation.backup -Destination $Operation.oldPath }
        } catch { $Failures.Add($_.Exception.Message) }
    }
    if ($Failures.Count) { throw ($Failures -join '; ') }
}

function New-P2SStagedComponent([string]$Path, [string]$Target, [string]$InstallationId) {
    $Hash = Get-P2SDirectoryHash $Path
    Write-P2SOwnerMarker $Path $InstallationId $Hash
    Assert-P2SOwnedDirectory $Path $InstallationId $Hash
    return @{path = $Target; payloadHash = $Hash}
}

Export-ModuleMember -Function *-P2S*
