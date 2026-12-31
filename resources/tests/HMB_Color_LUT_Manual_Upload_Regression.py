"""Only destination/filename, byte transport and same-operation recovery; no live service."""
from __future__ import annotations
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import types
import unittest
from unittest import mock
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).parent)]
import HMB_Color_LUT_Node_Regression as fixture
import HMBColorLUTLibrary as target
import _hmb_broker_config as config
import _hmb_shot_routing as routing

ORIGIN = "https://broker.test/GripTapeServer"
PROJECTS = [{"id": "superwings12", "name": "슈퍼윙즈12"}, {"id": "katuri8", "name": "까투리8"}]


class BoundPickerCGTRegression(unittest.TestCase):
    """The authenticated shot list belongs to one open dialog, never to a workflow."""

    def setUp(self):
        self.fixture = fixture.ColorLUTNodeRegression()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.node = self.fixture.node
        self.catalog = self.enterContext(mock.patch("_hmb_cgt.catalog"))
        self.enterContext(mock.patch.object(self.node, "_schedule_manual_projects"))
        self.enterContext(mock.patch.object(self.node, "_schedule_upload_probe"))
        self.node._hmb_follow_image_asset_project(PROJECTS[0])
        self.node._switch(dict(fixture.SHOT_B, name="e210_s219c001-s220c001-s221c001-s222c001__"))
        self.node._hmb_color_lut_state["source"] = self.fixture.source(shot=fixture.SHOT_B)
        self.node.publish_update_to_parameter.reset_mock()

    @staticmethod
    def snapshot(episode="e210", **changes):
        row = dict(source_name=episode + "s219c001__", episode=episode,
                   artist="Test artist", status="Work", task_id="private-task")
        return {**dict(schema="hmb-cgt-own-tasks", version=1, status="ready", can_bind=True,
                       account_id="private-account", tls_verified=True, hostname_verified=True,
                       project={"id": "private-id", "entity": "superwings12", "database": "private-db"},
                       tasks=[row], truncated=False), **changes}

    def command(self, picker, action="refresh_upload_projects"):
        self.node._command(dict(id=f"{picker}-{len(self.node._seen_commands)}", action=action,
                                picker_id=picker, picker_open=action == "refresh_upload_projects"))

    def updates(self):
        return [call.args[1] for call in self.node.publish_update_to_parameter.call_args_list
                if call.args[0] == target.UI]

    def test_open_reads_all_assigned_episodes_and_keeps_cgt_out_of_saved_state(self):
        snapshot = self.snapshot()
        snapshot["tasks"].extend(self.snapshot("e209")["tasks"])
        self.catalog.return_value = snapshot
        self.node._publish()
        self.fixture.drain()
        self.catalog.assert_not_called()
        self.command("first")
        self.fixture.drain()
        self.catalog.assert_called_once_with("superwings12", cancel=mock.ANY)
        self.node._publish()  # An unrelated host update must not lose the response.
        view = self.updates()[-1]
        self.assertEqual(view["cgt_shots_picker_id"], "first")
        self.assertEqual(view["cgt_shots_status"], "ready")
        self.assertEqual(sorted(view["cgt_episodes"]), ["e209", "e210"])
        self.assertCountEqual(view["cgt_shots"], [
            dict(name=ep + "s219c001__", artist="Test artist", status="Work", episode=ep)
            for ep in ("e209", "e210")])
        self.assertNotIn("private-", json.dumps(view))
        for saved in (self.node.get_parameter_value(target.UI), self.node._hmb_color_lut_state):
            self.assertFalse(any(key.startswith("cgt_") for key in saved))
            self.assertNotIn("Test artist", json.dumps(saved))
        self.command("first", "dismiss_upload_picker")
        self.node._publish()
        self.assertFalse(any(key.startswith("cgt_") for key in self.updates()[-1]))

    def test_retry_distinguishes_unavailable_empty_and_truncated(self):
        self.catalog.side_effect = [self.snapshot(status="LOGIN_REQUIRED"), self.snapshot(tasks=[]),
                                    self.snapshot(truncated=True), self.snapshot()]
        for i, status in enumerate(("unavailable", "empty", "truncated", "ready")):
            with self.subTest(status=status):
                self.command("retry", "refresh_cut_jobs" if i else "refresh_upload_projects")
                self.fixture.drain()
                view = self.updates()[-1]
                self.assertEqual(view["cgt_shots_status"], status)
                self.assertEqual(len(view["cgt_shots"]), int(i >= 2))
        self.assertEqual(self.catalog.call_count, 4)

    def test_reopened_picker_discards_old_response_even_for_same_shot(self):
        def delayed(project, cancel):
            if jobs.call_count == 1:
                self.command("new")
                self.fixture.drain()  # The new response wins even if the old reader ignores cancellation.
                self.assertTrue(cancel.is_set())
                episode = "e209"
            else:
                episode = "e210"
            return dict(cgt_shots_status="ready", cgt_episodes=[episode],
                        cgt_shots=[dict(name=episode + "s219c001__", artist="Test", status="Work", episode=episode)])

        with mock.patch.object(target, "_lut_cgt_shots", side_effect=delayed) as jobs:
            self.command("old")
            self.fixture.drain()
            self.command("old", "refresh_cut_jobs")
            self.fixture.drain()
            self.assertEqual(jobs.call_count, 2)
        self.assertNotIn("e209s219c001__", json.dumps(self.updates()))
        self.assertEqual(self.updates()[-1]["cgt_shots_picker_id"], "new")
        self.assertEqual(self.updates()[-1]["cgt_episodes"], ["e210"])

    def test_my_box_ignores_cgt_refresh_after_leaving_bound_shot(self):
        self.catalog.return_value = self.snapshot()
        self.command("bound")
        self.fixture.drain()
        self.catalog.assert_called_once()
        self.node._hmb_color_lut_state["manual_project"] = {"id": "my-box", "name": "My Box"}
        self.node._switch(target._shot_only())
        self.node.publish_update_to_parameter.reset_mock()
        self.command("personal")
        self.command("personal", "refresh_cut_jobs")
        self.fixture.drain()
        self.node._publish()
        self.catalog.assert_called_once()
        self.assertNotIn("Test artist", json.dumps(self.updates()))
        self.assertEqual(self.updates()[-1]["project_id"], "my-box")

    def test_unverified_catalog_never_exposes_tasks(self):
        for changes in ({"account_id": ""}, {"can_bind": False}, {"tls_verified": False},
                        {"hostname_verified": False}, {"project": {"id": "other", "entity": "katuri8"}}):
            with self.subTest(changes=changes):
                self.catalog.return_value = self.snapshot(**changes)
                result = target._lut_cgt_shots("superwings12", threading.Event())
                self.assertEqual(result["cgt_shots_status"], "unavailable")
                self.assertEqual(result["cgt_shots"], [])
                self.assertEqual(result["cgt_episodes"], [])


