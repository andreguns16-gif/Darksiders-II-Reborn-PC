param([switch]$Restore)
$ErrorActionPreference = 'Stop'
$hostsPath = Join-Path $env:SystemRoot 'System32\drivers\etc\hosts'
$domain = 'ds2.gds.thqconnect.com'
$marker = '# DS2-REBORN-V05-LOCAL-PROBE'
$block = [Text.Encoding]::ASCII.GetBytes("`r`n127.0.0.1 $domain $domain. $marker`r`n")
$logPath = Join-Path $PSScriptRoot ('tls-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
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
        Log 'RESTORE_OK: removed only the v0.5 block.'
    } elseif ($hay.Contains($marker)) {
        throw "Marker exists but block was edited. Remove only the line marked $marker manually from $hostsPath."
    } else { Log 'RESTORE: no v0.5 block found.' }
}
$certTag = 'DS2-REBORN-V05-LOCAL-ONLY'
function Remove-ProbeCert {
    $items = @(Get-ChildItem Cert:\CurrentUser\My | Where-Object { $_.FriendlyName -eq $certTag -and $_.Subject -eq "CN=$domain" })
    foreach ($item in $items) {
        Remove-Item -LiteralPath ("Cert:\CurrentUser\My\" + $item.Thumbprint) -DeleteKey -ErrorAction Stop
        Log 'CERT_REMOVED (personal store only)'
    }
}
function U16([byte[]]$b,[int]$i) { return (256 * [int]$b[$i] + [int]$b[$i+1]) }
function Show-ClientHello($socket) {
    # Peek only: leave the record intact for SslStream.
    $until = [DateTime]::UtcNow.AddSeconds(3)
    $buf = New-Object byte[] 18437
    $n = 0; $target = 5
    while ([DateTime]::UtcNow -lt $until) {
        if ($socket.Available -ge $target) {
            $n = $socket.Receive($buf,0,[Math]::Min($socket.Available,$buf.Length),[Net.Sockets.SocketFlags]::Peek)
            if ($n -ge 5) {
                if ($buf[0] -ne 22 -or $buf[1] -ne 3) { Log 'HELLO not recognized as TLS handshake'; return }
                $target = 5 + (U16 $buf 3)
                if ($target -gt $buf.Length) { Log 'HELLO record too large'; return }
                if ($n -ge $target) { break }
            }
        }
        Start-Sleep -Milliseconds 25
    }
    if ($n -lt $target -or $target -lt 44 -or $buf[5] -ne 1) { Log 'HELLO incomplete or not ClientHello'; return }
    $handLen = [int]$buf[6]*65536 + [int]$buf[7]*256 + [int]$buf[8]
    $end = 9 + $handLen
    if ($end -gt $target -or $end -lt 44) { Log 'HELLO fragmented or invalid'; return }
    Log ('HELLO record=0x{0:X4} clientLegacy=0x{1:X4}' -f (U16 $buf 1),(U16 $buf 9))
    $p = 43; $p += 1 + [int]$buf[$p] # session ID
    if ($p+2 -gt $end) { return }
    $cl = U16 $buf $p; $p += 2
    if ($cl%2 -ne 0 -or $p+$cl -gt $end) { return }
    $ids = @(); for ($i=$p; $i -lt $p+$cl; $i+=2) { $ids += ('0x{0:X4}' -f (U16 $buf $i)) }
    Log ('HELLO ciphers=' + ($ids -join ',')); $p += $cl
    if ($p -ge $end) { return }; $p += 1 + [int]$buf[$p]
    if ($p+2 -gt $end) { Log 'HELLO no extensions'; return }
    $extEnd = $p+2+(U16 $buf $p); $p+=2
    if ($extEnd -gt $end) { return }
    $extIds=@(); $versions=@(); $sni='absent'
    while ($p+4 -le $extEnd) {
        $id=U16 $buf $p; $len=U16 $buf ($p+2); $p+=4
        if ($p+$len -gt $extEnd) { break }
        $extIds += ('0x{0:X4}' -f $id)
        if ($id -eq 43 -and $len -ge 1) {
            $vlen=[int]$buf[$p]
            if ($vlen%2 -eq 0 -and $vlen+1 -le $len) { for ($j=$p+1;$j -lt $p+1+$vlen;$j+=2) { $versions += ('0x{0:X4}' -f (U16 $buf $j)) } }
        }
        if ($id -eq 0 -and $len -ge 5) {
            $sni='present (other or malformed)'; $nameLen=U16 $buf ($p+3)
            if ($buf[$p+2] -eq 0 -and $nameLen+5 -le $len) {
                $name=[Text.Encoding]::ASCII.GetString($buf,$p+5,$nameLen)
                if ($name.TrimEnd('.') -ieq $domain) { $sni='matches GDS' }
            }
        }
        $p+=$len
    }
    Log ('HELLO extensions=' + ($extIds -join ','))
    Log ('HELLO supportedVersions=' + ($versions -join ',') + ' (empty means extension absent or unparsed)')
    Log "HELLO sni=$sni"
}
function Test-Tls($client,$cert) {
    $ssl = New-Object System.Net.Security.SslStream -ArgumentList ($client.GetStream()),$false
    try {
        # System defaults only. Never change Schannel, trust roots, or client validation.
        $async = $ssl.BeginAuthenticateAsServer($cert,$false,[Security.Authentication.SslProtocols]::None,$false,$null,$null)
        if (-not $async.AsyncWaitHandle.WaitOne(8000)) { Log 'TLS_TIMEOUT'; return }
        $ssl.EndAuthenticateAsServer($async)
        Log ("TLS_OK negotiated=$($ssl.SslProtocol) cipher=$($ssl.CipherAlgorithm) strength=$($ssl.CipherStrength)")
        # Read only the first HTTP line in memory. Never write raw headers, queries or bodies.
        $ssl.ReadTimeout=3000
        $line=New-Object 'System.Collections.Generic.List[byte]'
        $ended=$false
        for ($i=0;$i -lt 2048;$i++) {
            $ch=$ssl.ReadByte(); if ($ch -lt 0) { break }; if ($ch -eq 10) { $ended=$true; break }
            $line.Add([byte]$ch)
        }
        if (-not $ended) { Log 'HTTP first line incomplete'; return }
        $first=[Text.Encoding]::ASCII.GetString($line.ToArray()).TrimEnd("`r")
        if ($first -match '^(GET|POST|HEAD|PUT|DELETE|OPTIONS) ([^ ]+) HTTP/(1\.[01]|2(?:\.0)?)$') {
            $method=$Matches[1]; $target=$Matches[2]; $http=$Matches[3]
            $path=($target -split '[?#]',2)[0]
            $allow=@('/','/thqconnect/login/ssoStatus','/thqconnect/login/readsession','/thqconnect/login/initSession','/thqconnect/login/platformLogin','/thqconnect/tunnel/tunnel','/thqconnect/cloud/execute','/thqconnect/cloud/getKeys','/thqconnect/news/getNews','/thqconnect/url/getURL')
            $safePath='[redacted unknown path]'
            if ($allow -ccontains $path) { $safePath=$path }
            Log "HTTP_FIRST method=$method path=$safePath http=$http queryPresent=$($target.Contains('?'))"
        } else { Log 'HTTP first line not recognized (not logged)' }
        # No API response, no login, no credential storage.
    } catch {
        $e=$_.Exception
        while ($e.InnerException) { $e=$e.InnerException }
        Log ('TLS_OR_HTTP_ERROR type=' + $e.GetType().Name + ' hresult=' + ('0x{0:X8}' -f $e.HResult))
    } finally { $ssl.Dispose() }
}
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { Write-Host 'Run the BAT as Administrator.'; exit 1 }
if ($Restore) { try { Remove-ProbeBlock } finally { Remove-ProbeCert }; exit 0 }
if (Get-Process -Name Darksiders2 -ErrorAction SilentlyContinue) { throw 'Close Darksiders II before starting.' }
$ports = @(443,8443)
$listeners = @{}
$added = $false
$cert = $null
try {
    Log 'DS2 Reborn PC v0.5 | loopback TLS probe | no trust root changes, no authentication, no raw HTTP logging.'
    $original = [IO.File]::ReadAllBytes($hostsPath)
    if ($original -contains 0) { throw 'Unsupported hosts encoding. No changes made.' }
    $hostsText = [Text.Encoding]::ASCII.GetString($original)
    if ($hostsText.Contains($marker)) { throw 'Previous probe entry found. Run RESTAURAR.bat first.' }
    foreach ($line in ($hostsText -split '\r?\n')) {
        $active = ($line -split '#',2)[0]
        if ($active -match '(?i)(?:^|\s)ds2\.gds\.thqconnect\.com\.?(?:\s|$)') { throw 'Existing GDS mapping found. No changes made.' }
    }
    if (@(Get-ChildItem Cert:\CurrentUser\My | Where-Object { $_.FriendlyName -eq $certTag }).Count -gt 0) { throw 'Old probe certificate found. Run RESTAURAR.bat first.' }
    $cert = New-SelfSignedCertificate -DnsName $domain -CertStoreLocation 'Cert:\CurrentUser\My' -FriendlyName $certTag -KeyAlgorithm RSA -KeyLength 2048 -HashAlgorithm SHA256 -KeyExportPolicy NonExportable -NotAfter (Get-Date).AddDays(1)
    Log 'CERT_CREATED self-signed; personal store only; not trusted'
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
                $ownerOk = $false
                try {
                    $conn = Get-NetTCPConnection -LocalPort $peerPort -RemotePort $port -ErrorAction Stop | Where-Object { $_.RemoteAddress -eq '127.0.0.1' } | Select-Object -First 1
                    if ($conn) { $proc = Get-Process -Id $conn.OwningProcess -ErrorAction Stop; Log "OWNER pid=$($proc.Id) name=$($proc.ProcessName)"; $ownerOk = ($proc.ProcessName -ieq 'Darksiders2') }
                } catch { Log 'OWNER unavailable' }
                if (-not $ownerOk) { Log 'SKIP: not confirmed as Darksiders2'; continue }
                Show-ClientHello $client.Client
                Test-Tls $client $cert
            } finally { $client.Close() }
        }
        Start-Sleep -Milliseconds 100
    }
} catch { Log ('ERROR: ' + $_.Exception.Message) }
finally {
    foreach ($listener in $listeners.Values) { $listener.Stop() }
    if ($added) { try { Remove-ProbeBlock } catch { Log ('RESTORE_FAILED: ' + $_.Exception.Message); Log 'Run RESTAURAR.bat or remove the marked line manually.' } }
    if ($cert) { try { Remove-ProbeCert } catch { Log 'CERT_REMOVE_FAILED: run RESTAURAR.bat.' } }
    Log 'END. No API response or login was sent.'
}
