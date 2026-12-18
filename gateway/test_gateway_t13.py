import unittest
from unittest.mock import patch

import gateway_server


class GatewayT13Test(unittest.TestCase):
    def setUp(self):
        self.client = gateway_server.app.test_client()

    def test_rate_test_records_and_dispatches_event(self):
        with (
            patch.object(gateway_server, "on_telemetry_received") as receive,
            patch.object(gateway_server.time, "sleep"),
            patch.object(gateway_server.engine, "record_event") as record,
            patch.object(gateway_server.engine, "dispatch_pending_notifications") as dispatch,
            patch.object(
                gateway_server.engine,
                "get_notification_status",
                return_value="delivered",
            ),
        ):
            response = self.client.post("/api/test_t13_rate_overload")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(receive.call_count, 12)
        self.assertTrue(
            all(call.kwargs["process_event_engine"] is False for call in receive.call_args_list)
        )
        record.assert_called_once()
        self.assertEqual(record.call_args.args[0], "DATA_RATE_OVERLOAD")
        dispatch.assert_called_once()
        self.assertEqual(response.json["notifications"][0]["delivery_status"], "delivered")
        self.assertEqual(
            response.json["notifications"][0]["description"],
            record.call_args.args[2],
        )

    def test_memory_test_does_not_inject_fake_memory_into_live_telemetry(self):
        with (
            patch.object(
                gateway_server,
                "on_telemetry_received",
            ) as receive,
            patch.object(gateway_server.engine, "record_event") as record,
            patch.object(gateway_server.engine, "dispatch_pending_notifications") as dispatch,
            patch.object(
                gateway_server.engine,
                "get_notification_status",
                side_effect=["delivered", "pending"],
            ),
        ):
            response = self.client.post("/api/test_t13_memory_overload")

        self.assertEqual(response.status_code, 200)
        receive.assert_not_called()
        self.assertEqual(
            [call.args[0] for call in record.call_args_list],
            ["HEAP_MEMORY_OVERLOAD", "STORAGE_FLASH_OVERLOAD"],
        )
        dispatch.assert_called_once()
        self.assertEqual(
            [notification["delivery_status"] for notification in response.json["notifications"]],
            ["delivered", "pending"],
        )
        self.assertEqual(
            [notification["description"] for notification in response.json["notifications"]],
            [call.args[2] for call in record.call_args_list],
        )


if __name__ == "__main__":
    unittest.main()
