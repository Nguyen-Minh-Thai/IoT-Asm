#!/usr/bin/env bash
# run_tests.sh - bien dich va chay test firmware tren may tinh (can g++, gcc, git)
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FW="$(dirname "$HERE")"
DEPS="$HERE/.deps"
BUILD="$HERE/.build"
TINYGPS_COMMIT=0a20575      # TinyGPSPlus 1.1.0

if [ ! -d "$DEPS/TinyGPSPlus/src" ]; then
  mkdir -p "$DEPS"
  git clone -q https://github.com/mikalhart/TinyGPSPlus.git "$DEPS/TinyGPSPlus"
  git -C "$DEPS/TinyGPSPlus" checkout -q "$TINYGPS_COMMIT"
fi
mkdir -p "$BUILD"

INC=(-I "$HERE/stubs" -I "$HERE" -I "$FW/rid_tx" -I "$FW/libraries/utm" -I "$FW/libraries/id_open"
     -I "$DEPS/TinyGPSPlus/src")
# settimeofday/gettimeofday thay bang ham trong stubs/stubs.cpp
CXX=(g++ -std=c++17 -Wall -Wextra -Wno-unused-parameter -DARDUINO=10819
     -DFLASH_LOG_ENABLE=1
     -Dsettimeofday=stub_settimeofday -Dgettimeofday=stub_gettimeofday "${INC[@]}")

# --- Thu vien ---
gcc -std=c11 -Wall -Wextra -Wno-unused-parameter -Wno-array-bounds -Wno-stringop-truncation \
    -c "$FW/libraries/id_open/opendroneid.c" -o "$BUILD/opendroneid.o"
g++ -std=c++17 -w -DARDUINO=10819 "${INC[@]}" -c "$DEPS/TinyGPSPlus/src/TinyGPS++.cpp" -o "$BUILD/TinyGPS++.o"
LIBS=("$BUILD/TinyGPS++.o" "$BUILD/opendroneid.o" -lm)

STUBS="$HERE/stubs/stubs.cpp"
RID="$FW/rid_tx"

# --- 1. Test tung module ---
"${CXX[@]}" -DGPS_SOURCE_TESTING -DFLASH_LOG_TESTING -o "$BUILD/modules" "$STUBS" "$HERE/test_main.cpp" \
    "$HERE/test_gps_source.cpp" "$HERE/test_telemetry.cpp" "$HERE/test_status_led.cpp" \
    "$HERE/test_operator_id.cpp" "$HERE/test_flash_log.cpp" \
    "$RID/gps_source.cpp" "$RID/telemetry.cpp" "$RID/status_led.cpp" "$RID/flash_log.cpp" "${LIBS[@]}"

# --- 2. Test setup()/loop() cua rid_tx.ino ---
"${CXX[@]}" -o "$BUILD/rid_tx" "$STUBS" "$HERE/test_rid_tx.cpp" \
    "$RID/gps_source.cpp" "$RID/telemetry.cpp" "$RID/status_led.cpp" "$RID/flash_log.cpp" "${LIBS[@]}"

# --- 3. Kiem tra cu phap tools/gps_passthrough ---
printf '#include <Arduino.h>\n#include "gps_passthrough.ino"\n' > "$BUILD/passthrough_check.cpp"
"${CXX[@]}" -I "$FW/tools/gps_passthrough" -fsyntax-only "$BUILD/passthrough_check.cpp"
echo "gps_passthrough.ino: cu phap dung"

# --- Chay ---
status=0
for t in modules rid_tx; do
  out="$("$BUILD/$t")" || status=1
  grep -E "FAIL|kiem tra dat" <<< "$out" || true
done
[ $status -eq 0 ] && echo "TAT CA DAT" || echo "CO TEST THAT BAI"
exit $status