class ManualLUTRegression(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture.ColorLUTNodeRegression(); self.fixture.setUp(); self.addCleanup(self.fixture.doCleanups)
        self.node, self.root = self.fixture.node, self.fixture.root
        self.cap = {"schema": target.COLOR_LUT_MANUAL_UPLOAD_SCHEMA, "version": 1, "enabled": True,
                    "display_name": "HMB Color LUT", "max_bytes": 1048576,
                    "upload_path": target.COLOR_LUT_MANUAL_UPLOAD_PATH,
                    "status_path": target.COLOR_LUT_MANUAL_UPLOAD_PATH + "/{idempotency_key}",
                    "projects_path": target.COLOR_LUT_MANUAL_UPLOAD_PATH + "/projects"}
        self.bridge = types.SimpleNamespace(server_url=ORIGIN, review_capabilities=lambda: {"color_lut_manual_upload": copy.deepcopy(self.cap)},
                                            _request_json=self.request)
        for patch in [mock.patch.object(config, "load_broker_base_url", return_value=ORIGIN),
                      mock.patch("_hmb_cgt.catalog", return_value={"status": "LOGIN_REQUIRED"}),
                      mock.patch.object(target, "_upload_bridge", return_value=self.bridge),
                      mock.patch.object(target, "_usage_bridge", return_value=self.bridge),
                      mock.patch.object(target, "_upload_receipt_path", side_effect=lambda key: self.root / "receipts" / (key + ".json")),
                      mock.patch.object(routing, "_same_flow_nodes", return_value=("fixture-flow", [self.node])),
                      mock.patch.object(self.node, "_upload_retry_wait", return_value=True)]:
            patch.start(); self.addCleanup(patch.stop)
        self.node._manual_projects, self.node._manual_projects_origin = copy.deepcopy(PROJECTS), ORIGIN
        self.fixture.graded_bytes = fixture.upload_fixture_bytes("blue")
        original = self.root / "11-12.mov"
        original.write_bytes(fixture.upload_fixture_bytes())
        self.node._queue_source({"path": str(original)}); self.fixture.drain()
        self.choose("superwings12")
        self.export_proof()

    def request(self, method, path, **kwargs):
        self.assertEqual(method, "GET")
        if path == "/api/me": return {"id": "fixture-owner"}
        if path == target.COLOR_LUT_MANUAL_UPLOAD_PATH + "/projects":
            return {"schema": "hmb-color-lut-manual-projects", "version": 1,
                    "projects": [{"project_id": p["id"], "project_name": p["name"]} for p in PROJECTS]}
        raise AssertionError(path)

    def test_close_before_project_episode_or_cgt_worker_avoids_login(self):
        self.node._upload_group_status = "confirmed"
        self.node._upload_group = {"id": "ungrouped", "name": "test"}
        with mock.patch.object(target, "_usage_bridge") as bridge, \
             mock.patch.object(target, "_upload_bridge") as probe, \
             mock.patch.object(target, "_lut_cgt_shots") as cgt:
            for n in range(5):
                for action in ("refresh_upload_projects", "refresh_upload_episodes", "refresh_cut_jobs", "dismiss_upload_picker"):
                    self.node._command(dict(id=f"{action}-{n}", action=action, picker_id=str(n),
                                            picker_open=action == "refresh_upload_projects"))
            self.fixture.drain()
            bridge.assert_not_called()
            probe.assert_not_called()
            cgt.assert_not_called()
            self.assertFalse(self.node._upload_picker_open)

    def test_catalog_dismiss_during_configuration_or_login_blocks_followup(self):
        for step in ("configuration", "login"):
            def close(*_):
                self.node._command(dict(id="close-" + step, action="dismiss_upload_picker", picker_id=step))
                return ORIGIN if step == "configuration" else self.bridge

            with self.subTest(step=step), mock.patch.object(self.node, "_publish"), \
                 mock.patch.object(config, "load_broker_base_url", side_effect=close if step == "configuration" else None,
                                   return_value=ORIGIN), \
                 mock.patch.object(target, "_usage_bridge", side_effect=close) as login, \
                 mock.patch.object(self.bridge, "review_capabilities") as check:
                self.node._command(dict(id="open-" + step, action="refresh_upload_projects",
                                        picker_id=step, picker_open=True))
                self.fixture.drain()
                self.assertEqual(login.call_count, int(step == "login"))
                check.assert_not_called()
                self.assertFalse(self.node._upload_picker_open)

    def test_late_picker_messages_cannot_change_reopened_dialog_or_restore_stale_edits(self):
        state = self.node._hmb_color_lut_state
        state["manual_episode"] = "e001"
        self.node._command(dict(id="early-close", action="dismiss_upload_picker", picker_id="delayed"))
        self.node._command(dict(id="late-open", action="refresh_upload_projects", picker_id="delayed", picker_open=True))
        self.assertFalse(self.node._upload_picker_open)
        self.assertFalse(fixture.ControlledThread.pending)
        for pid in ("old", "current"):
            self.node._command(dict(id="open-" + pid, action="refresh_upload_projects", picker_id=pid, picker_open=True))
        self.fixture.drain()
        before = copy.deepcopy(state)
        stale = copy.deepcopy(state)
        stale["revision"] += 100
        stale["settings"]["enabled"] = not state["settings"]["enabled"]
        with mock.patch.object(self.node, "_schedule_upload_probe") as probe, \
             mock.patch.object(self.node, "_cut_read_jobs") as cgt, \
             mock.patch.object(self.node, "_run_command") as encode, \
             mock.patch.object(self.node, "_start_web_upload") as send:
            for action in ("dismiss_upload_picker", "refresh_upload_projects", "refresh_upload_episodes", "refresh_cut_jobs",
                           "select_upload_project", "select_upload_episode", "select_upload_group", "export_upload", "upload_web"):
                command = dict(id="late-" + action, action=action, picker_id="old", picker_open=True,
                               project_id=state["project_id"], episode="e002", state=stale)
                self.node._apply_ui(dict(stale, __hmb_color_lut_command__=command))
            self.assertEqual(state, before)
            self.assertTrue(self.node._upload_picker_open)
            self.assertEqual(self.node._upload_picker_id, "current")
            self.node._command(dict(id="close", action="dismiss_upload_picker", picker_id="current"))
            self.node._command(dict(id="queued", action="select_upload_episode", project_id=state["project_id"],
                                    episode="e002", state=stale))
            self.assertEqual(state["manual_episode"], "e001")
            self.assertFalse(fixture.ControlledThread.pending)
            probe.assert_not_called()
            cgt.assert_not_called()
            encode.assert_not_called()
            send.assert_not_called()

    def choose(self, identity, **kwargs):
        self.node._command({"id": "choose-" + str(len(self.node._seen_commands)), "action": "select_upload_project",
                             "state": copy.deepcopy(self.node._hmb_color_lut_state), "project_id": identity, **kwargs})
        self.fixture.drain()

    def enable_company_groups(self, *, destination=False, admin=True, role="member", home="seoul", writable=None):
        self.seoul = "grp-" + "1" * 32
        self.gwangju = "grp-" + "2" * 32
        self.membership = {"seoul": self.seoul, "gwangju": self.gwangju, None: None}[home]
        self.admin = admin
        self.owner = "fixture-owner"
        self.group_error = None
        self.group_requests = []
        self.episodes = {self.seoul: ["e201"], self.gwangju: ["e202"], "ungrouped": ["e202"]}
        scopes = [{"id": self.seoul, "name": "서울", "project_ids": ["superwings12"]},
                  {"id": self.gwangju, "name": "광주", "project_ids": ["katuri8", "superwings12"]}]
        self.writable = scopes if writable is None else [scopes[i] for i in writable]
        if destination:
            self.cap["group_destination"] = "group-v1"
            self.cap["episodes_path"] = target.COLOR_LUT_MANUAL_UPLOAD_PATH + "/projects/{group_id}/{project_id}/episodes"
        self.bridge.review_capabilities = lambda: {"color_lut_manual_upload": self.cap, "company_groups_supported": True}

        def grouped(method, path, **kwargs):
            self.group_requests.append(path)
            if path == "/api/company-groups":
                if self.group_error:
                    raise self.group_error
                return {"schema": "hmb-company-groups-v1", "can_view_all": self.admin,
                        "membership": {"group_id": self.membership, "enabled": True},
                        "items": scopes}
            if path == "/api/me":
                return {"id": self.owner, "role": role, "company_group_id": self.membership}
            if destination and path == target.COLOR_LUT_MANUAL_UPLOAD_PATH + "/projects":
                return {**self.request(method, path, **kwargs), "upload_groups": copy.deepcopy(self.writable)}
            if destination and path.startswith(target.COLOR_LUT_MANUAL_UPLOAD_PATH + "/projects/") and path.endswith("/episodes"):
                group, project = path.split("/")[-3:-1]
                self.assertTrue(any(g["id"] == group and project in g["project_ids"] for g in self.writable))
                return {"group_id": group, "project_id": project, "items": [{"episode": code} for code in self.episodes[group]]}
            if "/episodes?" in path:
                self.assertFalse(destination, "Only the dedicated LUT endpoint supplies group-v1 episodes")
                group = parse_qs(urlsplit(path).query)["group_id"][0]
                permitted = ([item["id"] for item in self.writable] if destination else [])
                if group not in permitted:
                    self.assertIn(group, (self.seoul, self.gwangju, "ungrouped") if self.admin else (self.membership or "ungrouped",))
                return {"schema": "hmb-review-episodes-v1", "has_more": False,
                        "items": [{"episode": code} for code in self.episodes[group]]}
            return self.request(method, path, **kwargs)

        self.bridge._request_json = grouped
        self.node._schedule_manual_projects(force=True)
        self.fixture.drain()

    def _stage_linked_edit(self, *, timeline_only=False, project_wire=None):
        self.episodes[self.seoul] = ["e209", "e210"]
        self.node._episode_cache.clear()
        self.node._episode_key = None
        if project_wire is None:
            self.node._hmb_follow_image_asset_project(PROJECTS[0])
        else:
            source = types.SimpleNamespace()
            with mock.patch.object(routing, "_subscription_for", return_value=types.SimpleNamespace(kind=routing.KIND_IMAGE_ASSET)):
                self.assertTrue(routing._reconcile_color_lut_projects([source, self.node], source, project_wire))
        self.node._switch(dict(fixture.SHOT_B, name="e210_s219c001-s220c001-s221c001-s222c001__"))
        state = self.node._hmb_color_lut_state
        src = dict(state["shot"], generation_id="local-kling", task_id="local-kling",
                   completed=True, path=str(self.root / "11-12.mov"), frame_count=5, result_revision=2)
        state["source"] = {} if timeline_only else src
        entry = target._cut_entry(src, state["shot"])
        target._cut_update(state, entry, primary=not timeline_only)
        state["timeline"] = [{"id": entry["id"], "b": 1, "e": 4}]
        self.enterContext(mock.patch.object(self.node, "_upload_graph_context",
                                            side_effect=AssertionError("No Generator task required for an edit")))
        return state

    def _open_linked_edit(self, *, timeline_only=False):
        self.enable_company_groups(destination=True)
        state = self._stage_linked_edit(timeline_only=timeline_only)
        self.send_edit("refresh_upload_projects", picker_open=True, manual_edit=True, cut_scope="all")
        for view in (self.node.get_parameter_value(target.UI), self.node.publish_update_to_parameter.call_args.args[1]):
            self.assertTrue(view["upload_picker_manual"])
            self.assertFalse(view["upload_group_selectable"])
        self.assertEqual(state["manual_project"], PROJECTS[0])
        self.assertEqual(self.node.get_parameter_value(target.UI)["upload_episodes"], ["e209", "e210"])
        self.assertFalse(self.node._upload_projection().get("source_blocked"))
        return state

    def send_edit(self, action, **kwargs):
        self.node._command(dict(id="edit-" + str(len(self.node._seen_commands)), action=action, picker_id="edit",
                                state=copy.deepcopy(self.node._hmb_color_lut_state), **kwargs))
        self.fixture.drain()

    def test_linked_timeline_only_upload_uses_chosen_only_destination_not_generator(self):
        state = self._open_linked_edit(timeline_only=True)
        original = copy.deepcopy(state)
        dest = dict(group_id=self.seoul, project_id="superwings12", episode="e209")
        self.send_edit("select_upload_group", group_id=self.gwangju)
        self.assertEqual(self.node.get_parameter_value(target.UI)["upload_group"]["id"], self.seoul)
        self.send_edit("select_upload_project", group_id=self.gwangju, project_id="katuri8")
        self.send_edit("select_upload_project", group_id=self.seoul, project_id="")
        self.assertEqual(state["manual_project"], PROJECTS[0])
        self.send_edit("select_upload_episode", **dest)
        self.assertEqual(state["manual_episode"], "e209")
        self.assertEqual(state["manual_project"], PROJECTS[0])
        self.assertTrue(self.node._upload_projection()["enabled"], self.node._upload_projection())
        def export(clips, destination, **options):
            return self.fixture.successful_export(clips[0]["path"], destination, state["settings"], **options)
        def receive(context, **kwargs):
            return {**self.ack(context), "group_id": self.seoul, "episode": "e209"}
        with mock.patch("_hmb_color_lut.export_timeline", side_effect=export) as encode, \
             mock.patch.object(self.node, "_upload_request", side_effect=receive) as send:
            self.send_edit("export_upload", cut_scope="all", cut_name="e209_s219c001-s221c001__",
                           manual_edit=True, expected_upload_target=dest)
            self.assertEqual(send.call_count, 1, (state["status"], self.node._upload_projection()))
            encode.assert_called_once()
            context = send.call_args.args[0]
            self.assertTrue(context["manual"])
            self.assertEqual(context["file_name"], "e209_s219c001-s221c001__.mov")
            self.assertEqual(context["artifact"], "export")
            self.assertFalse({"source_task_id", "channel_uuid", "shot_uuid"} & set(context))
            self.assertEqual({k: context[k] for k in dest}, dest)
            self.assertEqual(self.node._upload_projection()["phase"], "complete")
        for key in ("shot", "source", "project", "project_id", "settings"):
            self.assertEqual(state[key], original[key])
        self.assertFalse(any("/tasks/" in path for path in self.group_requests))

    def _open_image_asset_upload(self, *, legacy=False):
        self.enable_company_groups(destination=True)
        root = "P:/projects/superwings12/Ai_Ct_image"
        uid = "hmbp2:" + hashlib.sha256(b"hmb-image-project-v2\nsuperwings12").hexdigest()[:24]
        wire = dict(project_root=root, project_id="superwings12", project_uid="" if legacy else uid)
        state = self._stage_linked_edit(timeline_only=True, project_wire=wire)
        identity = root if legacy else uid
        self.assertEqual(state["project_id"], identity)
        self.assertEqual(state["project"], {"id": identity, "name": "superwings12", "root": root})
        episodes = [f"e{i:03}" for i in range(201, 244)]
        self.episodes[self.seoul] = episodes
        with mock.patch("_hmb_cgt.catalog", return_value=BoundPickerCGTRegression.snapshot()) as catalog:
            self.send_edit("refresh_upload_projects", picker_open=True, manual_edit=True, cut_scope="all")
            catalog.assert_called_once_with("superwings12", cancel=mock.ANY)
        view = self.node.publish_update_to_parameter.call_args.args[1]
        self.assertEqual(view["cgt_episodes"], ["e210"])
        self.assertEqual(view["upload_bound_project_id"], "superwings12")
        self.assertEqual(view["manual_project"]["id"], "superwings12")
        self.assertEqual(view["upload_episodes"], episodes)
        self.assertEqual(view["project_id"], identity)
        self.send_edit("select_upload_episode", project_id=view["upload_bound_project_id"], episode="e210")
        current = self.node.get_parameter_value(target.UI)
        self.assertEqual(current["manual_episode"], "e210")
        self.assertEqual(current["project_id"], identity)
        self.assertTrue(current["web_upload"]["enabled"], current["web_upload"])
        return state

    def test_linked_asset_uid_uses_project_code_for_cgt_episode_and_export(self):
        state = self._open_image_asset_upload()
        original = copy.deepcopy(state["project"])
        dest = dict(group_id=self.seoul, project_id="superwings12", episode="e210")

        def export(clips, destination, **options):
            return self.fixture.successful_export(clips[0]["path"], destination, state["settings"], **options)

        def receive(context, **kwargs):
            return {**self.ack(context), "group_id": self.seoul, "episode": "e210"}

        with mock.patch("_hmb_color_lut.export_timeline", side_effect=export) as encode, \
             mock.patch.object(self.node, "_upload_request", side_effect=receive) as send:
            self.send_edit("export_upload", cut_scope="all", manual_edit=True, cut_name=state["shot"]["name"],
                           expected_upload_target=dest)
            encode.assert_called_once()
            send.assert_called_once()
            context = send.call_args.args[0]
            self.assertEqual({k: context[k] for k in dest}, dest)
            self.assertEqual(self.node._upload_projection()["phase"], "complete")
        self.assertEqual(state["project"], original)
        self.assertEqual(state["project_id"], original["id"])

    def test_legacy_asset_root_uses_project_code_for_cgt_and_episode(self):
        self._open_image_asset_upload(legacy=True)

    def test_linked_open_drops_previous_only_group_before_catalog_returns(self):
        self.enable_company_groups(destination=True)
        self.select_manual_destination(self.gwangju, "katuri8", "e202")
        self.assertEqual(self.node._upload_group["id"], self.gwangju)
        self._stage_linked_edit(timeline_only=True)
        self.node._command(dict(id="switch-to-linked", action="refresh_upload_projects", picker_id="edit",
                                picker_open=True, manual_edit=True, cut_scope="all"))
        self.assertIn(self.node._manual_projects_worker, fixture.ControlledThread.pending)
        first = self.node.publish_update_to_parameter.call_args.args[1]
        self.assertTrue(first["upload_picker_manual"])
        self.assertEqual(first["upload_group"], {})
        self.assertEqual(first["manual_project"], {})
        self.assertEqual(first["upload_bound_project_id"], "superwings12")
        self.assertEqual(first["manual_episode"], "")
        self.fixture.drain()
        current = self.node.get_parameter_value(target.UI)
        self.assertEqual(current["upload_group"]["id"], self.seoul)
        self.assertEqual(current["manual_project"]["id"], "superwings12")
        self.assertEqual(current["upload_episodes"], ["e209", "e210"])

    def _episode_before_broker(self):
        # CGT and broker are independent readers. Deliver the CGT failure first,
        # exactly as it reaches a linked picker with its local e210 shot.
        with mock.patch.object(self.node, "_schedule_manual_projects"):
            self.enable_company_groups(destination=True)
        self.node._manual_projects, self.node._manual_projects_origin = [], ""
        state = self._stage_linked_edit(timeline_only=True)
        shot = state["shot"]
        state["shot_catalog"] = dict(schema="hmb-shot-routing-catalog", version=1,
            publisher_instance_uuid="fixture", channel_uuid=shot["channel_uuid"], generation=1,
            metadata_sha256="a" * 64, shots=[dict(shot, revision=1)])
        self.node._command(dict(id="first-click", action="refresh_upload_projects", picker_id="edit",
                                picker_open=True, manual_edit=True, cut_scope="all"))
        broker = self.node._manual_projects_worker
        self.assertIn(broker, fixture.ControlledThread.pending)
        for worker in list(fixture.ControlledThread.pending):
            if worker is not broker:
                worker.run()
        view = self.node.publish_update_to_parameter.call_args.args[1]
        self.assertEqual(view["cgt_shots_status"], "unavailable")
        self.assertTrue(view["upload_picker_manual"])
        self.assertEqual(view["upload_group"], {})
        self.assertEqual(view["manual_project"], {})
        self.assertEqual(view["upload_bound_project_id"], "superwings12")
        self.assertEqual(view["cgt_shots_reason"], "CGT 로그인 필요")
        self.assertEqual(self.group_requests, [])
        return view

    def test_delayed_widget_episode_with_initial_empty_group_uses_confirmed_member_group(self):
        # Recreate a legacy empty-group packet with the widget's immutable capture
        # and shot normalization, then deliver its JSON after the broker response.
        node = shutil.which("node")
        if not node:
            self.skipTest("The widget command roundtrip requires Node.js.")
        view = self._episode_before_broker()
        script = """
import {readFileSync} from "node:fs";
const widget = await import(process.argv[1]);
const state = widget.hmbColorLUTState(JSON.parse(readFileSync(0, "utf8")));
state.revision++;
const command = widget.hmbColorLUTCommand("select_upload_episode", state, "select-early");
console.log(JSON.stringify({...command, picker_id:"edit", project_id:state.project_id,
                            group_id:state.upload_group.id, episode:"e210"}));
"""
        widget = Path(__file__).resolve().parents[2] / "widgets" / "HMBColorLUTLibraryWidget.js"
        packet = subprocess.run([node, "--input-type=module", "-e", script, widget.as_uri()],
                                input=json.dumps(view), capture_output=True, encoding="utf-8",
                                timeout=20, check=True).stdout
        self.assertEqual(json.loads(packet)["group_id"], "")
        self.fixture.drain()
        self.assertEqual(self.node._upload_group["id"], self.seoul)
        self.node.after_value_set(types.SimpleNamespace(name=target.COMMAND), packet)
        self.fixture.drain()
        current = self.node.publish_update_to_parameter.call_args.args[1]
        self.assertEqual(current["manual_episode"], "e210")
        self.assertEqual(current["upload_group"]["id"], self.seoul)
        self.assertTrue(current["web_upload"]["enabled"], current["web_upload"])

    def test_episode_ui_fallback_before_grant_defers_probe_and_preserves_selection(self):
        view = self._episode_before_broker()
        view = dict(view, revision=view["revision"] + 1)
        command = dict(id="select-before-grant", action="select_upload_episode", state=view,
                       picker_id="edit", project_id="superwings12", group_id="", episode="e210")
        with mock.patch.object(self.node, "_schedule_upload_probe", wraps=self.node._schedule_upload_probe) as probe:
            self.node.after_value_set(types.SimpleNamespace(name=target.UI),
                                      {**view, "__hmb_color_lut_command__": command})
            self.assertEqual(self.node.get_parameter_value(target.UI)["manual_episode"], "e210")
            probe.assert_not_called()
            self.fixture.drain()
            self.assertTrue(probe.called)
        current = self.node.get_parameter_value(target.UI)
        self.assertEqual(current["manual_episode"], "e210")
        self.assertTrue(current["web_upload"]["enabled"], current["web_upload"])

    def test_foreign_linked_episode_target_returns_visible_rejection(self):
        state = self._open_linked_edit()
        for group, project in ((self.gwangju, "superwings12"), (self.seoul, "katuri8")):
            with self.subTest(group=group, project=project):
                authored = dict(state, revision=state["revision"] + 1)
                self.node.publish_update_to_parameter.reset_mock()
                self.node._command(dict(id="foreign-" + project, action="select_upload_episode", state=authored,
                                        picker_id="edit", project_id=project, group_id=group, episode="e210"))
                self.node.publish_update_to_parameter.assert_called()
                reply = self.node.publish_update_to_parameter.call_args.args[1]
                self.assertGreater(reply["revision"], authored["revision"])
                self.assertEqual(reply["status"]["phase"], "error")
                self.assertTrue(reply["status"]["message"])
                self.assertEqual(reply["manual_episode"], "")
                self.assertEqual(reply["manual_project"], PROJECTS[0])
                self.assertEqual(reply["upload_group"]["id"], self.seoul)

    def test_linked_edit_cgt_only_refreshes_on_explicit_request(self):
        with mock.patch("_hmb_cgt.catalog", return_value=BoundPickerCGTRegression.snapshot()) as catalog:
            self._open_linked_edit()
            catalog.assert_called_once_with("superwings12", cancel=mock.ANY)
            self.send_edit("refresh_cut_jobs")
            self.send_edit("select_upload_episode", group_id=self.seoul, project_id="superwings12", episode="e209")
            self.send_edit("refresh_cut_jobs", manual_refresh=False)
            self.send_edit("refresh_cut_jobs")
            catalog.assert_called_once()
            self.send_edit("refresh_cut_jobs", manual_refresh=True)
            self.send_edit("refresh_cut_jobs")
            self.assertEqual(catalog.call_args_list, [mock.call("superwings12", cancel=mock.ANY)] * 2)

    def test_linked_edit_closes_on_image_asset_project_change(self):
        state = self._open_linked_edit()
        dest = dict(group_id=self.seoul, project_id="superwings12", episode="e209")
        self.send_edit("select_upload_episode", **dest)
        self.node._command(dict(id="pending-cgt", action="refresh_cut_jobs", picker_id="edit", manual_refresh=True))
        with mock.patch.object(target, "_lut_cgt_shots") as cgt, mock.patch.object(self.node, "_run_command") as encode:
            self.node._hmb_follow_image_asset_project(PROJECTS[1])
            self.fixture.drain()
            self.send_edit("refresh_upload_projects", picker_open=True, manual_edit=True, cut_scope="all")
            self.send_edit("export_upload", cut_scope="all", manual_edit=True,
                           cut_name="e209s219c001__", expected_upload_target=dest)
            cgt.assert_not_called()
            encode.assert_not_called()
        self.assertFalse(self.node._upload_picker_open)
        self.assertIsNone(self.node._picker_edit)
        self.assertFalse(self.node.get_parameter_value(target.UI).get("upload_picker_manual"))
        self.assertEqual(state["project_id"], "katuri8")

    def test_only_picker_keeps_group_project_and_episode_selection(self):
        self.enable_company_groups(destination=True)
        self.send_edit("refresh_upload_projects", picker_open=True)
        self.assertTrue(self.node.get_parameter_value(target.UI)["upload_group_selectable"])
        self.send_edit("select_upload_group", group_id=self.gwangju)
        self.send_edit("select_upload_project", group_id=self.gwangju, project_id="katuri8")
        self.send_edit("select_upload_episode", group_id=self.gwangju, project_id="katuri8", episode="e202")
        view = self.node.get_parameter_value(target.UI)
        self.assertEqual(view["upload_group"]["id"], self.gwangju)
        self.assertEqual(view["manual_project"], PROJECTS[1])
        self.assertEqual(view["manual_episode"], "e202")
        self.assertTrue(view["web_upload"]["enabled"])

    def test_linked_same_title_reuses_only_route_and_rechecks_grants(self):
        state = self._open_linked_edit()
        dest = dict(group_id=self.seoul, project_id="superwings12", episode="e210")
        self.send_edit("select_upload_episode", **dest)
        original = copy.deepcopy(state["source"])
        def export(clips, destination, **options):
            return self.fixture.successful_export(clips[0]["path"], destination, state["settings"], **options)
        def receive(context, **kwargs):
            return {**self.ack(context), "group_id": self.seoul, "episode": "e210"}
        with mock.patch("_hmb_color_lut.export_timeline", side_effect=export), \
             mock.patch.object(self.node, "_upload_request", side_effect=receive) as send:
            self.send_edit("export_upload", cut_scope="all", cut_name=state["shot"]["name"],
                           manual_edit=True, expected_upload_target=dest)
            self.assertEqual(send.call_count, 1, (state["status"], self.node._upload_projection()))
            context = send.call_args.args[0]
            self.assertTrue(context["manual"])
            self.assertEqual(context["file_name"], state["shot"]["name"] + ".mov")
            self.assertNotIn("source_task_id", context)
            self.assertEqual(state["source"], original)
            self.assertEqual(self.node._upload_projection()["phase"], "complete")
            self.node._cut_restore(self.node._cut_save())
            self.assertEqual(self.node._prepare_upload_context(state)["receipt_id"], context["receipt_id"])
            self.writable = [entry for entry in self.writable if entry["id"] != self.seoul]
            with self.assertRaises(ValueError):
                self.node._prepare_upload_context(state)
            send.assert_called_once()

    def test_linked_edit_stale_target_or_picker_cannot_start_encode(self):
        state = self._open_linked_edit()
        dest = dict(group_id=self.seoul, project_id="superwings12", episode="e210")
        self.send_edit("select_upload_episode", **dest)
        with mock.patch.object(self.node, "_run_command") as encode:
            self.send_edit("export_upload", cut_scope="all", manual_edit=True, cut_name="e209s219c001__",
                           expected_upload_target={**dest, "episode": "e209"})
            self.assertEqual(state["status"]["phase"], "error")
            self.send_edit("export_upload", cut_scope="all", manual_edit=True, cut_name="e210s219c001__",
                           expected_upload_target=dest)
            encode.assert_not_called()

    def select_manual_destination(self, group, project, episode):
        self.node._command({"id": "group-" + str(len(self.node._seen_commands)),
                            "action": "select_upload_group", "group_id": group})
        self.fixture.drain()
        self.choose(project, group_id=group)
        self.assertIn(episode, self.node.get_parameter_value(target.UI)["upload_episodes"])
        self.node._command({"id": "episode-" + str(len(self.node._seen_commands)), "action": "select_upload_episode",
                            "group_id": group, "project_id": project, "episode": episode})
        self.fixture.drain()

    def assert_group_button_requests(self, group, project, episode):
        sent = []
        def open_request(request, **kwargs):
            self.assertEqual(request.method, "POST")
            self.assertEqual(request.full_url, ORIGIN + target.COLOR_LUT_MANUAL_UPLOAD_PATH)
            body = b"".join(request.data)
            metadata = json.loads(body.split(b"\r\n\r\n", 1)[1].split(b"\r\n--", 1)[0])
            self.assertEqual((metadata["group_id"], metadata["project_id"], metadata["episode"]), (group, project, episode))
            identity = hashlib.sha256("\n".join(("hmb-color-lut-manual-group-v1", group, project, episode,
                metadata["file_name"], metadata["export_sha256"], metadata["settings_sha256"])).encode()).hexdigest()
            self.assertEqual(request.get_header("Idempotency-key"), identity)
            sent.append((metadata["output_format"], identity))
            return mock.MagicMock()
        self.bridge._opener = types.SimpleNamespace(open=open_request)
        self.bridge._load_access_token = lambda: "fixture-token"
        for action, artifact in (("upload_web", "source"), ("export_upload", "export")):
            context = self.ready(artifact)
            self.assertTrue(self.node._upload_projection()["enabled"])
            ack = {**self.ack(context), "group_id": group, "episode": episode}
            broker = types.ModuleType("_hmb_broker_transport")
            broker._broker_require_exact_response_url = mock.Mock()
            broker._broker_read_json = mock.Mock(return_value=ack)
            with mock.patch.dict(sys.modules, {"_hmb_broker_transport": broker}):
                for attempt in ("first", "again"):
                    self.node._command({"id": group + action + attempt, "action": action,
                                        "state": copy.deepcopy(self.node._hmb_color_lut_state)})
                    self.fixture.drain()
            self.assertEqual(target._read_upload_receipt(context["receipt_id"])["phase"], "complete")
        self.assertEqual([format_ for format_, _ in sent], ["mov", "mov"])
        return {key for _, key in sent}

    def test_employee_two_buttons_send_only_the_authorized_group_project_episode(self):
        self.enable_company_groups(destination=True, admin=False, writable=[0])
        view = self.node.get_parameter_value(target.UI)
        self.assertEqual([g["id"] for g in view["upload_groups"]], [self.seoul])
        self.select_manual_destination(self.seoul, "superwings12", "e201")
        self.assert_group_button_requests(self.seoul, "superwings12", "e201")

    def test_team_lead_two_buttons_send_the_selected_group_project_episode(self):
        self.enable_company_groups(destination=True, admin=False, home="seoul", role="leader")
        self.select_manual_destination(self.gwangju, "katuri8", "e202")
        self.assert_group_button_requests(self.gwangju, "katuri8", "e202")

    def test_employee_can_use_lut_destination_outside_general_browsing_scope(self):
        self.enable_company_groups(destination=True, admin=False, home="seoul")
        self.group_error = HTTPError(ORIGIN, 403, "General catalog unavailable", {}, None)
        fetch = self.bridge._request_json
        def limited_gallery(method, path, **kwargs):
            response = fetch(method, path, **kwargs)
            if path == target.COLOR_LUT_MANUAL_UPLOAD_PATH + "/projects":
                return {**response, "upload_projects": response["projects"], "projects": [
                    {"project_id": "superwings12", "project_name": "슈퍼윙즈12"},
                    {"project_id": "my-box", "project_name": "My Box"},
                ]}
            return response
        self.bridge._request_json = limited_gallery
        self.node._schedule_manual_projects(force=True)
        self.fixture.drain()
        self.select_manual_destination(self.gwangju, "katuri8", "e202")
        self.assert_group_button_requests(self.gwangju, "katuri8", "e202")
        self.assertIn("my-box", [p["id"] for p in self.node.get_parameter_value(target.UI)["upload_projects"]])
        self.assertNotIn("/api/company-groups", self.group_requests)
        self.assertIn(target.COLOR_LUT_MANUAL_UPLOAD_PATH + "/projects/" + self.gwangju + "/katuri8/episodes", self.group_requests)

    def test_unassigned_admin_two_buttons_can_publish_to_both_authorized_groups(self):
        self.enable_company_groups(destination=True, home=None, role="superadmin")
        self.episodes[self.gwangju] = ["e201", "e202"]
        self.select_manual_destination(self.seoul, "superwings12", "e201")
        first_keys = self.assert_group_button_requests(self.seoul, "superwings12", "e201")
        self.select_manual_destination(self.gwangju, "superwings12", "e201")
        second_keys = self.assert_group_button_requests(self.gwangju, "superwings12", "e201")
        self.assertTrue(first_keys.isdisjoint(second_keys))

    def test_group_change_clears_project_and_rejects_a_different_episode_catalog(self):
        self.enable_company_groups(destination=True, home="seoul")
        self.select_manual_destination(self.seoul, "superwings12", "e201")
        fetch = self.bridge._request_json
        def other_destination(method, path, **kwargs):
            response = fetch(method, path, **kwargs)
            if path.endswith("/episodes"):
                return {**response, "group_id": self.seoul}
            return response
        self.bridge._request_json = other_destination
        self.node._command({"id": "change-group", "action": "select_upload_group", "group_id": self.gwangju})
        self.fixture.drain()
        view = self.node.get_parameter_value(target.UI)
        self.assertFalse(view["manual_project"])
        self.assertFalse(view["manual_episode"])
        self.choose("superwings12", group_id=self.gwangju)
        view = self.node.get_parameter_value(target.UI)
        self.assertFalse(view["upload_episodes"])
        self.assertFalse(view["web_upload"]["enabled"])

    def test_revoked_selected_destination_blocks_both_buttons_and_my_box_stays_private(self):
        self.enable_company_groups(destination=True, home=None, role="superadmin")
        self.select_manual_destination(self.gwangju, "superwings12", "e202")
        self.writable = [self.writable[0]]
        with mock.patch.object(self.node, "_upload_request") as send:
            for action in ("upload_web", "export_upload"):
                self.node._command({"id": "revoked-" + action, "action": action,
                                    "state": copy.deepcopy(self.node._hmb_color_lut_state)})
                self.fixture.drain()
            send.assert_not_called()
        self.choose_my_box()
        for artifact in ("source", "export"):
            context = self.ready(artifact)
            self.assertEqual(context["project_id"], "my-box")
            metadata = self.node._upload_metadata(context)
            self.assertNotIn("group_id", metadata)
            self.assertNotIn("episode", metadata)

    def test_group_upload_acknowledgement_cannot_substitute_another_destination(self):
        self.enable_company_groups(destination=True, home=None, role="superadmin")
        self.select_manual_destination(self.gwangju, "superwings12", "e202")
        context = self.ready()
        wrong = {**self.ack(context), "group_id": self.seoul, "episode": "e202"}
        with mock.patch.object(self.node, "_upload_request", return_value=wrong) as send:
            self.upload("wrong-ack")
            self.assertTrue(send.called)
        self.assertEqual(self.node._web_upload["phase"], "unknown")
        self.assertNotEqual(target._read_upload_receipt(context["receipt_id"])["phase"], "complete")

    def test_admin_reads_another_group_without_submitting_or_adopting_own_receipt(self):
        self.enable_company_groups()
        self.membership = None
        self.node._schedule_manual_projects(force=True)
        self.fixture.drain()
        def select(group):
            self.node._command({"id": "group-" + str(len(self.node._seen_commands)), "action": "select_upload_group", "group_id": group})
            self.fixture.drain()
        self.node._command({"id": "own-episode", "action": "select_upload_episode", "project_id": "superwings12", "episode": "e202"})
        self.fixture.drain()
        own = self.ready()
        target._write_upload_receipt(own["receipt_id"], {"phase": "complete", "response": self.ack(own), "upload_id": own["upload_id"]})
        select(self.gwangju)
        view = self.node.get_parameter_value(target.UI)
        self.assertTrue(view["upload_group_selectable"])
        self.assertEqual(view["upload_group"]["name"], "광주")
        self.assertTrue(view["upload_destination_readonly"])
        self.assertEqual(view["upload_episodes"], ["e202"])
        self.node._command({"id": "foreign-episode", "action": "select_upload_episode", "project_id": "superwings12", "episode": "e202",
                            "group_id": self.gwangju})
        self.fixture.drain()
        self.assertEqual(self.node._upload_projection()["phase"], "unavailable")
        with mock.patch.object(self.node, "_upload_request") as send, mock.patch.object(target, "export_video") as export:
            for action in ("upload_web", "export_upload"):
                self.node._command({"id": "read-only-" + action, "action": action, "state": copy.deepcopy(self.node._hmb_color_lut_state)})
            self.fixture.drain()
            send.assert_not_called()
            export.assert_not_called()
        select("ungrouped")
        self.assertFalse(self.node.get_parameter_value(target.UI)["upload_destination_readonly"])
        self.assertEqual(self.node._upload_projection()["phase"], "complete")
        select(self.seoul)
        self.choose_my_box()
        self.assertFalse(self.node.get_parameter_value(target.UI)["upload_destination_readonly"])
        self.assertEqual(self.ready()["project_id"], "my-box")
        self.owner = "another-owner"
        self.admin = False
        self.membership = self.gwangju
        self.node._schedule_manual_projects(force=True)
        self.fixture.drain()
        select(self.seoul)
        view = self.node.get_parameter_value(target.UI)
        self.assertFalse(view["upload_group_selectable"])
        self.assertEqual(view["upload_group"]["name"], "광주")
        self.assertEqual(view.get("manual_group_id", ""), "")

    def test_saved_admin_read_scope_restores_before_or_after_company_catalog(self):
        self.enable_company_groups()
        self.node._command({"id": "save-scope", "action": "select_upload_group", "group_id": self.gwangju})
        self.fixture.drain()
        saved = copy.deepcopy(self.node.get_parameter_value(target.UI))
        for catalog_first in (True, False):
            restored = target.HMBColorLUTLibrary(name="Restore company scope")
            self.addCleanup(restored.after_node_deleted)
            if catalog_first:
                restored._schedule_manual_projects(force=True)
                self.fixture.drain()
            restored._apply_ui(saved, initial_setup=True)
            if not catalog_first:
                restored._schedule_manual_projects(force=True)
            self.fixture.drain()
            restored._publish()
            view = restored.get_parameter_value(target.UI)
            self.assertEqual(view["upload_group"]["id"], self.gwangju)
            self.assertTrue(view["upload_destination_readonly"])

    def test_company_membership_filters_projects_episodes_and_both_uploads(self):
        self.enable_company_groups()
        view = self.node.get_parameter_value(target.UI)
        self.assertEqual(view["upload_group"], {"id": self.seoul, "name": "서울"})
        self.assertEqual([row["id"] for row in view["upload_projects"]], ["superwings12"])
        self.assertEqual(view["upload_episodes"], ["e201"])
        self.node._command({"id": "pick-seoul", "action": "select_upload_episode", "project_id": "superwings12", "episode": "e201"})
        self.fixture.drain()
        for artifact in ("source", "export"):
            context = self.ready(artifact)
            self.assertEqual(context["upload_group"]["id"], self.seoul)
            metadata = self.node._upload_metadata(context)
            self.assertEqual((metadata["project_id"], metadata["file_name"][:4]), ("superwings12", "e201"))
            self.assertNotIn("group_id", metadata)  # v1 broker assigns the account's group itself.
        self.membership = self.gwangju
        self.assertIn("소속 그룹", self.ready()["upload_destination_issue"])
        self.node._schedule_manual_projects(force=True)
        self.fixture.drain()
        view = self.node.get_parameter_value(target.UI)
        self.assertEqual(view["upload_episodes"], ["e202"])
        self.assertEqual(view["upload_group"]["name"], "광주")
        context = self.ready()
        self.assertIn("에피소드", context["upload_destination_issue"])
        with mock.patch.object(self.node, "_upload_request") as send:
            self.upload("foreign-episode")
            send.assert_not_called()
        target._write_upload_receipt(context["receipt_id"], {"phase": "unknown", "upload_id": context["upload_id"]})
        self.ready()
        with mock.patch.object(self.node, "_upload_request", return_value=self.ack(context)) as send:
            self.upload("recover-existing")
            self.assertTrue(send.call_args.kwargs["retrieve"])
            self.assertEqual(send.call_args.args[0]["upload_id"], context["upload_id"])
        self.node._episodes_status = "loading"
        self.assertNotIn("upload_destination_issue", self.ready())

    def test_unassigned_and_group_catalog_outage_use_authenticated_scope(self):
        self.enable_company_groups()
        self.group_error = HTTPError(ORIGIN, 503, "Busy", {}, None)
        self.node._schedule_manual_projects(force=True)
        self.fixture.drain()
        view = self.node.get_parameter_value(target.UI)
        self.assertEqual(view["upload_group"]["id"], self.seoul)
        self.assertEqual(view["upload_episodes"], ["e201"])
        self.membership = None
        self.node._schedule_manual_projects(force=True)
        self.fixture.drain()
        view = self.node.get_parameter_value(target.UI)
        self.assertEqual(view["upload_group_status"], "unassigned")
        self.assertEqual(view["upload_episodes"], ["e202"])
        self.group_error = HTTPError(ORIGIN, 403, "Denied", {}, None)
        self.node._schedule_manual_projects(force=True)
        self.fixture.drain()
        view = self.node.get_parameter_value(target.UI)
        self.assertEqual(view["upload_group_status"], "unavailable")
        self.assertTrue(view["upload_projects"])
        self.assertEqual(view["upload_episodes"], [])
        self.choose_my_box()
        self.assertEqual(self.ready()["project_id"], "my-box")

    def export_proof(self):
        state = self.node._hmb_color_lut_state
        path = self.root / "graded.mov"; path.write_bytes(self.fixture.graded_bytes)
        result = {"path": str(path), "url": "http://local.test/graded.mov", "source_path": state["source"]["path"], "job_id": "fixture-export"}
        self.node._record_export_proof(copy.deepcopy(state), result, threading.Event()); state["result"] = result

    def ready(self, artifact="source"):
        context = self.node._prepare_upload_context(copy.deepcopy(self.node._hmb_color_lut_state), artifact=artifact)
        self.node._web_upload_context = context; self.node._web_upload = {"enabled": True, "phase": "ready", "reason": "ready"}
        return context

    def ack(self, context):
        return {"schema": "hmb-color-lut-manual-upload-result", "version": 1, "manual": True,
                "source_task_id": None, "channel_uuid": None, "shot_uuid": None, "shot_name": None,
                "display_name": "HMB Color LUT", "source_kind": "HMB Color LUT", "asset_id": "lut-fixture-asset",
                "derived_task_id": "job-" + "d" * 32, "bytes": context["size"], "created": True,
                **{key: context[key] for key in ("project_id", "project_name", "sha256", "file_name")}}

    def upload(self, name="upload"):
        self.node._command({"id": name, "action": "upload_web", "state": copy.deepcopy(self.node._hmb_color_lut_state)})
        self.fixture.drain()

    def choose_my_box(self):
        rows = [*PROJECTS, {"id": "my-box", "name": "My Box"}]
        patch = mock.patch(f"{__name__}.PROJECTS", rows)
        patch.start()
        self.addCleanup(patch.stop)
        self.node._manual_projects = copy.deepcopy(rows)
        self.choose("my-box")

    def recheck_shot_routes(self):
        subscription = routing._subscription_for(self.node)
        routing._reconcile_color_lut_routes(
            [subscription], {subscription.node_name: subscription}, [self.node],
        )
        self.assertEqual(self.node._route_status["code"], "only")
        self.assertTrue(self.node._route_status["ok"])

    def test_only_rechecks_keep_my_box_original_upload_ready(self):
        self.node._hmb_color_lut_state["result"] = {}
        self.choose_my_box()
        context = self.node._web_upload_context.copy()
        self.assertTrue(self.node.get_parameter_value(target.UI)["web_upload"]["enabled"])
        with mock.patch.object(target, "export_video", side_effect=AssertionError("Original must not be encoded")), \
             mock.patch.object(self.node, "_upload_request", side_effect=lambda captured, **_: self.ack(captured)) as send:
            self.recheck_shot_routes()
            self.recheck_shot_routes()
            self.assertEqual(self.node._web_upload_context, context)
            self.assertTrue(self.node.get_parameter_value(target.UI)["web_upload"]["enabled"])
            send.assert_not_called()
            self.upload("only-my-box-original")
        send.assert_called_once()
        uploaded = send.call_args.args[0]
        self.assertEqual((uploaded["project_id"], uploaded["owner_id"], uploaded["artifact"]),
                         ("my-box", "fixture-owner", "source"))
        self.assertEqual(uploaded["sha256"], hashlib.sha256(Path(context["path"]).read_bytes()).hexdigest())
        self.assertEqual(self.node._web_upload["phase"], "complete")

    def test_only_recheck_during_my_box_final_output_still_uploads_export(self):
        state = self.node._hmb_color_lut_state
        state["result"] = {}
        state["settings"].update(enabled=True, exposure=.5)
        self.choose_my_box()
        original = Path(state["source"]["path"])
        original_bytes = original.read_bytes()

        def export_during_recheck(*args, **kwargs):
            self.recheck_shot_routes()
            return self.fixture.successful_export(*args, **kwargs)

        with mock.patch.object(target, "export_video", side_effect=export_during_recheck) as encode, \
             mock.patch.object(self.node, "_upload_request", side_effect=lambda captured, **_: self.ack(captured)) as send:
            self.node._command({"id": "only-my-box-final", "action": "export_upload", "state": copy.deepcopy(state)})
            self.fixture.drain()
        encode.assert_called_once()
        send.assert_called_once()
        uploaded = send.call_args.args[0]
        self.assertEqual((uploaded["project_id"], uploaded["owner_id"], uploaded["artifact"]),
                         ("my-box", "fixture-owner", "export"))
        rendered = Path(uploaded["path"])
        self.assertEqual(rendered, Path(state["result"]["path"]))
        self.assertNotEqual(rendered, original)
        self.assertEqual(uploaded["sha256"], hashlib.sha256(rendered.read_bytes()).hexdigest())
        self.assertEqual(original.read_bytes(), original_bytes)
        self.assertEqual(state["status"]["phase"], "complete")

    def test_unsuccessful_only_recheck_still_invalidates_upload(self):
        self.choose_my_box()
        self.assertTrue(self.node._upload_projection()["enabled"])
        with mock.patch.object(routing, "_clear_hmb_route", return_value=(0, "unable to clear stale HMB route")):
            subscription = routing._subscription_for(self.node)
            routing._reconcile_color_lut_routes(
                [subscription], {subscription.node_name: subscription}, [self.node],
            )
        self.assertEqual(self.node._route_status["code"], "only")
        self.assertFalse(self.node._route_status["ok"])
        self.assertFalse(self.node._upload_projection()["enabled"])

    def test_project_change_keeps_loaded_video_grade_and_result(self):
        before = copy.deepcopy(self.node._hmb_color_lut_state); first = self.ready()
        with mock.patch.object(target, "export_video", side_effect=AssertionError("No re-encode on project selection")):
            self.choose("katuri8"); second = self.ready()
        after = self.node._hmb_color_lut_state
        for key in ("source", "settings", "output", "result"): self.assertEqual(before[key], after[key])
        self.assertNotEqual(first["upload_id"], second["upload_id"])
        self.assertEqual(second["file_name"], "11-12.mov")
        self.assertEqual(second["project_name"], "까투리8")
        view = self.node.get_parameter_value(target.UI)
        self.assertEqual(view["manual_project_display_name"], "Katuri8")
        self.assertEqual(view["manual_project"], {"id": "katuri8", "name": "까투리8"})
        self.assertIn({"id": "katuri8", "name": "까투리8", "display_name": "Katuri8"}, view["upload_projects"])

    def test_picker_keeps_pending_edits_and_rejects_a_stale_target(self):
        state = self.node._hmb_color_lut_state
        target._cut_update(state, target._cut_entry(state["source"]), primary=True)
        ui = copy.deepcopy(state)
        ui["revision"] += 1
        ui["timeline"][0]["mute"] = True
        ui["settings"].update(enabled=True, exposure=.5)
        ui["output"].update(codec="hevc10", manual_output_enabled=False)
        self.choose("katuri8", state=ui)
        self.assertEqual(state["settings"]["exposure"], .5)
        self.assertTrue(state["timeline"][0]["mute"])
        ui = copy.deepcopy(state)
        ui["revision"] += 1
        ui["timeline"].append(copy.deepcopy(ui["timeline"][0]))
        self.node._command(dict(id="ep-picker", action="select_upload_episode", project_id="katuri8",
                                episode="e802", state=ui))
        self.fixture.drain()
        self.assertEqual(len(state["timeline"]), 2)
        selected = dict(group_id=self.node._upload_group.get("id", ""), project_id="katuri8", episode="e802")
        with mock.patch.object(target, "export_video", side_effect=self.fixture.successful_export) as encode, \
             mock.patch.object(self.node, "_upload_request", side_effect=lambda c, **_: self.ack(c)) as send:
            for key in selected:
                self.node._command(dict(id="stale-" + key, action="export_upload", state=copy.deepcopy(state),
                                        expected_upload_target={**selected, key: "other"}))
                self.fixture.drain()
            self.node._command(dict(id="private-override", action="export_upload", cut_scope="source",
                                    cut_destination="my-box", state=copy.deepcopy(state)))
            self.fixture.drain()
            encode.assert_not_called()
            send.assert_not_called()
            self.node._command(dict(id="current", action="export_upload", cut_scope="source", cut_name="e802s001c001__",
                                    expected_upload_target=selected, state=copy.deepcopy(state)))
            self.fixture.drain()
            encode.assert_called_once()
            send.assert_called_once()
            self.assertEqual(send.call_args.args[0]["file_name"], "e802s001c001__.mov")

    def test_explicit_project_required_and_browser_cannot_authorize_it(self):
        self.choose("")
        self.assertFalse(self.node._upload_projection()["enabled"])
        forged = copy.deepcopy(self.node._hmb_color_lut_state); forged.update(manual_project=PROJECTS[0], project_id="superwings12")
        self.node._apply_ui(forged)
        self.assertEqual(self.node._hmb_color_lut_state["manual_project"], {})
        with self.assertRaises(ValueError): self.node._prepare_upload_context(copy.deepcopy(self.node._hmb_color_lut_state))

    def test_only_destination_does_not_follow_image_asset_project(self):
        before = copy.deepcopy(self.node._hmb_color_lut_state)
        self.node._hmb_follow_image_asset_project({"id": "asset-local-project", "name": "Image project"})
        self.assertEqual(self.node._hmb_color_lut_state, before)
        self.assertEqual(self.node._bound_project["id"], "asset-local-project")

    def test_saved_only_restores_own_destination_after_asset_discovery(self):
        saved = copy.deepcopy(self.node._hmb_color_lut_state)
        restored = target.HMBColorLUTLibrary(name="Restored Only")
        restored._hmb_follow_image_asset_project({"id": "other-asset", "name": "Other"})
        restored._apply_ui(saved, initial_setup=True)
        for key in ("manual_project", "project_id", "source", "settings", "result"):
            self.assertEqual(restored._hmb_color_lut_state[key], saved[key])

    def test_five_bound_slots_keep_project_ownership_and_only_destination(self):
        self.node._hmb_follow_image_asset_project({"id": "asset-local", "name": "Bound project"})
        manual = copy.deepcopy(self.node._hmb_color_lut_state)
        for number in range(1, 6):
            shot = {"channel_uuid": "fixture-channel", "shot_uuid": "fixture-" + str(number), "number": number, "name": "Shot " + str(number)}
            self.node._switch(shot)
            self.assertEqual(self.node._hmb_color_lut_state["project_id"], "asset-local")
            self.choose("katuri8")
            self.assertEqual(self.node._hmb_color_lut_state["project_id"], "asset-local", "Bound project is read-only")
            self.node._switch(target._shot_only()); self.fixture.drain()
            for key in ("project_id", "source", "settings", "result"):
                self.assertEqual(self.node._hmb_color_lut_state[key], manual[key])

    def test_removed_project_disabled_cap_wrong_mount_and_foreign_source_reject(self):
        original = self.bridge._request_json
        self.bridge._request_json = lambda method, path, **kw: ({"schema": "hmb-color-lut-manual-projects", "version": 1, "projects": []}
                                                                if path.endswith("/projects") else original(method, path, **kw))
        with self.assertRaises(ValueError): self.ready()
        self.bridge._request_json = original
        for field, bad in (("enabled", False), ("version", True), ("upload_path", "https://evil.test/upload"), ("status_path", "/wrong"), ("projects_path", "/wrong")):
            cap = copy.deepcopy(self.cap); self.cap[field] = bad
            with self.subTest(field=field), self.assertRaises(ValueError): self.ready()
            self.cap = cap
        self.node._hmb_color_lut_state["source"]["shot_uuid"] = "foreign-shot"
        with self.assertRaises(ValueError): self.ready()

    def test_changed_grade_changed_export_and_foreign_context_reject(self):
        self.ready(); self.node._hmb_color_lut_state["settings"].update(enabled=True, exposure=.5)
        self.assertFalse(self.node._upload_projection()["enabled"])
        with self.assertRaises(ValueError): self.ready("export")
        self.export_proof(); self.ready("export")
        Path(self.node._hmb_color_lut_state["result"]["path"]).write_bytes(b"replaced export")
        with self.assertRaises(ValueError): self.ready("export")

    def test_only_episode_updates_upload_identity_and_preserves_source(self):
        original = Path(self.fixture.media("e201s001c001__.MOV"))
        self.node._queue_source({"path": str(original)})
        self.fixture.drain()
        initial = self.ready()
        self.node._command({"id": "episode-e203", "action": "select_upload_episode",
                            "project_id": "superwings12", "episode": "e203",
                            "state": copy.deepcopy(self.node._hmb_color_lut_state)})
        self.fixture.drain()
        selected = self.ready()
        self.assertEqual(self.node._upload_metadata(selected)["file_name"], "e203s001c001__.MOV")
        self.assertTrue(original.samefile(selected["path"]))
        self.assertEqual(selected["sha256"], hashlib.sha256(original.read_bytes()).hexdigest())
        self.assertNotEqual(initial["upload_id"], selected["upload_id"])
        self.choose("katuri8")
        self.assertEqual(self.ready()["file_name"], original.name)

    def test_manual_wire_contract_uses_filename_metadata_and_exact_gateway(self):
        self.assert_manual_wire_contract("source")

    def test_manual_graded_mov_wire_contract_preserves_filename_and_exact_bytes(self):
        self.assert_manual_wire_contract("export")

    def assert_manual_wire_contract(self, artifact):
        context = self.ready(artifact); metadata = self.node._upload_metadata(context)
        self.assertEqual(set(metadata), {"schema", "version", "project_id", "file_name", "settings_sha256", "export_sha256", "export_bytes", "output_format", "workflow_id", "color_lut_node_id"})
        name = "11-12.mov"
        suffix = "mov"
        self.assertEqual(metadata["file_name"], name)
        self.assertEqual(metadata["output_format"], suffix)
        expected = hashlib.sha256("\n".join(("hmb-color-lut-manual-upload-v1", context["project_id"], context["file_name"], context["sha256"], context["settings_sha256"])).encode()).hexdigest()
        self.assertEqual(context["upload_id"], expected)
        seen = {}
        response = types.SimpleNamespace(__enter__=lambda: None)
        class Response:
            def __enter__(inner): return inner
            def __exit__(inner, *args): return None
        def opened(request, **kwargs):
            seen.update(url=request.full_url, body=b"".join(request.data), headers=dict(request.header_items()))
            return Response()
        context["bridge"]._load_access_token = lambda: "fixture-token"
        context["bridge"]._opener = types.SimpleNamespace(open=opened)
        broker = types.ModuleType("_hmb_broker_transport")
        broker._broker_require_exact_response_url = lambda *args: None
        broker._broker_read_json = lambda *args, **kwargs: self.ack(context)
        with mock.patch.dict(sys.modules, {"_hmb_broker_transport": broker}):
            self.node._upload_request(context, retrieve=False, cancel=threading.Event())
        self.assertEqual(seen["url"], ORIGIN + target.COLOR_LUT_MANUAL_UPLOAD_PATH)
        self.assertIn(f'filename="color-lut.{suffix}"'.encode(), seen["body"])
        self.assertIn(f'"file_name":"{name}"'.encode(), seen["body"])
        self.assertIn(b"Content-Type: video/quicktime", seen["body"])
        self.assertIn(Path(context["path"]).read_bytes(), seen["body"])
        self.assertNotIn(str(self.root).encode(), seen["body"])
        self.assertEqual(int(seen["headers"]["Content-length"]), len(seen["body"]))
        return seen

    def test_source_and_export_announce_client_media_only_for_the_advertised_protocol(self):
        for value in (None, True, "client-v2", "client-v1"):
            self.cap["client_review_media"] = value
            for artifact in ("source", "export"):
                with self.subTest(value=value, artifact=artifact):
                    sent = self.assert_manual_wire_contract(artifact)
                    expected = "client-v1" if value == "client-v1" else None
                    self.assertEqual(sent["headers"].get("X-hmb-review-media"), expected)

    def test_review_media_streams_poster_then_preview_and_checks_acknowledgement(self):
        self.cap["client_review_media"] = "client-v1"
        original = self.assert_manual_wire_contract("source")
        context = self.ready()
        derived = self.ack(context)["derived_task_id"]
        poster, preview = self.root / "poster.jpg", self.root / "preview.mp4"
        poster_bytes, preview_bytes = b"poster", b"p" * (1024 * 1024 + 42)
        poster.write_bytes(poster_bytes)
        preview.write_bytes(preview_bytes)
        ready = {"state": "ready", "derived_task_id": derived, "source_sha256": context["sha256"]}
        opener = mock.Mock()
        context["bridge"]._opener = opener
        response = mock.MagicMock()
        response.__enter__.return_value = response
        def opened(request, *, timeout):
            headers = dict(request.header_items())
            self.assertEqual(request.full_url, f"{ORIGIN}/api/v1/reviews/tasks/{derived}/color-lut/media")
            self.assertEqual(request.method, "POST")
            self.assertEqual(headers["Content-type"], "application/octet-stream")
            self.assertEqual(headers["Content-length"], str(len(poster_bytes) + len(preview_bytes)))
            self.assertEqual(headers["X-hmb-poster-bytes"], str(len(poster_bytes)))
            self.assertEqual(headers["X-hmb-source-sha256"], context["sha256"])
            for name in ("Authorization", "Idempotency-key"):
                self.assertEqual(headers[name], original["headers"][name])
            chunks = list(request.data)
            self.assertLessEqual(max(map(len, chunks)), 1024 * 1024)
            self.assertEqual(b"".join(chunks), poster_bytes + preview_bytes)
            return response
        opener.open.side_effect = opened
        broker = types.ModuleType("_hmb_broker_transport")
        broker._broker_require_exact_response_url = mock.Mock()
        broker._broker_read_json = mock.Mock(return_value=ready)
        with mock.patch.dict(sys.modules, {"_hmb_broker_transport": broker}):
            for status in (201, 200):
                response.status = status
                self.assertEqual(self.node._upload_review_media(context, derived, poster, preview, cancel=threading.Event()), ready)
            for status, patch in ((202, {}), (200, {"state": "pending"}), (201, {"derived_task_id": "other"}),
                                  (200, {"source_sha256": "0" * 64})):
                with self.subTest(status=status, mismatch=patch), self.assertRaises(ValueError):
                    response.status = status
                    broker._broker_read_json.return_value = {**ready, **patch}
                    self.node._upload_review_media(context, derived, poster, preview, cancel=threading.Event())
            opener.open.reset_mock()
            for invalid in ("../../wrong", "/api/test", ""):
                with self.subTest(derived=invalid), self.assertRaises(ValueError):
                    self.node._upload_review_media(context, invalid, poster, preview, cancel=threading.Event())
            cancelled = threading.Event()
            cancelled.set()
            with self.assertRaises(ValueError):
                self.node._upload_review_media(context, derived, poster, preview, cancel=cancelled)
            with self.assertRaises(ValueError):
                self.node._upload_review_media({**context, "client_review_media": None}, derived, poster, preview, cancel=threading.Event())
            opener.open.assert_not_called()

    def load_mp4(self, name="11-12.mp4"):
        original = self.root / name
        original.write_bytes(fixture.upload_fixture_bytes(extension="mp4"))
        self.node._queue_source({"path": str(original)})
        self.fixture.drain()
        self.choose("superwings12")
        return original

    def test_direct_mp4_and_disguised_mp4_cannot_open_a_post_or_create_a_receipt(self):
        self.bridge._opener = mock.Mock()
        for filename in ("plain.mp4", "renamed.mov"):
            original = self.load_mp4(filename)
            saved = original.read_bytes()
            context = self.ready()
            with self.assertRaisesRegex(ValueError, "MOV"):
                self.node._upload_request(context, retrieve=False, cancel=threading.Event())
            with mock.patch.object(self.node, "_upload_request") as request:
                self.upload("blocked-" + filename)
                request.assert_not_called()
            self.assertIn("MOV", self.node._web_upload["reason"])
            self.assertFalse(target._read_upload_receipt(context["receipt_id"]))
            self.assertEqual(original.read_bytes(), saved)
        self.bridge._opener.open.assert_not_called()

    def test_mp4_input_explicit_output_and_upload_preserves_original_and_reuses_mov(self):
        original = self.load_mp4()
        saved = original.read_bytes()
        with mock.patch.object(self.node, "_upload_request", side_effect=lambda c, **_: self.ack(c)) as request:
            for attempt in ("first-mov", "repeat-mov"):
                state = copy.deepcopy(self.node._hmb_color_lut_state)
                self.node._command(dict(id=attempt, action="export_upload", state=state, cut_scope="source"))
                self.fixture.drain()
            request.assert_called_once()
            context = request.call_args.args[0]
            self.assertEqual(context["file_name"], "11-12.mov")
            self.assertEqual(context["frozen_metadata"]["output_format"], "mov")
            self.assertEqual(Path(context["path"]).read_bytes()[4:12], b"ftypqt  ")
        self.assertEqual(original.read_bytes(), saved)

    def test_existing_mp4_status_uses_original_key_and_absent_retry_never_posts(self):
        self.load_mp4()
        context = self.ready()
        receipt = {"phase": "unknown", "upload_id": context["upload_id"],
                   "metadata": self.node._upload_metadata(context)}
        self.assertEqual(receipt["metadata"]["output_format"], "mp4")
        target._write_upload_receipt(context["receipt_id"], receipt)
        lookups = []
        def fetch(method, path, **kwargs):
            if path.endswith("/" + context["upload_id"]):
                lookups.append((method, path))
                raise HTTPError(ORIGIN, 404, "unregistered", {}, None)
            return self.request(method, path, **kwargs)
        self.bridge._request_json = fetch
        self.bridge._opener = mock.Mock()
        self.upload("query-mp4")
        self.assertEqual(self.node._web_upload["phase"], "absent")
        self.upload("retry-mp4")
        self.assertEqual(lookups, [("GET", target.COLOR_LUT_MANUAL_UPLOAD_PATH + "/" + context["upload_id"])])
        self.bridge._opener.open.assert_not_called()
        saved = target._read_upload_receipt(context["receipt_id"])
        self.assertEqual(saved["phase"], "absent")
        self.assertEqual(saved["metadata"], receipt["metadata"])

    def test_legacy_mp4_export_pending_uses_get_only_and_no_replacement(self):
        state = self.node._hmb_color_lut_state
        path = self.root / "old.mp4"
        path.write_bytes(fixture.upload_fixture_bytes(extension="mp4"))
        result = {"path": str(path), "source_path": state["source"]["path"], "job_id": "previous-export"}
        self.node._record_export_proof(copy.deepcopy(state), result, threading.Event())
        state["result"] = result
        context = self.ready("export")
        receipt = {"phase": "pending", "upload_id": context["upload_id"],
                   "metadata": self.node._upload_metadata(context)}
        target._write_upload_receipt(context["receipt_id"], receipt)
        with mock.patch.object(target, "export_video") as encode, \
             mock.patch.object(self.node, "_upload_request", return_value=self.ack(context)) as request:
            for attempt in ("query-export", "repeat-export"):
                self.node._command(dict(id=attempt, action="export_upload", state=copy.deepcopy(state)))
                self.fixture.drain()
            request.assert_called_once()
            self.assertTrue(request.call_args.kwargs["retrieve"])
            self.assertEqual(request.call_args.args[0]["upload_id"], context["upload_id"])
            encode.assert_not_called()
        self.assertEqual(target._read_upload_receipt(context["receipt_id"])["phase"], "complete")

    def test_legacy_export_proof_keeps_original_filename_and_upload_identity(self):
        self.load_mp4()
        self.export_proof()
        state = self.node._hmb_color_lut_state
        proof = self.node._export_upload_proof(state)
        proof.pop("upload_name_suffix")
        identity = target._digest(proof)
        target._write_upload_receipt(identity, proof)
        state["result"]["web_export_proof"] = identity
        context = self.ready("export")
        self.assertEqual(context["file_name"], "11-12.mp4")
        expected = hashlib.sha256("\n".join(("hmb-color-lut-manual-upload-v1", context["project_id"],
            "11-12.mp4", context["sha256"], context["settings_sha256"])).encode()).hexdigest()
        self.assertEqual(context["upload_id"], expected)

    def test_manual_source_ids_are_frozen_across_unknown_result_and_server_change(self):
        before = self.ready()
        self.cap["source_tasks"] = "task-ids-v1"
        context = self.ready()
        self.assertEqual(before["upload_id"], context["upload_id"])
        self.assertTrue(context["source_task_protocol"])
        sources = ["job-" + letter * 32 for letter in "cf"]
        sent = []
        def transport(captured, *, retrieve, cancel):
            sent.append((captured["upload_id"], retrieve, captured["frozen_metadata"]["source_task_ids"]))
            if not retrieve:
                raise TimeoutError("simulated response loss")
            return self.ack(captured)
        with mock.patch.object(self.node, "_cut_source_task_ids", return_value=sources) as resolve, \
                mock.patch.object(self.node, "_upload_request", side_effect=transport):
            self.upload("first")
            self.assertEqual(self.node._web_upload["phase"], "unknown")
            self.cap.pop("source_tasks")
            self.upload("lookup")
            self.assertEqual(self.node._web_upload["phase"], "complete")
            self.upload("duplicate")
            resolve.assert_called_once()
        self.assertEqual(sent, [(context["upload_id"], False, sources), (context["upload_id"], True, sources)])

    def test_unknown_upload_retrieves_same_id_and_completed_reopen_never_duplicates(self):
        context = self.ready(); calls = []
        def transport(captured, *, retrieve, cancel):
            calls.append((captured["upload_id"], retrieve))
            if not retrieve: raise TimeoutError("fixture unknown")
            return self.ack(captured)
        with mock.patch.object(self.node, "_upload_request", side_effect=transport):
            self.upload("first")
            self.assertEqual(self.node._web_upload["phase"], "unknown")
            self.upload("recover")
            self.assertEqual(self.node._web_upload["phase"], "complete")
            self.upload("duplicate")
        self.assertEqual(calls, [(context["upload_id"], False), (context["upload_id"], True)])
        self.node._web_upload_context = {}; self.node._web_upload_probe_key = ""; self.node._schedule_upload_probe(); self.fixture.drain()
        self.assertEqual(self.node._web_upload["phase"], "complete")
        self.assertFalse(self.node._upload_projection()["enabled"])

    def test_manual_wrong_ack_never_claims_complete_and_deleted_node_never_sends(self):
        self.ready()
        def wrong(context, **kwargs):
            response = self.ack(context); response["project_id"] = "other"; return response
        with mock.patch.object(self.node, "_upload_request", side_effect=wrong): self.upload()
        self.assertEqual(self.node._web_upload["phase"], "unknown")
        self.node._hmb_node_deleted = True
        with mock.patch.object(self.node, "_upload_request") as request:
            self.upload("deleted"); request.assert_not_called()

    def test_status_check_stays_read_only_after_absence_and_reprobe(self):
        context = self.ready()
        calls = []

        def transport(captured, *, retrieve, cancel):
            calls.append((captured["upload_id"], retrieve))
            if retrieve:
                raise HTTPError("https://broker.test", 404, "Not found", {}, None)
            raise HTTPError("https://broker.test", 503, "Unavailable", {}, None)

        def reprobe():
            self.node._web_upload_probe_key = ""
            self.node._schedule_upload_probe()
            self.fixture.drain()

        with mock.patch.object(self.node, "_upload_request", side_effect=transport):
            self.upload("submit")
            reprobe()
            self.assertEqual(self.node._web_upload["phase"], "unknown")
            self.assertIn("HTTP 503", self.node._web_upload["reason"])
            self.upload("lookup")
            reprobe()
            self.assertEqual(self.node._web_upload["phase"], "absent")
            self.assertIn("완료된 업로드 기록을 찾지 못했습니다", self.node._web_upload["reason"])
            self.node._command({"id": "stale-check-button", "action": "upload_web", "check_only": True,
                                "state": copy.deepcopy(self.node._hmb_color_lut_state)})
            self.fixture.drain()
            self.assertEqual(calls, [(context["upload_id"], False), (context["upload_id"], True),
                                     (context["upload_id"], True), (context["upload_id"], True)])

    def test_http_503_after_commit_recovers_receipt_without_second_post(self):
        context = self.ready()
        calls = []

        def transport(captured, *, retrieve, cancel):
            calls.append((captured["upload_id"], retrieve))
            if not retrieve:
                raise HTTPError("https://broker.test", 503, "Unavailable", {}, None)
            return self.ack(captured)

        with mock.patch.object(self.node, "_upload_request", side_effect=transport):
            self.upload()
        self.assertEqual(calls, [(context["upload_id"], False), (context["upload_id"], True)])
        self.assertEqual(self.node._web_upload["phase"], "complete")

    def test_bound_episode_list_ignores_manual_project_during_cgt_outage(self):
        self.choose("katuri8")
        self.node._hmb_follow_image_asset_project(PROJECTS[0])
        self.node._switch(dict(fixture.SHOT_B, name="e210_s219c001-s220c001-s221c001-s222c001__"))
        requested = []

        def page(method, path, **kwargs):
            if "/episodes?" not in path:
                return self.request(method, path, **kwargs)
            requested.append((method, parse_qs(urlsplit(path).query)["project_id"]))
            return {"schema": "hmb-review-episodes-v1", "has_more": False,
                    "items": [{"episode": "e210"}, {"episode": "e209"}]}

        self.bridge._request_json = page
        with mock.patch.object(self.node, "_schedule_upload_probe"):
            self.node._command(dict(id="open-bound", action="refresh_upload_projects",
                                    picker_id="bound", picker_open=True))
            self.fixture.drain()
        self.assertEqual(requested, [("GET", ["superwings12"])])
        view = self.node.publish_update_to_parameter.call_args.args[1]
        self.assertEqual(view["cgt_shots_status"], "unavailable")
        self.assertEqual(view["upload_episodes_status"], "complete")
        self.assertEqual(view["upload_episodes"], ["e209", "e210"])
        self.assertEqual(view["manual_project"]["id"], "katuri8")

    def test_project_list_preloads_episodes_without_a_project_selection(self):
        self.choose("")
        requested = []

        def page(method, path, **kwargs):
            if "/episodes?" not in path:
                return self.request(method, path, **kwargs)
            project = path.split("project_id=")[1]
            requested.append(project)
            return {"schema": "hmb-review-episodes-v1", "items": [{"episode": {
                "superwings12": "e202", "katuri8": "e007",
            }[project]}], "has_more": False}

        self.bridge._request_json = page
        self.node._schedule_manual_projects(force=True)
        self.fixture.drain()
        self.assertEqual(requested, ["superwings12", "katuri8"])
        self.choose("katuri8")
        self.assertEqual(self.node._episode_codes, ["e007"])
        self.assertEqual(requested, ["superwings12", "katuri8"])
        self.assertEqual(self.node._hmb_color_lut_state["manual_episode"], "")

    def test_episode_scan_retries_same_cursor_and_returns_all_labels(self):
        calls = []

        def page(method, path, **kwargs):
            if "/episodes?" not in path:
                return self.request(method, path, **kwargs)
            calls.append(path)
            if len(calls) == 2:
                raise HTTPError("https://broker.test", 503, "Busy", {}, None)
            return {"schema": "hmb-review-episodes-v1",
                    "items": [{"episode": "e202" if len(calls) == 1 else "e203"}],
                    "has_more": len(calls) == 1, "next_cursor": "later" if len(calls) == 1 else None}

        self.bridge._request_json = page
        self.node._episodes_checked = 0
        with mock.patch.object(target.time, "sleep"):
            self.node._schedule_episodes()
            self.fixture.drain()
        self.assertEqual(calls[1], calls[2])
        self.assertEqual(self.node._episode_codes, ["e202", "e203"])
        self.assertEqual(self.node._episodes_status, "complete")

    def test_late_success_after_leaving_and_returning_does_not_repaint_current_operation(self):
        context = self.ready()
        def transport(captured, **kwargs):
            self.node._web_upload_epoch += 2
            self.node._web_upload = {"enabled": False, "phase": "unavailable", "reason": "new context"}
            return self.ack(captured)
        with mock.patch.object(self.node, "_upload_request", side_effect=transport): self.upload()
        self.assertEqual(self.node._web_upload["reason"], "new context")
        self.assertEqual(target._read_upload_receipt(context["receipt_id"])["phase"], "complete")

    def test_invalid_broker_settings_do_not_break_existing_view_and_names_fail_before_network(self):
        self.ready()
        with mock.patch.object(config, "load_broker_base_url", side_effect=ValueError("invalid settings")):
            self.assertFalse(self.node._upload_projection()["enabled"])
            self.node._publish()
        for name in ("x\u202ey.mp4", "x\ny.mp4", "x?.mp4", "no-extension"):
            state = copy.deepcopy(self.node._hmb_color_lut_state); state["source"]["path"] = str(self.root / name)
            with self.subTest(name=name), mock.patch.object(self.bridge, "review_capabilities") as request:
                with self.assertRaises(ValueError): self.node._prepare_upload_context(state)
                request.assert_not_called()

    def test_project_command_rejects_foreign_names_mybox_and_malformed_revision(self):
        before = copy.deepcopy(self.node._hmb_color_lut_state["manual_project"])
        for identity in ("my-box", "dinoster5", "../../other", "unknown"):
            self.choose(identity); self.assertEqual(self.node._hmb_color_lut_state["manual_project"], before)
        state = copy.deepcopy(self.node._hmb_color_lut_state); state["revision"] = {"bad": 1}
        self.choose("katuri8", state=state)
        self.assertEqual(self.node._hmb_color_lut_state["manual_project"]["id"], "katuri8")

if __name__ == "__main__": unittest.main(verbosity=2)
