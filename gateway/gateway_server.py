"""
gateway_server.py - Hub trung tam dieu phoi Gateway tren PC
Ket noi tat ca: Serial + BLE + Event Engine (N06) + CoreIOT (T8) + Web UI (T10) + HTTP Server cho OTA (T14).
"""
from flask import Flask, render_template, jsonify, request, send_from_directory
import asyncio
import threading
import time
import os
import re
import math
import requests
from ble_scanner import scan_remote_id_devices
from event_engine import DATA_RATE_THRESHOLD_PER_SECOND, EventEngine
from serial_reader import SerialTelemetryReader
from coreiot_client import CoreIOTClient

COREIOT_HOST = os.environ.get("COREIOT_HOST", "app.coreiot.io")
COREIOT_PORT = int(os.environ.get("COREIOT_PORT", "1883"))
COREIOT_CONNECT_TIMEOUT_SECONDS = 10
COREIOT_TOKEN = os.environ.get("COREIOT_TOKEN", "keluea4umrygsk43otm8").strip()
ESP32_IP = os.environ.get("ESP32_IP", "10.167.199.217").strip()
SERIAL_PORT = os.environ.get("SERIAL_PORT", "COM7").strip()
coreiot = CoreIOTClient(
    host=COREIOT_HOST,
    port=COREIOT_PORT,
    token=COREIOT_TOKEN,
)

def _event_notification_handler(payload: dict) -> bool:
    """Publish one queued event; EventEngine retains failed messages for retry."""
    delivered = coreiot.publish_telemetry(payload)
    if not delivered:
        print(
            f"[COREIOT] Chưa xác nhận notification "
            f"#{payload.get('notification_id', '?')}."
        )
    return delivered

app = Flask(__name__)

# Khoi tao Event Engine (N06)
engine = EventEngine(
    geofence_radius_m=150.0,
    on_notification=_event_notification_handler,
)

# Du lieu realtime hien tai
telemetry_lock = threading.RLock()
latest_telemetry = {
    # Khung 0: Connection
    "conn_type": "BT 4 Legacy (ASTM F3411)",
    "rssi": -68,
    "mac": "68:B6:B3:3C:D0:A2",
    "first_seen": None,
    "last_seen": None,
    "msg_count": 0,
    
    # Khung 1: Aircraft
    "uav_id": "LAB-ESP32-0001",
    "self_id": "MY DRONE V1.2",
    "ua_type": "Helicopter or Multirotor",
    "version": None,

    # Khung 2: Location (Real-time)
    "latitude": 10.7725,
    "longitude": 106.6578,
    "altitude_msl": 15.0,
    "altitude_agl": None,
    "altitude_geod": 15.0, # Altitude Geodetic (WGS84)
    "time_accuracy": "0.1 s", # ASTM F3411 Time Accuracy
    "satellites": 0,
    "speed_kn": 0.0,
    "heading": 0, # So do so voi phuong bac (0 - 359 do)
    "distance_from_me": 0.0, # Khoang cach tu drone toi Operator (m)

    # Khung 3: Home location, sourced only from ESP32 base GPS
    "operator_id": None,
    "operator_lat": None,
    "operator_lon": None,
    "operator_alt_geo": None
}

