import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import event_engine


class EventEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "events.db")
        self.db_path_patch = patch.object(event_engine, "DB_PATH", self.db_path)
        self.db_path_patch.start()
        self.notifications = []

        def publish_notification(payload):
            self.notifications.append(payload)
            return True

        self.engine = event_engine.EventEngine(
            on_notification=publish_notification,
        )

    def tearDown(self):
        self.db_path_patch.stop()
        self.temp_dir.cleanup()

    def _event_count(self, event_type):
        conn = sqlite3.connect(self.db_path)
        try:
            row = conn.execute(
                "SELECT COUNT(*) FROM events WHERE event_type = ?",
                (event_type,),
            ).fetchone()
        finally:
            conn.close()
        return row[0]

    def test_loads_event_cooldown_from_config_file(self):
        config_path = os.path.join(self.temp_dir.name, "config.json")
        with open(config_path, "w", encoding="utf-8") as config_file:
            event_engine.json.dump(
                {
                    "event_cooldown_seconds": 17,
                    "data_rate_threshold_per_second": 10,
                },
                config_file,
            )

        self.assertEqual(
            event_engine.load_event_cooldown_seconds(config_path),
            17,
        )
        self.assertEqual(
            event_engine.load_data_rate_threshold_per_second(config_path),
            10,
        )

        with open(config_path, "w", encoding="utf-8") as config_file:
            event_engine.json.dump(
                {
                    "event_cooldown_seconds": 17,
                    "data_rate_threshold_per_second": 0,
                },
                config_file,
            )
        with self.assertRaises(ValueError):
            event_engine.load_data_rate_threshold_per_second(config_path)

    def test_rate_overload_uses_configured_per_second_threshold(self):
        telemetry = {
            "latitude": 10.77,
            "longitude": 106.65,
            "satellites": 0,
            "speed_kn": 0,
        }
        with patch.object(event_engine.time, "time", return_value=2000):
            for _ in range(event_engine.DATA_RATE_THRESHOLD_PER_SECOND - 1):
                self.engine.process_telemetry(telemetry)
            self.assertEqual(self._event_count("DATA_RATE_OVERLOAD"), 0)

            self.engine.process_telemetry(telemetry)

        self.assertEqual(self._event_count("DATA_RATE_OVERLOAD"), 1)
        event = self.engine.get_recent_events()[0]
        self.assertIn(
            f"(Nguong: {event_engine.DATA_RATE_THRESHOLD_PER_SECOND} goi/s)",
            event["description"],
        )

    def test_records_and_queues_repeated_event_without_cooldown_type(self):
        with patch.object(event_engine.time, "time", return_value=1000):
            self.assertTrue(
                self.engine.record_event("GPS_FIX_LOST", "CRITICAL", "first", 1, 1)
            )
            self.assertTrue(
                self.engine.record_event("GPS_FIX_LOST", "CRITICAL", "repeat", 1, 1)
            )
        self.assertEqual(self._event_count("GPS_FIX_LOST"), 2)
        self.assertEqual(
            self.engine.dispatch_pending_notifications(),
            2,
        )
        self.assertEqual(
            [notification["description"] for notification in self.notifications],
            ["first", "repeat"],
        )

    def test_applies_one_minute_cooldown_only_to_selected_event_types(self):
        for event_type in event_engine.COOLDOWN_EVENT_TYPES:
            with self.subTest(event_type=event_type):
                with patch.object(event_engine.time, "time", return_value=1000):
                    self.assertTrue(
                        self.engine.record_event(event_type, "WARNING", "first", 1, 1)
                    )
                with patch.object(event_engine.time, "time", return_value=1059):
                    self.assertFalse(
                        self.engine.record_event(event_type, "WARNING", "blocked", 1, 1)
                    )
                with patch.object(event_engine.time, "time", return_value=1060):
                    self.assertTrue(
                        self.engine.record_event(event_type, "WARNING", "after cooldown", 1, 1)
                    )

                self.assertEqual(self._event_count(event_type), 2)

    def test_records_and_notifies_coreiot_payload_on_threshold_event(self):
        with patch.object(event_engine.time, "time", return_value=2000):
            self.engine.record_event(
                "GPS_FIX_LOST",
                "CRITICAL",
                "GPS fix lost",
                10.77,
                106.65,
            )

        self.assertEqual(self.notifications, [])
        self.assertEqual(self.engine.dispatch_pending_notifications(), 1)
        self.assertEqual(len(self.notifications), 1)
        self.assertEqual(self.notifications[0]["type"], "notification")
        self.assertEqual(self.notifications[0]["event"], "GPS_FIX_LOST")
        self.assertEqual(self.notifications[0]["event_type"], "GPS_FIX_LOST")
        self.assertEqual(self.notifications[0]["severity"], "CRITICAL")
        self.assertEqual(self.notifications[0]["timestamp"], 2_000_000)
        self.assertEqual(self.notifications[0]["latitude"], 10.77)
        self.assertEqual(self.notifications[0]["longitude"], 106.65)

    def test_failed_notification_stays_pending_and_retries_after_backoff(self):
        attempts = []

        def publish_notification(payload):
            attempts.append(payload)
            return len(attempts) > 1

        self.engine._on_notification = publish_notification
        with patch.object(event_engine.time, "time", return_value=1000):
            self.engine.record_event("GPS_FIX_LOST", "CRITICAL", "lost", 1, 1)
            self.assertEqual(self.engine.dispatch_pending_notifications(), 0)
            self.assertEqual(
                self.engine.get_recent_events()[0]["delivery_status"],
                "pending",
            )
        restarted_engine = event_engine.EventEngine(
            on_notification=publish_notification,
        )
        with patch.object(event_engine.time, "time", return_value=1001):
            self.assertEqual(restarted_engine.dispatch_pending_notifications(), 0)
        with patch.object(event_engine.time, "time", return_value=1002):
            self.assertEqual(restarted_engine.dispatch_pending_notifications(), 1)

        self.assertEqual(len(attempts), 2)
        self.assertEqual(
            restarted_engine.get_recent_events()[0]["delivery_status"],
            "delivered",
        )

    def test_publishes_one_notification_per_ota_lifecycle_transition(self):
        started = self.engine.process_ota_telemetry({
            "ota_msg": "CONNECTING...",
            "ota_pct": 0,
            "version": "1.1.0",
        })
        self.assertEqual(started["ota_event"], "OTA_UPDATE_STARTED")
        self.assertEqual(started["type"], "notification")
        self.assertEqual(started["event"], "OTA_UPDATE_STARTED")
        self.assertEqual(started["ota_notification"], started["description"])
        self.assertEqual(self.notifications, [])
        self.assertIsNone(self.engine.process_ota_telemetry({
            "ota_msg": "FLASHING: 40%",
            "ota_pct": 40,
            "version": "1.1.0",
        }))

        failed = self.engine.process_ota_telemetry({
            "ota_msg": "ERROR: HTTP 404",
            "ota_pct": 40,
            "version": "1.1.0",
        })
        self.assertEqual(failed["ota_event"], "OTA_UPDATE_FAILED")
        self.assertIsNone(self.engine.process_ota_telemetry({
            "ota_msg": "ERROR: HTTP 404",
            "ota_pct": 40,
            "version": "1.1.0",
        }))

        self.assertEqual(self._event_count("OTA_UPDATE_STARTED"), 1)
        self.assertEqual(self._event_count("OTA_UPDATE_FAILED"), 1)
        self.assertEqual(self.notifications, [])
        self.assertEqual(self.engine.dispatch_pending_notifications(), 2)
        self.assertEqual(
            [notification["event"] for notification in self.notifications],
            ["OTA_UPDATE_STARTED", "OTA_UPDATE_FAILED"],
        )

    def test_reports_success_on_firmware_version_change(self):
        self.engine.process_ota_telemetry({
            "ota_msg": "READY",
            "version": "1.1.0",
        })
        self.engine.process_ota_telemetry({
            "ota_msg": "FLASHING: 80%",
            "ota_pct": 80,
            "version": "1.1.0",
        })

        notification = self.engine.process_ota_telemetry({
            "ota_msg": "READY",
            "version": "1.1.5",
        })
        self.assertEqual(notification["ota_event"], "OTA_UPDATE_SUCCESS")
        self.assertEqual(notification["version"], "1.1.5")
        self.assertIsNone(self.engine.process_ota_telemetry({
            "ota_msg": "READY",
            "version": "1.1.5",
        }))
        self.assertEqual(self._event_count("OTA_UPDATE_SUCCESS"), 1)

    def test_missing_version_does_not_create_false_success(self):
        self.assertIsNone(self.engine.process_ota_telemetry({
            "ota_msg": "READY",
            "version": None,
        }))
        self.assertIsNone(self.engine.process_ota_telemetry({
            "ota_msg": "READY",
            "version": "1.1.5",
        }))
        self.assertEqual(self._event_count("OTA_UPDATE_SUCCESS"), 0)


if __name__ == "__main__":
    unittest.main()
