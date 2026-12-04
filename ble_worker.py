"""Background BLE worker: scan, connect, live state, reads and automatic reconnect.

One asyncio loop runs in a dedicated thread, so the Qt interface never blocks.
The worker issues read operations only. Events go to a sink callable.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import logging
import threading
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any

from bleak import BleakClient

import ble_client
from codec import BATTERY_LEVEL_UUID, backoff_delays, describe_error, display_value
from models import GattSnapshot, ScanResult

log = logging.getLogger("ninebot.ble")

CONNECT_TIMEOUT = 15.0
BATTERY_POLL_SECONDS = 30


@dataclass
class Event:
    kind: str
    payload: Any = None


class BleWorker:
    def __init__(self, sink: Callable[[Event], None]) -> None:
        self._sink = sink
        self._loop = asyncio.new_event_loop()
        self._gatt_lock: asyncio.Lock | None = None
        self._client: BleakClient | None = None
        self._snapshot: GattSnapshot | None = None
        self._stop_event: asyncio.Event | None = None
        self._session: concurrent.futures.Future | None = None
        self._scanning = False
        self._has_battery = False
        self._thread = threading.Thread(target=self._run_loop, name="ble-worker", daemon=True)
        self._thread.start()

    # ---- called from the UI thread ----------------------------------------

    def scan(self, seconds: float = 8.0) -> None:
        self._submit(self._scan(seconds))

    def connect(self, result: ScanResult) -> None:
        if self._session is not None and not self._session.done():
            log.warning("Already connected or reconnecting. Disconnect first.")
            return
        self._session = self._submit(self._session_loop(result))

    def disconnect(self) -> None:
        self._loop.call_soon_threadsafe(self._request_stop)

    def refresh(self) -> None:
        self._submit(self._refresh())

    def read_characteristic(self, uuid: str) -> None:
        self._submit(self._read_one(uuid))

    def shutdown(self) -> None:
        if not self._loop.is_running():
            return
        self.disconnect()
        session = self._session
        if session is not None and not session.done():
            try:
                session.result(timeout=2.5)
            except concurrent.futures.TimeoutError:
                # Do not leave an in-progress connection coroutine holding the
                # adapter open after the window closes.
                session.cancel()
                try:
                    session.result(timeout=2.0)
                except (concurrent.futures.CancelledError, concurrent.futures.TimeoutError):
                    pass
            except Exception:
                log.debug("BLE session ended during shutdown", exc_info=True)
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=2.0)

    # ---- internals (run on the BLE loop thread) ---------------------------

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._gatt_lock = asyncio.Lock()
        self._loop.run_forever()

    def _submit(self, coro: Coroutine[Any, Any, Any]) -> concurrent.futures.Future:
        return asyncio.run_coroutine_threadsafe(coro, self._loop)

    def _emit(self, kind: str, payload: Any = None) -> None:
        try:
            self._sink(Event(kind, payload))
        except Exception:
            log.exception("Event sink failed for '%s'", kind)

    def _request_stop(self) -> None:
        if self._stop_event is not None:
            log.info("Disconnect requested by user")
            self._stop_event.set()

    async def _scan(self, seconds: float) -> None:
        if self._session is not None and not self._session.done():
            log.warning("Disconnect before scanning")
            self._emit("error", "Disconnect before scanning.")
            return
        if self._client is not None:
            self._emit("error", "Wait for the current connection attempt to finish before scanning.")
            return
        if self._scanning:
            return
        self._scanning = True
        self._emit("scanning", seconds)
        try:
            results = await ble_client.scan(seconds, on_device=lambda r: self._emit("device", r))
            self._emit("scan_done", results)
        except Exception as exc:
            log.error("Scan failed: %s", describe_error(exc))
            self._emit("error", f"Scan failed: {describe_error(exc)}")
        finally:
            self._scanning = False

    async def _session_loop(self, result: ScanResult) -> None:
        address = result.address
        name = result.name
        if self._scanning:
            self._emit("error", "Wait for scanning to finish before connecting.")
            self._emit("disconnected", address)
            return
        stop = asyncio.Event()
        self._stop_event = stop
        delays = backoff_delays()
        try:
            while not stop.is_set():
                linked = False
                try:
                    linked = await self._connect_once(result, stop)
                except Exception as exc:
                    log.error("Connection to %s failed: %s", address, describe_error(exc))
                    self._emit("error", f"Connection failed: {describe_error(exc)}")
                if stop.is_set():
                    break
                if linked:
                    delays = backoff_delays()
                delay = next(delays)
                log.info("Retrying connection to %s in %d s", address, delay)
                self._emit("reconnecting", delay)
                try:
                    await asyncio.wait_for(stop.wait(), timeout=delay)
                except asyncio.TimeoutError:
                    pass
        finally:
            self._stop_event = None
            self._client = None
            self._snapshot = None
            self._has_battery = False
            log.info("Session with %s ended", address)
            self._emit("disconnected", address)

    async def _connect_once(self, result: ScanResult, stop: asyncio.Event) -> bool:
        """One connection. Returns True if the link was established, then held until it dropped."""
        address = result.address
        link_lost = asyncio.Event()
        loop = self._loop

        def on_disconnect(_client: BleakClient) -> None:
            loop.call_soon_threadsafe(link_lost.set)

        log.info("Connecting to %s (%s)", address, result.name or "no name")
        self._emit("connecting", address)
        # Passing the BLEDevice returned by scanning is important on Windows:
        # its backend-specific identifier is more reliable than resolving an
        # address string again (and some Windows identifiers are not MACs).
        target = result.device if result.device is not None else address
        target_kind = "scanned BLE device object" if result.device is not None else "address fallback"
        log.info("Connection target: %s", target_kind)
        client = BleakClient(target, disconnected_callback=on_disconnect, timeout=CONNECT_TIMEOUT)
        try:
            await client.connect()
            if not client.is_connected:
                raise ConnectionError("Bleak returned from connect without an active GATT link")
            self._client = client
            log.info("GATT link established with %s", address)
            self._emit("connected", address)
            self._snapshot = await self._read_all(client)
            self._emit("snapshot", self._snapshot)
            self._has_battery = self._snapshot.find(BATTERY_LEVEL_UUID) is not None
            await self._hold(client, link_lost, stop)
            return True
        finally:
            self._client = None
            if client.is_connected:
                try:
                    await client.disconnect()
                except Exception as exc:
                    log.warning("Clean disconnect failed: %s", describe_error(exc))
            log.info("Link to %s closed", address)

    async def _hold(self, client: BleakClient, link_lost: asyncio.Event, stop: asyncio.Event) -> None:
        elapsed = 0.0
        while True:
            if stop.is_set():
                return
            if link_lost.is_set() or not client.is_connected:
                log.warning("Link dropped unexpectedly")
                return
            await asyncio.sleep(1.0)
            elapsed += 1.0
            if self._has_battery and elapsed >= BATTERY_POLL_SECONDS:
                elapsed = 0.0
                await self._poll_battery(client)

    async def _read_all(self, client: BleakClient) -> GattSnapshot:
        assert self._gatt_lock is not None
        async with self._gatt_lock:
            return await ble_client.read_snapshot(client)

    async def _poll_battery(self, client: BleakClient) -> None:
        assert self._gatt_lock is not None
        try:
            async with self._gatt_lock:
                level = await ble_client.read_battery(client)
        except Exception as exc:
            log.warning("Battery read failed: %s", describe_error(exc))
            return
        self._emit("battery", level)

    async def _refresh(self) -> None:
        client = self._client
        if client is None or not client.is_connected:
            log.warning("Re-read requested, but no device is connected")
            return
        try:
            self._snapshot = await self._read_all(client)
        except Exception as exc:
            log.warning("Re-read failed: %s", describe_error(exc))
            return
        self._has_battery = self._snapshot.find(BATTERY_LEVEL_UUID) is not None
        self._emit("snapshot", self._snapshot)

    async def _read_one(self, uuid: str) -> None:
        assert self._gatt_lock is not None
        client = self._client
        snapshot = self._snapshot
        if client is None or not client.is_connected or snapshot is None:
            log.warning("Read requested, but no device is connected")
            return
        entry = snapshot.find(uuid)
        if entry is None or "read" not in entry.properties:
            log.warning("%s is not a readable characteristic on this device", uuid)
            return
        try:
            async with self._gatt_lock:
                raw = await ble_client.read_value(client, entry.uuid)
        except Exception as exc:
            log.warning("READ %s failed: %s", entry.uuid, describe_error(exc))
            return
        log.info("READ %s (manual) = %s", entry.uuid, display_value(entry.uuid, raw))
        self._emit("characteristic", (entry.uuid, raw))
