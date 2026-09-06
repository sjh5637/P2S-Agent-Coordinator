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


function New-P2SInstallationStage {
    param(
        [string]$SourceRoot, [string]$Transaction, [string]$RuntimeTarget,
        [string]$BinTarget, [string]$CodexPluginRoot, [string]$InstallationId,
        [string]$Python, [string]$Version, [string]$OldRuntime,
        [string]$CurrentPath, [string]$ManifestPath, $Skills, $SkillTargets, $Operations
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
setlocal
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONPATH="
set "P2S_PYTHON="
set /p "P2S_PYTHON="<"%~dp0python-path.txt"
if not defined P2S_PYTHON (
  echo P2S launcher failed: installed Python path is missing 1>&2
  exit /b 1
)
"%P2S_PYTHON%" -P -B "%~dp0p2s-coord.py" "%~dp0..\current.json" %*
exit /b %ERRORLEVEL%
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
        return cli_main(argv[1:])
    except Exception as error:
        print(f"P2S launcher failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
'@
    $LauncherText | Set-Content -LiteralPath (Join-Path $StagedBin 'p2s-coord.cmd') -Encoding ascii
    $LauncherShimText | Set-Content -LiteralPath (Join-Path $StagedBin 'p2s-coord.py') -Encoding ascii
    $Python | Set-Content -LiteralPath (Join-Path $StagedBin 'python-path.txt') -Encoding utf8NoBOM
    $Components = @{
        runtime = New-P2SStagedComponent $StagedRuntime $RuntimeTarget $InstallationId
        launcher = New-P2SStagedComponent $StagedBin $BinTarget $InstallationId
        codexPlugin = New-P2SStagedComponent $StagedPlugin $CodexPluginRoot $InstallationId
        claudeSkills = @()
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