# ---------------------------------------------------------------------------
# BLE handling - feed decoded Remote ID packets into the telemetry stream.
# ---------------------------------------------------------------------------
def _ble_callback(data):
    parsed = data.get("parsed", {})
    telemetry = {
        "conn_type": "BT 4 Legacy (ASTM F3411)",
        "rssi": data.get("rssi"),
        "mac": data.get("mac"),
        "source": "ble",
    }

    if parsed.get("msg_type") == "Basic ID":
        ua_types = {
            1: "Aeroplane",
            2: "Helicopter or Multirotor",
            3: "Gyroplane",
            4: "Hybrid Lift",
            5: "Ornithopter",
            6: "Glider",
            7: "Kite",
            8: "Free Balloon",
            9: "Captive Balloon",
            10: "Airship",
            11: "Free Fall/Parachute",
            12: "Rocket",
            13: "Tethered Powered Aircraft",
            14: "Ground Obstacle",
            15: "Other",
        }
        telemetry.update({
            "uav_id": parsed.get("uav_id"),
            "ua_type": ua_types.get(parsed.get("ua_type"), "Unknown"),
        })
    elif parsed.get("msg_type") == "Self-ID":
        telemetry["self_id"] = parsed.get("text")
    elif parsed.get("msg_type") == "Operator ID":
        telemetry["operator_id"] = parsed.get("operator_id")
    elif parsed.get("msg_type") == "System":
        pass
    elif parsed.get("msg_type") == "Location":
        if not parsed.get("latitude") and not parsed.get("longitude"):
            return
        with telemetry_lock:
            satellites = latest_telemetry.get("satellites", 0)
            current_speed = latest_telemetry.get("speed_kn", 0.0)
            current_heading = latest_telemetry.get("heading", 0)
        telemetry.update({
            "latitude": parsed["latitude"],
            "longitude": parsed["longitude"],
            "altitude_msl": parsed.get("altitude_geod"),
            "altitude_geod": parsed.get("altitude_geod"),
            "altitude_agl": parsed.get("altitude_agl"),
            "speed_kn": parsed.get("speed_kn") if parsed.get("speed_kn") is not None else current_speed,
            "heading": parsed.get("heading") if parsed.get("heading") is not None else current_heading,
            "satellites": satellites,
        })
        on_telemetry_received(telemetry)
        return
    else:
        return

    now_str = time.strftime("%H:%M:%S")
    with telemetry_lock:
        latest_telemetry.update(telemetry)
        latest_telemetry["first_seen"] = latest_telemetry.get("first_seen") or now_str
        latest_telemetry["last_seen"] = now_str
        latest_telemetry["msg_count"] = latest_telemetry.get("msg_count", 0) + 1


def on_telemetry_received(data, *, process_event_engine=True):
    now_str = time.strftime("%H:%M:%S")
    with telemetry_lock:
        latest_telemetry["first_seen"] = latest_telemetry.get("first_seen") or now_str
        latest_telemetry["last_seen"] = now_str
        latest_telemetry["msg_count"] = latest_telemetry.get("msg_count", 0) + 1
        latest_telemetry.update(data)

        drone_lat = latest_telemetry.get("latitude", 10.7725)
        drone_lon = latest_telemetry.get("longitude", 106.6578)
        op_lat = latest_telemetry.get("operator_lat", 10.7725)
        op_lon = latest_telemetry.get("operator_lon", 106.6578)

    dist = (
        engine.calculate_distance(drone_lat, drone_lon, op_lat, op_lon)
        if hasattr(engine, "calculate_distance") and op_lat is not None and op_lon is not None
        else None
    )
    if dist is None:
        import math
        if op_lat is None or op_lon is None:
            dist = 0.0
        else:
            R = 6371000.0
            phi1 = math.radians(op_lat)
            phi2 = math.radians(drone_lat)
            dphi = math.radians(drone_lat - op_lat)
            dlam = math.radians(drone_lon - op_lon)
            a = math.sin(dphi/2.0)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlam/2.0)**2
            dist = R * 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    with telemetry_lock:
        latest_telemetry["distance_from_me"] = round(dist, 1)
        telemetry_snapshot = dict(latest_telemetry)

    # 1. Day vao Event Engine xu ly Detect va Ghi nhan (N06)
    if process_event_engine:
        engine.process_telemetry(telemetry_snapshot)
    engine.process_ota_telemetry(data)
    
    # 2. Day len Server CoreIOT (T8) - Ban ca 2 kieu dat ten lat/lng va latitude/longitude de Map luon nhan
    coreiot_payload = dict(telemetry_snapshot)
    if "latitude" in coreiot_payload:
        coreiot_payload["lat"] = coreiot_payload["latitude"]
    if "longitude" in coreiot_payload:
        coreiot_payload["lng"] = coreiot_payload["longitude"]
    coreiot.publish_telemetry(coreiot_payload)

