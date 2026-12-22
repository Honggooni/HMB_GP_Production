"""Gallery cut-workflow contract with a real bridge and wholly synthetic HTTP responses."""
from copy import deepcopy
from io import BytesIO
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from uuid import UUID

ROOT = Path(os.environ.get("HMB_PICKER_TEST_ROOT") or os.environ.get("HMB_MODE_TEST_LIBRARY_ROOT")
            or Path(__file__).resolve().parents[2]).resolve(strict=True)
sys.path.insert(0, str(ROOT))
import HMBSeedanceGeneration as generation
import _hmb_broker_transport as transport
import _hmb_review as review

ORIGIN = "https://fixture.invalid/mounted"
TASK = "gallery:test-1"
ROUTE = ORIGIN + "/api/v1/reviews/tasks/gallery%3Atest-1/cut-workflow/"
PROJECT = "superwings12"
BASE = {"schema": "hmb-review-cut-workflow-v1", "task_id": TASK}
KEYS = ["e201s002c001", "e201s005c001"]
TOKEN = "a" * 64


def preview():
    return {**BASE, "action": "submit", "can_apply": True, "binding_required": False,
            "self_revision": False, "requires_reason": False, "prior_approvals": [], "blockers": [],
            "warnings": [{"code": "other_owner_confirmed", "message": "PRIVATE_TEXT"}],
            "cuts": [{"key": key, "pending_tasks": [{"task_id": "other"}] if i else [],
                      "pending_count": i, "state": "", "selected": True} for i, key in enumerate(KEYS)],
            "identity": {"owner_user_id": 17, "episode": "e201", "project_id": PROJECT,
                         "project_name": "슈퍼윙즈12", "cuts": [{"key": key} for key in KEYS]},
            "request_payload": {"action": "submit", "cut_keys": KEYS, "prior_task_ids": []},
            "check_token": TOKEN,
            "notification_preview": {"task_id": TASK, "owner_user_id": 17, "kind": "submit",
                                     "prior_task_ids": [], "cut_keys": KEYS, "body": "PRIVATE_TEXT"}}


