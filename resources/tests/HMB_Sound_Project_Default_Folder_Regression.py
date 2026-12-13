"""Sound Project Add can select the real, non-removable project root without scanning it."""
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import _hmb_image_asset_sites as sites


def check(root: Path) -> None:
    audio = root / "show" / "Ai_Ct_audio"
    vendor = root / "vendor"
    audio.mkdir(parents=True)
    vendor.mkdir()
    original = audio / "original.wav"
    original.write_bytes(b"existing sample")
    vendor_file = vendor / "reference.wav"
    vendor_file.write_bytes(b"existing reference")
    profile, linked_id = sites.add_site_folder(audio, str(vendor), "sound")
    assert profile["selected_site_id"] == linked_id
    revision = profile["revision"]
    with patch.object(sites, "_check_directory_route", side_effect=AssertionError("Stale route lookup")):
        for stale in ("", "stale"):
            try:
                sites.confirm_site_folder(audio, "sound", stale, "hq")
            except ValueError:
                pass
            else:
                raise AssertionError("A stale dialog replaced an existing selection")
    assert sites.get_site_settings(audio, "sound", fresh=True) == profile

    with patch.object(sites, "_check_directory_route", wraps=sites._check_directory_route) as checked, \
            patch.object(sites, "_external_folder", side_effect=AssertionError("Unexpected vendor lookup")), \
            patch.object(Path, "iterdir", side_effect=AssertionError("Unexpected inventory")):
        result = sites.confirm_site_folder(audio, "sound", revision, "hq")
        checked.assert_called_once_with(audio)
    assert result["selected_site_id"] == ""
    assert result["generation"] == profile["generation"] + 1
    for field in ("revision", "links", "write_site_id"):
        assert result[field] == profile[field]
    assert sites.get_site_settings(audio, "sound", fresh=True) == result
    assert sites.confirm_site_folder(audio, "sound", revision, "hq") == result
    assert original.read_bytes() == b"existing sample"
    assert vendor_file.read_bytes() == b"existing reference"

    missing = root / "missing" / "Ai_Ct_audio"
    for wrong in (missing, vendor):
        try:
            sites.confirm_site_folder(wrong, "sound", "0", "hq")
        except ValueError:
            pass
        else:
            raise AssertionError("An absent or unrelated project root was accepted")
    assert not missing.parent.exists()
    assert not sites.settings_path(missing, "sound").exists()
    assert sites.confirm_site_folder(audio, "sound", revision, linked_id)["selected_site_id"] == linked_id


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="hmb-sound-default-") as tmp:
        with patch.object(sites, "_workspace", return_value=Path(tmp) / "settings"):
            check(Path(tmp))
    print("PASS: sound project root, durable selection, no media scan, no folder creation, stale guards")