def wifi_telemetry_poller():
    """Tự động kéo dữ liệu GPS qua WiFi từ ESP32 mỗi giây để không phụ thuộc vào dây cáp USB!"""
    while True:
        try:
            res = requests.get(f"http://{ESP32_IP}/api/status", timeout=2)
            if res.status_code == 200:
                d = res.json()
                data = {
                    "version": d.get("version") or latest_telemetry.get("version"),
                    "satellites": d.get("satellites", 0),
                    "speed_kn": d.get("speed_kn", 0),
                    "heading": d.get("heading") if d.get("heading") is not None else latest_telemetry.get("heading", 0),
                    "altitude_msl": d.get("altitude_msl", 0.0),
                    "altitude_agl": d.get("altitude_agl", 0.0),
                    "altitude_geod": d.get("altitude_geod") or d.get("altitude_msl", 0.0),
                    "time_accuracy": d.get("time_accuracy") or "0.1 s",
                    "uav_id": d.get("uav_id") or latest_telemetry.get("uav_id"),
                    "self_id": d.get("self_id") or latest_telemetry.get("self_id"),
                    "operator_id": d.get("operator_id") or latest_telemetry.get("operator_id"),
                    "ota_msg": d.get("ota_msg", "READY"),
                    "ota_pct": d.get("ota_pct", 0),
                    "source": "wifi"
                }
                
                # Cap nhat toa do drone neu co fix
                if d.get("latitude", 0) != 0 and d.get("longitude", 0) != 0:
                    data["latitude"] = d.get("latitude")
                    data["longitude"] = d.get("longitude")
                    
                # Cap nhat toa do operator / home neu ESP32 da chot home
                if d.get("base_valid") and d.get("base_latitude", 0) != 0:
                    data["operator_lat"] = d.get("base_latitude")
                    data["operator_lon"] = d.get("base_longitude")
                    data["operator_alt_geo"] = d.get("base_alt_m", 15.0)

                on_telemetry_received(data)
            else:
                print(f"[WIFI-POLLER] ESP32 trả HTTP {res.status_code} tại /api/status")
        except requests.RequestException as exc:
            print(f"[WIFI-POLLER] Khong doc duoc telemetry ESP32: {exc}")
        except (TypeError, ValueError, KeyError) as exc:
            print(f"[WIFI-POLLER] Du lieu telemetry khong hop le: {exc}")
        time.sleep(1.0)

# Khoi dong Serial Reader
serial_reader = SerialTelemetryReader(
    port=SERIAL_PORT,
    baud=115200,
    callback=on_telemetry_received,
)


def _start_ble_thread():
    def _run():
        asyncio.run(scan_remote_id_devices(callback=_ble_callback))

    threading.Thread(target=_run, daemon=True).start()


def start_background_services():
    if not COREIOT_TOKEN:
        raise RuntimeError(
            "Chua cau hinh COREIOT_TOKEN. Hay dat access token cua device "
            "CoreIoT trong bien moi truong nay."
        )
    if not coreiot.connect():
        raise RuntimeError("Khong khoi tao duoc ket noi MQTT toi CoreIoT.")
    if not coreiot.wait_until_connected(COREIOT_CONNECT_TIMEOUT_SECONDS):
        print(
            "[COREIOT] Chưa kết nối sau "
            f"{COREIOT_CONNECT_TIMEOUT_SECONDS}s; gateway vẫn khởi động, "
            "nhưng telemetry sẽ chưa được gửi."
        )
    receiver_mode = os.environ.get("BLE_MODE", "AUTO").strip().upper()
    if receiver_mode not in {"AUTO", "BLE"}:
        raise ValueError("BLE_MODE must be set to AUTO or BLE")
    threading.Thread(target=notification_dispatcher, daemon=True).start()
    print(
        f"[GATEWAY] mode={receiver_mode}, ESP32_IP={ESP32_IP}, "
        f"SERIAL_PORT={SERIAL_PORT}, CoreIOT={COREIOT_HOST}:{COREIOT_PORT}"
    )
    if receiver_mode == "AUTO":
        threading.Thread(target=wifi_telemetry_poller, daemon=True).start()
        if not serial_reader.start():
            print("[GATEWAY] Serial không hoạt động; tiếp tục dùng Wi-Fi/BLE.")
    _start_ble_thread()

