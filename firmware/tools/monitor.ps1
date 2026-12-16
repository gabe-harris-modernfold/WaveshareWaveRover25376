param([string]$Port, [int]$Baud = 115200)
. "$PSScriptRoot\env.ps1"
$ErrorActionPreference = 'Stop'
Assert-Cli
if (-not $Port) { $Port = Find-RoverPort }
if (-not $Port) { throw 'No CP210x port found. Pass -Port COMx.' }
Write-Host "Monitor on $Port at $Baud (Ctrl+C to quit). Try: {`"T`":130}"
Invoke-Cli monitor -p $Port -c "baudrate=$Baud"
