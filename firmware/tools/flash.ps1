param(
    [string]$Port,          # e.g. COM5. Auto-detected (CP210x) when omitted.
    [switch]$NoBuild,       # upload the existing build output without recompiling
    [switch]$SkipBackup     # do not read the current flash first
)
. "$PSScriptRoot\env.ps1"
$ErrorActionPreference = 'Stop'
Assert-Cli

if (-not $Port) { $Port = Find-RoverPort }
if (-not $Port) {
    Write-Host 'No CP210x serial port found. Ports seen by arduino-cli:'
    Invoke-Cli board list
    throw 'Connect the driver board''s MIDDLE USB-C (CP2102) to the PC, or pass -Port COMx.'
}
Write-Host "Using port $Port"

if (-not $NoBuild) { & "$PSScriptRoot\build.ps1" }

if (-not $SkipBackup) {
    $existing = Get-ChildItem (Join-Path $FwRoot 'backups') -Filter '*.bin' -ErrorAction SilentlyContinue
    if (-not $existing) {
        Write-Host 'No flash backup yet: reading the current 4 MB image first.'
        & "$PSScriptRoot\backup.ps1" -Port $Port
    }
}

# The core's esptool resets the board through DTR/RTS (auto-download circuit), no BOOT button needed.
Invoke-Cli upload -p $Port --fqbn $Fqbn --input-dir $BuildDir $SketchDir
Write-Host "`nUploaded. Open the serial monitor: .\firmware\tools\monitor.ps1 -Port $Port  (send {`"T`":130})"
