# Run from an Administrator PowerShell window.
# Remaining arguments are passed to the shared TV setup wizard.
$ErrorActionPreference = 'Stop'
$wizardArgs = @($args)
if ($wizardArgs -contains '--help' -or $wizardArgs -contains '-h') {
    Write-Output 'Usage: .\requirements.ps1 [requirements.py options]'
    Write-Output 'Installs Python, Git, OpenSSH client, Node/npm and webOS CLI.'
    exit 0
}
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run this script in an Administrator PowerShell window to enable OpenSSH client.'
}
if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    throw 'Install Microsoft App Installer (winget) from the Microsoft Store, then rerun.'
}
function Install-WingetPackage([string]$Id) {
    & winget install --exact --id $Id --accept-package-agreements --accept-source-agreements --disable-interactivity
    if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne -1978335189) {
        throw "winget failed installing $Id (exit $LASTEXITCODE)."
    }
}
function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
}
$python = Get-Command python.exe -ErrorAction SilentlyContinue
$pythonReady = $false
if ($python -and $python.Source -notlike '*\WindowsApps\*') {
    & $python.Source -c 'import sys; sys.exit(0 if sys.version_info >= (3,9) else 1)'
    $pythonReady = $LASTEXITCODE -eq 0
}
if (-not $pythonReady) { Install-WingetPackage 'Python.Python.3.13' }
if (-not (Get-Command git.exe -ErrorAction SilentlyContinue)) { Install-WingetPackage 'Git.Git' }
$capability = Get-WindowsCapability -Online -Name 'OpenSSH.Client~~~~0.0.1.0'
if ($capability.State -ne 'Installed') {
    $result = Add-WindowsCapability -Online -Name 'OpenSSH.Client~~~~0.0.1.0'
    if ($result.RestartNeeded) { throw 'Restart Windows, then rerun requirements.ps1.' }
}
Refresh-Path
& {
    $nodeReady = $false
    if (Get-Command node.exe -ErrorAction SilentlyContinue) {
        & node.exe -e 'process.exit(parseInt(process.versions.node,10) >= 20 ? 0 : 1)'
        $nodeReady = $LASTEXITCODE -eq 0
    }
    if (-not $nodeReady -or -not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
        Install-WingetPackage 'OpenJS.NodeJS.LTS'
        Refresh-Path
    }
    if (-not (Get-Command ares-setup-device -ErrorAction SilentlyContinue) -or
        -not (Get-Command ares-novacom -ErrorAction SilentlyContinue)) {
        & npm.cmd install -g '@webos-tools/cli'
        if ($LASTEXITCODE -ne 0) { throw 'webOS CLI installation failed.' }
        Refresh-Path
    }
}
foreach ($command in @('git.exe', 'ssh.exe', 'ssh-keygen.exe')) {
    if (-not (Get-Command $command -ErrorAction SilentlyContinue)) { throw "$command is unavailable. Reopen PowerShell and rerun." }
}
# Prefer the launcher: WindowsApps aliases or an older python.exe can precede a new install.
$pythonPath = $null
if (Get-Command py.exe -ErrorAction SilentlyContinue) {
    $candidate = & py.exe -3 -c 'import sys; assert sys.version_info >= (3,9); print(sys.executable)'
    if ($LASTEXITCODE -eq 0) { $pythonPath = $candidate }
}
if (-not $pythonPath) {
    $python = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($python -and $python.Source -notlike '*\WindowsApps\*') {
        $candidate = & $python.Source -c 'import sys; assert sys.version_info >= (3,9); print(sys.executable)'
        if ($LASTEXITCODE -eq 0) { $pythonPath = $candidate }
    }
}
if (-not $pythonPath) { throw 'Python 3.9+ is unavailable. Reopen PowerShell and rerun.' }
& $pythonPath (Join-Path $PSScriptRoot 'requirements.py') @wizardArgs
exit $LASTEXITCODE
