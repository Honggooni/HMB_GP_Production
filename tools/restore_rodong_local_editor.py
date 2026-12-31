"""Restore the reviewed Rodong Mart entry after a same-version Editor repair."""
from __future__ import annotations

import argparse
from hashlib import sha256
from importlib.metadata import distribution, version
from pathlib import Path
import os
import subprocess
import tempfile
from typing import NamedTuple


STOCK_BUNDLE = "index-B4peacnU.js"
STOCK_DIGEST = "841b879c94cd6bb18601f5b360daf094508bdfbfa0ec88b830a1caaf0df5871e"
STOCK_ENTRY_DIGEST = "561a68840af19500274dbbb8ef2c46e9ac8a619564e246b8b285137e63569a82"
OVERLAY_DIGEST = "de8ff9d5ee3d615aea8c8625af809f10934cc7cd6c86e9de690e4e6e7f302bbf"
OVERLAY = f"index-hmb-rodong-{OVERLAY_DIGEST[:16]}.js"
STOCK_REF = f"./assets/{STOCK_BUNDLE}".encode("ascii")
STOCK_SCRIPT = b'<script type="module" crossorigin src="' + STOCK_REF + b'"></script>'
PREVIOUS_OVERLAYS = ("index-hmb-rodong-71a2fe5f340687ba.js", "index-hmb-rodong-bab22aebf56f9e49.js", "index-hmb-rodong-1b074f20773f7dd8.js", "index-hmb-rodong-00b05e4e9d896b27.js", "index-hmb-rodong-41ceed4589468b95.js", "index-hmb-rodong-3d3154ee26258c1f.js", "index-hmb-rodong-d7ae10c4e1f1f06c.js", "index-hmb-rodong-f961eb45ea463026.js", "index-hmb-rodong-1ee2ad12c816e225.js", "index-hmb-rodong-3a2abb8b19e64fcf.js", "index-hmb-rodong-5fdfcae906f8b133.js", "index-hmb-rodong-34d6c10701394930.js", "index-hmb-rodong-2e01583c43cc2855.js", "index-hmb-rodong-8d2bb367e252aeb7.js",
                     "index-hmb-rodong-2bcf846ae6211a01.js")


class EditorProfile(NamedTuple):
    bundle: str
    stock_digest: str
    entry_digest: str
    overlay_digest: str

    @property
    def overlay(self):
        return f"index-hmb-rodong-{self.overlay_digest[:16]}.js"

    @property
    def ref(self):
        return f"./assets/{self.bundle}".encode("ascii")


EDITOR_1300 = EditorProfile(STOCK_BUNDLE, STOCK_DIGEST, STOCK_ENTRY_DIGEST, OVERLAY_DIGEST)
EDITOR_1302 = EditorProfile("index-DW0x78hS.js",
    "8433f4e108e2416707c6877354234607aaa2cb8b4e15fe080856fdd656771d17",
    "17312cf62335309843550d34f0b7eedd2ddd8dce0584eb9c116448e202abebc3",
    "a539fc70667417a38ae385e5e6e18bd6986c9343daad594e1e842db037f6fb07")


EDITOR_1303 = EditorProfile("index-Dq4UDcw5.js",
    "b0c4f9d4c8d78243b5f1d505187d1c5e49119854912a2e516be03170590fc4fc",
    "c6e7a5b5b5604ae3fd0330c90570ab4e203884e67d187712bc360538065ef582",
    "351cff2b2f944a1dc114bb7d4c27c0bfe6add1daee9a89c67cc921ac6167b0a7")


EDITOR_1320 = EditorProfile("index-BnKynVUp.js",
    "547cd4cc14430531d96b865d2d45f1263f32b260f0108300acd0f6ed4cd4a1b4",
    "885afee77565b37d5905fc32a09b4017c5d34d9f391e19db9ff0ff7d2a6ffebe",
    "4082b7dbba09ac42aeeffbb7a17d77a90ad516376e485c477145e77ea04c1892")

EDITOR_1330 = EditorProfile("index-C7qo75yz.js",
    "c06b426316c86a235f8e5408f7383422b1c87bc0c6fefb987c530a01917c93a9",
    "6a7b428bd8475914c433ba69f8c742c0bb4777c2f8a1c171436c4a0502f5aa11",
    "f0a480cfab593d39c14ec5634f6408448ce279757300e2cbf204c0208ff822fc")

