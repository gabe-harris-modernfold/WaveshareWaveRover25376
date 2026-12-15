# Re-downloads every Waveshare vendor file into vendor/downloads/ (git-ignored).
# The extracted, organised copies are already committed under hardware/, geometry/ and reference/.
$ErrorActionPreference = 'Stop'
$dest = Join-Path $PSScriptRoot '..\vendor\downloads'
New-Item -ItemType Directory -Force $dest | Out-Null
$files = @(
  'https://files.waveshare.com/upload/3/37/General_Driver_for_Robots.pdf',
  'https://files.waveshare.com/upload/5/50/GENERAL-DRIVER-FOR-ROBOTS-STR-DXF.zip',
  'https://files.waveshare.com/upload/0/0a/GENERAL-DRIVER-FOR-ROBOTS-STR-PDF.zip',
  'https://files.waveshare.com/upload/8/8e/General_Driver_for_Robots_STEP.zip',
  'https://files.waveshare.com/upload/5/51/WAVE_ROVER_DXF.rar',
  'https://files.waveshare.com/upload/b/b4/WAVE_ROVER_PDF.rar',
  'https://files.waveshare.com/upload/e/ef/WAVE_ROVER-EP_DXF.rar',
  'https://files.waveshare.com/upload/a/ab/WAVE_ROVER-EP_PDF.rar',
  'https://files.waveshare.com/upload/e/ec/WAVE_ROVER_MODEL_STL.rar',
  'https://files.waveshare.com/wiki/UPS%20Module%203S/Ups01.pdf',
  'https://files.waveshare.com/upload/f/f6/UPS_Module_3Sdxf.zip',
  'https://files.waveshare.com/upload/3/38/UPS_Module_3Sstep.zip',
  'https://files.waveshare.com/upload/e/ea/UPS_Module_3S_Code.zip',
  'https://files.waveshare.com/wiki/RaspRover/RaspRover_PI4B_AI_Kit_3D.zip',
  'https://files.waveshare.com/wiki/RaspRover/RaspRover_PT_PI4B_AI_Kit_3D.zip',
  'https://files.waveshare.com/wiki/RaspRover/RaspRover_PI4B_AI_Kit_step.zip',
  'https://files.waveshare.com/wiki/RaspRover/RaspRover_PT_PI4B_AI_Kit_step.zip',
  'https://files.waveshare.com/wiki/RaspRover/ROS_Driver_for_Robots.pdf',
  'https://files.waveshare.com/upload/e/e6/WAVE_ROVER_demo.zip',
  'https://files.waveshare.com/upload/5/51/Http_simple_ctrl.zip',
  'https://files.waveshare.com/upload/5/51/Serial_simple_ctrl.zip',
  'https://files.waveshare.com/wiki/common/9DOF_Demo.zip',
  'https://files.waveshare.com/upload/d/df/INA219.zip',
  'https://files.waveshare.com/wiki/common/WAVE_ROVER_FACTORY-25.zip'
)
foreach ($u in $files) {
  $out = Join-Path $dest ([IO.Path]::GetFileName($u).Replace('%20','_'))
  if (Test-Path $out) { Write-Host "skip $out"; continue }
  Write-Host "get  $u"
  Invoke-WebRequest -Uri $u -OutFile $out
}
