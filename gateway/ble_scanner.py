# ble_scanner.py - Quet va giai ma ban tin Remote ID (ASTM F3411, UUID 0xFFFA)
import asyncio

REMOTE_ID_SERVICE_UUID = "0000fffa-0000-1000-8000-00805f9b34fb"
ODID_MESSAGE_SIZE = 25
ODID_APP_CODE = 0x0D
LATLON_MULT = 1e7
ALT_DIV = 0.5
ALT_ADDER = 1000
SPEED_KNOTS_PER_MPS = 1.0 / 0.514444


def _decode_lat_lon(raw: bytes) -> float:
    return int.from_bytes(raw, "little", signed=True) / LATLON_MULT


def _decode_altitude(raw: bytes) -> float | None:
    encoded = int.from_bytes(raw, "little")
    return encoded * ALT_DIV - ALT_ADDER if encoded else None


def _decode_speed_horizontal(encoded: int, multiplier: int) -> float | None:
    if encoded == 0xFF:
        return None
    speed_mps = encoded * (0.75 if multiplier else 0.25)
    return speed_mps * SPEED_KNOTS_PER_MPS


def _decode_location_message(message: bytes) -> dict:
    if len(message) != ODID_MESSAGE_SIZE or message[0] >> 4 != 0x01:
        return {}

    flags = message[1]
    direction = message[2]
    heading_value = direction + (180 if flags & 0x02 else 0)
    heading = None if heading_value > 359 else heading_value
    speed = _decode_speed_horizontal(message[3], flags & 0x01)
    latitude = _decode_lat_lon(message[5:9])
    longitude = _decode_lat_lon(message[9:13])

    return {
        "msg_type": "Location",
        "latitude": latitude,
        "longitude": longitude,
        "altitude_geod": _decode_altitude(message[15:17]),
        "altitude_agl": (
            _decode_altitude(message[17:19])
            if not (flags & 0x04)
            else None
        ),
        "speed_kn": speed,
        "heading": heading,
        "status": (flags >> 4) & 0x0F,
        "timestamp_s": int.from_bytes(message[21:23], "little") / 10.0,
    }


def _decode_basic_id_message(message: bytes) -> dict:
    if len(message) != ODID_MESSAGE_SIZE or message[0] >> 4 != 0x00:
        return {}
    return {
        "msg_type": "Basic ID",
        "ua_type": message[1] & 0x0F,
        "id_type": message[1] >> 4,
        "uav_id": message[2:22].split(b"\0", 1)[0].decode("ascii", errors="replace"),
    }


def _decode_self_id_message(message: bytes) -> dict:
    if len(message) != ODID_MESSAGE_SIZE or message[0] >> 4 != 0x03:
        return {}
    return {
        "msg_type": "Self-ID",
        "desc_type": message[1],
        "text": message[2:25].split(b"\0", 1)[0].decode("ascii", errors="replace"),
    }


def _decode_system_message(message: bytes) -> dict:
    if len(message) != ODID_MESSAGE_SIZE or message[0] >> 4 != 0x04:
        return {}

    latitude = _decode_lat_lon(message[2:6])
    longitude = _decode_lat_lon(message[6:10])
    altitude_raw = int.from_bytes(message[18:20], "little")
    return {
        "msg_type": "System",
        "operator_latitude": latitude if latitude or longitude else None,
        "operator_longitude": longitude if latitude or longitude else None,
        "operator_altitude_geod": (
            _decode_altitude(message[18:20]) if altitude_raw else None
        ),
    }


def _decode_operator_id_message(message: bytes) -> dict:
    if len(message) != ODID_MESSAGE_SIZE or message[0] >> 4 != 0x05:
        return {}
    return {
        "msg_type": "Operator ID",
        "operator_id": message[2:22].split(b"\0", 1)[0].decode("ascii", errors="replace"),
    }


def parse_remote_id_service_data(raw: bytes) -> dict:
    """Decode this firmware's 0x0D/counter/OpenDroneID service-data payload."""
    if len(raw) < 2 + ODID_MESSAGE_SIZE or raw[0] != ODID_APP_CODE:
        return {}

    message = raw[2:2 + ODID_MESSAGE_SIZE]
    msg_type = message[0] >> 4
    if msg_type == 0x00:
        return _decode_basic_id_message(message)
    if msg_type == 0x01:
        return _decode_location_message(message)
    if msg_type == 0x03:
        return _decode_self_id_message(message)
    if msg_type == 0x04:
        return _decode_system_message(message)
    if msg_type == 0x05:
        return _decode_operator_id_message(message)
    return {"msg_type": f"Type_{msg_type}"}


def _print_parsed(device, rssi, parsed):
    if parsed.get("msg_type") == "Location":
        print(
            f"[BLE-RX] {device.address} | RSSI: {rssi} dBm | "
            f"Lat: {parsed['latitude']:.6f}, Lon: {parsed['longitude']:.6f}, "
            f"Alt: {parsed['altitude_geod'] if parsed['altitude_geod'] is not None else '--'} m, "
            f"Speed: {parsed['speed_kn'] if parsed['speed_kn'] is not None else '--'} kn, "
            f"Heading: {parsed['heading'] if parsed['heading'] is not None else '--'}"
        )
    else:
        print(f"[BLE-RX] {device.address} | RSSI: {rssi} dBm | {parsed}")


async def scan_remote_id_devices(callback=None):
    from bleak import BleakScanner

    print("[BLE] Đang quét Remote ID (ASTM F3411, UUID 0xFFFA)...")

    def detection_callback(device, advertisement_data):
        for uuid, raw in advertisement_data.service_data.items():
            if uuid.lower() not in (REMOTE_ID_SERVICE_UUID, "fffa"):
                continue
            parsed = parse_remote_id_service_data(raw)
            if not parsed:
                continue

            data = {
                "mac": device.address,
                "name": device.name or "OpenDroneID-ESP32",
                "rssi": advertisement_data.rssi,
                "parsed": parsed,
            }
            if callback:
                callback(data)
            else:
                _print_parsed(device, advertisement_data.rssi, parsed)

    scanner = BleakScanner(detection_callback)
    await scanner.start()
    try:
        while True:
            await asyncio.sleep(1)
    finally:
        await scanner.stop()


if __name__ == "__main__":
    try:
        asyncio.run(scan_remote_id_devices())
    except KeyboardInterrupt:
        print("\n[BLE] Đã dừng scan.")
