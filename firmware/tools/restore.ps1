param(
    [string]$Port,
    [string]$Image    # defaults to the newest file in firmware\backups
)
# Writes a full-flash image made by backup.ps1 back to the board.
. "$PSScriptRoot\env.ps1"
$ErrorActionPreference = 'Stop'
Assert-Cli
if (-not $Port) { $Port = Find-RoverPort }
if (-not $Port) { throw 'No CP210x port found. Pass -Port COMx.' }
if (-not $Image) {
    $latest = Get-ChildItem (Join-Path $FwRoot 'backups') -Filter '*.bin' -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $latest) { throw 'No backup found in firmware\backups. Pass -Image.' }
    $Image = $latest.FullName
}
$esptool = Get-ChildItem (Join-Path $env:ARDUINO_DIRECTORIES_DATA 'packages\esp32\tools\esptool_py') -Recurse -Filter 'esptool.exe' |
    Select-Object -First 1
if (-not $esptool) { throw 'esptool not found. Run firmware\tools\setup.ps1 first.' }

Write-Host "Restoring $Image to $Port"
& $esptool.FullName --chip esp32 --port $Port --baud 921600 write_flash 0 $Image
if ($LASTEXITCODE -ne 0) { throw "esptool write_flash failed (exit $LASTEXITCODE)" }
