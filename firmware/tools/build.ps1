param(
    [string]$Sketch = $SketchDir,   # sketch folder (its .ino must have the same name as the folder)
    [switch]$Clean
)
. "$PSScriptRoot\env.ps1"
$ErrorActionPreference = 'Stop'
Assert-Cli
if (-not $Sketch) { $Sketch = $SketchDir }

if ($Clean -and (Test-Path $BuildDir)) { Remove-Item -Recurse -Force $BuildDir }

Invoke-Cli compile --fqbn $Fqbn --build-path $BuildDir --warnings default $Sketch
Write-Host "`nBuild output: $BuildDir"
