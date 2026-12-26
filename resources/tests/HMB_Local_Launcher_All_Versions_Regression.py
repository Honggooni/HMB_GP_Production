"""Exercise the Local all-versions launcher without starting Desktop."""
from __future__ import annotations

from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest import mock
from urllib.error import HTTPError
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import set_hmb_local_launcher as launcher
from hmb_review_upstream import REVIEWED_DESKTOP_SHA256
from prepare_hmb_local_host import verify_protocol


def encoded_json(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")


def digest(data):
    return sha256(data).hexdigest()


class LocalLauncherAllVersionsTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name).resolve()
        self.home = self.directory / launcher.PRODUCT
        self.library = self.directory / "library"
        self.library.mkdir()
        self.approvals = self.home / "launcher-releases"
        self.addCleanup(mock.patch.stopall)
        mock.patch.dict(os.environ, {"LOCALAPPDATA": str(self.directory), "APPDATA": str(self.directory)}).start()
        self.vendor = self.directory / "ai.griptape.nodes.desktop"
        self.current = self.vendor / "current"
        self.prepare_desktop("0.34.0", "0.110.0", "0.119.0", "0.135.0")

    def prepare_desktop(self, desktop, sdk, engine, editor):
        self.gold = self.home / "hosts" / f"desktop-{desktop}-deadbeef-feedface"
        self.interpreter = self.gold / "resources/engine-bundle/python/python.exe"
        self.interpreter.parent.mkdir(parents=True)
        self.interpreter.write_bytes(b"Synthetic Desktop Python")
        historical_path = self.gold / r"resources\engine-bundle\python\python.exe"
        if historical_path != self.interpreter:
            historical_path.write_bytes(self.interpreter.read_bytes())
        self.desktop_entry = self.gold / "hmb_start_desktop.py"
        self.desktop_entry.write_bytes((ROOT / "tools/prepare_hmb_local_host.py").read_bytes())
        self.overlay = b"Reviewed candidate editor"
        self.asset = f"{launcher.EDITOR}/assets/index-hmb-rodong-{digest(self.overlay)[:16]}.js"
        files = {}
        for name in (*launcher.CANONICAL_FILES, self.asset):
            file = self.current / name
            file.parent.mkdir(parents=True, exist_ok=True)
            content = self.interpreter.read_bytes() if name == launcher.PYTHON else name.encode("ascii")
            file.write_bytes(self.overlay if name == self.asset else content)
            files[name.replace("/", "\\")] = digest(file.read_bytes())
        for name, source in (("Update.exe", "Squirrel.exe"), (launcher.DESKTOP_EXE, "griptape-nodes-desktop_ExecutionStub.exe"),
                             ("current/sq.version", "sq.version"), (f"current/{launcher.VELOPACK_ADDON}", launcher.VELOPACK_ADDON)):
            (self.gold / source).parent.mkdir(parents=True, exist_ok=True)
            (self.vendor / name).parent.mkdir(parents=True, exist_ok=True)
            content = (f"<package><metadata><version>{desktop}</version></metadata></package>".encode("ascii")
                       if source == "sq.version" else source.encode("ascii"))
            (self.gold / source).write_bytes(content)
            (self.vendor / name).write_bytes((self.gold / source).read_bytes())
        (self.gold / "hmb-host.json").write_bytes(encoded_json({
            "desktop": desktop, "sdk": sdk, "engine": engine, "editor": editor,
            "package_sha256": REVIEWED_DESKTOP_SHA256[desktop],
            "overlay_sha256": digest(self.overlay),
            "files": {
                **files,
                "hmb_start_desktop.py": digest(self.desktop_entry.read_bytes()),
                r"resources\engine-bundle\python\python.exe": digest(self.interpreter.read_bytes()),
            },
        }))

    @unittest.skipUnless(os.name == "nt", "Windows protocol association")
    def test_retained_registration_restores_only_its_own_exact_link(self):
        import winreg

        retained = self.home / "retained"
        retained.mkdir()
        (retained / launcher.DESKTOP_EXE).write_bytes(b"retained")
        official = f'"{self.vendor / launcher.DESKTOP_EXE}" "%1"'
        isolated = f'"{retained / launcher.DESKTOP_EXE}" "%1"'
        third_party = r'"D:\other\app.exe" "%1"'
        observed = [official]

        def read(_key, _name):
            return observed[0], winreg.REG_SZ

        def change(_key, name, _unused, kind, value):
            self.assertEqual((name, kind, value), ("", winreg.REG_SZ, official))
            observed[0] = value

        with (mock.patch.object(winreg, "OpenKey", return_value=mock.MagicMock()),
              mock.patch.object(winreg, "QueryValueEx", side_effect=read),
              mock.patch.object(winreg, "SetValueEx", side_effect=change) as write):
            verify = mock.Mock()
            saved = launcher._official_link_command(self.vendor)
            restore = lambda: launcher._restore_official_link(verify, self.vendor, retained, saved)
            restore()
            write.assert_not_called()
            for entry in (third_party, isolated + ' --flag', official + ' --extra'):
                observed[0] = entry
                with self.assertRaises(ValueError):
                    restore()
                with self.assertRaises(ValueError):
                    launcher._official_link_command(self.vendor)
                self.assertEqual(observed[0], entry)
            observed[0] = isolated
            verify.side_effect = lambda _: observed.__setitem__(0, third_party)
            with self.assertRaises(ValueError):
                restore()
            write.assert_not_called()
            self.assertEqual(observed[0], third_party)
            verify = mock.Mock()
            for n in range(2):
                self.assertEqual(saved, official)
                observed[0] = isolated
                restore()
                self.assertEqual(launcher._official_link_command(self.vendor), saved)
                self.assertEqual(write.call_count, n + 1)
            self.assertEqual(verify.call_args_list, [mock.call(retained), mock.call(self.vendor)] * 2)

    @unittest.skipUnless(os.name == "nt", "Windows protocol association")
    def test_vendor_protocol_accepts_same_file_with_different_path_casing(self):
        import winreg

        stub = self.vendor / launcher.DESKTOP_EXE
        registered = f'"{str(stub).swapcase()}" "%1"'

        def open_key(_hive, key, **_options):
            if key.endswith("UserChoice"):
                raise FileNotFoundError(key)
            entry = mock.MagicMock()
            entry.__enter__.return_value = key
            return entry

        with (mock.patch.object(winreg, "OpenKey", side_effect=open_key),
              mock.patch.object(winreg, "QueryValueEx", side_effect=lambda _key, name: ("" if name else registered, 1))):
            verify_protocol(self.vendor)
            registered = f'"{stub}" --additional-flag "%1"'
            with self.assertRaisesRegex(ValueError, "gtn: default is different"):
                verify_protocol(self.vendor)

    def install_fixture(self, version):
        """Install a minimal local release with the official manifest/receipt layout."""
        payloads = {
            "griptape-nodes-library.json": encoded_json({"name": launcher.PRODUCT,
                "metadata": {"library_version": version}, "nodes": [{"class_name": "FixtureHMBNode"}]}),
            "tools/editor_support.py": f"# support for {version}\n".encode("ascii"),
            "LICENSE": b"Distribution-only fixture",
        }
        files = [
            {"path": filename, "bytes": len(payload), "sha256": digest(payload),
             "install": filename == "griptape-nodes-library.json"}
            for filename, payload in payloads.items()
        ]
        runtime = [{key: value for key, value in files[0].items() if key != "install"}]
        editor_support = [{key: value for key, value in files[1].items() if key != "install"}]
        manifest = encoded_json({
            "schema": "hmb-release-closure", "version": 1,
            "library": launcher.PRODUCT, "release_version": version,
            "install_file_count": len(runtime), "files": files,
            "runtime_fingerprint_sha256": digest(encoded_json(runtime)),
            "build_fingerprint_sha256": digest(encoded_json(files)),
        })
        archive = self.directory / f"release-{version}.zip"
        with ZipFile(archive, "w") as output:
            output.writestr(f"{launcher.PRODUCT}/release-manifest.json", manifest)
            for filename, payload in payloads.items():
                output.writestr(f"{launcher.PRODUCT}/{filename}", payload)
        for row in runtime + editor_support:
            path = self.library / row["path"]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payloads[row["path"]])
        receipt = {
            "schema": "hmb-install-receipt", "version": 1, "release_version": version,
            "source_manifest_sha256": digest(manifest),
            "runtime_files": runtime, "editor_support_files": editor_support,
        }
        self.write_receipt(receipt)
        return archive, manifest, receipt

    def write_receipt(self, receipt):
        (self.library / launcher.RECEIPT).write_bytes(encoded_json(receipt))

    def select_all(self, archive):
        return launcher.select(self.gold, self.library, archive, digest(archive.read_bytes()), all_versions=True)

    def load_active_runner(self, label="all"):
        runner, = (self.home / "launchers").glob(f"{label}-*/{launcher.RUNNER}")
        spec = importlib.util.spec_from_file_location("hmb_local_all_fixture_runner", runner)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def assert_existing_launcher_starts(self, module, pinned=False):
        if not pinned:
            closed, protocol = mock.Mock(), mock.Mock()
            checks = {"ensure_desktop_closed": closed, "verify_protocol": protocol}
            with (mock.patch.object(module.sys, "executable", str(self.interpreter)),
                  mock.patch.object(module.runpy, "run_path", return_value=checks), mock.patch.object(module.subprocess, "Popen") as start):
                self.assertEqual(module.run_selected(), 0)
                closed.assert_called_once_with()
                protocol.assert_called_once_with(self.vendor)
                start.assert_called_once_with([str(self.current / launcher.DESKTOP_EXE)], cwd=self.current, env=mock.ANY)
                self.assertEqual(start.call_args.kwargs["env"]["GRIPTAPE_NODES_EDITOR_DIST"], str((self.current / launcher.EDITOR).parent))
            return
        with (mock.patch.object(module.sys, "executable", str(self.interpreter)),
              mock.patch.object(module.subprocess, "run", return_value=mock.Mock(returncode=0)) as start):
            self.assertEqual(module.run_selected(), 0)
            start.assert_called_once_with(
                [str(self.interpreter), "-I", "-B", str(self.desktop_entry)], check=False,
            )

    def test_approved_upgrades_and_rollback_use_the_same_launcher(self):
        first_archive, first_manifest, _ = self.install_fixture("1.0.16")
        stable = self.select_all(first_archive)
        original_batch = stable.read_bytes()
        runner = self.load_active_runner()
        self.assertEqual((self.approvals / f"{digest(first_manifest)}.json").read_bytes(), first_manifest)
        self.assertEqual(launcher.check_all_library(self.library, self.approvals), "1.0.16")
        self.assert_existing_launcher_starts(runner)

        for version in ("1.0.18", "1.0.20"):
            with self.subTest(version=version):
                _, manifest, _ = self.install_fixture(version)
                launcher.store_approval(self.approvals, digest(manifest), manifest)
                self.assertEqual(stable.read_bytes(), original_batch)
                self.assertEqual((self.approvals / f"{digest(manifest)}.json").read_bytes(), manifest)
                self.assertEqual(launcher.check_all_library(self.library, self.approvals), version)
                self.assert_existing_launcher_starts(runner)

        _, restored_manifest, _ = self.install_fixture("1.0.16")
        self.assertEqual(restored_manifest, first_manifest)
        self.assertEqual(stable.read_bytes(), original_batch)
        self.assertEqual(launcher.check_all_library(self.library, self.approvals), "1.0.16")
        self.assert_existing_launcher_starts(runner)

    def test_unapproved_release_is_rejected_before_start(self):
        archive, _, _ = self.install_fixture("1.0.16")
        self.select_all(archive)
        runner = self.load_active_runner()
        self.install_fixture("1.0.18")
        with (mock.patch.object(runner.sys, "executable", str(self.interpreter)),
              mock.patch.object(runner.subprocess, "run") as start):
            with self.assertRaises((OSError, ValueError)):
                runner.run_selected()
            start.assert_not_called()

    def test_035_reviewed_host_can_be_selected_and_verified(self):
        self.prepare_desktop("0.35.0", "0.111.0", "0.121.0", "0.136.0")
        archive, _, _ = self.install_fixture("1.0.38")
        self.select_all(archive)
        self.assert_existing_launcher_starts(self.load_active_runner())

    def test_retired_or_mismatched_host_cannot_replace_the_selected_launcher(self):
        archive, _, _ = self.install_fixture("1.0.38")
        stable = self.select_all(archive)
        original = stable.read_bytes()
        record = self.gold / "hmb-host.json"
        reviewed = json.loads(record.read_bytes())
        for change in ({"desktop": "0.33.0"}, {"engine": "0.121.0"}, {"package_sha256": "0" * 64}):
            record.write_bytes(encoded_json({**reviewed, **change}))
            with self.assertRaisesRegex(ValueError, "Only reviewed Desktop"):
                self.select_all(archive)
            self.assertEqual(stable.read_bytes(), original)
        record.write_bytes(encoded_json(reviewed))
        (self.gold / "sq.version").write_bytes(b"<package><metadata><version>0.33.0</version></metadata></package>")
        with self.assertRaisesRegex(ValueError, "Only reviewed Desktop"):
            self.select_all(archive)
        self.assertEqual(stable.read_bytes(), original)

    def test_private_editor_survives_vendor_editor_replacement(self):
        _, manifest, _ = self.install_fixture("1.0.38")
        approved = self.directory / "release-manifest.json"
        approved.write_bytes(manifest)
        local_parent = (self.gold / launcher.EDITOR).parent / "local-parent"
        local_parent.mkdir(parents=True)
        (local_parent / "index.html").write_bytes(b"Reviewed editor parent")
        for name in (*launcher.CANONICAL_FILES, self.asset, "sq.version", launcher.VELOPACK_ADDON):
            reviewed = self.gold / name
            vendor = self.current / name
            if not reviewed.exists():
                reviewed.parent.mkdir(parents=True, exist_ok=True)
                reviewed.write_bytes(vendor.read_bytes())
        launcher.select(self.gold, self.library, all_versions=True, manifest=approved, private_editor=True)
        runner = self.load_active_runner()

        (self.current / launcher.EDITOR / "index-editor.html").write_bytes(b"Updated stock Editor")
        (self.current / self.asset).unlink()
        checks = {"ensure_desktop_closed": mock.Mock(), "verify_protocol": mock.Mock(),
                  "ensure_no_pending_desktop_update": mock.Mock()}
        run_path = runner.runpy.run_path

        def trusted_helper(path):
            if Path(path).name == launcher.REGISTRATION_HELPER:
                return run_path(path)
            return checks

        profile = self.directory / "Griptape Nodes/xdg_config_home/griptape_nodes/griptape_nodes_config.json"
        profile.parent.mkdir(parents=True)
        original = encoded_json({"unrelated": "preserved"})
        profile.write_bytes(original)
        expected_path = self.library / "griptape-nodes-library.json"
        with (mock.patch.object(runner.sys, "executable", str(self.interpreter)),
              mock.patch.object(runner.runpy, "run_path", side_effect=trusted_helper),
              mock.patch.object(runner, "confirm_library_registration", side_effect=[False, True]) as confirm,
              mock.patch.object(runner, "verify_running_hmb_library") as live,
              mock.patch.object(runner.subprocess, "Popen") as start):
            self.assertEqual(runner.run_selected(verify_only=True), 0)
            self.assertEqual(profile.read_bytes(), original)
            confirm.assert_not_called()
            self.assertEqual(runner.run_selected(), 0)
            self.assertEqual(profile.read_bytes(), original)
            start.assert_not_called()
            self.assertEqual(runner.run_selected(), 0)
            self.assertEqual(confirm.call_args_list, [mock.call(profile), mock.call(profile)])
            registered = json.loads(profile.read_bytes())
            self.assertEqual(registered["unrelated"], "preserved")
            self.assertEqual(registered["app_events"]["on_app_initialization_complete"]["libraries_to_register"],
                             [str(expected_path)])
            start.assert_called_once_with([str(self.current / launcher.DESKTOP_EXE)], cwd=self.current, env=mock.ANY)
            self.assertEqual(start.call_args.kwargs["env"]["GRIPTAPE_NODES_EDITOR_DIST"],
                             str((self.gold / launcher.EDITOR).parent))
            self.assertEqual(start.call_args.kwargs["env"]["GTN_DESKTOP_DISABLE_UPDATES"], "1")
            live.assert_called_once_with(self.library, start.call_args.kwargs["env"], started_at=mock.ANY)
            self.assertIs(live.call_args.kwargs["started_at"].tzinfo, timezone.utc)
            checks["ensure_no_pending_desktop_update"].assert_called_with(self.current)
            start.reset_mock()
            approved_helper = Path(runner.__file__).with_name(launcher.REGISTRATION_HELPER)
            helper_bytes = approved_helper.read_bytes()
            approved_helper.write_bytes(b"unapproved")
            with self.assertRaises(runner.LibraryRegistrationError):
                runner.run_selected()
            approved_helper.write_bytes(helper_bytes)
            start.assert_not_called()
            checks["ensure_no_pending_desktop_update"].side_effect = ValueError("A newer package is pending")
            with self.assertRaisesRegex(runner.DesktopUpgradeRequired, "newer package is pending"):
                runner.run_selected()
            start.assert_not_called()
            checks["ensure_no_pending_desktop_update"].side_effect = None
            (local_parent / "index.html").write_bytes(b"Modified editor parent")
            with self.assertRaisesRegex(ValueError, "approved HMB Desktop file"):
                runner.run_selected()
            start.assert_not_called()
            (local_parent / "index.html").write_bytes(b"Reviewed editor parent")
            (self.current / launcher.DESKTOP_EXE).write_bytes(b"New official Desktop")
            with self.assertRaisesRegex(ValueError, "Griptape Desktop was updated"):
                runner.run_selected()
            start.assert_not_called()

    def protected_fixture(self):
        """Build a tiny complete local archive and recovery source; never open Desktop."""
        import prepare_hmb_local_host as host

        _, manifest, receipt = self.install_fixture("1.1.4")
        approved = self.directory / "release-manifest.json"
        approved.write_bytes(manifest)
        metadata = self.gold / "hmb-host.json"
        record = json.loads(metadata.read_bytes())
        version = record["desktop"]
        (self.gold / "sq.version").write_text(
            f"<package><metadata><id>{host.VENDOR}</id><version>{version}</version><rid>win-x64</rid>"
            f"<channel>win-x64-stable</channel><mainExe>{host.EXECUTABLE}</mainExe></metadata></package>",
            encoding="utf-8")
        (self.current / "sq.version").write_bytes((self.gold / "sq.version").read_bytes())
        (self.gold / launcher.GUI_PYTHON).write_bytes(b"Test Python GUI")
        for name in (*launcher.CANONICAL_FILES, launcher.VELOPACK_ADDON):
            path = self.gold / name
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((self.current / name).read_bytes())
        local_parent = (self.gold / launcher.EDITOR).parent / "local-parent"
        local_parent.mkdir()
        (local_parent / "index.html").write_bytes(b"Private editor parent")
        helper = self.desktop_entry.read_bytes()
        metadata.unlink()
        self.desktop_entry.unlink()
        html = self.gold / launcher.EDITOR / "index-editor.html"
        recovery = host.stage_stock_recovery(self.gold, html.read_bytes())
        (self.gold / host.LAUNCHER).write_bytes(host.LAUNCH_BYTES)
        self.desktop_entry.write_bytes(helper)
        (self.gold / self.asset).parent.mkdir(parents=True, exist_ok=True)
        (self.gold / self.asset).write_bytes(self.overlay)
        record.update(files={str(name): launcher.digest(self.gold / name) for name in host.HOST_FILES},
                      recovery_files=recovery)
        metadata.write_bytes(encoded_json(record))
        return approved, receipt

    def select_protected(self):
        approved, receipt = self.protected_fixture()
        with mock.patch.object(launcher, "_shortcut_bytes", return_value=b"fixture link") as shortcut:
            launcher.select(self.gold, self.library, all_versions=True, manifest=approved, private_editor=True,
                            local_updates=True)
        if os.name == "nt":
            shortcut.assert_called_once()
            self.assertEqual(shortcut.call_args.args[0], self.home / launcher.SILENT)
        runner = self.load_active_runner()
        spec = json.loads(Path(runner.__file__).with_name(launcher.SPEC).read_bytes())
        self.assertTrue(spec["isolated"])
        current, = (self.home / "isolated").glob("*/ai.griptape.nodes.desktop/current")
        return runner, spec, current, receipt

    @unittest.skipUnless(os.name == "nt", "Windows retained Desktop host")
    def test_protected_launch_uses_separate_host_even_after_vendor_switch(self):
        runner, _, current, _ = self.select_protected()
        vendor_exe = self.current / launcher.DESKTOP_EXE
        vendor_exe.write_bytes(b"New unreviewed Desktop")
        pending = self.vendor / "packages" / "newer-full.nupkg"
        pending.parent.mkdir()
        pending.write_bytes(b"Preserve pending update")
        with (mock.patch.object(runner, "_ensure_closed_hidden"),
              mock.patch.object(runner.sys, "executable", str(self.gold / launcher.GUI_PYTHON)),
              mock.patch.object(runner, "launch_current", return_value=0) as start):
            self.assertEqual(runner.run_selected(verify_only=True), 0)
            start.assert_not_called()
            self.assertEqual(runner.run_selected(), 0)
            start.assert_called_once()
            self.assertEqual(start.call_args.args, (current, self.desktop_entry, (self.gold / launcher.EDITOR).parent))
            self.assertTrue(start.call_args.kwargs["isolated"])
            self.assertEqual(start.call_args.kwargs["registration"][0], self.library)
            self.assertNotEqual(current.parent, self.vendor)
            (self.gold / launcher.GUI_PYTHON).write_bytes(b"Wrong GUI interpreter")
            with self.assertRaisesRegex(ValueError, "selected Desktop Python"):
                runner.run_selected()
        self.assertEqual(vendor_exe.read_bytes(), b"New unreviewed Desktop")
        self.assertEqual(pending.read_bytes(), b"Preserve pending update")

    @unittest.skipUnless(os.name == "nt", "Windows retained Desktop host")
    def test_isolation_preserves_protocol_disables_only_local_updater_and_has_no_console(self):
        runner, _, current, _ = self.select_protected()
        import runpy
        checks = runpy.run_path(str(self.desktop_entry))
        checks["verify_protocol"] = mock.Mock()
        original = os.environ.get("GTN_DESKTOP_DISABLE_UPDATES")
        with (mock.patch.object(runner.runpy, "run_path", return_value=checks),
              mock.patch.object(runner.subprocess, "check_output", return_value=b"") as check,
              mock.patch.object(runner.subprocess, "Popen") as start):
            runner.launch_current(current, self.desktop_entry, (self.gold / launcher.EDITOR).parent, isolated=True)
        checks["verify_protocol"].assert_called_once_with(self.vendor)
        self.assertEqual(check.call_args.kwargs["creationflags"], runner.subprocess.CREATE_NO_WINDOW)
        self.assertEqual(start.call_args.args[0], [str(current / launcher.DESKTOP_EXE)])
        self.assertEqual(start.call_args.kwargs["env"]["GTN_DESKTOP_DISABLE_UPDATES"], "1")
        self.assertEqual(os.environ.get("GTN_DESKTOP_DISABLE_UPDATES"), original)

    @unittest.skipUnless(os.name == "nt", "Windows retained Desktop host")
    def test_retained_sdk_change_and_unapproved_library_are_blocked(self):
        runner, _, current, _ = self.select_protected()
        with (mock.patch.object(runner, "_ensure_closed_hidden"),
              mock.patch.object(runner.sys, "executable", str(self.interpreter)),
              mock.patch.object(runner, "launch_current") as start):
            unexpected = current / "unapproved.dll"
            unexpected.write_bytes(b"unexpected")
            with self.assertRaisesRegex(ValueError, "unapproved.dll"):
                runner.run_selected()
            unexpected.unlink()
            (current / launcher.ENGINE / ".version").write_bytes(b"Unknown SDK")
            with self.assertRaisesRegex(ValueError, "retained Desktop file changed"):
                runner.run_selected()
            (self.library / "griptape-nodes-library.json").write_bytes(b"Other library")
            with self.assertRaises(runner.LibraryRegistrationError):
                runner.run_selected()
            start.assert_not_called()

    @unittest.skipUnless(os.name == "nt", "Windows retained Desktop host")
    def test_transition_rolls_back_and_quarantines_failed_launch(self):
        runner, selection, current, receipt = self.select_protected()
        marker = Path(runner.__file__).with_name("next-host-failed")
        candidate = self.gold.parent / "desktop-0.35.0-deadbeef-11223344"
        selection["next_host"] = {"gold": candidate.name, "binding": {},
                                  "manifest_sha256": receipt["source_manifest_sha256"],
                                  "preflight_sha256": "1" * 64}
        with (mock.patch.object(runner, "_checked_runtime", side_effect=lambda path,*_: (path, None, None)),
              mock.patch.object(runner, "_ensure_closed_hidden") as closed,
              mock.patch.object(runner, "launch_current", side_effect=[0, runner.LibraryRegistrationError("failed"), 0, 0]) as start):
            def run(verify=False):
                return runner._run_protected(selection, self.gold, receipt, mock.sentinel.registration, verify_only=verify)
            run(True)
            self.assertFalse(marker.exists())
            start.assert_not_called()
            self.assertEqual(run(), 0)
            self.assertEqual(start.call_args.args[0], candidate)
            self.assertFalse(marker.exists())
            self.assertEqual(run(), 0)
            self.assertEqual([call.args[0] for call in start.call_args_list], [candidate, candidate, self.gold])
            self.assertEqual(marker.read_text(), "1" * 64)
            closed.assert_called_once()
            self.assertEqual(run(), 0)
            self.assertEqual(start.call_args.args[0], self.gold)
            marker.unlink()
            receipt["source_manifest_sha256"] = "a" * 64
            self.assertIsNone(runner._pending_transition(selection, receipt, marker.parent))

    @unittest.skipUnless(os.name == "nt", "Windows retained Desktop host")
    def test_transition_never_terminates_or_relaunches_a_live_session(self):
        runner, selection, _, receipt = self.select_protected()
        selection["next_host"] = {"gold": "desktop-0.35.0-deadbeef-11223344", "binding": {},
                                  "manifest_sha256": receipt["source_manifest_sha256"],
                                  "preflight_sha256": "2" * 64}
        with (mock.patch.object(runner, "_checked_runtime", return_value=(self.current, None, None)),
              mock.patch.object(runner, "_ensure_closed_hidden", side_effect=RuntimeError("another session")),
              mock.patch.object(runner, "launch_current", side_effect=runner.LibraryRegistrationError("startup")) as start):
            with self.assertRaisesRegex(runner.LibraryRegistrationError, "다음 실행"):
                runner._run_protected(selection, self.gold, receipt, mock.sentinel.registration, verify_only=False)
            start.assert_called_once()
            self.assertIsNone(runner._pending_transition(selection, receipt, Path(runner.__file__).parent))

    @unittest.skipUnless(os.name == "nt", "Windows retained Desktop host")
    def test_missing_transition_evidence_preserves_the_previous_selection(self):
        self.select_protected()
        stable = self.home / launcher.STABLE
        original = stable.read_bytes()
        with self.assertRaisesRegex(ValueError, "completed checks"):
            launcher.select(self.gold, self.library, all_versions=True, manifest=self.directory / "release-manifest.json",
                            private_editor=True, local_updates=True, next_gold=self.gold)
        self.assertEqual(stable.read_bytes(), original)

    @unittest.skipUnless(os.name == "nt", "Windows GUI shortcut")
    def test_gui_shortcut_targets_the_verified_pythonw_without_cmd(self):
        runner, _, _, _ = self.select_protected()
        link = self.home / "fixture.lnk"
        target = Path(runner.__file__).parent
        with mock.patch.object(launcher.subprocess, "run", wraps=launcher.subprocess.run) as run:
            data = launcher._shortcut_bytes(link, self.home, self.gold, target)
            self.assertFalse(link.exists())
            self.assertEqual(int.from_bytes(data[:4], "little"), 0x4C)
            self.assertEqual(run.call_args.kwargs["creationflags"], launcher.subprocess.CREATE_NO_WINDOW)
            env = run.call_args.kwargs["env"]
            self.assertEqual(env["HMB_GUI"], str(self.gold / launcher.GUI_PYTHON))
            self.assertEqual(env["HMB_RUNNER"], str(target / launcher.RUNNER))
            link.write_bytes(data)
            self.assertTrue(launcher._shortcut_bytes(link, self.home, self.gold, target))

    def test_shortcut_write_failure_restores_previous_selection(self):
        self.home.mkdir(exist_ok=True)
        stable, link = self.home / launcher.STABLE, self.home / launcher.SILENT
        stable.write_bytes(launcher.MARKER + b"prior")
        link.write_bytes(b"old link")
        replace = os.replace

        def fail_link(source, target):
            if target == link:
                raise OSError("shortcut in use")
            return replace(source, target)

        with mock.patch.object(launcher.os, "replace", side_effect=fail_link):
            with self.assertRaisesRegex(OSError, "shortcut in use"):
                launcher._publish_launchers({stable: launcher.MARKER + b"updated", link: b"new link"})
        self.assertEqual(stable.read_bytes(), launcher.MARKER + b"prior")
        self.assertEqual(link.read_bytes(), b"old link")
        self.assertFalse(list(self.home.glob(".select-*")))

    @unittest.skipUnless(os.name == "nt", "Windows retained Desktop host")
    def test_pending_private_update_cannot_trigger_vendor_recovery(self):
        runner, _, current, _ = self.select_protected()
        import runpy
        checks = runpy.run_path(str(self.desktop_entry))
        checks["verify_protocol"] = mock.Mock()
        checks["ensure_no_pending_desktop_update"] = mock.Mock(side_effect=ValueError("Unexpected package"))
        with (mock.patch.object(runner.runpy, "run_path", return_value=checks),
              mock.patch.object(runner, "_ensure_closed_hidden"),
              mock.patch.object(runner.subprocess, "Popen") as start):
            with self.assertRaisesRegex(ValueError, "unapproved pending update") as trapped:
                runner.launch_current(current, self.desktop_entry, (self.gold / launcher.EDITOR).parent, isolated=True)
            self.assertNotIsInstance(trapped.exception, runner.DesktopUpgradeRequired)
            start.assert_not_called()

    @unittest.skipUnless(os.name == "nt", "Windows retained Desktop host")
    def test_trial_proof_cannot_be_reused_for_another_library_or_overlay(self):
        runner, selection, _, receipt = self.select_protected()
        binding = selection["canonical_host"]
        receipt["native_editor_patch"] = {"candidate_sha256": "a" * 64}
        with self.assertRaisesRegex(ValueError, "different editor overlay"):
            runner.verify_private_editor(binding, receipt, self.gold, vendor_required=False)
        binding["transition_approval"] = {
            "installed_overlay": "a" * 64, "tested_overlay": binding["overlay_sha256"],
            "manifest": receipt["source_manifest_sha256"], "preflight": "b" * 64, "desktop_evidence": "c" * 64,
        }
        runner.verify_private_editor(binding, receipt, self.gold, vendor_required=False)
        binding["transition_approval"]["manifest"] = "d" * 64
        with self.assertRaisesRegex(ValueError, "different editor overlay"):
            runner.verify_private_editor(binding, receipt, self.gold, vendor_required=False)

    @unittest.skipUnless(os.name == "nt", "Windows retained Desktop host")
    def test_busy_session_does_not_quarantine_candidate_or_open_any_desktop(self):
        runner, _, _, _ = self.select_protected()
        marker = Path(runner.__file__).with_name("next-host-failed")
        with (mock.patch.object(runner, "_ensure_closed_hidden", side_effect=RuntimeError("running")),
              mock.patch.object(runner.sys, "executable", str(self.interpreter)),
              mock.patch.object(runner, "_run_protected") as start):
            with self.assertRaisesRegex(RuntimeError, "running"):
                runner.run_selected()
            start.assert_not_called()
            self.assertFalse(marker.exists())

    @unittest.skipUnless(os.name == "nt", "Windows retained Desktop host")
    def test_unreviewed_vendor_cannot_enrol_a_new_fallback(self):
        approved, _ = self.protected_fixture()
        (self.current / launcher.DESKTOP_EXE).write_bytes(b"Other version")
        with self.assertRaises(launcher.DesktopUpgradeRequired):
            launcher.select(self.gold, self.library, all_versions=True, manifest=approved, private_editor=True,
                            local_updates=True)
        self.assertFalse((self.home / launcher.STABLE).exists())
        self.assertFalse((self.home / "isolated").exists())

    @unittest.skipUnless(os.name == "nt", "Windows retained Desktop host")
    def test_vendor_change_preserves_only_identical_previous_enrolment(self):
        _, spec, _, receipt = self.select_protected()
        (self.current / launcher.DESKTOP_EXE).write_bytes(b"Other version")
        binding = spec["canonical_host"]
        launcher._verify_baseline(self.gold, binding, receipt)
        binding["desktop_version"] = "0.35.0"
        with self.assertRaises(launcher.DesktopUpgradeRequired):
            launcher._verify_baseline(self.gold, binding, receipt)

    def test_local_mcp_key_lifetime_and_existing_config(self):
        import hmb_library_registration as registration

        tools = vars(registration)
        env = {"APPDATA": str(self.directory)}
        clean = env.copy()
        first = launcher._desktop_mcp_token(env, tools)
        self.assertGreaterEqual(len(first), 32)
        self.assertEqual(first, env[launcher._MCP_TOKEN])
        self.assertNotEqual(first, launcher._desktop_mcp_token(clean.copy(), tools))
        self.assertEqual("preset", launcher._desktop_mcp_token({**clean, launcher._MCP_TOKEN: "preset"}, tools))
        self.assertIsNone(launcher._desktop_mcp_token({**clean, "GTN_MCP_SERVER_HOST": "0.0.0.0"}, tools))
        self.assertIsNone(launcher._desktop_mcp_token({**clean, launcher._MCP_TOKEN: "a\nb"}, tools))
        path = registration.desktop_config_path(clean)
        self.assertFalse(path.exists())
        path.parent.mkdir(parents=True, exist_ok=True)
        (path.parent / ".env").write_text("GTN_ENGINE_ACCESS_TOKEN=fixture", encoding="utf-8")
        if importlib.util.find_spec("dotenv"):
            self.assertEqual("fixture", launcher._desktop_mcp_token(clean, tools))
            path.write_text(json.dumps({"workspace_directory": str(self.library)}), encoding="utf-8")
            (self.library / ".env").write_text("GTN_ENGINE_ACCESS_TOKEN=workspace", encoding="utf-8")
            self.assertEqual("workspace", launcher._desktop_mcp_token(clean, tools))
        else:
            self.assertIsNone(launcher._desktop_mcp_token(clean, tools))
        self.assertNotIn(launcher._MCP_TOKEN, clean)

    def test_local_mcp_requires_the_owned_listener_before_auth(self):
        log, started, lines = self.session_fixture()
        log.write_text("".join(lines), encoding="utf-8")
        manifest = self.library / "griptape-nodes-library.json"
        with (mock.patch.object(launcher.socket, "create_connection"),
              mock.patch.object(launcher, "_is_desktop_listener", return_value=False) as owner,
              mock.patch.object(launcher, "_query_running_hmb_library",
                                return_value=(manifest, {"FixtureHMBNode"})) as query,
              mock.patch("builtins.print") as notice):
            def verify():
                launcher.verify_running_hmb_library(self.library, os.environ, started_at=started,
                                                    desktop=mock.Mock(**{"poll.return_value": None}),
                                                    current=self.current, token="local-test")
            verify()
            query.assert_not_called()
            self.assertIn("Node list not verified", notice.call_args.args[0])
            owner.return_value = True
            verify()
            query.assert_called_once()
            self.assertEqual("local-test", query.call_args.kwargs["token"])
            self.assertNotIn("local-test", str(notice.call_args_list))

    def test_quit_during_launch_cannot_attach_to_the_next_desktop(self):
        _, started, _ = self.session_fixture()
        desktop = mock.Mock()
        with (mock.patch.object(launcher.socket, "create_connection", side_effect=ConnectionRefusedError) as connect,
              mock.patch.object(launcher, "sleep"),
              mock.patch.object(launcher, "_query_running_hmb_library") as query,
              mock.patch.object(launcher, "_session_registration_ready") as log):
            def verify():
                launcher.verify_running_hmb_library(self.library, os.environ, started_at=started, desktop=desktop)
            desktop.poll.side_effect = [None, 0]
            with self.assertRaises(launcher._DesktopClosedDuringStartup):
                verify()
            connect.assert_called_once()
            desktop.poll.side_effect = [9]
            with self.assertRaisesRegex(launcher.LibraryRegistrationError, "종료 코드 9"):
                verify()
            desktop.poll.side_effect = [None, 0]
            connect.side_effect = None
            with self.assertRaises(launcher._DesktopClosedDuringStartup):
                verify()
            log.assert_not_called()
            query.assert_not_called()

    def test_local_mcp_includes_bearer_on_every_call(self):
        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.headers = {"mcp-session-id": "local-session"}
        values = [
            {"libraries": [launcher.PRODUCT]},
            {"library_json_path": str(self.library / "griptape-nodes-library.json")},
            {"node_types": ["FixtureHMBNode"]},
        ]
        response.read.side_effect = [b'{"result":{}}'] + [
            encoded_json({"result": {"content": [{"text": json.dumps({"ok": True, **item})}]}})
            for item in values
        ]
        with mock.patch.object(launcher, "build_opener") as opener:
            opener.return_value.open.return_value = response
            _, nodes = launcher._query_running_hmb_library(8125, 1, token="fixture")
            self.assertEqual(nodes, {"FixtureHMBNode"})
            self.assertIsInstance(opener.call_args.args[1], launcher._NoRedirect)
            calls = opener.return_value.open.call_args_list
            self.assertEqual(len(calls), 5)
            for call in calls:
                request = call.args[0]
                self.assertEqual(request.full_url, "http://127.0.0.1:8125/mcp/")
                self.assertEqual(request.get_header("Authorization"), "Bearer fixture")
                self.assertNotIn(b"fixture", request.data)

    def test_runtime_registration_requires_the_approved_source_and_all_node_types(self):
        self.install_fixture("1.0.38")
        manifest = self.library / "griptape-nodes-library.json"
        expected = {"FixtureHMBNode"}
        with mock.patch.object(launcher, "_query_running_hmb_library", return_value=(manifest, expected)) as check:
            launcher.verify_running_hmb_library(self.library, {})
            self.assertEqual(check.call_args.args[0], 8125)
            for wrong in ((self.directory / manifest.name, expected), (manifest, set())):
                with self.subTest(wrong=wrong):
                    check.return_value = wrong
                    with self.assertRaises(launcher.LibraryRegistrationError):
                        launcher.verify_running_hmb_library(self.library, {})

    def test_runtime_registration_waits_for_initial_library_loading(self):
        self.install_fixture("1.0.38")
        not_ready = launcher.LibraryRegistrationError("Library loading started after MCP")
        with (mock.patch.object(launcher, "_query_running_hmb_library", side_effect=[not_ready,
                    (self.library / "griptape-nodes-library.json", {"FixtureHMBNode"})]) as check,
              mock.patch.object(launcher, "sleep")):
            launcher.verify_running_hmb_library(self.library, {})
            self.assertEqual(check.call_count, 2)

    def session_fixture(self):
        self.install_fixture("1.0.88")
        log = self.directory / "Griptape Nodes/logs/engine/session.log"
        log.parent.mkdir(parents=True)
        manifest = str(self.library / "griptape-nodes-library.json")
        cells = ["OK - HMB_GP_Production v1.0.88", "(GOOD)"]
        cells.extend(manifest[i:i + 34] for i in range(0, len(manifest), 34))
        lines = [f"│ │ {cell:<34} │                                    │ │" for cell in cells]
        lines += ["│ ├────────┼────┤ │", "┌──── Griptape Nodes Engine Started ────┐"]
        stamp = datetime.now(timezone.utc) - timedelta(seconds=3)
        started = (stamp - timedelta(seconds=1)).astimezone(timezone(timedelta(hours=9)))
        prefix = stamp.isoformat(timespec="milliseconds").replace("+00:00", "Z") + " | stdout | "
        return log, started, [prefix + line + "\n" for line in lines]

    def test_desktop_034_early_divider_requires_exact_adjacent_records(self):
        log, started, lines = self.session_fixture()
        manifest = self.library / "griptape-nodes-library.json"
        prefix = lines[0].split("│", 1)[0]

        def cell(value):
            return f"{prefix}│ │ {value:<34} │                                    │ │\n"

        folder = cell(str(self.library) + os.sep)
        divider, banner = lines[-2:]
        filename = cell(manifest.name)
        other = cell("! - Griptape Nodes Library v0.94.0")
        records = "".join([*lines[:2], folder, divider, filename, other, divider, banner])
        log.write_text(records, encoding="utf-8")
        self.assertTrue(launcher._session_registration_ready(log, manifest, "1.0.88", started))
        for label, invalid in {
            "directory": records.replace(folder, cell(str(self.library) + "-other" + os.sep)),
            "version": records.replace("v1.0.88", "v1.0.87"),
            "failed": records.replace("(GOOD)", "(FLAWED)"),
            "interleaved": records.replace(filename, other + filename),
            "other time": records.replace(filename, filename.replace(prefix, started.isoformat() + " | stdout | ")),
            "other stream": records.replace(filename, filename.replace("stdout", "stderr")),
            "nonempty right": records.replace(filename, filename.replace("│                                    │", "│ Invalid │")),
            "wrong file": records.replace(filename, cell("other-library.json")),
            "no file": records.replace(filename, ""),
            "no next status": records.replace(other, cell("partial")),
            "same product": records.replace(other, cell("OK - HMB_GP_Production v1.0.88")),
        }.items():
            log.write_text(invalid, encoding="utf-8")
            with self.subTest(label=label), self.assertRaises(launcher.LibraryRegistrationError):
                launcher._session_registration_ready(log, manifest, "1.0.88", started)
        log.write_text(records.replace(banner, ""), encoding="utf-8")
        self.assertFalse(launcher._session_registration_ready(log, manifest, "1.0.88", started))

    def test_desktop_034_swapped_path_tail_must_still_match_the_exact_manifest(self):
        log, started, lines = self.session_fixture()
        manifest = self.library / "griptape-nodes-library.json"
        prefix = lines[0].split("│", 1)[0]

        def cell(value):
            return f"{prefix}│ │ {value:<34} │                                    │ │\n"

        head = cell(str(self.library.parent) + os.sep)
        folder = cell(self.library.name + os.sep)
        filename = cell(manifest.name)
        divider, banner = lines[-2:]
        records = "".join([*lines[:2], head, filename, folder, divider, banner])
        log.write_text(records, encoding="utf-8")
        self.assertTrue(launcher._session_registration_ready(log, manifest, "1.0.88", started))
        for label, invalid in {
            "wrong root": records.replace(head, cell(str(self.directory / "elsewhere") + os.sep)),
            "wrong folder": records.replace(folder, cell("other" + os.sep)),
            "other filename": records.replace(filename, cell("other.json")),
            "different timestamp": records.replace(folder, folder.replace(prefix, started.isoformat() + " | stdout | ")),
            "intervening log": records.replace(folder, prefix + "unrelated\n" + folder),
            "another row": records.replace(folder, divider + folder),
            "other stream": records.replace(folder, folder.replace("stdout", "stderr")),
            "diagnostic": records.replace(filename, filename.replace("│                                    │", "│ Invalid │")),
            "failed": records.replace("(GOOD)", "(FLAWED)"),
            "another version": records.replace("v1.0.88", "v1.0.87"),
        }.items():
            log.write_text(invalid, encoding="utf-8")
            with self.subTest(label=label), self.assertRaises(launcher.LibraryRegistrationError):
                launcher._session_registration_ready(log, manifest, "1.0.88", started)
        log.write_text(records.replace(banner, ""), encoding="utf-8")
        self.assertFalse(launcher._session_registration_ready(log, manifest, "1.0.88", started))

    def test_desktop_034_path_head_before_ok_requires_one_exact_stdout_row(self):
        log, started, lines = self.session_fixture()
        prefix = lines[0].split("│", 1)[0]
        banner = lines[-1]
        divider = prefix + "│ ├" + "─" * 36 + "┼" + "─" * 36 + "┤ │\n"
        manifest = Path("C:/Users/qa_hmb/Documents/GriptapeNodes/libraries/HMB_GP_Production/griptape-nodes-library.json")

        def cell(left, right=""):
            return f"{prefix}│ │ {left:<34} │ {right:<34} │ │\n"

        head, folder, filename = [cell(str(manifest)[i:i + 34]) for i in range(0, len(str(manifest)), 34)]
        status = cell("OK - HMB_GP_Production v1.0.96", "No problems detected.")
        good = cell("(GOOD)")
        records = "".join([divider, head, status, good, folder, filename, divider, banner])

        def ready(text):
            log.write_text(text, encoding="utf-8")
            return launcher._session_registration_ready(log, manifest, "1.0.96", started)

        self.assertTrue(ready(records))
        self.assertFalse(ready(records.replace(banner, "")))
        for label, invalid in {
            "other root": records.replace("qa_hmb", "qa_old"),
            "other directory": records.replace("Nodes", "Cache", 1),
            "wrong manifest": records.replace(filename, cell("other.json")),
            "missing separator": records.replace(divider, "", 1),
            "missing final separator": records.replace(divider + banner, banner),
            "extra record": records.replace(head, head + prefix + "unrelated\n"),
            "another library": records.replace(head, head + cell("OK - Other v0.1")),
            "different row": records.replace(head, head + divider),
            "diagnostic": records.replace("No problems detected.", "Invalid library"),
            "nonempty detail": records.replace(folder, folder.replace("│                                    │", "│ Invalid │")),
            "other stream": records.replace(head, head.replace("stdout", "stderr")),
            "failed": records.replace("(GOOD)", "(FLAWED)"),
            "other version": records.replace("v1.0.96", "v1.0.95"),
            "new session": records.replace(status, prefix + "• Loading Griptape\n" + status),
            "new session before banner": records.replace(banner, prefix + "• Loading Griptape\n" + banner),
        }.items():
            with self.subTest(case=label), self.assertRaises(launcher.LibraryRegistrationError):
                ready(invalid)
        for i, line in enumerate(records.splitlines(keepends=True)[:-1]):
            changed = records.splitlines(keepends=True)
            changed[i] = line.replace(prefix, started.isoformat() + " | stdout | ")
            with self.subTest(timestamp_record=i), self.assertRaises(launcher.LibraryRegistrationError):
                ready("".join(changed))

    def test_access_denial_uses_fresh_session_without_retrying_mcp(self):
        log, started, lines = self.session_fixture()
        log.write_text("".join(lines), encoding="utf-8")
        for code in (401, 403):
            denied = HTTPError("http://127.0.0.1:8125/mcp/", code, "Denied", {}, None)
            with (self.subTest(code=code),
                  mock.patch.object(launcher, "_query_running_hmb_library", side_effect=denied) as query,
                  mock.patch.object(launcher, "sleep") as delay, mock.patch("builtins.print") as notice):
                launcher.verify_running_hmb_library(self.library, os.environ, started_at=started)
                query.assert_called_once()
                delay.assert_not_called()
                self.assertIn("session.log", notice.call_args.args[0])
                self.assertIn("Node list not verified", notice.call_args.args[0])

    def test_session_denies_stale_incomplete_and_wrong_registration(self):
        log, started, lines = self.session_fixture()
        denied = HTTPError("http://127.0.0.1:8125/mcp/", 401, "Denied", {}, None)
        records = "".join(lines)
        cases = {
            "wrong version": records.replace("v1.0.88", "v1.0.86"),
            "wrong path": records.replace(lines[2], lines[2].replace("│ │ ", "│ │ other-", 1)),
            "failed": records.replace("OK - ", "! - "),
            "not good": records.replace("(GOOD)", "(FLAWED)"),
            "no engine": "".join(lines[:-1]),
            "stale": records,
            "mixed sessions": "".join(lines[:-1]) + lines[-1].replace(lines[-1].split(" | ")[0],
                (started + timedelta(seconds=3)).isoformat()),
        }
        for label, text in cases.items():
            log.write_text(text, encoding="utf-8")
            cutoff = started + timedelta(seconds=2) if label in ("stale", "mixed sessions") else started
            with (self.subTest(case=label), mock.patch.object(launcher, "_query_running_hmb_library", side_effect=denied),
                  self.assertRaises(launcher.LibraryRegistrationError)):
                launcher.verify_running_hmb_library(self.library, os.environ, started_at=cutoff, wait_seconds=0.05)

    def test_auth_fallback_waits_for_complete_startup_but_never_overrides_mcp_results(self):
        log, started, lines = self.session_fixture()
        log.write_text("".join(lines[:-1]), encoding="utf-8")
        denied = HTTPError("http://127.0.0.1:8125/mcp/", 403, "Denied", {}, None)
        with (mock.patch.object(launcher, "_query_running_hmb_library", side_effect=denied) as query,
              mock.patch.object(launcher, "sleep", side_effect=lambda _: log.write_text("".join(lines), encoding="utf-8"))):
            launcher.verify_running_hmb_library(self.library, os.environ, started_at=started, wait_seconds=1)
            query.assert_called_once()
        with (mock.patch.object(launcher, "_session_registration_ready", side_effect=AssertionError("Unexpected fallback")),
              mock.patch.object(launcher, "_query_running_hmb_library") as query):
            query.return_value = (self.library / "griptape-nodes-library.json", set())
            with self.assertRaises(launcher.LibraryRegistrationError):
                launcher.verify_running_hmb_library(self.library, os.environ, started_at=started)
            query.side_effect = HTTPError("http://127.0.0.1:8125/mcp/", 404, "Missing", {}, None)
            with self.assertRaises(launcher.LibraryRegistrationError):
                launcher.verify_running_hmb_library(self.library, os.environ, started_at=started, wait_seconds=0.05)

    def test_runtime_registration_error_notifies_without_recovery_or_relaunch(self):
        error = launcher.LibraryRegistrationError("HMB not registered")
        with (mock.patch.object(launcher, "run_selected", side_effect=error) as start,
              mock.patch.object(launcher, "notify_library_registration_error") as notice,
              mock.patch.object(launcher, "recover_selected_desktop") as recover):
            self.assertEqual(launcher.run_interactive(), 1)
            start.assert_called_once_with(verify_only=False)
            notice.assert_called_once_with(str(error))
            recover.assert_not_called()

    def test_upgrade_dialog_includes_active_version_and_recovery(self):
        self.current.mkdir(exist_ok=True)
        (self.current / "sq.version").write_bytes(b"<package><metadata><version>0.34.0</version></metadata></package>")
        gui = mock.Mock()
        import ctypes
        with mock.patch.object(ctypes, "windll", gui):
            gui.user32.MessageBoxW.return_value = 1
            self.assertTrue(launcher.notify_desktop_upgrade("Cached Desktop 0.35.0"))
            gui.user32.MessageBoxW.return_value = 2
            self.assertFalse(launcher.notify_desktop_upgrade("Cached Desktop 0.35.0"))
        parameters = gui.user32.MessageBoxW.call_args.args
        self.assertIn("0.34.0", parameters[1])
        self.assertIn("0.35.0", parameters[1])
        self.assertIn("복구 필요", parameters[2])

    def test_accepted_upgrade_recovers_before_relaunch(self):
        mismatch = launcher.DesktopUpgradeRequired("Different Desktop")
        operations = mock.Mock()
        operations.run.side_effect = [mismatch, 0]
        operations.confirm.return_value = True
        with (mock.patch.object(launcher, "run_selected", operations.run),
              mock.patch.object(launcher, "notify_desktop_upgrade", operations.confirm),
              mock.patch.object(launcher, "recover_selected_desktop", operations.recover)):
            self.assertEqual(launcher.run_interactive(), 0)
        self.assertEqual(operations.mock_calls, [mock.call.run(verify_only=False),
                         mock.call.confirm(str(mismatch)), mock.call.recover(), mock.call.run()])

    def test_cancel_ends_this_attempt_and_the_next_launch_prompts_again(self):
        mismatch = launcher.DesktopUpgradeRequired("New Desktop")
        with (mock.patch.object(launcher, "run_selected", side_effect=[mismatch, mismatch, 0]) as run,
              mock.patch.object(launcher, "notify_desktop_upgrade", side_effect=[False, True]) as notify,
              mock.patch.object(launcher, "recover_selected_desktop") as repair):
            self.assertEqual(launcher.run_interactive(), 0)
            notify.assert_called_once_with(str(mismatch))
            repair.assert_not_called()
            self.assertEqual(run.call_count, 1)

            self.assertEqual(launcher.run_interactive(), 0)
            self.assertEqual(notify.call_args_list, [mock.call(str(mismatch)), mock.call(str(mismatch))])
            repair.assert_called_once_with()
            self.assertEqual(run.call_args_list, [mock.call(verify_only=False), mock.call(verify_only=False), mock.call()])

    def test_verification_never_prompts_or_repairs(self):
        with (mock.patch.object(launcher, "run_selected", side_effect=launcher.DesktopUpgradeRequired("New Desktop")),
              mock.patch.object(launcher, "notify_desktop_upgrade") as notify,
              mock.patch.object(launcher, "recover_selected_desktop") as repair):
            with self.assertRaises(launcher.DesktopUpgradeRequired):
                launcher.run_interactive(verify_only=True)
            notify.assert_not_called()
            repair.assert_not_called()

    def test_local_registration_uses_authenticated_mcp_on_both_reviewed_hosts(self):
        checks = {"ensure_desktop_closed": mock.Mock(), "verify_protocol": mock.Mock()}
        registration = (self.library, "a" * 64, {"ensure_hmb_registration": mock.Mock(
            side_effect=lambda *_args, **_kwargs: nullcontext({"status": "ready"}))})
        for desktop in ("0.34.0", "0.35.0"):
            (self.current / "sq.version").write_bytes(
                f"<package><metadata><version>{desktop}</version></metadata></package>".encode("ascii"))
            with (self.subTest(desktop=desktop), mock.patch.object(launcher.runpy, "run_path", return_value=checks),
                  mock.patch.object(launcher.subprocess, "Popen") as start,
                  mock.patch.object(launcher, "_desktop_mcp_token", return_value="fixture") as token,
                  mock.patch.object(launcher, "verify_running_hmb_library") as verify):
                launcher.launch_current(self.current, self.desktop_entry, local_updates=True, registration=registration)
                token.assert_called_once()
                start.assert_called_once()
                verify.assert_called_once_with(self.library, start.call_args.kwargs["env"], started_at=mock.ANY,
                                               desktop=start.return_value, current=self.current, token="fixture")

    def test_local_keeps_updates_enabled_but_never_starts_bare_editor_on_pending_switch(self):
        editor = self.gold / launcher.EDITOR
        checks = {"ensure_desktop_closed": mock.Mock(), "verify_protocol": mock.Mock(),
                  "pending_desktop_updates": mock.Mock(side_effect=[(), (Path("queued.nupkg"),)])}
        with (mock.patch.dict(os.environ, {"GTN_DESKTOP_DISABLE_UPDATES": "1",
                                           "GRIPTAPE_NODES_EDITOR_DIST": "other-editor"}),
              mock.patch.object(launcher.runpy, "run_path", return_value=checks),
              mock.patch.object(launcher.subprocess, "Popen") as start):
            launcher.launch_current(self.current, self.desktop_entry, editor, local_updates=True)
            with self.assertRaises(launcher.LocalDesktopReviewRequired):
                launcher.launch_current(self.current, self.desktop_entry, editor, local_updates=True)
        start.assert_called_once()
        old_env = start.call_args.kwargs["env"]
        self.assertEqual(start.call_args.kwargs["cwd"], self.vendor)
        self.assertNotIn("GTN_DESKTOP_DISABLE_UPDATES", old_env)
        self.assertEqual(old_env["GRIPTAPE_NODES_EDITOR_DIST"], str(editor))

    def test_local_review_preserves_new_desktop_until_compatible_editor_is_registered(self):
        identity = ("1.0.38", {"mode": "all", "private_editor": True, "local_updates": True,
                               "canonical_host": {}}, self.gold, self.interpreter, {})
        mismatch = launcher.DesktopUpgradeRequired("Installed Desktop differs")
        with (mock.patch.object(launcher, "reviewed_selection", return_value=identity),
              mock.patch.object(launcher, "approved_helper"),
              mock.patch.object(launcher, "verify_private_editor", side_effect=mismatch),
              mock.patch.object(launcher, "recover_selected_desktop") as restore,
              mock.patch.object(launcher, "notify_local_desktop_review", return_value=False) as notify,
              mock.patch.object(launcher, "launch_current") as start):
            self.assertEqual(launcher.run_interactive(), 0)
            with self.assertRaises(launcher.LocalDesktopReviewRequired):
                launcher.run_interactive(verify_only=True)
        notify.assert_called_once()
        self.assertIn(str(mismatch), notify.call_args.args[0])
        restore.assert_not_called()
        start.assert_not_called()

    def test_local_recovers_and_revalidates_only_after_explicit_choice(self):
        with (mock.patch.object(launcher, "run_selected",
                                side_effect=[launcher.LocalDesktopReviewRequired("changed"), 0]) as run,
              mock.patch.object(launcher, "notify_local_desktop_review", return_value=True) as notify,
              mock.patch.object(launcher, "recover_selected_desktop") as restore):
            self.assertEqual(launcher.run_interactive(), 0)
        notify.assert_called_once_with("changed")
        restore.assert_called_once_with()
        self.assertEqual(run.call_count, 2)

    def test_new_unreviewed_desktop_never_opens_a_production_flow(self):
        import hmb_review_upstream
        self.assertEqual(set(launcher.REVIEWED_LOCAL_DESKTOPS), set(hmb_review_upstream.REVIEWED_DESKTOP_COMPONENTS))
        with mock.patch.object(launcher, "desktop_version", return_value="0.36.0"):
            with self.assertRaisesRegex(ValueError, "node creation"):
                launcher.verify_updated_local_stock({"desktop_version": "0.35.0"})

    def test_stock_signature_alone_cannot_prove_rodong_and_hmb_are_ready(self):
        entry = f"{launcher.EDITOR}/index-editor.html"
        bundle = f"{launcher.EDITOR}/assets/index-stock.js"
        (self.current / "sq.version").write_text("<package><metadata><version>0.35.0</version></metadata></package>", encoding="utf-8")
        (self.current / entry).write_text('<script src="./assets/index-stock.js"></script>', encoding="utf-8")
        (self.current / bundle).write_bytes(b"official stock editor")
        packages = self.vendor / "packages"
        packages.mkdir()
        package = packages / "ai.griptape.nodes.desktop-0.35.0-win-x64-stable-full.nupkg"
        with ZipFile(package, "w") as output:
            for name in (*launcher.CANONICAL_FILES, "sq.version", launcher.VELOPACK_ADDON, bundle):
                output.write(self.current / name, f"lib/app/{name}")
        binding = {"desktop_version": "0.34.0"}
        self.assertEqual(launcher.verify_updated_local_stock(binding), self.current)
        identity = ("1.0.58", {"mode": "all", "private_editor": True, "local_updates": True,
                               "canonical_host": binding}, self.gold, self.interpreter, {})
        with (mock.patch.object(launcher, "reviewed_selection", return_value=identity),
              mock.patch.object(launcher, "approved_helper", return_value=self.desktop_entry),
              mock.patch.object(launcher, "verify_private_editor", side_effect=launcher.DesktopUpgradeRequired("Desktop changed")),
              mock.patch.object(launcher, "approved_registration", return_value=None),
              mock.patch.object(launcher, "launch_current", return_value=0) as start):
            with self.assertRaises(launcher.LocalDesktopReviewRequired):
                launcher.run_selected()
            start.assert_not_called()
        (self.current / bundle).write_bytes(b"other editor")
        with self.assertRaisesRegex(ValueError, "differs from the Stable package"):
            launcher.verify_updated_local_stock(binding)

    def test_local_reset_preserves_current_package_and_moves_newer_downloads(self):
        (self.current / "sq.version").write_text("<package><metadata><version>0.34.0</version></metadata></package>", encoding="utf-8")
        packages = self.vendor / "packages"
        packages.mkdir()
        previous = "ai.griptape.nodes.desktop-0.34.0-win-x64-stable-full.nupkg"
        pending = "ai.griptape.nodes.desktop-0.35.0-win-x64-stable-full.nupkg"
        incomplete = "ai.griptape.nodes.desktop-0.35.0-win-x64-stable-delta.nupkg.partial"
        for name in (previous, pending, incomplete, ".velopack_lock"):
            (packages / name).write_text(name, encoding="ascii")
        selection = {"local_updates": True, "canonical_host": {}}
        identity = ("1.0.58", selection, self.gold, self.interpreter, {})
        check_closed = mock.Mock()
        with (mock.patch.object(launcher, "reviewed_selection", return_value=identity),
              mock.patch.object(launcher, "approved_helper", return_value=self.desktop_entry),
              mock.patch.object(launcher.runpy, "run_path", return_value={"ensure_desktop_closed": check_closed})):
            result = launcher.reset_local_update_downloads()
            self.assertEqual(check_closed.call_count, 2)
            self.assertEqual(set(result["reset_downloads"]), {pending, incomplete})
            self.assertEqual({path.name for path in packages.iterdir()}, {previous, ".velopack_lock"})
            self.assertEqual((Path(result["backup"]) / pending).read_text(), pending)
            self.assertEqual(launcher.reset_local_update_downloads()["reset_downloads"], [])
            selection["local_updates"] = False
            with self.assertRaisesRegex(ValueError, "Local update launcher"):
                launcher.reset_local_update_downloads()

    def test_legacy_pinned_mode_still_requires_the_selected_release(self):
        first_archive, _, _ = self.install_fixture("1.0.16")
        launcher.select(self.gold, self.library, first_archive, digest(first_archive.read_bytes()))
        runner = self.load_active_runner("v1.0.16")
        self.assert_existing_launcher_starts(runner, pinned=True)
        self.install_fixture("1.0.18")
        with self.assertRaisesRegex(ValueError, "release_version"):
            runner.run_selected()

    def test_edited_library_cannot_be_approved_using_only_its_rehashed_receipt(self):
        archive, _, receipt = self.install_fixture("1.0.16")
        self.select_all(archive)
        runtime = receipt["runtime_files"][0]
        contents = b'{"metadata": {"library_version": "9.9.9"}}'
        (self.library / runtime["path"]).write_bytes(contents)
        with self.assertRaises((OSError, ValueError)):
            launcher.check_all_library(self.library, self.approvals)
        runtime.update(bytes=len(contents), sha256=digest(contents))
        self.write_receipt(receipt)
        with self.assertRaises((OSError, ValueError)):
            launcher.check_all_library(self.library, self.approvals)

    def test_approval_manifest_is_addressed_by_its_original_bytes(self):
        archive, manifest, _ = self.install_fixture("1.0.16")
        self.select_all(archive)
        approved = self.approvals / f"{digest(manifest)}.json"
        approved.write_bytes(manifest + b" ")
        with self.assertRaises((OSError, ValueError)):
            launcher.check_all_library(self.library, self.approvals)
        approved.unlink()
        with self.assertRaises((OSError, ValueError)):
            launcher.check_all_library(self.library, self.approvals)

    def test_canonical_file_changes_are_rejected_even_in_verify_only(self):
        archive, _, receipt = self.install_fixture("1.0.18")
        self.select_all(archive)
        runner = self.load_active_runner()
        with (mock.patch.object(runner.sys, "executable", str(self.interpreter)), mock.patch.object(runner.subprocess, "Popen") as start):
            self.assertEqual(runner.run_selected(verify_only=True), 0)
            for name in ("Update.exe", launcher.DESKTOP_EXE, "current/sq.version", f"current/{launcher.VELOPACK_ADDON}", f"current/{self.asset}",
                         *(f"current/{name}" for name in launcher.CANONICAL_FILES)):
                file = self.vendor / name
                original = file.read_bytes()
                with self.subTest(name=name):
                    file.write_bytes(b"unexpected")
                    with self.assertRaisesRegex(ValueError, "approved Local host"):
                        runner.run_selected(verify_only=True)
                    file.write_bytes(original)
            receipt["native_editor_patch"] = {"candidate_sha256": digest(b"another overlay")}
            self.write_receipt(receipt)
            with self.assertRaisesRegex(ValueError, "different editor overlay"):
                runner.run_selected()
            start.assert_not_called()

    def test_launch_safeguards_block_spawn(self):
        checks = {"ensure_desktop_closed": mock.Mock(), "verify_protocol": mock.Mock()}
        with (mock.patch.object(launcher.runpy, "run_path", return_value=checks), mock.patch.object(launcher.subprocess, "Popen") as start):
            for name in checks:
                with self.subTest(check=name):
                    checks[name].side_effect = ValueError(name)
                    with self.assertRaisesRegex(ValueError, name):
                        launcher.launch_current(self.current, self.desktop_entry)
                    checks[name].side_effect = None
            settings = self.directory / "Griptape Nodes/settings.json"
            settings.parent.mkdir()
            settings.write_text('{"localEnginePath":"elsewhere"}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "custom engine"):
                launcher.launch_current(self.current, self.desktop_entry)
            start.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
