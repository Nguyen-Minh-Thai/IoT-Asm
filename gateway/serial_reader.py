"""
serial_reader.py - Doc CSV Telemetry tu cong USB Serial cua ESP32
Ho tro lay du lieu real-time cho Gateway khi ket noi qua cap.
"""
import serial
import time
import threading

class SerialTelemetryReader:
    def __init__(self, port="COM8", baud=115200, callback=None):
        self.port = port
        self.baud = baud
        self.callback = callback
        self.running = False
        self.ser = None

    def start(self):
        try:
            self.ser = serial.Serial(self.port, self.baud, timeout=1)
            self.running = True
            threading.Thread(target=self._read_loop, daemon=True).start()
            print(f"[SERIAL] Da ket noi thanh cong toi {self.port} @ {self.baud}")
            return True
        except Exception as e:
            print(f"[SERIAL] Khong the mo cong {self.port}: {e}")
            return False

    def _read_loop(self):
        while self.running and self.ser and self.ser.is_open:
            try:
                line = self.ser.readline().decode('utf-8', errors='ignore').strip()
                if not line:
                    continue
                # D,ms,utc,lat,lon,alt_msl,alt_agl,speed_kn,heading,sats,tx,err,heap
                if line.startswith("D,"):
                    parts = line.split(",")
                    if len(parts) >= 13:
                        data = {
                            "ms": int(parts[1]),
                            "utc": parts[2],
                            "latitude": float(parts[3]),
                            "longitude": float(parts[4]),
                            "altitude_msl": float(parts[5]),
                            "altitude_agl": float(parts[6]),
                            "speed_kn": float(parts[7]),
                            "heading": int(parts[8]),
                            "satellites": int(parts[9]),
                            "tx_count": int(parts[10]),
                            "err_count": int(parts[11]),
                            "heap": int(parts[12]),
                            "source": "serial"
                        }
                        if self.callback:
                            self.callback(data)
                elif line.startswith("#"):
                    print(f"[SERIAL-LOG] {line}")
            except Exception as exc:
                print(f"[SERIAL] Bỏ qua dòng telemetry không hợp lệ: {exc}")
                time.sleep(0.5)

    def stop(self):
        self.running = False
        if self.ser and self.ser.is_open:
            self.ser.close()

