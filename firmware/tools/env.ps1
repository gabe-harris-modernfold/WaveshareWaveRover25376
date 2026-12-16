# Dot-source this from the other scripts: . "$PSScriptRoot\env.ps1"
# Everything (core, libraries, downloads) lives in firmware\.arduino so the build is
# independent of any global Arduino install and cannot clash with ESP32 core 3.x.

$script:FwRoot = Split-Path -Parent $PSScriptRoot

$env:ARDUINO_DIRECTORIES_DATA        = Join-Path $FwRoot '.arduino\data'
$env:ARDUINO_DIRECTORIES_DOWNLOADS   = Join-Path $FwRoot '.arduino\downloads'
$env:ARDUINO_DIRECTORIES_USER        = Join-Path $FwRoot '.arduino\user'
$env:ARDUINO_BOARD_MANAGER_ADDITIONAL_URLS = 'https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json'
$env:ARDUINO_METRICS_ENABLED         = 'false'

# The vendor sketches need exactly this core (core 3.x removed ledcSetup/ledcAttachPin).
$script:Core = 'esp32:esp32@2.0.11'
# ESP32 Dev Module, default 4 MB partition scheme (nvs/otadata/app0/app1/spiffs, matches the vendor build).
$script:Fqbn = 'esp32:esp32:esp32:UploadSpeed=921600,PartitionScheme=default,FlashSize=4M'
$script:SketchDir = Join-Path $FwRoot 'wave_rover'
$script:BuildDir  = Join-Path $FwRoot 'build'

function Assert-Cli {
    if (-not (Get-Command arduino-cli -ErrorAction SilentlyContinue)) {
        throw 'arduino-cli not found on PATH. Install it from https://arduino.github.io/arduino-cli/ (winget install ArduinoSA.CLI).'
    }
}

function Invoke-Cli {
    # Runs arduino-cli and throws on a non-zero exit code.
    & arduino-cli @args
    if ($LASTEXITCODE -ne 0) { throw "arduino-cli $($args -join ' ') failed (exit $LASTEXITCODE)" }
}

function Find-RoverPort {
    # Returns the first CP210x (Silicon Labs 10C4:EA60) serial port, which is the General Driver's USB-C.
    $json = & arduino-cli board list --format json | ConvertFrom-Json
    $ports = @($json.detected_ports | Where-Object { $_.port.protocol -eq 'serial' })
    $cp = @($ports | Where-Object { $_.port.properties.vid -eq '0x10C4' -and $_.port.properties.pid -eq '0xEA60' })
    if ($cp.Count -ge 1) { return $cp[0].port.address }
    return $null
}
