$ErrorActionPreference = 'Stop'
$log = Join-Path $PSScriptRoot ('estatico-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
function Log([string]$s) { Add-Content -LiteralPath $log -Value $s -Encoding UTF8; Write-Host $s }
$roots = @()
try { $roots += (Get-ItemProperty 'HKCU:\Software\Valve\Steam' -Name SteamPath).SteamPath } catch {}
if (${env:ProgramFiles(x86)}) { $roots += (Join-Path ${env:ProgramFiles(x86)} 'Steam') }
$exe = $null
foreach ($r in $roots) {
    $libs = @($r)
    $vdf = Join-Path $r 'steamapps\libraryfolders.vdf'
    if (Test-Path -LiteralPath $vdf) { foreach ($m in [regex]::Matches((Get-Content -LiteralPath $vdf -Raw),'(?im)^\s*"path"\s*"([^"]+)"')) { $libs += $m.Groups[1].Value.Replace('\\','\') } }
    foreach ($lib in $libs) { $f = Join-Path $lib 'steamapps\common\Darksiders 2\Darksiders2.exe'; if (Test-Path -LiteralPath $f -PathType Leaf) { $exe = $f; break } }
    if ($exe) { break }
}
if (-not $exe) { $exe = (Read-Host 'Full path to original Darksiders2.exe').Trim().Trim('"') }
if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { throw 'Executable not found' }
Log 'DS2 REBORN PC v0.2 | Static inspection only | No network or game modifications'
Log ('SHA256 ' + (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash)
$bytes = [IO.File]::ReadAllBytes($exe)
$latin = [Text.Encoding]::GetEncoding(28591).GetString($bytes)
$rx = [regex]'(?i)thq|darksiders|serpent|mailbox|cloud.?api|gift|libcurl|ssl_(?:connect|ctx)|https?://|8443|38\.103\.18\.162|steam.?api|auth.?ticket|game.?server|send.?mail|receive.?mail|/api/|/rest/'
$seen = @{}
foreach ($mode in @('ASCII','UTF16LE-0','UTF16LE-1')) {
    $base = 0; $stride = 1
    if ($mode -eq 'ASCII') { $t = $latin } else { $stride = 2; if ($mode -eq 'UTF16LE-1') { $base = 1 }; $len = $bytes.Length-$base; $len -= $len % 2; $t = [Text.Encoding]::Unicode.GetString($bytes,$base,$len) }
    foreach ($m in [regex]::Matches($t,'[\x20-\x7E]{5,}')) {
        if ($rx.IsMatch($m.Value)) {
            $v = $m.Value
            if ($v.Length -gt 500) { $v = $v.Substring(0,500) + ' [TRUNCATED]' }
            if ($v -match '(?i)(?:password|passwd|secret|token|api.?key)\s*[:=]') { continue }
            if (-not $seen.ContainsKey($v)) { $seen[$v] = $true; Log ('{0} 0x{1:X8} {2}' -f $mode,($m.Index*$stride+$base),$v) }
        }
    }
}
# Search raw bytes for IPv4 in both orders and port 8443 in both byte orders.
foreach ($pat in @(@{name='IP_NETWORK_ORDER';b=[byte[]](38,103,18,162)},@{name='IP_REVERSED';b=[byte[]](162,18,103,38)},@{name='PORT_BIG_ENDIAN';b=[byte[]](32,251)},@{name='PORT_LITTLE_ENDIAN';b=[byte[]](251,32)})) {
    $needle = [Text.Encoding]::GetEncoding(28591).GetString($pat.b)
    $i = -1; $count = 0
    while (($i = $latin.IndexOf($needle,$i+1,[StringComparison]::Ordinal)) -ge 0) {
        $count++
        if ($count -le 30) { Log ('RAW {0} 0x{1:X8}' -f $pat.name,$i) }
    }
    Log ('RAW_COUNT {0} {1} | Matches alone do not establish meaning' -f $pat.name,$count)
}
Log 'END'
Write-Host "Report saved: $log" -ForegroundColor Cyan
