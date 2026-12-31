"""Rejected native writes restore every prepared Prompt selector/cache guard.

Synthetic source metadata only. No model, media file, Broker or live retained
graph is used; the real Prompt setter and baseline/cache methods stay intact.
"""
from __future__ import annotations

from copy import copy, deepcopy
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
sys.dont_write_bytecode = True
from _hmb_seedance_clean_ci_stubs import install_clean_ci_griptape_stubs
install_clean_ci_griptape_stubs()
import HMBPromptLibrary as prompt

CHANNEL = "11111111-1111-4111-8111-111111111111"
ROWS = [dict(channel_uuid=CHANNEL,
    shot_uuid=f"22222222-2222-4222-8222-{number:012d}", number=number,
    name=f"Original Asset {number}", selected_source_uids=[]) for number in range(1, 6)]


def fixture():
    node = prompt.HMBPromptLibrary(name="Private Prompt page rollback")
    state = prompt._normalize_state(prompt._default_widget_state())
    state["multi_shot_enabled"] = True
    state["shot"] = deepcopy(ROWS[0])
    state["image_asset"]["shot_catalog"] = deepcopy(ROWS)
    state["image_asset"]["shot_catalog_routing"] = dict(
        publisher_instance_uuid="33333333-3333-4333-8333-333333333333",
        channel_uuid=CHANNEL, generation=1, metadata_sha256="a" * 64)
    state = prompt._store_prompt_shot_document(state)
    node._hmb_write_merged_prompt_state(prompt._json_dumps(state))
    original = deepcopy(state)
    original["shot"] = deepcopy(ROWS[2])
    node._hmb_remember_prompt_shot_view(original, "Original saved Shot 3 view")
    return node, state


