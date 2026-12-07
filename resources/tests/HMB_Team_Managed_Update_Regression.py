"""Managed Team Git and official Desktop update transactions in disposable folders."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import hmb_team_managed_update as update


CORE = (update.recovery.EXECUTABLE, "resources/app.asar", "resources/engine-bundle/python/python.exe")
NAME = "griptape-nodes-library.json"
OLD = "0.31.0"
CAP = "0.36.0"
FUTURE = "0.37.0"


def metadata(version):
    return (f"<package><metadata><id>{update.recovery.VENDOR}</id><version>{version}</version>"
            f"<rid>win-x64</rid><channel>win-x64-stable</channel><mainExe>{CORE[0]}</mainExe>"
            "</metadata></package>").encode()


def desktop_files(version):
    return {"sq.version": metadata(version), update.recovery.STOCK_TARGET: f"stock {version}".encode(),
            **{name: f"{name} {version}".encode() for name in CORE}}


def write_file(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def build_package(path, version):
    with ZipFile(path, "w") as archive:
        archive.writestr("desktop.nuspec", metadata(version))
        for name, data in desktop_files(version).items():
            archive.writestr("lib/app/" + name, data)


class Fixture:
    def __init__(self, root, *, installed=OLD):
        self.local = root / "local"
        self.local.mkdir()
        self.vendor = self.local / update.recovery.VENDOR
        self.current = self.vendor / "current"
        self.program_data = root / "program-data"
        self.policy = self.program_data / "GriptapeNodes/policy.json"
        write_file(self.policy, b'{"disableUpdates":true,"studioSetting":17}')
        self.user_data = self.local / "user/profile.txt"
        self.shared = root / "projects/source.mov"
        self.workflow = root / "projects/existing-workflow.py"
        for path in (self.user_data, self.shared, self.workflow):
            write_file(path, b"existing use")
        self.config = self.local / "engine-config/griptape_nodes_config.json"
        self.other_registration = {"path": "other-library.json", "enabled": False}
        self.config_value = {
            "workspace_directory": str(root / "projects"),
            "app_events": {"on_app_initialization_complete": {
                "libraries_to_register": [self.other_registration],
                "workflows_to_register": [str(self.workflow)],
            }},
        }
        self.config_before = json.dumps(self.config_value).encode()
        write_file(self.config, self.config_before)
        for name, data in desktop_files(installed).items():
            write_file(self.current / name, data)
        for name in (CORE[0], "Update.exe"):
            write_file(self.vendor / name, b"unchanged top-level stub")
        packages = self.vendor / "packages"
        packages.mkdir()
        self.pending = packages / f"{FUTURE}-full.nupkg"
        build_package(self.pending, FUTURE)
        self.package = root / f"{CAP}-full.nupkg"
        build_package(self.package, CAP)
        self.library = root / "HMB_GP_Production"
        self.library.mkdir()
        self.git("init", "-q")
        self.git("config", "advice.detachedHead", "false")
        self.git("config", "user.name", "HMB Team Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "core.autocrlf", "true")
        write_file(self.library / ".gitignore", b"cache/\n")
        self.old_bytes = b'{"name":"HMB_GP_Production","metadata":{"library_version":"1.0.31"}}\n'
        self.new_bytes = b'{"name":"HMB_GP_Production","metadata":{"library_version":"1.0.37"}}\n'
        write_file(self.library / NAME, self.old_bytes)
        binary_name = "runtime.bin"
        binary = b"\x00\xff\x01" * 20
        write_file(self.library / binary_name, binary)
        self.git("add", ".")
        self.git("commit", "-qm", "old approved library")
        self.old = self.head()
        write_file(self.library / NAME, self.new_bytes)
        self.git("add", ".")
        self.git("commit", "-qm", "reviewed new library")
        self.new = self.head()
        self.git("switch", "--detach", self.old)
        write_file(self.library / "cache/durable.txt", b"existing cache")
        write_file(self.library / "private.txt", b"untracked notes")
        rows = [{"path": name, "bytes": len(data), "sha256": sha256(data).hexdigest()}
                for name, data in ((NAME, self.new_bytes), (binary_name, binary))]
        runtime = sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        self.manifest = root / "release-manifest.json"
        closure = {"schema": "hmb-release-closure", "version": 1, "library": "HMB_GP_Production",
                   "release_version": "1.0.37", "install_file_count": len(rows),
                   "runtime_fingerprint_sha256": runtime, "files": [dict(row, install=True) for row in rows]}
        write_file(self.manifest, json.dumps(closure).encode())
        self.standard = root / "standard"
        self.standard.mkdir()
        self.standard_proof = {"version": "1.2.3", "manifest_sha256": "1" * 64, "source_sha256": "2" * 64}
        self.approval = {"max_team_desktop_version": CAP, "standard": self.standard_proof,
            "release": {"team_version": "1.0.37", "local_version": "1.0.38", "team_commit": self.new,
                        "team_manifest_sha256": update.recovery._digest(self.manifest),
                        "local_manifest_sha256": "3" * 64,
                        "team_runtime_fingerprint_sha256": runtime},
            "profiles": {"previous_stable": self.profile(OLD), "candidate_latest": self.profile(CAP)}}
        self.helper = root / "desktop-helper.py"
        write_file(self.helper, b"from prepare_hmb_local_host import pending_desktop_updates\n"
                  b"def ensure_desktop_closed():\n    pass\n")
        write_file(root / "hmb_desktop_recovery.py", Path(update.recovery.__file__).read_bytes())

    def git(self, *args):
        output = subprocess.run(["git", "-C", str(self.library), *args], env=update._git_environment(),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if output.returncode:
            raise AssertionError(output.stderr.decode(errors="replace"))
        return output.stdout

    def head(self):
        return self.git("rev-parse", "HEAD").decode().strip()

    def profile(self, desktop):
        actual = desktop_files(desktop)
        return {"desktop_version": desktop, "desktop_metadata_sha256": sha256(actual["sq.version"]).hexdigest(),
                "desktop_package_sha256": update.recovery._digest(self.package),
                "application_sha256": {name: sha256(actual[name]).hexdigest() for name in CORE},
                "sdk": "sdk-fixture", "sdk_source_sha256": "5" * 64,
                "engine": "engine-fixture", "editor": "editor-fixture",
                "editor_fixture_sha256": {}, "overlay_sha256": "4" * 64}

    def inspect(self, root):
        version = update.recovery._stock_version(root / "sq.version")
        profile = self.profile(version)
        return {**profile, "compiled_overlay_sha256": profile["overlay_sha256"]}

    def run(self, package=None, *, repair_registration=False):
        with (patch.dict(os.environ, LOCALAPPDATA=str(self.local), GTN_ENGINE_CONFIG_DIR=str(self.config.parent)),
              patch.object(update, "inspect_candidate", side_effect=self.inspect),
              patch.object(update, "standard_identity", return_value=self.standard_proof),
              patch.object(update.host, "__file__", str(self.helper)),
              patch.object(update.host, "ensure_desktop_closed")):
            return update.apply(self.approval, self.manifest, self.library, self.current, self.program_data,
                                self.standard, desktop_package=package, repair_registration=repair_registration)

    def desktop(self):
        return update.recovery._stock_version(self.current / "sq.version")


class ManagedTeamUpdate(unittest.TestCase):
    def sandbox(self, **kwargs):
        scratch = ROOT / ".tmp"
        scratch.mkdir(exist_ok=True)
        directory = self.enterContext(TemporaryDirectory(prefix="hmb-team-update-", dir=scratch))
        return Fixture(Path(directory).resolve(), **kwargs)

    def assert_registration_restored(self, fixture):
        config = json.loads(fixture.config.read_bytes())
        startup = config["app_events"]["on_app_initialization_complete"]
        entries = startup["libraries_to_register"]
        self.assertEqual(len(entries), 2)
        self.assertIn(fixture.other_registration, entries)
        hmb = next(entry for entry in entries if entry != fixture.other_registration)
        path = hmb if isinstance(hmb, str) else hmb["path"]
        self.assertEqual(Path(path), fixture.library / NAME)
        if isinstance(hmb, dict):
            self.assertTrue(hmb.get("enabled", True))
        startup["libraries_to_register"] = [fixture.other_registration]
        self.assertEqual(config, fixture.config_value)
        self.assertEqual(fixture.workflow.read_bytes(), b"existing use")

    def test_hmb_only_keeps_baseline_editor_and_holds_future_cache(self):
        fixture = self.sandbox()
        result = fixture.run()
        self.assertEqual(result["status"], "hmb_updated")
        self.assertEqual(fixture.desktop(), OLD)
        self.assertEqual(fixture.head(), fixture.new)
        self.assertEqual((fixture.library / NAME).read_bytes(), fixture.new_bytes.replace(b"\n", b"\r\n"))
        self.assertEqual((fixture.current / update.recovery.STOCK_TARGET).read_bytes(), f"stock {OLD}".encode())
        self.assertFalse(fixture.pending.exists())
        self.assertEqual(result["held_packages"], [fixture.pending.name])
        self.assertTrue((Path(result["backup"]) / fixture.pending.name).is_file())
        self.assertEqual(result["hmb_registration"]["status"], "restored")
        self.assert_registration_restored(fixture)
        for path in (fixture.user_data, fixture.shared, fixture.library / "cache/durable.txt", fixture.library / "private.txt"):
            self.assertTrue(path.is_file())

    def test_paired_leap_installs_exact_cap_and_preserves_future_download(self):
        fixture = self.sandbox()
        result = fixture.run(fixture.package)
        self.assertEqual(result["status"], "desktop_and_hmb_updated")
        self.assertEqual(fixture.desktop(), CAP)
        self.assertEqual(fixture.head(), fixture.new)
        self.assertEqual((fixture.current / update.recovery.STOCK_TARGET).read_bytes(), f"stock {CAP}".encode())
        self.assertFalse(fixture.pending.exists())
        recovery = result["desktop_recovery"]
        self.assertEqual(update.recovery._stock_version(Path(recovery["previous_current"]) / "sq.version"), OLD)
        self.assertTrue(Path(recovery["pending_packages"][0]["backup"]).is_file())
        pair = json.loads(Path(recovery["receipt"]).read_bytes())["team_pair"]
        self.assertEqual(pair["approved_git_commit"], fixture.new)
        self.assertEqual(pair["team_manifest_sha256"], update.recovery._digest(fixture.manifest))
        self.assertEqual(pair["hmb_registration"], result["hmb_registration"])
        self.assert_registration_restored(fixture)
        self.assertEqual(fixture.policy.read_bytes(), b'{"disableUpdates":true,"studioSetting":17}')

    def test_already_approved_cap_updates_hmb_without_reinstall(self):
        fixture = self.sandbox(installed=CAP)
        before = fixture.current.stat().st_ino
        result = fixture.run()
        self.assertEqual(result["status"], "hmb_updated")
        self.assertEqual(fixture.desktop(), CAP)
        self.assertEqual(fixture.current.stat().st_ino, before)
        self.assertEqual(fixture.head(), fixture.new)

    def test_already_current_team_commit_repairs_disappeared_library(self):
        fixture = self.sandbox(installed=CAP)
        fixture.git("switch", "--detach", fixture.new)
        first = fixture.run()
        self.assertEqual(first["approved_git_commit"], first["original_git_commit"])
        self.assertEqual(first["hmb_registration"]["status"], "restored")
        self.assert_registration_restored(fixture)
        registered = fixture.config.read_bytes()
        second = fixture.run()
        self.assertEqual(second["hmb_registration"]["status"], "already_registered")
        self.assertEqual(fixture.config.read_bytes(), registered)

    def test_registration_only_restores_approved_files_without_git_or_desktop_changes(self):
        fixture = self.sandbox(installed=CAP)
        fixture.git("switch", "--detach", fixture.new)
        git_metadata = fixture.library.with_name("git-metadata")
        (fixture.library / ".git").rename(git_metadata)
        with patch.object(update, "_git", side_effect=AssertionError("Unexpected Git access")):
            result = fixture.run(repair_registration=True)
            self.assertEqual(result["status"], "hmb_registration_checked")
            self.assertEqual(result["hmb_registration"]["status"], "restored")
            self.assert_registration_restored(fixture)
            config = fixture.config.read_bytes()
            again = fixture.run(repair_registration=True)
            self.assertEqual(again["hmb_registration"]["status"], "already_registered")
            self.assertEqual(fixture.config.read_bytes(), config)
        self.assertTrue(git_metadata.is_dir())
        self.assertTrue(fixture.pending.is_file())
        self.assertEqual((fixture.current / update.recovery.STOCK_TARGET).read_bytes(), f"stock {CAP}".encode())

    def test_registration_only_rejects_unapproved_runtime_bytes(self):
        fixture = self.sandbox(installed=CAP)
        fixture.git("switch", "--detach", fixture.new)
        (fixture.library / "runtime.bin").write_bytes(b"changed runtime")
        with self.assertRaisesRegex(ValueError, "Team runtime content differs.*runtime.bin"):
            fixture.run(repair_registration=True)
        self.assertEqual(fixture.config.read_bytes(), fixture.config_before)
        self.assertTrue(fixture.pending.is_file())

    def test_failed_old_registered_checkout_uses_the_approved_update(self):
        fixture = self.sandbox()
        fixture.git("tag", "v1.0.31", fixture.old)
        fixture.git("switch", "--detach", "v1.0.31")
        startup = fixture.config_value["app_events"]["on_app_initialization_complete"]
        startup["libraries_to_register"].append(str(fixture.library / NAME))
        old_config = json.dumps(fixture.config_value).encode()
        fixture.config.write_bytes(old_config)
        with self.assertRaisesRegex(ValueError, "Team runtime content differs.*griptape-nodes-library.json"):
            fixture.run(repair_registration=True)
        self.assertEqual(fixture.head(), fixture.old)
        self.assertEqual(fixture.config.read_bytes(), old_config)
        result = fixture.run()
        self.assertEqual(fixture.head(), fixture.new)
        self.assertEqual(result["hmb_registration"]["status"], "already_registered")
        self.assertEqual(fixture.config.read_bytes(), old_config)
        self.assertEqual(fixture.workflow.read_bytes(), b"existing use")
        self.assertEqual(fixture.desktop(), OLD)
        self.assertEqual(fixture.git("rev-parse", "v1.0.31").decode().strip(), fixture.old)

    def test_invalid_registration_config_rolls_back_hmb_only_update(self):
        fixture = self.sandbox()
        invalid = b'{"app_events":'
        write_file(fixture.config, invalid)
        with self.assertRaises(ValueError):
            fixture.run()
        self.assertEqual(fixture.head(), fixture.old)
        self.assertEqual(fixture.desktop(), OLD)
        self.assertTrue(fixture.pending.is_file())
        self.assertEqual(fixture.config.read_bytes(), invalid)

    def test_installed_future_is_review_only_even_with_old_cap_package(self):
        fixture = self.sandbox(installed=FUTURE)
        fixture.policy.unlink()
        result = fixture.run(fixture.package)
        self.assertEqual(result["status"], "compatibility_review_needed")
        self.assertEqual(fixture.desktop(), FUTURE)
        self.assertEqual(fixture.head(), fixture.old)
        self.assertTrue(fixture.pending.is_file())
        self.assertFalse(fixture.policy.exists())
        self.assertEqual(fixture.config.read_bytes(), fixture.config_before)

    def test_fresh_approval_installs_hmb_in_place_on_already_updated_desktop(self):
        fixture = self.sandbox(installed=FUTURE)
        fixture.approval["max_team_desktop_version"] = FUTURE
        fixture.approval["profiles"] = {
            "previous_stable": fixture.profile(CAP), "candidate_latest": fixture.profile(FUTURE),
        }
        before = fixture.current.stat().st_ino
        result = fixture.run()
        self.assertEqual(result["status"], "hmb_updated")
        self.assertEqual(fixture.desktop(), FUTURE)
        self.assertEqual(fixture.current.stat().st_ino, before)
        self.assertEqual(fixture.head(), fixture.new)

    def test_unapproved_future_package_cannot_widen_cap(self):
        fixture = self.sandbox()
        with self.assertRaisesRegex(ValueError, "exact Local-released"):
            fixture.run(fixture.pending)
        self.assertEqual(fixture.desktop(), OLD)
        self.assertEqual(fixture.head(), fixture.old)
        self.assertTrue(fixture.pending.is_file())

    def test_same_version_desktop_with_modified_sdk_is_rejected(self):
        fixture = self.sandbox()
        fixture.approval["profiles"]["previous_stable"]["sdk_source_sha256"] = "6" * 64
        with self.assertRaisesRegex(ValueError, "installed SDK and Editor"):
            fixture.run()
        self.assertEqual(fixture.desktop(), OLD)
        self.assertEqual(fixture.head(), fixture.old)
        self.assertTrue(fixture.pending.is_file())

    def test_rolls_both_back_if_final_receipt_fails(self):
        fixture = self.sandbox()
        write = update.recovery._receipt

        def fail_at_commit(path, proof, status):
            if status == "recovered":
                self.assertEqual(fixture.head(), fixture.new)
                self.assertEqual(fixture.desktop(), CAP)
                self.assert_registration_restored(fixture)
                raise OSError("fixture receipt failure")
            write(path, proof, status)

        with patch.object(update.recovery, "_receipt", side_effect=fail_at_commit):
            with self.assertRaisesRegex(OSError, "fixture receipt failure"):
                fixture.run(fixture.package)
        self.assertEqual(fixture.desktop(), OLD)
        self.assertEqual(fixture.head(), fixture.old)
        self.assertTrue(fixture.pending.is_file())
        self.assertEqual(fixture.config.read_bytes(), fixture.config_before)

    def test_policy_and_dirty_checkout_fail_without_mutation(self):
        fixture = self.sandbox()
        fixture.policy.unlink()
        with self.assertRaisesRegex(ValueError, "administrator"):
            fixture.run()
        write_file(fixture.policy, b'{"disableUpdates":true}')
        write_file(fixture.library / NAME, b"unsaved tracked changes")
        with self.assertRaisesRegex(ValueError, "no tracked edits"):
            fixture.run()
        self.assertEqual((fixture.library / NAME).read_bytes(), b"unsaved tracked changes")
        self.assertEqual(fixture.desktop(), OLD)
        self.assertTrue(fixture.pending.is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