def notification_dispatcher():
    while True:
        engine.dispatch_pending_notifications()
        time.sleep(1.0)

# --- WEB ROUTES (T10 & N06) ---
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/live_status")
def api_live_status():
    with telemetry_lock:
        return jsonify(dict(latest_telemetry))

@app.route("/api/health")
def api_health():
    receiver_mode = os.environ.get("BLE_MODE", "AUTO").strip().upper()
    return jsonify({
        "status": "ok" if coreiot.connected else "degraded",
        "receiver_mode": receiver_mode,
        "coreiot_connected": coreiot.connected,
        "coreiot_token_configured": bool(COREIOT_TOKEN),
        "serial_enabled": receiver_mode == "AUTO",
        "serial_port": SERIAL_PORT,
        "serial_running": serial_reader.running,
        "esp32_ip": ESP32_IP,
        "last_seen": latest_telemetry.get("last_seen"),
        "telemetry_source": latest_telemetry.get("source"),
    })

@app.route("/api/push_telemetry", methods=["POST"])
def api_push_telemetry():
    """Nhan du lieu GPS truc tiep tu ESP32 gui qua WiFi (khi ESP32 chay khong day bang sac du phong)"""
    data = request.get_json() or {}
    if data:
        on_telemetry_received(data)
    return jsonify({"status": "ok"})

@app.route("/api/events")
def api_events():
    return jsonify(engine.get_recent_events(limit=30))

@app.route("/api/clear_events", methods=["POST"])
def api_clear_events():
    """Xoa sach lich su su kien de reset man hinh test demo"""
    import sqlite3
    from event_engine import DB_PATH
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("DELETE FROM events")
        conn.commit()
        conn.close()
        return jsonify({"status": "ok", "message": "Da xoa sach bang events"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)})

@app.route("/api/tracks")
def api_tracks():
    return jsonify(engine.get_track_history(limit=500))

@app.route("/api/mock_move", methods=["POST"])
def api_mock_move():
    """Mockup di chuyen GPS de demo truc quan Geofence & Map (khi dang o trong nha chua bat duoc ve tinh)"""
    body = request.get_json() or {}
    offset = body.get("offset", 0.0003)
    mock_data = {
        "latitude": 10.7725 + offset,
        "longitude": 106.6578 + offset,
        "altitude_msl": 15.0 + (offset * 100),
        "altitude_agl": (offset * 100),
        "satellites": 9,
        "speed_kn": 12.5,
        "heading": int((offset * 100000) % 360),
        "version": latest_telemetry.get("version", "1.1.0"),
        "rssi": -65
    }
    on_telemetry_received(mock_data)
    return jsonify({"status": "ok", "telemetry": mock_data})

# --- DEMO T13: KICH HOAT CANH BAO QUA TAI DU LIEU ---
@app.route("/api/test_t13_rate_overload", methods=["POST"])
def api_test_t13_rate_overload():
    """Góc độ 1: Bắn dồn dập 15 gói tin trong 1 giây để kích hoạt cảnh báo Rate Overload (Flood Data)"""
    for i in range(12):
        burst_data = {
            "latitude": latest_telemetry.get("latitude", 10.7725),
            "longitude": latest_telemetry.get("longitude", 106.6578),
            "altitude_msl": latest_telemetry.get("altitude_msl", 15.0),
            "satellites": latest_telemetry.get("satellites", 6),
            "rate_test": True,
            "data_overload": True,
            "flood_index": i + 1
        }
        on_telemetry_received(burst_data, process_event_engine=False)
        time.sleep(0.04)
    lat = latest_telemetry.get("latitude", 10.7725)
    lon = latest_telemetry.get("longitude", 106.6578)
    description = (
        "CANH BAO T13: Qua tai tan so du lieu! "
        f"Toc do kiem thu: 12 goi/s "
        f"(Nguong: {DATA_RATE_THRESHOLD_PER_SECOND} goi/s)"
    )
    engine.record_event(
        "DATA_RATE_OVERLOAD",
        "CRITICAL",
        description,
        lat,
        lon,
        {"rate": 12},
    )
    engine.dispatch_pending_notifications()
    return jsonify({
        "status": "ok",
        "message": "Đã kích hoạt cảnh báo T13 quá tải tần số.",
        "notifications": [{
            "event_type": "DATA_RATE_OVERLOAD",
            "severity": "CRITICAL",
            "description": description,
            "delivery_status": engine.get_notification_status("DATA_RATE_OVERLOAD"),
        }],
    })

