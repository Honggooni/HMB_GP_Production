"""Managed Team Git and official Desktop update transactions in disposable folders."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import hmb_team_managed_update as update
import hmb_team_desktop_compatibility as compat


CORE = (update.recovery.EXECUTABLE, "resources/app.asar", "resources/engine-bundle/python/python.exe")
NAME = "griptape-nodes-library.json"
OLD = "0.33.0"
CAP = "0.34.0"
FUTURE = "0.35.0"
ACTIVE_ENTRY = b"reviewed HMB editor"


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
        return {**profile, "compiled_overlay_sha256": profile["overlay_sha256"],
                "editor_overlay": (root / update.recovery.STOCK_TARGET).read_bytes() == ACTIVE_ENTRY}

    def restore_editor(self, editor):
        entry = self.current / update.recovery.STOCK_TARGET
        assert editor == entry.parent and entry.read_bytes() == f"stock {CAP}".encode()
        entry.write_bytes(ACTIVE_ENTRY)

    def run(self, package=None, *, repair_registration=False, offer=False, quarantine=False):
        with (patch.dict(os.environ, LOCALAPPDATA=str(self.local), GTN_ENGINE_CONFIG_DIR=str(self.config.parent)),
              patch.object(update, "inspect_candidate", side_effect=self.inspect),
              patch.object(update, "restore_editor", side_effect=self.restore_editor),
              patch.object(update, "standard_identity", return_value=self.standard_proof),
              patch.object(update.host, "__file__", str(self.helper)),
              patch.object(update.host, "ensure_desktop_closed")):
            if quarantine:
                return update.quarantine_pending_desktop(self.current, self.program_data)
            if offer:
                return update.offer_desktop_upgrade(self.approval, self.manifest, self.library,
                                                    self.current, self.program_data, self.standard,
                                                    desktop_package=package)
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

    def test_team_enrollment_preserves_pending_cache_outside_startup(self):
        fixture = self.sandbox()
        original = fixture.pending.read_bytes()
        fixture.policy.write_bytes(b'\xef\xbb\xbf{"disableUpdates":true}')
        with self.assertRaisesRegex(ValueError, "not valid UTF-8 JSON"):
            fixture.run(quarantine=True)
        self.assertTrue(fixture.pending.exists())
        fixture.policy.write_bytes(b'{"disableUpdates":true,"studioSetting":17}')
        result = fixture.run(quarantine=True)
        self.assertEqual(result["status"], "team_desktop_hold_ready")
        self.assertEqual((Path(result["backup"]) / fixture.pending.name).read_bytes(), original)
        self.assertFalse(fixture.pending.exists())
        self.assertEqual(fixture.run(quarantine=True)["held_packages"], [])
        self.assertEqual(fixture.desktop(), OLD)
        self.assertEqual(fixture.head(), fixture.old)
        self.assertEqual(fixture.policy.read_bytes(), b'{"disableUpdates":true,"studioSetting":17}')

    def test_offer_waits_for_exact_installed_hmb_and_audit(self):
        fixture = self.sandbox()
        with (patch.object(update, "_require_passed_audit", side_effect=ValueError("no completed audit")) as audit,
              patch.object(update, "_confirm_desktop_upgrade") as confirm,
              patch.object(update, "_download_approved_desktop") as download):
            with self.assertRaisesRegex(ValueError, "Install HMB Team v1.0.37"):
                fixture.run(offer=True)
            audit.assert_not_called()
            fixture.run()
            with self.assertRaisesRegex(ValueError, "no completed audit"):
                fixture.run(offer=True)
            audit.assert_called_once_with(fixture.new)
            confirm.assert_not_called()
            download.assert_not_called()
        self.assertEqual(fixture.desktop(), OLD)

    def git_offer_fixture(self):
        fixture = self.sandbox()
        fixture.standard = fixture.standard.rename(fixture.library.with_name("griptape-nodes-library-standard"))
        fixture.approval.update(schema=compat.SCHEMA, channel=compat.CHANNEL)
        fixture.approval["release"].update(local_runtime_fingerprint_sha256="6"*64, runtime_source_sha256="7"*64)
        profiles = fixture.approval["profiles"]
        for role, key in zip(compat.ROLES, (("0.109.0", "0.135.0"), ("0.110.0", "0.135.0")), strict=True):
            engine, editor_hashes = compat.REVIEWED_HOSTS[key]
            profiles[role].update(sdk=key[0], editor=key[1], engine=engine, editor_fixture_sha256=editor_hashes,
                                  preflight_sha256="8"*64, desktop_evidence_sha256="9"*64)
        profiles["previous_stable"].update(desktop_package_sha256="a" * 64, preflight_sha256="b" * 64,
                                           desktop_evidence_sha256="c" * 64)
        raw = json.dumps(fixture.approval).encode()
        pin = sha256(raw).hexdigest()
        record, manifest = update.git_offer.enrollment_files(fixture.program_data, pin)
        write_file(record, raw)
        write_file(manifest, fixture.manifest.read_bytes())
        enrollment = (Path(sys.executable).resolve(), pin, fixture.program_data)
        setting = self.enterContext(patch.object(update.git_offer, "machine_enrollment", return_value=enrollment))
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=str(fixture.local),
                                     GTN_ENGINE_CONFIG_DIR=str(fixture.config.parent)))
        self.enterContext(patch.object(update, "standard_identity", return_value=fixture.standard_proof))
        self.enterContext(patch.object(update.host, "__file__", str(fixture.helper)))
        def inspect(root):
            version = update.recovery._stock_version(root / "sq.version")
            matches = [profile for profile in profiles.values() if profile["desktop_version"] == version]
            return dict(matches[0], compiled_overlay_sha256=matches[0]["overlay_sha256"],
                        editor_overlay=(root / update.recovery.STOCK_TARGET).read_bytes() == ACTIVE_ENTRY)
        self.enterContext(patch.object(update, "inspect_candidate", side_effect=inspect))
        self.enterContext(patch.object(update, "restore_editor", side_effect=fixture.restore_editor))
        return fixture, setting, record

    def test_git_update_checks_machine_pin_checkout_policy_audit_and_cancel_before_wait(self):
        fixture, setting, record = self.git_offer_fixture()
        offer = lambda: update.offer_after_git_update(fixture.library, fixture.current)
        with (patch.object(update, "_confirm_desktop_upgrade", return_value=False) as confirm,
              patch.object(update, "_wait_for_open_desktop") as wait,
              patch.object(update, "_download_approved_desktop") as download,
              patch.object(update.host, "ensure_desktop_closed") as closed,
              patch.object(update, "_require_passed_audit") as audit):
            enrollment = setting.return_value
            setting.return_value = None
            self.assertEqual(offer()["status"], "team_not_enrolled")
            setting.return_value = enrollment
            with self.assertRaisesRegex(ValueError, "Install HMB Team"):
                offer()
            raw = record.read_bytes()
            record.write_bytes(raw + b" ")
            with self.assertRaisesRegex(ValueError, "administrator's pin"):
                offer()
            record.write_bytes(raw)
            fixture.git("switch", "--detach", fixture.new)
            policy = fixture.policy.read_bytes()
            fixture.policy.write_text('{"disableUpdates":false}')
            with self.assertRaisesRegex(ValueError, "administrator Griptape"):
                offer()
            fixture.policy.write_bytes(policy)
            audit.side_effect = ValueError("no completed audit")
            with self.assertRaisesRegex(ValueError, "no completed audit"):
                offer()
            confirm.assert_not_called()
            audit.side_effect = None
            self.assertEqual(offer()["status"], "desktop_upgrade_declined")
            self.assertEqual(offer()["status"], "desktop_already_offered")
            confirm.assert_called_once_with("1.0.37", CAP, download=True, after_git=True)
            closed.assert_not_called()
            wait.assert_not_called()
            download.assert_not_called()

    def test_git_update_confirm_then_quit_then_download_and_install(self):
        fixture, _, _ = self.git_offer_fixture()
        fixture.git("switch", "--detach", fixture.new)
        events = []
        def checked_closed():
            self.assertIn("quit", events)
        with (patch.object(update.host, "ensure_desktop_closed", side_effect=checked_closed),
              patch.object(update, "_require_passed_audit", side_effect=lambda *_: events.append("audit")),
              patch.object(update, "_confirm_desktop_upgrade", side_effect=lambda *a, **k: events.append("prompt") or True),
              patch.object(update, "_wait_for_open_desktop", side_effect=lambda *_: events.append("quit")),
              patch.object(update, "_download_approved_desktop", side_effect=lambda *_: events.append("download") or fixture.package)):
            result = update.offer_after_git_update(fixture.library, fixture.current)
        self.assertEqual(events, ["audit", "prompt", "quit", "download"])
        self.assertEqual((result["status"], fixture.desktop()), ("desktop_and_hmb_updated", CAP))
        self.assertEqual((fixture.current / update.recovery.STOCK_TARGET).read_bytes(), ACTIVE_ENTRY)
        self.assertEqual(fixture.workflow.read_bytes(), b"existing use")
        self.assertTrue(json.loads(fixture.policy.read_bytes())["disableUpdates"])

    def test_git_update_revoked_while_waiting_for_quit(self):
        fixture, setting, _ = self.git_offer_fixture()
        fixture.git("switch", "--detach", fixture.new)
        with (patch.object(update, "_require_passed_audit"),
              patch.object(update, "_confirm_desktop_upgrade", return_value=True),
              patch.object(update, "_report_git_offer_error") as message,
              patch.object(update, "_wait_for_open_desktop", side_effect=lambda *_: setattr(setting, "return_value", None)),
              patch.object(update, "_download_approved_desktop") as download):
            with self.assertRaisesRegex(ValueError, "approval changed"):
                update.offer_after_git_update(fixture.library, fixture.current)
            download.assert_not_called()
            message.assert_called_once()

    @unittest.skipUnless(os.name == "nt", "Windows Git Update launcher")
    def test_hidden_git_updater_announces_only_a_committed_upgrade(self):
        fixture = self.sandbox()
        result = {"status": "desktop_and_hmb_updated", "desktop": CAP, "team_version": "1.0.37"}
        with (patch.dict(os.environ, LOCALAPPDATA=str(fixture.local)),
              patch.object(sys, "argv", ["managed", "--after-git-update", "--library", str(fixture.library)]),
              patch.object(update, "offer_after_git_update", side_effect=[{"status": "desktop_upgrade_declined"}, result]),
              patch.object(update, "_report_git_offer_ready") as ready):
            update.main()
            ready.assert_not_called()
            update.main()
            ready.assert_called_once_with(result)
        log = fixture.local / "HMB_GP_Production/team-desktop-offers/managed-update.log"
        self.assertEqual(json.loads(log.read_text(encoding="utf-8").splitlines()[-1])["status"], result["status"])

    def test_git_update_without_windows_or_machine_enrollment_does_not_launch(self):
        with (patch.object(update.git_offer, "os", SimpleNamespace(name="posix")),
              patch.object(update.git_offer, "_start_in_desktop_shell") as launch):
            update.git_offer.launch(ROOT)
            launch.assert_not_called()
        with (patch.object(update.git_offer, "machine_enrollment", return_value=None),
              patch.object(update.git_offer, "_start_in_desktop_shell") as launch):
            update.git_offer.launch(ROOT)
            launch.assert_not_called()

    def test_git_update_handoff_requires_it_files_and_passes_no_approval_on_the_command_line(self):
        fixture, _, record = self.git_offer_fixture()
        write_file(fixture.library / "tools/hmb_team_managed_update.py", b"# fixture")
        with patch.object(update.git_offer, "_start_in_desktop_shell") as launch:
            update.git_offer.launch(fixture.library)
            exe, arguments, cwd = launch.call_args.args
            self.assertEqual(exe, Path(sys.executable).resolve())
            self.assertEqual(arguments[-3:], ["--after-git-update", "--library", str(fixture.library)])
            self.assertNotIn("--approval-sha256", arguments)
            self.assertEqual(cwd, fixture.library)
            record.unlink()
            update.git_offer.launch(fixture.library)
            self.assertEqual(launch.call_count, 1)

    def test_offer_decline_and_accept_under_permanent_machine_hold(self):
        fixture = self.sandbox()
        fixture.run()
        with (patch.object(update, "_require_passed_audit") as audit,
              patch.object(update, "_confirm_desktop_upgrade", side_effect=[False, True]) as confirm,
              patch.object(update, "_download_approved_desktop", return_value=fixture.package) as download):
            declined = fixture.run(offer=True)
            self.assertEqual(declined["status"], "desktop_upgrade_declined")
            self.assertEqual(fixture.desktop(), OLD)
            download.assert_not_called()
            result = fixture.run(offer=True)
            self.assertEqual(result["status"], "desktop_and_hmb_updated")
            self.assertEqual(fixture.desktop(), CAP)
            self.assertEqual(fixture.run(offer=True)["status"], "desktop_already_current")
        self.assertEqual([call.args for call in audit.call_args_list], [(fixture.new,), (fixture.new,)])
        self.assertEqual([call.args for call in confirm.call_args_list], [("1.0.37", CAP), ("1.0.37", CAP)])
        self.assertEqual(download.call_args.args[0], fixture.approval["profiles"]["candidate_latest"])
        self.assertEqual(download.call_count, 1)
        self.assertEqual(fixture.head(), fixture.new)
        self.assertEqual(fixture.policy.read_bytes(), b'{"disableUpdates":true,"studioSetting":17}')
        self.assert_registration_restored(fixture)

    def test_offer_rechecks_team_checkout_after_download(self):
        fixture = self.sandbox()
        fixture.run()

        def concurrent_checkout(*_):
            fixture.git("switch", "--detach", fixture.old)
            return fixture.package

        with (patch.object(update, "_require_passed_audit"),
              patch.object(update, "_confirm_desktop_upgrade", return_value=True),
              patch.object(update, "_download_approved_desktop", side_effect=concurrent_checkout)):
            with self.assertRaisesRegex(ValueError, "installed HMB Team commit changed"):
                fixture.run(offer=True)
        self.assertEqual(fixture.desktop(), OLD)
        self.assertEqual(fixture.head(), fixture.old)

    def test_supplied_package_requires_installed_audited_hmb_and_confirmation(self):
        fixture = self.sandbox()
        with (patch.object(update, "_require_passed_audit", side_effect=[ValueError("wrong audit"), None]) as audit,
              patch.object(update, "_confirm_desktop_upgrade", return_value=True) as confirm,
              patch.object(update, "_download_approved_desktop") as download):
            with self.assertRaisesRegex(ValueError, "approved commit first"):
                fixture.run(fixture.package, offer=True)
            audit.assert_not_called()
            fixture.run()
            with self.assertRaisesRegex(ValueError, "wrong audit"):
                fixture.run(fixture.package, offer=True)
            confirm.assert_not_called()
            self.assertEqual(fixture.run(fixture.package, offer=True)["status"], "desktop_and_hmb_updated")
            confirm.assert_called_once_with("1.0.37", CAP, download=False)
            download.assert_not_called()
        self.assertEqual(fixture.desktop(), CAP)
        self.assertEqual(fixture.head(), fixture.new)

    def test_audit_and_download_are_exact(self):
        commit = "7" * 40
        passed = {"head_sha": commit, "head_branch": "main", "event": "push",
                  "status": "completed", "conclusion": "success"}
        for run in (passed, {**passed, "head_sha": "8" * 40}, {**passed, "event": "pull_request"},
                    {**passed, "status": "in_progress"}, {**passed, "conclusion": "failure"}):
            with self.subTest(run=run), patch.object(update, "urlopen", return_value=BytesIO(
                    json.dumps({"workflow_runs": [run]}).encode())) as open_url:
                if run == passed:
                    update._require_passed_audit(commit)
                else:
                    with self.assertRaisesRegex(ValueError, "has not passed"):
                        update._require_passed_audit(commit)
                query = open_url.call_args.args[0].full_url
                self.assertIn(f"head_sha={commit}", query)
                self.assertIn("branch=main&event=push", query)

        fixture = self.sandbox()
        target = fixture.approval["profiles"]["candidate_latest"]
        directory = fixture.package.parent
        with patch.object(update, "urlopen", return_value=BytesIO(fixture.package.read_bytes())) as open_url:
            actual = update._download_approved_desktop(target, directory)
        self.assertEqual(open_url.call_args.args[0], update.STABLE_URL + actual.name)
        self.assertEqual(actual.name, f"{update.PACKAGE_ID}-{CAP}-{update.CHANNEL}-full.nupkg")
        actual.unlink()
        with (patch.object(update, "urlopen", return_value=BytesIO(b"wrong bytes")),
              self.assertRaisesRegex(ValueError, "does not match the approved package SHA-256")):
            update._download_approved_desktop(target, directory)

    @unittest.skipUnless(os.name == "nt", "Windows Team CLI")
    def test_default_and_explicit_managed_command_offer_after_hmb_update(self):
        fixture = self.sandbox()
        args = ["hmb_team_managed_update.py", "--approval", str(fixture.manifest),
                "--approval-sha256", "4" * 64, "--team-manifest", str(fixture.manifest),
                "--library", str(fixture.library), "--standard", str(fixture.standard)]
        for mode in ([], ["--offer-after-hmb-update"]):
            with (self.subTest(mode=mode), patch.object(sys, "argv", args + mode),
                  patch.object(update, "load_team_compatibility", return_value=fixture.approval),
                  patch.dict(os.environ, LOCALAPPDATA=str(fixture.local), ProgramData=str(fixture.program_data)),
                  patch.object(update, "_wait_for_open_desktop") as wait,
                  patch.object(update, "apply", return_value={"status": "hmb_updated"}) as apply,
                  patch.object(update, "offer_desktop_upgrade", side_effect=lambda *_: {
                      "status": "desktop_upgrade_declined" if apply.called else "incorrect_order"}),
                  redirect_stdout(StringIO()) as output):
                update.main()
            wait.assert_called_once_with(fixture.current)
            self.assertEqual(json.loads(output.getvalue()), {"status": "hmb_updated",
                             "desktop_offer": {"status": "desktop_upgrade_declined"}})

    @unittest.skipUnless(os.name == "nt", "Windows Team CLI")
    def test_managed_git_offer_verifies_checkout_after_normal_quit(self):
        fixture = self.sandbox()
        args = ["hmb_team_managed_update.py", "--offer-desktop-upgrade", "--approval", str(fixture.manifest),
                "--approval-sha256", "4" * 64, "--team-manifest", str(fixture.manifest),
                "--library", str(fixture.library), "--standard", str(fixture.standard)]
        def finish_git_update(current):
            self.assertEqual(current, fixture.current)
            self.assertNotEqual(fixture.head(), fixture.new)
            fixture.git("switch", "--detach", fixture.new)

        with (patch.object(sys, "argv", args),
              patch.object(update, "load_team_compatibility", return_value=fixture.approval),
              patch.dict(os.environ, LOCALAPPDATA=str(fixture.local), ProgramData=str(fixture.program_data)),
              patch.object(update, "_wait_for_open_desktop", side_effect=finish_git_update),
              patch.object(update, "inspect_candidate", side_effect=fixture.inspect),
              patch.object(update, "standard_identity", return_value=fixture.standard_proof),
              patch.object(update.host, "ensure_desktop_closed"),
              patch.object(update, "_require_passed_audit") as audit,
              patch.object(update, "_confirm_desktop_upgrade", return_value=False) as confirm,
              patch.object(update, "apply") as write,
              redirect_stdout(StringIO()) as output):
            update.main()
        self.assertEqual(json.loads(output.getvalue())["status"], "desktop_upgrade_declined")
        audit.assert_called_once_with(fixture.new)
        confirm.assert_called_once_with("1.0.37", CAP, download=True)
        write.assert_not_called()

    @unittest.skipUnless(os.name == "nt", "Windows process exit event")
    def test_native_exit_wait_times_out_without_closing_the_process(self):
        fixture = self.sandbox()
        name = f"hmb-team-wait-{os.getpid()}.exe"
        executable = fixture.current / name
        shutil.copyfile(Path(os.environ["SystemRoot"]) / "System32/cmd.exe", executable)
        with subprocess.Popen([str(executable), "/d", "/q", "/c", "set /p HMB_FIXTURE_INPUT="],
                              stdin=subprocess.PIPE, stdout=subprocess.DEVNULL) as process:
            try:
                with (patch.object(update.recovery, "EXECUTABLE", name),
                      patch.object(update, "DESKTOP_EXIT_WAIT_SECONDS", 1),
                      patch.object(update.host, "ensure_desktop_closed", side_effect=RuntimeError("running")),
                      redirect_stderr(StringIO()), self.assertRaises(TimeoutError)):
                    update._wait_for_open_desktop(fixture.current)
                self.assertIsNone(process.poll())
            finally:
                process.stdin.close()

    def test_paired_leap_installs_exact_cap_and_preserves_future_download(self):
        fixture = self.sandbox()
        result = fixture.run(fixture.package)
        self.assertEqual(result["status"], "desktop_and_hmb_updated")
        self.assertEqual(fixture.desktop(), CAP)
        self.assertEqual(fixture.head(), fixture.new)
        self.assertEqual((fixture.current / update.recovery.STOCK_TARGET).read_bytes(), ACTIVE_ENTRY)
        self.assertFalse(fixture.pending.exists())
        recovery = result["desktop_recovery"]
        self.assertEqual(update.recovery._stock_version(Path(recovery["previous_current"]) / "sq.version"), OLD)
        self.assertTrue(Path(recovery["pending_packages"][0]["backup"]).is_file())
        pair = json.loads(Path(recovery["receipt"]).read_bytes())["team_pair"]
        self.assertEqual(pair["approved_git_commit"], fixture.new)
        self.assertEqual(pair["team_manifest_sha256"], update.recovery._digest(fixture.manifest))
        self.assertEqual(pair["hmb_registration"], result["hmb_registration"])
        self.assertEqual(pair["editor_overlay_sha256"], fixture.approval["profiles"]["candidate_latest"]["overlay_sha256"])
        self.assert_registration_restored(fixture)
        self.assertEqual(fixture.policy.read_bytes(), b'{"disableUpdates":true,"studioSetting":17}')

    def test_editor_setup_preserves_existing_registration(self):
        fixture = self.sandbox()
        fixture.run()
        before = fixture.config.read_bytes()
        result = fixture.run(fixture.package)
        self.assertEqual(result["hmb_registration"]["status"], "already_registered")
        self.assertEqual(fixture.config.read_bytes(), before)
        self.assertEqual((fixture.current / update.recovery.STOCK_TARGET).read_bytes(), ACTIVE_ENTRY)

    def test_editor_setup_failure_rolls_back_desktop_git_registration_and_download(self):
        for failure in ("busy", "wrong overlay", "write failed"):
            with self.subTest(failure=failure):
                fixture = self.sandbox()
                original = fixture.pending.read_bytes()
                inspect = fixture.inspect

                def corrupt_profile(root):
                    result = inspect(root)
                    if result["editor_overlay"]:
                        result["compiled_overlay_sha256"] = "0" * 64
                    return result

                if failure == "busy":
                    fixture.restore_editor = lambda editor: "Desktop or engine already running"
                elif failure == "wrong overlay":
                    fixture.inspect = corrupt_profile
                else:
                    def fail_after_write(editor):
                        (editor / "index-editor.html").write_bytes(b"partial write")
                        raise OSError("fixture editor write failure")
                    fixture.restore_editor = fail_after_write
                with self.assertRaisesRegex((OSError, ValueError), "overlay is not active|installed SDK and Editor|write failure"):
                    fixture.run(fixture.package)
                self.assertEqual(fixture.desktop(), OLD)
                self.assertEqual((fixture.current / update.recovery.STOCK_TARGET).read_bytes(), f"stock {OLD}".encode())
                self.assertEqual(fixture.head(), fixture.old)
                self.assertEqual(fixture.config.read_bytes(), fixture.config_before)
                self.assertEqual(fixture.pending.read_bytes(), original)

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
