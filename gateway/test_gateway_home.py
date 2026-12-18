import unittest
from unittest.mock import Mock, patch

import gateway_server


class GatewayHomeTests(unittest.TestCase):
    def test_ble_system_and_location_do_not_set_or_replace_esp32_home(self):
        home = {
            "operator_lat": 10.1,
            "operator_lon": 106.1,
            "operator_alt_geo": 12.0,
        }
        with patch.dict(gateway_server.latest_telemetry, home):
            with (
                patch.object(gateway_server.engine, "process_telemetry"),
                patch.object(gateway_server.engine, "process_ota_telemetry", return_value=None),
                patch.object(gateway_server.coreiot, "publish_telemetry"),
            ):
                gateway_server._ble_callback({
                    "parsed": {
                        "msg_type": "System",
                        "operator_latitude": 20.2,
                        "operator_longitude": 107.2,
                        "operator_altitude_geod": 30.0,
                    },
                })
                gateway_server._ble_callback({
                    "parsed": {
                        "msg_type": "Location",
                        "latitude": 21.3,
                        "longitude": 108.3,
                        "altitude_geod": 40.0,
                    },
                })

            self.assertEqual(
                {key: gateway_server.latest_telemetry[key] for key in home},
                home,
            )

    def test_update_home_sends_esp32_home_to_gateway_and_coreiot_telemetry(self):
        response = Mock()
        response.json.return_value = {
            "status": "ok",
            "base_valid": True,
            "base_latitude": 10.77,
            "base_longitude": 106.65,
            "base_alt_m": 14.0,
        }
        with (
            patch.object(gateway_server.requests, "post", return_value=response) as post,
            patch.object(gateway_server, "on_telemetry_received") as receive_telemetry,
        ):
            result, status_code = gateway_server._update_home_from_esp32()

        post.assert_called_once_with(
            f"http://{gateway_server.ESP32_IP}/api/home",
            timeout=5,
        )
        self.assertEqual(status_code, 200)
        self.assertEqual(result["status"], "ok")
        receive_telemetry.assert_called_once()
        self.assertEqual(
            receive_telemetry.call_args.args[0]["operator_lat"],
            10.77,
        )
        self.assertEqual(
            receive_telemetry.call_args.args[0]["operator_lon"],
            106.65,
        )

    def test_coreiot_rpc_update_home_calls_shared_gateway_operation(self):
        expected = {"status": "ok", "operator_lat": 10.77, "operator_lon": 106.65}
        with patch.object(
            gateway_server,
            "_update_home_from_esp32",
            return_value=(expected, 200),
        ) as update_home:
            result = gateway_server.handle_coreiot_rpc(
                "v1/devices/me/rpc/request/9",
                {"method": "update_home", "params": {}},
            )

        update_home.assert_called_once_with()
        self.assertEqual(result, expected)


if __name__ == "__main__":
    unittest.main()