class MockPortal:
    def __init__(self):
        self.plan = preview()
        self.actor = 17
        self.mode = "ok"
        self.receipt = None
        self.calls = []
        self.credential = "SYNTHETIC_ONLY"
        self.workflow = None
        self.star_plan = None
        self.modern = False
        self.receipt_override = {}
        self.inner_override = {}

    def current_contract(self, direct=True):
        self.modern = True
        self.plan = preview()
        self.workflow = None
        # The CGT representative is the first bound cut, even when it sorts last.
        self.plan["identity"]["cuts"].reverse()
        cuts = [{"key": key, "state": "", "version": 0, "pending_count": 0, "pending_tasks": []}
                for key in reversed(KEYS)]
        self.plan.update(direct_cgt_action=direct, owner_replacements={}, related_work_resets={},
                         confirmation_reset={"active": False}, cuts=[{**c, "selected": True} for c in cuts])
        if direct:
            self.workflow = {**BASE, "identity": deepcopy(self.plan["identity"]), "direct_cgt_actions": True,
                             "can_submit": True, "submit_resolution_block": None, "binding_required": False,
                             "binding_review_required": False, "confirmation_reset": {"active": False},
                             "legacy_task_actions": [], "self_revision": False, "confirmation_state": "", "cuts": cuts}

    def snapshot(self, result):
        notice = {**self.plan["notification_preview"], "reason": "", "continuation_task_ids": []}
        cuts = [{"key": k, "cut_key": k, "task_id": TASK, "version": 1, "state": "pending", "self_revision": 0}
                for k in reversed(KEYS)]
        result.update(replayed=False, notification_preview=notice, omitted_cut_keys=[],
                      state_versions={key: 1 for key in KEYS},
                      self_delivery_read={"actor_user_id": 17, "operation_id": result["request_id"]},
                      cut_workflow={"cuts": cuts, "self_revision": False, "confirmation_state": "pending",
                                    "reason": "", "notification_preview": notice})
        if self.workflow:
            result.update(cgt_action_progress={"state": "processing"})
            if self.modern != "earlier_cgt":
                result.update(cgt_delivery_required=True, cgt_representative=KEYS[-1], cgt_project=PROJECT)
        result.update(self.receipt_override)

    def open(self, req, timeout):
        assert req.get_header("Authorization") == "Bearer " + self.credential
        payload = json.loads(req.data) if req.data else None
        if req.full_url == ORIGIN + "/api/me":
            assert req.method == "GET" and payload is None
            result = {"id": self.actor, "enabled": 1, "approval_status": "approved"}
            if self.mode == "switch":
                self.credential = "REPLACED_SYNTHETIC"
        else:
            assert req.full_url.startswith(ROUTE), req.full_url
            action = req.full_url[len(ROUTE):]
            self.calls.append(action)
            workflow = {**BASE, "identity": preview()["identity"]}
            if self.mode == "wrong_owner":
                workflow["identity"]["owner_user_id"] = 18
            if action == "star-preview":
                assert req.method == "POST" and payload == {}
                result = {**BASE, "cut_workflow": self.workflow} if self.workflow else {**BASE, "preview": self.star_plan or self.plan}
            elif action == "preview":
                assert (self.workflow or self.star_plan) and req.method == "POST" and payload == {"action": "submit"}
                result = self.plan
            elif action == "apply":
                assert req.method == "POST" and str(UUID(payload["request_id"])) == payload["request_id"]
                assert payload == {**preview()["request_payload"], "check_token": TOKEN,
                                   "request_id": payload["request_id"]}
                if self.mode == "conflict":
                    raise HTTPError(req.full_url, 409, "Conflict", {"Content-Type": "application/json"},
                                    BytesIO(b'{"error":"PRIVATE_TEXT"}'))
                self.receipt = result = {**BASE, "applied": True, "action": "submit", "cut_workflow": workflow,
                                         "request_id": payload["request_id"], "operation_id": payload["request_id"],
                                         "cut_keys": KEYS, "affected_task_ids": [TASK], "confirmation_state": "pending"}
                if self.modern:
                    self.snapshot(result)
                if self.mode in ("lost", "delayed"):
                    raise TimeoutError("PRIVATE_TEXT")
                if self.mode == "wrong_receipt":
                    self.receipt["action"] = "approve"
            else:
                assert req.method == "GET" and payload is None
                assert action == "status?request_id=" + self.receipt["request_id"]
                result = {**BASE, "cut_workflow": workflow, "operation": None if self.mode == "delayed" else self.receipt}
                if self.modern:
                    operation = {**self.receipt, "result": {**self.receipt, **self.inner_override}}
                    result = {**BASE, "receipt_lookup": True, "operation": None if self.mode == "delayed" else operation}
        reply = BytesIO(json.dumps(result).encode("utf-8"))
        reply.geturl = lambda: req.full_url
        return reply


