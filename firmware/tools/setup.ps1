# One-time (and idempotent) toolchain setup: ESP32 Arduino core 2.0.11 + libraries, all inside firmware\.arduino.
. "$PSScriptRoot\env.ps1"
$ErrorActionPreference = 'Stop'
Assert-Cli

Write-Host "arduino-cli: $((& arduino-cli version) -join ' ')"
Write-Host "Data dir:    $env:ARDUINO_DIRECTORIES_DATA"

Invoke-Cli core update-index
Invoke-Cli core install $Core

Invoke-Cli lib update-index
Get-Content (Join-Path $FwRoot 'libraries.txt') |
    Where-Object { $_.Trim() -and -not $_.TrimStart().StartsWith('#') } |
    ForEach-Object { Invoke-Cli lib install $_.Trim() }

Write-Host "`nInstalled cores:";    Invoke-Cli core list
Write-Host "`nInstalled libraries:"; Invoke-Cli lib list
Write-Host "`nDone. Next: .\firmware\tools\build.ps1"
