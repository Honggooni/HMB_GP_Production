"""Explicit Refresh audit/confirmation regression; all durable IO is temporary."""
from __future__ import annotations

import asyncio
from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import uuid


ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "hmb_image_asset_refresh_cleanup_regression", ROOT / "HMBImageAssetLibrary.py"
)
assert spec is not None and spec.loader is not None
library = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = library
spec.loader.exec_module(library)


def record(path: str, name: str) -> dict:
    return {
        "path": path,
        "asset_id": name,
        "image_name": name,
        "source_type": "Character Appearance",
        "custom_source_type": "",
        "scope_candidate": "Full body / full appearance",
        "custom_metadata": {"retained": [1, "한글", True]},
    }


def smb_path_error(path: Path) -> OSError:
    error = OSError(f"Simulated SMB lookup failure: {path}")
    error.winerror = 59
    return error


def fake_node(initial_state: dict):
    """Use the existing Background_Mutation regression's retained-mode fixture."""
    node = object.__new__(library.HMBImageAssetLibrary)
    live = {"state": library._normalize_state(initial_state)}
    published = []
    node._hmb_manifest_poll_received = False
    node._hmb_manifest_poll_pending = False
    node._hmb_refresh_revision = live["state"]["refresh_revision"]
    node._hmb_import_media_by_uid = {}
    node._hmb_import_revision = 0
    node._scan_owner_is_current = lambda: not getattr(node, "_hmb_node_deleted", False)
    node._replace_import_media = lambda _media: None
    node._merge_captured_imports_into_scan = lambda state, _media: state
    node.get_parameter_value = lambda _name: []
    node._current_state = lambda: live["state"]

    def publish(value, **_kwargs):
        normalized = library._normalize_state(value)
        live["state"] = normalized
        published.append(normalized)
        return normalized

    node._publish_state = publish
    node._ensure_scan_runtime_state()
    return node, live, published


def finish_worker(node, live) -> dict:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        thread = getattr(node, "_hmb_scan_thread", None)
        if thread is not None:
            thread.join(timeout=0.1)
        if node._consume_pending_catalog_scan_result():
            return live["state"]
        if not getattr(node, "_hmb_scan_pending_key", ""):
            return live["state"]
        time.sleep(0.01)
    raise AssertionError("Refresh/cleanup worker did not finish in five seconds.")