EDITOR_1350 = EditorProfile("index-z_ZCd69v.js",
    "0d0dd0eb02ca48cc097a401338fabd6f9308e97342c298aacae1d808593a012a",
    "9baab603272e77ea2d314748a6e030cf24d0b79dd7e68b429373c3c091a79079",
    "c44cc1d277fa93d4a7ce61f0d262db58e18d2f1468ed5fe7ba3d2799efcc0c79")


EDITOR_1360 = EditorProfile("index-ClPzKR-f.js",
    "4aea7c639833fbaa7ce14447ae9b94ac8ace6f585b59416a969332971f950ab3",
    "3ca7f4ff128fd516f01427bc6a124dded5bae64079cffab4f9b8ded1ac7e9d30",
    "67226f0006e177ec2f32900efb981d214d1e9222f5d31628405cbf7efb9fff24")


def editor_profile(entry: bytes) -> EditorProfile:
    return next((profile for profile in (EDITOR_1360, EDITOR_1350, EDITOR_1330, EDITOR_1320, EDITOR_1303, EDITOR_1302)
                 if profile.ref in entry), EDITOR_1300)


def entry_for_overlay(stock_entry: bytes, overlay_name: str) -> bytes:
    profile = editor_profile(stock_entry)
    ref = profile.ref
    script = b'<script type="module" crossorigin src="' + ref + b'"></script>'
    if sha256(stock_entry).hexdigest() != profile.entry_digest or stock_entry.count(script) != 1:
        raise ValueError("Editor entry is outside the reviewed profile")
    overlay_ref = f"./assets/{overlay_name}".encode("ascii")
    mapping = b'<script type="importmap">{"imports":{"' + ref + b'":"' + overlay_ref + b'"}}</script>'
    return stock_entry.replace(script, mapping + b"\n    " + script.replace(ref, overlay_ref))


