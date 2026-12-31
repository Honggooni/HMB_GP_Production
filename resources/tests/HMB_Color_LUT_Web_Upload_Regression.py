"""Offline shot provenance, export proof and exactly-once web publication checks."""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
import threading
import types
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))
from HMB_Color_LUT_Node_Regression import ColorLUTNodeRegression as Fixture, ControlledThread, SHOT_A, SHOT_B, upload_fixture_bytes
import HMBColorLUTLibrary as target
import _hmb_shot_routing as routing
import _hmb_review as review
from _hmb_project import resolve_project


class ColorLUTUploadRegression(unittest.TestCase):
    def setUp(self):
        self.fixture = Fixture()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.node, self.root = self.fixture.node, self.fixture.root
        self.fixture.select()
        self.project = resolve_project("superwings12", default_legacy=False)
        self.asset = types.SimpleNamespace(name="Assets", _hmb_shot_routing_catalog=lambda: {
            "channel_uuid": SHOT_A["channel_uuid"], "shots": [{**SHOT_A, "name": "e201s001c001__"}, SHOT_B]},
            _hmb_project_identity=lambda: copy.deepcopy(self.project))
        self.fixture.graded_bytes = upload_fixture_bytes("blue")
        (self.root / "original.mov").write_bytes(upload_fixture_bytes())
        self.source = {**self.fixture.source(name="original.mov"), "schema": "hmb-generated-video-source", "version": 1,
                       "task_id": "job-offline-lut", "generation_id": "job-offline-lut", "result_revision": 1,
                       "source_node_instance_id": "original-generator-instance"}
        self.generator = types.SimpleNamespace(name="Generator", _hmb_generated_video_source_snapshot=lambda: copy.deepcopy(self.source))
        self.generator_sub = types.SimpleNamespace(kind="seedance", enabled=True, channel_uuid=SHOT_A["channel_uuid"], shot_uuid=SHOT_A["shot_uuid"])
        self.edge = types.SimpleNamespace(source_node_name="Generator", source_parameter_name="HMB_GENERATED_VIDEO_SOURCE", target_parameter_name=target.SOURCE)
        self.bridge = types.SimpleNamespace(server_url="https://broker.test/gateway", review_capabilities=lambda: {
            "color_lut_upload": {"schema": target.COLOR_LUT_UPLOAD_SCHEMA, "version": 1, "enabled": True, "max_bytes": 1048576,
                                 "display_name": "HMB Color LUT", "upload_path": "/api/v1/reviews/tasks/{source_task_id}/color-lut"}},
            _request_json=lambda method, path, **_k: {"id": "owner-one"} if path == "/api/me" else {
                "schema": target.COLOR_LUT_UPLOAD_SCHEMA, "version": 1, "enabled": True, "eligible": True,
                "source_task_id": self.source["task_id"], "source_revision": "a" * 64,
                "source_sha256": "b" * 64, "max_bytes": 1048576, "upload_path": "/api/v1/reviews/tasks/" + self.source["task_id"] + "/color-lut",
                **self.project, "display_name": "HMB Color LUT", "shot": {**SHOT_A, "name": "e201s001c001__", "source_node_instance_id": self.source["source_node_instance_id"]}})
        self.patches = [
            mock.patch.object(target, "_upload_receipt_path", side_effect=lambda key: self.root / "receipts" / (key + ".json")),
            mock.patch("_hmb_cgt.catalog", return_value={"status": "LOGIN_REQUIRED"}),
            mock.patch.object(target, "_upload_bridge", return_value=self.bridge),
            mock.patch.object(target.HMBColorLUTLibrary, "_upload_retry_wait", return_value=True),
            mock.patch.object(routing, "_same_flow_nodes", return_value=("private-flow", [self.node, self.asset, self.generator])),
            mock.patch.object(routing, "_incoming_connections", return_value=[self.edge]),
            mock.patch.object(routing, "_subscription_for", side_effect=lambda node: types.SimpleNamespace(kind="image_asset") if node is self.asset else self.generator_sub if node is self.generator else None),
            mock.patch.object(review, "task_origin", return_value=self.bridge.server_url),
            mock.patch.object(review, "task_project", return_value=self.project),
        ]
        for patch in self.patches:
            patch.start(); self.addCleanup(patch.stop)
        self.node._hmb_color_lut_state["source"] = copy.deepcopy(self.source)
        path = self.root / "graded.mov"
        path.write_bytes(self.fixture.graded_bytes)
        result = {"path": str(path), "source_path": self.source["path"], "job_id": "local-export-1", "settings": copy.deepcopy(self.node._hmb_color_lut_state["settings"])}
        self.node._record_export_proof(copy.deepcopy(self.node._hmb_color_lut_state), result, threading.Event())
        self.node._hmb_color_lut_state["result"] = result

    def ready(self, artifact="source"):
        state = copy.deepcopy(self.node._hmb_color_lut_state)
        context = self.node._prepare_upload_context(state, artifact=artifact)
        self.node._web_upload_context = context
        self.node._web_upload = {"enabled": True, "phase": "ready", "reason": "ready"}
        return context

    def acknowledgement(self, context):
        return {"schema": "hmb-color-lut-upload-result", "version": 1, "asset_id": "asset-offline-lut", "derived_task_id": "local-color-lut-offline",
                "display_name": "HMB Color LUT", "source_kind": "HMB Color LUT", "bytes": context["size"], "created": True,
                **{key: context[key] for key in
                ("source_task_id", "project_id", "project_name", "channel_uuid", "shot_uuid", "sha256", "shot_name")}}

    def prepare_private_picker(self):
        base = target.COLOR_LUT_MANUAL_UPLOAD_PATH
        origin = self.bridge.server_url
        self.enterContext(mock.patch("_hmb_broker_config.load_broker_base_url", return_value=origin))
        self.node._manual_projects_origin = origin
        self.node._manual_projects = [{"id": "my-box", "name": "마이박스"}]
        self.node._group_owner = target._digest([origin, "owner-one"])
        projects = copy.deepcopy(self.node._manual_projects)
        capabilities = self.bridge.review_capabilities()
        capabilities["color_lut_manual_upload"] = dict(
            schema=target.COLOR_LUT_MANUAL_UPLOAD_SCHEMA, version=1, enabled=True, max_bytes=1048576,
            display_name="HMB Color LUT", upload_path=base, status_path=base + "/{idempotency_key}",
            projects_path=base + "/projects", group_destination="group-v1")
        self.bridge.review_capabilities = lambda: capabilities
        old = self.bridge._request_json

        def request(method, path, **kwargs):
            self.assertEqual(method, "GET")
            if path == base + "/projects":
                return dict(schema="hmb-color-lut-manual-projects", version=1, projects=projects)
            return old(method, path, **kwargs)
        self.bridge._request_json = request
        state = self.node._hmb_color_lut_state
        target._cut_update(state, target._cut_entry(state["source"], state["shot"]), primary=True)
        return state, projects

    def test_bound_private_cut_recovers_its_exact_export_without_publication(self):
        state, projects = self.prepare_private_picker()
        original = copy.deepcopy(state)
        calls = []

        def transport(c, *, retrieve, cancel):
            calls.append((c["receipt_id"], c["artifact"], c["project_id"], retrieve))
            self.assertEqual(c["file_name"], "my-cut.mov")
            self.assertFalse({"source_task_id", "channel_uuid", "shot_uuid", "group_id", "episode"} & set(c))
            if not retrieve:
                raise TimeoutError("lost receipt")
            return dict(schema="hmb-color-lut-manual-upload-result", version=1, manual=True, asset_id="a-private",
                        derived_task_id="d-private", created=False, display_name="HMB Color LUT", source_kind="HMB Color LUT",
                        bytes=c["size"], **{k: c[k] for k in ("project_id", "project_name", "sha256", "file_name")})

        with mock.patch.object(target, "export_video", side_effect=self.fixture.successful_export) as encode, \
             mock.patch.object(self.node, "_upload_request", side_effect=transport):
            command = dict(action="export_upload", cut_scope="source", cut_name="my-cut", cut_destination="my-box")
            self.node._command(dict(id="private", **command, state=copy.deepcopy(state)))
            self.fixture.drain()
            self.assertEqual(self.node._upload_projection()["phase"], "unknown", str(state["status"]))
            self.assertEqual([state[k] for k in ("shot", "source", "project", "manual_project")],
                             [original[k] for k in ("shot", "source", "project", "manual_project")])
            saved = self.node._cut_save()
            self.node._cut_restore(saved)
            self.assertEqual(state["cut_render"]["destination"], "my-box")
            self.node._export_upload_proof(state)
            changed = copy.deepcopy(state)
            del changed["cut_render"]["destination"]
            with self.assertRaises(ValueError):
                self.node._export_upload_proof(changed)
            self.node._web_upload_context = {}
            self.node._web_upload_probe_key = ""
            self.node._schedule_upload_probe()
            self.fixture.drain()
            with mock.patch.object(self.node, "_start_web_upload") as shifted:
                self.node._command(dict(id="repair-during-unknown", action="upload_web", repair_only=True,
                                        state=copy.deepcopy(state)))
                shifted.assert_not_called()
            self.node._command(dict(id="check", action="upload_web", check_only=True, state=copy.deepcopy(state)))
            self.fixture.drain()
            self.node._command(dict(id="stale-repair", action="upload_web", repair_only=True, state=copy.deepcopy(state)))
            self.fixture.drain()
            self.node._command(dict(id="already-sent", **command, state=copy.deepcopy(state)))
            self.fixture.drain()
            self.assertEqual(calls, [(calls[0][0], "export", "my-box", check) for check in (False, True)])
            encode.assert_called_once()
            self.assertEqual(self.node._upload_projection()["phase"], "complete")
            self.assertNotIn("published_shot", self.node._upload_projection())
            self.assertIsNone(self.node._published_export_context(state, self.node._upload_graph_context(state)))
            self.node._cut_restore({"cut_render": saved["cut_render"]})
            self.node._export_upload_proof(state)
            self.node._cut_restore(saved)
            original_get = self.bridge._request_json
            with mock.patch.object(self.bridge, "_request_json", side_effect=lambda method, path, **kw:
                                   {"id": "different-owner"} if path == "/api/me" else original_get(method, path, **kw)):
                with self.assertRaises(ValueError):
                    self.node._prepare_upload_context(state)
            projects.clear()
            with self.assertRaises(ValueError):
                self.node._prepare_upload_context(state)

    def test_bound_my_box_is_not_a_free_form_destination_override(self):
        state, _ = self.prepare_private_picker()
        with mock.patch.object(target, "export_video") as encode, mock.patch.object(self.node, "_upload_request") as send:
            for i, extra in enumerate(({}, {"cut_scope": "other"}, {"cut_scope": "clip", "cut_index": 30},
                                       {"cut_scope": "source", "action": "export"},
                                       {"cut_scope": "source", "cut_destination": "other"})):
                command = dict(action="export_upload", cut_destination="my-box", id=f"bad-{i}", state=copy.deepcopy(state))
                command.update(extra)
                self.node._command(command)
                self.fixture.drain()
                self.assertEqual(state["status"]["phase"], "error")
            request = dict(action="export_upload", cut_destination="my-box", cut_scope="source", state=copy.deepcopy(state))
            with mock.patch.object(routing, "_incoming_connections", return_value=[]):
                self.node._command(dict(id="removed-edge", **request))
            with mock.patch.object(review, "task_origin", return_value="https://unrelated.test"):
                self.node._command(dict(id="other-origin", **request))
            self.node._manual_projects = []
            request["state"]["upload_projects"] = [{"id": "my-box", "name": "forged"}]
            self.node._command(dict(id="forged-cache", **request))
            self.fixture.drain()
            encode.assert_not_called()
            send.assert_not_called()

    def test_bound_upload_uses_its_broker_membership_and_captured_shot(self):
        group_id = "grp-" + "a" * 32
        request = self.bridge._request_json
        capabilities = {**self.bridge.review_capabilities(), "company_groups_supported": True}
        self.bridge.review_capabilities = lambda: capabilities
        def grouped(method, path, **kwargs):
            if path == "/api/company-groups":
                return {"schema": "hmb-company-groups-v1", "membership": {"enabled": True, "group_id": group_id},
                        "items": [{"id": group_id, "name": "서울", "project_ids": ["superwings12"]}]}
            result = request(method, path, **kwargs)
            return {**result, "company_group_id": group_id} if path == "/api/me" else result
        self.bridge._request_json = grouped
        self.node._manual_projects_origin = "https://other.test"
        self.node._upload_group = {"id": "grp-" + "b" * 32, "name": "광주"}
        for artifact in ("source", "export"):
            context = self.ready(artifact)
            self.assertEqual(context["upload_group"], {"id": group_id, "name": "서울"})
            self.assertEqual(context["source_task_id"], self.source["task_id"])
            self.node._publish()
            self.assertEqual(self.node.get_parameter_value(target.UI)["upload_group"], context["upload_group"])
            self.assertNotIn("group_id", self.node._upload_metadata(context))

    def mounted_responses(self, prefix):
        """The server's broker_path mounts advertised URLs, as well as HTTP."""
        capability = copy.deepcopy(self.bridge.review_capabilities())
        capability["color_lut_upload"]["upload_path"] = prefix + "/api/v1/reviews/tasks/{source_task_id}/color-lut"
        original = self.bridge._request_json
        def request(method, path, **kwargs):
            result = copy.deepcopy(original(method, path, **kwargs))
            if "upload_path" in result:
                result["upload_path"] = prefix + "/api/v1/reviews/tasks/" + self.source["task_id"] + "/color-lut"
            return result
        self.bridge.review_capabilities = lambda: copy.deepcopy(capability)
        self.bridge._request_json = request

    def test_advertised_paths_accept_only_fixed_or_exact_gateway_mount(self):
        expected = "/api/v1/reviews/tasks/{source_task_id}/color-lut"
        for server in ("https://broker.test", "https://broker.test/gateway", "https://broker.test/Company/Gateway/"):
            prefix = urlsplit(server).path.rstrip("/")
            for accepted in {expected, prefix + expected}:
                self.assertTrue(target._advertised_api_path_matches(accepted, expected, server))
            for bad in (None, 1, {}, [], "https://broker.test" + prefix + expected,
                        "https://other.test" + expected, "//other.test" + expected,
                        "/other" + expected, "/gateway2" + expected, prefix + prefix + expected if prefix else "//" + expected,
                        expected + "?token=fixture", expected + "#fragment", expected + "/",
                        "/gateway/../gateway" + expected, "/%67ateway" + expected,
                        expected.replace("/tasks/", "/tasks//"), expected.replace("/api/", "/API/")):
                with self.subTest(server=server, path=bad):
                    self.assertFalse(target._advertised_api_path_matches(bad, expected, server))
        self.assertFalse(target._advertised_api_path_matches(expected, expected, "https://user:fixture@broker.test/gateway"))

    def test_bare_and_mounted_server_responses_prepare_same_shot(self):
        bare = self.ready()
        prefix = urlsplit(self.bridge.server_url).path
        self.mounted_responses(prefix)
        mounted = self.ready()
        for key in ("source_task_id", "project_id", "shot_name", "source_revision", "upload_id", "receipt_id"):
            self.assertEqual(mounted[key], bare[key])

    def test_untrusted_capability_and_eligibility_paths_block_upload(self):
        expected_cap = "/api/v1/reviews/tasks/{source_task_id}/color-lut"
        expected_item = "/api/v1/reviews/tasks/" + self.source["task_id"] + "/color-lut"
        cap = copy.deepcopy(self.bridge.review_capabilities())
        request = self.bridge._request_json
        for prefix, suffix in (("/other", ""), ("/gateway/gateway", ""), ("https://evil.test", ""),
                               ("https://broker.test/gateway", ""), ("/gateway", "?extra=1"), ("/gateway", "#fragment")):
            changed = copy.deepcopy(cap)
            changed["color_lut_upload"]["upload_path"] = prefix + expected_cap + suffix
            with self.subTest(stage="capability", prefix=prefix, suffix=suffix), \
                 mock.patch.object(self.bridge, "review_capabilities", return_value=changed):
                with self.assertRaises(ValueError):
                    self.ready()
            def bad_eligibility(method, path, **kwargs):
                result = copy.deepcopy(request(method, path, **kwargs))
                if "upload_path" in result:
                    result["upload_path"] = prefix + expected_item + suffix
                return result
            with self.subTest(stage="eligibility", prefix=prefix, suffix=suffix), \
                 mock.patch.object(self.bridge, "_request_json", side_effect=bad_eligibility):
                with self.assertRaises(ValueError):
                    self.ready()

    def test_registered_shot_uses_asset_library_name_not_task_title(self):
        context = self.ready()
        self.assertEqual(context["shot_name"], "e201s001c001__")
        self.assertEqual(context["source_task_id"], "job-offline-lut")
        self.assertTrue(self.node._upload_projection()["enabled"])

    def test_manual_group_destination_does_not_retarget_either_bound_upload(self):
        original_caps = self.bridge.review_capabilities()
        contexts = {artifact: self.ready(artifact) for artifact in ("source", "export")}
        state = self.node._hmb_color_lut_state
        state.update(manual_group_id="grp-" + "2" * 32, manual_project={"id":"katuri8","name":"까투리8"},
                     manual_episode="e999")
        caps = {**original_caps, "color_lut_manual_upload": {"group_destination": "group-v1"}}
        with mock.patch.object(self.bridge, "review_capabilities", return_value=caps):
            for artifact, prior in contexts.items():
                with self.subTest(artifact=artifact):
                    context = self.ready(artifact)
                    for field in ("upload_id", "receipt_id", "source_task_id", "project_id", "channel_uuid", "shot_uuid"):
                        self.assertEqual(context[field], prior[field])
                    metadata = self.node._upload_metadata(context)
                    self.assertEqual(metadata, self.node._upload_metadata(prior))
                    self.assertNotIn("group_id", metadata)
                    self.assertNotIn("episode", metadata)

    def test_bound_source_and_export_require_capability_and_shot_permission_for_client_media(self):
        caps = self.bridge.review_capabilities()
        get = self.bridge._request_json
        for cap, eligibility in ((None, None), ("client-v1", None), (None, "client-v1"),
                                 ("client-v1", "other"), ("client-v1", "client-v1")):
            caps["color_lut_upload"]["client_review_media"] = cap
            def request(method, path, **kwargs):
                value = get(method, path, **kwargs)
                if path.endswith("/color-lut"):
                    value["client_review_media"] = eligibility
                return value
            with self.subTest(cap=cap, eligibility=eligibility), \
                 mock.patch.object(self.bridge, "review_capabilities", return_value=caps), \
                 mock.patch.object(self.bridge, "_request_json", side_effect=request):
                for artifact in ("source", "export"):
                    with self.subTest(artifact=artifact):
                        context = self.ready(artifact)
                        expected = "client-v1" if cap == eligibility == "client-v1" else None
                        self.assertEqual(context.get("client_review_media"), expected)
                        if expected:
                            info = Path(context["path"]).stat()
                            self.assertEqual((context["st_dev"], context["st_ino"]), (info.st_dev, info.st_ino))

    def test_hierarchy_rename_keeps_captured_name_and_same_task_receipt(self):
        before = self.ready()
        routing_shot = self.asset._hmb_shot_routing_catalog()["shots"][0]
        routing_shot["name"] = "e201_s001c001-s002c001__"
        old_catalog = self.asset._hmb_shot_routing_catalog()
        old_catalog["shots"][0]["name"] = routing_shot["name"]
        self.asset._hmb_shot_routing_catalog = lambda: copy.deepcopy(old_catalog)
        after = self.ready()
        self.assertEqual(after["library_shot_name"], "e201_s001c001-s002c001__")
        self.assertEqual(after["shot_name"], "e201s001c001__")
        for key in ("source_task_id", "shot_uuid", "channel_uuid", "source_revision", "upload_id", "receipt_id"):
            self.assertEqual(after[key], before[key])
        self.assertEqual(self.node._upload_metadata(after), self.node._upload_metadata(before))

    def test_bound_grade_without_per_shot_media_capability_posts_only_the_graded_file(self):
        caps = self.bridge.review_capabilities()
        caps["color_lut_upload"]["client_review_media"] = "client-v1"
        with mock.patch.object(self.bridge, "review_capabilities", return_value=caps), \
             mock.patch.object(self.node, "_upload_request", side_effect=lambda context, **kw: self.acknowledgement(context)) as send, \
             mock.patch("_hmb_color_lut.make_review_media") as encode, \
             mock.patch.object(self.node, "_upload_review_media") as attach:
            self.ready("export")
            for event_id in ("publish-existing-grade", "repeat-existing-grade"):
                state = copy.deepcopy(self.node._hmb_color_lut_state)
                self.node._command({"id": event_id, "action": "export_upload", "state": state})
                self.fixture.drain()
            send.assert_called_once()
            encode.assert_not_called()
            attach.assert_not_called()
        context = send.call_args.args[0]
        self.assertEqual(context["artifact"], "export")
        self.assertNotIn("client_review_media", context)
        self.assertTrue(Path(context["path"]).samefile(self.root / "graded.mov"))
        self.assertEqual(target._read_upload_receipt(context["receipt_id"])["phase"], "complete")

    def test_invalid_captured_name_still_blocks_after_hierarchy_rename(self):
        original = self.bridge._request_json
        for value in (None, "", "bad\nname", "x" * 129):
            def invalid(method, path, _value=value, **kwargs):
                result = original(method, path, **kwargs)
                if path != "/api/me":
                    result["shot"]["name"] = _value
                return result
            with mock.patch.object(self.bridge, "_request_json", side_effect=invalid):
                with self.assertRaises(ValueError):
                    self.ready()

    def test_only_loader_removed_edges_duplicate_owner_and_other_project_block(self):
        state = copy.deepcopy(self.node._hmb_color_lut_state)
        with mock.patch.object(routing, "_incoming_connections", return_value=[]):
            with self.assertRaises(ValueError): self.node._prepare_upload_context(state)
        self.generator_sub.enabled = False
        with self.assertRaises(ValueError): self.node._prepare_upload_context(state)
        self.generator_sub.enabled = True
        with mock.patch.object(routing, "_same_flow_nodes", return_value=("private-flow", [self.node, self.asset, self.generator, self.asset])):
            with self.assertRaises(ValueError): self.node._prepare_upload_context(state)
        with mock.patch.object(review, "task_project", return_value={"project_id": "other"}):
            with self.assertRaises(ValueError): self.node._prepare_upload_context(state)
        self.node._hmb_color_lut_state["shot"] = target._shot_only()
        self.assertFalse(self.node._upload_projection()["enabled"])

    def test_foreign_source_instance_forged_result_and_changed_file_block(self):
        state = copy.deepcopy(self.node._hmb_color_lut_state)
        state["source"]["source_node_instance_id"] = "foreign"
        with self.assertRaises(ValueError): self.node._prepare_upload_context(state)
        state = copy.deepcopy(self.node._hmb_color_lut_state)
        state["result"]["path"] = str(self.root / "unrelated.mov")
        with self.assertRaises(ValueError): self.node._prepare_upload_context(state)
        Path(self.node._hmb_color_lut_state["result"]["path"]).write_bytes(b"changed")
        with self.assertRaises(ValueError): self.ready("export")

    def test_settings_change_disables_immediately_and_old_grade_never_uploads(self):
        self.ready()
        self.node._hmb_color_lut_state["settings"]["enabled"] = True
        self.node._hmb_color_lut_state["settings"]["exposure"] = .5
        self.assertFalse(self.node._upload_projection()["enabled"])
        with mock.patch.object(self.node, "_upload_request") as request:
            self.node._command({"id": "stale", "action": "upload_web", "state": copy.deepcopy(self.node._hmb_color_lut_state)})
            request.assert_not_called()

    def test_capability_absent_does_not_upload_and_button_stays_disabled(self):
        self.bridge.review_capabilities = lambda: {}
        self.node._schedule_upload_probe(); self.fixture.drain()
        self.assertFalse(self.node._upload_projection()["enabled"])
        self.assertIn("서버 업데이트", self.node._upload_projection()["reason"])

    def test_binding_edit_is_offline_then_picker_reads_once_and_waits_for_confirmation(self):
        state, _ = self.prepare_private_picker()
        self.bridge.review_capabilities()["color_lut_manual_upload"].pop("group_destination")
        with mock.patch.object(target, "_usage_bridge", return_value=self.bridge) as catalog, \
             mock.patch.object(self.bridge, "_request_json", wraps=self.bridge._request_json) as reads, \
             mock.patch.object(self.node, "_upload_retry_wait", return_value=True) as wait, \
             mock.patch.object(target, "_verified_export_hash", wraps=target._verified_export_hash) as hashed, \
             mock.patch.object(self.node, "_upload_request") as send, \
             mock.patch("_hmb_color_lut.export_timeline") as encode:
            self.node._hmb_post_registration_shot_discovery()
            self.fixture.apply(settings={"precision_version": 2, "enabled": True, "exposure": .5})
            self.fixture.drain()
            self.assertFalse(self.node._upload_picker_open)
            catalog.assert_not_called()
            reads.assert_not_called()
            hashed.assert_not_called()
            self.node._command({"id": "open-picker", "action": "refresh_upload_projects",
                                "state": copy.deepcopy(state)})
            self.fixture.drain()
            self.assertTrue(self.node._upload_picker_open)
            self.assertTrue(catalog.called)
            self.assertTrue(self.node._upload_projection()["enabled"])
            self.assertEqual([c.args[0] for c in reads.call_args_list if c.args[1].endswith("/color-lut")], ["GET"])
            self.assertTrue(all(c.args[0] == "GET" for c in reads.call_args_list))
            hashed.assert_called_once()
            wait.assert_not_called()
            send.assert_not_called()
            encode.assert_not_called()
            self.assertIsNone(self.node._web_upload_probe)

    def test_dismiss_from_check_notification_or_login_does_not_begin_another_read(self):
        def close(*_):
            if self.node._upload_picker_open:
                self.node._command(dict(id="close-" + step, action="dismiss_upload_picker", picker_id=step))
            return self.bridge

        def notify():
            if step == "publish" and self.node._web_upload["phase"] == "checking":
                close()

        for step in ("publish", "login"):
            with self.subTest(step=step), mock.patch.object(self.node, "_schedule_manual_projects"), \
                 mock.patch.object(self.node, "_publish", side_effect=notify), \
                 mock.patch.object(target, "_upload_bridge", side_effect=close) as login, \
                 mock.patch.object(self.bridge, "review_capabilities") as capabilities, \
                 mock.patch.object(self.bridge, "_request_json") as get:
                self.node._command(dict(id="open-" + step, action="refresh_upload_projects",
                                        picker_open=True, picker_id=step))
                self.fixture.drain()
                self.assertFalse(self.node._upload_picker_open)
                self.assertEqual(login.call_count, int(step == "login"))
                capabilities.assert_not_called()
                get.assert_not_called()
                self.assertEqual(self.node._upload_projection()["phase"], "idle")

    def test_source_rejected_in_picker_never_commits_cut_or_dispatches(self):
        state = self.node._hmb_color_lut_state
        target._cut_update(state, target._cut_entry(state["source"], state["shot"]), primary=True)
        with mock.patch.object(self.node, "_schedule_manual_projects"), \
             mock.patch.object(self.generator, "_hmb_generated_video_source_snapshot", return_value={}), \
             mock.patch.object(self.node, "_run_command") as encode, \
             mock.patch.object(self.node, "_upload_request") as send:
            self.node._command(dict(id="open", action="refresh_upload_projects", picker_open=True, picker_id="draft"))
            self.fixture.drain()
            view = self.node._upload_projection()
            self.assertEqual(view["phase"], "unavailable")
            self.assertIn("Generator", view["reason"])
            # A delayed click from the prior ready display must fail before the edit is applied.
            self.node._command(dict(id="confirm", action="export_upload", picker_id="draft", cut_scope="all",
                                    cut_name="rejected", state=copy.deepcopy(state)))
            self.fixture.drain()
            self.assertFalse(state.get("cut_render"))
            self.assertEqual(state["status"]["message"], view["reason"])
            self.assertEqual(state["status"]["upload_stage"], "eligibility")
            self.assertTrue(self.node.publish_update_to_parameter.call_args.args[1]["web_upload"]["source_blocked"])
            encode.assert_not_called()
            send.assert_not_called()
        with mock.patch.object(self.node, "_schedule_manual_projects"), mock.patch.object(self.node, "_upload_request") as send:
            self.node._command(dict(id="retry", action="refresh_upload_projects", picker_open=True, picker_id="next"))
            self.fixture.drain()
            published = self.node.publish_update_to_parameter.call_args.args[1]
            self.assertEqual(published["web_upload"]["phase"], "ready")
            self.assertNotIn("source_blocked", published["web_upload"])
            self.assertNotIn("upload_stage", published["status"])
            send.assert_not_called()

    def test_repeat_error_after_confirmation_always_reports_current_revision(self):
        state = self.node._hmb_color_lut_state
        target._cut_update(state, target._cut_entry(state["source"], state["shot"]), primary=True)
        self.assertFalse(state["audio_mix"]["enabled"])
        with mock.patch.object(self.node, "_run_command") as encode, \
             mock.patch.object(self.node, "_upload_request") as send:
            for i in range(2):
                self.ready()
                self.node.publish_update_to_parameter.reset_mock()
                authored = copy.deepcopy(state)
                authored["revision"] += 1
                with mock.patch.object(self.generator, "_hmb_generated_video_source_snapshot", return_value={}):
                    self.node._command(dict(id=f"changed-{i}", action="export_upload", cut_scope="all",
                                            cut_name="current", state=authored))
                self.fixture.drain()
                self.node.publish_update_to_parameter.assert_called()
                published = self.node.publish_update_to_parameter.call_args.args[1]
                self.assertGreaterEqual(published["revision"], authored["revision"])
                self.assertEqual(published["status"]["phase"], "error")
                self.assertIn("Generator", published["status"]["message"])
                self.assertEqual(published["status"]["upload_stage"], "source")
                self.assertNotIn("upload_operation", published)
            encode.assert_not_called()
            send.assert_not_called()

    def test_auth_refusal_blocks_confirmation_before_encode_and_allows_reopen(self):
        from _hmb_broker_transport import _BrokerAuthenticationError
        state = self.node._hmb_color_lut_state
        target._cut_update(state, target._cut_entry(state["source"], state["shot"]), primary=True)
        refusals = (HTTPError(self.bridge.server_url, 401, "secret", None, None),
                    HTTPError(self.bridge.server_url, 403, "secret", None, None),
                    _BrokerAuthenticationError("secret"), target._UploadLoginRequired("로그인이 필요합니다."))
        with mock.patch.object(self.node, "_schedule_manual_projects"), \
             mock.patch.object(self.node, "_run_command") as encode, \
             mock.patch.object(self.node, "_upload_request") as send:
            for index, error in enumerate(refusals):
                pid = str(index)
                with self.subTest(error=type(error)), \
                     mock.patch.object(self.bridge, "review_capabilities", side_effect=error) as check:
                    self.node._command(dict(id="open-" + pid, action="refresh_upload_projects",
                                            picker_id=pid, picker_open=True))
                    self.fixture.drain()
                    view = self.node._upload_projection()
                    self.assertEqual(view["phase"], "auth_required")
                    self.assertFalse(view["enabled"])
                    self.assertNotIn("secret", view["reason"])
                    for action in ("export_upload", "upload_web"):
                        self.node._command(dict(id=action + pid, action=action, picker_id=pid, cut_scope="all",
                                                cut_name="another-shot", state=copy.deepcopy(state)))
                    self.fixture.drain()
                    encode.assert_not_called()
                    send.assert_not_called()
                    check.assert_called_once()
                    self.assertFalse(state.get("cut_render"))
                    self.node._command(dict(id="close-" + pid, action="dismiss_upload_picker", picker_id=pid))
            self.node._command(dict(id="reopen", action="refresh_upload_projects", picker_id="next", picker_open=True))
            self.fixture.drain()
            self.assertEqual(self.node._upload_projection()["phase"], "ready")
            encode.assert_not_called()
            send.assert_not_called()

    def test_bound_eligibility_can_take_twenty_seconds_without_second_request(self):
        """The observed 19.937 s response must fit one GET, with a live delayed indicator."""
        original = self.bridge._request_json
        query = f"/api/v1/reviews/tasks/{self.source['task_id']}/color-lut"
        observed = []
        state = self.node._hmb_color_lut_state
        target._cut_update(state, target._cut_entry(state["source"], state["shot"]), primary=True)
        before = {k: copy.deepcopy(state[k]) for k in ("shot", "source", "settings", "timeline", "result")}

        def slow(method, path, **kwargs):
            if path == query:
                observed.append(self.node._upload_projection())
                # Advance the warning clock only. No real sleep or network request.
                timer.call_args.args[1]()
                observed.append(self.node._upload_projection())
                if kwargs["timeout"] < 19.937:
                    raise TimeoutError("short read deadline")
            return original(method, path, **kwargs)

        with mock.patch.object(target, "Timer") as timer, \
             mock.patch.object(self.bridge, "_request_json", side_effect=slow) as reads, \
             mock.patch.object(self.node, "_upload_request") as send:
            self.node._schedule_upload_probe()
            self.fixture.drain()
            send.assert_not_called()
        self.assertEqual([(c.args[0], c.kwargs["timeout"]) for c in reads.call_args_list if c.args[1] == query],
                         [("GET", 45)])
        self.assertTrue(all(c.args[0] == "GET" and c.kwargs["payload"] is None for c in reads.call_args_list))
        self.assertEqual(timer.call_args.args[0], 5)
        timer.return_value.start.assert_called_once()
        timer.return_value.cancel.assert_called_once()
        self.assertEqual([(v["phase"], v["enabled"]) for v in observed],
                         [("checking", False), ("delayed", False)])
        self.assertEqual(self.node._upload_projection()["phase"], "ready")
        self.assertTrue(self.node._upload_projection()["enabled"])
        self.assertEqual({k: state[k] for k in before}, before)

    def test_bound_timeout_recovers_with_read_only_probe_and_no_new_edit(self):
        from _hmb_broker_transport import _BrokerUnavailableError
        original = self.bridge._request_json
        observed, attempts = [], []
        self.node._upload_picker_open = True

        def timeout_once(method, path, **kwargs):
            if path.endswith("/color-lut"):
                attempts.append((method, kwargs["timeout"]))
                if len(attempts) == 1:
                    # Match both the transport wrapper and urllib's nested timeout.
                    raise _BrokerUnavailableError("broker detail") from URLError(TimeoutError("socket detail"))
            return original(method, path, **kwargs)

        def retry(delay):
            view = self.node._upload_projection()
            observed.append((delay, view["phase"], view["enabled"]))
            self.assertNotIn("detail", view["reason"])
            return len(observed) >= 2

        with mock.patch.object(self.bridge, "_request_json", side_effect=timeout_once), \
             mock.patch.object(self.node, "_upload_retry_wait", side_effect=retry), \
             mock.patch.object(self.node, "_upload_request") as send, \
             mock.patch.object(target, "_verified_export_hash", wraps=target._verified_export_hash) as hashed:
            self.node._schedule_upload_probe()
            self.fixture.drain()
            send.assert_not_called()
            self.assertEqual(hashed.call_count, 1)
        self.assertEqual(observed, [(5, "delayed", False)])
        self.assertEqual(self.node._upload_projection()["phase"], "ready")
        self.assertTrue(self.node._upload_projection()["enabled"])
        self.assertEqual(attempts, [("GET", 45), ("GET", 45)])

    def test_slow_eligibility_cannot_reenable_a_different_shot(self):
        original = self.bridge._request_json
        state = self.node._hmb_color_lut_state
        observed = []

        def switched(method, path, **kwargs):
            if path.endswith("/color-lut"):
                state["shot"] = copy.deepcopy(SHOT_B)
                state["settings"]["exposure"] = .25
                timer.call_args.args[1]()
                observed.append(self.node._upload_projection())
            return original(method, path, **kwargs)

        with mock.patch.object(target, "Timer") as timer, \
             mock.patch.object(self.bridge, "_request_json", side_effect=switched), \
             mock.patch.object(self.node, "_upload_request") as send:
            self.node._schedule_upload_probe()
            self.fixture.drain()
            send.assert_not_called()
        self.assertEqual(len(observed), 1)
        for view in (observed[0], self.node._upload_projection()):
            self.assertFalse(view["enabled"])
            self.assertNotIn(view["phase"], ("delayed", "ready"))
        self.assertEqual(state["shot"], SHOT_B)
        self.assertEqual(state["settings"]["exposure"], .25)

    def test_new_cut_name_cannot_bypass_pending_or_offline_readiness(self):
        state = self.node._hmb_color_lut_state
        target._cut_update(state, target._cut_entry(state["source"], state["shot"]), primary=True)
        self.assertTrue(state["timeline"])
        before = copy.deepcopy(state["timeline"])
        self.ready()
        # A new name changes the readiness stamp. Reject before capturing it.
        for phase in ("checking", "delayed", "offline"):
            with self.subTest(phase=phase), \
                 mock.patch("_hmb_color_lut.export_timeline") as encode, \
                 mock.patch.object(self.node, "_upload_request") as send:
                self.node._web_upload = {"enabled": False, "phase": phase, "reason": "waiting for Broker"}
                self.assertEqual(self.node._upload_projection()["phase"], phase)
                self.node._command({"id": "blocked-" + phase, "action": "export_upload", "cut_scope": "all",
                                    "cut_name": "new-cut-" + phase, "state": copy.deepcopy(state)})
                self.fixture.drain()
                encode.assert_not_called()
                send.assert_not_called()
                self.assertEqual(state["timeline"], before)
                self.assertFalse(state.get("cut_render"))
                self.assertEqual(self.node._upload_projection()["phase"], phase)

    def test_disconnected_picker_stops_after_two_retries_without_post(self):
        self.node._upload_picker_open = True
        calls = []
        def disconnected(delay):
            view = self.node._upload_projection()
            calls.append((delay, view["phase"], view["enabled"]))
            return len(calls) > 2  # Fail boundedly if periodic polling returns.
        with mock.patch.object(self.node, "_upload_retry_wait", side_effect=disconnected), \
             mock.patch.object(self.bridge, "review_capabilities", side_effect=ConnectionRefusedError()) as capability, \
             mock.patch.object(self.node, "_upload_request") as request:
            self.node._schedule_upload_probe()
            self.node._schedule_upload_probe()
            self.assertEqual(len(ControlledThread.pending), 1)
            self.fixture.drain()
            # A routing echo cannot restart the exhausted retry budget.
            self.node._schedule_upload_probe()
            self.fixture.drain()
            request.assert_not_called()
        self.assertEqual(calls, [(5, "offline", False), (10, "offline", False)])
        self.assertEqual(capability.call_count, 3)
        self.assertFalse(self.node._upload_projection()["enabled"])
        self.assertIsNone(self.node._web_upload_probe)

    def test_reopen_does_not_wait_on_or_lose_new_read_to_cancelled_probe(self):
        self.node._upload_picker_open = True
        self.node._schedule_upload_probe()
        first = self.node._web_upload_probe
        self.node._command({"id": "close-first", "action": "dismiss_upload_picker"})
        self.node._upload_picker_open = True
        self.node._schedule_upload_probe()
        second = self.node._web_upload_probe
        self.assertIsNotNone(second)
        self.assertIsNot(first, second)
        with mock.patch.object(self.bridge, "review_capabilities", wraps=self.bridge.review_capabilities) as check:
            first.run()
            self.assertIs(second, self.node._web_upload_probe)
            check.assert_not_called()
            self.fixture.drain()
            self.assertEqual(check.call_count, 1)
        self.assertEqual(self.node._upload_projection()["phase"], "ready")

    def test_dismiss_during_eligibility_discards_late_reply_and_timer(self):
        original = self.bridge._request_json
        seen = []
        self.node._upload_picker_open = True
        def dismiss(method, path, **kwargs):
            if path.endswith("/color-lut"):
                self.node._command({"id": "close-picker", "action": "dismiss_upload_picker"})
                timer.call_args.args[1]()
                seen.append(self.node._upload_projection())
            return original(method, path, **kwargs)

        with mock.patch.object(target, "Timer") as timer, \
             mock.patch.object(self.bridge, "_request_json", side_effect=dismiss), \
             mock.patch.object(self.node, "_upload_retry_wait", return_value=True) as wait, \
             mock.patch.object(self.node, "_upload_request") as send:
            self.node._schedule_upload_probe()
            self.fixture.drain()
            send.assert_not_called()
            wait.assert_not_called()
        self.assertFalse(self.node._upload_picker_open)
        self.assertEqual(len(seen), 1)
        for view in (seen[0], self.node._upload_projection()):
            self.assertFalse(view["enabled"])
            self.assertNotIn(view["phase"], ("checking", "delayed", "ready"))

    def test_duplicate_click_and_completed_reopen_never_submit_twice(self):
        self.ready()
        with mock.patch.object(self.node, "_upload_request", side_effect=lambda context, **_kw: self.acknowledgement(context)) as request:
            state = copy.deepcopy(self.node._hmb_color_lut_state)
            self.node._command({"id": "click-one", "action": "upload_web", "state": state})
            self.node._command({"id": "click-two", "action": "upload_web", "state": state})
            self.fixture.drain()
            self.assertEqual(request.call_count, 1)
            self.assertFalse(self.node._upload_projection()["enabled"])
            self.node._web_upload_probe_key = ""
            self.node._web_upload_context = {}
            self.node._schedule_upload_probe(); self.fixture.drain()
            self.assertEqual(self.node._web_upload["phase"], "complete")
            self.assertFalse(self.node._upload_projection()["enabled"])
            self.assertEqual(self.node._upload_projection()["published_shot"]["shot_uuid"], self.source["shot_uuid"])

    def test_check_requires_matching_web_receipt_even_after_export_or_switch(self):
        context = self.ready(artifact="export")
        self.assertNotIn("published_shot", self.node._upload_projection())
        original = copy.deepcopy(self.node._hmb_color_lut_state)
        durable = {"metadata": self.node._upload_metadata(context)}
        self.node._complete_web_upload(context, self.acknowledgement(context), durable)
        self.assertEqual(self.node._upload_projection()["published_shot"],
                         {key: context[key] for key in ("channel_uuid", "shot_uuid")})
        # An existing export receipt survives a fresh readiness probe of the original.
        self.node._web_upload_context = {}
        self.node._web_upload_probe_key = ""
        self.node._schedule_upload_probe()
        self.fixture.drain()
        self.assertIn("published_shot", self.node._upload_projection())
        projection_state = self.node._hmb_color_lut_state
        for key, value in (("shot", {}), ("shot", {**original["shot"], "shot_uuid": "other-shot"}),
                           ("status", {"phase":"error"}), ("status", {"phase":"exporting"}),
                           ("source", {**original["source"], "result_revision": "another-result"})):
            previous = projection_state[key]
            projection_state[key] = value
            try:
                self.assertNotIn("published_shot", self.node._upload_projection())
            finally:
                projection_state[key] = previous
        receipt = target._read_upload_receipt(context["receipt_id"])
        for invalid in ({**receipt, "phase": "pending"}, {**receipt, "publication_stamp":"stale"},
                        {**receipt, "response": {**receipt["response"], "sha256": "f" * 64}},
                        {**receipt, "metadata": {**receipt["metadata"], "source_revision":"older"}}):
            self.assertFalse(target._confirmed_publication(context, invalid))

    def test_uncertain_upload_only_retrieves_same_identity_after_reopen(self):
        self.ready()
        with mock.patch.object(self.node, "_upload_request", side_effect=TimeoutError("offline fixture")) as request:
            self.node._command({"id": "uncertain", "action": "upload_web", "state": copy.deepcopy(self.node._hmb_color_lut_state)})
            self.fixture.drain()
            self.assertFalse(request.call_args.kwargs["retrieve"])
        self.assertEqual(self.node._web_upload["phase"], "unknown")
        with mock.patch.object(self.node, "_upload_request", side_effect=lambda context, **_kw: self.acknowledgement(context)) as request:
            self.node._command({"id": "retrieve-same", "action": "upload_web", "state": copy.deepcopy(self.node._hmb_color_lut_state)})
            self.fixture.drain()
            self.assertTrue(request.call_args.kwargs["retrieve"])
            self.assertEqual(request.call_count, 1)

    def test_upload_auth_error_is_explained_and_same_id_is_retrieved(self):
        context = self.ready()
        failure = HTTPError("https://broker.invalid/private?token=must-not-appear", 401, "fixture", {}, None)
        with mock.patch.object(self.node, "_upload_request", side_effect=failure) as request:
            self.node._command({"id": "auth-unknown", "action": "upload_web", "state": copy.deepcopy(self.node._hmb_color_lut_state)})
            self.fixture.drain()
            self.assertFalse(request.call_args.kwargs["retrieve"])
        self.assertEqual(self.node._web_upload["phase"], "unknown")
        self.assertIn("로그인이 만료", self.node._web_upload["reason"])
        self.assertNotIn("must-not-appear", self.node._web_upload["reason"])
        with mock.patch.object(self.node, "_upload_request", side_effect=lambda actual, **_kw: self.acknowledgement(actual)) as request:
            self.node._command({"id": "auth-retrieve", "action": "upload_web", "state": copy.deepcopy(self.node._hmb_color_lut_state)})
            self.fixture.drain()
            self.assertTrue(request.call_args.kwargs["retrieve"])
            self.assertEqual(request.call_args.args[0]["upload_id"], context["upload_id"])

    def test_unknown_upload_diagnostics_do_not_expose_exception_text(self):
        from _hmb_broker_transport import _BrokerAuthenticationError, _BrokerUnavailableError
        cases = ((HTTPError("https://secret.invalid", 403, "secret", {}, None), "권한"),
                 (HTTPError("https://secret.invalid", 503, "secret", {}, None), "서버 오류"),
                 (HTTPError("https://secret.invalid", 404, "secret", {}, None), "HTTP 404"),
                 (URLError("secret"), "연결"), (TimeoutError("secret"), "시간"),
                 (_BrokerAuthenticationError("secret", status_code=None), "로그인이 필요"),
                 (_BrokerUnavailableError("secret", status_code=None), "연결"))
        for error, expected in cases:
            with self.subTest(error=type(error).__name__, code=getattr(error, "code", None)):
                reason = target._unknown_upload_reason(error)
                self.assertIn(expected, reason)
                self.assertIn("상태 확인은 파일을 전송하지 않습니다", reason)
                self.assertNotIn("secret", reason)

    def test_confirmed_absent_allows_only_next_click_retry_with_frozen_metadata(self):
        self.ready()
        original_node_id = self.node._web_node_id
        def click(identity):
            self.node._command({"id": identity, "action": "upload_web", "state": copy.deepcopy(self.node._hmb_color_lut_state)})
            self.fixture.drain()
        with mock.patch.object(self.node, "_upload_request", side_effect=TimeoutError()):
            click("unknown-first")
        self.node._web_node_id = "c" * 32  # Save-copy/reopen never changes frozen retry metadata.
        class Absent(Exception):
            status_code = 404
        with mock.patch.object(self.node, "_upload_request", side_effect=Absent()) as request:
            click("check-existing")
            self.assertTrue(request.call_args.kwargs["retrieve"])
        self.assertEqual(self.node._web_upload["phase"], "absent")
        with mock.patch.object(self.node, "_upload_request", side_effect=lambda context, **_kw: self.acknowledgement(context)) as request:
            click("explicit-retry")
            self.assertFalse(request.call_args.kwargs["retrieve"])
            self.assertEqual(request.call_args.args[0]["frozen_metadata"]["color_lut_node_id"], original_node_id)
            self.assertEqual(request.call_count, 1)

    def test_delayed_command_and_delete_never_publish_other_shot(self):
        self.ready()
        old = copy.deepcopy(self.node._hmb_color_lut_state)
        self.node._hmb_color_lut_state["shot"] = copy.deepcopy(SHOT_B)
        with mock.patch.object(self.node, "_upload_request") as request:
            self.node._command({"id": "late", "action": "upload_web", "state": old})
            self.fixture.drain(); request.assert_not_called()
        self.node._hmb_color_lut_state = old
        self.ready()
        with mock.patch.object(self.node, "_upload_request") as request:
            self.node._command({"id": "deleted", "action": "upload_web", "state": old})
            self.node.after_node_deleted(); self.fixture.drain(); request.assert_not_called()

    def test_publish_and_slider_invalidation_do_not_hash_probe_query_or_compile(self):
        self.ready()
        with mock.patch.object(self.node, "_upload_graph_context", side_effect=AssertionError("UI graph scan")), \
             mock.patch.object(target, "_file_digest", side_effect=AssertionError("UI file hash")), \
             mock.patch.object(target, "_upload_bridge", side_effect=AssertionError("UI network")):
            for step in range(100):
                self.node._hmb_color_lut_state["settings"]["exposure"] = step / 40
                self.node._publish()
            self.assertFalse(self.node._upload_projection()["enabled"])

    def test_wire_contract_streams_file_without_paths_names_or_owner_overrides(self):
        self.assert_wire_contract("source")

    def test_graded_mov_upload_streams_quicktime_bytes_and_mov_metadata(self):
        self.assert_wire_contract("export")

    def assert_wire_contract(self, artifact):
        self.mounted_responses(urlsplit(self.bridge.server_url).path)
        context = self.ready(artifact)
        captured = {}
        class Response:
            def __enter__(self): return self
            def __exit__(self, *_args): pass
        def send(request, **_kwargs):
            captured["request"] = request
            captured["body"] = b"".join(request.data)
            return Response()
        self.bridge._load_access_token = lambda: "offline-token"
        self.bridge._opener = types.SimpleNamespace(open=send)
        fake_transport = types.ModuleType("_hmb_broker_transport")
        fake_transport._broker_require_exact_response_url = lambda *_args: None
        fake_transport._broker_read_json = lambda *_args, **_kwargs: self.acknowledgement(context)
        cancel = threading.Event()
        with mock.patch.dict(sys.modules, {"_hmb_broker_transport": fake_transport}), \
                mock.patch.object(self.node, "_upload_stage", wraps=self.node._upload_stage) as report:
            self.node._upload_request(context, retrieve=False, cancel=cancel)
            report.assert_called_once_with(cancel, "publishing")
        request, body = captured["request"], captured["body"]
        self.assertEqual(request.full_url, self.bridge.server_url + "/api/v1/reviews/tasks/" + self.source["task_id"] + "/color-lut")
        self.assertEqual(int(request.get_header("Content-length")), len(body))
        self.assertEqual(request.get_header("Idempotency-key"), context["upload_id"])
        metadata = json.loads(body.split(b"\r\n\r\n", 1)[1].split(b"\r\n--", 1)[0])
        self.assertEqual(set(metadata), {"schema", "version", "source_task_id", "source_revision", "channel_uuid", "shot_uuid", "workflow_id", "generator_node_id", "color_lut_node_id", "export_sha256", "export_bytes", "output_format", "settings_sha256"})
        self.assertNotIn(str(self.root).encode(), body)
        suffix = "mov"
        self.assertEqual(metadata["output_format"], suffix)
        self.assertIn(f'filename="color-lut.{suffix}"'.encode(), body)
        self.assertIn(b"Content-Type: video/quicktime", body)
        self.assertIn(Path(context["path"]).read_bytes(), body)
        if artifact == "source":
            self.assertNotIn(self.fixture.graded_bytes, body)
        expected = __import__("hashlib").sha256("\n".join(("hmb-color-lut-upload-v1", context["source_task_id"], context["sha256"], context["settings_sha256"], context["shot_uuid"])).encode()).hexdigest()
        self.assertEqual(context["upload_id"], expected)


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ColorLUTUploadRegression))
    raise SystemExit(not result.wasSuccessful())
