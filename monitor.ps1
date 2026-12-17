$ErrorActionPreference = 'Stop'
$log = Join-Path $PSScriptRoot ('rede-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
function Log([string]$s) { $line = '[{0}] {1}' -f (Get-Date -Format 'HH:mm:ss.fff'),$s; Add-Content -LiteralPath $log -Value $line -Encoding UTF8; Write-Host $line }
$seen = @{}
function Once([string]$s) { if (-not $seen.ContainsKey($s)) { $seen[$s] = $true; Log $s } }
Log 'DS2 Reborn PC v0.3 | Passive DNS cache and game TCP monitor'
Log 'No DNS changes, packet contents, auth tickets or game writes.'
if (-not (Get-Command Get-DnsClientCache -ErrorAction SilentlyContinue)) { Log 'ERROR Get-DnsClientCache unavailable'; exit 1 }
if (-not (Get-Command Get-NetTCPConnection -ErrorAction SilentlyContinue)) { Log 'ERROR Get-NetTCPConnection unavailable'; exit 1 }
if (Get-Process -Name Darksiders2 -ErrorAction SilentlyContinue) { Log 'WARNING game already running; restart game for startup evidence.' }
Write-Host 'Open Darksiders II via Steam NOW. Try the online Tome.' -ForegroundColor Cyan
Write-Host 'Monitoring for 180 seconds. Press Q in this window to finish.'
$end = (Get-Date).AddSeconds(180)
$remote = @{'38.103.18.162'=$true}
$everGame = $false
try {
    while ((Get-Date) -lt $end) {
        $procs = @(Get-Process -Name Darksiders2 -ErrorAction SilentlyContinue)
        foreach ($p in $procs) {
            $everGame = $true
            Once ('GAME PID={0}' -f $p.Id)
            foreach ($c in @(Get-NetTCPConnection -OwningProcess $p.Id -ErrorAction SilentlyContinue)) {
                if ($c.RemotePort -notin @(443,8443,80) -and $c.RemoteAddress -ne '38.103.18.162') { continue }
                $remote[[string]$c.RemoteAddress] = $true
                Once ('TCP pid={0} remote={1}:{2} state={3}' -f $p.Id,$c.RemoteAddress,$c.RemotePort,$c.State)
            }
        }
        foreach ($d in @(Get-DnsClientCache -ErrorAction SilentlyContinue)) {
            $entry = [string]$d.Entry; $name = [string]$d.RecordName; $data = [string]$d.Data
            $isThq = ($entry -match '(?i)(^|\.)thqconnect\.com\.?$' -or $name -match '(?i)(^|\.)thqconnect\.com\.?$' -or $data -match '(?i)(^|\.)thqconnect\.com\.?$')
            if ($isThq) { Once ('DNS entry={0} name={1} type={2} status={3} data={4}' -f $entry,$name,$d.RecordType,$d.Status,$data) }
            elseif ($remote.ContainsKey($data)) { Once ('DNS_IP_MATCH remote={0} (non-THQ name omitted; not proof of ownership)' -f $data) }
        }
        try { if ([Console]::KeyAvailable) { $key = [Console]::ReadKey($true); if ($key.Key -eq [ConsoleKey]::Q) { break } } } catch {}
        Start-Sleep -Milliseconds 700
    }
} finally {
    if (-not $everGame) { Log 'WARNING game process not observed' }
    Log 'END | DNS cache is system-wide and can miss queries; entries do not prove game ownership.'
    Write-Host "Report: $log" -ForegroundColor Cyan
}
