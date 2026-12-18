# capture_log.ps1 - luu log cua rid_tx ra CSV va in tom tat (cach chay: firmware/README.md)
#   Mac dinh: ghi cac dong D dang chay truc tiep qua Serial
#   -Dump   : tai cac file log da ghi trong flash cua board (lenh d), moi file 1 CSV trong -OutDir
param(
  [string]$Port = "COM8",
  [int]$Count = 60,
  [string]$Out = "capture.csv",
  [int]$TimeoutSec = 0,
  [switch]$Dump,
  [string]$OutDir = "flash_log"
)

# In tom tat cac dong D
function Show-Summary($rows, $name) {
  # cot: 0=D 1=ms 2=utc 3=lat 4=lon 5=alt_msl 6=alt_agl 7=speed 8=heading 9=sats 10=tx 11=err 12=heap
  $f = $rows | ForEach-Object { ,$_.Split(',') }
  $ms = $f | ForEach-Object { [int64]$_[1] }
  $gap = for ($i = 1; $i -lt $ms.Count; $i++) { $ms[$i] - $ms[$i-1] }
  $g = $gap | Measure-Object -Minimum -Maximum -Average
  $hp = $f | ForEach-Object { [int64]$_[12] } | Measure-Object -Minimum -Maximum
  $sv = $f | ForEach-Object { [int]$_[9] } | Measure-Object -Minimum -Maximum
  "So dong D      : " + $rows.Count
  "utc dau / cuoi : " + $f[0][2] + " / " + $f[-1][2]
  "sats min / max : {0} / {1}" -f $sv.Minimum, $sv.Maximum
  "ms gap min/max/avg : {0} / {1} / {2}" -f $g.Minimum, $g.Maximum, $g.Average
  "tx dau / cuoi  : " + $f[0][10] + " / " + $f[-1][10]
  "err cuoi       : " + $f[-1][11]
  "heap min / max : {0} / {1}" -f $hp.Minimum, $hp.Maximum
  "Da luu         : $name"
}

if ($TimeoutSec -le 0) { $TimeoutSec = if ($Dump) { 60 } else { $Count + 30 } }

$sp = New-Object System.IO.Ports.SerialPort $Port, 115200, ([System.IO.Ports.Parity]::None), 8, ([System.IO.Ports.StopBits]::One)
$sp.DtrEnable = $false
$sp.RtsEnable = $false
$sp.ReadTimeout = 500
$sp.ReadBufferSize = 1048576
$sp.NewLine = "`n"
try { $sp.Open() } catch {
  Write-Host "Khong mo duoc $Port : $_"
  Write-Host "Hay dong Serial Monitor cua Arduino IDE roi chay lai."
  exit 1
}
Start-Sleep -Milliseconds 300
$sp.DiscardInBuffer()

if ($Dump) {
  # --- Tai log trong flash: #DUMP_BEGIN ten kich_thuoc ... #DUMP_END ten ... #DUMP_DONE n
  New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
  $sp.Write("d")
  $cur = $null; $lines = $null; $size = 0; $files = 0; $done = $false
  $deadline = (Get-Date).AddSeconds($TimeoutSec)
  while (-not $done -and (Get-Date) -lt $deadline) {
    try { $raw = $sp.ReadLine() }
    catch [System.TimeoutException] { continue }
    catch { Write-Host "Loi doc cong: $_"; break }
    $deadline = (Get-Date).AddSeconds($TimeoutSec)      # con nhan du lieu thi gia han
    $line = $raw.TrimEnd("`r")
    if ($line -match '^#DUMP_BEGIN (\S+) (\d+)$') {
      $cur = $Matches[1]; $size = [int64]$Matches[2]; $lines = New-Object System.Collections.ArrayList
      continue
    }
    if ($line -match '^#DUMP_END ') {
      $bytes = ($lines | Measure-Object -Property Length -Sum).Sum + $lines.Count
      $base = [System.IO.Path]::GetFileNameWithoutExtension($cur)
      $csv = Join-Path $OutDir "$base.csv"
      $notes = Join-Path $OutDir "$base`_notes.txt"
      $hd = @($lines | Where-Object { $_ -match '^(H|D),' })
      $nt = @($lines | Where-Object { $_.StartsWith('#') })
      $hd | Set-Content -Encoding ascii $csv
      $nt | Set-Content -Encoding ascii $notes
      Write-Host ""
      Write-Host ("== {0}: {1} byte trong flash, nhan {2} byte{3}" -f $cur, $size, $bytes,
                  $(if ($bytes -eq $size -or $bytes -eq $size + 1) { "" } else { "  (KHONG KHOP, tai lai)" }))
      $rows = @($hd | Where-Object { $_ -match '^D,\d+,' })
      if ($rows.Count -ge 2) { Show-Summary $rows $csv } else { "So dong D      : " + $rows.Count + "  (bo qua tom tat)" }
      "Ghi chu        : $notes"
      $files++; $cur = $null
      continue
    }
    if ($line -match '^#DUMP_DONE (\d+)$') { $done = $true; continue }
    if ($cur) { [void]$lines.Add($line) }
  }
  $sp.Close()
  if (-not $done) { Write-Host "Khong nhan duoc #DUMP_DONE (firmware 0.6.0 tro len moi co lenh d)."; exit 1 }
  Write-Host ""
  Write-Host "Da tai $files file vao $OutDir. Xoa log trong flash: go E trong Serial Monitor."
  exit 0
}

# --- Ghi log dang chay qua Serial
$sp.Write("h")                 # yeu cau in lai header

$started = $false
$h = $null
$rows = New-Object System.Collections.ArrayList
$deadline = (Get-Date).AddSeconds($TimeoutSec)
while ($rows.Count -lt $Count -and (Get-Date) -lt $deadline) {
  try { $line = $sp.ReadLine().Trim() }
  catch [System.TimeoutException] { continue }
  catch { Write-Host "Loi doc cong: $_"; break }
  if ($line.StartsWith("H,")) { $h = $line; $started = $true; continue }
  if (-not $started) { continue }
  if ($line -match '^D,\d+,') {
    [void]$rows.Add($line)
    if ($rows.Count % 10 -eq 0) { Write-Host ("  ... {0}/{1}" -f $rows.Count, $Count) }
  }
}
$sp.Close()

if ($rows.Count -lt 2) { Write-Host "Khong du du lieu (chi co $($rows.Count) dong D)."; exit 1 }
if ($h) { $all = @($h) + $rows } else { $all = $rows }
$all | Set-Content -Encoding ascii $Out
Show-Summary $rows $Out
