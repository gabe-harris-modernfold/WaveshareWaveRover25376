param([string]$Port)
# Reads the board's whole 4 MB flash to firmware\backups\<timestamp>.bin so the stock firmware (and its
# LittleFS data) can be restored with restore.ps1 without hunting for the factory image.
. "$PSScriptRoot\env.ps1"
$ErrorActionPreference = 'Stop'
Assert-Cli
if (-not $Port) { $Port = Find-RoverPort }
if (-not $Port) { throw 'No CP210x port found. Pass -Port COMx.' }

$esptool = Get-ChildItem (Join-Path $env:ARDUINO_DIRECTORIES_DATA 'packages\esp32\tools\esptool_py') -Recurse -Filter 'esptool.exe' |
    Select-Object -First 1
if (-not $esptool) { throw 'esptool not found. Run firmware\tools\setup.ps1 first.' }

$dir = Join-Path $FwRoot 'backups'
New-Item -ItemType Directory -Force $dir | Out-Null
$out = Join-Path $dir ("flash-{0:yyyyMMdd-HHmmss}.bin" -f (Get-Date))

& $esptool.FullName --chip esp32 --port $Port --baud 921600 read_flash 0 0x400000 $out
if ($LASTEXITCODE -ne 0) { throw "esptool read_flash failed (exit $LASTEXITCODE)" }
Write-Host "Backup written: $out ($([math]::Round((Get-Item $out).Length/1MB,1)) MB)"
