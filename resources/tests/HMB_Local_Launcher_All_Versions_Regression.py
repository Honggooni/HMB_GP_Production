"""Exercise the Local all-versions launcher without starting Desktop."""
from __future__ import annotations

from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest import mock
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import set_hmb_local_launcher as launcher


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
        self.gold = self.home / "hosts" / "desktop-0.31.0-deadbeef-feedface"
        self.library = self.directory / "library"
        self.library.mkdir()
        self.approvals = self.home / "launcher-releases"
        self.addCleanup(mock.patch.stopall)
        mock.patch.dict(os.environ, {"LOCALAPPDATA": str(self.directory), "APPDATA": str(self.directory)}).start()
        self.vendor = self.directory / "ai.griptape.nodes.desktop"
        self.current = self.vendor / "current"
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
            (self.gold / source).write_bytes(source.encode("ascii"))
            (self.vendor / name).write_bytes((self.gold / source).read_bytes())
        (self.gold / "hmb-host.json").write_bytes(encoded_json({
            "overlay_sha256": digest(self.overlay),
            "files": {
                **files,
                "hmb_start_desktop.py": digest(self.desktop_entry.read_bytes()),
                r"resources\engine-bundle\python\python.exe": digest(self.interpreter.read_bytes()),
            },
        }))

    def install_fixture(self, version):
        """Install a minimal local release with the official manifest/receipt layout."""
        payloads = {
            "griptape-nodes-library.json": encoded_json({"metadata": {"library_version": version}}),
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
