"""Offline post-save Kling side-journal tests. No real identity, credentials, jobs or sockets."""
import base64
import hashlib
import io
import json
import logging
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, MagicMock, patch
from urllib.error import HTTPError

ROOT = Path(os.environ.get("HMB_TEST_LIBRARY_ROOT", Path(__file__).resolve().parents[2])).resolve(strict=True)
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))
if __name__ == "__main__":
    def offline(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto", "subprocess.Popen"}:
            raise RuntimeError("No network or subprocess permitted")
    sys.addaudithook(offline)

import _hmb_broker_transport as transport
import _hmb_local_render_report as report
import _hmb_kling_publication_media as media
assert Path(report.__file__).resolve().parent == ROOT
assert Path(media.__file__).resolve().parent == ROOT

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

TEXT = "  한글/English ⭐\r\n두 번째  줄, 색감 유지.  "
MOV = b"synthetic-verified-export"
ORIGIN = "https://kling-study.invalid/gateway"
ACCOUNT = "e" * 64
OTHER_ACCOUNT = "f" * 64
GID = "fake-kling-task-01"
TASK = "job-" + "a" * 32
EXPECTED = sha(TEXT.encode("utf-8"))
PROJECT = "superwings12"
MODEL = "kling-4.0"
SHOT = "e206s005c001__"
TOKEN = "fake-local-device-sentinel"
REF = ("audio", 0, "dialogue.wav", "c"*64)
PREFIX = "/api/v1/reviews/tasks/" + TASK + "/"
FIELDS = {"schema", "version", "project_id", "generation_id", "export_sha256", "prompt", "prompt_sha256"}

class KlingPublicationRegression(unittest.TestCase):
    def setUp(self):
        # Windows runners can expose TEMP through a DOS short path. Mirror
        # the canonical outbox used by the real client and media fixtures.
        temp = self.enterContext(tempfile.TemporaryDirectory(prefix="test-journal-"))
        self.root = Path(temp).resolve(strict=True)
        self.saved = self.root / "synthetic.mov"
        self.key = report.event_key_for_generation(MODEL, GID)
        self.path = self.root / (self.key + ".json")
        self.source = report._source_path(self.path)
        self.receipt = dict(schema="hmb-local-generation-event-result", version=1, status="completed",
                            task_id=TASK, generation_id=GID, export_sha256=sha(MOV),
                            settlement_eligible=False, publication_status="published")
        self.remote = dict(schema="hmb-local-generation-prompt-result", version=1,
                           task_id=TASK, generation_id=GID, export_sha256=sha(MOV), project_id=PROJECT,
                           sources="missing", prompt="missing", prompt_sha256=None)
        self.calls = []
        self.sent = []
        self.custom_receipt = {}
        self.after = {}
        self.lost = set()
        self.reject = {}
        self.duplicate_status = False
        self.warnings = io.StringIO()
        handler = logging.StreamHandler(self.warnings)
        report._LOGGER.addHandler(handler)
        self.addCleanup(report._LOGGER.removeHandler,handler)
        self.bridge = MagicMock(server_url=ORIGIN)
        self.principal = self.bridge._reference_principal_scope.return_value.__enter__
        self.principal.return_value = ACCOUNT
        self.bridge._load_access_token.return_value = TOKEN
        self.failures=[]
        def checked_response(*args, **kwargs):
            try:
                return self.respond(*args, **kwargs)
            except (AssertionError, KeyError, AttributeError, TypeError) as exc:
                self.failures.append(exc)
                raise
        self.bridge._opener.open.side_effect = checked_response
        self.sealed = {}
        def dpapi(raw, *, protect):
            if not protect:
                return self.sealed[raw]
            key = hashlib.sha256(raw).digest()
            self.sealed[key] = raw
            return key
        self.wake=report._wake_source_job
        self.enterContext(patch.multiple(report, _source_workers=set(), _outbox=lambda: self.root, _sessions={},
            _sealed_session=Mock(return_value=b"dummy-sealed-session"),
            _HMBAIBrokerBridge=Mock(return_value=self.bridge), _broker_load_token=self.bridge._load_access_token,
            load_broker_base_url=lambda: ORIGIN, resume_pending_reports=Mock(), _wake_source_job=report._source_job))
        self.enterContext(patch.object(transport, "_broker_dpapi", dpapi))
        self.session = report.capture_report_session(ORIGIN)
        self.assertEqual(self.calls, [])
        self.bridge._request_json.assert_not_called()
        self.bridge._load_access_token.assert_not_called()

    def tearDown(self):
        self.assertEqual(self.failures,[])
        text = self.warnings.getvalue()
        self.assertNotIn(TOKEN,text)
        self.assertNotIn(TEXT,text)
        for f in self.root.glob("*.json"):
            body=f.read_text(encoding="utf-8")
            self.assertNotIn(TOKEN,body)
            self.assertNotIn("한글/English",body)
        for method, path in [(c.args[0], c.args[1]) for c in self.bridge._request_json.call_args_list]:
            self.assertEqual((method,path),("GET","/api/me"))

    def respond(self, request, *, timeout):
        self.assertEqual(request.get_header("Authorization"), "Bearer "+TOKEN)
        self.assertEqual(self.saved.read_bytes(), MOV)
        self.assertTrue(request.full_url.startswith(ORIGIN+"/"))
        path = request.full_url[len(ORIGIN):]
        event_read = report._EVENT_PATH + "/" + self.key
        call = {
            ("POST",report._EVENT_PATH):"movie",
            ("GET",event_read):"receipt",
            ("GET",PREFIX+"local-prompt"):"status",
            ("PUT",PREFIX+"local-prompt"):"prompt",
            ("PUT",PREFIX+"casecard"):"card",
        }.get((request.method,path))
        self.calls.append(call)
        self.assertIsNotNone(call)
        if call in self.reject:
            code=self.reject.pop(call)
            raise HTTPError(request.full_url,code,"fixture",{},io.BytesIO())
        status = 200
        if call=="movie":
            self.assertNotIn(TEXT.encode(),request.data.metadata_part)
            self.assertNotIn(b"references",request.data.metadata_part)
            reply=self.receipt
            status=201
        elif call=="receipt":
            reply=self.receipt | self.custom_receipt
        elif call=="status":
            reply=self.remote.copy()
        else:
            status=200 if self.duplicate_status else 201
            self.assertEqual(request.get_header("Idempotency-key"),sha(request.data))
            self.sent.append((call,request.data))
            self.assertEqual(request.get_header("Content-type").split(";")[0], "application/json")
            payload=json.loads(request.data)
            if call=="card":
                self.assertEqual(payload["client_prompt_sha256"],self.digest)
                self.assertEqual(payload["project_id"],PROJECT)
                self.assertEqual(payload["case_id"],sha(GID.encode()))
                self.assertNotIn("prompt",payload)
                self.assertLessEqual(len(request.data),1<<20)
                self.remote["sources"]="recorded" if payload["references"] else "empty"
                reply={"task_id":TASK,"created":status==201,"casecard":payload}
            else:
                self.assertLessEqual(len(request.data),256<<10)
                self.assertEqual(set(payload),FIELDS)
                self.assertEqual(payload,dict(schema="hmb-local-generation-prompt",version=1,project_id=PROJECT,
                    generation_id=GID,export_sha256=sha(MOV),prompt=self.prompt,prompt_sha256=self.digest))
                self.remote.update(prompt="recorded",prompt_sha256=self.digest)
                reply=self.remote.copy()
        if call in self.after:
            self.after.pop(call)()
        if call in self.lost:
            self.lost.remove(call)
            raise TimeoutError("synthetic response loss")
        response=io.BytesIO(json.dumps(reply,ensure_ascii=False).encode("utf-8"))
        response.status=status
        response.geturl=lambda:request.full_url
        return response

    def queue(self, *, prompt=TEXT, refs=(REF,), complete=True, only=False, image_video=False):
        self.prompt=prompt
        self.digest=sha(prompt.encode("utf-8"))
        native=Mock()
        native.get_parameter_value.side_effect={"model_name": MODEL}.get
        native._reference_image_inputs.return_value=[]
        contents=[dict(type="prompt",text=prompt)]
        uploads=media._VideoUploads(native)
        sound=[dict(path="mock/"+r[2],media_signature=r[-1]) for r in refs]
        if not complete:
            contents.append(dict(type="base_video",id="video_1",url="https://fixture.invalid/not-captured"))
        if image_video:
            from PIL import Image
            img=io.BytesIO()
            Image.new("RGB",(320,170),"navy").save(img,format="PNG")
            native._reference_image_inputs.return_value=["private/image.png"]
            contents.append(dict(type="refer_image",id="image_1",url=base64.b64encode(img.getvalue()).decode()))
            fixture_url="https://fixture.invalid/fakeclip"
            clip=b"\x00\x00\x00\x20ftypisom-synthetic-clip"
            uploads.entries[0]=(fixture_url,clip,"clip.mp4")
            contents.append(dict(type="base_video",id="video_1",url=fixture_url))
            self.hashes=[sha(img.getvalue()),sha(clip),REF[-1]]
        snapshot=media.snapshot_kling_inputs(dict(contents=contents,settings={"duration":5,"aspect_ratio":"16:9"}),
            native=native,project_id=PROJECT,uploads=uploads,sound_mix=sound)
        self.assertIsNotNone(snapshot)
        self.assertIs(snapshot.references_complete,complete)
        scene = {"only_shot_name":SHOT} if only else {
            "shot_name":SHOT, "shot_number":2, "shot_uuid":"11111111-1111-4111-8111-111111111111",
            "channel_uuid":"22222222-2222-4222-8222-222222222222",
            "source_node_instance_id":"33333333-3333-4333-8333-333333333333"}
        args=dict(generator=MODEL,generation_id=GID,project_id=PROJECT,local_path=self.saved,
                  expected_original_sha256=sha(MOV),source_snapshot=snapshot,**self.session,**scene)
        with self.assertRaises((OSError,ValueError)):
            report.enqueue_completed_render(**args)
        self.assertFalse(self.path.exists())
        self.assertFalse(self.source.exists())
        self.assertFalse(self.sealed)
        self.assertEqual(self.calls,[])
        self.bridge._request_json.assert_not_called()
        self.saved.write_bytes(MOV)
        self.args=args
        self.assertEqual(report.enqueue_completed_render(**args),self.key)
        self.assertEqual(self.calls,[])
        self.bridge._request_json.assert_not_called()
        folder=self.path.with_suffix(".media")
        folder.mkdir()
        (folder/"preview.mp4").write_bytes(b"preview")
        (folder/"thumbnail.jpg").write_bytes(b"thumbnail")
        if self.source.is_file():
            self.assertNotIn("한글/English",self.source.read_text(encoding="utf-8"))

    def publish(self, **kwargs):
        self.queue(**kwargs)
        report._attempt(self.path)
        self.assert_saved()

    def assert_saved(self):
        self.assertEqual(self.saved.read_bytes(),MOV)
        self.assertEqual(self.calls.count("movie"), 1, report._read_journal(self.path).get("last_error"))
        self.assertEqual(report._read_journal(self.path)["state"],"sent")
        self.assertNotIn(None,self.calls)

    def again(self):
        report._sessions.clear()
        report._attempt(self.path)
        self.assert_saved()

    def state(self):
        return report.source_report_status(self.key).get("state")

    def check_done(self):
        self.assertEqual(self.state(),"sent", (self.calls, report.source_report_status(self.key)))
        evidence=report._read_journal(self.source)
        self.assertNotIn("sealed_prompt",evidence)
        self.assertNotIn("evidence",evidence)
        self.assertEqual(self.calls[-1],"status")
        self.assertEqual(self.remote["prompt_sha256"],self.digest)
        self.assertEqual(self.remote["prompt"],"recorded")
        self.assertIn(self.remote["sources"],("recorded","empty"))
        sent=self.sent.copy()
        self.again()
        self.assertEqual(sent,self.sent)

    def test_shot_audio_image_video_no_raw_paths(self):
        self.publish(image_video=True)
        self.check_done()
        data=dict(self.sent)["card"]
        card=json.loads(data)
        self.assertEqual(card["shot"]["number"],2)
        self.assertEqual([r["role"] for r in card["references"]],["image","video","audio"])
        self.assertEqual([r["content_sha256"] for r in card["references"]],self.hashes)
        self.assertNotIn(b"fixture.invalid",data)
        self.assertNotIn(b"private/",data)
        self.assertNotIn(b"mock/",data)
        self.assertNotIn(b"ftypisom",data)
        self.assertNotIn(TOKEN.encode(),data)

    def test_boundary_prompt(self):
        self.publish(prompt="별"*32768)
        self.check_done()

    def test_prompt_protection_scope(self):
        sealed=report._seal_prompt(TEXT,["first",TASK])
        self.assertEqual(report._open_prompt(sealed,["first",TASK]),TEXT)
        with self.assertRaises(report._ReportFailure):
            report._open_prompt(sealed,["second",TASK])

    def test_disallow_uncaptured_prompt(self):
        for bad in (" ", "https://fixture.invalid/path", "C:\\private\\foo", "Authorization: Bearer mocksecret",
                    "입력token=mock", "인증AWS_SECRET_ACCESS_KEY=mock", "파일//dept/assetdir", "인증Bearer mock",
                    "AIza" + "x"*35, "github_pat_" + "x"*82, "x"*32769):
            with self.subTest(sample=bad[:6]), self.assertRaises(report._ReportFailure):
                report._checked_prompt(bad)

    def test_only_utf8_exact(self):
        self.publish(only=True)
        self.assertEqual(self.calls,["movie","receipt","status","card","prompt","status"])
        self.check_done()
        card=json.loads(self.sent[0][1])
        self.assertEqual(card["references"][0]["content_sha256"],REF[-1])
        self.assertEqual(json.loads(self.sent[1][1])["prompt_sha256"], EXPECTED)

    def test_empty_sources(self):
        self.publish(refs=())
        self.check_done()
        self.assertEqual(self.remote["sources"],"empty")
        self.assertEqual(json.loads(self.sent[0][1])["references"],[])

    def test_not_recovered_not_empty(self):
        self.publish(refs=(),complete=False)
        self.assertNotIn("card",self.calls)
        self.assertNotEqual(self.remote["sources"],"empty")

    def test_recovered_both(self):
        self.remote.update(prompt="recorded",prompt_sha256=EXPECTED,sources="recorded")
        self.publish()
        self.check_done()
        self.assertFalse(self.sent)

    def test_only_missing_prompt(self):
        self.remote["sources"]="recorded"
        self.publish()
        self.check_done()
        self.assertEqual([kind for kind,body in self.sent],["prompt"])

    def test_only_missing_card(self):
        self.remote.update(prompt="recorded",prompt_sha256=EXPECTED)
        self.publish()
        self.check_done()
        self.assertEqual([kind for kind,body in self.sent],["card"])

    def test_lost_card_response(self):
        self.lost.add("card")
        self.publish()
        self.assertEqual(self.state(),"pending")
        self.again()
        self.check_done()
        self.assertEqual([kind for kind,body in self.sent],["card","prompt"])
        self.assertEqual(self.calls.count("receipt"),2)

    def test_lost_prompt_response(self):
        self.lost.add("prompt")
        self.publish()
        self.assertEqual(self.state(),"pending")
        self.again()
        self.check_done()
        self.assertEqual([kind for kind,body in self.sent],["card","prompt"])

    def test_lost_movie_response(self):
        self.lost.add("movie")
        self.queue()
        report._attempt(self.path)
        ev=report._read_journal(self.path)
        self.assertEqual((ev["state"],self.calls),("pending",["movie"]))
        ev["next_attempt"]=0
        report._write(self.path,ev)
        self.again()
        self.check_done()
        self.assertEqual(self.calls[:3],["movie","receipt","receipt"])

    def test_session_change_before_publication(self):
        self.queue()
        report._sealed_session.return_value=b"changed"
        report._attempt(self.path)
        self.assertFalse(self.calls)
        self.assertEqual(self.saved.read_bytes(),MOV)
        self.assertEqual(report._read_journal(self.path)["last_error"],"report_account_changed")

    def test_actor_change_on_source_send(self):
        self.after["movie"]=lambda:setattr(self.principal,"return_value",OTHER_ACCOUNT)
        self.publish()
        self.assertEqual(self.calls,["movie"])
        self.assertEqual(self.state(),"held")

    def test_bearer_change_after_source_status(self):
        self.after["status"]=lambda:setattr(self.bridge._load_access_token,"return_value","changed-session")
        self.publish()
        self.assertFalse(self.sent)
        self.assertEqual(self.state(),"held")

    def test_bearer_change_after_card(self):
        self.after["card"]=lambda:setattr(self.bridge._load_access_token,"return_value","changed-session")
        self.publish()
        self.assertEqual([kind for kind,body in self.sent],["card"])
        self.assertEqual(self.state(),"held")

    def test_conflict_never_replaces(self):
        self.reject["prompt"]=409
        self.publish()
        self.again()
        self.assertEqual(self.state(),"held")
        self.assertEqual(self.calls.count("prompt"),1)

    def test_forbidden_status(self):
        self.reject["status"]=403
        self.publish()
        self.again()
        self.assertFalse(self.sent)
        self.assertEqual(self.state(),"held")

    def test_prompt_hash_mismatch(self):
        self.remote.update(prompt="recorded",prompt_sha256="7"*64)
        self.publish()
        self.assertFalse(self.sent)
        self.assertEqual(self.state(),"held")

    def test_mismatch_receipt_task(self):
        self.custom_receipt["task_id"]="job-"+"b"*32
        self.publish()
        self.assertFalse(self.sent)

    def test_mismatch_receipt_generation(self):
        self.custom_receipt["generation_id"]="another-generation"
        self.publish()
        self.assertFalse(self.sent)

    def test_mismatch_receipt_export(self):
        self.custom_receipt["export_sha256"]="d"*64
        self.publish()
        self.assertFalse(self.sent)

    def test_mismatch_status_project(self):
        self.remote["project_id"]="other"
        self.publish()
        self.assertFalse(self.sent)

    def test_mismatch_status_task(self):
        self.remote["task_id"]="job-"+"c"*32
        self.publish()
        self.assertFalse(self.sent)

    def test_mismatch_status_generation(self):
        self.remote["generation_id"]="different"
        self.publish()
        self.assertFalse(self.sent)

    def test_mismatch_status_export(self):
        self.remote["export_sha256"]="4"*64
        self.publish()
        self.assertFalse(self.sent)

    def test_unsafe_prompt_excluded(self):
        self.publish(prompt="Do not share https://fixture.invalid/item")
        self.assertNotIn("prompt",self.calls)

    def test_no_source_overwrite(self):
        self.reject["card"]=409
        self.publish()
        self.again()
        self.assertEqual(self.calls.count("card"),1)
        self.assertEqual(self.state(),"held")

    def test_sent_record_same_enqueue_never_reposts(self):
        self.publish()
        self.check_done()
        before=list(self.calls)
        self.assertEqual(report.enqueue_completed_render(**self.args),self.key)
        self.again()
        self.assertEqual(before,self.calls)

    def test_repeat_200_response(self):
        self.duplicate_status=True
        self.publish()
        self.check_done()
        self.assertEqual(self.calls.count("card"),1)
        self.assertEqual(self.calls.count("prompt"),1)

    def test_partial_source_not_submitted(self):
        self.publish(complete=False)
        self.assertNotIn("card",self.calls)
        self.assertIn("prompt",self.calls)
        self.assertEqual(self.remote["sources"],"missing")

    def test_no_sealed_text_guessed(self):
        self.queue()
        data=report._read_journal(self.source)
        older={k:v for k,v in data.items() if k in ("schema","state","scope","evidence","digest")}
        report._write(self.source,older)
        report._attempt(self.path)
        self.assert_saved()
        self.assertEqual([k for k,_ in self.sent],["card"])
        self.assertEqual(self.remote["prompt"],"missing")
        self.assertEqual(self.state(),"held")

    def test_wrong_resume_signature(self):
        self.queue()
        data=report._read_journal(self.source)
        data["prompt_sha256"]="b"*64
        report._write(self.source,data)
        report._attempt(self.path)
        self.assert_saved()
        self.assertEqual(self.state(),"held")
        self.assertFalse(self.sent)

    def test_unverified_receipt_not_reposted(self):
        self.reject["receipt"]=404
        self.publish()
        self.assertFalse(self.sent)
        self.assertNotIn("status",self.calls)

    def test_status_collision_after_card(self):
        self.after["prompt"]=lambda:self.remote.update(prompt_sha256="b"*64)
        self.publish()
        self.assertEqual(self.state(),"held")
        self.again()
        self.assertEqual(self.calls.count("prompt"),1)

    def test_remote_text_conflict_when_sources_recorded(self):
        self.remote.update(sources="recorded",prompt_sha256="d"*64)
        self.publish()
        self.assertFalse(self.sent)
        self.assertEqual(self.state(),"held")

    def test_source_kind_mismatch(self):
        self.remote.update(sources="empty")
        self.publish()
        self.assertFalse(self.sent)
        self.assertEqual(self.state(),"held")

    def test_bad_local_export_blocks_all(self):
        self.queue()
        self.saved.write_bytes(b"changed after queue")
        report._attempt(self.path)
        self.assertFalse(self.calls)
        self.assertEqual(report._read_journal(self.path)["state"],"held")

    def test_lost_session_before_first_bill_free_post(self):
        self.queue()
        report._sessions.clear()
        report._attempt(self.path)
        self.assertFalse(self.calls)
        self.assertEqual(self.saved.read_bytes(), MOV)
        self.assertEqual(report._read_journal(self.path)["last_error"],"report_account_unverified")

    def test_signout_on_resume(self):
        self.reject["prompt"]=503
        self.publish()
        self.principal.return_value=OTHER_ACCOUNT
        self.again()
        self.assertEqual([k for k,_ in self.sent],["card"])
        self.assertEqual(self.state(),"held")

    def test_receipt_project_mismatch(self):
        self.custom_receipt["project_id"]="wrong"
        self.publish()
        self.assertFalse(self.sent)

    def test_old_source_schema_unavailable(self):
        self.reject["status"]=404
        self.publish()
        self.assertFalse(self.sent)
        self.assertEqual(self.state(),"held")

    def test_final_get_required(self):
        self.after["prompt"]=lambda:self.reject.update(status=503)
        self.publish()
        self.assertEqual(self.state(),"pending")
        self.again()
        self.check_done()
        self.assertEqual([k for k,_ in self.sent],["card","prompt"])

    def test_original_delivery_unaffected_by_protection_error(self):
        with patch.object(transport,"_broker_dpapi",side_effect=ValueError(TOKEN+" "+TEXT)):
            self.publish()
        self.assertNotIn("prompt",self.calls)

    def test_submitted_final_text_capture_before_and_after_saved_mov(self):
        import _hmb_kling_generation as kling
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        self.prompt=TEXT
        self.digest=EXPECTED
        node=kling.KlingGenerationMixin()
        node.get_parameter_value={"broker_server_url":ORIGIN}.get
        node._only_review_shot_name=lambda name:dict(name=name)
        cp={}
        node._pin_local_kling_report(cp,{"project_id":PROJECT},SHOT,{})
        self.assertIn("report",cp)
        native=SimpleNamespace(_reference_image_inputs=lambda:[], get_parameter_value={"model_name":MODEL}.get,
                               _submit_generation=AsyncMock(return_value=GID))
        payload={"contents":[{"type":"prompt","text":TEXT}],"settings":{"duration":5}}
        captured={}
        submit=native._submit_generation
        with kling._observe_kling_sources(native,cp,captured):
            with self.assertRaises(StopIteration) as done:
                native._submit_generation(payload,{},MODEL).send(None)
            self.assertEqual(done.exception.value,GID)
        submit.assert_awaited_once_with(payload,{},MODEL)
        payload["contents"][0]["text"]="edited while rendering"
        self.assertEqual(captured[GID].prompt,TEXT)
        self.assertIsNone(node._enqueue_local_kling_report(cp,GID,self.saved,captured[GID]))
        self.assertEqual(self.calls,[])
        self.assertFalse(self.path.exists())
        self.bridge._request_json.assert_not_called()
        self.bridge._load_access_token.assert_not_called()
        self.saved.write_bytes(MOV)
        cp["saved_output_sha256"]=sha(MOV)
        self.assertTrue(node._enqueue_local_kling_report(cp,GID,self.saved,captured[GID]))
        self.assertNotIn("prompt",cp)
        folder=self.path.with_suffix(".media")
        folder.mkdir()
        (folder/"preview.mp4").write_bytes(b"preview")
        (folder/"thumbnail.jpg").write_bytes(b"thumbnail")
        report._attempt(self.path)
        self.assert_saved()
        self.check_done()
        submit.assert_awaited_once()
        self.assertEqual(json.loads(dict(self.sent)["prompt"])["prompt"],TEXT)

    def test_missing_source_record_cannot_invent_old_prompt(self):
        self.queue()
        self.source.unlink()
        report._attempt(self.path)
        self.again()
        self.assertEqual(self.calls,["movie"])
        self.assertFalse(self.sent)
        held={"state":"held","reason":"sources_missing"}
        self.assertEqual(report.source_report_status(self.key),held)
        self.assertEqual(report.report_status(self.key)["sources"],held)
        self.assertEqual(report.report_status(self.key)["state"],"sent")
        self.assertFalse(self.source.exists())
        self.assertEqual(report.source_report_status("e"*64),{})

    def test_historic_report_without_snapshot_and_damaged_record_are_explicit(self):
        self.publish()
        self.source.write_text("{",encoding="utf-8")
        self.assertEqual(report.source_report_status(self.key),{"state":"held","reason":"sources_invalid_record"})
        self.source.unlink()
        event=report._read_journal(self.path)
        event.pop("source_capture_id")
        report._write(self.path,event)
        before=self.calls.copy()
        self.again()
        self.assertEqual(report.source_report_status(self.key),{"state":"held","reason":"sources_unavailable"})
        self.assertEqual(self.calls,before)

    def test_local_journal_prompt_change_does_not_publish(self):
        self.queue()
        data=report._read_journal(self.source)
        sealed=base64.b64decode(data["sealed_prompt"])
        self.sealed[sealed]=self.sealed[sealed]+b"changed"
        report._attempt(self.path)
        self.assert_saved()
        self.assertFalse(self.sent)
        self.assertEqual(self.state(),"held")

    def test_status_missing_fingerprint(self):
        del self.remote["prompt_sha256"]
        self.publish()
        self.assertFalse(self.sent)
        self.assertEqual(self.state(),"held")

    def test_lost_status_before_open(self):
        self.lost.add("status")
        self.publish()
        self.assertFalse(self.sent)
        self.again()
        self.check_done()
        self.assertEqual(self.calls.count("movie"),1)

    def test_lost_session_after_receipt(self):
        self.after["receipt"]=lambda:setattr(self.bridge._load_access_token,"return_value","other-session")
        self.publish()
        self.assertEqual(self.calls,["movie","receipt"])
        self.assertEqual(self.state(),"held")

    def test_lost_receipt_after_movie(self):
        self.lost.add("receipt")
        self.publish()
        self.assertEqual(self.state(),"pending")
        self.again()
        self.check_done()
        self.assertEqual(self.calls.count("receipt"),2)

    def test_unauthorized_receipt(self):
        self.reject["receipt"]=401
        self.publish()
        self.again()
        self.assertFalse(self.sent)
        self.assertEqual(self.state(),"held")

    def test_legacy_aiff_name_does_not_leak(self):
        self.publish(refs=(("audio",0,"legacy.aiff","c"*64),))
        self.check_done()
        payload=json.loads(dict(self.sent)["card"])
        self.assertNotIn("file_name",payload["references"][0])
        self.assertEqual(payload["references"][0]["content_sha256"],"c"*64)

    def test_prompt_after_card_already_present(self):
        self.remote.update(sources="empty")
        self.publish(refs=())
        self.check_done()
        self.assertEqual([k for k,_ in self.sent],["prompt"])

    def test_429_skips_video_and_card_retry(self):
        self.reject["prompt"]=429
        self.publish()
        self.assertEqual(self.state(),"pending")
        self.again()
        self.check_done()
        self.assertEqual(self.calls.count("card"),1)
        self.assertEqual(self.calls.count("prompt"),2)

    def automatic(self, *, sleep_hook=None):
        self.queue()
        with patch.object(report,"_wake_source_job",report._deliver_sources), \
                patch.object(report.time,"sleep",side_effect=sleep_hook) as pause:
            report._attempt(self.path)
        self.assert_saved()
        return [c.args[0] for c in pause.call_args_list]

    def test_worker_retry_missing_prompt_only(self):
        self.lost.add("card")
        self.assertEqual(self.automatic(),[10])
        self.check_done()
        self.assertEqual(self.calls.count("receipt"),2)
        self.assertEqual([k for k,b in self.sent],["card","prompt"])

    def test_worker_retry_lost_prompt_response(self):
        self.lost.add("prompt")
        self.assertEqual(self.automatic(),[10])
        self.check_done()
        self.assertEqual([k for k,b in self.sent],["card","prompt"])

    def test_worker_rechecks_user_on_retry(self):
        self.reject["prompt"]=503
        self.assertEqual(self.automatic(sleep_hook=lambda delay:setattr(self.principal,"return_value",OTHER_ACCOUNT)),[10])
        self.assertEqual(self.state(),"held")
        self.assertEqual([k for k,b in self.sent],["card"])

    def test_worker_does_not_retry_auth_error(self):
        self.after["movie"]=lambda:setattr(self.bridge._request_json,"side_effect",
            transport._BrokerAuthenticationError("mock login required"))
        self.assertEqual(self.automatic(),[])
        self.assertEqual(self.state(),"held")
        self.assertEqual(self.calls,["movie"])

    def test_worker_stops_after_three_retries(self):
        self.reject["status"]=503
        self.assertEqual(self.automatic(sleep_hook=lambda delay:self.reject.update(status=503)),[10,30,90])
        self.assertEqual(self.state(),"pending")
        self.assertEqual(self.calls.count("receipt"),4)
        self.assertEqual(self.calls.count("movie"),1)
        self.assertEqual(self.sent,[])
        self.again()
        self.check_done()

    def test_worker_avoids_duplicate_threads(self):
        self.queue()
        with patch.object(report,"_wake_source_job",self.wake), patch.object(report.threading,"Thread") as factory:
            report._attempt(self.path)
            self.assertEqual(report._source_workers,{self.path})
            self.wake(self.path)
            self.wake(self.path)
            self.assertEqual(report._source_workers,{self.path})
            self.assertEqual(factory.call_count,1)
            spec=factory.call_args.kwargs
            spec["target"](*spec["args"])
            self.assertFalse(report._source_workers)
            self.assertEqual(factory.call_count,1)
        self.assert_saved()
        self.check_done()
        self.assertEqual(self.calls.count("card"),1)
        self.assertEqual(self.calls.count("prompt"),1)

    def test_encrypted_capture_precedes_event_and_survives_abandoned_dispatch(self):
        order=[]
        write=report._write
        def trace(path, record):
            order.append(path)
            write(path,record)
        with patch.object(report,"_wake_source_job",self.wake), patch.object(report.threading,"Thread") as factory:
            with patch.object(report,"_write",side_effect=trace):
                self.queue(image_video=True)
            self.assertEqual(order,[self.source,self.path])
            self.assertEqual(self.state(),"pending")
            local=report._read_journal(self.source)
            self.assertEqual(local["evidence"]["client_prompt_sha256"],EXPECTED)
            self.assertEqual(local["prompt_sha256"],EXPECTED)
            self.assertTrue(local["sealed_prompt"])
            factory.assert_not_called()
            report._attempt(self.path)
            self.assertEqual(factory.call_count,1)
            self.assertEqual(self.calls,["movie"])
            self.assertEqual(factory.call_args.kwargs["args"],(self.path,))
        # Discard all volatile state before running the queued daemon.
        self.args.clear()
        report._source_workers.clear()
        report._sessions.clear()
        report._drain()
        self.assert_saved()
        self.check_done()
        self.assertEqual([kind for kind,_ in self.sent],["card","prompt"])

    def test_interrupted_event_commit_recovers_only_original_sealed_copy(self):
        with patch.object(report,"_write_status",side_effect=OSError("mock interruption")), self.assertRaises(OSError):
            self.queue(only=True)
        self.assertFalse(self.path.exists())
        self.assertEqual(report.source_report_status(self.key),{})
        frozen=self.source.read_bytes()
        self.assertFalse(self.calls)
        with patch.object(report,"_capture_sources") as recapture:
            report.enqueue_completed_render(**self.args)
        recapture.assert_not_called()
        self.assertEqual(self.source.read_bytes(),frozen)
        self.assertEqual(self.state(),"pending")

    def test_failed_source_write_preserves_movie_and_retries_only_same_session(self):
        write=report._write
        def fault(path, record):
            if path==self.source:
                raise OSError(TOKEN+TEXT)
            write(path,record)
        with patch.object(report,"_write",side_effect=fault):
            self.publish()
        self.assertEqual(self.calls,["movie"])
        self.assertEqual(report.source_report_status(self.key),{"state":"held","reason":"sources_capture_failed"})
        self.assertFalse(self.source.exists())
        report.enqueue_completed_render(**(self.args | {"report_session":"0"*32}))
        report.enqueue_completed_render(**(self.args | {"shot_number":3}))
        self.assertFalse(self.source.exists())
        self.assertEqual(self.calls,["movie"])
        report.enqueue_completed_render(**self.args)
        self.assertEqual(self.state(),"pending")
        self.again()
        self.assert_saved()
        self.check_done()
        self.assertEqual([kind for kind,_ in self.sent],["card","prompt"])

    def test_broker_down_recover(self):
        self.reject["status"]=503
        self.publish()
        self.assertEqual(self.state(),"pending")
        self.again()
        self.check_done()
        self.assertEqual(self.calls.count("receipt"),2)

if __name__=="__main__":
    unittest.main(verbosity=2)
