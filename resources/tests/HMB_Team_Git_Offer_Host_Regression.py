"""Native Editor request and retained Engine hook for Team Git Update, without provisioning a PC."""
from __future__ import annotations

from contextlib import ExitStack
from importlib.util import find_spec
import logging
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


@unittest.skipUnless(find_spec("griptape_nodes"), "requires an official Griptape SDK")
class NativeTeamGitOffer(unittest.TestCase):
    def test_editor_uses_the_registered_git_request(self):
        import griptape_nodes_editor_dist

        assets = Path(griptape_nodes_editor_dist.__file__).parent / "editor/assets"
        transport = next(assets.glob("EngineContext-*.js")).read_text(encoding="utf-8")
        self.assertRegex(transport, r'''\.request\([`'"]UpdateLibraryRequest[`'"],\{library_name:\w+,overwrite_existing:\w+\}''')

    @unittest.skipUnless(os.name == "nt", "Windows Team notification")
    def test_native_post_dispatch_after_git_reload_and_on_unload(self):
        import _hmb_library_bootstrap as boot
        from griptape_nodes.retained_mode.engine import engine_scope
        from griptape_nodes.retained_mode.events.library_events import (
            CheckLibraryUpdateRequest, UpdateLibraryRequest, UpdateLibraryResultFailure, UpdateLibraryResultSuccess,
        )

        scratch = ROOT / ".tmp"
        scratch.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=scratch, prefix="hmb-team-native-") as name, ExitStack() as cleanup:
            cleanup.callback(logging.shutdown)
            base = Path(name)
            library = base / "GriptapeNodes/libraries" / boot._LIBRARY_NAME
            tools = library / "tools"
            tools.mkdir(parents=True)
            (library / ".git").mkdir()
            (tools / "hmb_team_git_offer.py").write_text(
                "def launch(root):\n    with (root / 'handoffs').open('a') as f: f.write('ok\\n')\n", encoding="utf-8")
            # The SDK reloads this module from the updated checkout before it
            # dispatches the successful UpdateLibraryResult. Start with an older file.
            advanced = library / "_hmb_library_bootstrap.py"
            advanced.write_text("old_bootstrap = True\n", encoding="utf-8")
            environment = {k: str(base / k) for k in
                           ("LOCALAPPDATA", "APPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME",
                            "XDG_CACHE_HOME", "GTN_ENGINE_CONFIG_DIR")}
            with patch.dict(os.environ, environment), engine_scope() as engine:
                # The native loader obtains its engine through its scoped owner.
                loader = engine.library_manager.module_loading
                old = loader.load_module_from_file(advanced, boot._LIBRARY_NAME)
                self.assertTrue(old.old_bootstrap)
                advanced.write_bytes((ROOT / advanced.name).read_bytes())
                module = loader.load_module_from_file(advanced, boot._LIBRARY_NAME)
                self.assertIsNot(module, old)
                observer = module.HMBProductionLibrary.__new__(module.HMBProductionLibrary)
                observer._registrations = set()
                # Skip unrelated warmup so this test never starts catalog IO.
                from threading import Event
                observer._hmb_image_warmup_stop = Event()
                success = UpdateLibraryResultSuccess(old_version="1.0.57", new_version="1.0.59", result_details="ok")
                failure = UpdateLibraryResultFailure(result_details="fixture failure")
                request = UpdateLibraryRequest(library_name=boot._LIBRARY_NAME)
                sg = SimpleNamespace(name=boot._LIBRARY_NAME)
                manifest = SimpleNamespace(library_path=str(library / "griptape-nodes-library.json"))
                fire = engine.event_manager._fire_post_dispatch_hooks
                with (patch.object(module, "_hmb_native_editor_documents_path", return_value=base),
                      patch.object(engine.library_manager, "get_library_info_by_library_name", return_value=manifest)):
                    observer.after_library_nodes_loaded(sg, None)
                    observer.after_library_nodes_loaded(sg, None)
                    fire(request, failure)
                    fire(CheckLibraryUpdateRequest(library_name=boot._LIBRARY_NAME), success)
                    fire(UpdateLibraryRequest(library_name="other library"), success)
                    self.assertFalse((library / "handoffs").exists())
                    fire(request, success)
                    self.assertEqual((library / "handoffs").read_text(), "ok\n")
                    observer.before_library_unregistered(sg, None)
                    fire(request, success)
                    self.assertEqual((library / "handoffs").read_text(), "ok\n")


if __name__ == "__main__":
    unittest.main(verbosity=2)
