# Ninebot GT3D BLE Connector

A Windows desktop app that connects to a Segway-Ninebot scooter over Bluetooth LE.
It builds into one executable, `NinebotGT3D-BLE.exe`, which needs no Python installation.

## What it does

1. **Scans** for nearby BLE devices and lists name, address, signal strength (RSSI) and an identity hint.
2. **Connects** directly to the device you select.
3. **Enumerates** all GATT services and characteristics, with their properties.
4. **Reads** every characteristic that allows reads. That includes the standard Device Information values
   (manufacturer, model number, serial number, hardware, firmware and software revision) and the battery level.
5. **Identifies** the device. A name hint (Ninebot, Segway, GT3) never confirms the GT3D.
    The GT3D is reported as **Confirmed** only when a verified model number is in `identify.py`.
   That table is empty, so the device is currently reported as **Not confirmed**.
6. **Shows live link state**: Idle, Scanning, Connecting, Connected, Reconnecting, Disconnected.
7. **Reconnects automatically** after a link drop. Retries wait 2, 4, 8, 15, 30 and then 60 seconds
   until you press Disconnect.
    On Windows, the app connects using the exact BLE device object returned by the scan instead of
    reconnecting from the displayed address. This is more reliable for Windows BLE device identifiers.
8. **Logs every BLE step** to the on-screen log and to `%USERPROFILE%\NinebotGT3D\logs\`:
   scan results, connection attempts, each GATT read with its UUID and value, and errors.
   Serial numbers are masked in the log and on screen unless you tick "Show serial number".
9. **Manual reads**: re-read all readable values, or read one selected characteristic.

## What it deliberately does not do

- It never writes to the scooter. The code makes no characteristic writes, no notification subscriptions
  and sends no Ninebot command frames. `tests/test_core.py` checks this read-only boundary.
- No firmware reading from files, no firmware analysis, no parameter editing, no flashing, no key handling.
- No authentication analysis and no unlock. Those are separate modules and are not part of this application.

## Build the .exe (Windows 10/11)

1. Install Python 3.12 or newer from python.org and tick "Add python.exe to PATH".
2. Open this folder and double-click `build.bat`, or run it from a Command Prompt.
3. The script creates a virtual environment, installs the requirements, runs the tests and builds.
4. The result is `dist\NinebotGT3D-BLE.exe`. Copy it anywhere.

## Run from source

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Run the tests

```bat
python -m pytest
```

## iPhone / AltStore version

A separate native iOS read-only app and GitHub-hosted macOS build workflow are in [ios/README.md](ios/README.md).
You do not need a Mac locally, but you will need a public GitHub repository to publish a source URL and IPA release.

## Download website

The responsive download landing page is in [site/index.html](site/index.html). It has an AltStore Classic source link, a Windows `.exe` release link, and a [Bluefy Web Bluetooth client](site/bluefy/index.html). The native IPA is not compatible with AltStore PAL because it is not notarized. GitHub Pages deployment and release workflows are provided; setup instructions are in [site/README.md](site/README.md).

## Before the first connection

- Turn the scooter on and keep it within a few metres of the PC.
- Close the Segway-Ninebot app on your phone. Many scooters accept only one Bluetooth connection at a time.
- Scan, select the scooter, then click **Connect**.

## Known limits

- **Not guaranteed to connect to every scooter or PC.** BLE behavior depends on Windows Bluetooth drivers,
  permissions, range, scooter state, and whether another app already owns the connection. The app uses the
  scanned device object and retries, but must still be verified with the actual scooter and Windows adapter.
- **The .exe has not been built yet.** `build.bat` must be run on Windows. If PyInstaller fails, the error message
  identifies the problem, for example a missing winrt module.
- **GT3D identification is not confirmed.** The app cannot identify the GT3D from the name alone, and it does
  not guess model identifiers. Entries can be added to `VERIFIED_GT3D_MODEL_IDENTIFIERS` in `identify.py` only from a
  documented source tested on a real GT3D.
- **Only standard GATT is interpreted.** Proprietary characteristics appear with raw hex values and are not decoded.
- **Windows-specific behaviour.** Some characteristics may require pairing. Reads that fail are shown and logged,
  and the app keeps going.
