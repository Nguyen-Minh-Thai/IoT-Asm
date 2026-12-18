// web_server.cpp - Giao dien Web local nhung thang tren ESP32 (T7)
#include "web_server.h"
#include "config.h"
#include "wifi_manager.h"
#include "ota_handler.h"
#include "gps_source.h"
#include <WebServer.h>

static WebServer server(WEB_SERVER_PORT);
static UTM_data current_gps;
static bool has_gps_data = false;

static const char HTML_INDEX[] PROGMEM = R"rawliteral(
<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>ESP32 Remote ID & GPS Tracker</title>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 0; padding: 20px; background: #0f172a; color: #f8fafc; }
    .card { background: #1e293b; border-radius: 12px; padding: 20px; max-width: 600px; margin: auto; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.3); }
    h1 { font-size: 20px; margin-top: 0; color: #38bdf8; border-bottom: 1px solid #334155; padding-bottom: 10px; }
    .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 15px; }
    .stat { background: #0f172a; padding: 12px; border-radius: 8px; border-left: 4px solid #38bdf8; }
    .stat-label { font-size: 12px; color: #94a3b8; text-transform: uppercase; }
    .stat-val { font-size: 18px; font-weight: bold; margin-top: 4px; }
    .ota-box { margin-top: 20px; padding: 15px; background: #334155; border-radius: 8px; }
    input[type=text] { width: calc(100% - 20px); padding: 8px 10px; border-radius: 6px; border: 1px solid #475569; background: #0f172a; color: #fff; margin-bottom: 10px; }
    button { background: #0284c7; color: white; border: none; padding: 10px 16px; border-radius: 6px; cursor: pointer; font-weight: bold; width: 100%; }
    button:hover { background: #0369a1; }
    .tag { display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 12px; font-weight: bold; background: #10b981; color: #fff; }
    .progress-bar-bg { width: 100%; background: #0f172a; height: 12px; border-radius: 6px; overflow: hidden; margin-top: 10px; display: none; }
    .progress-bar-fill { width: 0%; height: 100%; background: #38bdf8; transition: width 0.3s; }
  </style>
</head>
<body>
  <div class="card">
    <h1>🛰️ ESP32-S3 Remote ID & GPS <span class="tag">FW: %FW_VER%</span></h1>
    <div class="grid">
      <div class="stat"><div class="stat-label">Vĩ độ (Latitude)</div><div class="stat-val" id="lat">--</div></div>
      <div class="stat"><div class="stat-label">Kinh độ (Longitude)</div><div class="stat-val" id="lon">--</div></div>
      <div class="stat"><div class="stat-label">Độ cao (MSL / AGL)</div><div class="stat-val" id="alt">-- m</div></div>
      <div class="stat"><div class="stat-label">Số vệ tinh</div><div class="stat-val" id="sats">--</div></div>
      <div class="stat"><div class="stat-label">Vận tốc</div><div class="stat-val" id="spd">-- kn</div></div>
      <div class="stat"><div class="stat-label">Trạng thái BLE</div><div class="stat-val" style="color:#10b981;">Phát ASTM F3411</div></div>
    </div>

    <div class="ota-box">
      <div style="font-weight:bold; margin-bottom:8px; color:#f59e0b;">⚡ Cập nhật Firmware OTA từ xa (T14)</div>
      <input type="text" id="fw_url" placeholder="Nhập URL firmware .bin (để trống sẽ nạp bản mới nhất từ Gateway)">
      <button onclick="triggerOTA()">Nạp Firmware Mới</button>
      <div class="progress-bar-bg" id="pb_bg"><div class="progress-bar-fill" id="pb_fill"></div></div>
      <div id="ota_status" style="margin-top:8px; font-size:13px; color:#38bdf8; font-weight:bold;">Sẵn sàng</div>
    </div>
  </div>

  <script>
    function updateData() {
      fetch('/api/status')
        .then(res => res.json())
        .then(d => {
          document.getElementById('lat').innerText = d.latitude.toFixed(6);
          document.getElementById('lon').innerText = d.longitude.toFixed(6);
          document.getElementById('alt').innerText = d.altitude_msl.toFixed(1) + ' m / ' + d.altitude_agl.toFixed(1) + ' m';
          document.getElementById('sats').innerText = d.satellites;
          document.getElementById('spd').innerText = d.speed_kn;
          
          if (d.ota_msg && d.ota_msg !== 'IDLE' && d.ota_msg.indexOf('READY') === -1) {
            document.getElementById('ota_status').innerText = 'Tiến trình: ' + d.ota_msg;
            document.getElementById('pb_bg').style.display = 'block';
            document.getElementById('pb_fill').style.width = d.ota_pct + '%';
          }
        })
        .catch(err => console.log(err));
    }
    setInterval(updateData, 1000);

    function triggerOTA() {
      const url = document.getElementById('fw_url').value.trim();
      document.getElementById('ota_status').innerText = 'Đang gửi yêu cầu...';
      document.getElementById('pb_bg').style.display = 'block';
      document.getElementById('pb_fill').style.width = '5%';
      
      fetch('/api/ota?url=' + encodeURIComponent(url), { method: 'POST' })
        .then(res => res.text().then(txt => {
          if (!res.ok) throw new Error(txt);
          return txt;
        }))
        .then(txt => {
          document.getElementById('ota_status').innerText = txt;
        })
        .catch(err => {
          document.getElementById('ota_status').innerText = '❌ ' + err.message;
        });
    }
  </script>
</body>
</html>
)rawliteral";

static void handle_root() {
  String html = HTML_INDEX;
  html.replace("%FW_VER%", FW_VERSION);
  server.send(200, "text/html", html);
}

static void handle_api_status() {
  char buf[450];
  snprintf(buf, sizeof(buf),
           "{\"latitude\":%.6f,\"longitude\":%.6f,\"altitude_msl\":%.1f,\"altitude_agl\":%.1f,\"satellites\":%d,\"speed_kn\":%d,\"heading\":%d,\"base_latitude\":%.6f,\"base_longitude\":%.6f,\"base_alt_m\":%.1f,\"base_valid\":%s,\"fix\":%s,\"version\":\"%s\",\"uav_id\":\"%s\",\"self_id\":\"%s\",\"operator_id\":\"%s\",\"ota_msg\":\"%s\",\"ota_pct\":%d}",
           current_gps.latitude_d, current_gps.longitude_d, current_gps.alt_msl_m, current_gps.alt_agl_m,
           current_gps.satellites, current_gps.speed_kn, current_gps.heading,
           current_gps.base_latitude, current_gps.base_longitude, current_gps.base_alt_m,
           (current_gps.base_valid ? "true" : "false"),
           (current_gps.satellites >= 4 ? "true" : "false"), FW_VERSION,
           UAV_ID, SELF_ID_TEXT, OPERATOR_ID,
           ota_get_status_message(), ota_get_progress());
  server.send(200, "application/json", buf);
}

static void handle_api_ota() {
  String url = server.hasArg("url") ? server.arg("url") : "";
  url.trim();
  if (url.length() == 0) {
    url = "http://" MQTT_SERVER ":5000/firmware/latest";
  }
  if (!ota_start_update_from_url(url.c_str())) {
    server.send(503, "text/plain", "Khong the bat dau OTA. Kiem tra WiFi hoac trang thai OTA.");
    return;
  }
  server.send(202, "text/plain", "Da nhan lenh OTA. Dang tai firmware tu Gateway...");
}

static void handle_api_home() {
  if (!gps_set_home_to_current()) {
    server.send(
      409,
      "application/json",
      "{\"status\":\"error\",\"message\":\"GPS fix chua hop le (can it nhat 7 ve tinh).\"}"
    );
    return;
  }

  double base_latitude;
  double base_longitude;
  float base_alt_m;
  if (!gps_home(&base_latitude, &base_longitude, &base_alt_m)) {
    server.send(500, "application/json", "{\"status\":\"error\",\"message\":\"Khong doc duoc Home moi.\"}");
    return;
  }

  current_gps.base_latitude = base_latitude;
  current_gps.base_longitude = base_longitude;
  current_gps.base_alt_m = base_alt_m;
  current_gps.base_valid = 1;

  char buf[160];
  snprintf(buf, sizeof(buf),
           "{\"status\":\"ok\",\"base_latitude\":%.7f,\"base_longitude\":%.7f,\"base_alt_m\":%.1f,\"base_valid\":true}",
           base_latitude, base_longitude, base_alt_m);
  server.send(200, "application/json", buf);
}

void web_server_begin(void) {
  server.on("/", HTTP_GET, handle_root);
  server.on("/api/status", HTTP_GET, handle_api_status);
  server.on("/api/ota", HTTP_POST, handle_api_ota);
  server.on("/api/home", HTTP_POST, handle_api_home);
  server.begin();
  Serial.println("# [WEB] Local Web Server da khoi chay tren port 80!");
}

void web_server_service(void) {
  server.handleClient();
}

void web_server_update_gps(const UTM_data *d) {
  if (d) {
    current_gps = *d;
    has_gps_data = true;
  }
}