@app.route("/api/test_t13_memory_overload", methods=["POST"])
def api_test_t13_memory_overload():
    """Góc độ 2: Gửi thông số bộ nhớ tràn (Heap < 20KB, Flash < 10KB) để kích hoạt Memory/Buffer Overload"""
    lat = latest_telemetry.get("latitude", 10.7725)
    lon = latest_telemetry.get("longitude", 106.6578)
    test_events = [
        {
            "event_type": "HEAP_MEMORY_OVERLOAD",
            "severity": "CRITICAL",
            "description": "CANH BAO T13: Tran bo nho RAM Heap! Chi con 14200 bytes",
            "extra": {"heap": 14200},
        },
        {
            "event_type": "STORAGE_FLASH_OVERLOAD",
            "severity": "WARNING",
            "description": "CANH BAO T13: Bo nho Flash luu log sap day! Con lai 8192 bytes",
            "extra": {"flash_free": 8192},
        },
    ]
    for event in test_events:
        engine.record_event(
            event["event_type"],
            event["severity"],
            event["description"],
            lat,
            lon,
            event["extra"],
        )
    engine.dispatch_pending_notifications()
    return jsonify({
        "status": "ok",
        "message": "Đã kích hoạt cảnh báo T13 tràn bộ nhớ.",
        "notifications": [
            {
                "event_type": event["event_type"],
                "severity": event["severity"],
                "description": event["description"],
                "delivery_status": engine.get_notification_status(event["event_type"]),
            }
            for event in test_events
        ],
    })

# --- OTA FIRMWARE SERVER (T14) ---
FIRMWARE_DIR = os.path.join(os.path.dirname(__file__), "firmware_bin")

def latest_firmware_filename():
    if not os.path.isdir(FIRMWARE_DIR):
        return None

    versions = []
    for filename in os.listdir(FIRMWARE_DIR):
        match = re.fullmatch(
            r"firmware_v(\d+)\.(\d+)\.(\d+)\.bin",
            filename,
        )
        if match:
            versions.append((tuple(map(int, match.groups())), filename))
    return max(versions, default=(None, None))[1]


def _trigger_ota(custom_url=""):
    if not isinstance(custom_url, str):
        return {
            "status": "error",
            "message": "URL firmware phai la chuoi.",
        }, 400
    custom_url = custom_url.strip()

    if custom_url:
        fw_url = custom_url
    else:
        import socket

        # Chon IP PC tren cung interface LAN dung de ket noi toi ESP32.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            try:
                sock.connect((ESP32_IP, 80))
                local_pc_ip = sock.getsockname()[0]
            except OSError as exc:
                return {
                    "status": "error",
                    "message": f"Khong xac dinh duoc IP LAN cua Gateway toi ESP32 {ESP32_IP}: {exc}",
                }, 503

        fw_filename = latest_firmware_filename()
        if fw_filename is None:
            return {
                "status": "error",
                "message": "Khong tim thay firmware .bin trong Gateway",
            }, 404

        fw_url = f"http://{local_pc_ip}:5000/firmware/{fw_filename}"

    print(f"[OTA] Phat lenh OTA toi ESP32 voi URL: {fw_url}")
    try:
        res = requests.post(
            f"http://{ESP32_IP}/api/ota",
            params={"url": fw_url},
            timeout=5,
        )
        res.raise_for_status()
        return {
            "status": "ok",
            "message": f"Da nhan lenh OTA. Thiet bi dang tai binary ({res.text})",
            "url": fw_url,
        }, 200
    except requests.RequestException as exc:
        return {
            "status": "error",
            "message": f"Khong gui duoc lenh OTA toi ESP32 {ESP32_IP}: {exc}",
            "url": fw_url,
        }, 502