class RefreshCleanupRegression(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="hmb-refresh-regression-")
        self.addCleanup(self.temporary.cleanup)
        # Windows CI can return an 8.3 TEMP alias (RUNNER~1), while the real
        # audit resolves it to runneradmin. Use one physical path for fixture
        # state, fault-injection predicates and backup assertions alike.
        temporary_root = Path(self.temporary.name).resolve(strict=True)
        index_root = patch.object(library, "_ASSET_CATALOG_INDEX_ROOT", temporary_root / "catalog-index")
        index_root.start()
        self.addCleanup(index_root.stop)
        self.root = temporary_root / "ProjectA"
        self.root.mkdir()
        self.manifest = self.root / ".json" / library.MANIFEST_NAMES[0]
        self.manifest.parent.mkdir()
        self.keep = record("Present/Hero.png", "PresentHero")
        self.missing = record("RemovedFolder/Hero.png", "MissingHero")
        self.payload = {
            "schema": library.ASSET_MANIFEST_SCHEMA,
            "version": library.ASSET_MANIFEST_VERSION,
            "project_cache_uid": "hmbpc1:" + "a" * 32,
            "custom_top_level": {"order": [3, 1, 2], "note": "원본 유지"},
            "assets": [self.keep, self.missing],
        }
        self.write_manifest(self.payload)
        self.make_image("Present/Hero.png")
        self.make_image("Unregistered/Hero.png")

    def write_manifest(self, payload):
        self.manifest.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def make_image(self, relative):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        # Audit explicitly inspects filesystem facts, without decoding pixels.
        path.write_bytes(b"refresh-regression-file-not-pixel-decoded")
        return path

    def snapshot(self):
        return {
            path.relative_to(self.root).as_posix(): path.read_bytes()
            for path in self.root.rglob("*") if path.is_file()
        }

    def audit(self):
        review = library._audit_project_manifest_refresh(self.root)
        self.assertTrue(review["safe_to_clean"], review["error"])
        return review

    def test_full_refresh_lists_each_subfolder_once_and_verifies_untrusted_timestamps(self):
        original = self.root / self.keep["path"]
        stamp = original.stat()
        initial = library._load_project_catalog(self.root, library._default_state(), use_shared_cache=False)
        previous = next(row for row in initial["assets"] if row["relative_path"] == self.keep["path"])
        original.write_bytes(b"x" * stamp.st_size)
        os.utime(original, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        self.make_image("Present/Sub/Copy.png")
        before = self.snapshot()
        node, live, _ = fake_node(initial)
        scan, read_stat = os.scandir, Path.stat
        folders, image_stats = [], []

        def count_folder(path):
            if Path(path).is_relative_to(self.root) and Path(path) != self.root:
                folders.append(Path(path).relative_to(self.root).as_posix())
            return scan(path)

        def count_image(path, **kwargs):
            if path == original:
                image_stats.append(path)
            return read_stat(path, **kwargs)

        with patch.object(library, "_windows_folder_change_times", return_value={}), \
             patch.object(library.os, "scandir", side_effect=count_folder), patch.object(Path, "stat", count_image), \
             patch.object(library, "_asset_content_probe", wraps=library._asset_content_probe) as content:
            node._schedule_project_manifest_refresh(live["state"], self.root.as_posix(), [])
            updated = finish_worker(node, live)
        self.assertEqual(updated["asset_refresh_review"]["status"], "review", updated["error"])
        self.assertCountEqual(folders, ["Present", "Present/Sub", "Unregistered"])
        self.assertLessEqual(len(image_stats), 3)  # audit + pre/post content verification
        self.assertEqual(sum(call.args[0] == original for call in content.call_args_list), 1)
        rows = {row["relative_path"]: row for row in updated["assets"]}
        self.assertIn("Present/Sub/Copy.png", rows)
        self.assertNotEqual(rows[self.keep["path"]]["media_signature"], previous["media_signature"])
        self.assertEqual(updated["asset_refresh_review"]["missing_paths"], [self.missing["path"]])
        self.assertEqual(self.snapshot(), before)
        # The ordinary incremental read must not resurrect the old inventory.
        following = library._scan_project_assets(self.root, previous_scan=updated)
        self.assertEqual(following["folder_signature"], updated["folder_signature"])

    def test_full_refresh_rejects_changes_after_audit_without_replacing_last_catalog(self):
        load = library._load_project_catalog
        for race in ("manifest", "folder", "disconnected"):
            with self.subTest(race=race):
                initial = load(self.root, library._default_state(), use_shared_cache=False)
                node, live, _ = fake_node(initial)
                key = library._session_catalog_key("catalog", self.root)
                prior = library._CATALOG_READS[key]

                def changed(*args, **kwargs):
                    if race == "manifest":
                        self.write_manifest({**self.payload, "assets": [self.keep]})
                    elif race == "folder":
                        directory = self.root / "Present"
                        self.make_image("Present/New.png")
                        os.utime(directory, (1000000000, 1000000000))
                    else:
                        actual = Path.lstat

                        def unavailable(path):
                            if path == self.root / "Present":
                                raise PermissionError("simulated lost access")
                            return actual(path)

                        with patch.object(Path, "lstat", unavailable):
                            return load(*args, **kwargs)
                    return load(*args, **kwargs)

                with patch.object(library, "_load_project_catalog", side_effect=changed):
                    node._schedule_project_manifest_refresh(live["state"], self.root.as_posix(), [])
                    completed = finish_worker(node, live)
                self.assertEqual(completed["asset_refresh_review"]["status"], "error")
                self.assertIsNone(node._hmb_refresh_authority)
                self.assertIs(library._CATALOG_READS[key], prior)
                self.assertEqual(completed["assets"], initial["assets"])
                self.write_manifest(self.payload)

    def test_folder_refresh_reads_only_selected_subtree_and_preserves_other_shots(self):
        folder = "BG/e205"
        old = self.make_image(folder + "/old.png")
        sibling = "BG/e205-extra/Tree.png"
        self.make_image(sibling)
        initial = library._load_project_catalog(self.root, library._default_state(), use_shared_cache=False)
        hero = next(r for r in initial["assets"] if r["relative_path"] == self.keep["path"])
        hero.update(selected=True, selection_order=1)
        initial["shot_routing"]["shots"][0]["selected_source_uids"] = [hero["source_uid"]]
        initial.update(selected_folder_path=folder, refresh_folder=folder, refresh_revision=1)
        node, live, _ = fake_node(initial)
        old.unlink()
        copied = folder + "/shot/Tree.png"
        self.make_image(copied)
        outside = "BG/e205-extra/next.png"
        self.make_image(outside)
        before = self.snapshot()
        with patch.object(library, "_catalog_directory_entries", wraps=library._catalog_directory_entries) as entries, \
             patch.object(library, "_audit_project_manifest_refresh", side_effect=AssertionError) as audit:
            node._schedule_project_manifest_refresh(live["state"], self.root.as_posix(), [])
            result = finish_worker(node, live)
        self.assertFalse(result["error"], result["error"])
        audit.assert_not_called()
        self.assertEqual({c.args[1] for c in entries.call_args_list}, {self.root / folder, self.root / folder / "shot"})
        self.assertFalse(result.get("refresh_folder"))
        self.assertFalse(result["asset_refresh_review"])
        self.assertIsNone(node._hmb_refresh_authority)
        self.assertEqual(result["selected_folder_path"], folder)
        self.assertIn(hero["source_uid"], result["shot_routing"]["shots"][0]["selected_source_uids"])
        self.assertEqual(self.snapshot(), before)
        rows = {r["relative_path"]: r for r in result["assets"]}
        self.assertNotIn(folder + "/old.png", rows)
        self.assertNotIn(outside, rows)
        self.assertFalse(rows[copied]["registered"])
        self.assertIn(folder + "/shot", result["folders"])
        pinned = library._load_project_catalog(self.root, library._default_state())
        self.assertEqual(set(rows), {r["relative_path"] for r in pinned["assets"]})
        full = library._load_project_catalog(self.root, result, use_shared_cache=False)
        by_path = {r["relative_path"]: r for r in full["assets"]}
        self.assertIn(outside, by_path)
        for path in (sibling, copied, self.keep["path"]):
            for field in ("asset_library_id", "asset_id", "registered", "media_signature"):
                self.assertEqual(rows[path][field], by_path[path][field], (path, field))

    def test_folder_choice_never_expands_to_all_on_restored_preview(self):
        state = library._load_project_catalog(self.root, library._default_state(), use_shared_cache=False)
        state.update(selected_folder_path="Present", refresh_folder="Present", refresh_revision=1, language="ko")
        node, live, _ = fake_node(state)
        with patch.dict(library._CATALOG_READS, clear=True), \
             patch.object(library, "_audit_project_manifest_refresh", side_effect=AssertionError) as audit, \
             patch.object(library, "_load_project_catalog", side_effect=AssertionError) as load:
            node._schedule_project_manifest_refresh(live["state"], self.root.as_posix(), [])
            result = finish_worker(node, live)
            audit.assert_not_called()
            load.assert_not_called()
        self.assertIn("전체 폴더", result["error"])
        self.assertEqual(result["selected_folder_path"], "Present")
        self.assertEqual(result["assets"], state["assets"])
        self.assertFalse(result.get("refresh_folder"))

    def test_folder_refresh_linked_root_and_failure_keep_last_complete_catalog(self):
        from _hmb_image_asset_sites import _folder_identity
        linked = self.root.parent / "Partner"
        linked.mkdir()
        site = _folder_identity(linked)
        folder = f"site:{site}"
        profile = {"revision": "fixture", "write_site_id": "hq",
                   "links": [{"id": site, "label": "Partner", "root": linked.as_posix()}]}
        with patch.object(library, "get_site_settings", return_value=profile):
            state = library._load_project_catalog(self.root, library._default_state(), use_shared_cache=False)
            state["selected_folder_path"] = folder
            (linked / "added.png").write_bytes(b"new")
            with patch.object(library, "_catalog_directory_entries", wraps=library._catalog_directory_entries) as entries:
                result = library._refresh_image_folder(state, str(self.root), folder)
            self.assertEqual([c.args[1] for c in entries.call_args_list], [linked])
            new = next(r for r in result["assets"] if r["relative_path"] == folder + "/added.png")
            key = library._session_catalog_key("catalog", self.root)
            previous = library._CATALOG_READS[key]
            with patch.object(library, "_catalog_directory_entries", side_effect=PermissionError):
                with self.assertRaises(PermissionError):
                    library._refresh_image_folder(state, str(self.root), folder)
            self.assertIs(previous, library._CATALOG_READS[key])
            with self.assertRaises(ValueError):
                library._refresh_image_folder(state, str(self.root), folder + "/../escape")
            full = library._load_project_catalog(self.root, result, use_shared_cache=False)
            match = next(r for r in full["assets"] if r["relative_path"] == new["relative_path"])
            self.assertEqual(new["asset_library_id"], match["asset_library_id"])

    def test_add_after_scoped_refresh_registers_direct_copy_in_place(self):
        from PIL import Image
        state = library._load_project_catalog(self.root, library._default_state(), use_shared_cache=False)
        state["selected_folder_path"] = "Present"
        copied = self.root / "Present/Direct.png"
        Image.new("RGB", (2, 2), "blue").save(copied)
        original = copied.read_bytes()
        with patch.object(library, "_ASSET_THUMBNAIL_CACHE_ROOT", self.root.parent / "thumbs"), \
             patch.object(library, "_publish_thumbnail_payload", return_value="memory://direct"), \
             patch.object(library, "_audit_project_manifest_refresh", side_effect=AssertionError):
            current = library._refresh_image_folder(state, str(self.root), "Present")
            row = next(r for r in current["assets"] if r["relative_path"] == "Present/Direct.png")
            self.assertFalse(row["registered"])
            registered = library._apply_asset_registration(current, {
                "request_id": uuid.uuid4().hex, "project_uid": current["project_uid"],
                "source_kind": "project", "asset_library_id": row["asset_library_id"],
                "relative_path": row["relative_path"], "asset_id": "Direct", "image_name": "Direct",
                "image_main_type": "Character", "image_sub_type": "Full Appearance",
            }, normalized=True)
        self.assertEqual(copied.read_bytes(), original)
        self.assertEqual(list(copied.parent.glob("Direct*")), [copied])
        matching = [r for r in registered["assets"] if r["asset_library_id"] == row["asset_library_id"]]
        self.assertEqual([r["registered"] for r in matching], [True])
        records = json.loads(self.manifest.read_bytes())["assets"]
        self.assertEqual([r["path"] for r in records].count("Present/Direct.png"), 1)
        self.assertIn(self.missing, records)

    def test_partial_refresh_cannot_retire_a_missing_registration_or_replace_the_cache(self):
        state = library._load_project_catalog(self.root, library._default_state(), use_shared_cache=False)
        state["selected_folder_path"] = "Present"
        key = library._session_catalog_key("catalog", self.root)
        previous = library._CATALOG_READS[key]
        with patch.object(library, "_catalog_directory_entries", return_value=[]):
            with self.assertRaisesRegex(ValueError, "전체 폴더"):
                library._refresh_image_folder(state, str(self.root), "Present")
        self.write_manifest({**self.payload, "assets": [self.keep, self.keep]})
        with self.assertRaisesRegex(ValueError, "duplicate registration"):
            library._refresh_image_folder(state, str(self.root), "Present")
        self.assertIs(previous, library._CATALOG_READS[key])

    def test_direct_copy_visible_before_slow_original_recheck_and_add_wins_race(self):
        from PIL import Image
        initial = library._load_project_catalog(self.root, library._default_state(), use_shared_cache=False)
        initial.update(selected_folder_path="Present", refresh_folder="Present", refresh_revision=1)
        key = library._session_catalog_key("catalog", self.root)
        prior = library._CATALOG_READS[key]
        for row in prior.result()["assets"]:
            row["catalog_file_stamp"] = "v2:unverified"
        # Alphabetically last. A normal full pass would block on Hero first.
        nested = "Present/Animals/Stripes"
        (self.root / nested).mkdir(parents=True)
        (self.root / "Present/Unconfirmed").mkdir()
        Image.new("RGB", (3, 3), "red").save(self.root / nested / "Zebra.png")
        node, live, published = fake_node(initial)
        started, release = threading.Event(), threading.Event()
        probe = library._asset_content_probe

        def slow_original(path, size):
            if path.name == "Hero.png":
                started.set()
                release.wait(5)
            return probe(path, size)

        async def run():
            node._schedule_project_manifest_refresh(initial, self.root.as_posix(), [])
            try:
                self.assertTrue(await asyncio.to_thread(started.wait, 3))
                self.assertEqual(len(published), 2)
                preview = live["state"]
                self.assertFalse(preview["scan_busy"])
                self.assertIs(library._CATALOG_READS[key], prior)
                zebra = next(r for r in preview["assets"] if r["relative_path"] == f"{nested}/Zebra.png")
                self.assertFalse(zebra["registered"])
                self.assertTrue(zebra["media_signature"])
                self.assertEqual(library._catalog_session_lock(key).acquire(blocking=False), True)
                library._catalog_session_lock(key).release()
                node._hmb_scan_generation += 1  # Add supersedes the preview worker.
                result = library._apply_asset_registration(preview, {
                    "request_id": uuid.uuid4().hex, "project_uid": preview["project_uid"],
                    "source_kind": "project", "asset_library_id": zebra["asset_library_id"],
                    "relative_path": zebra["relative_path"], "asset_id": "Zebra", "image_name": "Zebra",
                    "image_main_type": "Character", "image_sub_type": "Full Appearance",
                }, normalized=True)
                self.assertTrue(result["asset_registration_result"]["asset_library_id"])
            finally:
                release.set()
                await asyncio.to_thread(node._hmb_scan_thread.join, 4)
            self.assertEqual(len(published), 2)
            cached = library._CATALOG_READS[key].result()
            self.assertTrue(any(r["relative_path"] == f"{nested}/Zebra.png" and r["registered"]
                                for r in cached["assets"]))
            self.assertIn("Present/Animals", cached["folders"])
            self.assertIn(nested, cached["folders"])
            self.assertNotIn("Present/Unconfirmed", cached["folders"])
            self.make_image(f"{nested}/Another.png")
            result["selected_folder_path"] = nested
            refreshed = library._refresh_image_folder(result, str(self.root), nested)
            self.assertTrue(any(r["relative_path"] == f"{nested}/Another.png" for r in refreshed["assets"]))

        with patch.object(library, "_asset_content_probe", side_effect=slow_original), \
             patch.object(library, "_ASSET_THUMBNAIL_CACHE_ROOT", self.root.parent / "thumbs"), \
             patch.object(library, "_publish_thumbnail_payload", return_value="memory://zebra"):
            asyncio.run(run())

    def test_folder_copy_survives_following_incremental_scan_with_stale_directory_stamps(self):
        with patch.object(library, "_catalog_directory_stamp", return_value=(1, 1)):
            state = library._load_project_catalog(self.root, library._default_state(), use_shared_cache=False)
            state["selected_folder_path"] = "Present"
            self.make_image("Present/new.png")
            result = library._refresh_image_folder(state, str(self.root), "Present")
            incremental = library._scan_project_assets(self.root, previous_scan=result)
            self.assertIn("Present/new.png", [r["relative_path"] for r in incremental["assets"]])

    def test_scoped_refresh_reuses_verified_cold_index_and_detects_same_time_replacement(self):
        image = self.root / "Present/Hero.png"
        with patch.object(library, "_windows_folder_change_times", return_value={}):
            state = library._load_project_catalog(self.root, library._default_state(), use_shared_cache=False)
            state["selected_folder_path"] = "Present"
            original = image.stat()
            image.write_bytes(b"x" * original.st_size)
            os.utime(image, ns=(original.st_atime_ns, original.st_mtime_ns))
            self.make_image("Present/nested/new.png")
            result = library._refresh_image_folder(state, str(self.root), "Present")
            def signature(view):
                return next(r["media_signature"] for r in view["assets"] if r["relative_path"] == "Present/Hero.png")
            self.assertNotEqual(signature(result), signature(state))
            with patch.dict(library._CATALOG_READS, clear=True), \
                 patch.object(library, "_scan_project_assets", side_effect=AssertionError("redundant full rescan")):
                cold = library._load_project_catalog(self.root, library._default_state())
            self.assertEqual(signature(cold), signature(result))
            self.assertIn("Present/nested/new.png", [r["relative_path"] for r in cold["assets"]])

    def test_reorganized_share_refresh_and_confirm_after_winerror_59(self):
        old = self.make_image("add/e203/Tree.png")
        self.payload["assets"] = [self.keep, record("add/e203/Tree.png", "Tree")]
        self.write_manifest(self.payload)
        # Model an SMB share that coalesces parent directory timestamps.
        with patch.object(library, "_catalog_directory_stamp", side_effect=lambda st: (st.st_dev, st.st_ino)):
            self._check_reorganized_catalog(old)
        new = self.root / "add/BG/Tree.png"
        before = self.manifest.read_bytes()
        stat_path = library._refresh_manifest_regular_stat

        def stale(path):
            if path == old:
                raise smb_path_error(path)
            return stat_path(path)

        with patch.object(library, "_refresh_manifest_regular_stat", side_effect=stale):
            review = self.audit()
            self.assertEqual(review["missing_paths"], ["add/e203/Tree.png"])
            self.assertIn("add/BG/Tree.png", review["unregistered_paths"])
            self.assertEqual(self.manifest.read_bytes(), before)
            result = library._clean_project_manifest_refresh(review, lambda: True)
            self.assertEqual(Path(result["backup_path"]).read_bytes(), before)
            self.assertFalse(self.audit()["missing_paths"])
        self.assertEqual(json.loads(self.manifest.read_bytes())["assets"], [self.keep])
        self.assertTrue(new.is_file())
        self.assertFalse(old.parent.exists())

    def test_delete_and_move_whole_folders_release_only_the_old_registrations(self):
        deleted = [record("add/e203/BG/Tree.png", "Tree"), record("add/e203/Sky.png", "Sky")]
        moved = [record("CH/Hero.png", "Character"), record("CH/Alt/Mask.png", "Mask")]
        for item in deleted + moved:
            item["registration_owner"] = "other-author"
            self.make_image(item["path"])
        self.write_manifest({**self.payload, "assets": [self.keep, *deleted, *moved]})
        original = self.manifest.read_bytes()
        for item in deleted:
            (self.root / item["path"]).unlink()
        (self.root / "add/e203/BG").rmdir()
        (self.root / "add/e203").rmdir()
        (self.root / "Sorted").mkdir()
        (self.root / "CH").rename(self.root / "Sorted/CH")

        review = self.audit()
        self.assertEqual(set(review["missing_paths"]), {item["path"] for item in deleted + moved})
        self.assertTrue(all(f"Sorted/{item['path']}" in review["unregistered_paths"] for item in moved))
        self.assertEqual(self.manifest.read_bytes(), original)
        result = library._clean_project_manifest_refresh(review, lambda: True)
        self.assertEqual(result["cleaned_count"], 4)
        self.assertEqual(json.loads(self.manifest.read_bytes())["assets"], [self.keep])
        self.assertFalse((self.root / "add/e203").exists())
        self.assertFalse((self.root / "CH").exists())
        for item in moved:
            self.assertTrue((self.root / "Sorted" / item["path"]).is_file())

        # Recreate the same filename, name and ID after confirmed deletion.
        replacement = self.make_image(deleted[0]["path"])
        replacement.write_bytes(b"new image content")
        self.assertIn(deleted[0]["path"], self.audit()["unregistered_paths"])
        library._write_asset_manifest_record(self.root, record(deleted[0]["path"], "Tree"))
        restored = library._read_asset_manifest(self.root)[deleted[0]["path"].casefold()]
        self.assertEqual((restored["asset_id"], restored["image_name"]), ("Tree", "Tree"))
        self.assertNotEqual(restored.get("registration_owner"), "other-author")

    def _check_reorganized_catalog(self, old):
        library._catalog_file_inventory(self.root, incremental=True)
        new = self.root / "add/BG/Tree.png"
        new.parent.mkdir()
        old.rename(new)
        old.parent.rmdir()
        real_lstat = Path.lstat

        def stale(path):
            if path == old.parent:
                raise smb_path_error(path)
            return real_lstat(path)

        with patch.object(Path, "lstat", stale):
            folders, files, _ = library._catalog_file_inventory(self.root, incremental=True)
        self.assertNotIn("add/e203", folders)
        self.assertIn("add/BG", folders)
        self.assertIn(new, files)

    def test_share_error_on_listed_folder_retries_once_and_retains_json(self):
        directory = self.root / "Present"
        real_scan = library.os.scandir
        for permanent in (False, True):
            for catalog in (False, True):
                calls = []

                def scan(path):
                    if Path(path) == directory:
                        calls.append(path)
                        if permanent or len(calls) == 1:
                            raise smb_path_error(path)
                    return real_scan(path)
                before = self.manifest.read_bytes()
                with self.subTest(permanent=permanent, catalog=catalog), patch.object(library.os, "scandir", side_effect=scan):
                    if catalog:
                        if permanent:
                            with self.assertRaises(OSError):
                                library._catalog_file_inventory(self.root, incremental=True, full=True)
                        else:
                            folders, _, _ = library._catalog_file_inventory(self.root, incremental=True, full=True)
                            self.assertIn("Present", folders)
                    else:
                        review = library._audit_project_manifest_refresh(self.root)
                        self.assertEqual(review["safe_to_clean"], not permanent, review["error"])
                    self.assertEqual(len(calls), 2)
                    self.assertEqual(self.manifest.read_bytes(), before)

    def state(self):
        state = library._default_state()
        state.update({
            "catalog_root": self.root.parent.as_posix(),
            "project_root": self.root.as_posix(),
            "project_id": "ProjectA",
            "project_uid": "project-a-uid",
            "projects": [{"project_id": "ProjectA", "project_uid": "project-a-uid",
                          "name": "ProjectA", "label": "ProjectA", "path": self.root.as_posix()}],
            "assets": [{
                **self.keep,
                "relative_path": self.keep["path"],
                "path": (self.root / self.keep["path"]).as_posix(),
                "asset_library_id": "library:present-hero",
                "source_uid": "project:library:present-hero",
                "source_kind": "project", "registered": True,
                "selected": True, "selection_order": 1, "extension": ".png",
            }],
        })
        return library._normalize_state(state)

    def refresh_node(self, initial=None):
        node, live, published = fake_node(initial or self.state())
        with patch.object(library, "_load_project_catalog", side_effect=lambda _root, state, **_kw: deepcopy(state)):
            pending = node._schedule_project_manifest_refresh(live["state"], self.root.parent.as_posix(), [])
            self.assertTrue(pending["scan_busy"])
            completed = finish_worker(node, live)
        self.assertEqual(completed["asset_refresh_review"]["status"], "review")
        self.assertIsInstance(node._hmb_refresh_authority, dict)
        return node, live, published

    def test_shot_history_echo_keeps_the_normalized_catalog_cache_key(self):
        state = self.state()
        asset = state["assets"][0]
        notice = dict(uid=asset["source_uid"], label=asset["image_name"], path=asset["path"])
        routing = state["shot_routing"]
        routing["shots"][0]["image_link_notices"] = [notice]
        for dismissed in (False, True):
            routing = library._normalize_shot_routing(routing, [])
            shot = routing["shots"][0]
            previous = deepcopy(shot)
            if dismissed:
                shot["revision"] += 1
                shot["image_link_notices"] = []
            library._retain_shot_image_link_history(shot, previous)
            self.assertEqual(shot["image_link_notices"], [] if dismissed else [notice])
            if dismissed:
                self.assertEqual(shot["dismissed_image_link_uids"], [notice["uid"]])
            normalized = library._normalize_shot_routing(routing, [])
            self.assertEqual(json.dumps(normalized), json.dumps(routing))

    def test_removed_shot_file_is_only_history_even_after_same_path_returns(self):
        state = self.state()
        state["project_cache_uid"] = self.payload["project_cache_uid"]
        old = deepcopy(state["assets"][0])
        uid = old["source_uid"]
        state["shot_routing"]["shots"][0]["selected_source_uids"] = [uid]
        scan = {**state, "assets": [], "warnings": []}
        gone = library._merge_scan_with_state(scan, state)
        shot = gone["shot_routing"]["shots"][0]
        self.assertEqual(shot["selected_source_uids"], [])
        self.assertEqual(shot["image_link_notices"], [dict(uid=uid, label=old["image_name"], path=old["path"])])
        restored = library._merge_scan_with_state({**scan, "assets": [dict(old, selected=False, registered=False)]}, gone)
        self.assertFalse(restored["assets"][0]["registered"])
        self.assertFalse(restored["assets"][0]["selected"])
        self.assertEqual(restored["shot_routing"]["shots"][0]["selected_source_uids"], [])

    def linked_refresh_fixture(self):
        from _hmb_image_asset_sites import _folder_identity

        manifests = [self.manifest]
        links = []
        for label in ("Partner A", "Partner B"):
            root = self.root.parent / label
            manifest = root / ".json" / self.manifest.name
            manifest.parent.mkdir(parents=True)
            manifest.write_bytes(self.manifest.read_bytes())
            media = root / self.keep["path"]
            media.parent.mkdir(parents=True)
            media.write_bytes((self.root / self.keep["path"]).read_bytes())
            links.append({"id": _folder_identity(root), "label": label, "root": root.as_posix()})
            manifests.append(manifest)
        return {"revision": "linked-v1", "links": links, "write_site_id": links[0]["id"]}, manifests

    @unittest.skipUnless(os.name == "nt", "Windows sharing modes")
    def test_open_reader_allows_reorganization_and_confirming_another_users_deletion(self):
        self.missing["registration_owner"] = "a-different-workstation-user"
        self.write_manifest(self.payload)
        old = self.make_image(self.missing["path"])
        moved = self.root / "Reclassified.png"
        rename = [sys.executable, "-B", "-c",
                  "import sys; from pathlib import Path; Path(sys.argv[1]).rename(sys.argv[2])",
                  str(old), str(moved)]
        # A legacy read handle reproduces the Explorer operation failing.
        with old.open("rb"):
            blocked = subprocess.run(rename, capture_output=True, timeout=10)
            self.assertNotEqual(blocked.returncode, 0)
            self.assertIn(b"WinError 32", blocked.stderr)
            self.assertEqual(self.audit()["missing_count"], 0)
        before = self.manifest.read_bytes()
        # A running node keeps parsed registrations after the read finishes.
        cached_registrations = library._read_asset_manifest(self.root)
        with library._open_shared_asset_read(old) as image:
            subprocess.run(rename, check=True, capture_output=True, timeout=10)
            old.parent.rmdir()
            self.assertTrue(image.read())
            node, live, _ = self.refresh_node()
            review = live["state"]["asset_refresh_review"]
            self.assertEqual(review["missing_paths"], [self.missing["path"]])
            self.assertEqual(before, self.manifest.read_bytes())
            with patch.object(library, "_load_project_catalog", side_effect=lambda _, state, **kw: deepcopy(state)):
                node._schedule_project_manifest_cleanup(live["state"], {"request_id": review["request_id"]})
                report = finish_worker(node, live)["asset_refresh_review"]
                self.assertEqual(report["cleaned_count"], 1, report)
            self.assertIn(self.missing["path"].casefold(), cached_registrations)
            self.assertEqual(json.loads(self.manifest.read_bytes())["assets"], [self.keep])
        self.assertFalse(old.parent.exists())
        self.assertTrue(moved.is_file())

    @unittest.skipUnless(os.name == "nt", "Windows sharing modes")
    def test_other_process_deletes_image_while_hmb_reader_is_open(self):
        old = self.make_image(self.missing["path"])
        self.missing["registration_owner"] = "another-user"
        self.write_manifest(self.payload)
        before = self.manifest.read_bytes()
        with library._open_shared_asset_read(old) as image:
            subprocess.run([sys.executable, "-B", "-c",
                            "import os, sys; os.unlink(sys.argv[1])", str(old)],
                           check=True, capture_output=True, timeout=10)
            self.assertTrue(image.read())
        review = self.audit()
        self.assertEqual(review["missing_paths"], [self.missing["path"]])
        self.assertEqual(before, self.manifest.read_bytes())
        library._clean_project_manifest_refresh(review, lambda: True)
        self.assertEqual(json.loads(self.manifest.read_bytes())["assets"], [self.keep])

    @unittest.skipUnless(os.name == "nt", "Windows sharing modes")
    def test_legacy_reader_releases_json_after_first_replace_attempt(self):
        review = self.audit()
        replace = os.replace
        conflicts = []
        with self.manifest.open("rb") as legacy_reader:
            def legacy_conflict(source, destination):
                try:
                    return replace(source, destination)
                except PermissionError as exc:
                    conflicts.append(exc.winerror)
                    legacy_reader.close()
                    raise

            with patch.object(library.os, "replace", side_effect=legacy_conflict):
                result = library._clean_project_manifest_refresh(review, lambda: True)
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(result["cleaned_count"], 1)
        self.assertEqual(json.loads(self.manifest.read_bytes())["assets"], [self.keep])

    def test_full_refresh_rejects_a_link_lost_between_audit_and_scan(self):
        profile, manifests = self.linked_refresh_fixture()
        load = library._load_project_catalog
        with patch.object(library, "get_site_settings", return_value=profile):
            initial = load(self.root, library._default_state(), use_shared_cache=False)
            node, live, _ = fake_node(initial)
            key = library._session_catalog_key("catalog", self.root)
            prior = library._CATALOG_READS[key]

            def drop_link(*args, **kwargs):
                root = manifests[-1].parents[1]
                root.rename(root.with_name("Disconnected"))
                return load(*args, **kwargs)

            with patch.object(library, "_load_project_catalog", side_effect=drop_link):
                node._schedule_project_manifest_refresh(live["state"], self.root.as_posix(), [])
                completed = finish_worker(node, live)
            self.assertEqual(completed["asset_refresh_review"]["status"], "error")
            self.assertIn("verified linked folder", completed["error"])
            self.assertIsNone(node._hmb_refresh_authority)
            self.assertIs(library._CATALOG_READS[key], prior)
            self.assertEqual(completed["assets"], initial["assets"])

    def test_refresh_previews_and_cleans_each_linked_json_after_confirmation(self):
        profile, manifests = self.linked_refresh_fixture()
        originals = {path: path.read_bytes() for path in manifests}
        with patch.object(library, "get_site_settings", return_value=profile):
            node, live, _ = self.refresh_node()
            report = live["state"]["asset_refresh_review"]
            self.assertEqual(report["project_root"], self.root.as_posix())
            self.assertEqual([row["label"] for row in report["folders"]], ["Ai_Ct_image", "Partner A", "Partner B"])
            self.assertEqual(report["missing_count"], 3)
            self.assertEqual(report["missing_paths"], [self.missing["path"],
                f"Partner A / {self.missing['path']}", f"Partner B / {self.missing['path']}"])
            self.assertEqual({path: path.read_bytes() for path in manifests}, originals)
            self.assertNotIn("inventory_digest", str(report))
            with patch.object(library, "_load_project_catalog", side_effect=lambda _root, state, **_kw: deepcopy(state)) as reload:
                node._schedule_project_manifest_cleanup(live["state"], {"request_id": report["request_id"]})
                applied = finish_worker(node, live)
                self.assertFalse(applied["scan_busy"])
                reload.assert_called_once()
        report = applied["asset_refresh_review"]
        self.assertEqual((report["status"], report["cleaned_count"], report["missing_count"]), ("cleaned", 3, 0))
        for path, row in zip(manifests, report["folders"], strict=True):
            self.assertEqual(row["cleaned_count"], 1)
            self.assertEqual(Path(row["backup_path"]).read_bytes(), originals[path])
            self.assertEqual(json.loads(path.read_bytes())["assets"], [self.keep])
            self.assertTrue((path.parents[1] / self.keep["path"]).is_file())

    def test_jettmini_moved_under_default_and_linked_roots_reuses_id_after_one_confirmation(self):
        from PIL import Image
        from _hmb_image_asset_sites import _folder_identity

        linked = self.root.parent / "Partner"
        linked.mkdir()
        site = _folder_identity(linked)
        profile = {"revision": "jett-fixture", "write_site_id": "hq",
                   "links": [{"id": site, "label": "Partner", "root": linked.as_posix()}]}
        name = "JettMini_ASheet_BoosterOn_"
        old = f"CH/{name}.png"
        moved = f"CH/e200/{name}.png"
        old_deep = "CH/OldTree/variants/lod/Deep.png"
        new_deep = "CH/e200/variants/lod/Deep.png"
        deleted = "CH/RemovedTree/variants/lod/Gone.png"
        sibling = "CH/OldTreeSibling/variants/lod/Keep.png"
        manifests = []
        for root in (self.root, linked):
            for relative in (old, old_deep, deleted, sibling):
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                Image.new("RGB", (2, 2), "red").save(path)
            manifest = root / ".json" / self.manifest.name
            manifest.parent.mkdir(exist_ok=True)
            manifest.write_text(json.dumps({**self.payload, "assets": [record(old, name), record(old_deep, "Deep"),
                                record(deleted, "Gone"), record(sibling, "Keep")]}), encoding="utf-8")
            manifests.append(manifest)
            (root / moved).parent.mkdir(parents=True)
            (root / old).rename(root / moved)
            (root / "CH/OldTree/variants").rename(root / "CH/e200/variants")
            (root / "CH/OldTree").rmdir()
            (root / deleted).unlink()
            for relative in ("CH/RemovedTree/variants/lod", "CH/RemovedTree/variants", "CH/RemovedTree"):
                (root / relative).rmdir()

        def register(state, relative, title):
            row = next(row for row in state["assets"] if row["relative_path"] == relative)
            return library._apply_asset_registration(state, {
                "request_id": uuid.uuid4().hex, "project_uid": state["project_uid"],
                "source_kind": "project", "asset_library_id": row["asset_library_id"], "relative_path": relative,
                "asset_id": title, "image_name": title, "image_main_type": "Character",
                "image_sub_type": "Full Appearance", "site_settings_revision": profile["revision"],
            })

        with patch.object(library, "get_site_settings", return_value=profile), \
             patch.object(library, "_ASSET_CATALOG_INDEX_ROOT", self.root.parent / "local-index"), \
             patch.object(library, "_ASSET_THUMBNAIL_CACHE_ROOT", self.root.parent / "local-thumbs"), \
             patch.object(library, "_publish_thumbnail_payload", return_value="memory://jett"):
            initial = library._load_project_catalog(self.root, library._default_state(), use_shared_cache=False)
            prefixes = ["", f"site:{site}/"]
            for prefix in prefixes:
                with self.assertRaises(library._RegistrationFieldConflict) as collision:
                    register(initial, prefix + moved, name)
                self.assertEqual(collision.exception.existing_path, old)
            before = [file.read_bytes() for file in manifests]
            node, live, _ = fake_node(initial)
            with patch.object(library, "_catalog_directory_entries", wraps=library._catalog_directory_entries) as reads:
                node._schedule_project_manifest_refresh(initial, self.root.as_posix(), [])
                report = finish_worker(node, live)["asset_refresh_review"]
            reads.assert_not_called()
            self.assertEqual(report["status"], "review", report)
            self.assertCountEqual(report["missing_paths"], [label + path for label in ("", "Partner / ")
                                                            for path in (old, old_deep, deleted)])
            self.assertEqual([file.read_bytes() for file in manifests], before)
            node._schedule_project_manifest_cleanup(live["state"], {"request_id": report["request_id"]})
            state = finish_worker(node, live)
            self.assertEqual(state["asset_refresh_review"]["cleaned_count"], 6, state["asset_refresh_review"])
            for file in manifests:
                self.assertEqual(json.loads(file.read_bytes())["assets"], [record(sibling, "Keep")])
            for prefix in prefixes:
                for relative, title in ((moved, name), (new_deep, "Deep")):
                    row = next(r for r in state["assets"] if r["relative_path"] == prefix + relative)
                    self.assertFalse(row["registered"])
                    state = register(state, prefix + relative, title)
            for file in manifests:
                records = json.loads(file.read_bytes())["assets"]
                self.assertEqual({r["path"]: r["asset_id"] for r in records},
                                 {sibling: "Keep", moved: name, new_deep: "Deep"})

    def test_incomplete_and_changed_folder_registries_are_preserved(self):
        profile, (default, available, unreadable) = self.linked_refresh_fixture()
        unreadable.write_bytes(b'{"malformed user metadata"')
        unreadable_before = unreadable.read_bytes()
        with patch.object(library, "get_site_settings", return_value=profile), patch.object(
            library, "_load_project_catalog", side_effect=lambda _root, state, **_kw: deepcopy(state)
        ):
            node, live, _ = self.refresh_node()
            first_report = live["state"]["asset_refresh_review"]
            self.assertEqual(first_report["missing_count"], 2)
            self.assertIn("Partner B", first_report["error"])
            replacement = dict(self.payload, assets=[*self.payload["assets"], record("Other.png", "FreshRegistration")])
            available.write_text(json.dumps(replacement), encoding="utf-8")
            available_before = available.read_bytes()
            node._schedule_project_manifest_cleanup(live["state"], {"request_id": first_report["request_id"]})
            finished = finish_worker(node, live)["asset_refresh_review"]
        self.assertEqual(finished["cleaned_count"], 1)
        self.assertIn("Partner A", finished["error"])
        self.assertIn("Partner B", finished["error"])
        self.assertEqual(json.loads(default.read_bytes())["assets"], [self.keep])
        self.assertEqual(available.read_bytes(), available_before)
        self.assertEqual(unreadable.read_bytes(), unreadable_before)

    def test_audit_full_relative_paths_missing_folder_and_no_mutation(self):
        before = self.snapshot()
        review = self.audit()
        self.assertEqual(review["registered_count"], 2)
        self.assertEqual(review["file_count"], 2)
        self.assertEqual(review["missing_paths"], ["RemovedFolder/Hero.png"])
        self.assertEqual(review["missing_records"], [self.missing])
        self.assertEqual(review["unregistered_paths"], ["Unregistered/Hero.png"])
        self.assertEqual(review["missing_count"], 1)
        self.assertEqual(review["unregistered_count"], 1)
        self.assertEqual(self.snapshot(), before)

    def test_cleanup_preserves_metadata_cache_uid_files_and_unregistered_status(self):
        before = self.snapshot()
        cached = library._read_asset_manifest(self.root)
        self.assertIn(self.missing["path"].casefold(), cached)
        cache_uid = library._project_cache_uid(self.root)
        result = library._clean_project_manifest_refresh(self.audit(), lambda: True)
        expected = {**self.payload, "assets": [self.keep]}
        self.assertEqual(json.loads(self.manifest.read_text(encoding="utf-8")), expected)
        self.assertEqual(result["cleaned_count"], 1)
        self.assertEqual(result["missing_count"], 0)
        self.assertEqual(result["unregistered_paths"], ["Unregistered/Hero.png"])
        self.assertEqual(Path(result["backup_path"]).read_bytes(), before[".json/" + self.manifest.name])
        self.assertEqual(library._project_cache_uid(self.root), cache_uid)
        self.assertNotIn(self.missing["path"].casefold(), library._read_asset_manifest(self.root))
        for relative, content in before.items():
            if relative.lower().endswith(".png"):
                self.assertEqual((self.root / relative).read_bytes(), content)

    def test_backup_rotation_keeps_three_feature_backups_and_user_backup(self):
        user_backup = self.manifest.parent / "customer-backup.json.bak"
        user_backup.write_bytes(b"user-owned")
        last_backup = None
        for index in range(4):
            self.write_manifest({**self.payload, "assets": [self.keep, record(f"Absent/Gone{index}.png", f"Gone{index}")]})
            result = library._clean_project_manifest_refresh(self.audit(), lambda: True)
            last_backup = Path(result["backup_path"])
        backups = list(self.manifest.parent.glob("hmb_image_assets.refresh-*.json.bak"))
        self.assertEqual(len(backups), 3)
        self.assertIn(last_backup, backups)
        self.assertEqual(user_backup.read_bytes(), b"user-owned")

    def test_legacy_list_container_is_retained(self):
        self.write_manifest([self.keep, self.missing])
        library._clean_project_manifest_refresh(self.audit(), lambda: True)
        self.assertEqual(json.loads(self.manifest.read_text(encoding="utf-8")), [self.keep])

    def test_project_without_manifest_is_read_only_and_cannot_clean(self):
        empty = self.root.parent / "NoManifest"
        empty.mkdir()
        (empty / "Unregistered.png").write_bytes(b"image")
        review = library._audit_project_manifest_refresh(empty)
        self.assertEqual(review["unregistered_paths"], ["Unregistered.png"])
        self.assertEqual(review["registered_count"], 0)
        self.assertFalse((empty / ".json").exists())
        with self.assertRaises(ValueError):
            library._clean_project_manifest_refresh(review, lambda: True)
        self.assertFalse((empty / ".json").exists())

    def test_missing_project_root_fails_closed(self):
        review = library._audit_project_manifest_refresh(self.root.parent / "MissingProject")
        self.assertFalse(review["safe_to_clean"])
        self.assertTrue(review["error"])

    def test_corrupt_json_fails_closed_and_is_untouched(self):
        self.manifest.write_bytes(b'{"assets": [broken json')
        before = self.snapshot()
        review = library._audit_project_manifest_refresh(self.root)
        self.assertFalse(review["safe_to_clean"])
        with self.assertRaises(ValueError):
            library._clean_project_manifest_refresh(review, lambda: True)
        self.assertEqual(self.snapshot(), before)

    def test_malformed_duplicate_and_unsafe_paths_fail_closed(self):
        for entries in ([None], [{"path": "../Outside.png"}], [self.keep, deepcopy(self.keep)]):
            with self.subTest(entries=entries):
                self.write_manifest({**self.payload, "assets": entries})
                before = self.snapshot()
                review = library._audit_project_manifest_refresh(self.root)
                self.assertFalse(review["safe_to_clean"])
                self.assertTrue(review["error"])
                self.assertEqual(self.snapshot(), before)

    def test_permissions_error_is_not_reported_as_missing_media(self):
        before = self.snapshot()
        actual = library.os.scandir

        def denied(path):
            if Path(path) == self.root / "Present":
                raise PermissionError("simulated folder permission denial")
            return actual(path)

        with patch.object(library.os, "scandir", side_effect=denied):
            review = library._audit_project_manifest_refresh(self.root)
        self.assertFalse(review["safe_to_clean"])
        self.assertIn("permission denial", review["error"])
        self.assertEqual(self.snapshot(), before)

    def test_partial_directory_enumeration_fails_closed(self):
        actual = library.os.scandir

        class PartialEntries:
            def __enter__(inner):
                inner.real = actual(self.root)
                return inner

            def __iter__(inner):
                yield next(inner.real)
                raise OSError("simulated share disconnect during enumeration")

            def __exit__(inner, *_args):
                inner.real.close()

        with patch.object(library.os, "scandir", side_effect=lambda path: PartialEntries() if Path(path) == self.root else actual(path)):
            review = library._audit_project_manifest_refresh(self.root)
        self.assertFalse(review["safe_to_clean"])
        self.assertIn("disconnect", review["error"])

    def test_inventory_limit_is_incomplete_not_missing(self):
        with patch.object(library, "MAX_ASSETS", 1):
            # Remove registered rows so this exercises the image walk limit.
            self.write_manifest({**self.payload, "assets": []})
            review = library._audit_project_manifest_refresh(self.root)
        self.assertFalse(review["safe_to_clean"])
        self.assertIn("complete-image", review["error"])

    def test_concurrent_add_invalidates_review_without_losing_add(self):
        review = self.audit()
        added = record("Unregistered/Hero.png", "NewlyAdded")
        library._write_asset_manifest_record(self.root, added)
        committed = self.manifest.read_bytes()
        with self.assertRaisesRegex(ValueError, "changed"):
            library._clean_project_manifest_refresh(review, lambda: True)
        self.assertEqual(self.manifest.read_bytes(), committed)
        self.assertIn(added, json.loads(committed)["assets"])

    def test_restored_file_and_new_inventory_invalidate_review(self):
        for relative in ("RemovedFolder/Hero.png", "NewFolder/New.png"):
            with self.subTest(relative=relative):
                review = self.audit()
                self.make_image(relative)
                committed = self.manifest.read_bytes()
                with self.assertRaisesRegex(ValueError, "changed"):
                    library._clean_project_manifest_refresh(review, lambda: True)
                self.assertEqual(self.manifest.read_bytes(), committed)

    def test_permission_loss_at_confirmation_leaves_manifest_untouched(self):
        review = self.audit()
        committed = self.manifest.read_bytes()
        with patch.object(library.os, "scandir", side_effect=PermissionError("share inaccessible")):
            with self.assertRaisesRegex(ValueError, "inaccessible"):
                library._clean_project_manifest_refresh(review, lambda: True)
        self.assertEqual(self.manifest.read_bytes(), committed)

    def test_expired_authority_before_lock_creates_no_backup(self):
        review = self.audit()
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "expired"):
            library._clean_project_manifest_refresh(review, lambda: False)
        self.assertEqual(self.snapshot(), before)

    def test_restore_after_reaudit_before_replace_aborts_cleanup(self):
        review = self.audit()
        committed = self.manifest.read_bytes()
        checks = 0

        def current():
            nonlocal checks
            checks += 1
            if checks == 3:
                self.make_image("RemovedFolder/Hero.png")
            return True

        with self.assertRaisesRegex(ValueError, "restored"):
            library._clean_project_manifest_refresh(review, current)
        self.assertEqual(self.manifest.read_bytes(), committed)
        self.assertEqual(list(self.manifest.parent.glob("*.json.bak")), [])
        self.assertEqual(list(self.manifest.parent.glob("*.tmp")), [])

    def test_ambiguous_replace_failure_retains_original_recovery_backup(self):
        review = self.audit()
        original = self.manifest.read_bytes()
        actual_replace = library.os.replace

        def replace_then_disconnect(source, destination):
            actual_replace(source, destination)
            raise OSError("simulated lost SMB acknowledgement after rename")

        with patch.object(library.os, "replace", side_effect=replace_then_disconnect):
            with self.assertRaisesRegex(RuntimeError, "backup retained"):
                library._clean_project_manifest_refresh(review, lambda: True)
        self.assertEqual(json.loads(self.manifest.read_bytes())["assets"], [self.keep])
        backups = list(self.manifest.parent.glob("hmb_image_assets.refresh-*.json.bak"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), original)
        self.assertEqual(list(self.manifest.parent.glob("*.tmp")), [])

    def test_refresh_worker_issues_authority_on_completion_and_keeps_live_edits(self):
        node, live, _ = fake_node(self.state())
        started, release = threading.Event(), threading.Event()
        audit = library._audit_project_manifest_refresh

        def slow_audit(root, **kwargs):
            started.set()
            if not release.wait(3):
                raise RuntimeError("Refresh audit ran synchronously")
            return audit(root, **kwargs)

        with patch.object(library, "_audit_project_manifest_refresh", side_effect=slow_audit), patch.object(
            library, "_load_project_catalog", side_effect=lambda _root, state, **_kw: deepcopy(state)
        ):
            try:
                before = time.monotonic()
                pending = node._schedule_project_manifest_refresh(live["state"], self.root.parent.as_posix(), [])
                self.assertLess(time.monotonic() - before, 0.5)
                self.assertTrue(started.wait(1))
                self.assertTrue(pending["scan_busy"])
                self.assertIsNone(node._hmb_refresh_authority)
                changed = deepcopy(live["state"])
                changed["search"] = "latest filter edit"
                changed["language"] = "ko"
                changed["shot_routing"]["shots"].append({
                    "shot_uuid": str(uuid.uuid4()), "name": "New Shot While Refreshing",
                    "name_is_custom": True, "selected_source_uids": [], "revision": 1,
                })
                live["state"] = library._normalize_state(changed)
                expected_shots = deepcopy(live["state"]["shot_routing"])
            finally:
                release.set()
            completed = finish_worker(node, live)
        self.assertFalse(completed["scan_busy"])
        self.assertEqual(completed["search"], "latest filter edit")
        self.assertEqual(completed["shot_routing"], expected_shots)
        review = completed["asset_refresh_review"]
        self.assertEqual(review["status"], "review")
        self.assertEqual(review["request_id"], node._hmb_refresh_authority["request_id"])
        self.assertNotIn("manifest_digest", review)
        self.assertNotIn("missing_records", review)

    def test_slow_refresh_keeps_catalog_until_worker_replies_or_fails(self):
        for disconnected in (False, True):
            with self.subTest(disconnected=disconnected):
                self.check_delayed_refresh(disconnected)

    def test_event_loop_receives_delay_and_completion_without_another_click(self):
        node, live, published = fake_node(self.state())
        release = threading.Event()
        audit = library._audit_project_manifest_refresh

        def read(root, **kwargs):
            if not release.wait(5):
                raise AssertionError("Test did not release delayed audit")
            return audit(root, **kwargs)

        async def run():
            changed = asyncio.Event()
            original_publish = node._publish_state

            def publish(value, **_kwargs):
                result = original_publish(value)
                changed.set()
                return result

            node._publish_state = publish
            pending = node._schedule_project_manifest_refresh(live["state"], self.root.parent.as_posix(), [])
            changed.clear()
            try:
                await asyncio.wait_for(changed.wait(), 3)
                self.assertTrue(live["state"]["scan_delayed"])
                self.assertEqual(live["state"]["scan_request_id"], pending["scan_request_id"])
                changed.clear()
            finally:
                release.set()
            await asyncio.wait_for(changed.wait(), 3)
            self.assertEqual(live["state"]["asset_refresh_review"]["status"], "review")
            self.assertEqual([(s["scan_busy"], s["scan_delayed"]) for s in published],
                             [(True, False), (True, True), (False, False)])

        with patch.object(library, "PROJECT_REFRESH_TIMEOUT_SECONDS", 0.05), patch.object(
            library, "_audit_project_manifest_refresh", side_effect=read
        ), patch.object(library, "_load_project_catalog", side_effect=lambda _root, state, **_kw: deepcopy(state)):
            asyncio.run(run())

    def check_delayed_refresh(self, disconnected):
        node, live, published = fake_node(self.state())
        started, release = threading.Event(), threading.Event()
        audit = library._audit_project_manifest_refresh

        def blocked_audit(root, **kwargs):
            started.set()
            if not release.wait(5):
                raise AssertionError("Test did not release delayed audit")
            if disconnected:
                raise OSError("project share unavailable")
            return audit(root, **kwargs)

        def refresh():
            return node._schedule_project_manifest_refresh(
                live["state"], self.root.parent.as_posix(), []
            )

        before = deepcopy(live["state"])
        with patch.object(library, "PROJECT_REFRESH_TIMEOUT_SECONDS", 0.05), patch.object(
            library, "_audit_project_manifest_refresh", side_effect=blocked_audit
        ) as audit_call, patch.object(
            library, "_load_project_catalog", side_effect=lambda _root, state, **_kw: deepcopy(state)
        ):
            try:
                pending = refresh()
                self.assertTrue(pending["scan_busy"])
                self.assertFalse(pending["scan_delayed"])
                self.assertTrue(started.wait(1))
                worker = node._hmb_scan_thread
                deadline = time.monotonic() + 2
                while time.monotonic() < deadline and not live["state"]["scan_delayed"]:
                    self.assertFalse(node._consume_pending_catalog_scan_result())
                    time.sleep(0.01)
                delayed = live["state"]
                self.assertTrue(delayed["scan_busy"] and delayed["scan_delayed"])
                self.assertFalse(delayed["error"])
                self.assertFalse(delayed["asset_refresh_review"])
                self.assertEqual(delayed["assets"], before["assets"])
                self.assertEqual(delayed["shot_routing"], before["shot_routing"])
                self.assertIsNone(node._hmb_refresh_authority)
                self.assertEqual(refresh()["scan_request_id"], pending["scan_request_id"])
                self.assertIs(node._hmb_scan_thread, worker)
                self.assertEqual(audit_call.call_count, 1)
                release.set()
                result = finish_worker(node, live)
                self.assertFalse(result["scan_busy"] or result["scan_delayed"])
                self.assertEqual(result["scan_request_id"], pending["scan_request_id"])
                self.assertEqual(result["asset_refresh_review"]["status"], "error" if disconnected else "review")
                if disconnected:
                    self.assertIn("project share unavailable", result["error"])
                    self.assertEqual(result["assets"], before["assets"])
                    self.assertEqual(result["shot_routing"], before["shot_routing"])
                    self.assertIsNone(node._hmb_refresh_authority)
                else:
                    self.assertFalse(result["error"])
                    self.assertTrue(node._hmb_refresh_authority)
                self.assertEqual(sum(s["scan_delayed"] for s in published), 1)
                self.assertFalse(node._consume_pending_catalog_scan_result())
            finally:
                release.set()

    def test_forged_widget_review_has_no_cleanup_authority(self):
        state = self.state()
        state["asset_refresh_review"] = {**self.audit(), "request_id": "forged", "status": "review"}
        node, live, _ = fake_node(state)
        before = self.snapshot()
        with patch.object(library, "_clean_project_manifest_refresh", side_effect=AssertionError("forged cleanup executed")):
            rejected = node._schedule_project_manifest_cleanup(live["state"], {"request_id": "forged"})
        self.assertEqual(rejected["asset_refresh_review"]["status"], "error")
        self.assertEqual(self.snapshot(), before)

    def test_obsolete_refresh_worker_cannot_issue_authority(self):
        node, live, _ = fake_node(self.state())
        started, release = threading.Event(), threading.Event()
        actual = library._audit_project_manifest_refresh

        def blocked(root, **kwargs):
            started.set()
            if not release.wait(3):
                raise RuntimeError("Refresh ran synchronously")
            return actual(root, **kwargs)

        with patch.object(library, "_audit_project_manifest_refresh", side_effect=blocked), patch.object(
            library, "_load_project_catalog", side_effect=lambda _root, state, **_kw: deepcopy(state)
        ):
            try:
                node._schedule_project_manifest_refresh(live["state"], self.root.parent.as_posix(), [])
                self.assertTrue(started.wait(1))
                thread = node._hmb_scan_thread
                node._hmb_scan_generation += 1
            finally:
                release.set()
            thread.join(3)
            self.assertFalse(thread.is_alive())
            node._consume_pending_catalog_scan_result()
        self.assertIsNone(node._hmb_refresh_authority)
        self.assertEqual(live["state"]["asset_refresh_review"], {})

    def test_refresh_empty_or_wrong_loaded_project_retains_catalog_and_reports_error(self):
        for wrong_root, wrong_uid in (("", ""), ("C:/OtherProject", "other-uid")):
            with self.subTest(project_root=wrong_root):
                before = self.state()
                node, live, _ = fake_node(before)
                loaded = {**before, "project_root": wrong_root, "project_uid": wrong_uid, "assets": []}
                with patch.object(library, "_load_project_catalog", return_value=loaded), patch.object(
                    library, "_diagnostic_exception"
                ):
                    node._schedule_project_manifest_refresh(before, self.root.parent.as_posix(), [])
                    completed = finish_worker(node, live)
                self.assertEqual(completed["project_root"], before["project_root"])
                self.assertEqual(completed["assets"], before["assets"])
                self.assertEqual(completed["shot_routing"], before["shot_routing"])
                self.assertEqual(completed["asset_refresh_review"]["status"], "error")
                self.assertIn("previous catalog was retained", completed["error"])
                self.assertIsNone(node._hmb_refresh_authority)

    def test_cleanup_commit_then_empty_catalog_keeps_cleaned_count_and_shots(self):
        node, live, _ = self.refresh_node()
        before = deepcopy(live["state"])
        request = {"request_id": before["asset_refresh_review"]["request_id"]}
        with patch.object(library, "_load_project_catalog", return_value=library._default_state()), patch.object(
            library, "_diagnostic_exception"
        ):
            node._schedule_project_manifest_cleanup(before, request)
            completed = finish_worker(node, live)
        self.assertEqual(json.loads(self.manifest.read_bytes())["assets"], [self.keep])
        self.assertEqual(completed["asset_refresh_review"]["status"], "cleaned")
        self.assertEqual(completed["asset_refresh_review"]["cleaned_count"], 1)
        self.assertIn("project became unavailable", completed["error"])
        self.assertEqual(completed["project_root"], before["project_root"])
        self.assertEqual(completed["assets"], before["assets"])
        self.assertEqual(completed["shot_routing"], before["shot_routing"])

    def test_postcommit_audit_error_keeps_cleaned_result_and_usable_catalog(self):
        node, live, _ = self.refresh_node()
        before = deepcopy(live["state"])
        request = {"request_id": before["asset_refresh_review"]["request_id"]}
        actual_audit = library._audit_project_manifest_refresh
        audit_calls = 0

        def audit_then_lose_share(root):
            nonlocal audit_calls
            audit_calls += 1
            if audit_calls == 1:
                return actual_audit(root)
            return {"safe_to_clean": False, "error": "post-commit share unavailable"}

        with patch.object(library, "_audit_project_manifest_refresh", side_effect=audit_then_lose_share), patch.object(
            library, "_load_project_catalog", side_effect=AssertionError("unsafe post-commit catalog load")
        ):
            node._schedule_project_manifest_cleanup(before, request)
            completed = finish_worker(node, live)
        self.assertEqual(audit_calls, 2)
        self.assertEqual(json.loads(self.manifest.read_bytes())["assets"], [self.keep])
        review = completed["asset_refresh_review"]
        self.assertEqual(review["status"], "cleaned")
        self.assertEqual(review["cleaned_count"], 1)
        self.assertFalse(review["safe_to_clean"])
        self.assertIn("post-commit share unavailable", review["error"])
        self.assertIn("post-commit share unavailable", completed["error"])
        self.assertTrue(Path(review["backup_path"]).is_file())
        self.assertEqual(completed["project_root"], before["project_root"])
        self.assertEqual(completed["assets"], before["assets"])
        self.assertEqual(completed["shot_routing"], before["shot_routing"])

    def test_deserialize_and_catalog_retry_clear_private_and_public_confirmation(self):
        for lifecycle in ("deserialize", "catalog-retry"):
            with self.subTest(lifecycle=lifecycle):
                node, live, _ = self.refresh_node()
                live["state"]["asset_cleanup_request"] = {"request_id": node._hmb_refresh_authority["request_id"]}
                scheduled = []

                def capture(_key, candidate, _scan, **_kwargs):
                    scheduled.append(deepcopy(candidate))
                    return candidate

                node._schedule_catalog_scan = capture
                if lifecycle == "catalog-retry":
                    node._retry_catalog_scan()
                else:
                    node._ensure_parameters = lambda: None
                    node.set_parameter_value = lambda *_args, **_kwargs: None
                    node._schedule_post_hydration_shot_reconcile = lambda: None
                    # The Desktop SDK exposes parameters as a read-only property.
                    with patch.object(type(node), "parameters", {}, create=True), \
                         patch.object(library.DataNode, "after_deserialize", create=True), patch.object(
                        library, "_set_parameter_value"
                    ), patch.object(library, "_read_catalog_index", return_value=None):
                        node.after_deserialize()
                self.assertIsNone(node._hmb_refresh_authority)
                self.assertEqual(len(scheduled), 1)
                self.assertEqual(scheduled[0]["asset_refresh_review"], {})
                self.assertEqual(scheduled[0]["asset_cleanup_request"], {})

    def test_cleanup_worker_coalesces_duplicate_and_retains_new_shot_and_filter(self):
        node, live, _ = self.refresh_node()
        request = {"request_id": live["state"]["asset_refresh_review"]["request_id"]}
        started, release = threading.Event(), threading.Event()
        actual = library._clean_project_manifest_refresh
        calls = []

        def blocked(review, current):
            calls.append(review["request_id"])
            started.set()
            if not release.wait(3):
                raise RuntimeError("cleanup ran synchronously")
            return actual(review, current)

        with patch.object(library, "_clean_project_manifest_refresh", side_effect=blocked), patch.object(
            library, "_load_project_catalog", side_effect=lambda _root, state, **_kw: deepcopy(state)
        ):
            try:
                before = time.monotonic()
                node._schedule_project_manifest_cleanup(live["state"], request)
                self.assertLess(time.monotonic() - before, 0.5)
                self.assertTrue(started.wait(1))
                generation = node._hmb_scan_generation
                node._schedule_project_manifest_cleanup(live["state"], request)
                self.assertEqual(node._hmb_scan_generation, generation)
                changed = deepcopy(live["state"])
                changed["search"] = "edited during cleanup"
                changed["shot_routing"]["shots"].append({
                    "shot_uuid": str(uuid.uuid4()), "name": "Cleanup Running Shot",
                    "name_is_custom": True, "selected_source_uids": [], "revision": 1,
                })
                live["state"] = library._normalize_state(changed)
                expected_shots = deepcopy(live["state"]["shot_routing"])
            finally:
                release.set()
            completed = finish_worker(node, live)
        self.assertEqual(calls, [request["request_id"]])
        self.assertEqual(completed["search"], "edited during cleanup")
        self.assertEqual(completed["shot_routing"], expected_shots)
        self.assertEqual(completed["asset_refresh_review"]["status"], "cleaned")

    def test_real_token_is_single_use_and_replay_cannot_write(self):
        node, live, _ = self.refresh_node()
        request = {"request_id": live["state"]["asset_refresh_review"]["request_id"]}
        with patch.object(library, "_load_project_catalog", side_effect=lambda _root, state, **_kw: deepcopy(state)):
            pending = node._schedule_project_manifest_cleanup(live["state"], request)
            self.assertTrue(pending["scan_busy"])
            self.assertIsNone(node._hmb_refresh_authority)
            completed = finish_worker(node, live)
        self.assertEqual(completed["asset_refresh_review"]["status"], "cleaned")
        self.assertEqual(completed["asset_refresh_review"]["cleaned_count"], 1)
        before_replay = self.snapshot()
        replay = node._schedule_project_manifest_cleanup(completed, request)
        self.assertEqual(replay["asset_refresh_review"]["status"], "error")
        self.assertEqual(self.snapshot(), before_replay)

    def test_wrong_token_project_root_and_uid_are_rejected(self):
        for field, value in (("request_id", "wrong-token"), ("project_root", "C:/other-project"), ("project_uid", "different-uid")):
            with self.subTest(field=field):
                node, live, _ = self.refresh_node()
                state = deepcopy(live["state"])
                request = {"request_id": state["asset_refresh_review"]["request_id"]}
                if field == "request_id":
                    request[field] = value
                else:
                    state[field] = value
                with patch.object(library, "_clean_project_manifest_refresh", side_effect=AssertionError("invalid cleanup executed")):
                    rejected = node._schedule_project_manifest_cleanup(state, request)
                self.assertEqual(rejected["asset_refresh_review"]["status"], "error")

    def test_reset_replacement_cannot_reuse_previous_nodes_displayed_review(self):
        _old_node, live, _ = self.refresh_node()
        retained = deepcopy(live["state"])
        replacement, _replacement_live, _ = fake_node(retained)
        with patch.object(library, "_clean_project_manifest_refresh", side_effect=AssertionError("reset replay executed")):
            rejected = replacement._schedule_project_manifest_cleanup(retained, {"request_id": retained["asset_refresh_review"]["request_id"]})
        self.assertEqual(rejected["asset_refresh_review"]["status"], "error")

    def test_inflight_cleanup_rechecks_deletion_generation_and_project(self):
        for invalidation in ("deleted", "generation", "project"):
            with self.subTest(invalidation=invalidation):
                node, live, _ = self.refresh_node()
                request = {"request_id": live["state"]["asset_refresh_review"]["request_id"]}
                committed = self.manifest.read_bytes()
                started, release = threading.Event(), threading.Event()
                actual = library._clean_project_manifest_refresh
                errors = []

                def blocked_cleanup(review, current):
                    started.set()
                    if not release.wait(3):
                        raise RuntimeError("cleanup ran synchronously")
                    try:
                        return actual(review, current)
                    except ValueError as exc:
                        errors.append(str(exc))
                        raise

                with patch.object(library, "_clean_project_manifest_refresh", side_effect=blocked_cleanup), patch.object(
                    library, "_diagnostic_exception"
                ):
                    try:
                        node._schedule_project_manifest_cleanup(live["state"], request)
                        self.assertTrue(started.wait(1))
                        thread = node._hmb_scan_thread
                        if invalidation == "deleted":
                            node._hmb_node_deleted = True
                        elif invalidation == "generation":
                            node._hmb_scan_generation += 1
                        else:
                            live["state"]["project_uid"] = "project-switched-during-cleanup"
                    finally:
                        release.set()
                    thread.join(3)
                    self.assertFalse(thread.is_alive())
                    node._consume_pending_catalog_scan_result()
                self.assertTrue(errors and "expired" in errors[0], errors)
                self.assertEqual(self.manifest.read_bytes(), committed)


if __name__ == "__main__":
    unittest.main(verbosity=2)