class GalleryReport(unittest.TestCase):
    def setUp(self):
        assert Path(review.__file__).parent == Path(generation.__file__).parent == ROOT
        self.portal = MockPortal()
        self.home = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=self.home))
        self.enterContext(patch.object(transport, "_broker_load_token", side_effect=lambda **_: self.portal.credential))
        self.enterContext(patch.object(transport, "_broker_clear_token", side_effect=AssertionError("No credential writes")))
        self.enterContext(patch.object(transport, "_broker_log_transport_error"))
        self.enterContext(patch("socket.socket.connect", side_effect=AssertionError("Network forbidden")))
        self.enterContext(patch("socket.create_connection", side_effect=AssertionError("Network forbidden")))
        self.enterContext(patch.object(review, "_REPORT_PLANS", {}))

    def bridge(self):
        return generation._HMBAIBrokerBridge(opener=self.portal, server_url=ORIGIN)

    def preview(self):
        return review.gallery_report_preview(self.bridge(), TASK, PROJECT)

    def submit(self, plan):
        return review.gallery_report_submit(self.bridge(), TASK, PROJECT, plan)

    def test_explicit_once(self):
        message, plan = self.preview()
        for text in KEYS + ["다른 제작자", "1건 → 2건"]:
            self.assertIn(text, message)
        for value in ("PRIVATE_TEXT", "SYNTHETIC", TOKEN):
            self.assertNotIn(value, message)
        self.assertEqual(self.portal.calls, ["star-preview"])
        self.assertIn("접수", self.submit(plan))
        with self.assertRaises(review.GalleryReportError):
            self.submit(plan)
        self.assertEqual(self.portal.calls, ["star-preview", "apply"])
        self.assertFalse(list(Path(self.home).rglob("*.json")))

    def test_current_plain_and_direct_require_explicit_confirm_once(self):
        for direct in (False, True):
            with self.subTest(direct=direct):
                self.portal = MockPortal()
                self.portal.current_contract(direct)
                if direct:
                    self.portal.plan["warnings"].append({"code": "cgt_delivery_waiting", "message": "PRIVATE_TEXT"})
                message, plan = self.preview()
                expected = ["star-preview"] + (["preview"] if direct else [])
                self.assertEqual(self.portal.calls, expected)
                self.assertEqual("CGT" in message, direct)
                self.assertNotIn("PRIVATE_TEXT", message)
                self.assertIn("0건 → 1건", message)
                self.assertIn("접수", self.submit(plan))
                with self.assertRaises(review.GalleryReportError):
                    self.submit(plan)
                self.assertEqual(self.portal.calls, expected + ["apply"])
                self.assertFalse(list(Path(self.home).rglob("*.json")))

    def lead_star(self):
        self.portal = MockPortal()
        self.portal.current_contract(direct=False)
        self.portal.star_plan = deepcopy(self.portal.plan)
        self.portal.star_plan.update(action="self_complete", phase="submit", check_token="c" * 64,
                                     step_check_token="b" * 64)
        self.portal.star_plan["request_payload"]["action"] = "self_complete"
        return self.portal.star_plan

    def test_owner_lead_requests_fresh_submit_only(self):
        self.lead_star()
        message, plan = self.preview()
        self.assertIn("컨펌", message)
        self.assertEqual(self.portal.calls, ["star-preview", "preview"])
        self.assertEqual(plan["check_token"], TOKEN)
        self.assertEqual(plan["action"], "submit")
        self.assertIn("접수", self.submit(plan))
        self.assertEqual(self.portal.calls, ["star-preview", "preview", "apply"])

    def test_owner_lead_never_approves_or_replaces(self):
        for change in ({"phase":"approve"}, {"phase":None}, {"action":"approve"}, {"action":"withdraw"},
                       {"action":"unapprove"}, {"can_apply":False}, {"owner_replacements":{"old":{}}},
                       {"direct_cgt_action":True}, {"binding_required":True}, {"self_revision":True},
                       {"identity":{**preview()["identity"], "owner_user_id":18}}):
            self.lead_star().update(change)
            with self.subTest(fields=list(change)), self.assertRaises(review.GalleryReportError):
                self.preview()
            self.assertEqual(self.portal.calls, ["star-preview"])
        for what in ("pending", "selected", "changed", "wrong_token", "approval", "binding"):
            star = self.lead_star()
            plan = self.portal.plan
            if what == "pending": star["cuts"][0]["pending_count"] = 1
            if what == "selected": star["cuts"][0]["selected"] = False
            if what == "changed": plan["cuts"][0]["version"] += 1
            if what == "wrong_token": plan["check_token"] = star["check_token"]
            if what == "approval": plan["action"] = "self_complete"
            if what == "binding": plan["identity"]["episode"] = "e203"
            with self.subTest(what=what), self.assertRaises(review.GalleryReportError):
                self.preview()
            self.assertNotIn("apply", self.portal.calls)

    def test_direct_capability_must_authorize_owner_before_preview(self):
        for changes in ({"task_id": "other"}, {"direct_cgt_actions": False}, {"can_submit": False},
                        {"confirmation_state": "pending"}, {"binding_required": True}, {"binding_review_required": True},
                        {"submit_resolution_block": "ineligible"}, {"confirmation_reset": {"active": True}},
                        {"legacy_task_actions": ["approve"]}, {"self_revision": True}, {"cuts": []},
                        {"identity": {**preview()["identity"], "owner_user_id": 18}},
                        {"identity": {**preview()["identity"], "project_id": "katuri8"}}):
            self.portal = MockPortal()
            self.portal.current_contract()
            self.portal.workflow.update(changes)
            with self.subTest(fields=list(changes)), self.assertRaises(review.GalleryReportError):
                self.preview()
            self.assertEqual(self.portal.calls, ["star-preview"])

    def test_earlier_cgt_receipts_without_delivery_binding(self):
        self.portal.current_contract()
        self.portal.modern = "earlier_cgt"
        _, plan = self.preview()
        self.portal.mode = "lost"
        self.assertIn("이전", self.submit(plan))
        self.assertEqual(self.portal.calls, ["star-preview", "preview", "apply", "status?request_id=" + plan["request_id"]])

    def test_direct_rejects_changes_and_replacements_without_warnings(self):
        for changes in ({"owner_replacements": {"prior": {KEYS[0]: "pending"}}},
                        {"related_work_resets": {"prior": {KEYS[1]: 2}}},
                        {"omitted_cut_keys": KEYS}, {"reviewer_correction": True}, {"binding_addition": True},
                        {"warnings": [{"code": "owner_cgt_resubmission"}]}, {"direct_cgt_action": False},
                        {"action": "self_complete"}, {"task_id": "other"}, {"identity": preview()["identity"]},
                        {"confirmation_reset": {"active": True}}):
            self.portal.current_contract()
            self.portal.plan.update(changes)
            with self.subTest(fields=list(changes)), self.assertRaises(review.GalleryReportError):
                self.preview()
        self.portal.current_contract()
        self.portal.plan["cuts"][0]["version"] += 1
        with self.assertRaises(review.GalleryReportError):
            self.preview()
        self.assertNotIn("apply", self.portal.calls)

    def test_current_restart_reconciles_receipt_only(self):
        for direct in (False, True):
            self.portal = MockPortal()
            self.portal.current_contract(direct)
            _, plan = self.preview()
            self.portal.mode = "delayed"
            with self.assertRaisesRegex(review.GalleryReportError, "미확정"):
                self.submit(plan)
            journal, = Path(self.home).rglob("*.json")
            self.assertEqual(set(json.loads(journal.read_bytes())), {"scope", "request_id", "cut_keys", "cgt_representative"})
            review._REPORT_PLANS.clear()
            self.portal.mode = "ok"
            self.portal.inner_override = {"action": "approve"}
            with self.assertRaisesRegex(review.GalleryReportError, "미확정"):
                self.preview()
            self.portal.inner_override = {}
            message, restored = self.preview()
            self.assertIsNone(restored)
            self.assertIn("이전", message)
            self.assertFalse(journal.exists())
            self.assertEqual(self.portal.calls, ["star-preview"] + (["preview"] if direct else []) +
                             ["apply"] + ["status?request_id=" + plan["request_id"]] * 3)

    def test_current_mismatched_receipts_stay_unresolved(self):
        for changes in ({"affected_task_ids": [TASK, "prior"]}, {"cgt_project": "katuri8"},
                        {"cgt_representative": KEYS[0]}, {"cgt_delivery_required": False},
                        {"notification_preview": {**preview()["notification_preview"], "owner_user_id": 18}},
                        {"self_delivery_read": {"actor_user_id": 18, "operation_id": "other"}},
                        {"state_versions": {KEYS[0]: 1, KEYS[1]: 2}}, {"operation_id": "other"},
                        {"owner_replacements": {"prior": KEYS}}, {"cut_keys": [KEYS[0]]}):
            self.portal = MockPortal()
            self.portal.current_contract()
            self.portal.receipt_override = changes
            _, plan = self.preview()
            with self.subTest(fields=list(changes)), self.assertRaisesRegex(review.GalleryReportError, "미확정"):
                self.submit(plan)
            with self.assertRaisesRegex(review.GalleryReportError, "미확정"):
                self.preview()
            self.assertEqual(self.portal.calls.count("apply"), 1)
            self.portal.receipt_override = {}
            self.portal.snapshot(self.portal.receipt)
            self.portal.receipt.update(affected_task_ids=[TASK], operation_id=plan["request_id"], cut_keys=KEYS)
            self.portal.receipt.pop("owner_replacements", None)
            self.assertIsNone(self.preview()[1])

    def test_rejected_previews(self):
        for changes in ({"action": "approve"}, {"action": "withdraw"}, {"can_apply": False}, {"task_id": "other"},
                        {"check_token": ""}, {"binding_required": True}, {"requires_reason": True},
                        {"self_revision": True}, {"blockers": [{}]}, {"prior_approvals": [{}]},
                        {"warnings": [{"code": "new"}]}, {"request_payload": {"action": "approve"}},
                        {"identity": {**preview()["identity"], "owner_user_id": 18}},
                        {"identity": {**preview()["identity"], "project_id": "katuri8"}},
                        {"cuts": [preview()["cuts"][0]] * 2},
                        {"cuts": [{**row, "pending_count": 2} for row in preview()["cuts"]]},
                        {"cuts": [{**row, "state": "confirmed"} for row in preview()["cuts"]]}):
            self.portal.plan = {**preview(), **changes}
            with self.subTest(fields=list(changes)), self.assertRaises(review.GalleryReportError):
                self.preview()
        self.assertNotIn("apply", self.portal.calls)

    def test_account_project_target_or_selection_changed(self):
        for target, project, actor in ((TASK, PROJECT, 18), (TASK, "katuri8", 17), ("other", PROJECT, 17)):
            self.portal.actor = 17
            _, plan = self.preview()
            self.portal.actor = actor
            with self.assertRaises(review.GalleryReportError):
                review.gallery_report_submit(self.bridge(), target, project, plan)
        _, plan = self.preview()
        with self.assertRaises(review.GalleryReportError):
            self.submit({**plan, "action": "withdraw"})
        _, plan = self.preview()
        self.portal.mode = "switch"
        with self.assertRaises(review.GalleryReportError):
            self.submit(plan)
        self.assertNotIn("apply", self.portal.calls)
        self.assertFalse(list(Path(self.home).rglob("*.json")))

    def test_result_lost_then_recovered_after_restart(self):
        _, plan = self.preview()
        self.portal.mode = "delayed"
        with self.assertRaisesRegex(review.GalleryReportError, "미확정"):
            self.submit(plan)
        journal, = Path(self.home).rglob("*.json")
        record = json.loads(journal.read_bytes())
        self.assertEqual(set(record), {"scope", "request_id", "cut_keys"})
        self.assertEqual(record["request_id"], plan["request_id"])
        review._REPORT_PLANS.clear()
        with self.assertRaisesRegex(review.GalleryReportError, "미확정"):
            self.preview()
        self.portal.mode = "ok"
        message, restored = self.preview()
        self.assertIsNone(restored)
        self.assertIn("이전", message)
        self.assertFalse(journal.exists())
        self.assertEqual(self.portal.calls, ["star-preview", "apply"] + ["status?request_id=" + plan["request_id"]] * 3)

    def test_lost_and_reconciled(self):
        _, plan = self.preview()
        self.portal.mode = "lost"
        self.assertIn("이전", self.submit(plan))
        self.assertEqual(self.portal.calls, ["star-preview", "apply", "status?request_id=" + plan["request_id"]])

    def test_invalid_receipt_never_accepted(self):
        _, plan = self.preview()
        self.portal.mode = "wrong_receipt"
        with self.assertRaisesRegex(review.GalleryReportError, "미확정"):
            self.submit(plan)
        with self.assertRaisesRegex(review.GalleryReportError, "미확정"):
            self.preview()
        self.assertEqual(self.portal.calls.count("apply"), 1)

    def test_wrong_owner_receipt_is_unresolved(self):
        _, plan = self.preview()
        self.portal.mode = "wrong_owner"
        with self.assertRaisesRegex(review.GalleryReportError, "미확정"):
            self.submit(plan)
        self.portal.mode = "ok"
        self.assertIsNone(self.preview()[1])
        self.assertEqual(self.portal.calls.count("apply"), 1)

    def test_conflict_requires_new_preview(self):
        _, plan = self.preview()
        self.portal.mode = "conflict"
        with self.assertRaisesRegex(review.GalleryReportError, "적용되지"):
            self.submit(plan)
        self.assertEqual(self.portal.calls, ["star-preview", "apply"])
        self.assertFalse(list(Path(self.home).rglob("*.json")))

    def test_concurrent_submit_is_excluded(self):
        _, plan = self.preview()
        with review._report_session(self.bridge(), TASK, PROJECT):
            with self.assertRaisesRegex(review.GalleryReportError, "이미 확인"):
                self.submit(plan)
        self.assertEqual(self.portal.calls, ["star-preview"])
        self.assertIn("접수", self.submit(plan))


if __name__ == "__main__":
    unittest.main()
