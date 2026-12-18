# HƯỚNG DẪN THỰC THI & DEMO TOÀN DIỆN (T3, T7, T8, T10, T11, T13, T14, N06)

Tài liệu này hướng dẫn cách vận hành toàn bộ hệ sinh thái mã nguồn vừa được xây dựng để đạt điểm số tối đa (10/10).

---

## 1. Cấu trúc mã nguồn vừa được tạo

```
firmware v1.1/
├── rid_tx/                     # FIRMWARE ESP32-S3 (Arduino)
│   ├── config.h                # Cấu hình WiFi, Version (1.0.0), MQTT
│   ├── partitions.csv          # Bảng phân vùng bộ nhớ hỗ trợ OTA (ota_0, ota_1)
│   ├── wifi_manager.h/.cpp     # Kết nối WiFi STA non-blocking
│   ├── ota_handler.h/.cpp      # Tự động stream & flash binary qua HTTP (T14)
│   ├── web_server.h/.cpp       # Web Server local nhúng trên chip (T7)
│   └── rid_tx.ino              # Vòng lặp chính điều phối tất cả
│
└── gateway/                    # IOT GATEWAY TRÊN PC (Python)
    ├── gateway_server.py       # Flask server trung tâm: Live Map + OTA Trigger + DB
    ├── event_engine.py         # Phát hiện (Detect) Geofence, Fix & Ghi nhận SQLite (N06)
    ├── coreiot_client.py       # Đẩy Telemetry MQTT lên Server CoreIOT (T8)
    ├── serial_reader.py        # Đọc dữ liệu GPS trực tiếp qua cổng COM
    ├── ble_scanner.py          # Quét và giải mã gói Remote ID UUID 0xFFFA (T3)
    ├── templates/index.html    # Dashboard giám sát giao diện Leaflet.js (T10 & N06)
    └── firmware_bin/           # Thư mục chứa file binary firmware_v1.1.0.bin
```

---

## 2. Hướng dẫn nạp Firmware cho ESP32-S3

### Bước 1: Cài đặt thư viện trên máy tính
Mở terminal trên PC (hoặc VS Code / PowerShell) chạy lệnh:
```bash
pip install flask bleak pyserial paho-mqtt requests
```

