"""Logging: DEBUG and above to a session file, INFO and above to the UI."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

LOG_DIR = Path.home() / "NinebotGT3D" / "logs"
FORMAT = "%(asctime)s.%(msecs)03d %(levelname)-7s %(name)s: %(message)s"
DATE_FORMAT = "%H:%M:%S"


def configure(ui_handler: logging.Handler | None = None) -> Path:
    """Attach handlers to the app logger and to bleak's logger. Returns the session log path."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    path = LOG_DIR / f"ble-{datetime.now():%Y%m%d-%H%M%S}.log"
    formatter = logging.Formatter(FORMAT, DATE_FORMAT)

    file_handler = logging.FileHandler(path, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    for name in ("ninebot", "bleak"):
        logger = logging.getLogger(name)
        logger.setLevel(logging.DEBUG)
        logger.addHandler(file_handler)

    if ui_handler is not None:
        ui_handler.setLevel(logging.INFO)
        ui_handler.setFormatter(formatter)
        logging.getLogger("ninebot").addHandler(ui_handler)
    return path
