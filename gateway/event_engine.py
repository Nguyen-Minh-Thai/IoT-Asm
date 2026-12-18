"""
event_engine.py - He thong Phat hien (Detect) va Ghi nhan (Record) su kien vao SQLite
Hien thuc yeu to nang cao N06 (1.0 diem cong).
"""
import sqlite3
import math
import time
import json
import os
import threading
from typing import Callable


DB_PATH = os.path.join(os.path.dirname(__file__), "events.db")
CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")


def load_gateway_config(config_path=CONFIG_PATH):
    with open(config_path, "r", encoding="utf-8") as config_file:
        config = json.load(config_file)
    if not isinstance(config, dict):
        raise ValueError("Gateway config must be a JSON object")
    return config


def load_event_cooldown_seconds(config_path=CONFIG_PATH):
    config = load_gateway_config(config_path)
    cooldown = config.get("event_cooldown_seconds")
    if isinstance(cooldown, bool) or not isinstance(cooldown, int) or cooldown < 0:
        raise ValueError("event_cooldown_seconds must be a non-negative integer")
    return cooldown


def load_data_rate_threshold_per_second(config_path=CONFIG_PATH):
    config = load_gateway_config(config_path)
    threshold = config.get("data_rate_threshold_per_second")
    if isinstance(threshold, bool) or not isinstance(threshold, int) or threshold < 1:
        raise ValueError("data_rate_threshold_per_second must be a positive integer")
    return threshold


EVENT_COOLDOWN_SECONDS = load_event_cooldown_seconds()
DATA_RATE_THRESHOLD_PER_SECOND = load_data_rate_threshold_per_second()
COOLDOWN_EVENT_TYPES = {
    "HIGH_SPEED_DETECTED",
    "HEAP_MEMORY_OVERLOAD",
    "STORAGE_FLASH_OVERLOAD",
    "DATA_RATE_OVERLOAD",
}

def haversine_distance_m(lat1, lon1, lat2, lon2):
    """Tinh khoang cach giua 2 diem toa do GPS (don vi met)"""
    R = 6371000.0 # Ban kinh trai dat (m)
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi/2.0)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlam/2.0)**2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return R * c

