param(
    [switch]$Upload,
    [string]$Port
)

$arduinoCli = (Get-Command arduino-cli -ErrorAction SilentlyContinue).Source
if (-not $arduinoCli) {
    $candidateCli = Join-Path $env:LOCALAPPDATA "Programs\Arduino IDE\resources\app\lib\backend\resources\arduino-cli.exe"
    if (Test-Path $candidateCli) {
        $arduinoCli = $candidateCli
    }
}
if (-not $arduinoCli) {
    Write-Error "Khong tim thay arduino-cli. Hay them arduino-cli vao PATH hoac cai Arduino IDE."
    exit 1
}

$projectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $projectDir) { $projectDir = Get-Location }

$sketchDir = Join-Path $projectDir "rid_tx"
$librariesDir = Join-Path $projectDir "libraries"
$outputDir = Join-Path $projectDir "gateway\firmware_bin"
$configFile = Join-Path $sketchDir "config.h"
$fqbn = "esp32:esp32:esp32s3:USBMode=hwcdc,CDCOnBoot=cdc,FlashSize=16M,PSRAM=opi,PartitionScheme=min_spiffs"

# 1. Tu dong trich xuat phien ban FW_VERSION tu file config.h
$fwVersion = "1.1.0"
if (Test-Path $configFile) {
    $content = Get-Content $configFile -Raw
    if ($content -match '#define\s+FW_VERSION\s+"([^"]+)"') {
        $fwVersion = $matches[1]
    }
}

Write-Host "========================================================" -ForegroundColor Cyan
Write-Host "  DANG BIEN DICH FIRMWARE CHO OTA (T14)                 " -ForegroundColor Yellow
Write-Host "  Phien ban phat hien tu config.h: v$fwVersion          " -ForegroundColor Green
Write-Host "========================================================" -ForegroundColor Cyan
Write-Host "Source: $sketchDir"
Write-Host "Output: $outputDir"
Write-Host ""
Write-Host "[1/3] Dang bien dich ma nguon (vui long doi 15-30s)..." -ForegroundColor Green

& $arduinoCli compile --fqbn $fqbn --libraries $librariesDir $sketchDir --output-dir $outputDir

if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "[X] BIEN DICH THAT BAI! Vui long kiem tra lai code." -ForegroundColor Red
    pause
    exit $LASTEXITCODE
}

Write-Host ""
Write-Host "[2/3] Bien dich thanh cong! Dang dong goi firmware..." -ForegroundColor Green
$srcBin = Join-Path $outputDir "rid_tx.ino.bin"
$dstVersionedBin = Join-Path $outputDir "firmware_v$fwVersion.bin"

# Chi luu dung 1 file mang version dong tu config.h (vi du: firmware_v1.2.0.bin)
Copy-Item $srcBin $dstVersionedBin -Force

if ($Upload) {
    Write-Host ""
    Write-Host "[3/4] Dang nap firmware vao ESP32-S3..." -ForegroundColor Green
    $uploadArgs = @("upload", "--fqbn", $fqbn, "--input-dir", $outputDir)
    if ($Port) {
        $uploadArgs += @("--port", $Port)
    }
    $uploadArgs += $sketchDir
    & $arduinoCli @uploadArgs

    if ($LASTEXITCODE -ne 0) {
        Write-Host ""
        Write-Host "[X] NAP THAT BAI! Kiem tra cong COM, cap USB va che do BOOT." -ForegroundColor Red
        exit $LASTEXITCODE
    }
}

$doneStep = if ($Upload) { "[4/4]" } else { "[3/3]" }
Write-Host "$doneStep HOAN TAT! Da tao file firmware tai:" -ForegroundColor Cyan
Write-Host "      $dstVersionedBin" -ForegroundColor Yellow
if ($Upload) {
    Write-Host "      Da nap firmware vao board." -ForegroundColor Green
}
Write-Host ""
Write-Host "========================================================" -ForegroundColor Cyan
Write-Host " Mo Web ESP32 tai IP hien tren Serial Monitor, hoac mo Gateway tren PC." -ForegroundColor White
Write-Host " VA BAM NUT 'Nap Firmware Moi' DE OTA PHIEN BAN v$fwVersion!" -ForegroundColor White
Write-Host "========================================================" -ForegroundColor Cyan
Write-Host ""
