"""Ninebot GT3D BLE connector: PySide6 interface.

Start with `python main.py`, or run the built NinebotGT3D-BLE.exe.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import logging_setup
from ble_worker import BleWorker, Event
from codec import (
    BATTERY_LEVEL_UUID,
    FIRMWARE_REVISION_UUID,
    HARDWARE_REVISION_UUID,
    MANUFACTURER_UUID,
    MODEL_NUMBER_UUID,
    SERIAL_NUMBER_UUID,
    SOFTWARE_REVISION_UUID,
    decode_text,
    display_value,
    standard_name,
)
from identify import classify
from models import CharacteristicEntry, GattSnapshot, ScanResult

SCAN_SECONDS = 8.0
TONE = {"idle": "#9aa3ad", "busy": "#d8b04a", "ok": "#4caf7a"}

# (key, characteristic uuid, label) for the device panel
DEVICE_FIELDS = (
    ("battery", BATTERY_LEVEL_UUID, "Battery"),
    ("serial", SERIAL_NUMBER_UUID, "Serial number"),
    ("manufacturer", MANUFACTURER_UUID, "Manufacturer"),
    ("model", MODEL_NUMBER_UUID, "Model number"),
    ("hardware", HARDWARE_REVISION_UUID, "Hardware revision"),
    ("firmware", FIRMWARE_REVISION_UUID, "Firmware revision"),
    ("software", SOFTWARE_REVISION_UUID, "Software revision"),
)

DARK_QSS = """
QMainWindow, QWidget { background: #14161a; color: #e6e8eb; font-family: 'Segoe UI'; font-size: 10pt; }
QGroupBox { border: 1px solid #2a2e35; border-radius: 8px; margin-top: 14px; padding: 12px 10px 10px 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #9aa3ad; }
QPushButton { background: #22563f; border: none; border-radius: 6px; padding: 7px 14px; color: #ffffff; }
QPushButton:hover { background: #2b6b4f; }
QPushButton:disabled { background: #2a2e35; color: #6b737c; }
QTableWidget, QPlainTextEdit { background: #1b1e23; border: 1px solid #2a2e35; border-radius: 6px; gridline-color: #2a2e35; }
QHeaderView::section { background: #20242b; color: #9aa3ad; border: none; padding: 4px; }
QTableWidget::item:selected { background: #2b6b4f; color: #ffffff; }
QLabel#value { color: #ffffff; font-weight: 600; }
QLabel#muted { color: #9aa3ad; }
"""


class Bridge(QObject):
    """Carries worker events and log lines from background threads to the UI thread."""

    event = Signal(object)
    log_line = Signal(str)


class QtLogHandler(logging.Handler):
    def __init__(self, bridge: Bridge) -> None:
        super().__init__()
        self._bridge = bridge

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._bridge.log_line.emit(self.format(record))
        except RuntimeError:  # the bridge is gone during shutdown
            pass


class MainWindow(QMainWindow):
    def __init__(self, bridge: Bridge, worker: BleWorker, log_path: Path) -> None:
        super().__init__()
        self.setWindowTitle("Ninebot GT3D BLE Connector")
        self.resize(1280, 820)

        self._worker = worker
        self._log_path = log_path
        self._scanning = False
        self._session_active = False
        self._link_up = False
        self._pending_name = ""
        self._snapshot: GattSnapshot | None = None
        self._device_rows: dict[str, int] = {}
        self._values: dict[str, QLabel] = {}

        bridge.event.connect(self._on_event)
        bridge.log_line.connect(self._append_log)

        # Status row
        self.state_label = QLabel("Disconnected")
        self.detail_label = QLabel("Scan to find the scooter, select it, then connect.")
        self.detail_label.setObjectName("muted")
        self.detail_label.setWordWrap(True)
        status_row = QHBoxLayout()
        status_row.addWidget(self.state_label)
        status_row.addWidget(self.detail_label, 1)

        # 1. Discovery
        self.scan_btn = QPushButton(f"Scan ({SCAN_SECONDS:.0f} s)")
        self.scan_btn.clicked.connect(self._on_scan)
        self.device_table = QTableWidget(0, 4)
        self.device_table.setHorizontalHeaderLabels(["Name", "Address", "RSSI", "Identity hint"])
        self._setup_table(self.device_table)
        self.device_table.itemSelectionChanged.connect(self._update_buttons)
        self.connect_btn = QPushButton("Connect")
        self.connect_btn.clicked.connect(self._on_connect)
        self.disconnect_btn = QPushButton("Disconnect")
        self.disconnect_btn.clicked.connect(self._on_disconnect)
        discovery = QGroupBox("1. Discover")
        d_layout = QVBoxLayout(discovery)
        d_layout.addWidget(self.scan_btn)
        d_layout.addWidget(self.device_table, 1)
        conn_row = QHBoxLayout()
        conn_row.addWidget(self.connect_btn)
        conn_row.addWidget(self.disconnect_btn)
        d_layout.addLayout(conn_row)

        # 2. Device panel
        identity = QGroupBox("2. Device")
        form = QFormLayout(identity)
        for key, title in (("name", "Name"), ("address", "Address"), ("family", "Identity hint"),
                           ("gt3d", "GT3D status"), ("reasons", "Why")):
            self._field(form, key, title)
        self.reveal = QCheckBox("Show serial number on screen")
        self.reveal.toggled.connect(self._refresh_identity)
        for key, _uuid, title in DEVICE_FIELDS:
            self._field(form, key, title)
            if key == "serial":
                form.addRow("", self.reveal)

        # 3. GATT table
        gatt_box = QGroupBox("3. GATT services and characteristics")
        g_layout = QVBoxLayout(gatt_box)
        self.gatt_table = QTableWidget(0, 5)
        self.gatt_table.setHorizontalHeaderLabels(["Service", "Characteristic", "Standard name", "Properties", "Value"])
        self._setup_table(self.gatt_table)
        self.gatt_table.itemSelectionChanged.connect(self._update_buttons)
        self.refresh_btn = QPushButton("Re-read all readable values")
        self.refresh_btn.clicked.connect(self._on_refresh)
        self.read_btn = QPushButton("Read selected characteristic")
        self.read_btn.clicked.connect(self._on_read_selected)
        g_row = QHBoxLayout()
        g_row.addWidget(self.refresh_btn)
        g_row.addWidget(self.read_btn)
        g_layout.addWidget(self.gatt_table, 1)
        g_layout.addLayout(g_row)

        # 4. Log
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(5000)
        log_box = QGroupBox("4. BLE communication log")
        l_layout = QVBoxLayout(log_box)
        l_layout.addWidget(self.log_view)
        open_logs_btn = QPushButton("Open log folder")
        open_logs_btn.clicked.connect(self._on_open_logs)
        l_layout.addWidget(open_logs_btn, 0, Qt.AlignmentFlag.AlignRight)

        right = QVBoxLayout()
        right.addWidget(identity)
        right.addWidget(gatt_box, 1)
        top = QHBoxLayout()
        top.addWidget(discovery, 1)
        top.addLayout(right, 2)

        root = QVBoxLayout()
        root.addLayout(status_row)
        root.addLayout(top, 3)
        root.addWidget(log_box, 2)
        container = QWidget()
        container.setLayout(root)
        self.setCentralWidget(container)
        self._update_buttons()

    # ----- layout helpers ---------------------------------------------------

    @staticmethod
    def _setup_table(table: QTableWidget) -> None:
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)

    def _field(self, form: QFormLayout, key: str, title: str) -> None:
        label = QLabel("—")
        label.setObjectName("value")
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        form.addRow(title, label)
        self._values[key] = label

    def _set_state(self, text: str, tone: str, detail: str) -> None:
        self.state_label.setText(text)
        self.state_label.setStyleSheet(f"color: {TONE[tone]}; font-size: 13pt; font-weight: 700;")
        self.detail_label.setText(detail)

    def _update_buttons(self, *_args: object) -> None:
        has_device = self._selected_result() is not None
        self.scan_btn.setEnabled(not self._scanning and not self._session_active)
        self.connect_btn.setEnabled(has_device and not self._scanning and not self._session_active)
        self.disconnect_btn.setEnabled(self._session_active)
        self.refresh_btn.setEnabled(self._link_up)
        self.read_btn.setEnabled(self._link_up and self._selected_readable_uuid() is not None)

    # ----- user actions -----------------------------------------------------

    def _on_scan(self, *_args: object) -> None:
        self.device_table.setRowCount(0)
        self._device_rows.clear()
        self._worker.scan(SCAN_SECONDS)

    def _on_connect(self, *_args: object) -> None:
        result = self._selected_result()
        if result is None:
            return
        self._pending_name = result.name
        self._clear_device_views()
        self._worker.connect(result)

    def _on_disconnect(self, *_args: object) -> None:
        self._worker.disconnect()

    def _on_refresh(self, *_args: object) -> None:
        self._worker.refresh()

    def _on_read_selected(self, *_args: object) -> None:
        uuid = self._selected_readable_uuid()
        if uuid:
            self._worker.read_characteristic(uuid)

    def _on_open_logs(self, *_args: object) -> None:
        folder = self._log_path.parent
        if hasattr(os, "startfile"):
            os.startfile(folder)
        else:
            self._append_log(f"Log folder: {folder}")

    def closeEvent(self, event: QCloseEvent) -> None:
        self._worker.shutdown()
        super().closeEvent(event)

    # ----- events from the worker -------------------------------------------

    def _on_event(self, ev: Event) -> None:
        kind, payload = ev.kind, ev.payload
        if kind == "scanning":
            self._scanning = True
            self._set_state("Scanning", "busy", f"Listening for advertisements for {payload:.0f} s")
        elif kind == "device":
            self._upsert_device(payload)
        elif kind == "scan_done":
            self._scanning = False
            for result in payload:
                self._upsert_device(result)
            self._set_state("Idle", "idle", f"Scan finished: {len(payload)} device(s) seen")
        elif kind == "connecting":
            self._session_active = True
            self._link_up = False
            self._values["name"].setText(self._pending_name or "(no name)")
            self._values["address"].setText(str(payload))
            self._set_state("Connecting", "busy", f"Connecting to {payload}")
        elif kind == "connected":
            self._link_up = True
            self._set_state("Connected", "ok", f"Link up to {payload}. Reading GATT data…")
        elif kind == "snapshot":
            self._snapshot = payload
            self._render_gatt(payload)
            self._refresh_identity()
            self._set_state("Connected", "ok",
                            f"Link up. {len(payload.characteristics)} characteristic(s) enumerated.")
        elif kind == "battery":
            self._on_battery(payload)
        elif kind == "characteristic":
            self._on_characteristic(*payload)
        elif kind == "reconnecting":
            self._link_up = False
            self._set_state("Reconnecting", "busy", f"Link lost. Next attempt in {payload} s.")
        elif kind == "disconnected":
            self._session_active = False
            self._link_up = False
            self._set_state("Disconnected", "idle", f"Session with {payload} ended.")
        elif kind == "error":
            self.detail_label.setText(f"Error: {payload}")
        self._update_buttons()

    # ----- rendering --------------------------------------------------------

    def _clear_device_views(self) -> None:
        self._snapshot = None
        for label in self._values.values():
            label.setText("—")
        self.gatt_table.setRowCount(0)

    def _entry_text(self, snap: GattSnapshot, uuid: str) -> str:
        entry = snap.find(uuid)
        if entry is None:
            return "not exposed by device"
        if entry.raw is None:
            return f"not available ({entry.error or 'not readable'})"
        if uuid == SERIAL_NUMBER_UUID and self.reveal.isChecked():
            return decode_text(entry.raw) or display_value(uuid, entry.raw)
        return display_value(uuid, entry.raw)

    def _refresh_identity(self, *_args: object) -> None:
        snap = self._snapshot
        if snap is None:
            return
        for key, uuid, _title in DEVICE_FIELDS:
            self._values[key].setText(self._entry_text(snap, uuid))
        model_entry = snap.find(MODEL_NUMBER_UUID)
        model = decode_text(model_entry.raw) if model_entry is not None and model_entry.raw else None
        identity = classify(self._pending_name, model)
        self._values["family"].setText(identity.family)
        self._values["gt3d"].setText(identity.gt3d)
        self._values["reasons"].setText("\n".join(identity.reasons))

    def _on_battery(self, level: int) -> None:
        if self._snapshot is not None:
            entry = self._snapshot.find(BATTERY_LEVEL_UUID)
            if entry is not None:
                entry.raw = bytes([level])
                entry.error = None
        self._values["battery"].setText(f"{level} %")

    def _on_characteristic(self, uuid: str, raw: bytes) -> None:
        if self._snapshot is not None:
            entry = self._snapshot.find(uuid)
            if entry is not None:
                entry.raw = raw
                entry.error = None
        for row in range(self.gatt_table.rowCount()):
            uuid_item = self.gatt_table.item(row, 1)
            if uuid_item is not None and uuid_item.data(Qt.ItemDataRole.UserRole) == uuid:
                self.gatt_table.setItem(row, 4, QTableWidgetItem(display_value(uuid, raw)))
                break
        self._refresh_identity()

    def _render_gatt(self, snap: GattSnapshot) -> None:
        self.gatt_table.setRowCount(0)
        for entry in snap.characteristics:
            self._add_gatt_row(entry)

    def _add_gatt_row(self, entry: CharacteristicEntry) -> None:
        row = self.gatt_table.rowCount()
        self.gatt_table.insertRow(row)

        uuid_item = QTableWidgetItem(entry.uuid)
        uuid_item.setData(Qt.ItemDataRole.UserRole, entry.uuid)
        props_item = QTableWidgetItem(", ".join(entry.properties))
        props_item.setData(Qt.ItemDataRole.UserRole, "read" in entry.properties)

        if entry.raw is not None:
            value = display_value(entry.uuid, entry.raw)
        elif entry.error:
            value = f"error: {entry.error}"
        else:
            value = "(not readable)"

        self.gatt_table.setItem(row, 0, QTableWidgetItem(entry.service_uuid))
        self.gatt_table.setItem(row, 1, uuid_item)
        self.gatt_table.setItem(row, 2, QTableWidgetItem(standard_name(entry.uuid) or "vendor-specific"))
        self.gatt_table.setItem(row, 3, props_item)
        self.gatt_table.setItem(row, 4, QTableWidgetItem(value))

    def _upsert_device(self, result: ScanResult) -> None:
        row = self._device_rows.get(result.address)
        if row is None:
            row = self.device_table.rowCount()
            self.device_table.insertRow(row)
            self._device_rows[result.address] = row
        name_item = QTableWidgetItem(result.name or "(no name)")
        name_item.setData(Qt.ItemDataRole.UserRole, result)
        self.device_table.setItem(row, 0, name_item)
        self.device_table.setItem(row, 1, QTableWidgetItem(result.address))
        rssi_text = f"{result.rssi} dBm" if result.rssi is not None else "n/a"
        self.device_table.setItem(row, 2, QTableWidgetItem(rssi_text))
        self.device_table.setItem(row, 3, QTableWidgetItem(classify(result.name).family))

    def _selected_result(self) -> ScanResult | None:
        row = self.device_table.currentRow()
        if row < 0:
            return None
        item = self.device_table.item(row, 0)
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def _selected_readable_uuid(self) -> str | None:
        row = self.gatt_table.currentRow()
        if row < 0:
            return None
        uuid_item = self.gatt_table.item(row, 1)
        props_item = self.gatt_table.item(row, 3)
        if uuid_item is None or props_item is None or not props_item.data(Qt.ItemDataRole.UserRole):
            return None
        return uuid_item.data(Qt.ItemDataRole.UserRole)

    def _append_log(self, line: str) -> None:
        self.log_view.appendPlainText(line)


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyleSheet(DARK_QSS)
    bridge = Bridge()
    log_path = logging_setup.configure(QtLogHandler(bridge))
    worker = BleWorker(sink=bridge.event.emit)
    window = MainWindow(bridge, worker, log_path)
    window.show()
    logging.getLogger("ninebot").info("Started. Session log: %s", log_path)
    return app.exec()