def stock_entry_from_active(entry: bytes, overlay_name: str) -> bytes:
    profile = editor_profile(entry)
    if sha256(entry).hexdigest() == profile.entry_digest:
        return entry
    previous = {
        EDITOR_1360: ("index-hmb-rodong-fc9df4be833cd9eb.js", "index-hmb-rodong-1a3e0b3866eb53e6.js", "index-hmb-rodong-2d4b31551d82c015.js", "index-hmb-rodong-07496ba13d0e8e6b.js", "index-hmb-rodong-e9eea55f58f5e7fa.js", "index-hmb-rodong-e8b066fa68b3103c.js", "index-hmb-rodong-ce0c0778a2bef8af.js"),
        EDITOR_1350: ("index-hmb-rodong-0c97d14ae0000595.js", "index-hmb-rodong-3a858931ae824247.js", "index-hmb-rodong-bd47f10daadfb238.js", "index-hmb-rodong-05d9f4eb8b801bc5.js", "index-hmb-rodong-56e8a230c2499e3d.js", "index-hmb-rodong-e07450da8a0e0466.js", "index-hmb-rodong-38604c9412e17618.js", "index-hmb-rodong-d67d688363d8f7b1.js", "index-hmb-rodong-a2795eda9c202891.js", "index-hmb-rodong-da559d693c7e2eb8.js", "index-hmb-rodong-e89bf9c861b6ad21.js", "index-hmb-rodong-d16cb3b56f8758d0.js", "index-hmb-rodong-b8bb5712ff0ca920.js", "index-hmb-rodong-eddd932499c82f0f.js", "index-hmb-rodong-9207da9be4cc961f.js", "index-hmb-rodong-b33c9da4aa14ce43.js", "index-hmb-rodong-c1f6c754358d63ea.js", "index-hmb-rodong-bb777cd9fa6d4b6b.js"),
        EDITOR_1300: ("index-hmb-rodong-bc27031d06313630.js", "index-hmb-rodong-8156d91830eb38ef.js", "index-hmb-rodong-6fc53a3572a3f725.js", "index-hmb-rodong-36d5fbd500f0d415.js", "index-hmb-rodong-ddc6acad08fc2f42.js", "index-hmb-rodong-d2cd688adc993660.js", "index-hmb-rodong-22ce18aba34868b3.js", "index-hmb-rodong-264d321cc609569d.js", "index-hmb-rodong-8502cc4f2ec851c5.js", "index-hmb-rodong-21ae042a9a9d6060.js", "index-hmb-rodong-a7a58cdf6dcc31b1.js", "index-hmb-rodong-03188f46994943b9.js", "index-hmb-rodong-4db9a8667a20331f.js", "index-hmb-rodong-6b4606a31e928646.js", "index-hmb-rodong-43060d209ff7b92e.js", "index-hmb-rodong-cad4f1905f74c3e8.js", "index-hmb-rodong-a96dd863a5268ef9.js", "index-hmb-rodong-6520db2fe138c84b.js", *PREVIOUS_OVERLAYS, "index-hmb-rodong-355e3f9500e457ae.js"),
        EDITOR_1302: ("index-hmb-rodong-9879cb6a0e3c066a.js", "index-hmb-rodong-90d731f5af4dfdfb.js", "index-hmb-rodong-795b3b6d55b343b2.js", "index-hmb-rodong-c0b1c5e7c6771e32.js", "index-hmb-rodong-87f632fd83eeb2ac.js", "index-hmb-rodong-0683e7de2daab255.js", "index-hmb-rodong-47015c5bf2410fd9.js", "index-hmb-rodong-043ef416b045f748.js", "index-hmb-rodong-4eb3cefceb329fd0.js", "index-hmb-rodong-e28c598a09deae8c.js", "index-hmb-rodong-730e91546587db87.js", "index-hmb-rodong-f2204a7041321be1.js", "index-hmb-rodong-d0358ae0adf48c1e.js", "index-hmb-rodong-dd0e6caaf6c8ba2a.js", "index-hmb-rodong-aa676dc047c1da0c.js", "index-hmb-rodong-a0695269fc01d4b2.js", "index-hmb-rodong-323ed9b1240414cf.js", "index-hmb-rodong-f8584e60977a7313.js", "index-hmb-rodong-a66b4418781b1f85.js", "index-hmb-rodong-ba1b96f56bc3c465.js",),
        EDITOR_1320: ("index-hmb-rodong-10aaa3a40be9ca09.js", "index-hmb-rodong-4b36014701d99920.js", "index-hmb-rodong-d1576daa64a15a7e.js", "index-hmb-rodong-c41e38d44f93eb3b.js", "index-hmb-rodong-c86b34d3815665e4.js", "index-hmb-rodong-7ce9b8f826bef9c1.js", "index-hmb-rodong-59470bb06fd7f80a.js", "index-hmb-rodong-efdecee94766f9f5.js", "index-hmb-rodong-8b04b68b1e6fa37d.js", "index-hmb-rodong-6ac6fc46972d7868.js", "index-hmb-rodong-52999a67f660e652.js", "index-hmb-rodong-b748bbe4d795bc2a.js", "index-hmb-rodong-efb7e1f3536c7121.js", "index-hmb-rodong-4f16b1e92c478bb7.js", "index-hmb-rodong-dc78193103c07c94.js", "index-hmb-rodong-d5658420c94e0c41.js", "index-hmb-rodong-a613412b45908e2a.js", "index-hmb-rodong-119a6916510e365c.js", "index-hmb-rodong-74bc17db683bd39f.js",
                      "index-hmb-rodong-cd8e6758c89ead31.js", "index-hmb-rodong-9a3a6a07efe41529.js", "index-hmb-rodong-b8f6c9b6dfddfda8.js",
                      "index-hmb-rodong-98ddfd8de22c1323.js", "index-hmb-rodong-b594a39dbdbfdd25.js"),
        EDITOR_1330: ("index-hmb-rodong-485353f918bc8de5.js", "index-hmb-rodong-4257346cc80ebb22.js", "index-hmb-rodong-68c70c1f816fead9.js", "index-hmb-rodong-52005b1d42b28d2d.js", "index-hmb-rodong-7376577159962a40.js", "index-hmb-rodong-6053f481fc0cfd89.js", "index-hmb-rodong-6d87003e33aca5ef.js", "index-hmb-rodong-bcb1d205c826e8df.js", "index-hmb-rodong-ca9f62a072cb81bb.js", "index-hmb-rodong-018ca2babd824678.js", "index-hmb-rodong-2f17db08885dfcf7.js", "index-hmb-rodong-e6b5d5d90fc2e946.js", "index-hmb-rodong-81c88f16114020ef.js", "index-hmb-rodong-fca79fa222e88862.js", "index-hmb-rodong-3495f4749e0ef04a.js", "index-hmb-rodong-365b0f77090e8112.js", "index-hmb-rodong-5360d9b4d9a264e4.js", "index-hmb-rodong-5467ff383d8e5b3a.js", "index-hmb-rodong-46d14e13ea680cfc.js",
                      "index-hmb-rodong-fd3fe0bfb86fd23f.js", "index-hmb-rodong-9d3a2e665ed54e22.js"),
        EDITOR_1303: ("index-hmb-rodong-88a0815c6069a1b6.js", "index-hmb-rodong-bd826fc10abcddb1.js", "index-hmb-rodong-61ddf32368d753bb.js", "index-hmb-rodong-aeced351c3963f0b.js", "index-hmb-rodong-90ab5e1464e69c2b.js", "index-hmb-rodong-1a27b33444b1ef61.js", "index-hmb-rodong-8222efb9b3c15cd7.js", "index-hmb-rodong-0a1390d5cab79ed8.js", "index-hmb-rodong-70c5bbe168ef614e.js", "index-hmb-rodong-26d46472a8057ac1.js", "index-hmb-rodong-7ef8c2d8e3ffe9a2.js", "index-hmb-rodong-da826b36da55d752.js", "index-hmb-rodong-3ea8a24881e664ee.js", "index-hmb-rodong-57605ad8fcf6f66e.js", "index-hmb-rodong-196484594708e896.js", "index-hmb-rodong-2ab9d9ef348e691c.js", "index-hmb-rodong-5321ea7b71a735af.js", "index-hmb-rodong-aca8b7a3768a7963.js", "index-hmb-rodong-19ffa1631d33cc31.js", "index-hmb-rodong-38cbcd43a1959b4f.js",),
    }[profile]
    previous_header = {
        EDITOR_1300: "4ad8b08cd96c1b70",
        EDITOR_1302: "aaac7d8ac6bb5d26",
        EDITOR_1303: "b1337af85b2eba45",
        EDITOR_1320: "37404f25fdd86dea",
        EDITOR_1330: "1eff7dce28489041",
        EDITOR_1350: "0d02268806589f55",
    }.get(profile)
    if previous_header:
        previous += (f"index-hmb-rodong-{previous_header}.js",)
    prior_release = {
        EDITOR_1350: "2e58a8a7cb3b3ccf",
        EDITOR_1330: "e0f59be1748750f1",
        EDITOR_1300: "f33a4447356bc7df",
        EDITOR_1302: "311be89fe9c504a5",
        EDITOR_1303: "82077ecd496bcb4b",
        EDITOR_1320: "8e2db249dd42a242",
    }.get(profile)
    if prior_release:
        previous += (f"index-hmb-rodong-{prior_release}.js",)
    prior_basket = {
        EDITOR_1300: "83302c8a4785da4b",
        EDITOR_1302: "5688a1abe74595ab",
        EDITOR_1303: "2999838f2c6f1beb",
        EDITOR_1320: "b4922d936b6c1e6b",
        EDITOR_1330: "65b749889042eb6c",
        EDITOR_1350: "2a3dce07157ed8f5",
    }.get(profile)
    if prior_basket:
        previous += (f"index-hmb-rodong-{prior_basket}.js",)
    prior_artwork = {
        EDITOR_1300: "e70a0086c648a5e9",
        EDITOR_1302: "919b061b74951cb9",
        EDITOR_1303: "16e2f4858fef2fcf",
        EDITOR_1320: "5ab8a2f312ae9f20",
        EDITOR_1330: "22a3a5307ce43463",
        EDITOR_1350: "b14bd4ebe92f533c",
    }.get(profile)
    if prior_artwork:
        previous += (f"index-hmb-rodong-{prior_artwork}.js",)
    if profile == EDITOR_1350:
        previous += ("index-hmb-rodong-f1264c1d558e2f82.js", "index-hmb-rodong-c01b9d7740c14107.js",
                     "index-hmb-rodong-2d04fb13d7d0791a.js", "index-hmb-rodong-d1d1c33fc9a10539.js",
                     "index-hmb-rodong-8e90f9c0f221df87.js", "index-hmb-rodong-e052829d37a5275f.js",
                     "index-hmb-rodong-275eaeace74db9ce.js")
    if profile == EDITOR_1330:
        previous += ("index-hmb-rodong-d4a62fe3452f2188.js",)
    for name in (overlay_name, *previous):
        overlay_ref = f"./assets/{name}".encode("ascii")
        ref = profile.ref
        mapping = b'<script type="importmap">{"imports":{"' + ref + b'":"' + overlay_ref + b'"}}</script>\n    '
        stock = entry.replace(mapping, b"", 1).replace(b'src="' + overlay_ref + b'"', b'src="' + ref + b'"', 1)
        if sha256(stock).hexdigest() == profile.entry_digest:
            return stock
    raise ValueError("Editor entry is outside the reviewed profile")


