"""Offline cut-editor commands through the retained SDK and real local FFmpeg."""
from __future__ import annotations

import copy
import json
import logging
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock
import uuid

ROOT = Path(os.environ.get("HMB_COLOR_LUT_TEST_ROOT", str(Path(__file__).resolve().parents[2])))
sys.path.insert(0, str(ROOT))
import HMBColorLUTLibrary as target
import _hmb_color_lut as lut
from _hmb_fixture_sdk import register_fixture_node
import _hmb_shot_routing as routing
from griptape_nodes.retained_mode.engine import engine_scope
from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest


class ColorLUTCutNode(unittest.TestCase):
    def test_saved_seedance26_gallery_filters_private_and_removed(self):
        import _hmb_review as review
        import _hmb_client_review_media as gallery
        from _hmb_generator_rows import HISTORY
        origin = {"channel_uuid": str(uuid.uuid4()), "shot_uuid": str(uuid.uuid4())}
        scope = gallery._gallery_scope(origin)
        history = {"scope": scope, "version": 1, "ids": [], "removed": []}
        for index, model in enumerate(("Seedance 2.6", "Seedance", "Seedance 2.6", "Seedance 2.6", "Seedance 2.6")):
            card = dict(model=model, generation_id=("job-mybox-" if index == 3 else "job-")+str(index),
                        scope=scope, private=index == 2, sha256="b"*64, path=str(self.directory/f"{index}.mov"))
            key = gallery._gallery_record_id(card)
            review._write(gallery._gallery_root() / (key + ".json"), card)
            history["ids"].append(key)
        history["removed"].append(history["ids"][-1])
        clips = list(target._saved_gallery_clips(origin, {HISTORY: history}))
        self.assertEqual([card["generation_id"] for card in clips], ["job-0", "job-1"])

    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="lut_cut_node_", dir=os.environ.get("HMB_RUN_TEMP"))
        self.addCleanup(work.cleanup)
        self.directory = Path(work.name).resolve()
        self.addCleanup(logging.shutdown)
        self.enterContext(mock.patch.dict(os.environ, {key: str(self.directory / key) for key in (
            "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "LOCALAPPDATA", "APPDATA",
            "GTN_CONFIG_WORKSPACE_DIRECTORY")}))
        network = self.enterContext(mock.patch.object(socket, "create_connection", side_effect=AssertionError("Offline")))
        self.addCleanup(network.assert_not_called)
        self.addCleanup(logging.disable, logging.root.manager.disable)
        logging.disable(logging.CRITICAL)
        self.engine = self.enterContext(engine_scope())
        self.engine.event_manager.initialize_queue()
        ensured = self.engine.handle_request(EnsureWorkflowAndFlowRequest(flow_name="ColorLUTCuts"))
        self.assertTrue(ensured.succeeded(), str(ensured.result_details))
        if hasattr(self.engine, "bind_workflow"):
            self.enterContext(self.engine.bind_workflow(self.engine.open_workflows.get(ensured.workflow_id)))
        self.flow = self.engine.flow_manager.get_flow_by_name(ensured.flow_name)
        for name in ("schedule_post_registration_reconcile", "schedule_post_hydration_reconcile",
                     "schedule_post_deletion_reconcile", "reconcile_shot_routing"):
            self.enterContext(mock.patch.object(routing, name))
        for name in ("_schedule_upload_probe", "_schedule_manual_projects", "_queue_usage_event"):
            self.enterContext(mock.patch.object(target.HMBColorLUTLibrary, name))
        for name in ("_usage_bridge", "_upload_bridge"):
            self.enterContext(mock.patch.object(target, name, return_value=None))
        self.upload = self.enterContext(mock.patch.object(target.HMBColorLUTLibrary, "_start_web_upload"))
        self.addCleanup(self.upload.assert_not_called)
        self.enterContext(mock.patch.object(target, "_workflow_data_directory", return_value=self.directory / "data"))
        self.enterContext(mock.patch.object(target, "_media_url", side_effect=lambda p: Path(p).as_uri()))
        self.node = self.register("Color LUT")
        self.first = self.video("한글 A", "96x64", 24)
        self.second = self.video("두 번째 B", "64x96", 30)

    def register(self, name):
        node = target.HMBColorLUTLibrary(name=name)
        register_fixture_node(self.engine, self.flow, node)
        self.enterContext(mock.patch.object(node, "publish_update_to_parameter"))
        self.addCleanup(self.close, node)
        return node

    def video(self, name, size, fps):
        path = self.directory / f"{name}.mp4"
        subprocess.run([lut._find_ffmpeg(), "-nostdin", "-v", "error", "-n", "-f", "lavfi",
                        "-i", f"testsrc2=s={size}:r={fps}:d=1", "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", str(path)], cwd=self.directory, timeout=30, check=True)
        return path

    def close(self, node):
        node.after_node_deleted()
        self.wait(node)

    def wait(self, node):
        for name in ("_worker", "_source_worker", "_cut_worker"):
            worker = getattr(node, name, None)
            if worker is not None:
                worker.join(45)
                self.assertFalse(worker.is_alive(), worker.name)

    def send(self, value, *, initial=False, parameter=target.UI):
        response = self.engine.handle_request(SetParameterValueRequest(
            node_name=self.node.name, parameter_name=parameter, value=copy.deepcopy(value),
            initial_setup=initial, broadcast_result=False))
        self.assertTrue(response.succeeded(), str(response.result_details))
        self.wait(self.node)

    @property
    def state(self):
        return self.node._hmb_color_lut_state

    def command(self, action, **kwargs):
        state = copy.deepcopy(self.state)
        state["revision"] += 1
        state.pop("shot_states", None)
        request = dict(id=uuid.uuid4().hex, action=action, state=state, **kwargs)
        self.send(json.dumps(request), parameter=target.COMMAND)

    def browse(self, *paths):
        with mock.patch.object(target, "_browse_gallery", return_value=list(map(str, paths))) as picker:
            self.command("browse_video", gallery=True)
            picker.assert_called_once()
        self.assertEqual(self.state["status"]["phase"], "idle", self.state["status"])

    def edit(self, timeline):
        ui = copy.deepcopy(self.state)
        ui.pop("shot_states", None)
        ui.update(revision=ui["revision"] + 1, timeline=timeline,
                  output=dict(codec="ffv1", path="", manual_output_enabled=False))
        self.send(ui)
        self.assertEqual(self.state["status"]["phase"], "idle", self.state["status"])

    def restore(self):
        saved = json.loads(json.dumps(self.node.get_parameter_value(target.UI)))
        saved["__hmb_color_lut_command__"] = {"id": "stale", "action": "browse_video", "gallery": True}
        for asset in saved["gallery"]:
            asset["url"] = "invalid:expired-preview"
        self.node = self.register("Restored Color LUT")
        with mock.patch.object(target, "_browse_gallery") as picker:
            self.send(saved, initial=True)
            picker.assert_not_called()
            self.assertFalse(any(row.get("url") for row in self.state["gallery"]))
            self.node._hmb_post_hydration_state_restore()
            self.wait(self.node)
        self.assertEqual(self.state["status"]["phase"], "complete", self.state["status"])
        self.assertEqual(self.state["timeline"], saved["timeline"])
        self.assertEqual(self.state["result"]["path"], saved["result"]["path"])
        self.assertEqual([row.get("url") for row in self.state["gallery"]],
                         [Path(row["path"]).as_uri() for row in saved["gallery"]])
        self.node._export_upload_proof(self.state)

    def test_gallery_primary_probe_finishes_before_next_file(self):
        # Force a slow second source. Finishing primary hydration must not
        # invalidate the in-flight file picker batch.
        probe = target.probe_source
        def slow_second(path):
            if Path(path) == self.second and self.node._source_worker:
                self.node._source_worker.join(10)
            return probe(path)
        with mock.patch.object(target, "probe_source", side_effect=slow_second):
            self.browse(self.first, self.second, self.first)
        self.assertEqual([r["path"] for r in self.state["gallery"]], [str(self.first), str(self.second)])
        self.assertEqual(self.state["timeline"][0]["e"], 24)

    @property
    def projected_gallery(self):
        return self.node.get_parameter_value(target.UI).get("gallery", [])

    def reopen_gallery(self):
        saved = json.loads(json.dumps(self.node.get_parameter_value(target.UI)))
        self.close(self.node)
        self.node = self.register("Reopened LUT " + uuid.uuid4().hex[:8])
        self.send(saved, initial=True)
        self.node._hmb_post_hydration_state_restore()
        self.wait(self.node)

    def remove_embedded(self, source_id, **changes):
        authored = copy.deepcopy(self.state)
        authored.pop("shot_states")
        authored["revision"] += 1
        authored.update(changes)
        command = dict(id=uuid.uuid4().hex, action="remove_cut_source", source_id=source_id, state=authored)
        self.send(dict(authored, __hmb_color_lut_command__=command))

    def test_remove_cut_source_only_promotes_survivor_without_reseeding_edits(self):
        third = self.directory / "third.mp4"
        third.write_bytes(self.first.read_bytes())
        originals = {path: path.read_bytes() for path in (self.first, self.second, third)}
        self.browse(*originals)
        first, second, last = [row["id"] for row in self.projected_gallery]
        seed = copy.deepcopy(self.state["timeline"][0])
        self.assertEqual(seed["id"], first)
        self.remove_embedded(first, timeline=[])  # A stale widget must not clear the active cut.
        self.assertEqual(self.state["timeline"], [seed])
        self.assertEqual([r["id"] for r in self.projected_gallery], [first, second, last])

        self.edit([{**seed, "id": second, "b": 3, "e": 17, "mute": True}])
        edited = copy.deepcopy(self.state["timeline"])
        self.assertIs(self.projected_gallery[0].get("removable"), True)
        self.command("remove_cut_source", source_id=first)
        self.assertEqual(self.state["cut_primary"], second)
        self.assertEqual(self.state["source"]["path"], str(self.second))
        self.assertEqual(self.state["timeline"], edited)
        self.command("refresh_cut_gallery")
        self.reopen_gallery()
        self.assertEqual([r["id"] for r in self.projected_gallery], [second, last])
        self.assertEqual(self.state["timeline"], edited)
        self.assertEqual(self.state["source"]["path"], str(self.second))
        self.edit([])
        self.command("remove_cut_source", source_id=second)
        self.assertEqual(self.state["cut_primary"], last)
        self.assertEqual(self.state["timeline"], [], "an explicitly cleared timeline must stay empty")
        self.command("remove_cut_source", source_id=last)
        for reopened in (False, True):
            if reopened:
                self.reopen_gallery()
            self.assertFalse(self.projected_gallery)
            self.assertFalse(self.state.get("cut_primary"))
            self.assertFalse(self.state.get("source", {}).get("path"))
            self.assertFalse(self.state.get("timeline"))
        for path, data in originals.items():
            self.assertEqual(path.read_bytes(), data)

    def test_binding_can_remove_import_before_first_generator_result(self):
        shot = dict(channel_uuid="channel", shot_uuid="shot", number=1, name="Shot 1")
        self.send(dict(shot=shot, revision=self.state["revision"] + 1))
        self.browse(self.second)
        saved = copy.deepcopy(self.node.get_parameter_value(target.UI))
        saved["gallery"][0]["removable"] = False
        self.close(self.node)
        self.node = self.register("Reopened pending LUT")
        self.send(saved, initial=True)
        row, = self.projected_gallery
        self.assertIs(row["removable"], True)
        self.remove_embedded(row["id"], timeline=[])
        self.assertFalse(self.projected_gallery)
        self.assertNotIn("timeline", self.state)
        self.send(dict(shot, path=str(self.first), completed=True, generation_id="g1", result_revision=1),
                  parameter=target.SOURCE)
        self.assertEqual(self.state["timeline"][0]["id"], self.state["cut_primary"])
        self.assertFalse(self.projected_gallery[0]["removable"])

    def test_remove_cut_source_binding_validates_owner_scope_and_revision(self):
        self.browse(self.second)
        only = target._selection_key(self.state)
        shot = dict(channel_uuid="channel", shot_uuid="shot", number=1, name="Shot 1")
        self.send(dict(shot=shot, revision=self.state["revision"] + 1))
        self.send(dict(shot, path=str(self.first), completed=True, generation_id="g1", result_revision=1),
                  parameter=target.SOURCE)
        seed = self.state["timeline"][0]
        self.edit([])  # No timeline reference. Binding ownership alone must protect the source.
        self.browse(self.second, self.first)
        bound, manual = self.projected_gallery
        self.assertFalse(bound.get("removable"))
        self.assertIs(manual.get("removable"), True)
        source = copy.deepcopy(self.state["source"])
        inactive = copy.deepcopy(self.state["shot_states"][only])
        for identity, changes in (
            (bound["id"], {"gallery": [{**bound, "removable": True, "from_generator": False, "shot_uuid": ""}]}),
            (manual["id"], {"shot": dict(shot, shot_uuid="wrong")}),
            (manual["id"], {"revision": self.state["revision"] - 1}),
            ("missing-id", {}),
        ):
            authored = dict(self.state, revision=self.state["revision"] + 1)
            authored.pop("shot_states")
            authored.update(changes)
            self.send(json.dumps(dict(id=uuid.uuid4().hex, action="remove_cut_source", source_id=identity,
                                      state=authored)), parameter=target.COMMAND)
            self.assertEqual([row["id"] for row in self.projected_gallery], [bound["id"], manual["id"]])
        # A pending edit can reach the node in the command before its debounced UI update.
        pending = [{**seed, "id": manual["id"], "b": 3, "e": 7}]
        self.remove_embedded(manual["id"], timeline=pending)
        self.assertEqual(self.state["timeline"], pending)
        self.assertEqual([row["id"] for row in self.projected_gallery], [bound["id"], manual["id"]])
        self.edit([])
        self.remove_embedded(manual["id"])
        self.command("refresh_cut_gallery")
        self.assertEqual([row["id"] for row in self.projected_gallery], [bound["id"]])
        self.assertEqual(self.state["source"], source)
        self.assertEqual(self.state["shot_states"][only], inactive)
        self.assertTrue(self.second.is_file())

    def test_remove_cut_source_only_hides_generator_card_until_reimported(self):
        import _hmb_client_review_media as media

        self.browse(self.first)
        generator = target.DataNode(name="Only Generator")
        register_fixture_node(self.engine, self.flow, generator)
        cards = generator._hmb_video_gallery = media.LocalVideoGallery()
        self.addCleanup(cards.close)
        cards._add("b" * 32, dict(path=str(self.second), stamp=media._gallery_stamp(self.second),
                                  model="Seedance 2.6"))
        history = copy.deepcopy(cards.history())
        original = routing._subscription_for
        sub = mock.Mock(kind="seedance", shot_uuid="", channel_uuid="", enabled=False)
        self.enterContext(mock.patch.object(routing, "_subscription_for",
                                            side_effect=lambda node: sub if node is generator else original(node)))
        self.command("refresh_cut_gallery")
        primary, collected = self.projected_gallery
        self.assertTrue(collected["from_generator"])
        self.assertIs(collected.get("removable"), True)
        self.command("remove_cut_source", source_id=collected["id"])
        self.command("refresh_cut_gallery")
        self.assertEqual([row["id"] for row in self.projected_gallery], [primary["id"]])
        self.reopen_gallery()
        self.command("refresh_cut_gallery")
        self.assertEqual([row["id"] for row in self.projected_gallery], [primary["id"]])
        self.assertEqual(cards.history(), history)
        self.assertTrue(self.second.is_file())
        self.browse(self.second)
        self.command("refresh_cut_gallery")
        self.assertEqual([row["id"] for row in self.projected_gallery], [primary["id"], collected["id"]])
        self.assertIs(self.projected_gallery[-1].get("removable"), True)

        # Hiding one revision must not hide a newly generated video at the same path.
        self.command("remove_cut_source", source_id=collected["id"])
        self.second.write_bytes(self.first.read_bytes())
        cards._add("b" * 32, dict(path=str(self.second), stamp=media._gallery_stamp(self.second),
                                  model="Seedance 2.6"))
        self.command("refresh_cut_gallery")
        self.assertEqual([row["path"] for row in self.projected_gallery], [str(self.first), str(self.second)])
        self.assertNotEqual(self.projected_gallery[-1]["id"], collected["id"])

    def test_lut_edits_publish_generator_protection_until_last_reference(self):
        import _hmb_client_review_media as media

        generator = target.DataNode(name="Fixture Generator")
        register_fixture_node(self.engine, self.flow, generator)
        published = self.enterContext(mock.patch.object(generator, "publish_update_to_parameter"))
        gallery = generator._hmb_video_gallery = media.LocalVideoGallery()
        self.addCleanup(gallery.close)
        other = self.directory / "elsewhere" / self.first.name
        other.parent.mkdir()
        other.write_bytes(self.first.read_bytes())
        os.utime(other, ns=(self.first.stat().st_atime_ns, self.first.stat().st_mtime_ns))
        self.assertEqual(target._cut_stamp(other), target._cut_stamp(self.first))
        for key, path in (("a", self.first), ("b", self.second), ("c", other), ("d", self.first)):
            stamp = media._gallery_stamp(path)
            if key == "d":
                stamp[-1] -= 1000  # A different generation at the exact same path.
            gallery._add(key * 32, dict(path=str(path), stamp=stamp, model="Seedance 2.6"))
        gallery.publish(generator, persist=True)
        history = copy.deepcopy(generator.parameter_values[media.VIDEO_HISTORY])

        def marked(*keys):
            # Read the actual parameter update. Never refresh the gallery from the test.
            projection = generator.parameter_values[media.VIDEO_GALLERY]
            self.assertEqual(published.call_args.args, (media.VIDEO_GALLERY, projection))
            self.assertEqual([r["id"] for r in projection["items"] if r.get("lut_in_use")],
                             [key * 32 for key in keys])
            self.assertEqual(generator.parameter_values[media.VIDEO_HISTORY], history)

        self.browse(self.first, self.second)
        marked("a")
        first = self.state["timeline"][0]
        second = {**first, "id": self.state["gallery"][1]["id"]}
        self.edit([second, {**second, "b": 5}])
        marked("b")
        updates = published.call_count
        self.edit([second])
        marked("b")
        self.assertEqual(published.call_count, updates, "Repeated cuts must not force redundant repaints")
        self.edit([])
        marked()

        # Switching from Only to Binding retains the inactive timeline. Removing
        # the last active cut must release just that card, including after reopen.
        self.edit([first])
        shot = dict(channel_uuid="channel", shot_uuid="shot", number=1, name="Shot 1")
        self.send(dict(shot=shot, revision=self.state["revision"] + 1))
        self.send(dict(shot, path=str(self.second), completed=True, generation_id="g2", result_revision=1),
                  parameter=target.SOURCE)
        marked("a", "b")
        previous = copy.deepcopy(self.state["timeline"])
        self.edit([])
        marked("a")
        saved = json.loads(json.dumps(self.node.get_parameter_value(target.UI)))
        saved["shot_states"][target._selection_key(saved)]["timeline"] = previous
        self.close(self.node)
        marked()
        self.node = self.register("Restored Color LUT")
        self.send(saved, initial=True)
        marked()
        self.node._hmb_post_hydration_state_restore()
        self.wait(self.node)
        marked("a")
        self.close(self.node)
        marked()

    def test_new_bound_mov_preserves_edited_preview_until_source_replaced(self):
        shot = dict(channel_uuid="channel", shot_uuid="shot", number=1, name="Shot 1")
        self.send(dict(shot=shot, revision=1))
        first, second = self.first.with_suffix(".mov"), self.second.with_suffix(".mov")
        for original, movie in ((self.first, first), (self.second, second)):
            subprocess.run([lut._find_ffmpeg(), "-nostdin", "-v", "error", "-n", "-i", str(original),
                            "-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le", str(movie)],
                           cwd=self.directory, timeout=30, check=True)

        previews = []
        def preview(*args):
            path = lut.make_mov_preview(*args)
            previews.append(path)
            return path

        def receive(path, revision):
            with mock.patch.object(target, "make_mov_preview", side_effect=preview):
                self.node._queue_source(dict(shot, path=str(path), completed=True,
                                             generation_id=f"g{revision}", result_revision=revision))
                self.wait(self.node)
            self.assertEqual(len(previews), revision)
            self.assertEqual(self.state["source"]["url"], previews[-1].as_uri())

        receive(first, 1)
        self.edit([{**self.state["timeline"][0], "b": 3, "e": 9, "mute": True}])
        edited = copy.deepcopy(self.state["timeline"])
        receive(second, 2)
        self.assertEqual(self.state["timeline"], edited)
        self.assertEqual([row["url"] for row in self.state["gallery"]], [p.as_uri() for p in previews])
        self.assertEqual(target.probe_source(previews[0])["video_codec"], "h264")
        self.assertEqual(target.probe_source(previews[1])["video_codec"], "h264")

        first.write_bytes(second.read_bytes())  # Simulate replacing a fixture at the same filename.
        receive(first, 3)
        self.assertEqual(self.state["timeline"], edited)
        self.assertFalse(self.state["gallery"][0]["url"])
        self.assertFalse(previews[0].exists())
        self.assertTrue(previews[1].exists() and previews[2].exists())
        with self.assertRaisesRegex(ValueError, "편집 원본이 변경"):
            target._cut_verify_sources(target._cut_sources(dict(self.state, cut_render={"scope": "all"})))
        self.node.after_node_deleted()
        self.assertFalse(any(p.exists() for p in previews))
        self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_local_save_needs_path_and_never_starts_upload(self):
        self.browse(self.first)
        destination = self.directory / "로컬 저장.mkv"
        capture = self.enterContext(mock.patch.object(self.node, "_capture_usage_operation"))
        chain = self.enterContext(mock.patch.object(self.node, "_continue_export_upload"))
        for enabled, path in [(False, str(destination)), (True, "  "), (True, str(destination))]:
            self.send({**self.state, "revision": self.state["revision"] + 1,
                       "output": dict(codec="ffv1", path=path, manual_output_enabled=enabled)})
            self.command("export", local_only=True, cut_scope="all")
            if not enabled or not path.strip():
                self.assertEqual(self.state["status"]["phase"], "error")
                self.assertFalse(destination.exists() or self.state["result"])
        self.assertEqual(self.state["status"]["phase"], "complete", self.state["status"])
        self.assertEqual(Path(self.state["result"]["path"]), destination)
        self.assertEqual(self.state["result"]["frame_count"], 24)
        self.assertGreater(destination.stat().st_size, 0)
        self.assertNotIn("_local_only", self.state)
        self.command("export_upload", local_only=True, cut_scope="all")
        self.assertEqual(self.state["status"]["phase"], "error")
        self.assertFalse(list(self.directory.glob("*_LUT_*")))
        capture.assert_not_called()
        chain.assert_not_called()

    def save_local(self, path, scope, index=0):
        # A command can precede delivery of the corresponding output-path edit.
        authored = copy.deepcopy(self.state)
        authored.pop("shot_states", None)
        authored.update(revision=authored["revision"] + 1,
                        output=dict(codec="prores", path=str(path), manual_output_enabled=True))
        request = dict(id=uuid.uuid4().hex, action="export", local_only=True,
                       cut_scope=scope, cut_index=index, state=authored)
        self.send(json.dumps(request), parameter=target.COMMAND)

    def test_local_bound_save_survives_unavailable_workflow_archive(self):
        shot = dict(channel_uuid="channel", shot_uuid="shot", number=1, name="Shot 1")
        self.send(dict(shot=shot, revision=1))
        self.send(dict(shot, path=str(self.first), completed=True, generation_id="kling-local-id",
                       task_id="kling-local-id", result_revision=1), parameter=target.SOURCE)
        clip, = self.state["timeline"]
        self.edit([{**clip, "b": 2, "e": 7}, {**clip, "b": 12, "e": 15}])
        for scope, frames, lookup in (("all", 10, dict(side_effect=OSError("workflow offline"))),
                                      ("clip", 4, dict(return_value=self.first))):
            # The second lookup returns an existing file, not a writable data folder.
            path = self.directory / f"로컬 지정 {scope}.mov"
            with self.subTest(scope=scope), mock.patch.object(target, "_workflow_data_directory", **lookup):
                self.save_local(path, scope, 1)
                self.assertEqual(self.state["status"]["phase"], "complete", self.state["status"])
                self.assertEqual(Path(self.state["result"]["path"]), path)
                self.assertEqual(lut.probe_source(path)["frame_count"], frames)
                warnings = self.state["result"].get("postprocess_warnings", [])
                self.assertIn("archive", {warning["stage"] for warning in warnings})
                self.assertFalse(self.state["result"].get("web_export_proof"))

    def test_local_timeline_without_generator_only_exports_verified_cuts(self):
        shot = dict(channel_uuid="channel", shot_uuid="shot", number=1, name="Shot 1")
        self.send(dict(shot=shot, revision=1))
        self.browse(self.first)
        self.assertFalse(self.state["source"].get("path"))
        card = self.projected_gallery[0]["id"]
        self.edit([dict(id=card, b=1, e=3), dict(id=card, b=10, e=14)])
        for scope, frames in (("all", 8), ("clip", 5)):
            path = self.directory / f"별도 편집 {scope}.mov"
            with self.subTest(scope=scope):
                self.save_local(path, scope, 1)
                self.assertEqual(self.state["status"]["phase"], "complete", self.state["status"])
                self.assertEqual(lut.probe_source(path)["frame_count"], frames)
                self.assertFalse(self.state["source"].get("path"))
        missing = self.directory / "없는 원본.mov"
        self.save_local(missing, "source")
        self.assertEqual(self.state["status"]["phase"], "error")
        self.assertFalse(missing.exists())
        self.first.write_bytes(self.second.read_bytes())
        changed = self.directory / "교체된 원본.mov"
        self.save_local(changed, "all")
        self.assertEqual(self.state["status"]["phase"], "error")
        self.assertIn("변경", self.state["status"]["message"])
        self.assertFalse(changed.exists())

    def test_local_save_reports_every_repeated_invalid_path_click(self):
        self.browse(self.first)
        for _ in range(2):
            self.node.publish_update_to_parameter.reset_mock()
            previous = self.state["revision"]
            self.save_local(" ", "all")
            notices = [call.args[1] for call in self.node.publish_update_to_parameter.call_args_list
                       if call.args and call.args[0] == target.UI]
            self.assertTrue(notices, "Each failed save must acknowledge the click")
            self.assertGreater(notices[-1]["revision"], previous)
            self.assertEqual(notices[-1]["status"]["phase"], "error")
            self.assertIn("경로", notices[-1]["status"]["message"])
            self.assertFalse(self.state["result"])

    def test_editor_manual_mode_blocks_upload_and_recovery_until_turned_off(self):
        self.browse(self.first)
        self.send({**self.state, "revision": self.state["revision"] + 1,
                   "output": dict(codec="prores", path="", manual_output_enabled=True)})
        with mock.patch.object(self.node, "_upload_source_context", return_value={}) as context, \
             mock.patch.object(self.node, "_upload_projection", return_value={}), \
             mock.patch.object(self.node, "_continue_export_upload") as chain:
            for action in ("export_upload", "upload_web"):
                self.command(action, cut_scope="all", cut_name="e201s008c001")
                self.assertEqual(self.state["status"]["phase"], "error")
                self.assertFalse(self.state["result"])
            context.assert_not_called()
            chain.assert_not_called()
            self.send({**self.state, "revision": self.state["revision"] + 1,
                       "output": dict(codec="prores", path="previous.mov", manual_output_enabled=False)})
            self.command("export_upload", cut_scope="all", cut_name="e201s008c001")
            self.assertEqual(self.state["status"]["phase"], "complete", self.state["status"])
            self.assertTrue(Path(self.state["result"]["path"]).name.startswith("e201s008c001_LUT_"))
            chain.assert_called_once()

    def test_repeat_trim_local_archive_restore_and_reject_stale_proof(self):
        self.browse(self.first)
        source = self.first.read_bytes()
        clip = self.state["timeline"][0]
        self.edit([{**clip, "b": 3, "e": 8}, {**clip, "b": 18, "e": 24, "mute": True,
                   "g": {"enabled": True, "exposure": 1}}])
        self.command("export", cut_scope="all", cut_name="e201s008c001")
        self.assertEqual(self.state["status"]["phase"], "complete", self.state["status"])
        result = self.state["result"]
        self.assertTrue(Path(result["path"]).name.startswith("e201s008c001_LUT_"))
        self.assertEqual(result["frame_count"], 13)
        self.assertEqual(self.first.read_bytes(), source)
        record = json.loads(Path(result["metadata_path"]).read_text(encoding="utf-8"))
        self.assertEqual(record["timeline"], [{**c, "path": str(self.first)} for c in self.state["timeline"]])
        self.node._export_upload_proof(self.state)
        self.restore()
        changed = copy.deepcopy(self.state)
        changed["timeline"][1]["b"] += 1
        with self.assertRaises(ValueError):
            self.node._export_upload_proof(changed)

    def test_selected_clip_from_second_size_restores_against_edited_source(self):
        self.browse(self.first)
        self.browse(self.second)
        clip = self.state["timeline"][0]
        self.edit([clip, {**clip, "id": self.state["gallery"][1]["id"], "b": 4, "e": 12}])
        self.command("export", cut_scope="clip", cut_index=1)
        self.assertEqual(self.state["status"]["phase"], "complete", self.state["status"])
        result = self.state["result"]
        self.assertEqual((result["width"], result["height"], result["frame_count"]), (64, 96, 9))
        self.restore()

    def test_upload_sources_follow_used_cuts_in_order_not_the_primary_or_gallery(self):
        import _hmb_local_render_report as publication
        import _hmb_review as review

        external = self.video("독립 영상", "80x72", 24)
        self.browse(self.first, self.second, external)
        first = self.state["timeline"][0]
        second = {**first, "id": self.state["gallery"][1]["id"]}
        independent = {**first, "id": self.state["gallery"][2]["id"]}
        self.edit([independent, second, first, {**second, "b": 5}])
        origin, project = "https://broker.test/GripTapeServer", "superwings12"
        seed, kling, published = "job-" + "1"*32, "gen-" + "2"*32, "job-" + "3"*32
        review.bind_task_origin(seed, origin)
        review.bind_task_project(seed, project)
        a, b = map(target._file_digest, (self.first, self.second))
        cards = [dict(model="Seedance 2.6", generation_id=seed, sha256=a, path=str(self.first), private=False),
                 dict(model="Kling", generation_id=kling, sha256=b, path=str(self.second), private=False)]
        self.enterContext(mock.patch.object(self.node, "_cut_public_records", return_value=cards))
        event = dict(event_key=publication.event_key_for_generation("kling-4.0", kling), state="sent",
                     broker_url=origin, expected_original_sha256=b,
                     receipt=dict(publication_status="published", status="completed", task_id=published),
                     metadata=dict(generation_id=kling, model="kling-4.0", project_id=project, export_sha256=b))
        self.enterContext(mock.patch.object(publication, "_read_journal", return_value=event))
        context = dict(manual=True, server_url=origin, project_id=project, artifact="export",
                       cut_project=True, original_task=seed, sha256="f"*64)
        cancel = threading.Event()

        def resolve(scope="all", index=0, **changes):
            state = {**self.state, "cut_render": dict(scope=scope, index=index)}
            return self.node._cut_source_task_ids(state, {**context, **changes}, cancel)

        self.assertEqual(resolve(), [published, seed])
        self.assertEqual(resolve("clip", 1), [published])
        self.assertEqual(resolve("clip", 0), [])
        self.assertEqual(resolve("source"), [seed])
        self.assertEqual(resolve("clip", 1, artifact="source", sha256=a), [seed])
        self.assertEqual(resolve(project_id="my-box"), [])
        self.assertEqual(resolve(project_id="katuri8"), [])
        self.assertEqual(resolve(server_url="https://broker.test/another-gateway"), [])
        event["receipt"]["publication_status"] = "pending"
        self.assertEqual(resolve(), [seed])
        self.edit([independent])
        self.assertEqual(resolve(cut_project=False), [])

    def test_uploaded_copy_matches_bytes_and_rejects_ambiguous_or_replaced_video(self):
        import _hmb_review as review

        renamed = self.directory / "새 이름.mp4"
        renamed.write_bytes(self.first.read_bytes())
        self.browse(renamed)
        state = {**self.state, "cut_render": {"scope": "all"}}
        origin, project = "https://broker.test/GripTapeServer", "superwings12"
        context = dict(manual=True, server_url=origin, project_id=project, artifact="export", sha256="f"*64)
        cards = []
        self.enterContext(mock.patch.object(self.node, "_cut_public_records", return_value=cards))
        cancel = threading.Event()
        for number in ("4", "5"):
            task = "job-" + number*32
            review.bind_task_origin(task, origin)
            review.bind_task_project(task, project)
            cards.append(dict(model="Seedance", generation_id=task, path=str(self.first),
                              private=False, sha256=target._file_digest(self.first)))
            self.assertEqual(self.node._cut_source_task_ids(state, context, cancel), [task] if len(cards) == 1 else [])
        cards.pop()
        # A replacement that keeps filename, size and mtime defeats the gallery stamp alone.
        before = renamed.stat()
        data = renamed.read_bytes()
        renamed.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
        os.utime(renamed, ns=(before.st_atime_ns, before.st_mtime_ns))
        self.assertEqual(self.node._cut_source_task_ids(state, context, cancel), [])

    def test_renamed_composition_uses_its_own_project_destination(self):
        self.browse(self.first)
        self.browse(self.second)
        clip = self.state["timeline"][0]
        timeline = [{**clip, "e": 4}, {**clip, "id": self.state["gallery"][1]["id"], "e": 5}]
        self.send({**self.state, "revision": self.state["revision"] + 1, "timeline": timeline})
        name = "e201_s008c001-s009c001__"
        self.command("export", cut_scope="all", cut_name=name)
        self.assertEqual(self.state["status"]["phase"], "complete", self.state["status"])

        # A previously bound Generator is a source of pixels. Its old task
        # must never receive a newly named composition.
        origin = "https://broker.test/GripTapeServer"
        source = dict(flow="fixture", server_url=origin, project_id="fixture", project_name="Fixture",
                      source_identity=target._source_identity(self.state["source"]), source_token=1, route_epoch=0,
                      shot_name="e201s008c001__", source_task_id="old-task")
        group = "grp-" + "a" * 32
        base = target.COLOR_LUT_MANUAL_UPLOAD_PATH
        bridge = mock.Mock()
        bridge.review_capabilities.return_value = {"color_lut_manual_upload": dict(
            schema=target.COLOR_LUT_MANUAL_UPLOAD_SCHEMA, version=1, display_name="HMB Color LUT",
            enabled=True, max_bytes=1048576, upload_path=base, status_path=base + "/{idempotency_key}",
            projects_path=base + "/projects", group_destination="group-v1", episodes_path=target._MANUAL_EPISODES_PATH)}
        responses = {
            "/api/me": dict(id="fixture-owner", company_group_id=group),
            base + "/projects": dict(schema="hmb-color-lut-manual-projects", version=1,
                projects=[dict(id="fixture", name="Fixture")],
                upload_groups=[dict(id=group, name="Team", project_ids=["fixture"])]),
            base + f"/projects/{group}/fixture/episodes": dict(group_id=group, project_id="fixture",
                                                              items=[dict(episode="e201")]),
        }

        def get(method, path, **_kwargs):
            self.assertEqual(method, "GET")
            return copy.deepcopy(responses[path])

        bridge._request_json.side_effect = get
        with mock.patch.object(self.node, "_upload_source_context", return_value=source), \
             mock.patch("_hmb_broker_config.load_broker_base_url", return_value=origin), \
             mock.patch.object(target, "_upload_bridge", return_value=bridge):
            destination = self.node._prepare_upload_context(self.state)
            self.assertEqual(destination["path"], self.state["result"]["path"])
            self.assertEqual(destination["file_name"], name + ".mov")
            self.assertNotIn("source_task_id", destination)
            self.assertEqual(destination["group_id"], group)
            legacy = self.node._upload_metadata(destination)
            self.assertNotIn("source_task_ids", legacy)
            self.assertFalse(destination.get("source_task_protocol"))
            bridge.review_capabilities.return_value["color_lut_manual_upload"]["source_tasks"] = "task-ids-v1"
            supported = self.node._prepare_upload_context(self.state)
            self.assertTrue(supported["source_task_protocol"])
            self.assertEqual(supported["upload_id"], destination["upload_id"])
            self.assertEqual(self.node._upload_metadata({**supported, "source_task_ids": []}), legacy)
            task_ids = ["job-" + "a"*32]
            self.assertEqual(self.node._upload_metadata({**supported, "source_task_ids": task_ids}),
                             {**legacy, "source_task_ids": task_ids})
            responses[base + "/projects"]["upload_groups"][0]["project_ids"] = []
            with self.assertRaises(ValueError):
                self.node._prepare_upload_context(self.state)

    def replacement_pair(self):
        # Uncompressed 10-bit video keeps byte length constant across colours.
        movies = [self.directory / f"{color}.mov" for color in ("red", "blue")]
        for path in movies:
            subprocess.run([lut._find_ffmpeg(), "-nostdin", "-v", "error", "-n", "-f", "lavfi", "-i",
                            f"color={path.stem}:s=96x64:r=24:d=1", "-c:v", "v210", "-pix_fmt", "yuv422p10le",
                            str(path)], cwd=self.directory, timeout=30, check=True)
        before = movies[0].stat()
        os.utime(movies[1], ns=(before.st_atime_ns, before.st_mtime_ns))
        self.assertEqual(target._cut_stamp(movies[0]), target._cut_stamp(movies[1]))
        self.assertNotEqual(movies[0].read_bytes(), movies[1].read_bytes())
        return movies

    def assert_blocked(self, scope):
        with mock.patch.object(target, "export_video") as source, mock.patch.object(lut, "export_timeline") as cuts:
            self.command("export", cut_scope=scope)
            source.assert_not_called()
            cuts.assert_not_called()
        self.assertEqual(self.state["status"]["phase"], "error", self.state["status"])
        self.assertIn("원본", self.state["status"]["message"])

    def assert_trim(self, path, start, end):
        self.send({**self.state, "revision": self.state["revision"] + 1,
                   "output": dict(codec="prores", path="", manual_output_enabled=False),
                   "timeline": [dict(id=self.state["gallery"][-1]["id"], b=start, e=end, mute=True)]})
        self.command("export", cut_scope="all")
        self.assertEqual(self.state["status"]["phase"], "complete", self.state["status"])
        result = target.probe_source(self.state["result"]["path"])
        self.assertEqual((result["video_codec"], result["pixel_format"], result["frame_count"]),
                         ("prores", "yuv422p10le", end - start + 1))
        self.assertEqual(self.state["gallery"][-1]["path"], str(path))

    def test_manual_reimport_only_new_revision_plays_after_reopen(self):
        path, replacement = self.replacement_pair()
        incoming = replacement.read_bytes()
        self.browse(self.first, path)
        old = self.projected_gallery[-1]["id"]
        self.edit([dict(id=old, b=3, e=21, mute=True)])
        edited = copy.deepcopy(self.state["timeline"])
        os.replace(replacement, path)
        self.browse(path)
        self.assertEqual(self.state["timeline"], edited)
        self.assertNotEqual(old, self.projected_gallery[-1]["id"])
        with mock.patch.object(target, "make_mov_preview", wraps=target.make_mov_preview) as preview:
            self.browse(path)
            preview.assert_not_called()
        for reopened in (False, True):
            if reopened:
                self.reopen_gallery()
            _, stale, fresh = self.projected_gallery
            self.assertEqual(stale["id"], old)
            self.assertTrue(stale.get("timeline_only"))
            self.assertFalse(stale.get("url") or stale["removable"])
            self.assertTrue(fresh.get("url"))
            self.assertEqual(self.state["timeline"], edited)
        self.assert_blocked("all")
        self.assert_trim(path, 2, 20)
        self.assertEqual(path.read_bytes(), incoming)

    def test_primary_change_same_size_and_mtime_never_encodes(self):
        path, replacement = self.replacement_pair()
        self.browse(path)
        before = path.stat()
        incoming = replacement.read_bytes()
        path.write_bytes(incoming)
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
        self.assertEqual(target._cut_stamp(path), target._cut_stamp(replacement))
        self.assert_blocked("source")
        self.assertFalse(self.state["source"].get("url"))
        self.assertFalse(self.projected_gallery[0].get("url"))
        self.assert_blocked("all")
        self.assertEqual(path.read_bytes(), incoming)

    def test_reimport_of_active_path_does_not_silently_change_original_scope(self):
        self.browse(self.first)
        old = self.state["cut_primary"]
        self.first.write_bytes(self.second.read_bytes())
        self.browse(self.first)
        self.assertEqual(self.state["cut_primary"], old)
        self.assertIn("다시 선택", self.state["status"]["message"])
        self.assertFalse(self.state["source"].get("url"))
        self.assert_blocked("source")
        self.assertTrue(self.projected_gallery[-1]["url"])
        self.browse(self.first)  # explicitly confirm this file after the warning
        self.assertEqual(self.state["cut_primary"], self.projected_gallery[-1]["id"])
        self.assertNotEqual(self.state["cut_primary"], old)
        self.assertEqual(self.state["timeline"][0]["id"], old)

    def test_replaced_primary_restore_keeps_edits_until_reimport(self):
        self.browse(self.first)
        old = self.state["cut_primary"]
        self.edit([dict(id=old, b=3, e=16, mute=True)])
        edited = copy.deepcopy(self.state["timeline"])
        self.first.write_bytes(self.second.read_bytes())
        self.reopen_gallery()
        self.assertEqual(self.state["status"]["phase"], "error", self.state["status"])
        self.assertFalse(self.state["source"].get("path"))
        self.assertEqual(self.state["cut_primary"], old)
        self.assertEqual(self.state["timeline"], edited)
        self.assertFalse(self.projected_gallery[0].get("url"))
        self.command("refresh_cut_gallery")
        self.assertFalse(self.state["source"].get("path"))
        self.browse(self.first)
        self.assertNotEqual(self.state["cut_primary"], old)
        self.assertEqual(self.state["timeline"], edited)
        self.assert_blocked("all")
        self.assert_trim(self.first, 3, 16)
        self.assertEqual(self.first.read_bytes(), self.second.read_bytes())

    def test_binding_switch_cannot_rebind_only_source_by_stamp(self):
        path, replacement = self.replacement_pair()
        self.browse(path)
        old = self.state["cut_primary"]
        self.edit([dict(id=old, b=4, e=18, mute=True)])
        edited = copy.deepcopy(self.state["timeline"])
        shot = dict(channel_uuid="channel", shot_uuid="shot", number=1, name="Shot 1")
        self.send(dict(shot=shot, revision=self.state["revision"] + 1))
        os.replace(replacement, path)
        self.send(dict(shot=target._shot_only(), revision=self.state["revision"] + 1))
        self.assertEqual(self.state["status"]["phase"], "error", self.state["status"])
        self.assertFalse(self.state["source"].get("path"))
        self.assertEqual(self.state["cut_primary"], old)
        self.assertEqual(self.state["timeline"], edited)
        self.assertFalse(self.projected_gallery[0].get("url"))

    def test_timestamp_change_same_content_keeps_edit(self):
        self.browse(self.first)
        old = self.state["cut_primary"]
        before = self.first.stat()
        os.utime(self.first, ns=(before.st_atime_ns, before.st_mtime_ns + 3000000000))
        self.reopen_gallery()
        self.assertEqual(self.state["cut_primary"], old)
        self.assertTrue(self.projected_gallery[0].get("url"))
        self.command("export", cut_scope="all")
        self.assertEqual(self.state["status"]["phase"], "complete", self.state["status"])

    def test_legacy_save_needs_explicit_reimport_before_reconnecting_trim(self):
        self.browse(self.first)
        self.edit([dict(id=self.state["cut_primary"], b=4, e=17, mute=True)])
        saved = copy.deepcopy(self.state)
        row, = saved["gallery"]
        row.pop("sha256")
        legacy_id = target._digest([row["path"].casefold(), row["stamp"]])
        row["id"] = saved["cut_primary"] = saved["timeline"][0]["id"] = legacy_id
        saved["shot_states"] = {}
        self.close(self.node)
        self.node = self.register("Legacy LUT")
        self.send(saved, initial=True)
        self.node._hmb_post_hydration_state_restore()
        self.wait(self.node)
        self.assertEqual(self.state["status"]["phase"], "error")
        self.assertFalse(self.state["source"].get("path"))
        self.assertEqual(self.state["timeline"], saved["timeline"])
        self.command("refresh_cut_gallery")
        self.assertFalse(self.projected_gallery[0].get("url"))
        self.assertFalse(self.state["source"].get("path"))
        self.browse(self.first)
        verified, = self.projected_gallery
        self.assertNotEqual(verified["id"], legacy_id)
        self.assertEqual(verified["sha256"], target._file_digest(self.first))
        self.assertEqual(self.state["timeline"], [{**saved["timeline"][0], "id": verified["id"]}])
        self.assertEqual(self.state["cut_primary"], verified["id"])
        self.reopen_gallery()
        self.assertTrue(self.projected_gallery[0]["url"])

    def test_content_checks_run_on_workers_only_and_once_per_repeated_export_clip(self):
        self.browse(self.first)
        clip = self.state["timeline"][0]
        with mock.patch.object(target, "_cut_hash", wraps=target._cut_hash) as hashed:
            self.edit([clip, {**clip, "b": 3, "e": 10, "mute": True}])
            for _ in range(3):
                self.node._publish()
            hashed.assert_not_called()
            self.command("export", cut_scope="all")
            self.assertEqual(self.state["status"]["phase"], "complete", self.state["status"])
            self.assertEqual(hashed.call_count, 1)

    @unittest.skipUnless(os.name == "nt", "Windows file sharing")
    def test_windows_guard_refuses_writer_and_releases_all_inputs_after_cancel(self):
        self.browse(self.first, self.second)
        first = self.state["timeline"][0]
        self.edit([first, {**first, "id": self.projected_gallery[1]["id"]}])
        with self.first.open("r+b"):
            self.assert_blocked("source")
            self.assert_blocked("all")
        replacement = self.directory / "new.mp4"
        replacement.write_bytes(self.second.read_bytes())
        checked = []

        def cancel_during_encode(clips, destination, *, cancel_event, **kwargs):
            for clip in clips:
                path = Path(clip["path"])
                with self.assertRaises(OSError), path.open("r+b"):
                    pass
                with self.assertRaises(OSError):
                    os.replace(replacement, path)
                checked.append(path)
            cancel_event.set()
            raise ValueError("cancelled")

        with mock.patch.object(lut, "export_timeline", side_effect=cancel_during_encode):
            self.command("export", cut_scope="all")
        self.assertEqual(checked, [self.first, self.second])
        self.assertEqual(self.state["status"]["phase"], "cancelled")
        os.replace(replacement, self.first)
        with self.second.open("r+b"):
            pass

    def test_cleared_binding_before_first_result_stays_empty_after_last_card_removed(self):
        shot = dict(channel_uuid="channel", shot_uuid="shot", number=1, name="Shot 1")
        self.send(dict(shot=shot, revision=self.state["revision"] + 1))
        self.browse(self.second)
        card = self.projected_gallery[0]["id"]
        self.edit([dict(id=card, b=3, e=5)])
        self.edit([])
        self.remove_embedded(card, timeline=[])
        self.reopen_gallery()
        self.assertEqual(self.state["timeline"], [])
        self.send(dict(shot, path=str(self.first), completed=True, generation_id="g1", result_revision=1),
                  parameter=target.SOURCE)
        self.assertEqual(self.state["timeline"], [])
        self.assertTrue(self.state["cut_primary"])

    def test_binding_first_result_after_import_and_widget_echo(self):
        for mode in ("command", "embedded", "property"):
            with self.subTest(mode=mode):
                shot = dict(channel_uuid="channel", shot_uuid="shot-" + mode, number=1, name=mode)
                self.send(dict(shot=shot, revision=self.state["revision"] + 1))
                self.browse(self.second)
                ui = dict(self.state, revision=self.state["revision"] + 1, timeline=[])
                ui.pop("shot_states", None)
                command = dict(id=uuid.uuid4().hex, action="refresh_cut_gallery", state=ui)
                if mode == "command":
                    self.send(json.dumps(command), parameter=target.COMMAND)
                elif mode == "embedded":
                    self.send(dict(ui, __hmb_color_lut_command__=command))
                else:
                    self.send(ui)
                self.assertNotIn("timeline", self.state)
                self.send(dict(shot, path=str(self.first), completed=True, generation_id="g1", result_revision=1),
                          parameter=target.SOURCE)
                self.assertEqual(self.state["timeline"][0]["id"], self.state["cut_primary"])
                self.edit([])
                self.command("refresh_cut_gallery")
                self.send(dict(shot, path=str(self.first), completed=True, generation_id="g2", result_revision=2),
                          parameter=target.SOURCE)
                self.assertEqual(self.state["timeline"], [])

    def test_invalid_or_replaced_source_never_exports(self):
        self.browse(self.first)
        self.command("export", cut_scope="clip", cut_index=5)
        self.assertEqual(self.state["status"]["phase"], "error")
        self.command("export", cut_scope="all", cut_name="../escape")
        self.assertEqual(self.state["status"]["phase"], "error")
        self.first.write_bytes(self.second.read_bytes())
        self.command("export", cut_scope="all")
        self.assertEqual(self.state["status"]["phase"], "error")
        self.assertIn("변경", self.state["status"]["message"])
        self.assertFalse(self.state["result"])
        self.assertFalse(list(self.directory.glob("*_LUT_*")))


if __name__ == "__main__":
    unittest.main()
