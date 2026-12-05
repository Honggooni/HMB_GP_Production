"""Exercise Windows Desktop library repair without modifying a live profile."""

import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from hmb_library_registration import (  # noqa: E402
    ENV_LIBRARY_PATHS,
    REGISTER_ENV,
    desktop_config_path,
    ensure_hmb_registration,
    get_hmb_registration_status,
)


class LibraryRegistrationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.workspace = self.root / "My Workspace"
        self.library = self.workspace / "libraries/HMB_GP_Production"
        self.library.mkdir(parents=True)
        self.manifest = self.library / "griptape-nodes-library.json"
        self.manifest.write_bytes(b'{"name": "HMB_GP_Production", "nodes": []}\n')
        self.digest = hashlib.sha256(self.manifest.read_bytes()).hexdigest()
        self.env = {"APPDATA": str(self.root)}
        self.config = desktop_config_path(self.env)
        self.config.parent.mkdir(parents=True)

    def settings(self, entries):
        return {"workspace_directory": str(self.workspace), "other_settings": {"value": "한글"},
                "app_events": {"on_app_initialization_complete": {
                    "libraries_to_register": entries, "libraries_to_download": ["vendor/standard"],
                }}}

    @staticmethod
    def entries(settings):
        return settings["app_events"]["on_app_initialization_complete"]["libraries_to_register"]

    def write(self, settings):
        raw = json.dumps(settings, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.config.write_bytes(raw)
        return raw

    def repair(self, **kwargs):
        return ensure_hmb_registration(self.library, self.digest, environ=self.env, **kwargs)

    def status(self):
        return get_hmb_registration_status(self.library, self.digest, environ=self.env)["status"]

    def test_missing_registration_only_adds_the_manifest(self):
        previous = self.settings(["another-library.json", {"path": "disabled.json", "enabled": False}])
        self.write(previous)
        expected = self.settings([*self.entries(previous), str(self.manifest)])
        self.assertEqual(self.status(), "missing")
        paths = []
        with self.repair(confirm=lambda path: paths.append(path) or True) as result:
            self.assertEqual(result["status"], "restored")
            self.assertEqual(json.loads(self.config.read_bytes()), expected)
        self.assertEqual(paths, [self.config])
        now = self.config.read_bytes()
        with self.repair(confirm=lambda path: paths.append(path) or True) as result:
            self.assertEqual(result["status"], "already_registered")
        self.assertEqual(paths, [self.config])
        self.assertEqual(self.config.read_bytes(), now)

    def test_missing_user_config_and_cancel_on_next_launch(self):
        for _ in range(2):
            with self.repair(confirm=lambda _: False) as result:
                self.assertEqual(result["status"], "cancelled")
            self.assertFalse(self.config.exists())
        with self.repair() as result:
            self.assertEqual(result["status"], "restored")
            self.assertEqual(self.entries(json.loads(self.config.read_bytes())), [str(self.manifest)])

    def test_user_config_override_is_the_sdk_location(self):
        custom = self.root / "Custom Profile"
        self.env["GTN_ENGINE_CONFIG_DIR"] = str(custom)
        self.assertEqual(desktop_config_path(self.env), custom / "griptape_nodes_config.json")
        with self.repair():
            self.assertTrue((custom / "griptape_nodes_config.json").is_file())
            self.assertFalse(self.config.exists())
        self.env["GTN_ENGINE_CONFIG_DIR"] = "relative-profile-is-ignored"
        self.assertEqual(desktop_config_path(self.env), self.config)

    def test_registered_relative_paths_are_left_byte_identical(self):
        for registered in (self.manifest, self.library):
            with self.subTest(path=registered):
                original = self.write(self.settings([{"path": registered.relative_to(self.workspace).as_posix(),
                                                      "enabled": True}]))
                self.assertEqual(self.status(), "already_registered")
                with self.repair() as result:
                    self.assertEqual(result["status"], "already_registered")
                self.assertEqual(self.config.read_bytes(), original)

    def test_disabled_and_different_hmb_are_not_taken_over(self):
        other = self.root / "independent checkout" / self.manifest.name
        other.parent.mkdir()
        other.write_bytes(self.manifest.read_bytes())
        for entry in ({"path": str(self.manifest), "enabled": False}, str(other)):
            with self.subTest(entry=entry):
                original = self.write(self.settings([entry]))
                with self.assertRaises(ValueError), self.repair():
                    self.fail("An intentional HMB choice was overwritten.")
                self.assertEqual(self.config.read_bytes(), original)

    def test_registration_env_overrides_are_not_rewritten(self):
        original = self.write(self.settings([]))
        self.env[REGISTER_ENV] = '["another-library.json"]'
        with self.assertRaisesRegex(ValueError, "override excludes HMB"), self.repair():
            self.fail("A shadowed config would have been changed.")
        self.env[ENV_LIBRARY_PATHS] = str(self.manifest)
        with self.repair() as result:
            self.assertEqual(result["status"], "already_registered")
        self.assertEqual(self.config.read_bytes(), original)

    def test_malformed_or_unapproved_inputs_do_not_write(self):
        for raw in (b'{"bad":', b'{"app_events":{},"app_events":{}}', b'{"app_events":[]}', b'[]'):
            with self.subTest(raw=raw):
                self.config.write_bytes(raw)
                with self.assertRaises(ValueError), self.repair():
                    self.fail("A malformed file was rewritten.")
                self.assertEqual(self.config.read_bytes(), raw)
        original = self.write(self.settings([]))
        self.manifest.write_bytes(b'{"name": "HMB_GP_Production", "nodes": [1]}')
        with self.assertRaisesRegex(ValueError, "approved HMB library manifest changed"), self.repair():
            self.fail("An unverified manifest was added to startup.")
        self.assertEqual(self.config.read_bytes(), original)

    def test_config_change_during_confirmation_is_preserved(self):
        self.write(self.settings([]))

        def confirm(_):
            self.write(self.settings(["concurrent.json"]))
            return True

        with self.assertRaisesRegex(ValueError, "settings changed"), self.repair(confirm=confirm):
            self.fail("A concurrent settings change was overwritten.")
        self.assertEqual(self.entries(json.loads(self.config.read_bytes())), ["concurrent.json"])

    def test_caller_failure_restores_exact_initial_state(self):
        original = self.write(self.settings(["another-library.json"]))
        for initial in (original, None):
            with self.subTest(initial=initial):
                if initial is None:
                    self.config.unlink()
                with self.assertRaisesRegex(RuntimeError, "transaction failed"), self.repair():
                    raise RuntimeError("transaction failed")
                self.assertEqual(self.config.read_bytes() if self.config.exists() else None, initial)


if __name__ == "__main__":
    unittest.main()