class EventEngine:
    def __init__(self, geofence_radius_m=150.0, on_notification: Callable[[dict], bool] = None):
        self.geofence_radius_m = geofence_radius_m
        self.home_lat = None
        self.home_lon = None
        self.inside_geofence = True
        self.has_fix = False
        
        # Bo dem de tinh tan so goi tin nhan duoc (Góc độ 1: Rate Limiting Overload)
        self.msg_timestamps = []
        self.rate_overload_alerted = False
        self.memory_overload_alerted = False
        self._last_ota_state = "IDLE"
        self._last_fw_version = None

        # Callback được gateway_server truyền vào để gửi notification lên CoreIOT
        self._on_notification = on_notification
        self._notification_dispatch_lock = threading.Lock()

        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS tracks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp REAL,
                latitude REAL,
                longitude REAL,
                altitude REAL,
                speed_kn REAL,
                satellites INTEGER
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp REAL,
                event_type TEXT,
                severity TEXT,
                description TEXT,
                latitude REAL,
                longitude REAL,
                extra_json TEXT
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS event_cooldowns (
                event_type TEXT PRIMARY KEY,
                last_recorded_at REAL NOT NULL
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS notification_outbox (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id INTEGER,
                payload_json TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                attempts INTEGER NOT NULL DEFAULT 0,
                next_attempt_at REAL NOT NULL,
                created_at REAL NOT NULL,
                delivered_at REAL,
                last_error TEXT
            )
        """)
        conn.commit()
        conn.close()

    def record_event(
        self,
        event_type,
        severity,
        description,
        lat,
        lon,
        extra=None,
        notify=True,
        notification_payload=None,
    ):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        ts = time.time()
        c.execute("BEGIN IMMEDIATE")
        if event_type in COOLDOWN_EVENT_TYPES:
            c.execute(
                "SELECT last_recorded_at FROM event_cooldowns WHERE event_type = ?",
                (event_type,),
            )
            last_recorded_at = c.fetchone()
            if (
                last_recorded_at is not None
                and ts - last_recorded_at[0] < EVENT_COOLDOWN_SECONDS
            ):
                conn.rollback()
                conn.close()
                return False

        extra_str = json.dumps(extra) if extra else "{}"
        c.execute("""
            INSERT INTO events (timestamp, event_type, severity, description, latitude, longitude, extra_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (ts, event_type, severity, description, lat, lon, extra_str))
        event_id = c.lastrowid
        if event_type in COOLDOWN_EVENT_TYPES:
            c.execute("""
                INSERT INTO event_cooldowns (event_type, last_recorded_at)
                VALUES (?, ?)
                ON CONFLICT(event_type) DO UPDATE SET last_recorded_at = excluded.last_recorded_at
            """, (event_type, ts))
        if notify or notification_payload is not None:
            payload = notification_payload or {
                "type": "notification",
                "event": event_type,
                "event_type": event_type,
                "severity": severity,
                "description": description,
                "timestamp": int(ts * 1000),
                "lat": lat,
                "latitude": lat,
                "lon": lon,
                "longitude": lon,
                "extra": extra,
            }
            c.execute("""
                INSERT INTO notification_outbox
                    (event_id, payload_json, next_attempt_at, created_at)
                VALUES (?, ?, ?, ?)
            """, (event_id, json.dumps(payload), ts, ts))
            notification_id = c.lastrowid
            payload["notification_id"] = notification_id
            c.execute(
                "UPDATE notification_outbox SET payload_json = ? WHERE id = ?",
                (json.dumps(payload), notification_id),
            )
        conn.commit()
        conn.close()
        print(f"[DETECT EVENT - N06] [{severity.upper()}] {event_type}: {description}")
        return True

    def dispatch_pending_notifications(self, limit=20):
        if not self._on_notification:
            return 0

        with self._notification_dispatch_lock:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            now = time.time()
            c.execute("""
                SELECT id, payload_json, attempts
                FROM notification_outbox
                WHERE status = 'pending' AND next_attempt_at <= ?
                ORDER BY id ASC LIMIT ?
            """, (now, limit))
            rows = c.fetchall()
            conn.close()

            delivered_count = 0
            for notification_id, payload_json, attempts in rows:
                try:
                    delivered = bool(self._on_notification(json.loads(payload_json)))
                    error = None if delivered else "MQTT publish was not acknowledged"
                except Exception as exc:
                    delivered = False
                    error = str(exc)

                attempted_at = time.time()
                next_attempt = attempted_at + min(2 ** min(attempts + 1, 6), 60)
                conn = sqlite3.connect(DB_PATH)
                if delivered:
                    conn.execute("""
                        UPDATE notification_outbox
                        SET status = 'delivered', attempts = attempts + 1,
                            delivered_at = ?, last_error = NULL
                        WHERE id = ? AND status = 'pending'
                    """, (attempted_at, notification_id))
                    delivered_count += 1
                else:
                    conn.execute("""
                        UPDATE notification_outbox
                        SET attempts = attempts + 1, next_attempt_at = ?,
                            last_error = ?
                        WHERE id = ? AND status = 'pending'
                    """, (next_attempt, error, notification_id))
                    print(
                        f"[COREIOT] Gửi notification #{notification_id} thất bại; "
                        f"sẽ thử lại sau {int(next_attempt - attempted_at)}s: {error}"
                    )
                conn.commit()
                conn.close()
            return delivered_count

    def get_notification_status(self, event_type):
        conn = sqlite3.connect(DB_PATH)
        try:
            row = conn.execute("""
                SELECT n.status
                FROM notification_outbox n
                JOIN events e ON e.id = n.event_id
                WHERE e.event_type = ?
                ORDER BY n.id DESC LIMIT 1
            """, (event_type,)).fetchone()
        finally:
            conn.close()
        return row[0] if row else None

    def process_telemetry(self, data):
        lat = data.get("latitude", 0.0)
        lon = data.get("longitude", 0.0)
        alt = data.get("altitude_msl", 0.0)
        sats = data.get("satellites", 0)
        speed = data.get("speed_kn", 0.0)
        ts = time.time()

        # Bo qua toa do loi
        if abs(lat) < 0.1 and abs(lon) < 0.1:
            return

        # 1. Ghi nhan lich su toa do vao tracks
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("""
            INSERT INTO tracks (timestamp, latitude, longitude, altitude, speed_kn, satellites)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (ts, lat, lon, alt, speed, sats))
        conn.commit()
        conn.close()

        # 2. Phat hien Fix / Mat Fix
        current_fix = (sats >= 4)
        if current_fix and not self.has_fix:
            self.has_fix = True
            if self.home_lat is None:
                self.home_lat = lat
                self.home_lon = lon
                self.record_event("HOME_SET", "INFO", f"Xac lap diem Home: {lat:.6f}, {lon:.6f}", lat, lon)
            self.record_event("GPS_FIX_ACQUIRED", "INFO", f"Khoa thanh cong {sats} ve tinh", lat, lon)
        elif not current_fix and self.has_fix:
            self.has_fix = False
            self.record_event("GPS_FIX_LOST", "CRITICAL", f"Mat tin hieu GPS! Chi con {sats} ve tinh", lat, lon)

        # 3. Phat hien Vi pham Vung An toan (Geofence Breach)
        if self.home_lat and self.has_fix:
            dist = haversine_distance_m(self.home_lat, self.home_lon, lat, lon)
            if dist > self.geofence_radius_m and self.inside_geofence:
                self.inside_geofence = False
                self.record_event("GEOFENCE_BREACH", "WARNING",
                                  f"Vuot khoi ban kinh an toan {self.geofence_radius_m}m (Khoang cach: {dist:.1f}m)",
                                  lat, lon, {"distance_m": dist})
            elif dist <= self.geofence_radius_m and not self.inside_geofence:
                self.inside_geofence = True
                self.record_event("GEOFENCE_RETURN", "INFO",
                                  f"Da quay lai vung an toan (Khoang cach: {dist:.1f}m)",
                                  lat, lon, {"distance_m": dist})

        # 4. Phat hien Toc do cao bat thuong
        if speed > 40.0:
            self.record_event("HIGH_SPEED_DETECTED", "WARNING", f"Van toc vuot nguong: {speed} knots", lat, lon)

        # 5. [T13 - GÓC ĐỘ 1] Phát hiện QUÁ TẢI TẦN SỐ DỮ LIỆU (Rate / Flood Overload)
        self.msg_timestamps.append(ts)
        # Chi giu cac moc thoi gian trong vong 1.0 giay qua
        self.msg_timestamps = [t for t in self.msg_timestamps if (ts - t) <= 1.0]
        msg_rate = len(self.msg_timestamps)
        
        # Raise once when the configured one-second rate threshold is reached.
        if msg_rate >= DATA_RATE_THRESHOLD_PER_SECOND and not self.rate_overload_alerted:
            self.rate_overload_alerted = True
            self.record_event("DATA_RATE_OVERLOAD", "CRITICAL",
                              f"CANH BAO T13: Qua tai tan so du lieu! Toc do: {msg_rate} goi/s "
                              f"(Nguong: {DATA_RATE_THRESHOLD_PER_SECOND} goi/s)",
                              lat, lon, {"rate": msg_rate})
        elif msg_rate < 3:
            self.rate_overload_alerted = False

        # 6. [T13 - GÓC ĐỘ 2] Phát hiện QUÁ TẢI BỘ NHỚ ĐỆM / FLASH (Memory/Buffer Overload)
        heap = data.get("heap", 100000)
        flash_free = data.get("flash_free", 100000)
        if heap < 25000: # RAM ESP32 con duoi 25KB
            self.record_event("HEAP_MEMORY_OVERLOAD", "CRITICAL",
                              f"CANH BAO T13: Tran bo nho RAM Heap! Chi con {heap} bytes", lat, lon)
        if flash_free < 16384: # Flash storage con duoi 16KB
            self.record_event("STORAGE_FLASH_OVERLOAD", "WARNING",
                              f"CANH BAO T13: Bo nho Flash luu log sap day! Con lai {flash_free} bytes", lat, lon)

    def process_ota_telemetry(self, data):
        """Return one notification payload when OTA enters a new lifecycle state."""
        ota_msg = str(data.get("ota_msg") or "")
        ota_pct = data.get("ota_pct", 0)
        if not isinstance(ota_pct, (int, float)):
            ota_pct = 0
        raw_version = data.get("version")
        version = str(raw_version) if raw_version is not None else ""
        lat = data.get("latitude", 0.0)
        lon = data.get("longitude", 0.0)

        previous_version = self._last_fw_version
        if version and previous_version is None:
            self._last_fw_version = version
        version_changed = bool(
            version and previous_version and version != previous_version
        )

        event_type = None
        severity = None
        if "FAIL" in ota_msg.upper() or "ERROR" in ota_msg.upper():
            if self._last_ota_state != "FAILED":
                event_type = "OTA_UPDATE_FAILED"
                severity = "CRITICAL"
                self._last_ota_state = "FAILED"
                description = f"Cập nhật OTA thất bại: {ota_msg}"
        elif "SUCCESS" in ota_msg.upper() or version_changed:
            if self._last_ota_state != "SUCCEEDED":
                event_type = "OTA_UPDATE_SUCCESS"
                severity = "INFO"
                self._last_ota_state = "SUCCEEDED"
                if "SUCCESS" in ota_msg.upper():
                    description = (
                        "Firmware OTA đã ghi xong; ESP32 đang khởi động lại."
                    )
                else:
                    description = (
                        f"ESP32 đã khởi động với firmware v{version} sau OTA."
                    )
            if version:
                self._last_fw_version = version
        elif (
            any(state in ota_msg.upper() for state in
                ("STARTING", "CONNECTING", "DOWNLOADING", "FLASHING"))
            or 0 < ota_pct < 100
        ):
            if self._last_ota_state != "IN_PROGRESS":
                event_type = "OTA_UPDATE_STARTED"
                severity = "INFO"
                self._last_ota_state = "IN_PROGRESS"
                description = f"ESP32 bắt đầu cập nhật OTA: {ota_msg}"
        elif "READY" in ota_msg.upper() and self._last_ota_state in {
            "FAILED", "SUCCEEDED"
        }:
            self._last_ota_state = "IDLE"

        if event_type is None:
            return None

        print(f"[OTA-EVENT] [{severity}] {event_type}: {description}")
        event_time = int(time.time() * 1000)
        self.record_event(
            event_type,
            severity,
            description,
            lat,
            lon,
            notify=False,
            notification_payload={
                "type": "notification",
                "event": event_type,
                "event_type": event_type,
                "severity": severity,
                "description": description,
                "timestamp": event_time,
                "ota_event": event_type,
                "ota_notification": description,
                "ota_severity": severity,
                "ota_event_time": event_time,
                "version": version,
                "ota_msg": ota_msg,
                "ota_pct": ota_pct,
                "lat": lat,
                "latitude": lat,
                "lon": lon,
                "longitude": lon,
            },
        )
        return {
            "type": "notification",
            "event": event_type,
            "event_type": event_type,
            "severity": severity,
            "description": description,
            "timestamp": event_time,
            "ota_event": event_type,
            "ota_notification": description,
            "ota_severity": severity,
            "ota_event_time": event_time,
            "version": version,
            "ota_msg": ota_msg,
            "ota_pct": ota_pct,
            "lat": lat,
            "latitude": lat,
            "lon": lon,
            "longitude": lon,
        }

    def get_recent_events(self, limit=50):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("""
            SELECT e.id, e.timestamp, e.event_type, e.severity,
                   e.description, e.latitude, e.longitude, n.status
            FROM events e
            LEFT JOIN notification_outbox n ON n.event_id = e.id
            ORDER BY e.id DESC LIMIT ?
        """, (limit,))
        rows = c.fetchall()
        conn.close()
        return [
            {
                "id": r[0],
                "timestamp": r[1],
                "event_type": r[2],
                "severity": r[3],
                "description": r[4],
                "lat": r[5],
                "lon": r[6],
                "delivery_status": r[7],
            }
            for r in rows
        ]

    def get_track_history(self, limit=500):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT timestamp, latitude, longitude, altitude, speed_kn, satellites FROM tracks ORDER BY id ASC LIMIT ?", (limit,))
        rows = c.fetchall()
        conn.close()
        return [{"ts": r[0], "lat": r[1], "lon": r[2], "alt": r[3], "spd": r[4], "sats": r[5]} for r in rows]
