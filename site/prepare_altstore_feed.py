"""Fill the AltStore source template from this repo's latest public IPA release."""

from __future__ import annotations

import argparse
import io
import json
import plistlib
import urllib.error
import urllib.request
import zipfile
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repository", required=True, help="GitHub owner/repository")
    parser.add_argument("--base-url", required=True, help="Published GitHub Pages base URL")
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    template = args.template.read_text(encoding="utf-8")
    source = json.loads(
        template.replace("OWNER/REPOSITORY", args.repository)
        .replace("__SITE_BASE_URL__", args.base_url.rstrip("/"))
    )

    request = urllib.request.Request(
        f"https://api.github.com/repos/{args.repository}/releases/latest",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "NinebotGT3D-site"},
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            release = json.load(response)
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError):
        release = None

    ipa = None
    if release is not None:
        ipa = next(
            (asset for asset in release.get("assets", []) if asset["name"] == "NinebotGT3D.ipa"),
            None,
        )

    if ipa is None:
        source["apps"][0]["versions"] = []
    else:
        with urllib.request.urlopen(ipa["browser_download_url"], timeout=30) as response:
            archive_data = response.read()
        with zipfile.ZipFile(io.BytesIO(archive_data)) as archive:
            info_path = next(
                name for name in archive.namelist()
                if name.startswith("Payload/") and name.endswith(".app/Info.plist")
            )
            app_info = plistlib.loads(archive.read(info_path))
        app = source["apps"][0]
        if app_info["CFBundleIdentifier"] != app["bundleIdentifier"]:
            raise ValueError("IPA bundle identifier does not match the AltStore source")
        app["versions"] = [
            {
                "version": app_info["CFBundleShortVersionString"],
                "buildVersion": app_info["CFBundleVersion"],
                "date": release["published_at"],
                "downloadURL": ipa["browser_download_url"],
                "size": ipa["size"],
                "minOSVersion": app_info.get("MinimumOSVersion", "16.0"),
                "localizedDescription": "Read-only BLE connector release.",
            }
        ]

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(source, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
