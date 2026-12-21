#requires -Version 5.1
[CmdletBinding()]
param(
 [Parameter(Mandatory=$true)][ValidateSet('install','check','update','remove')][string]$Action,
 [Parameter(Mandatory=$true)][string]$Project
)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
function Run-Git([string[]]$Arguments) {
    $result = & git @Arguments
    if ($LASTEXITCODE -ne 0) { throw "git failed: $Arguments" }
    return $result
}
function Alias-Value([string]$Name) {
    $values = @(& git config --get-all "alias.$Name")
    if ($LASTEXITCODE -eq 1) { return $null }
    if ($LASTEXITCODE -ne 0 -or $values.Count -ne 1) { throw "Ambiguous alias: $Name" }
    return $values[0]
}
function Assert-Plain([string]$Path) {
    if (Test-Path -LiteralPath $Path) {
        $item=Get-Item -LiteralPath $Path -Force
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Linked path: $Path" }
    }
}
function File-Hash([string]$Path) {
    $sha=[Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($sha.ComputeHash([IO.File]::ReadAllBytes($Path))).Replace('-','') }
    finally { $sha.Dispose() }
}
$root=(Resolve-Path -LiteralPath $Project).Path
$aliases=@{job='!sh .git/p2s-job-handoff/job.sh'; p2s='!sh .git/p2s-job-handoff/p2s-snap.sh'}
$state=Join-Path $root '.git/p2s-job-handoff'
$manifest=Join-Path $state 'installed.json'
$utf8=New-Object Text.UTF8Encoding($false)
$version='1.0.0'
foreach ($n in 'GIT_DIR','GIT_WORK_TREE','GIT_COMMON_DIR','GIT_CONFIG','GIT_CONFIG_COUNT','GIT_INDEX_FILE') {
    if ([Environment]::GetEnvironmentVariable($n)) {throw "Unexpected environment: $n"}
}
Assert-Plain $root
Push-Location -LiteralPath $root
try {
    if (!(Test-Path -LiteralPath '.git' -PathType Container)) { throw 'Choose a regular Git repository root.' }
    foreach ($item in '.git','.git/config',$state,$manifest,'.p2s','.p2s/busy.tsv') {Assert-Plain $item}
    if ((Run-Git @('rev-parse','--is-inside-work-tree')) -ne 'true') {throw 'No working tree'}
    if (@(Run-Git @('worktree','list','--porcelain') | Where-Object {$_ -like 'worktree *'}).Count -gt 1) {throw 'Shared Git worktrees are not supported.'}
    $legacy=@{}; $targets=[ordered]@{}
    foreach ($name in 'job.sh','p2s-snap.sh','LICENSE') { $targets[(Join-Path $state $name)]=$name }
    foreach ($app in '.claude','.agents','.opencode') {
        $appRoot=Join-Path $root $app
        Assert-Plain $appRoot
        $skills=Join-Path $appRoot 'skills'
        if ($app -eq '.agents' -and (Test-Path -LiteralPath $skills)) {
            $item=Get-Item -LiteralPath $skills -Force
            if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
                $shared=[IO.Path]::GetFullPath((Join-Path $root '.claude/skills'))
                if ($item.LinkType -eq 'Junction' -and [string]$item.Target -eq $shared) {continue}
            }
        }
        Assert-Plain $skills
        $legacyFolder=Join-Path $skills 'p2s-job-handoff'
        Assert-Plain $legacyFolder
        if(Test-Path -LiteralPath $legacyFolder){
            if($Action -ne 'update'){throw 'Use update for legacy skills'}
            foreach($pair in @(@('SKILL.md','SKILL.md'),@('.gitignore','ignore.txt'))){
                $path=Join-Path $legacyFolder $pair[0]
                Assert-Plain $path
                $legacy[$path]=$pair[1]
            }
        }
        foreach($kind in 'handoff','resume','check'){
            $folder=Join-Path $skills "p2s-agent-coordinator-$kind"
            Assert-Plain $folder
            if (($Action -eq 'install' -or (Test-Path -LiteralPath $legacyFolder)) -and (Test-Path -LiteralPath $folder)) {throw "Existing skill: $folder"}
            $targets[(Join-Path $folder 'SKILL.md')]=if($kind -eq 'handoff'){'SKILL.md'}else{"$kind.md"}
            $targets[(Join-Path $folder '.gitignore')]='ignore.txt'
        }
    }
    $files=@($targets.Keys)
    foreach ($file in $files) {Assert-Plain $file}
    if ($Action -eq 'install') {
        if (Test-Path -LiteralPath $state) {throw 'Already installed. Use check or update.'}
        foreach ($name in $aliases.Keys) {if ($null -ne (Alias-Value $name)) { throw "Existing alias: $name" }}
    } else {
        $meta=Get-Content -LiteralPath $manifest -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($meta.id -ne 'p2s-job-handoff' -or $meta.count -ne $(if($legacy.Count){3+$legacy.Count}else{$files.Count})) {throw 'Installation layout changed.'}
        foreach ($name in $aliases.Keys) {
            if ((Alias-Value $name) -cne $aliases[$name] -or (Run-Git @('config','--local','--get',"alias.$name")) -cne $aliases[$name]) {throw "Alias changed: $name"}
        }
        $inspect=$targets
        if($legacy.Count){
            $inspect=$legacy.Clone()
            foreach($file in $files){
                if((Split-Path $file -Parent) -eq $state){$inspect[$file]=$targets[$file]}
                elseif(Test-Path -LiteralPath $file){throw "Conflict: $file"}
            }
        }
        foreach ($file in $inspect.Keys) {
            $source=$inspect[$file]
            if ((File-Hash $file) -ne $meta.hashes.$source) {throw "Modified file preserved: $file"}
        }
        if ($Action -eq 'check') {
            if ((Run-Git @('p2s','files-version')) -ne 'p2s-files-v3') {throw 'Protocol mismatch'}
            Write-Output "OK $($meta.version)"
            return
        }
    }
    if ((Test-Path -LiteralPath '.p2s/busy.tsv.lock') -or ((Test-Path -LiteralPath '.p2s/busy.tsv') -and (Select-String -LiteralPath '.p2s/busy.tsv' -Pattern '\twork$' -Quiet))) {throw 'Active work. Finish before changing installation.'}
    $hashes=@{}
    if ($Action -ne 'remove') {
        foreach ($source in $targets.Values) {
            $hashes[$source]=File-Hash (Join-Path $PSScriptRoot $source)
        }
        $required=@{}
        foreach ($name in (@($hashes.Keys) + @('install.ps1','README.md'))) { $required[$name]=$true }
        foreach ($line in Get-Content -LiteralPath (Join-Path $PSScriptRoot 'SHA256SUMS') -Encoding UTF8) {
            if ($line -notmatch '^([A-Fa-f0-9]{64})  ([A-Za-z0-9_.-]+)$') {throw 'Invalid checksum list'}
            $filename=$Matches[2]
            if (!$required.ContainsKey($filename)) {throw 'Unexpected checksum entry'}
            if ((File-Hash (Join-Path $PSScriptRoot $filename)) -ne $Matches[1]) {throw 'Package checksum mismatch'}
            $required.Remove($filename)
        }
        if ($required.Count) {throw 'Incomplete checksum list'}
    }
    $dirs=@(($files + @($legacy.Keys)) | ForEach-Object { Split-Path -Parent $_ } | Select-Object -Unique)
    $saved=@{}
    foreach ($file in ($files + @($legacy.Keys) + @($manifest))) {
        if (Test-Path -LiteralPath $file) { $saved[$file]=[IO.File]::ReadAllBytes($file) }
    }
    $changed=@()
    try {
        if ($Action -eq 'remove') {
            foreach ($name in $aliases.Keys) {
                Run-Git @('config','--local','--unset',"alias.$name")
                $changed+=$name
            }
            foreach ($file in ($files + @($legacy.Keys) + @($manifest))) {Remove-Item -Force -LiteralPath $file}
        } else {
            foreach ($dir in $dirs) { [void][IO.Directory]::CreateDirectory($dir) }
            foreach ($file in $files) {
                $source=$targets[$file]
                [IO.File]::Copy((Join-Path $PSScriptRoot $source),$file,($Action -eq 'update'))
                if ((File-Hash $file) -ne $hashes[$source]) { throw 'Copy failed' }
            }
            foreach($outdated in $legacy.Keys){
                if((File-Hash $outdated) -ne $meta.hashes.($legacy[$outdated])){throw 'Concurrent edit'}
                Remove-Item -LiteralPath $outdated -Force
            }
            $data=@{skillVersion='1.1.2';id='p2s-job-handoff';version=$version;hashes=$hashes;count=$files.Count} | ConvertTo-Json
            [IO.File]::WriteAllText($manifest,$data,$utf8)
            if ($Action -eq 'install') {
                foreach ($name in $aliases.Keys) {
                    Run-Git @('config','--local',"alias.$name",$aliases[$name])
                    $changed+=$name
                }
            }
            if ((Run-Git @('p2s','files-version')) -ne 'p2s-files-v3') {throw 'Protocol mismatch'}
        }
    } catch {
        foreach ($name in $changed) {
            if ($Action -eq 'install') { & git config --local --unset "alias.$name" }
            else { & git config --local "alias.$name" $aliases[$name] }
        }
        foreach ($file in ($files + @($legacy.Keys) + @($manifest))) {
            if ($saved.ContainsKey($file)) { [IO.File]::WriteAllBytes($file,$saved[$file]) }
            elseif (Test-Path -LiteralPath $file -PathType Leaf) {Remove-Item -Force -LiteralPath $file}
        }
        throw
    } finally {
        foreach ($dir in $dirs) {
            if ((Test-Path -LiteralPath $dir) -and !([IO.Directory]::GetFileSystemEntries($dir).Length)) { [IO.Directory]::Delete($dir) }
        }
    }
    Write-Output "OK $Action"
} finally { Pop-Location }