class PromptPageViewRollback(unittest.TestCase):
    def test_later_full_publication_only_checks_agents_when_a_page_becomes_available(self):
        node, state = fixture()
        node._hmb_last_prompt_output = "Previously restored active prompt"
        node._hmb_last_machine_prompt_output = "Existing private prompt"
        node._hmb_prompt_shot_views = {}
        node._hmb_remember_prompt_shot_view(state, "Previously restored active prompt")
        sibling = dict(state, shot=ROWS[1])
        key = prompt._prompt_document_key(ROWS[1])

        def prepare(**_):
            return {key} if node._hmb_remember_prompt_shot_view(sibling, "Ready sibling") else set()

        with (mock.patch.object(node, "_hmb_prepare_prompt_shot_views", side_effect=prepare),
              mock.patch.object(node, "_hmb_fill_restored_agent_pages") as fill,
              mock.patch.object(prompt, "_stage_and_notify_prompt_output")):
            for index in range(6):
                node._publish_compiled_prompt_state(state, f"Active edit {index}", "Private",
                    f"full-{index}", publish_shot_media=False)
        fill.assert_called_once_with({key})

    def test_initial_full_publish_fills_only_bound_missing_agent_pages_before_first_click(self):
        from HMB_Agent_Page_View_Cache_Regression import view_fixture, module
        node, state = fixture()
        agent, _, _, rows, writes, publications, setter = view_fixture()
        agent._hmb_prompt_display_owner = lambda: node
        agent._hmb_request_editor_layout = mock.Mock(wraps=agent._hmb_request_editor_layout)
        agent._hmb_hydrate_shot_prompt_from_source = mock.Mock()
        agent._hmb_notify_shot_preview = mock.Mock()
        node._hmb_last_prompt_output = node._hmb_last_machine_prompt_output = None
        node._hmb_prompt_shot_views = {}
        node._hmb_prompt_view_catalog_keys = None
        def prepare(number):
            shot = {"channel_uuid": "channel", "shot_uuid": f"shot-{number}", "number": number}
            node._hmb_remember_prompt_shot_view(dict(state, shot=shot), f"Public page {number}")
            return shot
        def prepare_siblings(**_):
            prepare(2)
            return {"channel/shot-2"}
        edge = SimpleNamespace(source_node=node, target_node=agent, target_parameter_name="SHOT_PROMPT_IN")
        connections = SimpleNamespace(get_outgoing_connections_from_parameter=lambda *_: [edge, edge])
        with (mock.patch.object(node, "_hmb_prompt_connections", return_value=connections),
              mock.patch.object(node, "_hmb_prepare_prompt_shot_views", side_effect=prepare_siblings),
              mock.patch.object(node, "_hmb_prompt_shot_document") as document,
              mock.patch.object(prompt, "_stage_and_notify_prompt_output") as publish,
              mock.patch.object(module._BaseAgent, "set_parameter_value", setter),
              mock.patch.object(module._BaseAgent, "after_value_set", lambda *args: None)):
            state["shot"] = prepare(1)
            agent._hmb_layout_shot_editor()
            self.assertIn("display_page", agent.parameter_values[rows[0].name])
            self.assertNotIn("display_page", agent.parameter_values[rows[1].name])
            agent.reorder_elements.reset_mock()
            before = deepcopy(agent._hmb_shot_slots)
            writes.clear()
            publications.clear()
            node._publish_compiled_prompt_state(state, "Public page 1", "Private", "first", publish_shot_media=False)
            self.assertEqual(agent.parameter_values[rows[1].name]["display_page"]["prompt"], "Public page 2")
            # A duplicate delivery must not refresh completed rows. Neither
            # should a new page with a stale UUID, lock, or disconnected owner.
            node._hmb_fill_restored_agent_pages()
            prepare(3)
            with mock.patch.dict(agent.parameter_values[rows[2].name]["shot"], shot_uuid="replaced"):
                node._hmb_fill_restored_agent_pages()
            with mock.patch.object(agent, "_hmb_prompt_display_owner", return_value=object()):
                node._hmb_fill_restored_agent_pages()
            with mock.patch.dict(agent._hmb_shot_catalog_snapshot, channel_uuid="foreign"):
                node._hmb_fill_restored_agent_pages()
            with mock.patch.object(agent, "lock", True, create=True):
                node._hmb_fill_restored_agent_pages()
            publish.assert_called_once()
            agent._hmb_request_editor_layout.assert_called_once_with()
            self.assertEqual(writes, [rows[1].name])
            self.assertEqual(publications, writes)
            self.assertNotIn("display_page", agent.parameter_values[rows[2].name])
            self.assertTrue(agent.parameter_values[rows[0].name]["selected"])
            self.assertEqual(agent._hmb_shot_slots, before)
            agent.reorder_elements.assert_not_called()
            agent._hmb_hydrate_shot_prompt_from_source.assert_not_called()
            agent._hmb_notify_shot_preview.assert_not_called()
            document.assert_not_called()

    def test_restored_agent_publishes_late_row_before_first_click_without_reordering(self):
        from HMB_Agent_Page_View_Cache_Regression import view_fixture, module
        agent, source, _, rows, writes, publications, setter = view_fixture()
        source._hmb_prompt_shot_views = {}
        source._hmb_prompt_shot_view.side_effect = lambda **shot: source._hmb_prompt_shot_views.get(
            prompt._prompt_document_key(shot))
        agent._hmb_prompt_display_owner = lambda: source
        agent._hmb_notify_shot_preview = mock.Mock()
        agent._hmb_hydrate_shot_prompt_from_source = mock.Mock()
        edge = SimpleNamespace(source_node=source, target_node=agent, target_parameter_name="SHOT_PROMPT_IN")
        source._hmb_prompt_connections = lambda: SimpleNamespace(
            get_outgoing_connections_from_parameter=lambda *_: [edge, edge])
        with (mock.patch.object(prompt, "_get_parameter_obj", return_value=object()),
              mock.patch.object(module._BaseAgent, "set_parameter_value", setter),
              mock.patch.object(module._BaseAgent, "after_value_set", lambda *args: None)):
            agent._hmb_layout_shot_editor()
            self.assertNotIn("display_page", agent.parameter_values[rows[1].name])
            writes.clear()
            publications.clear()
            agent.reorder_elements.reset_mock()
            before = deepcopy(agent._hmb_shot_slots)
            source._hmb_prompt_shot_views["channel/shot-2"] = {
                "subscription": {"channel_uuid": "channel", "shot_uuid": "shot-2"},
                "visible_prompt": "Restored Shot 2"}
            for _ in range(2):
                prompt.HMBPromptLibrary._notify_registered_prompt_views(source, {"channel/shot-2"})
            self.assertEqual(writes, [rows[1].name])
            self.assertEqual(publications, writes)
            self.assertEqual(agent.parameter_values[rows[1].name]["display_page"]["prompt"], "Restored Shot 2")
            self.assertTrue(agent.parameter_values[rows[0].name]["selected"])
            self.assertEqual(agent._hmb_shot_slots, before)
            agent.reorder_elements.assert_not_called()
            agent._hmb_hydrate_shot_prompt_from_source.assert_not_called()
            source._hmb_prompt_shot_document.assert_not_called()

    def test_late_inactive_pages_refresh_only_the_exact_agent_rows_once(self):
        node, _ = fixture()
        key = prompt._prompt_document_key(ROWS[2])
        selected = prompt._prompt_document_key(ROWS[0])
        def agent(channel=CHANNEL, owner=node, locked=False):
            return SimpleNamespace(lock=locked,
                _hmb_shot_channel_subscription=lambda: dict(ROWS[0], enabled=True, channel_uuid=channel),
                _hmb_shot_catalog_snapshot={"channel_uuid": channel, "shots": ROWS},
                _hmb_prompt_display_owner=lambda: owner,
                _hmb_hydrate_shot_prompt_from_source=mock.Mock(),
                _hmb_request_editor_layout=mock.Mock())
        exact, foreign, detached, locked = agent(), agent("other"), agent(owner=object()), agent(locked=True)
        edges = [SimpleNamespace(source_node=node, target_node=item, target_parameter_name="SHOT_PROMPT_IN")
                 for item in (exact, exact, foreign, detached, locked)]
        connections = SimpleNamespace(get_outgoing_connections_from_parameter=lambda *_: edges)
        with mock.patch.object(node, "_hmb_prompt_connections", return_value=connections):
            node._notify_registered_prompt_views({prompt._prompt_document_key(ROWS[1])})
            exact._hmb_request_editor_layout.assert_not_called()
            node._notify_registered_prompt_views({key})
            exact._hmb_request_editor_layout.assert_called_once_with()
            for item in (foreign, detached, locked):
                item._hmb_request_editor_layout.assert_not_called()
            for item in (exact, foreign, detached, locked):
                item._hmb_hydrate_shot_prompt_from_source.assert_not_called()
            node._notify_registered_prompt_views({selected, key})
            exact._hmb_hydrate_shot_prompt_from_source.assert_called_once_with(node, "PROMPT_OUT")
            exact._hmb_request_editor_layout.assert_called_once_with()

    def test_read_reuse_requires_the_same_complete_wire_and_write(self):
        _, state = fixture()
        wire = prompt._json_dumps(state)
        changed = deepcopy(state)
        changed["shot_documents"][prompt._prompt_document_key(ROWS[1])] = "{}"
        read = prompt._prompt_write_reader()
        first = read(wire)
        self.assertIs(read(prompt._json_dumps(state)), first)
        self.assertEqual(read(prompt._json_dumps(changed)), changed)
        self.assertIs(read(state), state)
        self.assertIsNot(prompt._prompt_write_reader()(wire), first)

    def test_accordion_reuses_filtered_document_and_keeps_archived_edits_visible(self):
        node, _ = fixture()
        saved = prompt._parse_state(node._hmb_last_accepted_widget_state)
        node._hmb_write_merged_prompt_state(prompt._json_dumps(prompt._store_prompt_shot_document(saved)))
        for expanded in (False, True):
            before = prompt._parse_state(node._hmb_last_accepted_widget_state)
            incoming = deepcopy(before)
            incoming["ui"]["shot_editor_expanded"] = expanded
            incoming[prompt.UI_EDIT_REVISION_KEY] += 1
            serialized = prompt._json_dumps(prompt._store_prompt_shot_document(incoming))
            self.assertTrue(prompt._prompt_page_only_write(prompt._json_dumps(before), serialized))
            stale = deepcopy(before)
            stale["shot_documents"][prompt._prompt_document_key(before["shot"])] = "{}"
            self.assertFalse(prompt._prompt_page_only_write(prompt._json_dumps(stale), serialized))
            with (mock.patch.object(prompt, "_normalize_state", wraps=prompt._normalize_state) as normalize,
                  mock.patch.object(node, "_schedule_prompt_sync") as schedule):
                node.set_parameter_value(prompt.WIDGET_PARAMETER_NAME, serialized)
            schedule.assert_not_called()
            self.assertEqual(normalize.call_count, 1)
            self.assertIs(node._current_state()["ui"]["shot_editor_expanded"], expanded)
            self.assertEqual(node._hmb_last_accepted_widget_state, serialized)
            incoming["shot_documents"][prompt._prompt_document_key(ROWS[1])] = serialized
            self.assertFalse(prompt._prompt_page_only_write(
                prompt._json_dumps(before), prompt._json_dumps(incoming)))

    def test_inactive_locked_unchanged_archive_does_not_rebuild_editor(self):
        node, state = fixture()
        inactive = deepcopy(state)
        inactive["shot"] = deepcopy(ROWS[1])
        state["shot_documents"] = prompt._store_prompt_shot_document(inactive)["shot_documents"]
        node._hmb_write_merged_prompt_state(prompt._json_dumps(state))
        with (mock.patch("_hmb_shot_routing.shot_edit_locks", return_value=[ROWS[1]]),
              mock.patch.object(prompt, "_select_prompt_shot_document", wraps=prompt._select_prompt_shot_document) as select):
            node._hmb_check_locked_prompt_documents(state)
            select.assert_not_called()
            inactive["text"][next(iter(prompt.TEXT_FIELD_DEFAULTS))] = "Edited locked shot"
            state["shot_documents"] = prompt._store_prompt_shot_document(inactive)["shot_documents"]
            with mock.patch("_hmb_shot_routing.assert_shot_editable", side_effect=ValueError("locked")):
                with self.assertRaisesRegex(ValueError, "locked"):
                    node._hmb_check_locked_prompt_documents(state)
            select.assert_called_once()

    def test_prepared_pages_normalize_visible_body_once_and_isolate_every_archive(self):
        node, state = fixture()
        state["images"][0]["label"] = "active"
        archived = deepcopy(state)
        archived["shot"] = deepcopy(ROWS[1])
        archived["images"][0]["label"] = "second"
        state["shot_documents"] = prompt._store_prompt_shot_document(archived)["shot_documents"]
        node._hmb_write_merged_prompt_state(prompt._json_dumps(state))
        original = deepcopy(node._current_state())
        normalized = prompt._normalize_state(original)
        expected = [prompt._select_prompt_shot_document(deepcopy(normalized), row) for row in ROWS]
        seen = []
        normalize = prompt._normalize_state
        active_reads = []

        def validate(raw):
            if raw.get("shot", {}).get("shot_uuid") == ROWS[0]["shot_uuid"]:
                active_reads.append(True)
            return normalize(raw)

        def route(view, selected, **kwargs):
            seen.append(selected)
            selected["shot_documents"]["sentinel"] = "private"
            selected["images"][0]["label"] += "!"
            selected["image_asset"]["shot_catalog"].clear()
            return selected, [], [], False, False

        with (mock.patch.object(prompt, "_normalize_state", side_effect=validate),
              mock.patch.object(prompt.HMBPromptLibrary, "_apply_exact_shot_routes",
                                autospec=True, side_effect=route)):
            node._hmb_prepare_prompt_shot_views()
        self.assertEqual(len(active_reads), 1)
        self.assertEqual(len(seen), len(ROWS))
        for page, prior in zip(seen, expected):
            prior["shot_documents"]["sentinel"] = "private"
            prior["images"][0]["label"] += "!"
            prior["image_asset"]["shot_catalog"].clear()
            self.assertEqual(page, prior)
        self.assertEqual(node._current_state(), original)

    def test_prepared_display_views_preserve_registered_owner_and_picker_authoring_archive(self):
        node, state = fixture()
        key = prompt._prompt_document_key(state["shot"])
        record = {"source": object(), "video_uids": ("exact-video-uid",),
                  "before": {}, "after": None}
        archive = {key: record}
        node._hmb_deleted_picker_authoring = archive
        node._hmb_prompt_shot_views = {}
        raw_before = node._current_state()
        observed = []

        def route(view, selected, **kwargs):
            self.assertIs(kwargs.get("already_normalized"), True)
            self.assertEqual(selected, prompt._normalize_state(selected))
            observed.append((view is not node,
                getattr(view, "_hmb_execution_registered_owner", None) is node))
            # This real helper consumes its shared record only for a canonical
            # editor commit. A display-only shallow copy must retain the owner
            # marker so warming pages cannot consume that authored archive.
            view._restore_deleted_picker_authoring(selected, ["exact-video-uid"])
            return selected, [], [], True, True

        with (mock.patch.object(prompt.HMBPromptLibrary, "_apply_exact_shot_routes",
                  autospec=True, side_effect=route),
              mock.patch.object(prompt, "_build_prompt_package",
                  side_effect=lambda selected: "Ready " + prompt._prompt_document_key(selected["shot"]))):
            changed = node._hmb_prepare_prompt_shot_views()

        self.assertEqual(observed, [(True, True)] * 5)
        self.assertEqual(len(changed), 5)
        self.assertIs(node._hmb_deleted_picker_authoring, archive)
        self.assertIs(archive.get(key), record)
        self.assertEqual(node._current_state(), raw_before)
        self.assertEqual(len(node._hmb_prompt_shot_views), 5)

    def test_exact_execution_facade_uses_own_reader_instead_of_owner_selector_cache(self):
        node, state = fixture()
        view = copy(node)
        selected = deepcopy(state)
        selected["shot"] = deepcopy(ROWS[2])
        view._current_state = lambda: deepcopy(selected)
        self.assertEqual(node._hmb_shot_channel_subscription()["shot_uuid"], ROWS[0]["shot_uuid"])
        self.assertEqual(view._hmb_shot_channel_subscription()["shot_uuid"], ROWS[2]["shot_uuid"])
        self.assertTrue(view._hmb_shot_manager_enabled())
        self.assertEqual(len(view._hmb_prompt_shot_subscriptions()), 5)

    def rejected(self, node, incoming):
        with (mock.patch.object(node, "_hmb_apply_manual_rebind", return_value=False),
              mock.patch.object(node, "_merge_widget_revision_axes", side_effect=lambda value, **_: value),
              mock.patch.object(node, "_widget_state_write_is_stale", return_value=False),
              mock.patch.object(node, "_hmb_filter_prompt_widget_write", side_effect=lambda value, **_: value),
              mock.patch.object(prompt.DataNode, "set_parameter_value",
                  side_effect=RuntimeError("Synthetic native write rejected"))):
            with self.assertRaisesRegex(RuntimeError, "Synthetic native write rejected"):
                node.set_parameter_value(prompt.WIDGET_PARAMETER_NAME, prompt._json_dumps(incoming))

    def test_rejected_catalog_replacement_keeps_original_ready_view_and_selector(self):
        node, state = fixture()
        old = {name: getattr(node, name) for name in (
            "_hmb_last_accepted_widget_state", "_hmb_last_accepted_widget_revisions",
            "_hmb_prompt_selector_projection", "_hmb_prompt_view_catalog_keys",
            "_hmb_last_accepted_manual_rebind_pending")}
        incoming = deepcopy(state)
        incoming["image_asset"]["shot_catalog"][2].update(
            shot_uuid="44444444-4444-4444-8444-000000000003", name="Rejected replacement")
        incoming[prompt.UI_EDIT_REVISION_KEY] += 1
        self.rejected(node, incoming)
        for name, value in old.items():
            self.assertIs(getattr(node, name), value, name)
        self.assertEqual(node._hmb_prompt_selector_state()["shot"], state["shot"])
        self.assertEqual(node._hmb_prompt_shot_view(channel_uuid=CHANNEL,
            shot_uuid=ROWS[2]["shot_uuid"])["visible_prompt"], "Original saved Shot 3 view")
        self.assertFalse(node._hmb_prompt_shot_view(channel_uuid=CHANNEL,
            shot_uuid=incoming["image_asset"]["shot_catalog"][2]["shot_uuid"]))

    def test_rejected_manual_notice_cannot_disable_previously_ready_view(self):
        node, state = fixture()
        incoming = deepcopy(state)
        incoming["manual_rebind"] = dict(required=True, expected_source_digest="b" * 64)
        self.rejected(node, incoming)
        self.assertFalse(node._hmb_last_accepted_manual_rebind_pending[1])
        self.assertTrue(node._hmb_prompt_shot_view(channel_uuid=CHANNEL,
            shot_uuid=ROWS[2]["shot_uuid"]))

    def test_legacy_absent_projection_fields_remain_absent_guards_after_rejection(self):
        node, state = fixture()
        for name in ("_hmb_prompt_selector_projection", "_hmb_prompt_view_catalog_keys",
                     "_hmb_last_accepted_manual_rebind_pending"):
            # Older nodes stored these guards directly. Current nodes derive
            # them from HMB_UI_STATE; simulate the same unindexed document.
            if isinstance(getattr(type(node), name, None), property):
                setattr(node, name, None)
            else:
                node.__dict__.pop(name, None)
            self.assertIsNone(getattr(node, name, None))
        self.rejected(node, state)
        self.assertIsNone(node._hmb_prompt_selector_projection)
        self.assertIsNone(node._hmb_prompt_view_catalog_keys)
        self.assertIsNone(node._hmb_last_accepted_manual_rebind_pending)
        self.assertTrue(node._hmb_prompt_shot_view(channel_uuid=CHANNEL,
            shot_uuid=ROWS[2]["shot_uuid"]))

    def test_same_visible_page_with_inactive_document_edit_is_not_presentation_only(self):
        node, state = fixture()
        field = next(iter(prompt.TEXT_FIELD_DEFAULTS))
        inactive = deepcopy(state)
        inactive["shot"] = deepcopy(ROWS[2])
        inactive["text"][field] = "Original inactive literal"
        inactive = prompt._store_prompt_shot_document(inactive)
        state["shot_documents"] = inactive["shot_documents"]
        node._hmb_write_merged_prompt_state(prompt._json_dumps(state))
        node._hmb_remember_prompt_shot_view(inactive, "Original inactive public page")
        incoming = deepcopy(state)
        key = prompt._prompt_document_key(ROWS[2])
        stored = prompt._parse_state(incoming["shot_documents"][key])
        stored["text"][field] = "New inactive literal from merged pending UI edit"
        incoming["shot_documents"][key] = prompt._json_dumps(stored)
        incoming["ui"]["shot_editor_expanded"] = False
        incoming[prompt.UI_EDIT_REVISION_KEY] += 1
        with mock.patch.object(node, "_schedule_prompt_sync") as schedule:
            node.set_parameter_value(prompt.WIDGET_PARAMETER_NAME, prompt._json_dumps(incoming))
        schedule.assert_called_once_with(source_burst=False, publish_shot_media=False)
        self.assertEqual(prompt._parse_state(node._current_state()["shot_documents"][key])["text"][field],
            "New inactive literal from merged pending UI edit")

    def test_unchanged_active_output_refreshes_only_edited_inactive_consumer_and_isolates_failure(self):
        from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
        node, state = fixture()
        edited = deepcopy(state)
        edited["shot"] = deepcopy(ROWS[2])
        edited["text"][next(iter(prompt.TEXT_FIELD_DEFAULTS))] = "Edited exact inactive Shot 3"
        key = prompt._prompt_document_key(ROWS[2])
        image_source = SimpleNamespace(_hmb_node_deleted=False)
        node._hmb_connected_source_nodes[prompt.SHOT_ASSET_INPUT_PARAMETER_NAME] = image_source
        node._hmb_registered_image_shot_source = image_source
        node._hmb_validated_route_content = {"image_asset": (id(image_source),)}
        node._hmb_verified_image_execution_key = prompt._prompt_document_key(state["shot"])
        node._hmb_last_prompt_output = "Stable active Shot 1"
        node._hmb_remember_prompt_shot_view(state, "Stable active Shot 1")
        node._hmb_last_machine_prompt_output = "Stable private active Shot 1"
        node._hmb_last_prompt_semantic_fingerprint = "stable-active-fingerprint"
        node._hmb_current_shot_images = []
        node._hmb_current_shot_videos = []
        node._hmb_pending_prompt_notification = None
        node.parameter_output_values.update(PROMPT_OUT="Stable active Shot 1",
            SHOT_IMAGE_OUT=[], SHOT_VIDEO_OUT=[])
        observed = []
        def hydrate(source, parameter):
            self.assertIs(source, node)
            self.assertEqual(parameter, "PROMPT_OUT")
            observed.append(node._hmb_prompt_shot_view(channel_uuid=CHANNEL,
                shot_uuid=ROWS[2]["shot_uuid"])["visible_prompt"])
        failed = SimpleNamespace(lock=False,
            _hmb_shot_channel_subscription=mock.Mock(side_effect=RuntimeError("Deleted target")),
            _hmb_hydrate_shot_prompt_from_source=mock.Mock())
        target = SimpleNamespace(lock=False, _hmb_shot_channel_subscription=lambda: ROWS[2],
            _hmb_hydrate_shot_prompt_from_source=mock.Mock(side_effect=hydrate))
        other = SimpleNamespace(lock=False, _hmb_shot_channel_subscription=lambda: ROWS[1],
            _hmb_hydrate_shot_prompt_from_source=mock.Mock())
        locked = SimpleNamespace(lock=True, _hmb_shot_channel_subscription=lambda: ROWS[2],
            _hmb_hydrate_shot_prompt_from_source=mock.Mock())
        foreign = SimpleNamespace(lock=False, _hmb_shot_channel_subscription=lambda: ROWS[2],
            _hmb_hydrate_shot_prompt_from_source=mock.Mock())
        edges = [SimpleNamespace(source_node=node, target_node=item)
            for item in (failed, other, locked, target, target)]
        edges.append(SimpleNamespace(source_node=object(), target_node=foreign))
        failed._hmb_invalidate_shot_stage = mock.Mock(side_effect=RuntimeError("Deleted target"))
        target._hmb_invalidate_shot_stage = mock.Mock()
        foreign._hmb_invalidate_shot_stage = mock.Mock()
        edges[0].target_parameter = SimpleNamespace(name="SHOT_PROMPT_IN")
        for edge in edges[3:]:
            edge.target_parameter_name = "SHOT_PROMPT_IN"
        connections = SimpleNamespace(get_outgoing_connections_from_parameter=lambda *args: edges)
        flow = SimpleNamespace(get_connections=lambda: connections)
        def prepare(*, media_edit=False):
            node._hmb_remember_prompt_shot_view(edited, "Ready edited inactive Shot 3")
            return {key}
        before_outputs = deepcopy(dict(node.parameter_output_values))
        # A detached real SDK node must not use the focused workflow's edges.
        # Give it this fixture's owner. Older hosts expose only FlowManager.
        owner = (mock.patch.object(node, "_workflow", SimpleNamespace(
                    closed=False, flows=SimpleNamespace(connections=connections)))
                 if hasattr(node, "_workflow") else mock.patch.object(GriptapeNodes, "FlowManager", return_value=flow))
        with (owner,
              mock.patch.object(node, "_compile_current_prompt_pair", return_value=(state,
                  "Stable active Shot 1", "Stable private active Shot 1", "stable-active-fingerprint")),
              mock.patch.object(node, "_hmb_prepare_prompt_shot_views", side_effect=prepare),
              mock.patch.object(node, "_hmb_prompt_shot_document", side_effect=AssertionError("Display built execution document")),
              mock.patch.object(prompt, "_stage_and_notify_prompt_output", side_effect=AssertionError("Display republished unchanged active output"))):
            node._sync_prompt_output_from_state()
        self.assertEqual(observed, ["Ready edited inactive Shot 3"])
        failed._hmb_invalidate_shot_stage.assert_called_once_with(CHANNEL, ROWS[2]["shot_uuid"])
        target._hmb_invalidate_shot_stage.assert_called_once_with(CHANNEL, ROWS[2]["shot_uuid"])
        foreign._hmb_invalidate_shot_stage.assert_not_called()
        target._hmb_hydrate_shot_prompt_from_source.assert_called_once_with(node, "PROMPT_OUT")
        for item in (failed, other, locked, foreign):
            item._hmb_hydrate_shot_prompt_from_source.assert_not_called()
        self.assertEqual(dict(node.parameter_output_values), before_outputs)


if __name__ == "__main__":
    unittest.main(verbosity=2)
