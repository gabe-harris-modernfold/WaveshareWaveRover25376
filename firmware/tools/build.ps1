param(
    [string]$Sketch = $SketchDir,   # sketch folder (its .ino must have the same name as the folder)
    [switch]$Clean
)
. "$PSScriptRoot\env.ps1"
$ErrorActionPreference = 'Stop'
Assert-Cli
if (-not $Sketch) { $Sketch = $SketchDir }

if ($Clean -and (Test-Path $BuildDir)) { Remove-Item -Recurse -Force $BuildDir }

# Build stamp for {"T":157} (ota_update.h): the git commit, "+" when firmware/wave_rover has uncommitted edits.
# Written only when it changes, so an unchanged tree does not recompile the sketch for it.
$commit = (& git -C $FwRoot rev-parse --short HEAD 2>$null)
if (-not $commit) { $commit = 'nogit' }
$dirty = (& git -C $FwRoot status --porcelain -- wave_rover 2>$null)
if ($dirty) { $commit = "$commit+" }
$stamp = Join-Path $Sketch 'build_id.h'
$text = "// Written by firmware/tools/build.ps1; git-ignored.`n#define BUILD_ID `"$commit`"`n"
$old = if (Test-Path $stamp) { [IO.File]::ReadAllText($stamp) } else { '' }
if ($old -ne $text) { [IO.File]::WriteAllText($stamp, $text) }
Write-Host "Build stamp: $commit"

Invoke-Cli compile --fqbn $Fqbn --build-path $BuildDir --warnings default $Sketch
Write-Host "`nBuild output: $BuildDir"
