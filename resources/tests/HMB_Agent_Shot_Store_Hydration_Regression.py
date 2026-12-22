"""Saved Agent store hydration must precede the first live callback.

Uses the clean CI SDK setter's real initial_setup contract (no before/after
hooks); no after_deserialize repair, model, graph, or network is involved.
"""
from __future__ import annotations

import copy
import importlib.util
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
from _hmb_seedance_clean_ci_stubs import install_clean_ci_griptape_stubs
install_clean_ci_griptape_stubs()
spec = importlib.util.spec_from_file_location("hmb_agent_store_hydration_target", ROOT / "HMBAgentLibrary.py")
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
Agent = module.HMBAgentLibrary
STORE = module._AGENT_SHOT_STORE_PARAMETER


def saved_store():
    def slot(label):
        return {"values": {"prompt": "Authored " + label, "model": "model-" + label,
            "model_provider": "provider-" + label, "tools": [], "rulesets": []},
            "children": {}, "outputs": {"output": "Previous " + label, "logs": "", "agent": None},
            "result": {"status": "succeeded", "run_id": "saved-" + label}}
    slots = {"__hmb_only__": slot("independent"), "__hmb_default_settings__": slot("default")}
    slots.update({"channel\x1fshot-" + str(number): slot(str(number)) for number in range(1, 4)})
    return {"schema": module._AGENT_SHOT_STORE_SCHEMA, "version": 1, "manager": True,
        "editor_expanded": True, "active": "channel\x1fshot-2", "slots": slots,
        "results": {"channel\x1fshot-1": {"run_id": "preserved-result"}},
        "migration_archives": {"Legacy Agent": {"preserved": "Archived independent settings"}}}


def node_fixture():
    node = object.__new__(Agent)
    node.name = "Synthetic saved Agent"
    node.parameters = {}
    node.parameter_values = {}
    node.parameter_output_values = {}
    node._hmb_node_deleted = False
    node._hmb_shot_store_syncing = False
    node._hmb_slot_switching = False
    node._hmb_shot_slots = {}
    node._hmb_active_slot_key = "__hmb_only__"
    node._hmb_shot_results = {}
    node._hmb_agent_migration_archives = {}
    node._hmb_shot_manager_mode = True
    node._hmb_shot_editor_expanded = True
    node._hmb_shot_context = {}
    for name in (STORE, "additional_context"):
        node.add_parameter(module.Parameter(name=name, default_value={}, type="dict"))
    node._native_parameter_value = lambda name, default=None: node.parameter_values.get(name, default)
    node.after_deserialize = Mock(side_effect=AssertionError("No deserialization repair is permitted"))
    node._refresh_agent_shot_route = Mock(side_effect=AssertionError("Hydration must not route"))
    node._refresh_routed_prompt_preview = Mock(side_effect=AssertionError("Hydration must not compile"))
    return node


