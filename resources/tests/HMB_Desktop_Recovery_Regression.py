"""Real Windows rename and guarded rollback on a synthetic Desktop installation."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import mock
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import hmb_desktop_recovery as recovery
import hmb_review_upstream as upstream
import prepare_hmb_local_host as host
import restore_rodong_local_editor as editor


def verify_reviewed_packages():
    pairs = {"0.34.0": ("0.110.0", "0.119.0", "0.135.0"), "0.35.0": ("0.111.0", "0.121.0", "0.136.0")}
    profiles = {"0.34.0": editor.EDITOR_1350, "0.35.0": editor.EDITOR_1360}
    assert upstream.DESKTOP == "0.35.0"
    assert upstream.REVIEWED_DESKTOP_COMPONENTS == pairs
    assert upstream.REVIEWED_DESKTOP_SHA256.keys() == pairs.keys()
    with (mock.patch.object(host, "prepare") as prepare, mock.patch("builtins.print"),
          mock.patch.dict(os.environ, LOCALAPPDATA="fixture"), mock.patch.object(sys, "argv", ["prepare"])):
        host.main()
        prepare.assert_called_once_with(
            Path("fixture") / recovery.VENDOR / "packages" / f"{recovery.VENDOR}-0.35.0-win-x64-stable-full.nupkg",
            Path("fixture") / "HMB_GP_Production/hosts")
    rows = []
    for desktop, expected in pairs.items():
        fingerprint = upstream.REVIEWED_DESKTOP_SHA256[desktop]
        with mock.patch.object(host, "digest", return_value=fingerprint):
            assert host.reviewed_package(Path("fixture")) == (desktop, *expected, fingerprint, profiles[desktop])
        rows.append({"Type": "Full", "PackageId": recovery.VENDOR, "Version": desktop,
                     "FileName": f"{recovery.VENDOR}-{desktop}-win-x64-stable-full.nupkg", "SHA256": fingerprint.upper()})
    standard = [{"tag_name": "v" + upstream.STANDARD}]
    assert upstream.review({"Assets": rows}, standard)["candidates"] == []
    changed = [dict(row, SHA256="0" * 64) for row in rows]
    changed.append(dict(rows[-1], Version="0.36.0"))
    candidates = upstream.review({"Assets": changed}, standard)["candidates"]
    assert [(row["version"], row["reissued"]) for row in candidates] == [
        ("0.34.0", True), ("0.35.0", True), ("0.36.0", False),
    ]
    retired = ("a5f8a565afdaf2d71aaa877909faf84ba47833790608cf4263cc9f5c8ecd5e04",
               "e81db7559046b59d32738cd9a7fa30381fdb17dbd5e7183233feea95064b28c6")
    for fingerprint in (*retired, "0" * 64):
        with mock.patch.object(host, "digest", return_value=fingerprint):
            try:
                host.reviewed_package(Path("fixture"))
            except ValueError:
                continue
            raise AssertionError("Unreviewed or retired Desktop accepted")

    # A known editor version alone must never authorize a mismatched or retired engine.
    for sdk, engine, dist in (*pairs.values(), ("0.110.0", "0.121.0", "0.135.0"),
                              ("0.111.0", "0.119.0", "0.136.0"), ("0.111.0", "0.121.0", "0.135.0"),
                              ("0.109.0", "0.117.0", "0.135.0"), ("0.107.0", "0.115.0", "0.133.0")):
        with (mock.patch.object(editor, "distribution") as package_info,
              mock.patch.object(editor, "version", side_effect={"griptape-nodes": sdk, "griptape-nodes-engine": engine}.__getitem__),
              mock.patch.object(editor, "restore", return_value="already active") as apply,
              mock.patch.object(sys, "argv", ["restore", "fixture"]), mock.patch("builtins.print")):
            package_info.return_value.version = dist
            package_info.return_value.locate_file.return_value = "fixture"
            accepted = (sdk, engine, dist) in pairs.values()
            assert editor.main() == (0 if accepted else 1)
            assert apply.called == accepted


def manifest(version, app=recovery.VENDOR):
    return (f"<package><metadata><id>{app}</id><version>{version}</version>"
            f"<rid>win-x64</rid><channel>win-x64-stable</channel><mainExe>{recovery.EXECUTABLE}</mainExe>"
            "</metadata></package>").encode()


def digest(value):
    return sha256(value).hexdigest()


def checked_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return digest(data)


def package(parent, name, version):
    parent.mkdir(parents=True, exist_ok=True)
    path = parent / f"{name}-full.nupkg"
    with ZipFile(path, "w") as archive:
        archive.writestr("package.nuspec", manifest(version))
    return path


def fixture(local, *, previous=True, target="0.34.0"):
    gold = local / "HMB_GP_Production" / "hosts" / f"desktop-{target}-11111111-22222222"
    old = local / recovery.VENDOR / "current"
    core = {
        recovery.EXECUTABLE: b"approved desktop",
        "sq.version": manifest(target),
        recovery.STOCK_TARGET: b"approved stock editor",
        "resources/app.asar": b"approved main application",
        "resources/engine-bundle/python/python.exe": b"approved engine",
        "resources/editor/asset.txt": b"approved editor asset",
    }
    inventory = {"schema": "hmb-desktop-recovery-inventory", "version": 1,
                 "stock_entry": {"file": recovery.STOCK_ENTRY, "target": recovery.STOCK_TARGET},
                 "files": {name: digest(data) for name, data in core.items()}}
    expected = {
        "current/" + name: checked_write(gold / name, data) for name, data in core.items()
    }
    expected[recovery.INVENTORY] = checked_write(gold / recovery.INVENTORY, json.dumps(inventory).encode())
    expected[recovery.STOCK_ENTRY] = checked_write(gold / recovery.STOCK_ENTRY, core[recovery.STOCK_TARGET])
    expected[recovery.HELPER] = checked_write(gold / recovery.HELPER, (ROOT / "tools/prepare_hmb_local_host.py").read_bytes())
    checked_write(gold / recovery.STOCK_TARGET, b"HMB overlay must not enter stock")
    checked_write(gold / "resources/editor/index-hmb-rodong-extra.js", b"exclude unlisted gold file")
    checked_write(old.parent / recovery.EXECUTABLE, b"original protocol stub")
    checked_write(old.parent / "Update.exe", b"original updater")
    checked_write(local / "workspace.py", b"user workflow stays")
    if previous:
        checked_write(old / "sq.version", manifest("0.35.0"))
        checked_write(old / "unsaved-build-marker", b"current version stays available in backup")
    cache = old.parent / "packages"
    lower = package(cache, "healthy-0.34", "0.34.0")
    pending = package(cache, "unknown-name", "0.35.0")
    return gold, old, lower, pending, expected, core


def assert_uncopied(local, current, lower):
    assert (current.parent / recovery.EXECUTABLE).read_bytes() == b"original protocol stub"
    assert (current.parent / "Update.exe").read_bytes() == b"original updater"
    assert (local / "workspace.py").read_bytes() == b"user workflow stays"
    assert lower.is_file()


def exercise():
    verify_reviewed_packages()
    successes = ["reviewed-packages", "reissued-builds", "retired-and-unknown-blocked", "editor-component-checks"]
    for target in ("0.33.0", "0.36.0"):
        with TemporaryDirectory(prefix="hmb-desktop-blocked-source-") as base:
            gold, current, lower, pending, expected, _ = fixture(Path(base).resolve(), target=target)
            for action, args in ((recovery._approved_source, (gold, expected)), (host.verified_host, (gold, {"desktop": target}))):
                try:
                    action(*args)
                except ValueError as error:
                    assert "not a supported Desktop" in str(error)
                else:
                    raise AssertionError(f"Unsupported Desktop {target} accepted")
            assert pending.exists() and lower.exists() and (current / "sq.version").read_bytes() == manifest("0.35.0")
            successes.append(f"blocked-host-and-recovery-{target}")
    for had_current in (True, False):
        with TemporaryDirectory(prefix="hmb-desktop-recovery-success-") as base:
            local = Path(base).resolve()
            gold, current, lower, pending, expected, core = fixture(local, previous=had_current)
            original_sha = digest(pending.read_bytes())
            with mock.patch.dict(os.environ, {"LOCALAPPDATA": str(local)}), mock.patch.object(subprocess, "check_output", return_value=b""):
                result = recovery.recover_desktop(gold, current, (pending,), expected)
            assert {item.relative_to(current).as_posix(): item.read_bytes()
                    for item in current.rglob("*") if item.is_file()} == core
            held = Path(result["pending_packages"][0]["backup"])
            assert not pending.exists() and original_sha == digest(held.read_bytes()) == result["pending_packages"][0]["sha256"]
            if had_current:
                assert Path(result["previous_current"], "unsaved-build-marker").read_bytes().startswith(b"current version stays")
            else:
                assert result["previous_current"] is None
            assert Path(result["receipt"]).parent.parent == current.parent
            assert json.loads(Path(result["receipt"]).read_bytes())["status"] == "recovered"
            assert_uncopied(local, current, lower)
            successes.append("existing-current" if had_current else "missing-current")

    for failure in ("unapproved", "stale pending", "active Desktop", "rename", "post switch", "rename contention"):
        with TemporaryDirectory(prefix="hmb-desktop-recovery-failure-") as base:
            local = Path(base).resolve()
            gold, current, lower, pending, expected, core = fixture(local)
            old_bytes = pending.read_bytes()
            original_rename = Path.rename
            original_stock = recovery._stock_version

            def fail_rename(path, destination):
                if path.name == "staged-current":
                    raise PermissionError("simulated move failure")
                return original_rename(path, destination)

            def fail_post_switch(path):
                if path.parent == current:
                    raise ValueError("simulated post-switch verification failure")
                return original_stock(path)

            if failure == "unapproved":
                checked_write(gold / "resources/editor/asset.txt", b"tampered approval")
            running = f'"{recovery.EXECUTABLE}"'.encode() if failure == "active Desktop" else b""
            with (
                mock.patch.dict(os.environ, {"LOCALAPPDATA": str(local)}),
                mock.patch.object(subprocess, "check_output", return_value=running),
                mock.patch.object(Path, "rename", fail_rename if failure == "rename" else original_rename),
                mock.patch.object(recovery, "_stock_version", fail_post_switch if failure == "post switch" else original_stock),
            ):
                supplied = () if failure == "stale pending" else (pending,)
                try:
                    if failure == "rename contention":
                        with recovery._exclusive_recovery(current.parent):
                            recovery.recover_desktop(gold, current, supplied, expected)
                    else:
                        recovery.recover_desktop(gold, current, supplied, expected)
                except (ValueError, RuntimeError, PermissionError):
                    pass
                else:
                    raise AssertionError(f"Unsafe recovery accepted: {failure}")
            assert (current / "sq.version").read_bytes() == manifest("0.35.0")
            assert (current / "unsaved-build-marker").is_file()
            assert pending.read_bytes() == old_bytes
            assert_uncopied(local, current, lower)
            for saved in current.parent.glob(".hmb-recovery-*/receipt.json"):
                assert json.loads(saved.read_bytes())["status"] == "rolled_back"
            successes.append(f"blocked-and-preserved-{failure}")
    print(json.dumps({"passed": successes, "live_app_changes": 0}))


if __name__ == "__main__":
    exercise()