def _update_home_from_esp32():
    try:
        res = requests.post(f"http://{ESP32_IP}/api/home", timeout=5)
        res.raise_for_status()
        payload = res.json()
    except requests.RequestException as exc:
        return {
            "status": "error",
            "message": f"Khong cap nhat duoc Home tu ESP32 {ESP32_IP}: {exc}",
        }, 502
    except ValueError as exc:
        return {
            "status": "error",
            "message": f"ESP32 tra ve JSON Home khong hop le: {exc}",
        }, 502

    if not isinstance(payload, dict) or payload.get("status") != "ok":
        return {
            "status": "error",
            "message": "ESP32 khong xac nhan cap nhat Home thanh cong.",
        }, 502

    coordinates = (
        payload.get("base_latitude"),
        payload.get("base_longitude"),
        payload.get("base_alt_m"),
    )
    if (
        payload.get("base_valid") is not True
        or any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in coordinates)
        or not all(math.isfinite(value) for value in coordinates)
        or not -90 <= coordinates[0] <= 90
        or not -180 <= coordinates[1] <= 180
    ):
        return {
            "status": "error",
            "message": "ESP32 tra ve toa do Home khong hop le.",
        }, 502

    latitude, longitude, altitude = coordinates
    on_telemetry_received({
        "operator_lat": latitude,
        "operator_lon": longitude,
        "operator_alt_geo": altitude,
        "home_updated_at": time.time(),
        "source": "wifi",
    })
    return {
        "status": "ok",
        "message": "Da cap nhat Home theo GPS hien tai cua drone.",
        "operator_lat": latitude,
        "operator_lon": longitude,
        "operator_alt_geo": altitude,
    }, 200


def handle_coreiot_rpc(topic, payload):
    """Run Home and OTA commands delivered through CoreIoT's device RPC channel."""
    if not isinstance(payload, dict):
        return {"status": "error", "message": "RPC payload phai la object."}
    params = payload.get("params") or {}
    if not isinstance(params, dict):
        return {"status": "error", "message": "RPC params phai la object."}
    if payload.get("method") == "update_home":
        result, _status_code = _update_home_from_esp32()
        return result
    if payload.get("method") != "trigger_ota":
        return {
            "status": "error",
            "message": f"RPC method khong duoc ho tro: {payload.get('method')}",
        }

    result, _status_code = _trigger_ota(params.get("url", ""))
    return result


coreiot.on_rpc_callback = handle_coreiot_rpc


@app.route("/firmware/<filename>")
def download_firmware(filename):
    """ESP32 se ket noi vao endpoint nay de tai file .bin qua WiFi"""
    if filename == "latest":
        filename = latest_firmware_filename()
        if filename is None:
            return "Khong tim thay firmware .bin trong Gateway", 404
    print(f"[OTA-SERVER] ESP32 dang tai firmware: {filename}")
    return send_from_directory(FIRMWARE_DIR, filename)

@app.route("/api/trigger_ota", methods=["POST"])
def api_trigger_ota():
    """Goi lenh sang ESP32 bat no bat dau OTA tu gateway hoac URL tu client"""
    body = request.get_json(silent=True) or {}
    custom_url = body.get("url", "") if isinstance(body, dict) else ""
    result, status_code = _trigger_ota(custom_url)
    return jsonify(result), status_code


@app.route("/api/update_home", methods=["POST"])
def api_update_home():
    result, status_code = _update_home_from_esp32()
    return jsonify(result), status_code


if __name__ == "__main__":
    print("=" * 60)
    print("🚀 IOT GATEWAY SERVER DANG CHAY TAI: http://localhost:5000")
    print(f"📁 THU MUC CHUA FIRMWARE OTA: {FIRMWARE_DIR}")
    print("=" * 60)
    start_background_services()
    app.run(host="0.0.0.0", port=5000, debug=False)
