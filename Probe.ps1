param([switch]$Restore)
$ErrorActionPreference = 'Stop'
$hostsPath = Join-Path $env:SystemRoot 'System32\drivers\etc\hosts'
$domain = 'ds2.gds.thqconnect.com'
$marker = '# DS2-REBORN-V04-LOCAL-PROBE'
$block = [Text.Encoding]::ASCII.GetBytes("`r`n127.0.0.1 $domain $domain. $marker`r`n")
$logPath = Join-Path $PSScriptRoot ('local-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
function Log([string]$msg) {
    $line = '[{0}] {1}' -f (Get-Date -Format 'HH:mm:ss.fff'), $msg
    Write-Host $line
    Add-Content -LiteralPath $logPath -Value $line -Encoding UTF8
}
function Flush-Dns {
    & ipconfig.exe /flushdns | Out-Null
    if ($LASTEXITCODE -ne 0) { Log 'WARNING: DNS cache flush failed.' }
}
function Remove-ProbeBlock {
    $bytes = [IO.File]::ReadAllBytes($hostsPath)
    $hay = [Text.Encoding]::GetEncoding(28591).GetString($bytes)
    $needle = [Text.Encoding]::GetEncoding(28591).GetString($block)
    $pos = $hay.IndexOf($needle, [StringComparison]::Ordinal)
    if ($pos -ge 0) {
        $new = New-Object byte[] ($bytes.Length - $block.Length)
        [Array]::Copy($bytes, 0, $new, 0, $pos)
        [Array]::Copy($bytes, $pos + $block.Length, $new, $pos, $bytes.Length - $pos - $block.Length)
        [IO.File]::WriteAllBytes($hostsPath, $new)
        Flush-Dns
        Log 'RESTORE_OK: removed only the v0.4 block.'
    } elseif ($hay.Contains($marker)) {
        throw "Marker exists but block was edited. Remove only the line marked $marker manually from $hostsPath."
    } else { Log 'RESTORE: no v0.4 block found.' }
}
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { Write-Host 'Run the BAT as Administrator.'; exit 1 }
if ($Restore) { Remove-ProbeBlock; exit 0 }
if (Get-Process -Name Darksiders2 -ErrorAction SilentlyContinue) { throw 'Close Darksiders II before starting.' }
$ports = @(443,8443)
$listeners = @{}
$added = $false
try {
    Log 'DS2 Reborn PC v0.4 | loopback TCP probe | no TLS handshake completion, no authentication, no payload logging.'
    $original = [IO.File]::ReadAllBytes($hostsPath)
    if ($original -contains 0) { throw 'Unsupported hosts encoding. No changes made.' }
    $hostsText = [Text.Encoding]::ASCII.GetString($original)
    if ($hostsText.Contains($marker)) { throw 'Previous probe entry found. Run RESTAURAR.bat first.' }
    foreach ($line in ($hostsText -split '\r?\n')) {
        $active = ($line -split '#',2)[0]
        if ($active -match '(?i)(?:^|\s)ds2\.gds\.thqconnect\.com\.?(?:\s|$)') { throw 'Existing GDS mapping found. No changes made.' }
    }
    foreach ($port in $ports) {
        $listener = New-Object System.Net.Sockets.TcpListener -ArgumentList ([Net.IPAddress]::Loopback), $port
        $listener.Server.ExclusiveAddressUse = $true
        $listener.Start()
        $listeners[$port] = $listener
        Log "LISTEN 127.0.0.1:$port"
    }
    $backup = Join-Path $PSScriptRoot ('hosts-backup-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.bak')
    [IO.File]::WriteAllBytes($backup,$original)
    $updated = New-Object byte[] ($original.Length + $block.Length)
    [Array]::Copy($original,0,$updated,0,$original.Length)
    [Array]::Copy($block,0,$updated,$original.Length,$block.Length)
    $added = $true
    [IO.File]::WriteAllBytes($hostsPath,$updated)
    Flush-Dns
    Log "HOSTS_ADDED $domain -> 127.0.0.1"
    foreach ($name in @($domain, "$domain.")) {
        try { $resolved = ([Net.Dns]::GetHostAddresses($name) | ForEach-Object {$_.IPAddressToString}) -join ','; Log "RESOLVE $name => $resolved" } catch { Log "RESOLVE_FAILED $name" }
    }
    Log 'READY: open game via Steam, try Serpent Tome, then press Q here. Auto-stop after 240 seconds.'
    $deadline = [DateTime]::UtcNow.AddSeconds(240)
    while ([DateTime]::UtcNow -lt $deadline) {
        try { if ([Console]::KeyAvailable -and [Console]::ReadKey($true).Key -eq 'Q') { break } } catch {}
        foreach ($port in $ports) {
            $listener = $listeners[$port]
            if (-not $listener.Pending()) { continue }
            $client = $listener.AcceptTcpClient()
            try {
                $peerPort = $client.Client.RemoteEndPoint.Port
                Log "TCP_ACCEPT local=$port peerPort=$peerPort"
                try {
                    $conn = Get-NetTCPConnection -LocalPort $peerPort -RemotePort $port -ErrorAction Stop | Where-Object { $_.RemoteAddress -eq '127.0.0.1' } | Select-Object -First 1
                    if ($conn) { $proc = Get-Process -Id $conn.OwningProcess -ErrorAction Stop; Log "OWNER pid=$($proc.Id) name=$($proc.ProcessName)" }
                } catch { Log 'OWNER unavailable' }
                $client.ReceiveTimeout = 1000
                $stream = $client.GetStream()
                $header = New-Object byte[] 5
                $n = 0
                try { while ($n -lt 5) { $r = $stream.Read($header,$n,5-$n); if ($r -eq 0) { break }; $n += $r } } catch {}
                if ($n -eq 5 -and $header[0] -eq 22 -and $header[1] -eq 3) {
                    $length = 256 * [int]$header[3] + [int]$header[4]
                    Log ('TLS_RECORD handshake version=0x{0:X2}{1:X2} declaredLength={2} (not negotiated TLS version)' -f $header[1],$header[2],$length)
                } else { Log "FIRST_HEADER not recognized as TLS handshake; bytesRead=$n (contents not logged)" }
            } finally { $client.Close() }
        }
        Start-Sleep -Milliseconds 100
    }
} catch { Log ('ERROR: ' + $_.Exception.Message) }
finally {
    foreach ($listener in $listeners.Values) { $listener.Stop() }
    if ($added) { try { Remove-ProbeBlock } catch { Log ('RESTORE_FAILED: ' + $_.Exception.Message); Log 'Run RESTAURAR.bat or remove the marked line manually.' } }
    Log 'END. No TLS response or login was sent.'
}
