"""Check the vendor Stable feed without downloading or installing Desktop."""
import json
import os
import re
from urllib.request import urlopen

FEED = "https://downloads.griptapenodes.com/stable/releases.win-x64-stable.json"
REVIEWED_SHA256 = {
    "0.34.0": "9b89b999c18a409580e9cf08e15296712220b62e82bf40c58ed74c26947c6f02",
    "0.35.0": "963117794d0d9766a04660c966553a2aba1615d080d77c9df70143a44c72a687",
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
        message = f"Desktop {latest} requires compatibility review before a Desktop upgrade."
        if os.environ.get("GITHUB_EVENT_NAME") == "schedule":
            raise SystemExit(message)
        print(f"::notice title=Unreviewed Windows Desktop Stable::{message}")