### Bước 2: Nạp Firmware v1.0.0 ban đầu
1. Mở thư mục `rid_tx/` bằng Arduino IDE.
2. Mở file [`rid_tx/config.h`](file:///C:/Users/Acer/Downloads/firmware%20v1.1/rid_tx/config.h), sửa lại:
   - `WIFI_SSID`: Tên WiFi hoặc Hotspot phát từ điện thoại của bạn.
   - `WIFI_PASSWORD`: Mật khẩu WiFi.
3. Trong menu **Tools** của Arduino IDE:
   - Board: `ESP32S3 Dev Module`
   - Partition Scheme: Chọn `Custom` (hoặc để mặc định, Arduino IDE sẽ tự nhận file [`partitions.csv`](file:///C:/Users/Acer/Downloads/firmware%20v1.1/rid_tx/partitions.csv) đặt cùng thư mục).
4. Bấm **Upload** qua cáp USB.
5. Mở Serial Monitor (115200 baud) để lấy địa chỉ IP của ESP32 (ví dụ: `192.168.1.50`).

### Bước 3: Tạo sẵn file Firmware v1.1.0 (dùng cho bài test OTA)
1. Trong file [`rid_tx/config.h`](file:///C:/Users/Acer/Downloads/firmware%20v1.1/rid_tx/config.h), đổi:
   ```c
   #define FW_VERSION       "1.1.0"
   #define SELF_ID_TEXT     "OTA VERIFIED V1.1"
   ```
2. Trên menu Arduino IDE: Chọn **Sketch** $\rightarrow$ Bấm **Export Compiled Binary** (`Ctrl + Alt + S`).
3. Arduino IDE sẽ tạo ra file `.bin`. Bạn copy file này vào thư mục:
   `gateway/firmware_bin/firmware_v1.1.0.bin`

---

## 3. Kịch bản chạy & Demo từng mục

### A. Demo T7 (Webserver trên thiết bị)
- Đảm bảo điện thoại hoặc PC cùng bắt mạng WiFi với ESP32.
- Mở trình duyệt web gõ địa chỉ IP của ESP32: `http://192.168.1.x`
- Màn hình hiển thị giao diện Web local màu tối hiện đại với tọa độ GPS, số vệ tinh cập nhật mỗi giây và trạng thái `FW: 1.0.0`.

### B. Demo T3 (Nhận dữ liệu BLE với thiết bị khác)
- Chạy script scanner trên PC:
  ```bash
  cd "C:\Users\Acer\Downloads\firmware v1.1\gateway"
  python ble_scanner.py
  ```
- Script sẽ scan thấy ESP32 phát dịch vụ UUID `0xFFFA` và in ra thông tin Basic ID, Self-ID: `LAB SIMULATION`.

### C. Demo T8, T10 & N06 (Gateway Local, Giao diện & Tính năng Nhận diện / Lưu vết Sự kiện)
- Chạy Gateway:
  ```bash
  cd "C:\Users\Acer\Downloads\firmware v1.1\gateway"
  python gateway_server.py
  ```
- Mở trình duyệt PC vào: `http://localhost:5000`
  - **T10:** Xem bản đồ Leaflet.js real-time, marker di chuyển và vẽ vệt đường đi (polyline).
  - **N06:**
    1. Khi GPS có fix, hệ thống tự đặt vòng tròn Geofence 150m màu vàng.
    2. Cột bên trái tự động hiển thị Event: `[INFO] HOME_SET`, `[INFO] GPS_FIX_ACQUIRED`.
    3. Thử che anten GPS $\rightarrow$ Lập tức phát hiện `[CRITICAL] GPS_FIX_LOST` và lưu ngay vào `events.db`.
    4. Di chuyển ra khỏi vòng 150m $\rightarrow$ Tự động cảnh báo `[WARNING] GEOFENCE_BREACH`.

### D. Demo T14 (Cập nhật Firmware OTA không cần Drone)
1. Rút dây cáp USB của ESP32 ra, cắm vào pin sạc dự phòng để chứng minh thiết bị đang hoạt động độc lập không nối dây.
2. Trên giao diện Gateway (`http://localhost:5000`), bấm nút:
   👉 **"Kích hoạt OTA Firmware v1.1.0"**
3. ESP32 nhận lệnh qua WiFi $\rightarrow$ kéo file `.bin` từ máy tính $\rightarrow$ nạp vào phân vùng `ota_1` $\rightarrow$ tự khởi động lại.
4. Sau khi khởi động:
   - Web Server local và Gateway đều nhảy version thành: **`FW: 1.1.0`**.
   - App quét BLE thấy tên đổi thành: **`OTA VERIFIED V1.1`**.

#### Gửi notification OTA lên CoreIOT

Gateway gửi một MQTT telemetry riêng khi OTA bắt đầu, thất bại hoặc thành công:

| Key | Giá trị |
| --- | --- |
| `ota_event` | `OTA_UPDATE_STARTED`, `OTA_UPDATE_FAILED` hoặc `OTA_UPDATE_SUCCESS` |
| `ota_notification` | Nội dung thông báo |
| `ota_severity` | `INFO` hoặc `CRITICAL` |
| `ota_event_time` | Thời điểm phát sự kiện (Unix milliseconds) |
| `version`, `ota_msg`, `ota_pct` | Phiên bản và trạng thái OTA hiện tại |

Để hiển thị thành **Alarm** trong CoreIOT, cấu hình Rule Chain xử lý telemetry theo `ota_event` và tạo alarm tương ứng (ví dụ `OTA_UPDATE_FAILED` với mức `CRITICAL`). Gateway chỉ phát sự kiện; việc tạo/hiển thị alarm do Rule Chain và cấu hình thông báo của CoreIOT quyết định. Trạng thái phần trăm vẫn được gửi trong telemetry thường.
