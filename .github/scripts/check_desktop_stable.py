"""Check the vendor Stable feed without downloading or installing Desktop."""
import json
import re
from urllib.request import urlopen

FEED = "https://downloads.griptapenodes.com/stable/releases.win-x64-stable.json"
REVIEWED_SHA256 = {
    "0.32.0": "a5f8a565afdaf2d71aaa877909faf84ba47833790608cf4263cc9f5c8ecd5e04",
    "0.33.0": "e81db7559046b59d32738cd9a7fa30381fdb17dbd5e7183233feea95064b28c6",
}


def check(assets):
    builds = [row for row in assets if row.get("PackageId") == "ai.griptape.nodes.desktop"
              and row.get("Type") == "Full"
              and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", str(row.get("Version")))]
    for version, expected in REVIEWED_SHA256.items():
        hashes = {str(row.get("SHA256", "")).lower() for row in builds if row["Version"] == version}
        if hashes != {expected}:
            raise SystemExit(f"Windows Stable Desktop {version} is missing or its reviewed SHA-256 changed.")
    return max((row["Version"] for row in builds), key=lambda version: tuple(map(int, version.split("."))))


if __name__ == "__main__":
    with urlopen(FEED, timeout=30) as response:
        latest = check(json.load(response)["Assets"])
    print("Verified Windows Desktop Stable distributions", ", ".join(REVIEWED_SHA256))
    if latest not in REVIEWED_SHA256:
        print(f"::notice title=Unreviewed Windows Desktop Stable::Desktop {latest} requires compatibility review before a Desktop upgrade.")
