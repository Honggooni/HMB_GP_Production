"""Workstation snapshot migration and offline paths. All catalog writes use a fixture."""
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import HMBImageAssetLibrary as image


class WorkspaceIndex(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        base = Path(scratch.name)
        workspace = base / "Workstation"
        self.catalog = base / "Projects"
        self.project = self.catalog / "Show" / "Ai_Ct_image"
        self.project.mkdir(parents=True)
        (self.project / "item.png").write_bytes(b"")
        self.index_root = workspace / ".json" / "hmb_image_catalogs"
        self.legacy = base / "old-cache"
        env = patch.dict(os.environ, {"GTN_CONFIG_WORKSPACE_DIRECTORY": str(workspace)})
        env.start()
        self.addCleanup(env.stop)
        for key, value in (("_ASSET_CATALOG_INDEX_ROOT", self.index_root), ("_LEGACY_CATALOG_INDEX_ROOT", self.legacy)):
            setting = patch.object(image, key, value)
            setting.start()
            self.addCleanup(setting.stop)
        catalog = image._discover_shared_image_projects(self.catalog)
        self.catalog = Path(catalog["catalog_root"])
        self.project = Path(catalog["projects"][0]["path"])
        state = image._merge_scan_with_state(image._scan_project_assets(self.project), image._default_state())
        state.update(catalog_root=catalog["catalog_root"], projects=catalog["projects"])
        self.state = image._normalize_state(state)

    def test_workspace_and_offline_lookup_without_saved_identity(self):
        self.assertEqual(image._configured_catalog_index_root(), self.index_root)
        image._write_catalog_index(self.state)
        source = deepcopy(self.state)
        source["project_cache_uid"] = ""
        source["assets"] = []
        original_stat = Path.stat

        def reject_share_access(path, *args, **kwargs):
            if path.is_relative_to(self.catalog):
                self.fail(f"Offline snapshot accessed the share: {path}")
            return original_stat(path, *args, **kwargs)

        with patch.object(Path, "stat", reject_share_access), patch.object(image, "_read_asset_manifest", side_effect=AssertionError):
            restored = image._read_local_catalog_snapshot(self.project, source)
            self.assertIsNotNone(restored)
            self.assertEqual([a["path"] for a in restored["assets"]], [a["path"] for a in self.state["assets"]])
            self.assertEqual(restored["shot_routing"], source["shot_routing"])
            self.assertEqual(image._read_local_project_list(self.catalog), self.state["projects"])
            other_root = self.catalog.parent / "Other" / "Show" / "Ai_Ct_image"
            self.assertIsNone(image._read_local_catalog_snapshot(other_root, source))
            wrong_id = dict(source, project_cache_uid="hmbpc1:" + "b" * 32)
            self.assertIsNone(image._read_local_catalog_snapshot(self.project, wrong_id))

    @unittest.skipUnless(os.name == "nt", "Windows DOS path spelling")
    def test_short_catalog_path_reopens_offline_after_verified_discovery(self):
        # A new node can receive a configured 8.3 path even though discovery
        # published the long path in the saved project list.
        import ctypes
        expanded = self.catalog.parent / "Long project directory name" / "Projects"
        project = expanded / "Example" / "Ai_Ct_image"
        project.mkdir(parents=True)
        (project / "one.png").write_bytes(b"")
        short = ctypes.create_unicode_buffer(32768)
        size = ctypes.windll.kernel32.GetShortPathNameW(str(expanded), short, len(short))
        if not size or size >= len(short) or not image._windows_short_catalog_path(Path(short.value)):
            self.skipTest("Volume has no 8.3 aliases")
        requested = Path(short.value)
        catalog = image._discover_shared_image_projects(requested)
        state = image._read_selected_image_catalog(catalog, catalog["projects"][0], image._default_state())
        self.assertEqual(Path(state["catalog_root"]), expanded)
        original_stat = Path.stat
        def offline(path, *args, **kwargs):
            if path.is_relative_to(requested) or path.is_relative_to(expanded):
                self.fail(f"Offline lookup tried the shared drive: {path}")
            return original_stat(path, *args, **kwargs)
        with patch.object(image, "_discover_shared_image_projects", side_effect=OSError("offline")), patch.object(Path, "stat", offline):
            reopened = image._load_project_catalog(requested, state)
            self.assertEqual(reopened["assets"], state["assets"])
            self.assertEqual(reopened["shot_routing"], state["shot_routing"])
            self.assertEqual(image._read_local_project_list(requested), state["projects"])
            # An incorrect or corrupted lookup must not leave its drive/path boundary.
            alias_file = image._catalog_lookup_path("spelling", requested)
            alias_file.write_text(json.dumps("Z:/another/catalog"), encoding="utf-8")
            self.assertEqual(image._read_local_project_list(requested), [])

    def test_verified_legacy_snapshot_migrates_and_corruption_stays_local(self):
        with patch.object(image, "_ASSET_CATALOG_INDEX_ROOT", self.legacy):
            image._write_catalog_index(self.state)
        old_file = self.legacy / image._catalog_index_path(self.project).name
        old_contents = old_file.read_bytes()
        restored = image._read_catalog_index(self.project, self.state)
        self.assertIsNotNone(restored)
        self.assertEqual(old_contents, old_file.read_bytes())
        new_file = image._catalog_index_path(self.project)
        self.assertTrue(new_file.is_file())
        self.assertEqual(image._read_local_project_list(self.catalog), self.state["projects"])
        bad = json.loads(new_file.read_text(encoding="utf-8"))
        bad["assets"][0]["relative_path"] = "../outside.png"
        new_file.write_text(json.dumps(bad), encoding="utf-8")
        self.assertIsNone(image._read_local_catalog_snapshot(self.project, self.state))

    def test_images_without_an_exact_import_binding_require_registration(self):
        source = self.project / "item.png"
        with patch.object(image, "PRODUCTION_PROJECTS_ROOT", self.catalog.as_posix()):
            with self.assertRaisesRegex(ValueError, "소스 누락"):
                image.require_registered_shared_image(source)
            image._write_asset_manifest_record(self.project, {
                "path": "item.png", "asset_id": "Item", "image_name": "Item",
                "image_main_type": "Character", "image_sub_type": "Full Appearance",
            })
            self.assertEqual(image.require_registered_shared_image(source), source.resolve())

    @unittest.skipUnless(os.name == "nt", "Windows drive and saved UNC aliases")
    def test_saved_registry_aliases_only_probe_p_drive(self):
        project = Path("P:/projects/superwings12/Ai_Ct_image")
        mapped = project / "item.png"
        aliases = (str(mapped), "//192.168.200.19/v/projects/superwings12/Ai_Ct_image/item.png",
                   "//fin-rcomp1/Composite_Team/projects_AI/superwings12/Ai_Ct_image/item.png")
        available = True

        def resolve(path, *, strict=False):
            self.assertEqual(path.drive, "P:", f"Registry probed a retired or unrelated address: {path}")
            if not available:
                raise FileNotFoundError(path)
            return path

        with (patch.object(Path, "resolve", resolve),
              patch.object(Path, "is_file", lambda path: path == mapped),
              patch.object(image, "_is_reparse_point", return_value=False),
              patch.object(image, "_shared_registration_contains", side_effect=lambda root, file: (
                  root == project and file.as_posix() == "item.png")) as registered):
            for source in aliases:
                self.assertEqual(image.require_registered_shared_image(source), mapped)
                self.assertEqual(image.require_registered_render_image(source, project_id="superwings12"), mapped)
            self.assertEqual(registered.call_count, 2 * len(aliases))
            available = False
            for source in aliases:
                with self.assertRaisesRegex(ValueError, "소스 누락"):
                    image.require_registered_shared_image(source)
            self.assertEqual(registered.call_count, 2 * len(aliases))

    @unittest.skipUnless(os.name == "nt", "Windows linked image folders on a mapped drive")
    def test_render_checks_verified_link_manifest_across_drive_and_unc(self):
        import _hmb_image_asset_sites as sites

        drive = Path("P:/")
        storage = Path("//fixture-media/assets/P")
        other_storage = Path("//fixture-other/assets/P")
        mapped_to = storage
        show = Path("projects/superwings12")
        project = drive / show / "Ai_Ct_image"
        regional = show / "Ai_Ct_image_Gwangju"
        site = storage / regional
        original = Path("CH/e203/Anna_01.png")
        unregistered = Path("CH/e204/Anna_01.png")
        redirected = Path("CH/moved/Anna_01.png")
        files = {site / original, site / unregistered, other_storage / regional / original}

        def mapped(path):
            return mapped_to / path.relative_to(drive) if path.is_relative_to(drive) else path

        def resolve(path, *, strict=False):
            physical = mapped(path)
            if physical == site / redirected:
                # A redirected ancestor swaps the relative path within the same site.
                return site / original
            return physical

        # Both servers expose the same manifest entry, so accepting the wrong
        # site cannot accidentally pass a negative case due to an empty registry.
        manifest = {original.as_posix().casefold(): {"asset_id": "Anna_01"}}
        settings = {"links": [{"id": sites._folder_identity(site), "root": str(drive / regional)}]}
        def validate(source):
            return image.require_registered_render_image(source, project_id="superwings12", project_roots=(project,))

        with (patch.object(Path, "resolve", resolve),
              patch.object(Path, "is_file", lambda path: mapped(path) in files),
              patch.object(image, "_is_reparse_point", return_value=False),
              patch.object(sites, "_check_directory_route"),
              patch.object(image, "_mapped_path", mapped), patch.object(sites, "_mapped_path", mapped),
              patch.object(image, "get_site_settings", return_value=settings),
              patch.object(image, "_read_asset_manifest", side_effect=lambda root: (
                  manifest if mapped(root) in {site, other_storage / regional} else {}))):
            for configured in (drive / regional, site):
                settings["links"][0]["root"] = str(configured)
                for source in (drive / regional / original, site / original):
                    with self.subTest(configured=configured, source=source):
                        self.assertEqual(mapped(validate(source)), site / original)
                for source in (site / unregistered, drive / regional / unregistered, site / redirected,
                               drive / regional / redirected, other_storage / regional / original):
                    with self.subTest(configured=configured, rejected=source):
                        with self.assertRaisesRegex(ValueError, "소스 누락"):
                            validate(source)

            settings["links"][0]["root"] = str(drive / regional)
            mapped_to = other_storage
            for source in (drive / regional / original, other_storage / regional / original):
                with self.subTest(remapped=source):
                    with self.assertRaisesRegex(ValueError, "소스 누락"):
                        validate(source)

    def test_selected_import_matches_exact_final_slot_and_original(self):
        from HMBSeedanceGeneration import HMBSeedanceGeneration

        node = HMBSeedanceGeneration.__new__(HMBSeedanceGeneration)
        imported = self.catalog.parent / "imported.png"
        imported.write_bytes((self.project / "item.png").read_bytes())
        source = imported.as_uri()
        row = {"source_uid": "test-import", "source": source, "provider_reference": "@image1",
               "metadata": {"source_kind": "user", "binding_mode": "external_image", "source_uid": "test-import"}}
        params = {"project_id": "superwings12", "reference_images": [source], "_hmb_shot_image_sources": [row]}
        self.assertEqual(node._registered_image_inputs(params)["reference_images"], [str(imported)])
        for other in (dict(row, provider_reference="@image2"), dict(row, source=str(imported)),
                      dict(row, metadata=dict(row["metadata"], source_uid="other"))):
            with self.subTest(row=other), self.assertRaisesRegex(ValueError, "소스 누락"):
                node._registered_image_inputs(dict(params, _hmb_shot_image_sources=[other]))
        imported.unlink()
        with self.assertRaisesRegex(ValueError, "IMAGE_IMPORT_IN"):
            node._registered_image_inputs(params)

    def _teammate_saved_shot(self):
        manifest = self.project / ".json" / image.MANIFEST_NAMES[0]
        manifest.parent.mkdir(exist_ok=True)
        payload = {
            "schema": image.ASSET_MANIFEST_SCHEMA,
            "version": image.ASSET_MANIFEST_VERSION,
            "project_cache_uid": self.state["project_cache_uid"],
            "assets": [],
        }
        manifest.write_text(json.dumps(payload), encoding="utf-8")
        catalog = {"catalog_root": str(self.catalog), "projects": self.state["projects"]}
        project = catalog["projects"][0]
        cold = image._read_selected_image_catalog(catalog, project, image._default_state())
        self.assertFalse(cold["assets"][0]["registered"])
        image._write_catalog_index(cold)

        # Another workstation introduces a new file and registers both that file
        # and one already known to this reader as unregistered.
        relative_paths = ("new.png", "item.png", "history.png")
        for relative in relative_paths:
            (self.project / relative).write_bytes(b"catalog fixture file")
            name = Path(relative).stem
            payload["assets"].append({"path": relative, "asset_id": name, "image_name": name})
        manifest.write_text(json.dumps(payload), encoding="utf-8")
        saved = image._merge_scan_with_state(image._scan_project_assets(self.project), self.state)
        indexed = {row["relative_path"]: row for row in saved["assets"]}
        selected = [indexed[relative] for relative in relative_paths[:2]]
        for rank, row in enumerate(selected, 1):
            row.update(selected=True, selection_order=rank)
            self.assertTrue(row["registered"])
        history = {"uid": indexed["history.png"]["source_uid"], "label": "Previously removed",
                   "path": indexed["history.png"]["path"]}
        shot = saved["shot_routing"]["shots"][0]
        shot.update(selected_source_uids=[row["source_uid"] for row in selected],
                    image_link_notices=[history])
        self.assertEqual(cold["project_cache_uid"], saved["project_cache_uid"])
        return catalog, project, image._normalize_state(saved)

    def test_teammate_reopen_rechecks_stale_catalog_before_retiring_links(self):
        catalog, project, saved = self._teammate_saved_shot()
        original = deepcopy(saved["shot_routing"]["shots"][0])
        reopened = image._read_selected_image_catalog(catalog, project, saved, reuse_saved=True)
        self.assertEqual(reopened["shot_routing"]["shots"][0], original)
        selected = {row["source_uid"]: row for row in reopened["assets"] if row["selected"]}
        self.assertEqual(set(selected), set(original["selected_source_uids"]))
        self.assertEqual([selected[uid]["relative_path"] for uid in original["selected_source_uids"]],
                         ["new.png", "item.png"])
        self.assertTrue(all(row["registered"] for row in selected.values()))

    def test_teammate_share_failure_does_not_retire_saved_links(self):
        catalog, project, saved = self._teammate_saved_shot()
        original = deepcopy(saved["shot_routing"]["shots"][0])
        with patch.object(image, "_read_asset_manifest", side_effect=OSError("share unavailable")):
            try:
                reopened = image._read_selected_image_catalog(catalog, project, saved, reuse_saved=True)
            except image._ImageAssetSelectionPreparing:
                reopened = saved
        self.assertEqual(reopened["shot_routing"]["shots"][0], original)
        self.assertEqual(saved["shot_routing"]["shots"][0], original)

    def test_offline_disk_cache_does_not_retire_teammate_links(self):
        _, _, saved = self._teammate_saved_shot()
        original = deepcopy(saved["shot_routing"]["shots"][0])
        with patch.object(image, "_discover_shared_image_projects", side_effect=OSError("share unavailable")):
            reopened = image._load_project_catalog(self.catalog, saved)
        self.assertEqual(reopened["shot_routing"]["shots"][0], original)

    def test_authoritative_refresh_keeps_actual_deletion_as_history(self):
        catalog, project, saved = self._teammate_saved_shot()
        original = saved["shot_routing"]["shots"][0]
        removed, remaining = original["selected_source_uids"]
        (self.project / "new.png").unlink()
        refreshed = image._read_selected_image_catalog(catalog, project, saved, use_shared_cache=False)
        shot = refreshed["shot_routing"]["shots"][0]
        self.assertEqual(shot["selected_source_uids"], [remaining])
        self.assertEqual(shot["image_link_notices"][:-1], original["image_link_notices"])
        self.assertEqual(shot["image_link_notices"][-1]["uid"], removed)


class GeneratorProjectOriginals(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        self.catalog = self.root / "projects"
        show = self.catalog / "superwings12"
        self.hq = show / "Ai_Ct_image"
        self.gwangju = show / "Ai_Ct_image_Gwangju"
        self.partner = show / "Approved vendor originals"
        self.hq.mkdir(parents=True)
        self.gwangju.mkdir()
        self.partner.mkdir()
        workspace = self.root / "workspace"
        self.enterContext(patch.dict(os.environ, GTN_CONFIG_WORKSPACE_DIRECTORY=str(workspace)))
        self.enterContext(image.image_execution_workspace())
        self.enterContext(patch.object(image, "_ASSET_CATALOG_INDEX_ROOT", workspace / "catalog-index"))

    @staticmethod
    def _original(root, *, registered=True, color="red"):
        from PIL import Image

        folder = root / "BG"
        folder.mkdir(exist_ok=True)
        source = folder / "ReedBed_07.png"
        with Image.new("RGB", (640, 480), color) as frame:
            frame.save(source)
        if registered:
            image._write_asset_manifest_record(root, {
                "path": source.relative_to(root).as_posix(), "asset_id": source.stem,
                "image_name": source.stem, "image_main_type": "Environment / Background",
                "image_sub_type": "Main Background",
            })
        return source

    def _offline_hq(self):
        original_stat = Path.stat

        def stat_without_hq(path, *args, **kwargs):
            if path.is_relative_to(self.hq):
                self.fail(f"Vendor rendering inspected the offline HQ folder: {path}")
            return original_stat(path, *args, **kwargs)

        return patch.object(Path, "stat", stat_without_hq)

    def _generator_selection(self, root):
        import HMBSeedanceGeneration as generator
        from griptape_nodes.node_library.library_registry import LibraryRegistry

        owner = image.HMBImageAssetLibrary.__new__(image.HMBImageAssetLibrary)
        owner.name = "Fixture ImageAsset"
        owner.metadata = {"library": "HMB_GP_Production", "node_type": "HMBImageAssetLibrary"}
        catalog = image._discover_project_catalog(root)
        project = catalog["projects"][0]
        self.assertEqual(Path(project["path"]), root)
        owner._current_state = lambda: {"project_id": project["project_id"], "project_root": project["path"],
                                        "project_uid": project["project_uid"], "projects": [project],
                                        "catalog_root": catalog["catalog_root"]}
        node = generator.HMBSeedanceGeneration.__new__(generator.HMBSeedanceGeneration)
        node.name = "Fixture Generator"
        node.metadata = {}
        node._draft_only_mode = lambda: False
        node._project_incoming_connections = lambda _: [SimpleNamespace(
            source_node_name=owner.name, source_parameter_name="SHOT_ASSET_OUT",
            target_parameter_name=generator.SHOT_ASSET_INPUT_PARAMETER)]
        nodes = {node.name: node, owner.name: owner}
        manager = SimpleNamespace(get_node_by_name=nodes.get,
                                  get_node_parent_flow_by_name=lambda name: "fixture" if name in nodes else None)
        library = SimpleNamespace(get_node_class=lambda name: image.HMBImageAssetLibrary)
        with patch.object(generator.GriptapeNodes, "NodeManager", return_value=manager), \
             patch.object(LibraryRegistry, "get_library", return_value=library):
            selection = node._capture_imageasset_project_selection()
        self.assertEqual(selection["project"]["project_id"], "superwings12")
        return node, selection

    def _assert_bucket_bytes(self, node, selection, source):
        import HMBSeedanceGeneration as generator
        import _hmb_managed_tos as managed

        def mock_stage(bridge, *, host, expected_auth_digest, entries, check_live):
            self.assertEqual(host, "storage.example")
            self.assertEqual(entries, [("image_urls", "image/png", source.read_bytes())])
            return ["https://storage.example/signed-fixture"]

        params = {"project_id": selection["project"]["project_id"],
                  "_hmb_imageasset_project_selection": selection, "reference_images": [str(source)],
                  "local_video_upload_service": generator.LOCAL_VIDEO_UPLOAD_TOS,
                  "_hmb_cloud_reference_proof_v1": True, "_hmb_managed_tos_upload": True,
                  "_hmb_tos_reference_host": "storage.example"}
        with patch.object(managed, "stage_references", side_effect=mock_stage) as staged, \
             patch.object(generator, "File", Path):
            params = node._registered_image_inputs(params)
            transferred = node._prepare_video_references_for_run(params, managed_tos=(object(), "fixture-digest"))
        staged.assert_called_once()
        self.assertEqual(transferred["reference_images"], ["https://storage.example/signed-fixture"])

    def test_gwangju_project_selects_original_and_stages_exact_bytes_with_hq_offline(self):
        source = self._original(self.gwangju)
        with self._offline_hq(), patch.object(image, "_discover_shared_image_projects", side_effect=AssertionError("HQ roster read")):
            node, selection = self._generator_selection(self.gwangju)
            self._assert_bucket_bytes(node, selection, source)

    def test_internal_ai_ct_image_uses_its_live_project_root(self):
        source = self._original(self.hq)
        with patch.object(image, "_discover_shared_image_projects", side_effect=AssertionError("global roster read")):
            node, selection = self._generator_selection(self.hq)
            self._assert_bucket_bytes(node, selection, source)

    def test_arbitrary_linked_folder_under_selected_project_works_with_hq_offline(self):
        from _hmb_image_asset_sites import add_site_folder

        source = self._original(self.partner)
        self._original(self.hq)
        _, site = add_site_folder(self.hq, str(self.partner), "image")
        catalog = image._discover_project_catalog(self.hq)
        state = image._read_selected_image_catalog(catalog, catalog["projects"][0], image._default_state(),
                                                   use_shared_cache=False)
        vendor = next(row for row in state["assets"] if row["relative_path"].startswith(f"site:{site}/"))
        state["assets"] = [dict(vendor, selected=True, selection_order=1)]
        state["shot_routing"]["shots"][0]["selected_source_uids"] = [vendor["source_uid"]]
        node, selection = self._generator_selection(self.hq)
        with self._offline_hq(), patch.object(image, "_discover_shared_image_projects", side_effect=AssertionError("HQ roster read")):
            self.assertIn(vendor["relative_path"].casefold(), image._read_selection_registrations(self.hq, [vendor]))
            with patch.object(image, "_session_catalog_key", side_effect=AssertionError("linked selection waited for the HQ catalog")):
                registrations = image._manifest_for_selection(self.hq, [vendor], wait_for_catalog=True)
            self.assertIn(vendor["relative_path"].casefold(), registrations)
            snapshot = image._build_shot_routing_snapshot(state, force=True)
            self.assertEqual(snapshot["media_by_source_uid"], {vendor["source_uid"]: str(source).replace("\\", "/")})
            self._assert_bucket_bytes(node, selection, source)

    def test_render_uses_selected_original_without_probing_128_other_site_folders(self):
        from _hmb_image_asset_sites import add_site_folder, save_site_settings

        peer_root = self.root / "vendor-peers"
        folders = [peer_root / f"peer-{index:03}" for index in range(128)]
        for folder in folders:
            folder.mkdir(parents=True)
        links = [{"id": folder.name, "label": folder.name, "root": str(folder)} for folder in folders]
        save_site_settings(self.hq, links, "hq", "0")
        profile, site_id = add_site_folder(self.hq, str(self.partner), "image")
        self.assertEqual(len(profile["links"]), 129)
        self.assertEqual(profile["selected_site_id"], site_id)
        source = self._original(self.partner, color="green")
        node, selection = self._generator_selection(self.hq)
        original_stat = Path.stat

        def stat_selected_site(path, *args, **kwargs):
            if path.is_relative_to(peer_root) or path.is_relative_to(self.hq):
                self.fail(f"Rendering probed an unselected site folder: {path}")
            return original_stat(path, *args, **kwargs)

        with patch.object(Path, "stat", stat_selected_site), \
             patch.object(image, "_site_root", wraps=image._site_root) as checked_site:
            self._assert_bucket_bytes(node, selection, source)
        checked_site.assert_called_once()
        self.assertEqual(checked_site.call_args.args[2], site_id)

    def test_unregistered_or_other_project_source_never_reaches_bucket(self):
        unregistered = self._original(self.gwangju, registered=False)
        different_root = self._original(self.partner, color="blue")
        node, selection = self._generator_selection(self.gwangju)
        params = {"project_id": "superwings12", "_hmb_imageasset_project_selection": selection,
                  "reference_images": []}
        with self._offline_hq(), patch.object(image, "_discover_shared_image_projects", side_effect=AssertionError("HQ roster read")):
            for candidate in (unregistered, different_root, "data:image/png;base64,AA==", "https://example.invalid/item.png"):
                with self.subTest(candidate=candidate), self.assertRaisesRegex(ValueError, "소스 누락"):
                    node._registered_image_inputs(dict(params, first_frame=str(candidate)))

    def test_manual_frames_use_explicit_project_registered_folder(self):
        from HMBSeedanceGeneration import HMBSeedanceGeneration

        source = self._original(self.gwangju)
        node = HMBSeedanceGeneration.__new__(HMBSeedanceGeneration)
        with self._offline_hq(), patch.object(image, "_discover_shared_image_projects", side_effect=AssertionError("HQ roster read")):
            validated = node._registered_image_inputs({"project_id": "superwings12", "reference_images": [],
                                                       "first_frame": str(source), "last_frame": str(source)})
        self.assertEqual(validated["first_frame"], str(source))
        self.assertEqual(validated["last_frame"], str(source))

    def test_manual_frames_use_saved_site_for_selected_project_without_a_project_ancestor(self):
        from _hmb_image_asset_sites import add_site_folder
        from HMBSeedanceGeneration import HMBSeedanceGeneration

        vendor = self.root / "Different mount" / "Client assets"
        vendor.mkdir(parents=True)
        source = self._original(vendor)
        add_site_folder(self.hq, str(vendor), "image")
        node = HMBSeedanceGeneration.__new__(HMBSeedanceGeneration)
        with self._offline_hq(), patch.object(image, "_discover_shared_image_projects", side_effect=AssertionError("HQ roster read")):
            validated = node._registered_image_inputs({"project_id": "superwings12", "reference_images": [],
                                                       "first_frame": str(source)})
            with self.assertRaisesRegex(ValueError, "소스 누락"):
                node._registered_image_inputs({"project_id": "katuri8", "reference_images": [],
                                               "first_frame": str(source)})
        self.assertEqual(validated["first_frame"], str(source))


if __name__ == "__main__":
    unittest.main(verbosity=2)
