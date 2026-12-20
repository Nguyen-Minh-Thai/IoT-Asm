# HƯỚNG DẪN THỰC THI & DEMO TOÀN DIỆN (T3, T7, T8, T10, T11, T13, T14, N06)

Tài liệu này hướng dẫn cách build, nạp firmware và vận hành toàn bộ hệ sinh thái mã nguồn hiện tại trong repo để chạy demo các hạng mục T3, T7, T8, T10, T11, T13, T14 và N06.

---

## 1. Cấu trúc mã nguồn hiện tại

```text
IoT-Asm-main/
├── rid_tx/                     # FIRMWARE ESP32-S3 (Arduino / PlatformIO)
│   ├── config.h                # Cấu hình WiFi, MQTT, ID Remote ID, FW_VERSION (hiện tại 1.1.14)
│   ├── partitions.csv          # Bảng phân vùng bộ nhớ hỗ trợ OTA (ota_0, ota_1, spiffs)
│   ├── wifi_manager.h/.cpp     # Kết nối WiFi STA non-blocking
│   ├── ota_handler.h/.cpp      # Tự động tải & flash binary qua HTTP (T14)
│   ├── web_server.h/.cpp       # Web Server local nhúng trên chip tại cổng 80 (T7)
│   ├── gps_source.h/.cpp       # Đọc NMEA qua UART1 (TinyGPSPlus)
│   ├── telemetry.h/.cpp        # Log CSV qua Serial
│   ├── flash_log.h/.cpp        # Ghi log vào LittleFS (bật/tắt qua FLASH_LOG_ENABLE)
│   ├── status_led.h/.cpp       # Điều khiển LED trạng thái GPIO48
│   └── rid_tx.ino              # Vòng lặp chính điều phối tất cả
│
├── gateway/                    # IOT GATEWAY TRÊN PC (Python)
│   ├── gateway_server.py       # Flask server trung tâm (port 5000): Live Map + OTA + CoreIOT
│   ├── event_engine.py         # Phát hiện sự kiện (Geofence, Fix, Overload) & lưu SQLite (N06, T13)
│   ├── coreiot_client.py       # Kết nối MQTT & RPC tới CoreIOT (T8, T11)
│   ├── serial_reader.py        # Đọc telemetry qua cổng COM
│   ├── ble_scanner.py          # Quét & giải mã gói Remote ID UUID 0xFFFA (T3)
│   ├── config.json             # Cấu hình cooldown sự kiện & ngưỡng DATA_RATE_OVERLOAD
│   ├── templates/index.html    # Dashboard giám sát Leaflet.js (T10, T13, T14, N06)
│   └── firmware_bin/           # Chứa các file firmware_vX.Y.Z.bin phục vụ OTA
│
├── libraries/                  # Thư viện id_open và utm (đã vá, xem PATCHES.md)
├── build_firmware.ps1          # Script PowerShell tự build .bin OTA (arduino-cli) & tùy chọn upload
└── platformio.ini              # Cấu hình build/upload bằng PlatformIO (esp32s3)
```

---

## 2. Cài đặt môi trường & Nạp Firmware cho ESP32-S3

### Bước 1: Cài đặt thư viện Python cho Gateway
Mở PowerShell tại **thư mục gốc của repo** (thư mục chứa `build_firmware.ps1`, `platformio.ini`, `rid_tx/`, `gateway/`, ví dụ `...\IoT-Asm-main`) và chạy:
```powershell
pip install flask bleak pyserial paho-mqtt requests
```

