param(
    [string]$RoverHost,     # the rover's home-network address; remembered after the first use
    [switch]$NoBuild,       # send the existing build output without recompiling
    [switch]$Low,           # allow the update below 10 V (bench power without cells)
    [switch]$Force          # send even if the rover already runs this build
)
# Build, then send the firmware over Wi-Fi (ota.py push). The rover needs a build with the update code and a key
# first: flash.ps1 over USB once, then: python firmware/tools/ota.py setkey --port COMx
. "$PSScriptRoot\env.ps1"
$ErrorActionPreference = 'Stop'

if (-not $NoBuild) { & "$PSScriptRoot\build.ps1" }

$pyArgs = @("$PSScriptRoot\ota.py", 'push')
if ($RoverHost) { $pyArgs += @('--host', $RoverHost) }
if ($Low)       { $pyArgs += '--low' }
if ($Force)     { $pyArgs += '--force' }
& python @pyArgs
if ($LASTEXITCODE -ne 0) { throw "ota.py push failed (exit $LASTEXITCODE)" }
