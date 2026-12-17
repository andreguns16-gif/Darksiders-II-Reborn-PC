param([switch]$Restore)
$ErrorActionPreference = 'Stop'
$channel = 'Microsoft-Windows-DNS-Client/Operational'
$marker = Join-Path $PSScriptRoot 'dns-log-enabled-by-reborn.flag'
$exe = 'D:\SteamLibrary\steamapps\common\Darksiders 2\Darksiders2.exe'
$expected = '39FED14186C343FDF7F7D87B6FA779247A715347084D9E14A2708A0D7BF951B9'
$report = Join-Path $PSScriptRoot ('dns-discovery-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
function Log([string]$s) {
    $line = '[' + (Get-Date -Format 'HH:mm:ss.fff') + '] ' + $s
    Add-Content -LiteralPath $report -Value $line -Encoding UTF8
    Write-Host $line
}
function Restore-Channel {
    if (Test-Path -LiteralPath $marker) {
        & wevtutil.exe sl $channel /e:false
        if ($LASTEXITCODE -ne 0) { throw 'Nao foi possivel restaurar o canal DNS; execute RESTAURAR.bat como administrador.' }
        Remove-Item -LiteralPath $marker
        Log 'DNS_LOG_RESTORE_OK disabled (previous state)'
    }
}
if ($Restore) { Restore-Channel; Write-Host 'Restauracao concluida ou nao necessaria.'; exit }
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { throw 'Execute MONITORAR.bat como administrador.' }
if (Test-Path -LiteralPath $marker) { throw 'Execute RESTAURAR.bat antes de iniciar outro teste.' }
if (Get-Process -Name Darksiders2 -ErrorAction SilentlyContinue) { throw 'Feche o jogo antes de iniciar.' }
if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { throw 'Executavel nao encontrado no caminho configurado.' }
$hash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash
Log 'DS2 v0.17 | DNS event metadata only; no game, hosts, DNS resolver or trust changes'
Log "EXE_SHA256 $hash"
if ($hash -ne $expected) { throw 'SHA256 diferente do original. Restaure o jogo antes do teste.' }
$domainRx = '(?i)(?:[a-z0-9_-]+\.)*thqconnect\.com\.?'
$exactRx = '^(?i:(?:[a-z0-9_-]+\.)*thqconnect\.com\.?)$'
$ipRx = '(?<![\d.])38\.103\.18\.(?:162|186)(?![\d.])'
$enabled = (Get-WinEvent -ListLog $channel).IsEnabled
$gamePids = New-Object 'System.Collections.Generic.HashSet[int]'
try {
    if (-not $enabled) {
        Write-Host 'O canal de eventos DNS esta desativado. O Windows registrara consultas DNS do sistema durante o teste; somente nomes THQ serao exportados pelo script. O canal sera desativado ao final, mas os eventos ficam no Windows.'
        if ((Read-Host 'Digite SIM para ativar temporariamente') -cne 'SIM') { Log 'CANCELLED'; exit }
        Set-Content -LiteralPath $marker -Value 'previously-disabled' -Encoding ASCII
        & wevtutil.exe sl $channel /e:true
        if ($LASTEXITCODE -ne 0) { throw 'Falha ao ativar o canal DNS.' }
        Log 'DNS_LOG_ENABLED_TEMPORARILY'
    } else { Log 'DNS_LOG_ALREADY_ENABLED' }
    $start = Get-Date
    Log 'READY | abra o jogo ORIGINAL pela Steam, acesse Serpent Tome, feche o jogo e pressione Q | limite 180s'
    while (((Get-Date) - $start).TotalSeconds -lt 180) {
        foreach ($p in @(Get-Process -Name Darksiders2 -ErrorAction SilentlyContinue)) {
            if ($gamePids.Add([int]$p.Id)) { Log ('GAME_PID ' + $p.Id) }
        }
        if ([Console]::KeyAvailable) { if ([Console]::ReadKey($true).Key -eq [ConsoleKey]::Q) { break } }
        Start-Sleep -Milliseconds 500
    }
    $end = Get-Date
    $events = @(Get-WinEvent -FilterHashtable @{LogName=$channel; Id=3006,3008,3020; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue | Sort-Object TimeCreated)
    $found = 0
    foreach ($event in $events) {
        [xml]$xml = $event.ToXml()
        $data = @{}
        foreach ($item in @($xml.Event.EventData.Data)) { if ($item.Name) { $data[[string]$item.Name] = [string]$item.'#text' } }
        $name = [string]$data['QueryName']
        $results = [string]$data['QueryResults']
        if ($name -notmatch $exactRx) { continue }
        $found++
        $qtype = [string]$data['QueryType']; if ($qtype -notmatch '^\d{1,5}$') { $qtype = '?' }
        $status = [string]$data['QueryStatus']; if ($status -notmatch '^\d{1,10}$') { $status = '?' }
        $answers = @([regex]::Matches($results,$domainRx) | ForEach-Object {$_.Value} | Sort-Object -Unique)
        $ips = @([regex]::Matches($results,$ipRx) | ForEach-Object {$_.Value} | Sort-Object -Unique)
        $eventPid = [int]$event.ProcessId
        $match = $gamePids.Contains($eventPid)
        Log ('DNS_EVENT time={0} id={1} eventPid={2} observedGamePid={3} name={4} type={5} status={6} thqAnswers={7} knownIPs={8}' -f $event.TimeCreated.ToString('HH:mm:ss.fff'),$event.Id,$eventPid,$match,$name,$qtype,$status,($answers -join ','),($ips -join ','))
    }
    Log "DNS_SUMMARY matched=$found scanned=$($events.Count) observedGamePids=$($gamePids.Count)"
    Log 'NOTE: event PID may belong to DNS service; absent events do not rule out custom DNS, cache or direct IP.'
} finally {
    Restore-Channel
    Log 'END | no game or resolver modifications; no authentication data collected'
}
