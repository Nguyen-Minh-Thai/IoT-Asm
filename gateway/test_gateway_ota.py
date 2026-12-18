import os
import tempfile
import unittest
from unittest.mock import patch

import gateway_server


class GatewayOtaTests(unittest.TestCase):
    def test_latest_firmware_route_uses_version_not_file_timestamp(self):
        with tempfile.TemporaryDirectory() as firmware_dir:
            newest_version_path = os.path.join(firmware_dir, "firmware_v1.1.10.bin")
            newest_timestamp_path = os.path.join(firmware_dir, "firmware_v1.1.9.bin")
            with open(newest_version_path, "wb") as firmware_file:
                firmware_file.write(b"newest version")
            with open(newest_timestamp_path, "wb") as firmware_file:
                firmware_file.write(b"newest timestamp")
            os.utime(newest_version_path, (100, 100))
            os.utime(newest_timestamp_path, (200, 200))

            with patch.object(gateway_server, "FIRMWARE_DIR", firmware_dir):
                response = gateway_server.app.test_client().get("/firmware/latest")
                response_data = response.data
                response.close()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response_data, b"newest version")

    def test_telemetry_defers_ota_notification_to_persistent_queue(self):
        ota_payload = {
            "type": "notification",
            "ota_event": "OTA_UPDATE_FAILED",
            "event": "OTA_UPDATE_FAILED",
        }
        with (
            patch.object(gateway_server.engine, "process_telemetry"),
            patch.object(
                gateway_server.engine,
                "process_ota_telemetry",
                return_value=ota_payload,
            ) as process_ota,
            patch.object(gateway_server.coreiot, "publish_telemetry") as publish,
        ):
            gateway_server.on_telemetry_received({
                "latitude": 10.77,
                "longitude": 106.65,
            })

        process_ota.assert_called_once()
        publish.assert_called_once()
        self.assertNotIn("ota_event", publish.call_args.args[0])

    def test_coreiot_rpc_triggers_ota_using_provided_firmware_url(self):
        with patch.object(
            gateway_server,
            "_trigger_ota",
            return_value=({"status": "ok", "url": "https://fw.example/fw.bin"}, 200),
        ) as trigger_ota:
            response = gateway_server.handle_coreiot_rpc(
                "v1/devices/me/rpc/request/7",
                {
                    "method": "trigger_ota",
                    "params": {"url": "https://fw.example/fw.bin"},
                },
            )

        trigger_ota.assert_called_once_with("https://fw.example/fw.bin")
        self.assertEqual(response["status"], "ok")

    def test_coreiot_rpc_rejects_unknown_method_without_starting_ota(self):
        with patch.object(gateway_server, "_trigger_ota") as trigger_ota:
            response = gateway_server.handle_coreiot_rpc(
                "v1/devices/me/rpc/request/8",
                {"method": "reboot", "params": {}},
            )

        trigger_ota.assert_not_called()
        self.assertEqual(response["status"], "error")


if __name__ == "__main__":
    unittest.main()