> **Lưu ý về đường dẫn & thông số theo từng máy:**
> - Toàn bộ lệnh `.\build_firmware.ps1`, `pio run`, `python .\gateway\...` dưới đây đều chạy từ **thư mục gốc của repo** (nếu bạn `cd` vào thư mục `gateway/` thì bỏ tiền tố `.\gateway\` khi chạy Python).
> - Đường dẫn thư viện Arduino (`libraries/`) nằm ngay tại `<thư mục gốc repo>\libraries\`; nếu dùng Arduino IDE, trỏ **Sketchbook location** về `<thư mục gốc repo>` để IDE nhận đúng `id_open` và `utm`.
> - Các thông số như cổng `COMx`, `ESP32_IP`, `WIFI_SSID`, `MQTT_SERVER`, `COREIOT_TOKEN` phụ thuộc vào máy tính, mạng WiFi và thiết bị của từng người.

### Bước 2: Cấu hình thông số trước khi build
Mở file `rid_tx/config.h` và kiểm tra/sửa các thông số phù hợp với mạng và thiết bị CoreIOT của bạn:
- `WIFI_SSID` và `WIFI_PASSWORD`: Tên và mật khẩu WiFi / Hotspot.
- `MQTT_SERVER`: Địa chỉ IP của Gateway PC hoặc broker MQTT (nếu dùng trực tiếp từ chip).
- `MQTT_DEVICE_TOKEN`: Access Token của device trên CoreIOT.
- `UAV_ID`, `OPERATOR_ID`, `SELF_ID_TEXT`: Thông tin Remote ID (hiện tại `SELF_ID_TEXT` là `"MY DRONE V4.0"`, `FW_VERSION` là `"1.1.14"`).

### Bước 3: Build & Nạp Firmware lên ESP32-S3
Bạn có thể dùng một trong 3 cách sau:

- **Cách 1: Dùng script `build_firmware.ps1` (Khuyên dùng — tự tạo luôn file `.bin` cho OTA)**
  ```powershell
  .\build_firmware.ps1 -Upload -Port COM8
  ```
  *(Thay `COM8` bằng cổng COM thực tế của ESP32-S3. Script tự đọc `FW_VERSION` trong `rid_tx/config.h` và xuất file `gateway/firmware_bin/firmware_v<FW_VERSION>.bin`.)*

- **Cách 2: Dùng PlatformIO CLI**
  ```powershell
  pio run
  pio run -t upload --upload-port COM8
  ```

- **Cách 3: Dùng Arduino IDE**
  1. Mở `rid_tx/rid_tx.ino` bằng Arduino IDE (cần trỏ Sketchbook hoặc copy thư mục `libraries/`).
  2. Trong menu **Tools**:
     - Board: `ESP32S3 Dev Module`
     - USB CDC On Boot: `Enabled`, USB Mode: `Hardware CDC and JTAG`
     - Flash Size: `16MB`, PSRAM: `OPI PSRAM`
     - Partition Scheme: `Minimal SPIFFS (1.9MB APP with OTA/190KB SPIFFS)` hoặc `Custom` (dùng `rid_tx/partitions.csv`).
  3. Bấm **Upload**, sau đó mở Serial Monitor (115200 baud) để lấy địa chỉ IP của ESP32 (ví dụ: `192.168.1.19`).

### Bước 4: Chuẩn bị file Firmware mới hơn cho bài test OTA (T14)
> Lưu ý: Gateway (`gateway_server.py`) sẽ tự động chọn file `firmware_vX.Y.Z.bin` có **số phiên bản cao nhất** trong thư mục `gateway/firmware_bin/`. Vì vậy bản OTA mới phải có `FW_VERSION` lớn hơn bản đang nạp trên ESP32 (và lớn hơn các file cũ trong `gateway/firmware_bin/`).

1. Nạp bản hiện tại (ví dụ `1.1.14`) lên ESP32-S3 trước.
2. Trong `rid_tx/config.h`, tăng `FW_VERSION` (ví dụ lên `"1.1.15"`) và đổi `SELF_ID_TEXT` (ví dụ `"OTA VERIFIED V1.1.15"`) để dễ kiểm chứng sau khi OTA.
3. Chạy lệnh build **không nạp qua USB**:
   ```powershell
   .\build_firmware.ps1
   ```
   Script sẽ tự tạo `gateway/firmware_bin/firmware_v1.1.15.bin`. *(Nếu dùng Arduino IDE, chọn **Sketch -> Export Compiled Binary** rồi copy file `.bin` vào `gateway/firmware_bin/firmware_v1.1.15.bin`.)*

---

## 3. Kịch bản chạy & Demo từng mục

### A. Demo T7 (Web Server nhúng trên ESP32-S3)
- Đảm bảo điện thoại hoặc PC dùng chung mạng WiFi với ESP32.
- Mở trình duyệt truy cập IP của ESP32 in trên Serial Monitor: `http://<ESP32_IP>`
- Màn hình hiển thị giao diện web local màu tối với tọa độ GPS, số vệ tinh cập nhật liên tục và phiên bản `FW: <FW_VERSION>`.

### B. Demo T3 (Quét & giải mã BLE Remote ID)
- Mở PowerShell tại thư mục gốc của repo và chạy:
  ```powershell
  python .\gateway\ble_scanner.py
  ```
- Script sẽ quét gói quảng bá BLE Service UUID `0xFFFA` (ASTM F3411) từ ESP32 và in ra `Basic ID`, `Location`, `Operator ID`, `Self-ID` (ví dụ `MY DRONE V4.0`).

### C. Demo T8, T10 & N06 (Gateway Local, CoreIOT Telemetry & Event Engine)
1. Thiết lập các biến môi trường phù hợp với máy và thiết bị của bạn rồi khởi động Gateway:
   ```powershell
   $env:ESP32_IP = "192.168.1.19"          # Đổi thành IP thực tế của ESP32
   $env:SERIAL_PORT = "COM7"               # Đổi thành cổng COM nếu cắm USB
   $env:COREIOT_TOKEN = "keluea4umrygsk43otm8"
   $env:COREIOT_HOST = "app.coreiot.io"
   $env:BLE_MODE = "AUTO"                  # AUTO (BLE + WiFi + Serial) hoặc BLE
   python .\gateway\gateway_server.py
   ```
   *(Có thể kiểm tra trạng thái kết nối MQTT, Serial và nguồn dữ liệu tại `http://localhost:5000/api/health`.)*
2. Mở trình duyệt vào `http://localhost:5000`:
   - **T10:** Quan sát bản đồ Leaflet.js real-time, marker di chuyển và vẽ vệt đường đi (polyline). Nếu test trong nhà chưa có GPS fix, có thể dùng nút mô phỏng di chuyển trên dashboard (`/api/mock_move`).
   - **T8:** Telemetry và thông báo sự kiện được đẩy lên CoreIOT qua MQTT (`v1/devices/me/telemetry`).
   - **N06:**
     1. Khi GPS có fix (≥ 7 vệ tinh), hệ thống xác lập vùng Geofence bán kính 150m màu vàng.
     2. Cột sự kiện hiển thị `[INFO] HOME_SET`, `[INFO] GPS_FIX_ACQUIRED`.
     3. Che anten GPS (hoặc mất fix quá 2 giây) $\rightarrow$ phát hiện `[CRITICAL] GPS_FIX_LOST` và lưu vào `gateway/events.db`.
     4. Di chuyển ra ngoài bán kính 150m $\rightarrow$ cảnh báo `[WARNING] GEOFENCE_BREACH`.

### D. Demo T11 (Điều khiển hai chiều qua CoreIOT RPC)
- Gateway tự động lắng nghe RPC trên topic `v1/devices/me/rpc/request/+` và hỗ trợ 2 method:
  1. `update_home` (params `{}`): Yêu cầu ESP32 lấy tọa độ GPS hiện tại (cần fix ≥ 7 vệ tinh) chốt làm vị trí Home mới và đồng bộ lại lên Gateway / CoreIOT. *(Trên dashboard local cũng có nút cập nhật Home gọi `/api/update_home`.)*
  2. `trigger_ota` (params `{}` hoặc `{"url": "http://.../firmware.bin"}`): Kích hoạt OTA từ xa từ dashboard CoreIOT; nếu bỏ trống `url`, Gateway tự lấy bản firmware mới nhất trong `gateway/firmware_bin/`.

### E. Demo T13 (Cảnh báo quá tải dữ liệu & bộ nhớ)
Trên giao diện Gateway (`http://localhost:5000`), trong thẻ **Sự kiện & Cảnh báo T13**, có 2 nút test nhanh:
1. Bấm nút test quá tải tần số (`/api/test_t13_rate_overload`): Gửi dồn dập 12 gói tin/giây vượt ngưỡng `data_rate_threshold_per_second` (mặc định `10` trong `gateway/config.json`) $\rightarrow$ phát sinh sự kiện `DATA_RATE_OVERLOAD` (`CRITICAL`).
2. Bấm nút test tràn bộ nhớ (`/api/test_t13_memory_overload`): Mô phỏng RAM Heap thấp và Flash sắp đầy $\rightarrow$ phát sinh `HEAP_MEMORY_OVERLOAD` (`CRITICAL`) và `STORAGE_FLASH_OVERLOAD` (`WARNING`).
- Các sự kiện được lưu vào `gateway/events.db` và đẩy lên CoreIOT (áp dụng cooldown theo `event_cooldown_seconds` trong `gateway/config.json`).

### F. Demo T14 (Cập nhật Firmware OTA qua WiFi)
1. Rút dây cáp USB khỏi PC, cấp nguồn cho ESP32-S3 bằng pin sạc dự phòng (đảm bảo vẫn kết nối cùng mạng WiFi với Gateway PC và `ESP32_IP` trỏ đúng IP của ESP32).
2. Trên giao diện Gateway (`http://localhost:5000`), trong thẻ **Cập nhật Firmware OTA từ xa (T14)**, để trống ô URL (để tự lấy bản mới nhất trong `gateway/firmware_bin/`) và bấm nút **"Nạp Firmware Mới"**.
3. ESP32 nhận lệnh qua `POST http://<ESP32_IP>/api/ota` $\rightarrow$ tải file `.bin` từ Gateway (`http://<PC_IP>:5000/firmware/<filename>`) $\rightarrow$ nạp vào phân vùng OTA còn lại $\rightarrow$ tự khởi động lại.
4. Sau khi khởi động lại:
   - Web Server local trên ESP32 và Gateway hiển thị phiên bản mới (ví dụ `FW: 1.1.15`).
   - Script `ble_scanner.py` thấy `Self-ID` đổi thành chuỗi mới (ví dụ `OTA VERIFIED V1.1.15`).

#### Notification OTA gửi lên CoreIOT

Gateway gửi một MQTT telemetry riêng khi OTA bắt đầu, thất bại hoặc thành công:

| Key | Giá trị |
| --- | --- |
| `ota_event` | `OTA_UPDATE_STARTED`, `OTA_UPDATE_FAILED` hoặc `OTA_UPDATE_SUCCESS` |
| `ota_notification` | Nội dung thông báo |
| `ota_severity` | `INFO` hoặc `CRITICAL` |
| `ota_event_time` | Thời điểm phát sự kiện (Unix milliseconds) |
| `version`, `ota_msg`, `ota_pct` | Phiên bản và trạng thái OTA hiện tại |

Để hiển thị thành **Alarm** trong CoreIOT, cấu hình Rule Chain xử lý telemetry theo `ota_event` và tạo alarm tương ứng (ví dụ `OTA_UPDATE_FAILED` với mức `CRITICAL`). Gateway chỉ phát sự kiện; việc tạo/hiển thị alarm do Rule Chain và cấu hình thông báo của CoreIOT quyết định. Trạng thái phần trăm vẫn được gửi trong telemetry thường.