class AgentStoreHydrationTests(unittest.TestCase):
    def reset_fixture(self):
        node = node_fixture()
        raw = saved_store()
        active = raw["active"]
        raw["slots"]["channel\x1fshot-1"]["publication_warnings"] = {"store": "Retry"}
        raw["results"][active] = {"result": {"run_id": "saved-2"}, "text": "Previous 2"}
        node.set_parameter_value(STORE, copy.deepcopy(raw), initial_setup=True)
        node._hmb_shot_catalog_snapshot = {"channel_uuid": "channel",
            "shots": [{"number": n, "shot_uuid": f"shot-{n}"} for n in (1, 2, 3)]}
        node._hmb_shot_channel_subscription = Mock(return_value=dict(
            enabled=True, channel_uuid="channel", shot_uuid="shot-2", shot_number=2))
        node._hmb_shot_execution_locks = {}
        node._hmb_shot_result_lock = threading.RLock()
        node._hmb_shot_workers = {}
        node._hmb_shot_request_records = {}
        node._hmb_verified_shot_inputs = {active: {"digest": "verified"}}
        node._hmb_shot_run_status = {active: "succeeded"}
        node._hmb_stage_revisions = {active: 8}
        node._hmb_completed_stage_revisions = {active: 8}
        node._hmb_stage_receivers = {active: {"receiver"}}
        node._hmb_restore_current_ui = Mock()
        node._hmb_project_shot_outputs = Mock()
        node._hmb_notify_shot_preview = Mock()
        return node, raw

    def test_reset_clears_result_without_changing_prompt_or_other_slots(self):
        node, raw = self.reset_fixture()
        key = raw["active"]
        other = node._hmb_shot_execution_locks["channel\x1fshot-3"] = threading.Lock()
        with other:
            self.assertTrue(node._hmb_reset_selected_shot())
        expected = copy.deepcopy(raw)
        expected["results"].pop(key)
        expected["slots"][key].update(result={}, outputs={"output": "", "logs": "", "agent": {}})
        self.assertEqual(node.parameter_values[STORE], expected)
        self.assertEqual(node._hmb_stage_revisions, {key: 9})
        self.assertNotIn(key, node._hmb_completed_stage_revisions)
        self.assertNotIn(key, node._hmb_stage_receivers)
        self.assertNotIn(key, node._hmb_verified_shot_inputs)
        restored = node_fixture()
        restored.set_parameter_value(STORE, copy.deepcopy(node.parameter_values[STORE]), initial_setup=True)
        self.assertEqual(restored._hmb_shot_results, expected["results"])
        self.assertEqual(restored._hmb_shot_slots, expected["slots"])
        node._hmb_notify_shot_preview.assert_called_once_with(channel_uuid="channel", shot_uuid="shot-2")

    def test_reset_closed_row_without_projection(self):
        node, raw = self.reset_fixture()
        target = node._hmb_shot_catalog_snapshot["shots"][0]
        self.assertTrue(node._hmb_reset_selected_shot(target=target))
        expected = copy.deepcopy(raw)
        key = "channel\x1fshot-1"
        expected["results"].pop(key)
        expected["slots"][key].pop("publication_warnings")
        expected["slots"][key].update(result={}, outputs={"output": "", "logs": "", "agent": {}})
        self.assertEqual(node.parameter_values[STORE], expected)
        node._hmb_project_shot_outputs.assert_not_called()
        node._hmb_notify_shot_preview.assert_called_once_with(channel_uuid="channel", shot_uuid="shot-1")

    def test_reset_removes_only_failed_diagnostic_and_keeps_inputs(self):
        node, raw = self.reset_fixture()
        key = raw["active"]
        node._hmb_shot_results.pop(key)
        node._hmb_shot_slots[key].update(result={"status": "failed"}, outputs={"output": "failed"})
        node._hmb_shot_run_status[key] = "failed"
        node._hmb_project_shot_outputs = Mock()
        self.assertTrue(node._hmb_reset_selected_shot())
        expected = copy.deepcopy(raw["slots"])
        cleared = {"output": "", "logs": "", "agent": {}}
        expected[key].update(result={}, outputs=cleared)
        self.assertEqual(node.parameter_values[STORE]["slots"], expected)
        self.assertNotIn(key, node._hmb_shot_run_status)
        node._hmb_project_shot_outputs.assert_called_once_with(key, cleared, {})

    def test_failed_reset_keeps_completion_and_proof_and_releases_the_gate(self):
        node, raw = self.reset_fixture()
        key = raw["active"]
        with patch.object(node, "_hmb_persist_shot_store", side_effect=RuntimeError("SDK rejected store")):
            with self.assertRaisesRegex(RuntimeError, "SDK rejected store"):
                node._hmb_reset_selected_shot()
        self.assertEqual(node.parameter_values[STORE], raw)
        self.assertEqual(node._hmb_stage_revisions, {key: 8})
        self.assertEqual(node._hmb_completed_stage_revisions, {key: 8})
        self.assertEqual(node._hmb_stage_receivers, {key: {"receiver"}})
        self.assertEqual(node._hmb_shot_run_status, {key: "succeeded"})
        self.assertEqual(node._hmb_verified_shot_inputs, {key: {"digest": "verified"}})
        self.assertEqual(node._hmb_shot_results, raw["results"])
        self.assertFalse(node._hmb_shot_execution_locks[key].locked())
        node._hmb_restore_current_ui.assert_not_called()
        self.assertTrue(node._hmb_reset_selected_shot())

    def test_reset_rejects_busy_stale_or_unbound_selection_and_leaves_only_untouched(self):
        node, raw = self.reset_fixture()
        key = raw["active"]
        lock = node._hmb_shot_execution_locks[key] = threading.Lock()
        with lock, self.assertRaises(ValueError):
            node._hmb_reset_selected_shot()
        with patch("_hmb_shot_routing.assert_shot_editable", side_effect=ValueError("render")), self.assertRaises(ValueError):
            node._hmb_reset_selected_shot()
        old = node._hmb_shot_channel_subscription.return_value
        with patch.object(node, "_hmb_shot_channel_subscription", side_effect=[old, dict(old, shot_uuid="shot-3", shot_number=3)]):
            with self.assertRaises(ValueError):
                node._hmb_reset_selected_shot()
        for changes in ({"_hmb_slot_switching": True}, {"_hmb_shot_catalog_snapshot": {}},
                        {"_hmb_manual_rebind": {"required": True}}, {"_hmb_node_deleted": True},
                        {"_hmb_shot_workers": {key: object()}}, {"_hmb_shot_run_status": {key: "preparing"}}):
            with self.subTest(changes=changes), patch.dict(vars(node), changes), self.assertRaises(ValueError):
                node._hmb_reset_selected_shot()
        node._hmb_shot_channel_subscription.return_value.update(shot_uuid="shot-3", shot_number=3)
        with self.assertRaises(ValueError):
            node._hmb_reset_selected_shot()
        node._hmb_explicit_only = True
        self.assertFalse(node._hmb_reset_selected_shot())
        node._hmb_restore_current_ui.assert_not_called()
        self.assertEqual(node.parameter_values[STORE], raw)
        self.assertEqual(node._hmb_completed_stage_revisions, {key: 8})
        self.assertEqual(node._hmb_shot_results, raw["results"])

    def test_initial_store_restores_private_slots_and_active_without_after_hook(self):
        node = node_fixture()
        raw = saved_store()
        after = Mock(wraps=node.after_value_set)
        with patch.object(node, "after_value_set", after):
            node.set_parameter_value(STORE, copy.deepcopy(raw), initial_setup=True)
        after.assert_not_called()
        self.assertEqual(node._hmb_shot_slots, raw["slots"])
        self.assertEqual(node._hmb_active_slot_key, raw["active"])
        self.assertEqual(node._hmb_shot_results, raw["results"])
        self.assertEqual(node._hmb_agent_migration_archives, raw["migration_archives"])
        self.assertEqual(node.parameter_values[STORE], raw)
        node.after_deserialize.assert_not_called()
        self.assertIsNot(node._hmb_shot_slots, raw["slots"])

    def test_first_live_native_write_does_not_replace_five_slots_with_only(self):
        node = node_fixture()
        raw = saved_store()
        node.set_parameter_value(STORE, copy.deepcopy(raw), initial_setup=True)
        # The active native fields are loaded as normal saved properties after
        # the durable store. Its first live callback then captures that body.
        node._hmb_native_slot_snapshot = Mock(return_value=copy.deepcopy(raw["slots"][raw["active"]]))
        node.set_parameter_value("additional_context", "First live source/native callback")
        self.assertEqual(node.parameter_values[STORE], raw)
        self.assertEqual(node._hmb_shot_slots, raw["slots"])
        self.assertEqual(node._hmb_active_slot_key, raw["active"])
        node._hmb_native_slot_snapshot.assert_called_once()

    def test_presentation_persist_before_any_deserialize_repair_keeps_all_slots(self):
        node = node_fixture()
        raw = saved_store()
        node.set_parameter_value(STORE, copy.deepcopy(raw), initial_setup=True)
        for _ in range(20):
            node._hmb_persist_shot_store()
        self.assertEqual(node.parameter_values[STORE], raw)
        self.assertEqual(len(node._hmb_shot_slots), 5)

    def test_authoritative_initial_store_replaces_old_cache_for_undo(self):
        node = node_fixture()
        one = saved_store()
        node.set_parameter_value(STORE, copy.deepcopy(one), initial_setup=True)
        two = copy.deepcopy(one)
        two["active"] = "channel\x1fshot-3"
        two["slots"]["channel\x1fshot-1"]["values"]["prompt"] = "Restored undo text"
        del two["slots"]["__hmb_default_settings__"]
        node.set_parameter_value(STORE, copy.deepcopy(two), initial_setup=True)
        self.assertEqual(node._hmb_shot_slots, two["slots"])
        self.assertEqual(node._hmb_active_slot_key, two["active"])
        self.assertEqual(node.parameter_values[STORE], two)

    def test_invalid_store_does_not_replace_valid_private_cache(self):
        node = node_fixture()
        raw = saved_store()
        node.set_parameter_value(STORE, copy.deepcopy(raw), initial_setup=True)
        node.set_parameter_value(STORE, {"schema": "other", "version": 1, "slots": {}}, initial_setup=True)
        self.assertEqual(node._hmb_shot_slots, raw["slots"])
        self.assertEqual(node._hmb_active_slot_key, raw["active"])

    def test_failed_sdk_assignment_does_not_restore_unaccepted_store(self):
        node = node_fixture()
        with patch.object(module._BaseAgent, "set_parameter_value", side_effect=ValueError("SDK rejected input")):
            with self.assertRaisesRegex(ValueError, "SDK rejected input"):
                node.set_parameter_value(STORE, saved_store(), initial_setup=True)
        self.assertEqual(node._hmb_shot_slots, {})
        self.assertEqual(node._hmb_active_slot_key, "__hmb_only__")


if __name__ == "__main__":
    unittest.main(verbosity=2)
