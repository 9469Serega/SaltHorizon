# T35: Headless 2-player listen-server verification (L_IslandSlice?listen + client 127.0.0.1:7777)
param(
    [int]$Port = 7777,
    [int]$ClientHoldSec = 14
)
$ErrorActionPreference = "Stop"
$UE = "C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
$Proj = "C:\SaltHorizon\SaltHorizon.uproject"
$LogDir = "C:\SaltHorizon\logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$SrvLog = "$LogDir\t35_server.log"
$CliLog = "$LogDir\t35_client.log"
Remove-Item -Force $SrvLog, $CliLog -ErrorAction SilentlyContinue

Write-Host "=== [T35] Starting headless Listen Server on UDP :$Port ==="
$srv = Start-Process -FilePath $UE -ArgumentList @(
    $Proj,
    "/Game/SaltHorizon/Maps/L_IslandSlice?listen?Name=HostPlayer",
    "-game", "-nullrhi", "-nosplash", "-unattended", "-nop4", "-NoSound",
    "-port=$Port", "-abslog=$SrvLog"
) -WindowStyle Hidden -PassThru

$ready = $false
for ($i = 0; $i -lt 45; $i++) {
    Start-Sleep -Seconds 1
    if ($srv.HasExited) { break }
    if (Test-Path $SrvLog) {
        $hit = Select-String -Path $SrvLog -Pattern "Listening on port|BringUpWorld|GameNetDriver.*listening" -Quiet -ErrorAction SilentlyContinue
        if ($hit) { $ready = $true; break }
    }
}
if (-not $ready) {
    Write-Host "WARNING: Server readiness marker not seen in 45s (checking log anyway)..."
}

Write-Host "=== [T35] Connecting headless Client to 127.0.0.1:$Port ==="
$cli = Start-Process -FilePath $UE -ArgumentList @(
    $Proj,
    "127.0.0.1:${Port}?Name=ClientPlayer",
    "-game", "-nullrhi", "-nosplash", "-unattended", "-nop4", "-NoSound",
    "-abslog=$CliLog"
) -WindowStyle Hidden -PassThru

Start-Sleep -Seconds $ClientHoldSec

Write-Host "=== [T35] Stopping Client & Listen Server ==="
if (-not $cli.HasExited) { Stop-Process -Id $cli.Id -Force -ErrorAction SilentlyContinue }
if (-not $srv.HasExited) { Stop-Process -Id $srv.Id -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 1

$srvJoin = Select-String -Path $SrvLog -Pattern "Join succeeded|NotifyAcceptedConnection|ClientPlayer|L_IslandSlice" -ErrorAction SilentlyContinue
$cliJoin = Select-String -Path $CliLog -Pattern "Welcomed by server|L_IslandSlice|ClientPlayer|Received NextBunch|NetConnection" -ErrorAction SilentlyContinue
$srvErrs = Select-String -Path $SrvLog -Pattern "LogNet: Error:|Ensure condition failed|Fatal error" -ErrorAction SilentlyContinue
$cliErrs = Select-String -Path $CliLog -Pattern "LogNet: Error:|Ensure condition failed|Fatal error|Connection timed out|Failed to connect" -ErrorAction SilentlyContinue

Write-Host "--- SERVER SIGNALS ($($srvJoin.Count)) ---"
$srvJoin | Select-Object -First 10 | ForEach-Object { Write-Host $_.Line }
Write-Host "--- CLIENT SIGNALS ($($cliJoin.Count)) ---"
$cliJoin | Select-Object -First 10 | ForEach-Object { Write-Host $_.Line }
Write-Host "--- SERVER NET/FATAL ERRORS: $($srvErrs.Count) ---"
$srvErrs | Select-Object -First 5 | ForEach-Object { Write-Host $_.Line }
Write-Host "--- CLIENT NET/FATAL ERRORS: $($cliErrs.Count) ---"
$cliErrs | Select-Object -First 5 | ForEach-Object { Write-Host $_.Line }

$hasJoin = (Select-String -Path $SrvLog -Pattern "Join succeeded" -Quiet -ErrorAction SilentlyContinue)
$hasWelcome = (Select-String -Path $CliLog -Pattern "Welcomed by server" -Quiet -ErrorAction SilentlyContinue)
if ($hasJoin -and $hasWelcome -and $srvErrs.Count -eq 0 -and $cliErrs.Count -eq 0) {
    Write-Host "RESULT: LISTEN SERVER 2-PLAYER TEST PASS!"
    exit 0
} else {
    Write-Host "RESULT: LISTEN SERVER TEST NEEDS REVIEW (hasJoin=$hasJoin hasWelcome=$hasWelcome srvErr=$($srvErrs.Count) cliErr=$($cliErrs.Count))"
    exit 1
}
