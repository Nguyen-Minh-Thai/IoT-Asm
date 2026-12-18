import unittest

from ble_scanner import parse_remote_id_service_data


def make_location_message(lat, lon, altitude, direction=60, speed=20, height=-1.5, east_west=False):
    message = bytearray(25)
    message[0] = 0x12
    message[1] = 0x02 if east_west else 0
    message[2] = direction
    message[3] = speed
    message[5:9] = round(lat * 1e7).to_bytes(4, "little", signed=True)
    message[9:13] = round(lon * 1e7).to_bytes(4, "little", signed=True)
    message[15:17] = round((altitude + 1000) * 2).to_bytes(2, "little")
    message[17:19] = round((height + 1000) * 2).to_bytes(2, "little")
    return bytes(message)


class RemoteIDDecoderTests(unittest.TestCase):
    def test_decodes_firmware_location_and_units(self):
        message = make_location_message(10.7725, 106.6578, 15, east_west=True)

        decoded = parse_remote_id_service_data(b"\x0d\x01" + message)

        self.assertEqual(decoded["msg_type"], "Location")
        self.assertAlmostEqual(decoded["latitude"], 10.7725)
        self.assertAlmostEqual(decoded["longitude"], 106.6578)
        self.assertAlmostEqual(decoded["altitude_geod"], 15)
        self.assertAlmostEqual(decoded["altitude_agl"], -1.5)
        self.assertAlmostEqual(decoded["heading"], 240)
        self.assertAlmostEqual(decoded["speed_kn"], 5 / 0.514444)

    def test_decodes_basic_id(self):
        message = bytearray(25)
        message[0] = 0x02
        message[1] = 0x12
        message[2:22] = b"LAB-ESP32-0001".ljust(20, b"\0")

        decoded = parse_remote_id_service_data(b"\x0d\x02" + bytes(message))

        self.assertEqual(decoded["msg_type"], "Basic ID")
        self.assertEqual(decoded["ua_type"], 2)
        self.assertEqual(decoded["id_type"], 1)
        self.assertEqual(decoded["uav_id"], "LAB-ESP32-0001")

    def test_decodes_self_id_from_message_type_nibble(self):
        message = bytearray(25)
        message[0] = 0x32
        message[1] = 0
        message[2:25] = b"REMOTE ID DEMO".ljust(23, b"\0")

        decoded = parse_remote_id_service_data(b"\x0d\x04" + bytes(message))

        self.assertEqual(decoded["msg_type"], "Self-ID")
        self.assertEqual(decoded["text"], "REMOTE ID DEMO")

    def test_decodes_system_home_location(self):
        message = bytearray(25)
        message[0] = 0x42
        message[2:6] = round(10.7725 * 1e7).to_bytes(4, "little", signed=True)
        message[6:10] = round(106.6578 * 1e7).to_bytes(4, "little", signed=True)
        message[18:20] = round((15 + 1000) * 2).to_bytes(2, "little")

        decoded = parse_remote_id_service_data(b"\x0d\x01" + bytes(message))

        self.assertEqual(decoded["msg_type"], "System")
        self.assertAlmostEqual(decoded["operator_latitude"], 10.7725)
        self.assertAlmostEqual(decoded["operator_longitude"], 106.6578)
        self.assertAlmostEqual(decoded["operator_altitude_geod"], 15)

    def test_decodes_operator_id(self):
        message = bytearray(25)
        message[0] = 0x52
        message[1] = 0
        message[2:22] = b"LAB-OPERATOR-05".ljust(20, b"\0")

        decoded = parse_remote_id_service_data(b"\x0d\x01" + bytes(message))

        self.assertEqual(decoded["msg_type"], "Operator ID")
        self.assertEqual(decoded["operator_id"], "LAB-OPERATOR-05")

    def test_rejects_unframed_or_truncated_data(self):
        self.assertEqual(parse_remote_id_service_data(b"\x01" * 27), {})
        self.assertEqual(parse_remote_id_service_data(b"\x0d\x01\x12"), {})


if __name__ == "__main__":
    unittest.main()
