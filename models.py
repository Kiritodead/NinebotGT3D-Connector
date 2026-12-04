"""Plain data classes shared by the BLE layer and the UI. No Bluetooth imports."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bleak.backends.device import BLEDevice


@dataclass
class ScanResult:
    address: str
    name: str
    rssi: int | None
    service_uuids: list[str] = field(default_factory=list)
    # Keep Bleak's discovered device object: Windows may not connect reliably
    # when BleakClient is given only a MAC/device address.
    device: BLEDevice | None = None


@dataclass
class CharacteristicEntry:
    service_uuid: str
    uuid: str
    properties: list[str]
    raw: bytes | None = None
    error: str | None = None


@dataclass
class GattSnapshot:
    service_uuids: list[str]
    characteristics: list[CharacteristicEntry] = field(default_factory=list)

    def find(self, uuid: str) -> CharacteristicEntry | None:
        wanted = uuid.lower()
        for entry in self.characteristics:
            if entry.uuid == wanted:
                return entry
        return None
