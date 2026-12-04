# T35: Headless Windows 64-bit Cook + Build + Stage + Pak via Unreal Automation Tool (RunUAT BuildCookRun)
param(
    [ValidateSet("Development", "Shipping")]
    [string]$Config = "Development",
    [string]$OutDir = "C:\SaltHorizon\Build\Windows"
)
$ErrorActionPreference = "Stop"
$UAT = "C:\Program Files\Epic Games\UE_5.8\Engine\Build\BatchFiles\RunUAT.bat"
$Proj = "C:\SaltHorizon\SaltHorizon.uproject"
$LogFile = "C:\SaltHorizon\logs\t35_package_${Config}.log"
New-Item -ItemType Directory -Force -Path "C:\SaltHorizon\logs", $OutDir | Out-Null

Write-Host "=== [T35] Packaging SaltHorizon Win64 ($Config) -> $OutDir ==="
& $UAT BuildCookRun `
    "-project=$Proj" `
    -noP4 `
    -platform=Win64 `
    "-clientconfig=$Config" `
    -build `
    -cook `
    -stage `
    -pak `
    -archive `
    "-archivedirectory=$OutDir" `
    "-map=/Game/SaltHorizon/Maps/L_IslandSlice+/Game/SaltHorizon/Maps/L_MainMenu" `
    -unattended `
    -utf8output > $LogFile 2>&1

$ec = $LASTEXITCODE
Write-Host "RunUAT Exit Code: $ec"
$exe = Join-Path $OutDir "SaltHorizon.exe"
if (-not (Test-Path $exe)) { $exe = Join-Path $OutDir "Windows\SaltHorizon.exe" }
if ($ec -eq 0 -and (Test-Path $exe)) {
    $sz = [math]::Round((Get-Item $exe).Length / 1MB, 1)
    Write-Host "PACKAGED OK: $exe ($sz MB)"
} else {
    Write-Host "PACKAGING FAILED (last 35 log lines):"
    Get-Content $LogFile | Select-Object -Last 35
    exit 1
}