def atomic_write(path: Path, data: bytes) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        pending = Path(stream.name)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        os.replace(pending, path)
    finally:
        pending.unlink(missing_ok=True)


def griptape_running() -> bool:
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    bundle = Path(os.environ["LOCALAPPDATA"]) / "ai.griptape.nodes.desktop/current/resources/engine-bundle"
    result = subprocess.run(
        [str(powershell), "-NoProfile", "-NonInteractive", "-Command",
         """$ErrorActionPreference = 'Stop'
$engineBundle = $env:HMB_REPAIR_ENGINE_BUNDLE
$repairPid = [int]$env:HMB_REPAIR_PID
$active = Get-CimInstance Win32_Process -Filter "Name = 'griptape-nodes-desktop.exe' OR Name = 'python.exe' OR Name = 'pythonw.exe'" |
    Where-Object {
        $_.Name -eq 'griptape-nodes-desktop.exe' -or
        ($_.ProcessId -ne $repairPid -and $_.ExecutablePath -and
         $_.ExecutablePath.StartsWith($engineBundle, [StringComparison]::OrdinalIgnoreCase))
    } | Select-Object -First 1
if ($active) { [Console]::Write('active') }
"""],
        env={**os.environ, "HMB_REPAIR_ENGINE_BUNDLE": str(bundle) + os.sep,
             "HMB_REPAIR_PID": str(os.getpid())},
        capture_output=True, check=True, timeout=15,
    )
    return result.stdout.strip() == b"active"


