# Darksiders II Reborn PC - passive diagnostics, Windows PowerShell 5.1
param([ValidateRange(30,1800)][int]$Seconds = 300)
$ErrorActionPreference = 'Stop'
$log = Join-Path $PSScriptRoot ('diagnostico-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
function Log([string]$message) {
    $line = '[{0}] {1}' -f (Get-Date -Format 'HH:mm:ss.fff'), $message
    Add-Content -LiteralPath $log -Value $line -Encoding UTF8
    Write-Host $line
}
$domainPattern = '(?i)(?<![a-z0-9.-])(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:com|net|org|info|biz|games|io|co|uk|de)(?![a-z0-9.-])'
$keywords = @('thqconnect','thq.com','thq-games','darksiders','serpent','cloudapi','cloud_api','mailbox','steamcommunity','steampowered','steam_api','WinHttp','WinInet','libcurl','SSL_connect','https://','http://')
function Scan-Exe([string]$file) {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { Log 'STATIC: file not found'; return }
    try {
        $fi = Get-Item -LiteralPath $file
        if ($fi.Length -gt 128MB) { Log 'STATIC: skipped executable > 128 MB'; return }
        Log ('STATIC: {0}, bytes={1}, SHA256={2}' -f $fi.Name,$fi.Length,(Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash)
        $bytes = [IO.File]::ReadAllBytes($file)
        $found = @{}; $hits = @{}
        # Latin-1 preserves byte positions. Scan UTF-16LE at both alignments too.
        $texts = @([Text.Encoding]::GetEncoding(28591).GetString($bytes), [Text.Encoding]::Unicode.GetString($bytes))
        if ($bytes.Length -gt 1) { $texts += [Text.Encoding]::Unicode.GetString($bytes,1,$bytes.Length-1) }
        foreach ($txt in $texts) {
            foreach ($m in [regex]::Matches($txt,$domainPattern)) {
                $v = $m.Value.ToLowerInvariant()
                if ($v -match 'thq|darksiders|vigil|steam|gamespy|quazal|demonware|gameservice|game-service') { $found[$v] = $true }
            }
            foreach ($k in $keywords) {
                if ($txt.IndexOf($k,[StringComparison]::OrdinalIgnoreCase) -ge 0) { $hits[$k] = $true }
            }
        }
        foreach ($v in ($found.Keys | Sort-Object)) { Log "STATIC_HOST $v" }
        foreach ($v in ($hits.Keys | Sort-Object)) { Log "STATIC_KEYWORD $v" }
        Log ('STATIC: {0} candidate hosts; strings are not proof of active connections' -f $found.Count)
    } catch { Log ('STATIC_ERROR: ' + $_.Exception.GetType().Name) }
}
function Find-Exe {
    $roots = @()
    try { $roots += (Get-ItemProperty -LiteralPath 'HKCU:\Software\Valve\Steam' -Name SteamPath).SteamPath } catch {}
    if (${env:ProgramFiles(x86)}) { $roots += (Join-Path ${env:ProgramFiles(x86)} 'Steam') }
    foreach ($r in @($roots | Where-Object { $_ } | Select-Object -Unique)) {
        $libs = @($r)
        $vdf = Join-Path $r 'steamapps\libraryfolders.vdf'
        if (Test-Path -LiteralPath $vdf) {
            foreach ($m in [regex]::Matches((Get-Content -LiteralPath $vdf -Raw),'(?im)^\s*"path"\s*"([^"]+)"')) { $libs += $m.Groups[1].Value.Replace('\\','\') }
        }
        foreach ($lib in $libs) {
            $candidate = Join-Path $lib 'steamapps\common\Darksiders 2\Darksiders2.exe'
            if (Test-Path -LiteralPath $candidate -PathType Leaf) { return $candidate }
        }
    }
    return $null
}
function Get-GameDns {
    if (-not (Get-Command Get-DnsClientCache -ErrorAction SilentlyContinue)) { return }
    try {
        Get-DnsClientCache -ErrorAction Stop | ForEach-Object {
            $name = [string]$_.Entry
            if (-not $name) { $name = [string]$_.RecordName }
            if ($name -match '(?i)thq|darksiders|vigil|gamespy|quazal|demonware') {
                # DNS cache is global; only report relevant names, not query payloads.
                '{0} type={1} status={2}' -f $name,$_.Type,$_.Status
            }
        }
    } catch { }
}
Write-Host 'DARKSIDERS II REBORN PC | v0.1 - passive discovery' -ForegroundColor Cyan
Write-Host 'Use the original 2012 Steam game (50650), NOT Deathinitive.'
Log 'BEGIN | no writes to game, DNS, firewall or Steam; no packet payloads'
$exe = Find-Exe
if (-not $exe) {
    $entered = Read-Host 'Path to Darksiders2.exe (Enter to skip static scan)'
    if ($entered) { $exe = $entered.Trim().Trim('"') }
}
if ($exe) { Scan-Exe $exe }
else { Log 'STATIC: skipped; no executable selected' }
Write-Host ''
Write-Host 'Close the game if open. Monitoring begins after Enter.'
Write-Host 'Then launch the original game in Steam and open Serpent Tome > Online Inbox.'
Write-Host "Repeat the attempt. Monitoring runs for $Seconds seconds. Ctrl+C stops early."
[void](Read-Host 'Press Enter to begin')
$dnsSeen = @{}; $connSeen = @{}; $processSeen = @{}; $observed = $false; $count = 0
foreach ($d in @(Get-GameDns)) { if ($d) { $dnsSeen[$d] = $true; Log "DNS_BASELINE_GLOBAL $d" } }
$clock = [Diagnostics.Stopwatch]::StartNew()
Log 'MONITOR_START'
while ($clock.Elapsed.TotalSeconds -lt $Seconds) {
    $procs = @(Get-Process -Name Darksiders2 -ErrorAction SilentlyContinue)
    $ids = @($procs | ForEach-Object { $_.Id })
    foreach ($p in $procs) {
        $observed = $true
        if (-not $processSeen.ContainsKey($p.Id)) { $processSeen[$p.Id] = $true; Log ('PROCESS Darksiders2 pid={0}' -f $p.Id) }
    }
    if ($ids.Count -gt 0) {
        foreach ($line in @(& "$env:SystemRoot\System32\netstat.exe" -ano -p TCP 2>$null)) {
            if ($line -match '^\s*TCP\s+(\S+)\s+(\S+)\s+(\S+)\s+(\d+)\s*$') {
                $remote = $Matches[2]; $state = $Matches[3]; $owner = [int]$Matches[4]
                if ($ids -contains $owner -and $remote -notmatch '^(?:0\.0\.0\.0:0|\[::\]:0|\*:\*)$') {
                    $key = "$owner $remote $state"
                    if (-not $connSeen.ContainsKey($key)) { $connSeen[$key] = $true; Log "TCP_REMOTE pid=$owner endpoint=$remote state=$state" }
                }
            }
        }
    }
    if ($count % 3 -eq 0) {
        foreach ($d in @(Get-GameDns)) {
            if ($d -and -not $dnsSeen.ContainsKey($d)) { $dnsSeen[$d] = $true; Log "DNS_NEW_GLOBAL $d" }
        }
    }
    $count++
    Start-Sleep -Milliseconds 800
}
Log ('END | game_seen={0}; TCP observations={1}; relevant DNS entries={2}' -f $observed,$connSeen.Count,$dnsSeen.Count)
Write-Host 'Log saved beside this script. Review before sharing.' -ForegroundColor Green
