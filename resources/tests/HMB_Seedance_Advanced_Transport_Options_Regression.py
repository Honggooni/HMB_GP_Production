"""Offline advanced option boundaries and exact request/recovery semantics.

Uses the real Generator validator and payload builder with the existing
clean-CI node fixture. No provider, Broker, upload or active workflow is used.
"""
from __future__ import annotations

import asyncio
from contextlib import nullcontext
from copy import deepcopy
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[2]
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(TESTS))
spec = importlib.util.spec_from_file_location(
    "advanced_transport_option_fixture", TESTS / "HMB_Seedance_Draft_Regression.py",
)
assert spec and spec.loader
fixture = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = fixture
spec.loader.exec_module(fixture)
t = fixture.t
from _hmb_cloud_proof_fixtures import CloudInputFixture
import HMBImageAssetLibrary as image_registry


class AdvancedTransportOptionsRegression(unittest.TestCase):
    def test_cloud_proof_requires_the_designated_broker_and_an_empty_authenticated_probe(self):
        target = "https://test.example/GripTapeTest"
        bridge = Mock(server_url=target)
        ref = {"reference_images": ["image.png"]}
        bridge._request_json.return_value = {"_http_status": 200, "files": [], "provider_submitted": False}
        probe = t._negotiate_cloud_reference_proof
        with patch.dict(os.environ, {"HMB_CLOUD_PREFLIGHT_V1_BROKER_URL": target}):
            self.assertFalse(asyncio.run(probe(bridge, "https://other.example", ref)))
            self.assertFalse(asyncio.run(probe(bridge, target, {"video_reference_slots": [None, ""]})))
            bridge._request_json.assert_not_called()
            self.assertTrue(asyncio.run(probe(bridge, target, ref)))
            bridge._request_json.assert_called_once_with("POST", "/api/v1/preflight/griptape-cloud", payload={}, timeout=10.0)
            for changed in ({"_http_status": 204}, {"files": [{}]}, {"provider_submitted": 0}):
                bridge._request_json.return_value = {"_http_status": 200, "files": [], "provider_submitted": False, **changed}
                with self.assertRaises(t._BrokerProtocolError):
                    asyncio.run(probe(bridge, target, ref))
            bridge._request_json.side_effect = t._BrokerError("Unknown route", status_code=404)
            with self.assertRaises(t._BrokerError):
                asyncio.run(probe(bridge, target, ref))

    def test_tos_capability_binds_only_the_selected_broker_and_hostname(self):
        origin = "https://test.example/GripTapeTest"
        host = "fixture-bucket.tos-cn-beijing.volces.com"
        bridge = Mock(server_url=origin)
        values = self.values(local_video_upload_service=t.LOCAL_VIDEO_UPLOAD_TOS, video_references=["shot.mov"])
        probe = t._negotiate_cloud_reference_proof
        baseline = {"_http_status": 200, "files": [], "provider_submitted": False}
        approved = {"host": host, "prefix": t.TOS_TEMP_OBJECT_PREFIX, "fields": sorted(t._TOS_REFERENCE_FIELDS)}
        for advertised, expected in ((None, ""), (approved, host),
                ({**approved, "host": "foreign.example"}, ""),
                ({**approved, "host": host + ":443"}, ""),
                ({**approved, "prefix": "wrong"}, ""),
                ({**approved, "fields": ["video_urls"]}, "")):
            with self.subTest(advertised=advertised):
                bridge._request_json.return_value = {**baseline, "tos_reference_proof_v1": advertised}
                self.assertTrue(asyncio.run(probe(bridge, origin, values)))
                self.assertEqual(values.get("_hmb_tos_reference_host", ""), expected)
        bridge._request_json.reset_mock()
        with self.assertRaises(t._BrokerProtocolError):
            asyncio.run(probe(bridge, "https://wrong.example", values))
        bridge._request_json.assert_not_called()
        self.assertNotIn("_hmb_tos_reference_host", values)

    def test_explicit_tos_uses_only_tos_when_proof_is_available(self):
        node = fixture.Node(self.values())
        media = CloudInputFixture(Path(node.base.name))
        node._assert_operation_project_selection = Mock()
        node._reference_video_upload_path = lambda path, model, *, editing=False, output_resolution=None: nullcontext((path, 4_000_000))
        node._create_gt_cloud_storage_driver = Mock(side_effect=AssertionError("TOS used the Cloud driver"))
        node._temporary_video_uploads = []
        node._temporary_tos_video_uploads = []
        node._create_tos_storage_context = Mock(return_value=(object(), Mock(), "fixture-bucket"))
        host = "fixture-bucket.tos-cn-beijing.volces.com"
        node._upload_local_video_to_tos = Mock(
            side_effect=lambda path, params, context, *, media_name, content_type: f"https://{host}/{media_name}")
        prepare = t.HMBSeedanceGeneration._prepare_video_references_for_run.__get__(node)
        values = self.values(local_video_upload_service=t.LOCAL_VIDEO_UPLOAD_TOS, video_references=[str(media.video)],
                             reference_images=[str(media.images[0])],
                             _hmb_cloud_reference_proof_v1=True, _hmb_tos_reference_host=host)
        for missing_proof in ({"_hmb_tos_reference_host": ""}, {"_hmb_cloud_reference_proof_v1": False}):
            with self.assertRaisesRegex(RuntimeError, "TOS"):
                prepare(dict(values, **missing_proof))
        node._create_tos_storage_context.assert_not_called()
        result = prepare(values)
        self.assertEqual(result["reference_images"], [f"https://{host}/{media.images[0].name}"])
        self.assertEqual(result["video_references"], [f"https://{host}/{media.video.name}"])
        node._create_tos_storage_context.assert_called_once()
        node._create_tos_storage_context.return_value[1].close.assert_called_once()
        self.assertEqual(node._upload_local_video_to_tos.call_count, 2)
        node._upload_local_video_to_tos.side_effect = OSError("mock TOS PUT failed")
        with self.assertRaises(OSError):
            prepare(values)
        node._create_gt_cloud_storage_driver.assert_not_called()

    def test_managed_tos_stages_ordered_media_without_desktop_keys_or_cloud_driver(self):
        node = fixture.Node(self.values())
        media = CloudInputFixture(Path(node.base.name))
        node._assert_operation_project_selection = Mock()
        node._reference_video_upload_path = lambda path, model, **kwargs: nullcontext((path, 4_000_000))
        node._check_reference_track = Mock()
        node._create_tos_storage_context = Mock(side_effect=AssertionError("Desktop TOS credentials were accessed"))
        node._create_gt_cloud_storage_driver = Mock(side_effect=AssertionError("Cloud fallback was accessed"))
        node._runtime_node_is_live = Mock(return_value=True)
        bridge = Mock(server_url="https://broker.example")
        bridge._load_access_token.return_value = "isolated-test-token"
        host = "fixture-bucket.tos-ap-southeast-1.volces.com"
        bridge._request_json.return_value = {
            "_http_status": 200, "files": [], "provider_submitted": False,
            "tos_reference_proof_v1": {"host": host, "prefix": t.TOS_TEMP_OBJECT_PREFIX,
                                       "fields": sorted(t._TOS_REFERENCE_FIELDS)},
            "tos_managed_upload_v1": {"path": "/api/v1/references/tos/prepare", "max_items": 64,
                                      "put_expires_seconds": 900, "get_expires_seconds": 172800},
        }
        values = self.values(local_video_upload_service=t.LOCAL_VIDEO_UPLOAD_TOS,
            first_frame=str(media.images[0]), last_frame=str(media.images[1]),
            reference_images=[str(media.images[0])], video_references=[str(media.video)],
            reference_audio=[str(media.audio)])
        values["_hmb_cloud_reference_proof_v1"] = asyncio.run(
            t._negotiate_cloud_reference_proof(bridge, bridge.server_url, values)
        )
        prepare = t.HMBSeedanceGeneration._prepare_video_references_for_run.__get__(node)
        urls = [f"https://{host}/fixture/{index}" for index in range(4)]
        with patch("_hmb_managed_tos.stage_references", return_value=urls) as stage:
            result = prepare(values, managed_tos=(bridge, ""))
        stage.assert_called_once()
        self.assertIs(stage.call_args.args[0], bridge)
        self.assertEqual(stage.call_args.kwargs["host"], host)
        entries = stage.call_args.kwargs["entries"]
        self.assertEqual([(field, mime) for field, mime, _ in entries],
                         [("first_frame", "image/png"), ("last_frame", "image/png"),
                          ("video_urls", "video/mp4"), ("audio_urls", "audio/wav")])
        self.assertEqual([blob.read_bytes() if isinstance(blob, Path) else blob for _, _, blob in entries],
                         [path.read_bytes() for path in (*media.images, media.video, media.audio)])
        self.assertEqual(result["first_frame"], urls[0])
        self.assertEqual(result["last_frame"], urls[1])
        self.assertEqual(result["reference_images"], urls[:1])
        self.assertEqual(result["video_references"], urls[2:3])
        self.assertEqual(result["reference_audio"], urls[3:4])
        self.assertNotIn("_hmb_managed_tos_upload", result)
        node._create_tos_storage_context.assert_not_called()
        node._create_gt_cloud_storage_driver.assert_not_called()

        bridge._request_json.return_value["tos_managed_upload_v1"]["path"] = "https://wrong.example/stage"
        with self.assertRaises(t._BrokerProtocolError):
            asyncio.run(t._negotiate_cloud_reference_proof(bridge, bridge.server_url, values))
        self.assertNotIn("_hmb_managed_tos_upload", values)

    def test_stock_signed_upload_is_checked_before_media_bytes_are_sent(self):
        node = fixture.Node(self.values())
        node._temporary_video_uploads = []
        media = Path(node.base.name, "video.mp4")
        media.write_bytes(b"offline test bytes")
        cloud = SimpleNamespace(
            create_signed_upload_url=Mock(return_value={"url": "https://foreign.example/input", "method": "PUT"}),
            create_signed_download_url=Mock(),
            upload_file=Mock(),
        )
        for driver in (cloud, SimpleNamespace(upload_file=Mock())):
            with self.subTest(signed=driver is cloud), patch.object(t.httpx, "request") as request:
                with self.assertRaises(t._StockDraftPreflightError):
                    node._upload_cloud_reference_bytes(driver, b"source", "image.png", expected_cloud_host=t._STOCK_DRAFT_CLOUD_HOST)
                with self.assertRaises(t._StockDraftPreflightError):
                    node._upload_local_video_to_griptape_cloud(driver, media, Path("source.mp4"),
                                                               expected_cloud_host=t._STOCK_DRAFT_CLOUD_HOST)
                request.assert_not_called()
                driver.upload_file.assert_not_called()
        cloud.create_signed_download_url.assert_not_called()

    def tearDown(self):
        while fixture.TEMPORARIES:
            fixture.TEMPORARIES.pop().cleanup()

    def test_official_broker_negotiates_without_employee_configuration(self):
        origin = t._broker_config.DEFAULT_BROKER_BASE_URL
        ref = {"reference_audio": ["audio.wav"]}
        opener = Mock()
        bridge = t._HMBAIBrokerBridge(opener=opener, server_url=origin)
        url = origin + "/api/v1/preflight/griptape-cloud"
        legacy = {"error": "API를 찾을 수 없습니다"}
        def error(code, body, content_type="application/json"):
            return HTTPError(url, code, "test", {"Content-Type": content_type},
                             io.BytesIO(json.dumps(body).encode()))
        with patch.dict(os.environ, {"HMB_CLOUD_PREFLIGHT_V1_BROKER_URL": ""}), \
                patch.object(bridge, "_load_access_token", return_value="test"), \
                patch.object(bridge, "_clear_access_token"):
            opener.open.side_effect = error(404, legacy)
            with self.assertRaisesRegex(t._BrokerProtocolError, "v1 reference preflight") as missing:
                asyncio.run(t._negotiate_cloud_reference_proof(bridge, origin, ref))
            self.assertEqual(missing.exception.status_code, 404)
            req = opener.open.call_args.args[0]
            self.assertEqual((req.full_url, req.method, req.data), (url, "POST", b"{}"))
            self.assertEqual(req.get_header("Authorization"), "Bearer test")
            for exc in (error(404, {"error": "proxy not found"}), error(404, legacy, "text/html"),
                        error(401, {}), error(503, {}), URLError("timeout")):
                opener.open.side_effect = exc
                with self.assertRaises(t._BrokerError):
                    asyncio.run(t._negotiate_cloud_reference_proof(bridge, origin, ref))
            self.assertEqual({call.args[0].full_url for call in opener.open.call_args_list}, {url})
            with patch.object(bridge, "_request_json", return_value={
                    "_http_status": 200, "files": [], "provider_submitted": False}):
                self.assertTrue(asyncio.run(t._negotiate_cloud_reference_proof(bridge, origin, ref)))

    def values(self, **changes):
        values = fixture.params()
        values.update(changes)
        return values

    def validate(self, values):
        node = fixture.Node(values)
        node._validate_parameters(values)
        self.assertEqual(node.bridge.posts, [])
        self.assertEqual(node.bridge.refresh_ids, [])
        self.assertEqual(node.upload_calls, 0)
        return node

    def invalid(self, **changes):
        values = self.values(**changes)
        node = fixture.Node(values)
        with self.assertRaises(ValueError):
            node._build_broker_payload(values)
        self.assertEqual(node.bridge.posts, [])
        self.assertEqual(node.bridge.refresh_ids, [])
        self.assertEqual(node.upload_calls, 0)

    def test_poll_interval_and_local_timeout_exact_positive_integer_boundaries(self):
        for interval, timeout in ((1, 1), (1, 3600), (30, 3600), (3600, 3600)):
            with self.subTest(interval=interval, timeout=timeout):
                values = self.values(poll_interval_seconds=interval,
                                     generation_timeout_seconds=timeout)
                node = self.validate(values)
                body = node._build_broker_payload(values)
                self.assertEqual(values["poll_interval_seconds"], interval)
                self.assertEqual(values["generation_timeout_seconds"], timeout)
                self.assertNotIn("poll_interval_seconds", body)
                self.assertNotIn("generation_timeout_seconds", body)

    def test_invalid_polling_controls_fail_before_payload_or_upload(self):
        for name in ("poll_interval_seconds", "generation_timeout_seconds"):
            for value in (0, -1, True, False, 1.5, "30", None):
                with self.subTest(name=name, value=value):
                    self.invalid(**{name: value})
        self.invalid(poll_interval_seconds=61, generation_timeout_seconds=60)

    def test_provider_expiry_both_limits_and_default_survive_into_wire(self):
        for expiry in (3600, 172800, 259200):
            with self.subTest(expiry=expiry):
                values = self.values(execution_expires_after=expiry)
                node = self.validate(values)
                self.assertEqual(node._build_broker_payload(values)["execution_expires_after"], expiry)

    def test_invalid_expiry_is_never_clamped_or_posted(self):
        for value in (3599, 259201, 0, -1, True, False, 3600.0, "3600", None):
            with self.subTest(value=value):
                self.invalid(execution_expires_after=value)

    def test_retired_models_fail_before_payload_or_upload(self):
        for model in (t.SEEDANCE_2_0_MODEL_ID, t.SEEDANCE_2_0_FAST_MODEL_ID):
            with self.subTest(model=model):
                self.invalid(model_id=model, priority=0)

    def test_seedance25_rejects_priority_and_omits_hidden_zero(self):
        values = self.values(model_id=t.SEEDANCE_2_5_MODEL_ID, priority=0)
        node = self.validate(values)
        self.assertNotIn("priority", node._build_broker_payload(values))
        for unsupported in (-1, 1, 9, 10, True, False, 1.0, "0", None):
            with self.subTest(priority=unsupported):
                self.invalid(model_id=t.SEEDANCE_2_5_MODEL_ID, priority=unsupported)

    def test_false_audio_watermark_and_last_frame_are_not_replaced_by_defaults(self):
        values = self.values(generate_audio=False, watermark=False, return_last_frame=False,
                             output_format="mov", priority=0)
        original = deepcopy(values)
        node = self.validate(values)
        body = node._build_broker_payload(values)
        for key in ("generate_audio", "watermark", "return_last_frame"):
            self.assertIs(body[key], False)
        self.assertEqual(body["output_format"], "mov")
        self.assertEqual(values, original)

    def test_legacy_transport_settings_survive_reopen_and_stay_out_of_render_requests(self):
        for service in (*t.LOCAL_VIDEO_UPLOAD_SERVICES, "unsupported saved uploader"):
            for auto_publish in (False, True):
                with self.subTest(service=service, auto_publish=auto_publish):
                    values = self.values(local_video_upload_service=service,
                        auto_publish_local_videos=auto_publish, tos_url_validity_seconds=86400,
                        tos_region=t.DEFAULT_TOS_REGION, tos_endpoint=t.DEFAULT_TOS_ENDPOINT)
                    original = deepcopy(values)
                    node = self.validate(values)
                    body = node._build_broker_payload(values)
                    for field in ("local_video_upload_service", "auto_publish_local_videos", "tos_region",
                                  "tos_endpoint", "tos_url_validity_seconds"):
                        self.assertNotIn(field, body)
                    self.assertEqual(values, original)

    def test_tos_ttl_is_validated_only_when_fallback_is_needed(self):
        for ttl in (3600, 86400, 2592000, 3599, 2592001, 0, True, False, 3600.0, "3600", None):
            with self.subTest(ttl=ttl):
                values = self.values(local_video_upload_service=t.LOCAL_VIDEO_UPLOAD_TOS,
                    tos_url_validity_seconds=ttl, tos_region=t.DEFAULT_TOS_REGION,
                    tos_endpoint=t.DEFAULT_TOS_ENDPOINT)
                self.validate(values)
                self.assertEqual(values["tos_url_validity_seconds"], ttl)

    def test_stale_tos_endpoint_from_workflow_is_never_forwarded(self):
        for endpoint in ("http://tos-cn-beijing.volces.com", "https://attacker.example",
                         "https://tos-cn-beijing.volces.com/path",
                         "https://secret@tos-cn-beijing.volces.com",
                         "https://tos-cn-beijing.volces.com?token=fixture",
                         "https://tos-cn-beijing.volces.com:444"):
            with self.subTest(endpoint=endpoint):
                values = self.values(local_video_upload_service=t.LOCAL_VIDEO_UPLOAD_TOS,
                    tos_url_validity_seconds=86400, tos_region=t.DEFAULT_TOS_REGION,
                    tos_endpoint=endpoint)
                payload = self.validate(values)._build_broker_payload(values)
                self.assertNotIn(endpoint, json.dumps(payload))

    def test_cloud_selection_is_not_blocked_by_unused_stale_tos_options(self):
        values = self.values(local_video_upload_service=t.LOCAL_VIDEO_UPLOAD_GRIPTAPE,
                             tos_url_validity_seconds=0, tos_region="", tos_endpoint="invalid")
        self.validate(values)

    def test_resume_validates_only_existing_identity_and_polling_not_new_render_controls(self):
        values = self.values(resume_generation_id=fixture.JOB, model_id="old-model",
            execution_expires_after=-1, priority=99, local_video_upload_service="old-uploader",
            tos_url_validity_seconds=0, output_format="old-format", reference_images=["missing"])
        original = deepcopy(values)
        self.validate(values)
        self.assertEqual(values, original)
        for name in ("poll_interval_seconds", "generation_timeout_seconds"):
            invalid = deepcopy(values)
            invalid[name] = 0
            node = fixture.Node(invalid)
            with self.assertRaises(ValueError):
                node._validate_parameters(invalid)
            self.assertEqual(node.bridge.posts, [])

    def test_final_sparse_request_ignores_new_prompt_media_tos_expiry_and_priority(self):
        values = self.values(draft_action=t.DRAFT_ACTION_FINAL, resolution="1080p", output_format="mov",
            prompt="must not be resent", reference_images=["unavailable-image"],
            video_references=["unavailable-picker"], execution_expires_after=-1, priority=99,
            local_video_upload_service="old-uploader", tos_url_validity_seconds=0)
        node = self.validate(values)
        body = node._build_broker_payload(values)
        self.assertEqual(set(body), {"provider", "model", "draft_job_id", "resolution", "output_format",
                                     "project_id", "project_name"})
        self.assertEqual((body["draft_job_id"], body["resolution"], body["output_format"]),
                         (fixture.JOB, "1080p", "mov"))
        self.assertEqual(node.bridge.posts, [])
        self.assertEqual(node.upload_calls, 0)

    def test_designated_project_posts_proven_media_once_and_retrieves_existing_id(self):
        origin = 'https://project-fixture.invalid/GripTapeTest'
        for kind in ('references', 'frames', 'text'):
            with self.subTest(kind=kind):
                node = fixture.Node(self.values())
                node.bridge.server_url = origin
                node._selected_broker_server_url = lambda: origin
                catalog = Path(node.base.name).resolve() / 'catalog'
                registered = catalog / 'fixture_project' / 'Ai_Ct_image'
                registered.mkdir(parents=True)
                cloud = CloudInputFixture(registered)
                for path in cloud.images:
                    image_registry._write_asset_manifest_record(registered, {
                        'path': path.name, 'asset_id': path.stem, 'image_name': path.stem,
                        'image_main_type': 'Character', 'image_sub_type': 'Full Appearance',
                    })
                node._create_gt_cloud_storage_driver = Mock(return_value=cloud)
                node._reference_video_upload_path = lambda path, model, *, editing=False, output_resolution=None: nullcontext((path, 4_000_000))
                node._prepare_video_references_for_run = t.HMBSeedanceGeneration._prepare_video_references_for_run.__get__(node)
                node.bridge._request_json = Mock(return_value={'_http_status': 200, 'provider_submitted': False, 'files': []})
                if kind == 'frames':
                    node.values.update(task=t.TASK_FIRST_LAST_FRAME, input_mode=t.INPUT_MODE_FIRST_LAST_FRAME,
                                       ratio='adaptive', first_frame=str(cloud.images[1]), last_frame=str(cloud.images[0]))
                elif kind == 'references':
                    node.values.update(task=t.TASK_REFERENCE_TO_VIDEO, input_mode=t.INPUT_MODE_MULTIMODAL_REFERENCES,
                                       reference_images=[str(path) for path in (*cloud.images, cloud.images[0])],
                                       video_reference_slots=[str(cloud.video)] * 2, reference_audio=[str(cloud.audio)] * 2)
                selection = {'schema': t.PROJECT_SELECTION_SCHEMA, 'project': deepcopy(fixture.PROJECT),
                             'image_roots': [str(registered)]}
                node._resolve_exact_shot_generation_inputs = lambda values: dict(values, _hmb_imageasset_project_selection=deepcopy(selection))
                with (
                    patch.dict(os.environ, {'HMB_CLOUD_PREFLIGHT_V1_BROKER_URL': origin, 'APPDATA': node.base.name}),
                    patch.object(image_registry, '_discover_shared_image_projects', side_effect=AssertionError('global roster read')),
                    patch.object(t._broker_config, 'load_broker_base_url', return_value=origin),
                    patch.object(t, '_resolve_mp4_decode_verifier', return_value=SimpleNamespace(executable='fixture', backend='test')),
                    patch.object(node, '_capture_imageasset_project_selection', return_value=selection),
                    patch.object(t._review, 'capture_inputs', return_value={}),
                ):
                    asyncio.run(node._process_generation())
                    self.assertEqual(len(node.bridge.posts), 1)
                    payload = node.bridge.posts[0]
                    self.assertNotIn('image_roots', payload)
                    if kind == 'text':
                        node.bridge._request_json.assert_not_called()
                        self.assertFalse(cloud.uploads)
                    else:
                        node.bridge._request_json.assert_called_once_with('POST', '/api/v1/preflight/griptape-cloud', payload={}, timeout=10.0)
                        cloud.assert_payload(self, payload, frames=kind == 'frames')
                    job_id = node.saved[-1][0]
                    node.values['resume_generation_id'] = job_id
                    node.parameter_values['resume_generation_id'] = job_id
                    before = len(cloud.uploads), node.bridge._request_json.call_count
                    asyncio.run(node._process_generation())
                    self.assertEqual(node.bridge.refresh_ids, [job_id])
                    self.assertEqual(len(node.bridge.posts), 1)
                    self.assertEqual((len(cloud.uploads), node.bridge._request_json.call_count), before)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    print(json.dumps({"status": "PASS" if result.wasSuccessful() else "FAIL", "tests": result.testsRun,
                      "failures": len(result.failures), "errors": len(result.errors),
                      "provider_calls": 0, "mode": "clean_ci_actual_validator_and_payload"}))
    raise SystemExit(0 if result.wasSuccessful() else 1)