def restore(editor: Path) -> str:
    entry = editor / "index-editor.html"
    original = entry.read_bytes()
    profile = editor_profile(original)
    stock = editor / "assets" / profile.bundle
    active = editor / "assets" / profile.overlay
    updated = entry_for_overlay(stock_entry_from_active(original, profile.overlay), profile.overlay)
    if sha256(stock.read_bytes()).hexdigest() != profile.stock_digest:
        raise ValueError("Stock Editor bundle is outside the reviewed profile")
    if updated == original and active.is_file() and sha256(active.read_bytes()).hexdigest() == profile.overlay_digest:
        return "already active"
    if griptape_running():
        return "Desktop or engine already running"
    # The packaged HMB UI can be rebuilt without relying on a previously
    # patched file surviving a Desktop repair.
    from hmb_rodong_editor_0130 import build
    overlay = build(stock.read_bytes())
    if sha256(overlay).hexdigest() != profile.overlay_digest:
        raise ValueError("HMB overlay sources differ from the reviewed build")
    if not active.is_file() or sha256(active.read_bytes()).hexdigest() != profile.overlay_digest:
        atomic_write(active, overlay)
    if griptape_running():
        return "Desktop or engine already running"
    if entry.read_bytes() != original:
        raise ValueError("Editor entry changed while preparing restore")
    atomic_write(entry, updated)
    return "restored reviewed Rodong Mart entry"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("editor", type=Path)
    args = parser.parse_args()
    try:
        editor_package = distribution("griptape-nodes-editor-dist")
        # Match each Desktop to its reviewed engine and editor
        # before writing a replacement entry in the active distribution.
        if (version("griptape-nodes"), version("griptape-nodes-engine"), editor_package.version) not in (
            ("0.110.0", "0.119.0", "0.135.0"), ("0.111.0", "0.121.0", "0.136.0"),
        ):
            raise ValueError("SDK, Engine and Editor versions need isolated preflight")
        bundled_editor = Path(editor_package.locate_file("griptape_nodes_editor_dist/editor")).resolve()
        if args.editor.resolve() != bundled_editor:
            raise ValueError("Requested Editor is outside the bundled distribution")
        result = restore(args.editor)
        if result != "already active":
            print(result)
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Rodong Mart entry restore skipped: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
