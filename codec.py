"""Pure helpers: value decoding, serial masking, standard UUID names, backoff.

No Bluetooth imports here, so this module can be tested on any machine.
"""

from __future__ import annotations

from collections.abc import Iterator

# Bluetooth SIG standard identifiers (Device Information and Battery services).
BATTERY_LEVEL_UUID = "00002a19-0000-1000-8000-00805f9b34fb"
MANUFACTURER_UUID = "00002a29-0000-1000-8000-00805f9b34fb"
MODEL_NUMBER_UUID = "00002a24-0000-1000-8000-00805f9b34fb"
SERIAL_NUMBER_UUID = "00002a25-0000-1000-8000-00805f9b34fb"
HARDWARE_REVISION_UUID = "00002a27-0000-1000-8000-00805f9b34fb"
FIRMWARE_REVISION_UUID = "00002a26-0000-1000-8000-00805f9b34fb"
SOFTWARE_REVISION_UUID = "00002a28-0000-1000-8000-00805f9b34fb"

STANDARD_NAMES: dict[str, str] = {
    BATTERY_LEVEL_UUID: "Battery Level",
    MANUFACTURER_UUID: "Manufacturer Name String",
    MODEL_NUMBER_UUID: "Model Number String",
    SERIAL_NUMBER_UUID: "Serial Number String",
    HARDWARE_REVISION_UUID: "Hardware Revision String",
    FIRMWARE_REVISION_UUID: "Firmware Revision String",
    SOFTWARE_REVISION_UUID: "Software Revision String",
}

# Seconds between reconnect attempts. The last value repeats until the user stops.
BACKOFF_SECONDS = (2, 4, 8, 15, 30, 60)


def standard_name(uuid: str) -> str:
    return STANDARD_NAMES.get(uuid.lower(), "")


def decode_text(raw: bytes) -> str | None:
    """Return the value as ASCII text if every byte is printable, otherwise None."""
    trimmed = raw.rstrip(b"\x00")
    if trimmed and all(0x20 <= b <= 0x7E for b in trimmed):
        return trimmed.decode("ascii")
    return None


def mask_serial(serial: str | None, visible: int = 4) -> str:
    """Hide all but the last `visible` characters."""
    if not serial:
        return "—"
    if len(serial) <= visible:
        return "*" * len(serial)
    return "*" * (len(serial) - visible) + serial[-visible:]


def display_value(uuid: str, raw: bytes) -> str:
    """Log and UI form of a value. Serial numbers are always masked."""
    key = uuid.lower()
    if not raw:
        return "(empty)"
    if key == SERIAL_NUMBER_UUID:
        text = decode_text(raw)
        return mask_serial(text) if text else f"<{len(raw)} bytes, masked>"
    if key == BATTERY_LEVEL_UUID:
        return f"{raw[0]} %"
    text = decode_text(raw)
    return text if text is not None else f"hex {raw.hex(' ')}"


def backoff_delays() -> Iterator[int]:
    """Yield reconnect delays: 2, 4, 8, 15, 30, then 60 seconds forever."""
    index = 0
    while True:
        yield BACKOFF_SECONDS[min(index, len(BACKOFF_SECONDS) - 1)]
        index += 1


def describe_error(exc: BaseException) -> str:
    detail = str(exc).strip() or "no details"
    return f"{type(exc).__name__}: {detail}"
