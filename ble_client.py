"""Bleak operations: scanning, GATT enumeration and reads.

Read-only: this module calls BleakScanner and read_gatt_char. A test checks that
the BLE modules contain no write or notification calls.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable

from bleak import BleakClient, BleakScanner

from codec import BATTERY_LEVEL_UUID, describe_error, display_value, standard_name
from models import CharacteristicEntry, GattSnapshot, ScanResult

log = logging.getLogger("ninebot.ble")

READ_TIMEOUT = 5.0


async def scan(seconds: float, on_device: Callable[[ScanResult], None]) -> list[ScanResult]:
    """Listen to advertisements for `seconds`. Connects to nothing."""
    seen: dict[str, ScanResult] = {}

    def on_advertisement(device, adv) -> None:
        result = ScanResult(
            address=device.address,
            name=adv.local_name or device.name or "",
            rssi=adv.rssi,
            service_uuids=[u.lower() for u in adv.service_uuids],
            device=device,
        )
        if device.address not in seen:
            log.info("Discovered %s '%s', RSSI %s dBm", result.address, result.name or "(no name)", result.rssi)
        seen[device.address] = result
        # Advertisements update RSSI and may reveal the local name after the
        # first packet. Keep the UI's selected device object fresh as well.
        on_device(result)

    async with BleakScanner(detection_callback=on_advertisement):
        await asyncio.sleep(seconds)

    results = sorted(seen.values(), key=lambda r: r.rssi if r.rssi is not None else -999, reverse=True)
    log.info("Scan finished: %d device(s)", len(results))
    return results


async def read_value(client: BleakClient, uuid: str) -> bytes:
    raw = await asyncio.wait_for(client.read_gatt_char(uuid), READ_TIMEOUT)
    return bytes(raw)


async def read_snapshot(client: BleakClient) -> GattSnapshot:
    """List every service and characteristic, then read each one that allows reads."""
    service_uuids: list[str] = []
    entries: list[CharacteristicEntry] = []
    for service in client.services:
        service_uuid = service.uuid.lower()
        service_uuids.append(service_uuid)
        for char in service.characteristics:
            entry = CharacteristicEntry(service_uuid, char.uuid.lower(), sorted(char.properties))
            if "read" in entry.properties:
                try:
                    entry.raw = await read_value(client, entry.uuid)
                    kind = standard_name(entry.uuid) or "vendor-specific"
                    log.info("READ %s (%s) = %s", entry.uuid, kind, display_value(entry.uuid, entry.raw))
                except Exception as exc:
                    entry.error = describe_error(exc)
                    log.warning("READ %s failed: %s", entry.uuid, entry.error)
            else:
                log.debug("%s not readable (properties: %s)", entry.uuid, ", ".join(entry.properties))
            entries.append(entry)
    log.info("Enumerated %d service(s), %d characteristic(s)", len(service_uuids), len(entries))
    return GattSnapshot(service_uuids, entries)


async def read_battery(client: BleakClient) -> int:
    raw = await read_value(client, BATTERY_LEVEL_UUID)
    if not raw:
        raise ValueError("battery characteristic returned no data")
    log.info("READ battery level = %s", display_value(BATTERY_LEVEL_UUID, raw))
    return raw[0]
