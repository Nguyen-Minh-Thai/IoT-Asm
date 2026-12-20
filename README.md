# Firmware YOLO UNO (ESP32-S3) phát Remote ID qua BLE

Firmware `rid_tx` đọc dữ liệu từ module GPS (M5Stack GPS/BDS Unit v1.1, AT6668) và phát packet Remote ID (ASTM F3411 / OpenDroneID) bằng BLE Legacy Advertising, Service Data UUID 0xFFFA.

Môi trường build: `firmware-environment.md`. Chân của board: `BOARD_PINS.md`. Các sửa đổi thư viện: `PATCHES.md`. Lịch sử phiên bản: `CHANGELOG.md`.

## Mục lục

1. Cấu trúc code
2. Nạp firmware
3. Giao diện: log Serial, lệnh Serial, đèn LED
4. Hướng dẫn lấy file log
5. Kiểm thử trên máy tính
6. Cấu hình và lưu ý

## 1. Cấu trúc code

Toàn bộ lệnh trong tài liệu này chạy từ **thư mục gốc của repo** (thư mục chứa `platformio.ini` và `build_firmware.ps1`, ví dụ `IoT-Asm-main/`):

    <thư mục gốc repo>/
      rid_tx/                 firmware chính (mở rid_tx/rid_tx.ino trong Arduino IDE)
        rid_tx.ino            nối các module: setup(), loop(), lệnh Serial
        config.h              mọi hằng số (ID, chân, GPS, WiFi, MQTT, nhịp) và kiểm tra lúc biên dịch
        partitions.csv        bảng phân vùng 16MB hỗ trợ OTA (ota_0, ota_1, spiffs)
        gps_source.h/.cpp     đọc NMEA qua UART1 bằng TinyGPSPlus, điền UTM_data, home, đồng hồ
        telemetry.h/.cpp      log CSV 1 dòng mỗi giây ra Serial
        flash_log.h/.cpp      ghi cùng log đó vào flash (LittleFS), đọc lại bằng lệnh d
        status_led.h/.cpp     đèn xanh GPIO48, báo trạng thái bằng số lần nháy
        wifi_manager.h/.cpp   kết nối WiFi STA non-blocking
        web_server.h/.cpp     Web Server local cổng 80 (/api/status, /api/ota, /api/home)
        ota_handler.h/.cpp    tải và nạp firmware OTA qua HTTP
        ble_stats.h           khai báo bộ đếm packet BLE (định nghĩa trong thư viện, PATCH #2)
      libraries/              thư viện id_open và utm (đã vá, xem PATCHES.md)
      gateway/                IoT Gateway trên PC (Python Flask, BLE, Serial, CoreIOT, SQLite)
      test/                   test trên máy tính, không cần board
      tools/                  sketch chẩn đoán và script ghi log (xem tools/README.md)
      build_firmware.ps1      script PowerShell tự build file .bin OTA và tùy chọn nạp qua USB
      platformio.ini          cấu hình build/upload bằng PlatformIO (env esp32s3)
      HUONG_DAN_CHAY_DEMO.md  hướng dẫn chạy demo tổng hợp (T3, T7, T8, T10, T11, T13, T14, N06)

Luồng dữ liệu, mỗi module chỉ làm một việc và chỉ `rid_tx.ino` biết toàn hệ thống:

    module GPS --> gps_source --> UTM_data utm_data --+--> id_open transmit() --> BLE, 1 packet / 75 ms
      (UART1)      1 lần / giây    (dữ liệu dùng       |    (Location, System, Basic ID, Self-ID, Operator ID)
                                    chung)             +--> telemetry_line()  --> Serial, 1 dòng CSV / giây
                                                                                  +--> flash_log_write() --> flash, cùng dòng đó

- `UTM_data` khai báo trong `libraries/utm/utm.h` là cấu trúc mà id_open đọc để đóng gói. `gps_source` điền vị trí, tốc độ, hướng, số vệ tinh. `rid_tx.ino` điền ngày giờ (`fill_time`) và vị trí người điều khiển (`base_*`).
- id_open không đọc `hdop_s` và `vdop_s`, độ chính xác ngang cố định 10 m, nên firmware không điền hai trường này.

## 2. Nạp firmware

1. Cài thư viện TinyGPSPlus qua Arduino IDE, Library Manager.
2. Cắm cáp Grove của module GPS vào cổng D4 và D3 trên board: GND, 5V, TX của GPS nối D3 GPIO6, RX của GPS nối D4 GPIO7 (xem `BOARD_PINS.md`). Nếu không có dữ liệu thì đảo hai dây TX và RX.
3. Nạp `tools/gps_passthrough` trước. Sketch tự thử các tổ hợp baud và định dạng, in dòng `# => CHỌN: ...` và tóm tắt mỗi 2 giây gồm `fix`, `ve_tinh` (số vệ tinh dùng để fix), `nhin_thay` (số vệ tinh anten đang thấy) và `hdop`. Cần để gần cửa sổ hoặc ngoài trời, trong nhà thường không có fix. Lệnh `v` bật hoặc tắt in câu thô, lệnh `r` đo lại.
4. Nếu baud khác 115200 hoặc module chạy 7N1, sửa `GPS_BAUD` và `GPS_UART_7N1` trong `rid_tx/config.h`.
5. Nạp `rid_tx`. Đèn xanh nháy 2 lần mỗi giây cho đến khi đủ 7 vệ tinh.

Cấu hình Arduino IDE: board `ESP32S3 Dev Module`, esp32 core `2.0.17`, Flash Size `16MB`, PSRAM `OPI PSRAM`, Partition Scheme `Minimal SPIFFS (1.9MB APP with OTA/190KB SPIFFS)` (hoặc `Custom` dùng `rid_tx/partitions.csv`). Chi tiết trong `firmware-environment.md`.

### Build và nạp bằng CLI

Có thể build firmware chính từ thư mục gốc bằng PlatformIO (cần cài PlatformIO Core/CLI):

```powershell
pio run
pio run -t upload --upload-port COM8
pio device monitor --port COM8 --baud 115200
```

Thay `COM8` bằng cổng của board. Nếu upload không kết nối, giữ BOOT, nhấn rồi thả RESET, sau đó thả BOOT và chạy lại lệnh upload.

Hoặc dùng Arduino CLI để vừa build file OTA vừa nạp board:

```powershell
.\build_firmware.ps1 -Upload -Port COM8
```

Bỏ `-Upload` để chỉ build file `.bin`. Script tìm `arduino-cli` trong `PATH` hoặc thư mục cài Arduino IDE trong `%LOCALAPPDATA%`.

Hành vi chính của `rid_tx/gps_source.cpp`:

- Mỗi giây điền `UTM_data` từ câu GGA và RMC mới nhất. Mất fix quá `GPS_FIX_MAX_AGE_MS` (2 giây) hoặc dưới 7 vệ tinh thì packet Location báo lỗi, firmware không phát tọa độ cũ như tọa độ hợp lệ.
- Home, tức vị trí người điều khiển, là điểm fix đạt chuẩn đầu tiên. Độ cao AGL bằng độ cao MSL hiện tại trừ độ cao home.
- Heading giữ giá trị cũ khi tốc độ dưới 1 kn, vì hướng GPS không tin cậy lúc đứng yên.
- Đồng hồ hệ thống đồng bộ theo giờ GPS, chỉ khi có fix và mỗi 60 giây. Trước đó đồng hồ chạy từ `CLOCK_START_EPOCH` trong `config.h`.

## 3. Giao diện

### 3.1. Log Serial

- 115200 baud, USB CDC, mỗi dòng kết thúc bằng `\n`, riêng dòng header `H,` kết thúc bằng `\r\n`.
- Dòng bắt đầu bằng `#` là ghi chú, `H,` là header, `D,` là dữ liệu, 1 dòng mỗi giây.
- Lúc khởi động: `# rid_tx boot ...`, `# identity uav=... operator=... self_id=...` (ID đang phát), `# gps uart ...`, rồi header.
- Dòng `# first_tx ms=N` in một lần, cho biết thời điểm (ms tính từ lúc chip khởi động) packet BLE đầu tiên được phát. Sau 5 giây mà chưa có packet nào thì in một dòng `# CẢNH BÁO ...`.
- Header: `H,ms,utc,lat,lon,alt_msl,alt_agl,speed_kn,heading,sats,tx,err,heap`.
- Cổng COM có thể biến mất vài giây mỗi lần board reset.

### 3.2. Lệnh Serial

Mỗi lệnh là một ký tự.

| Lệnh | Ý nghĩa                                                                  |
| ---- | ------------------------------------------------------------------------ |
| h    | in header                                                                |
| v    | in phiên bản                                                             |
| l    | liệt kê file log trong flash và dung lượng còn trống                     |
| d    | in nội dung mọi file log trong flash (dùng với `capture_log.ps1 -Dump`)  |
| E    | xóa mọi file log trong flash và mở file mới `s001.csv` (chữ E hoa)       |
| ?    | trợ giúp                                                                 |

### 3.3. Đèn xanh GPIO48

| Kiểu nháy             | Ý nghĩa         |
| --------------------- | --------------- |
| 1 lần mỗi giây        | bình thường     |
| 2 lần mỗi giây        | chưa có GPS fix |
| nháy nhanh liên tục   | BLE báo lỗi     |

## 4. Hướng dẫn lấy file log

Có hai cách lấy log. Cách A ghi trực tiếp khi board nối laptop. Cách B dùng khi đo ngoài hiện trường bằng sạc dự phòng, board tự ghi log vào flash và tải về sau.

Yêu cầu chung: Windows với PowerShell, board nối USB, đã biết số cổng COM của board (Device Manager, mục Ports). Cổng COM chỉ mở được bởi một chương trình, nên phải đóng Serial Monitor của Arduino IDE trước khi chạy script. Tham số `-Port` mặc định là COM8, nếu board ở cổng khác thì thêm `-Port COMx`.

### 4.1. Cách A: ghi log trực tiếp qua Serial

Dùng khi board đang nối laptop.

1. Đóng Serial Monitor của Arduino IDE.
2. Chạy từ thư mục gốc của repo (nơi chứa thư mục `tools/`):

        powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\capture_log.ps1 -Port COM8 -Count 60 -Out gps.csv

   `-Count` là số dòng D cần ghi, `-Out` là file CSV đầu ra. Script in tóm tắt gồm số dòng, utc đầu và cuối, số vệ tinh nhỏ nhất và lớn nhất, khoảng cách giữa các dòng, bộ đếm tx, err và heap.

### 4.2. Cách B: tải log đã ghi trong flash

Từ firmware 0.6.0, mọi dòng log in ra Serial (dòng `#`, `H,` và `D,`) cũng được ghi vào flash của board bằng LittleFS, nên board chạy bằng sạc dự phòng vẫn có log.

Cách flash log hoạt động:

- Mỗi lần cấp nguồn tạo một file mới: `s001.csv`, `s002.csv`, ... Dòng `# flash_log file=/s00N.csv free=...` lúc khởi động cho biết file đang ghi.
- Chỉ giữ 10 file gần nhất (`FLASH_LOG_KEEP_FILES`). Lúc khởi động, file cũ nhất bị xóa để file mới là file thứ 10. Cắm vào laptop cũng là một lần cấp nguồn, nên cần tải log trước khi cắm lại quá nhiều lần.
- Phân vùng dùng là `spiffs` của Partition Scheme Default 4MB with spiffs, dung lượng 1,375 MB, đủ cho khoảng 3,5 giờ log. Nếu không có `spiffs` thì dùng `ffat`. Lần đầu tiên board tự format phân vùng và mất vài giây.
- Mỗi dòng được flush ngay, nên rút nguồn đột ngột chỉ mất dòng đang ghi.
- Dung lượng còn trống dưới `FLASH_LOG_MIN_FREE` (16 KB) thì ngừng ghi và in cảnh báo. Tắt hẳn flash log bằng `FLASH_LOG_ENABLE 0` trong `config.h`.

Các bước:

1. Trước khi ra hiện trường, không bắt buộc: nối board vào laptop, mở Serial Monitor, gõ `E` để xóa log cũ, rồi rút cáp. Sau lệnh này file đang ghi là `s001.csv`.
2. Ngoài hiện trường: cắm board vào sạc dự phòng. Mỗi lần cấp nguồn là một file log. Rút cáp khi kết thúc chặng đo.
3. Khi về: nối board vào laptop. Board khởi động lại và mở thêm một file mới, đây là hành vi bình thường. Có thể gõ `l` trong Serial Monitor để xem danh sách file và dung lượng còn trống.
4. Đóng Serial Monitor của Arduino IDE, rồi chạy từ thư mục gốc của repo:

        powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\capture_log.ps1 -Port COM8 -Dump -OutDir flash_log

   Script gửi lệnh `d` một lần, nhận nội dung từng file và lưu vào thư mục `-OutDir`:

   - `sNNN.csv`: dòng `H,` và `D,` của file thứ NNN.
   - `sNNN_notes.txt`: các dòng `#` gồm boot, identity, first_tx và cảnh báo.

5. Kiểm tra tải đủ: với mỗi file script in dòng `== sNNN.csv: X byte trong flash, nhận X byte`. Hai số khớp nghĩa là tải đủ. Nếu lệch, script in `KHONG KHOP`, khi đó chạy lại bước 4.
6. Sau khi đã sao lưu log, gõ `E` trong Serial Monitor để xóa toàn bộ log trong flash.

Lưu ý:

- Lệnh `E` mở lại file `s001.csv`, bộ đếm tx của phiên đó không bị reset.
- Sau `s999` số file được đánh lại từ đầu.
- Nếu script báo không mở được cổng, kiểm tra Serial Monitor đã đóng và số cổng COM đúng chưa.
- Mỗi file log tương ứng một lần cấp nguồn. Ghi lại thời gian và vị trí từng chặng đo ngoài hiện trường để đối chiếu file với chặng sau khi tải.

## 5. Kiểm thử trên máy tính

Chạy từ thư mục gốc của repo (nơi chứa thư mục `test/`):

    bash ./test/run_tests.sh

Cần g++, gcc và git (lần đầu tải TinyGPSPlus 1.1.0 về `test/.deps/`). Script build và chạy hai chương trình:

| Chương trình | Kiểm tra                                                                                                                         |
| ------------ | -------------------------------------------------------------------------------------------------------------------------------- |
| `modules`    | từng module: gps_source (với TinyGPSPlus thật), telemetry, status_led, byte Operator ID (với opendroneid.c thật)                 |
| `rid_tx`     | `rid_tx.ino`: setup, 1 dòng log mỗi giây, lệnh Serial, cảnh báo BLE, đèn, chưa fix sang có fix (chốt home, đồng bộ giờ), mất fix |

Thêm một kiểm tra tĩnh: `tools/gps_passthrough` đúng cú pháp.

Cấu trúc `test/`: `stubs/` (Arduino.h, id_open.h thay cho bản thật và biến dùng chung trong stubs.cpp), `check.h` (macro CHECK), `nmea_fixture.h` (tạo câu NMEA), mỗi file `test_*.cpp` ứng với một module. Chạy được trên Linux và Windows (MSYS2/MinGW). Test không thay thế việc chạy trên board.

## 6. Cấu hình và lưu ý

- `config.h` có static_assert kiểm tra ID (tối đa 20 ký tự), Self-ID (tối đa 23 ký tự) và chu kỳ dữ liệu. Sai thì báo lỗi lúc biên dịch.
- Operator ID `LAB-OPERATOR-01` được mã hóa đúng (giữ nguyên dấu gạch, đã test bằng opendroneid.c). Drone Scanner vẫn gắn nhãn Invalid data ở trường Operator ID với mọi ID thử, gồm `VNM87labtest0001-abc` (định dạng số đăng ký EU) và ví dụ mẫu `NLD87astrdge12kc-xyz`. Nguyên nhân chưa xác định, trường này không ảnh hưởng vị trí.

## 7. Gateway gửi notification lên CoreIoT

Gateway lưu mỗi notification cùng sự kiện vào bảng SQLite `notification_outbox` trước khi publish lên MQTT telemetry topic `v1/devices/me/telemetry`. Nếu CoreIOT chưa kết nối hoặc publish chưa được xác nhận, Gateway giữ notification ở trạng thái chờ và tự thử lại theo lịch tăng dần (tối đa mỗi 60 giây), kể cả sau khi Gateway khởi động lại. Bốn loại event `HIGH_SPEED_DETECTED`, `HEAP_MEMORY_OVERLOAD`, `STORAGE_FLASH_OVERLOAD` và `DATA_RATE_OVERLOAD` dùng chung giá trị cooldown đặt trong `gateway/config.json` (`event_cooldown_seconds`, mặc định 60 giây); đặt `0` để tắt cooldown. Ngưỡng phát hiện `DATA_RATE_OVERLOAD` cũng chỉnh trong file này qua `data_rate_threshold_per_second` (mặc định 10 gói/giây, đo trên cửa sổ 1 giây). Các loại event khác không bị giới hạn cooldown này. Khởi động lại Gateway sau khi sửa file cấu hình. Dashboard chỉ hiện trạng thái chờ gửi khi notification chưa được gửi. Trong PowerShell, đặt access token của device CoreIOT trước khi chạy gateway:

```powershell
$env:COREIOT_TOKEN = "<device access token>"
python .\gateway\gateway_server.py
```

Mặc định gateway dùng `app.coreiot.io:1883`. Có thể đặt thêm `COREIOT_HOST` và `COREIOT_PORT` nếu tài khoản dùng broker khác. Payload sự kiện có các trường `type`, `event`, `event_type`, `severity`, `description`, `timestamp`, `latitude` và `longitude`, cùng `notification_id` để nhận diện lần gửi khi cần chống trùng. Trạng thái **Đã đồng bộ** nghĩa là MQTT broker đã xác nhận publish QoS 1; nếu muốn CoreIOT tạo alarm hoặc gửi push alert/email/Telegram, cần cấu hình Rule Chain và kênh thông báo tương ứng trên nền tảng.

Gateway hiện có giá trị mặc định trong `gateway/gateway_server.py` (ví dụ `ESP32_IP="192.168.1.19"`, `SERIAL_PORT="COM7"`), nhưng bạn nên đặt lại theo đúng máy và mạng của mình trước khi chạy từ thư mục gốc của repo (nơi chứa thư mục `gateway/`):

```powershell
$env:ESP32_IP = "192.168.1.11"
$env:SERIAL_PORT = "COM7"
$env:BLE_MODE = "AUTO"
python .\gateway\gateway_server.py
```

`BLE_MODE=AUTO` bật cả BLE, Wi-Fi và Serial; `BLE_MODE=BLE` chỉ nhận BLE nên không có số vệ tinh và không đọc trạng thái OTA từ API Wi-Fi của ESP32. Xem trạng thái khởi động, MQTT và nguồn telemetry tại `http://localhost:5000/api/health`. Sự kiện OTA gửi cả `ota_event`, `ota_notification`, `ota_severity` và các trường sự kiện chuẩn (`event`, `severity`, `description`) để Rule Chain có thể lọc theo `ota_event`.

Có thể kích hoạt OTA từ CoreIoT bằng RPC đến device Gateway: method `trigger_ota`, params tùy chọn `{"url":"https://.../firmware.bin"}`. URL phải được ESP32 truy cập trực tiếp; nếu bỏ `url`, Gateway dùng firmware mới nhất trong `gateway/firmware_bin`. RPC response trả trạng thái Gateway nhận lệnh OTA; tiến trình và kết quả cuối cùng tiếp tục được báo qua telemetry OTA như luồng hiện tại.

Gateway dùng một Home duy nhất từ vị trí base GPS do ESP32 gửi (`base_latitude`, `base_longitude`). Tọa độ Operator/Home quảng bá qua BLE không đặt hoặc ghi đè vị trí này. Nút **Cập nhật Home theo GPS hiện tại của drone** trên Gateway, hoặc RPC `update_home` từ button CoreIoT với params `{}`, yêu cầu ESP32 chốt tọa độ GPS hiện tại làm Home mới. ESP32 cần GPS fix hợp lệ với ít nhất 7 vệ tinh; tọa độ mới được cập nhật trong Gateway và publish lên CoreIoT telemetry.

Khi khởi động, gateway đợi MQTT kết nối tối đa 10 giây rồi mới bật các luồng telemetry. Nếu broker chưa kết nối sau thời gian này, dashboard vẫn chạy nhưng CoreIoT sẽ chưa nhận dữ liệu; kiểm tra trạng thái tại `/api/health`.
