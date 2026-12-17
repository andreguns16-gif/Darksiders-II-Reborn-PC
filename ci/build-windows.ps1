# Hosted Windows build only. Never runs the game, changes hosts or requests UAC.
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted') {
    throw 'This script is only for an ephemeral GitHub-hosted runner.'
}
$root = (Resolve-Path "$PSScriptRoot\..").Path
$python = (Get-Command python.exe -ErrorAction Stop).Source
$user = 'RebornBuild'
$password = ConvertTo-SecureString (([guid]::NewGuid().ToString('N')) + 'Aa!9') -AsPlainText -Force
New-LocalUser -Name $user -Password $password -Description 'Ephemeral standard build user' | Out-Null
try {
    $account = Get-LocalUser -Name $user
    $sid = $account.SID.Value
    # Grant only the workspace access needed to build. Python comes from the hosted tool cache.
    & icacls.exe $root /grant ("*" + $sid + ':(OI)(CI)M') /T /Q
    if ($LASTEXITCODE -ne 0) { throw 'Workspace ACL setup failed' }
    $driver = Join-Path $root 'ci\run-build.cmd'
    $log = Join-Path $root 'ci\build.log'
    @"
@echo off
cd /d "$root"
"$python" -m venv .build-venv > "$log" 2>&1
if errorlevel 1 exit /b 1
".build-venv\Scripts\python.exe" -m pip install -r requirements-build.txt >> "$log" 2>&1
if errorlevel 1 exit /b 1
".build-venv\Scripts\python.exe" build_portable.py >> "$log" 2>&1
exit /b %errorlevel%
"@ | Set-Content -LiteralPath $driver -Encoding ascii
    $credential = [pscredential]::new("$env:COMPUTERNAME\$user", $password)
    $process = Start-Process -FilePath "$env:SystemRoot\System32\cmd.exe" -ArgumentList "/d /c ci\run-build.cmd" -WorkingDirectory $root -Credential $credential -LoadUserProfile -Wait -PassThru
    if (Test-Path $log) { Get-Content -LiteralPath $log }
    if ($process.ExitCode -ne 0) { throw "Standard-user build failed: $($process.ExitCode)" }
    $zip = Join-Path $root 'dist035\Reborn-v0.35-RC1-Windows-private.zip'
    if (!(Test-Path -LiteralPath $zip -PathType Leaf)) { throw 'Expected ZIP missing' }
    $hash = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  Reborn-v0.35-RC1-Windows-private.zip" | Set-Content -LiteralPath (Join-Path $root 'dist035\PACKAGE-SHA256.txt') -Encoding ascii
} finally {
    Remove-LocalUser -Name $user
}
