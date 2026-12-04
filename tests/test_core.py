from __future__ import annotations

from pathlib import Path

from codec import backoff_delays, decode_text, mask_serial
from identify import NOT_CONFIRMED, classify
from models import ScanResult


def test_text_decoding_and_serial_masking() -> None:
    assert decode_text(b"Segway\x00") == "Segway"
    assert decode_text(b"\xff\x00") is None
    assert mask_serial("ABC12345") == "****2345"


def test_reconnect_backoff_caps_at_sixty_seconds() -> None:
    delays = backoff_delays()
    assert [next(delays) for _ in range(8)] == [2, 4, 8, 15, 30, 60, 60, 60]


def test_name_hint_does_not_confirm_gt3d() -> None:
    identity = classify("Segway GT3")
    assert identity.gt3d == NOT_CONFIRMED


def test_scan_result_keeps_discovered_ble_device() -> None:
    discovered_device = object()
    result = ScanResult("device-id", "scooter", -55, device=discovered_device)
    assert result.device is discovered_device


def test_ble_transport_contains_no_gatt_write_or_notify_calls() -> None:
    root = Path(__file__).resolve().parents[1]
    for filename in ("ble_client.py", "ble_worker.py"):
        source = (root / filename).read_text(encoding="utf-8")
        assert "write_gatt_char(" not in source
        assert "start_notify(" not in source
        assert "stop_notify(" not in source