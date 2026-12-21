#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidateSet('verify','prepare','install','check','config','update','remove')][string]$Action,
    [string]$Project,
    [ValidateSet('codex','claude','opencode')][string]$Client='codex',
    [switch]$Offline
)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$kit=Join-Path $PSScriptRoot 'core'
$server=Join-Path $PSScriptRoot 'server'
$venv=Join-Path $PSScriptRoot '.venv'
$python=Join-Path $venv 'Scripts/python.exe'
$lock=Join-Path $server 'requirements.lock'
$marker=Join-Path $venv '.p2s-ready'
function Get-PackageDigest([string]$Path) {
    $sha=[Security.Cryptography.SHA256]::Create()
    try {return [BitConverter]::ToString($sha.ComputeHash([IO.File]::ReadAllBytes($Path))).Replace('-','')}
    finally {$sha.Dispose()}
}
function Assert-PackageFile([string]$Path) {
    $item=Get-Item -LiteralPath $Path -Force
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {throw "Unexpected link: $Path"}
}
foreach ($file in @($kit,$server,(Join-Path $PSScriptRoot 'SHA256SUMS'))) {Assert-PackageFile $file}
$required=@('setup.ps1','README.md','core/install.ps1','core/README.md','core/SHA256SUMS','core/LICENSE','core/ignore.txt','core/SKILL.md','core/check.md','core/resume.md','server/migrate.py','core/job.sh','core/p2s-snap.sh','server/config.py','server/p2s_job.py','server/requirements.lock','server/README.md')
foreach ($line in Get-Content -LiteralPath (Join-Path $PSScriptRoot 'SHA256SUMS') -Encoding utf8) {
    if ($line -cnotmatch '^([0-9a-f]{64})  ([\w./-]+)$') {throw 'Bad checksum record'}
    $name=$Matches[2]
    $hash=$Matches[1]
    if ($required -cnotcontains $name) {throw "Unexpected checksum: $name"}
    $file=Join-Path $PSScriptRoot $name
    Assert-PackageFile $file
    if ((Get-PackageDigest $file) -ne $hash) {throw "Changed file: $name"}
    $required=@($required | Where-Object {$_ -cne $name})
}
if ($required.Count) {throw 'Incomplete checksum list'}
if ($Action -eq 'verify') {Write-Output 'OK package'; return}
if ($Action -ne 'prepare') {
    if (!$Project) {throw '-Project is required'}
    $root=(Resolve-Path -LiteralPath $Project).Path
    if (!(Test-Path -LiteralPath (Join-Path $root '.git') -PathType Container)) {throw 'Choose a Git root'}
    if (($PSScriptRoot+'\').StartsWith($root.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase)) {throw 'Extract outside the project'}
}
if ($Action -in 'prepare','install') {
    if (!(Test-Path -LiteralPath $venv)) {
        $options=@('--no-config')
        if ($Offline) {$options+='--offline'}
        & uv @options venv --python 3.13 $venv
        if ($LASTEXITCODE) {throw 'Cannot create environment'}
        & uv @options pip install --python $python --only-binary :all: --require-hashes -r $lock
        if ($LASTEXITCODE) {throw 'Dependency installation failed. Retry from a fresh extraction.'}
        & uv @options pip check --python $python
        if ($LASTEXITCODE) {throw 'Dependency conflict'}
        [IO.File]::WriteAllText($marker,(Get-PackageDigest $lock))
    }
}
if ($Action -ne 'remove') {
    foreach ($file in @($venv,(Join-Path $venv 'Scripts'),$marker,$python)) {Assert-PackageFile $file}
    if ([IO.File]::ReadAllText($marker) -ne (Get-PackageDigest $lock)) {throw 'Use a fresh extraction'}
    & $python -I -B -c "import mcp,sys,importlib.metadata as md; assert sys.version_info[:2]==(3,13) and md.version('mcp')=='1.30.0'"
    if ($LASTEXITCODE) {throw 'Incompatible environment'}
}
if ($Action -eq 'prepare') {Write-Output 'OK environment';return}
if ($Action -eq 'update') {
    & $python -B -X utf8 (Join-Path $server 'migrate.py') $root
    if ($LASTEXITCODE) {throw 'Update failed'}
    return
}
if ($Action -in 'install','remove') {
    & (Join-Path $kit 'install.ps1') -Action $Action -Project $root
    if ($Action -eq 'remove') {return}
}
& (Join-Path $kit 'install.ps1') -Action check -Project $root
if ($Action -in 'config','install') {
    & $python -B -X utf8 (Join-Path $server 'config.py') $Client --project $root
    if ($LASTEXITCODE) {throw 'Could not generate client settings'}
}
