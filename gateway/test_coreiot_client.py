import unittest
import json
from unittest.mock import Mock

from coreiot_client import CoreIOTClient


class CoreIOTConnectionTests(unittest.TestCase):
    def test_waits_for_connect_callback_and_clears_state_on_disconnect(self):
        client = CoreIOTClient(token="test-token")
        client.client = Mock()

        self.assertTrue(client.connect())
        self.assertFalse(client.wait_until_connected(timeout=0))

        client._on_connect(None, None, None, 0)
        self.assertTrue(client.wait_until_connected(timeout=0))
        self.assertTrue(client.connected)

        client._on_disconnect(None, None)
        self.assertFalse(client.wait_until_connected(timeout=0))
        self.assertFalse(client.connected)

    def test_rejected_connection_does_not_signal_ready(self):
        client = CoreIOTClient(token="test-token")
        client._on_connect(None, None, None, 5)

        self.assertFalse(client.wait_until_connected(timeout=0))
        self.assertFalse(client.connected)

    def test_rpc_callback_response_is_published_to_matching_response_topic(self):
        callback = Mock(return_value={"status": "ok"})
        client = CoreIOTClient(token="test-token", on_rpc_callback=callback)
        client.client = Mock()
        client.client.publish.return_value.rc = 0
        message = Mock(
            topic="v1/devices/me/rpc/request/42",
            payload=json.dumps({"method": "trigger_ota"}).encode("utf-8"),
        )

        client._on_message(None, None, message)

        callback.assert_called_once_with(message.topic, {"method": "trigger_ota"})
        client.client.publish.assert_called_once_with(
            "v1/devices/me/rpc/response/42",
            '{"status": "ok"}',
            qos=1,
        )


if __name__ == "__main__":
    unittest.main()
