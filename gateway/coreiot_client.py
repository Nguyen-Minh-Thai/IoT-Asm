"""
coreiot_client.py - Ket noi va day du lieu Telemetry len Server CoreIOT qua MQTT
Dung cho yeu to T8 (IoT Gateway gui CoreIOT) va ho tro T11, T13, T14.
"""
import json
import threading
import paho.mqtt.client as mqtt


class CoreIOTClient:
    def __init__(self, host="demo.coreiot.io", port=1883, token="", on_rpc_callback=None):
        self.host = host
        self.port = port
        self.token = token
        self.on_rpc_callback = on_rpc_callback
        try:
            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        except Exception:
            self.client = mqtt.Client()
        self.client.username_pw_set(self.token)
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message
        self.connected = False
        self._connected_event = threading.Event()

    def connect(self):
        if not self.token:
            print("[COREIOT] Thieu access token; hay cau hinh COREIOT_TOKEN.")
            return False
        try:
            self.connected = False
            self._connected_event.clear()
            print(f"[COREIOT] Dang ket noi toi CoreIOT {self.host}:{self.port} ...")
            self.client.connect_async(self.host, self.port, 60)
            self.client.loop_start()
            return True
        except Exception as e:
            print(f"[COREIOT] Ket noi that bai: {e}")
            return False

    def wait_until_connected(self, timeout=10):
        return self._connected_event.wait(timeout)

    def _on_connect(self, client, userdata, flags, rc, props=None):
        rc_code = rc if isinstance(rc, int) else (rc.value if hasattr(rc, 'value') else 0)
        if rc_code == 0:
            self.connected = True
            self._connected_event.set()
            print("[COREIOT] Da ket noi thanh cong len Server CoreIOT!")
            self.client.subscribe("v1/devices/me/rpc/request/+")
            self.client.subscribe("v1/devices/me/attributes/response/+")
        else:
            self.connected = False
            self._connected_event.clear()
            print(f"[COREIOT] Ket noi bi tu choi, ma loi: {rc}")

    def _on_disconnect(self, client, userdata, *args):
        self.connected = False
        self._connected_event.clear()
        print("[COREIOT] MQTT da ngat ket noi.")

    def _on_message(self, client, userdata, msg):
        try:
            payload = json.loads(msg.payload.decode('utf-8'))
            print(f"[COREIOT-RPC] Nhan duoc command tren topic {msg.topic}: {payload}")
            if self.on_rpc_callback:
                response = self.on_rpc_callback(msg.topic, payload)
                request_prefix = "v1/devices/me/rpc/request/"
                if msg.topic.startswith(request_prefix) and response is not None:
                    request_id = msg.topic[len(request_prefix):]
                    result = self.client.publish(
                        f"v1/devices/me/rpc/response/{request_id}",
                        json.dumps(response),
                        qos=1,
                    )
                    if result.rc != mqtt.MQTT_ERR_SUCCESS:
                        print(f"[COREIOT-RPC] Gui response that bai, ma: {result.rc}")
        except Exception as e:
            print(f"[COREIOT-ERR] Loi parse message: {e}")

    def publish_telemetry(self, data):
        """Day toa do GPS va cac thong so len topic v1/devices/me/telemetry"""
        if not self.connected:
            return False
        try:
            payload = json.dumps(data)
            result = self.client.publish(
                "v1/devices/me/telemetry",
                payload,
                qos=1,
            )
            if result.rc != mqtt.MQTT_ERR_SUCCESS:
                print(f"[COREIOT] MQTT publish bi loi, ma: {result.rc}")
                return False
            result.wait_for_publish(timeout=5)
            if not result.is_published():
                print("[COREIOT] Het thoi gian cho broker xac nhan publish.")
                return False
            return True
        except Exception as e:
            print(f"[COREIOT] Loi publish telemetry: {e}")
            return False
