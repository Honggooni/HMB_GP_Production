"""Portable, authenticated-I/O-free regression for ordinary versus Draft routes.

The real Generator, Broker feature checks and JSON/authentication transport run.
Only the opener is synthetic; no server import, engine, credential, network or
provider is used. Temporary destinations never contain user media. The frozen
pure server fixture keeps clean CI independent of a local API SERVER checkout.
"""
from __future__ import annotations

import ast
import asyncio
from collections import Counter
from copy import deepcopy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace
import unittest
from unittest import mock
import urllib.error
from urllib.parse import urlsplit


TESTS = Path(__file__).resolve().parent
# The optional server checkout sits beside the HMB repository.
SERVER_APP = TESTS.parents[2] / "API SERVER" / "app.py"
spec = importlib.util.spec_from_file_location(
    "capability_routing_shot_fixture", TESTS / "HMB_Seedance_Draft_Shot_Regression.py")
assert spec and spec.loader
shot = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = shot
spec.loader.exec_module(shot)
base = shot.base
t = base.t

# Exact pure function from C:\API SERVER\app.py, inspected 2026-10-16 (V27).
# Hash covers semantic AST fields, excluding locations and Python 3.12's empty
# type_params addition. Nonempty generic parameters remain part of the hash.
# No server globals are imported: the documented TTL and additive provenance
# literals are supplied below; the live server's isolated contract suite checks
# the actual global literals as well as first-accept record immutability.
SERVER_FIXTURE_AST_SHA256 = "63413b947e7e5f19d075c2c1fc6d1b1f5cc8bfef3b0565f9931291b7edc64525"
# Local server candidate inspected 2026-10-20 adds only the optional captured
# Shot metadata capability. It has not been deployed. Preserve the published
# frozen contract above, and recognize this exact additive candidate separately
# when auditing a developer's optional API SERVER checkout. Arbitrary server
# drift, including a changed existing profile or route, must still fail.
SERVER_SHOT_METADATA_CANDIDATE_AST_SHA256 = "b9c18f5e60bb1e8a22d16f676301f997b9eec4c91db55bb7a1551d419b53ffe9"
# Independently inspected frozen server R10 extracts the same pure response
# into a shared builder. Pin both sides of that call and compare full outputs;
# accepting an arbitrary wrapper hash would miss changes inside its helper.
SERVER_SHARED_WRAPPER_AST_SHA256 = "92f75ac457109b2fbdc40811cc4ce109a082183e93d7d795b9bc9d851a64c242"
SERVER_SHARED_BUILDER_AST_SHA256 = "b81653e3804ac82c3259f0fa19e451ed1e1a1c91567aebeddaae0c134a9b2181"
SEEDANCE_DRAFT_SOURCE_TTL_SECONDS = 7 * 24 * 60 * 60
GENERATION_MODE_METADATA_SCHEMA = "hmb-generation-mode-v1"
GENERATION_MODE_METADATA_FIELD = "hmb_generation_mode"
GENERATION_MODE_METADATA_CHOICES = ("only", "shot")
GENERATION_TASK_METADATA_FIELD = "hmb_generation_task"
GENERATION_TASK_METADATA_CHOICES = ("Text Only", "First/Last Frame", "Reference to Video", "Video Editing", "Video Extension")


def seedance_generation_capabilities(*, draft=False):
    """Keep the installed v2 contract stable; opt in to Draft capabilities."""
    profile={
        "tasks":["text_to_video","first_last_frame","reference_to_video","video_editing","video_extension"],
        "output_formats":["mp4","mov"],
        "return_last_frame":True,
    }
    if draft:
        profile.update({
            "draft_generation":True,
            "draft_preview_resolution":"480p",
            "draft_final_resolution":"1080p",
            "draft_output_formats":["mp4","mov"],
            "draft_source_ttl_seconds":SEEDANCE_DRAFT_SOURCE_TTL_SECONDS,
            "draft_source_reference":"broker_job_id",
            "draft":{"preview_resolution":"480p","final_resolution":"1080p",
                     "source_reference":"broker_job_id",
                     "source_ttl_seconds":SEEDANCE_DRAFT_SOURCE_TTL_SECONDS},
        })
    return {
        "schema":"hmb-seedance-generation-capabilities",
        "version":3 if draft else 2,
        "generation_mode_metadata":{"schema":GENERATION_MODE_METADATA_SCHEMA,
                                    "field":GENERATION_MODE_METADATA_FIELD,
                                    "choices":list(GENERATION_MODE_METADATA_CHOICES),
                                    "task_field":GENERATION_TASK_METADATA_FIELD,
                                    "tasks":list(GENERATION_TASK_METADATA_CHOICES)},
        "models":{"doubao-seedance-2-5-260628":profile},
    }


CAP_PATH = t.BROKER_SEEDANCE_CAPABILITIES_PATH
DRAFT_PATH = CAP_PATH + "?draft=1"
STOCK_DRAFT_PATH = DRAFT_PATH + "&project_id=" + base.PROJECT["project_id"]
STOCK_NORMAL_PATH = CAP_PATH + "?project_id=" + base.PROJECT["project_id"]
GENERATE_PATH = "/api/v1/generate/video"
SYNTHETIC_TOKEN = "offline-capability-routing-token"
STOCK_MODULE = "_hmb_seedance_stock_request"
STOCK_FIELD = "seedance_stock_request"
STOCK_CLOUD = "gtcazureservicesaprod.blob.core.windows.net"
STOCK_PROVIDER_DRAFT = "cgt-20261129010101-stockparent"
STOCK_PROFILE = {"schema": "hmb-seedance-stock-request-v1", "draft_preview": True,
                 "cloud_host": STOCK_CLOUD, "project_id": base.PROJECT["project_id"], "route": "ark"}
STOCK_NORMAL_PROFILE = {key: value for key, value in STOCK_PROFILE.items() if key != "draft_preview"}
STOCK_NORMAL_PROFILE["normal_generation"] = True
STOCK_SHOT = {"channel_uuid": "97183e76-7edb-47ec-8a72-a7d48467de89",
              "shot_uuid": "69e40d84-d57d-4ce3-beed-1168820c095a",
              "source_node_instance_id": "82bac222-0692-41bb-8121-de206682a74f",
              "number": 1, "name": "QA Shot"}
METRICS = Counter()


def function_node(source, name="seedance_generation_capabilities"):
    return next(node for node in ast.parse(source).body
                if isinstance(node, ast.FunctionDef)
                and node.name == name)


def function_hash(node):
    normalized = deepcopy(node)
    for item in ast.walk(normalized):
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and getattr(item, "type_params", None) == []:
            # ast.dump omits an absent optional field in both Python 3.11/3.12.
            # Remove only this known version-added, semantically empty field.
            del item.type_params
    return hashlib.sha256(ast.dump(normalized, include_attributes=False).encode()).hexdigest()


class RouteOpener:
    """Honor the server query boundary rather than return v3 for every GET."""
    def __init__(self):
        self.calls = []
        self.responses = []
        self.transform = lambda document, draft, occurrence: document
        self.scoped_transform = None
        self.scoped_normal_transform = None
        self.response_url = lambda request: request.full_url
        self.get_count = Counter()
        self.job_id = "job-" + "c" * 32
        self.final_state_by_resolution = None
        self.cloud_preflight = {"provider_submitted": False, "files": []}

    @property
    def posts(self):
        return [call for call in self.calls
                if call["method"] == "POST" and call["path"] == GENERATE_PATH]

    @property
    def capability_paths(self):
        return [call["path"] for call in self.calls
                if call["method"] == "GET" and call["path"] in (CAP_PATH, DRAFT_PATH, STOCK_DRAFT_PATH, STOCK_NORMAL_PATH)]

    @property
    def state_paths(self):
        return [call["path"] for call in self.calls
                if call["method"] == "GET"
                and call["path"].startswith("/api/v1/reviews/tasks/")
                and urlsplit(call["path"]).path.endswith("/draft-final")]

    def open(self, request, timeout):
        assert request.get_header("Authorization") == "Bearer " + SYNTHETIC_TOKEN
        # Existing-task refresh uses the approved per-request 300-second cap.
        # Project/capability ownership must not depend on the old 60s fixture.
        assert 0 < timeout <= 300
        parsed = urlsplit(request.full_url)
        path = parsed.path + ("?" + parsed.query if parsed.query else "")
        method = request.get_method()
        body = json.loads(request.data) if request.data is not None else None
        self.calls.append({"method": method, "path": path, "body": deepcopy(body),
                           "idempotency_key": request.get_header("Idempotency-key", ""),
                           "prefer": request.get_header("Prefer", "")})
        METRICS["synthetic_authenticated_requests"] += 1
        if (method == "GET" and parsed.path.startswith("/api/v1/reviews/tasks/")
                and parsed.path.endswith("/draft-final")):
            assert request.data is None
            source_id = parsed.path.split("/")[-2]
            assert source_id == base.JOB
            assert parsed.query == "resolution=both"
            if self.final_state_by_resolution is not None:
                result = {"schema": "hmb-draft-final-scalar-pair-v1",
                          "states": {target: self.final_state_by_resolution(target) for target in t.DRAFT_FINAL_RESOLUTIONS}}
            else:
                now = int(time.time())
                result = {"schema": "hmb-review-draft-final-v1", "state_schema": "hmb-draft-final-state-v1",
                    "source_task_id": source_id, "state": "available", "is_draft": True,
                    "eligible": True, "consumed": False, "checked_at": now, "expires_at": now + 604800,
                    "owner_user_id": 1, "idempotency_key": t._seedance_draft_final_request_id(source_id),
                    "child_task_id": None, "child_status": None, **base.PROJECT}
            METRICS["synthetic_draft_final_state_gets"] += 1
        elif method == "GET" and path == "/api/v1/maintenance-intake/capabilities":
            # This fixture represents the older native-only Broker. Preserve
            # all original capability/body assertions; the optional new route
            # is explicitly absent rather than a forged queue-readiness flag.
            raise urllib.error.HTTPError(request.full_url, 404, "No intake adapter", {}, io.BytesIO(b'{}'))
        elif method == "GET" and path == "/api/v1/reviews/capabilities":
            assert request.data is None
            result = {"schema": "hmb-review-portal", "version": 1, "review_portal": True,
                      "page_url": "/reviews", "page_size": 20, "retention_days": 30,
                      "project_routing": {
                          "generation_project_selection_schemas": [t.PROJECT_SELECTION_SCHEMA, t.ONLY_PROJECT_SELECTION_SCHEMA],
                      }}
        elif method == "GET":
            assert path in (CAP_PATH, DRAFT_PATH, STOCK_DRAFT_PATH, STOCK_NORMAL_PATH), path
            assert request.data is None
            if path == STOCK_DRAFT_PATH:
                assert self.scoped_transform is not None, "Unexpected scoped capability lookup"
                document = self.scoped_transform(seedance_generation_capabilities(draft=True))
            elif path == STOCK_NORMAL_PATH:
                assert self.scoped_normal_transform is not None, "Unexpected Normal scoped capability lookup"
                document = self.scoped_normal_transform(seedance_generation_capabilities())
            else:
                draft = path == DRAFT_PATH
                self.get_count[draft] += 1
                document = self.transform(seedance_generation_capabilities(draft=draft),
                                          draft, self.get_count[draft])
            if isinstance(document, BaseException):
                raise document
            if isinstance(document, int):
                raise urllib.error.HTTPError(request.full_url, document,
                    "Synthetic capability rejection", {}, io.BytesIO(b'{"error":"offline rejection"}'))
            self.responses.append((path, deepcopy(document)))
            result = document
        elif method == "POST" and path == "/api/v1/preflight/griptape-cloud":
            assert body == {}
            result = self.cloud_preflight
        elif method == "POST" and path == GENERATE_PATH:
            assert request.get_header("Idempotency-key") == body["client_request_id"]
            METRICS["synthetic_generation_posts"] += 1
            result = {"id": self.job_id, "status": "succeeded", "video_url": "offline-fixture"}
        elif method == "POST" and path.startswith("/api/v1/jobs/") and path.endswith("/refresh"):
            assert body is None
            METRICS["synthetic_refresh_posts"] += 1
            result = {"id": path.split("/")[-2], "status": "succeeded", "video_url": "offline-fixture"}
        else:
            raise AssertionError(f"Unexpected synthetic transport: {method} {path}")
        response = io.BytesIO(json.dumps(result).encode())
        response.status = 200
        response.geturl = lambda: self.response_url(request)
        return response


def bridge_for(opener):
    # The real JSON transport supplies and validates the synthetic auth header.
    # Replacing these two methods prevents any reading/clearing of user tokens.
    bridge = t._HMBAIBrokerBridge(opener=opener, server_url=base.ORIGIN)
    bridge._load_access_token = mock.Mock(return_value=SYNTHETIC_TOKEN)
    bridge._clear_access_token = mock.Mock()
    return bridge


def advertise_stock(opener, profile=STOCK_PROFILE, *, discovery="project", status=None):
    def advertise(document, draft, _occurrence):
        if draft and discovery is not None:
            document["models"][t.SEEDANCE_2_5_MODEL_ID]["stock_request_scope"] = discovery
        document["generation_shot_metadata"] = {
            "schema": t.GENERATION_SHOT_METADATA_SCHEMA, "version": 1,
            "field": t.GENERATION_SHOT_METADATA_FIELD, "enabled": True,
        }
        return document

    def scoped(document):
        if status is not None:
            return status
        if profile is not None:
            document["models"][t.SEEDANCE_2_5_MODEL_ID]["stock_request"] = deepcopy(profile)
        return document

    opener.transform = advertise
    opener.scoped_transform = scoped


def advertise_stock_normal(opener, profile=STOCK_NORMAL_PROFILE, *, discovery=True):
    # Draft capability remains independently advertised; it must never be
    # mistaken for Normal consent or queried for a Normal request.
    advertise_stock(opener)
    previous = opener.transform

    def ordinary(document, draft, occurrence):
        document = previous(document, draft, occurrence)
        if not draft and discovery:
            document["models"][t.SEEDANCE_2_5_MODEL_ID]["stock_request_scope"] = "project"
        return document

    def scoped(document):
        if profile is not None:
            document["models"][t.SEEDANCE_2_5_MODEL_ID]["stock_request"] = deepcopy(profile)
        return document

    opener.transform = ordinary
    opener.scoped_normal_transform = scoped


def stock_reference(filename, digest):
    url = f"https://{STOCK_CLOUD}/artifact_url_storage/fixtures/{filename}?sig=fixture%2F%2B&se=2099-12-01T00%3A00%3A00Z"
    return url + "#hmb-v1=" + digest * 64 + ":321"


def stock_draft_flat():
    return {"model": t.SEEDANCE_2_5_MODEL_ID, "provider": "volcengine_ark",
            "task": t.TASK_REFERENCE_TO_VIDEO, "input_mode": t.INPUT_MODE_MULTIMODAL_REFERENCES,
            "draft": True, "resolution": "480p", "quality": "480p", "aspect_ratio": "16:9",
            "duration_seconds": 5, "output_format": "mov", "generate_audio": False,
            "watermark": False, "return_last_frame": False, "execution_expires_after": 172800,
            "prompt": "Keep {{SIGN}} literal. 이미지와 영상 순서를 유지.",
            "image_urls": [stock_reference("ref.png", "a")],
            "video_urls": [stock_reference("ref.mp4", "b")],
            "hmb_generation_mode": "shot", "hmb_shot": deepcopy(STOCK_SHOT),
            "client_request_id": "hmb-" + "e" * 32, "project_selection_schema": t.PROJECT_SELECTION_SCHEMA,
            **base.PROJECT}


def stock_normal_flat(*, task=t.TASK_TEXT_ONLY, mode="shot"):
    payload = stock_draft_flat()
    payload.pop("draft")
    payload.update(task=task, input_mode=t.TASK_INPUT_MODES[task], output_format="mp4",
                   quality="720p", resolution="720p")
    if task == t.TASK_TEXT_ONLY:
        payload.pop("image_urls")
        payload.pop("video_urls")
    if mode == "only":
        payload.pop("hmb_shot")
        payload.update(hmb_generation_mode="only", project_selection_schema=t.ONLY_PROJECT_SELECTION_SCHEMA)
    return payload


async def fake_stock_builder(flat, *, cloud_host):
    """Predict the pure adapter result without importing the Griptape SDK."""
    assert cloud_host == STOCK_CLOUD
    content = [{"type": "text", "text": flat["prompt"]}]
    proofs = []
    for field, kind in (("image_urls", "image"), ("video_urls", "video"), ("audio_urls", "audio")):
        for reference in flat.get(field, ()):
            url, proof = reference.split("#hmb-v1=")
            digest, size = proof.split(":")
            key = kind + "_url"
            proofs.append({"content_index": len(content), "sha256": digest, "bytes": int(size)})
            content.append({"type": key, key: {"url": url}, "role": "reference_" + kind})
    outer = {key: flat[key] for key in ("project_id", "project_name", "project_selection_schema",
                                        "client_request_id", "hmb_generation_mode", "hmb_shot") if key in flat}
    payload = {"model": "dreamina-seedance-2-5-260628", "content": content,
               "resolution": flat["resolution"], "ratio": flat["aspect_ratio"],
               "duration": flat["duration_seconds"], "output_format": flat["output_format"],
               "generate_audio": flat["generate_audio"], "watermark": flat["watermark"],
               "return_last_frame": flat["return_last_frame"]}
    if flat.get("draft") is True:
        payload["draft"] = True
    if flat.get("task") == t.TASK_REFERENCE_TO_VIDEO:
        payload["omni_reference_task_type"] = "reference"
    return {**outer, STOCK_FIELD: {"payload": payload, "cloud_proofs": proofs}}


def mock_stock_builder(builder):
    """Keep the offline adapter fixture compatible with both negotiated wire forms."""
    def project_legacy(flat, envelope):
        text = envelope[STOCK_FIELD]["payload"]["content"][0]["text"]
        return {**flat, "prompt": text}

    return mock.patch.dict(sys.modules, {STOCK_MODULE: SimpleNamespace(
        build_stock_request=builder, legacy_project_request=project_legacy,
    )})


def stock_ark_final_flat(resolution):
    return {"provider": "volcengine_ark", "model": t.SEEDANCE_2_5_MODEL_ID,
            "draft_job_id": base.JOB, "resolution": resolution, "output_format": "mov",
            "client_request_id": t._seedance_draft_final_request_id(base.JOB, resolution, version=1),
            **base.PROJECT}


def advertise_stock_ark_final(opener, children=None, *, transform=lambda document: document):
    children = children if children is not None else {}
    now = int(time.time())
    expires_at = now + 604800

    def capability(document, draft, _occurrence):
        if draft:
            document["models"][t.SEEDANCE_2_5_MODEL_ID]["draft_final_resolutions"] = ["1080p", "4k"]
        return document

    def state(resolution):
        child = children.get(resolution)
        result = {"schema": "hmb-review-draft-final-v1", "state_schema": "hmb-draft-final-state-v1",
            "source_task_id": base.JOB, "resolution": resolution, "is_draft": True,
            "state": "completed" if child else "available", "eligible": not child,
            "consumed": bool(child), "child_task_id": child,
            "child_status": "completed" if child else None, "owner_user_id": 7,
            "checked_at": now, "expires_at": expires_at,
            "idempotency_key": stock_ark_final_flat(resolution)["client_request_id"], **base.PROJECT}
        if child is None:
            result.update(stock_request_required=True, stock_draft_source={
                "broker_job_id": base.JOB, "provider_draft_id": STOCK_PROVIDER_DRAFT,
                "project_id": base.PROJECT["project_id"], "expires_at": expires_at, "route": "ark"})
        return transform(result)

    opener.transform = capability
    opener.final_state_by_resolution = state


async def fake_stock_ark_final_builder(flat, *, cloud_host, provider_draft_id):
    assert cloud_host == STOCK_CLOUD
    assert provider_draft_id == STOCK_PROVIDER_DRAFT
    outer = {key: flat[key] for key in ("project_id", "project_name", "client_request_id", "draft_job_id")}
    payload = {"model": "dreamina-seedance-2-5-260628", "resolution": flat["resolution"],
               "output_format": flat["output_format"], "content": [
                   {"type": "draft_task", "draft_task": {"id": provider_draft_id}},
               ]}
    payload.update({key: flat[key] for key in ("watermark", "return_last_frame") if key in flat})
    return {**outer, STOCK_FIELD: {"payload": payload, "cloud_proofs": []}}


class RoutingNode(base.Node):
    def __init__(self, action=t.DRAFT_ACTION_OFF, *, output_format="mov"):
        values = base.params(action)
        values.update(resolution="1080p" if action == t.DRAFT_ACTION_FINAL else "480p",
                      output_format=output_format)
        super().__init__(values)
        self.transport = RouteOpener()
        self.bridge = bridge_for(self.transport)
        self.media_snapshots = []
        authored_path = str(Path(self.base.name, "authored." + output_format))
        self.parameter_values.update(output_format=output_format, output_file=authored_path)
        self.destination = SimpleNamespace(resolve=lambda: authored_path)
        self.build = mock.Mock(return_value=self.destination)
        self._output_file = SimpleNamespace(build_file=self.build,
                                            _default_filename=Path(authored_path).name)
        self.selection = {"schema": t.PROJECT_SELECTION_SCHEMA, "project": deepcopy(base.PROJECT)}
        self._capture_imageasset_project_selection = mock.Mock(return_value=self.selection)
        if action == t.DRAFT_ACTION_FINAL:
            # Final now validates a fresh authenticated state against the
            # locally retained source, not merely an execution-copy parameter.
            self._store_draft_source(deepcopy(values["_hmb_draft_source"]))

    def _resolve_exact_shot_generation_inputs(self, values):
        return {**values, "_hmb_imageasset_project_selection": deepcopy(self.selection)}

    def _prepare_video_references_for_run(self, values):
        self.upload_calls += 1
        self.media_snapshots.append(deepcopy(values))
        return values


def route_formats(document, *, ordinary=None, draft=None):
    profile = document["models"][t.SEEDANCE_2_5_MODEL_ID]
    if ordinary is not None:
        profile["output_formats"] = deepcopy(ordinary)
    if draft is not None and "draft_output_formats" in profile:
        profile["draft_output_formats"] = deepcopy(draft)
    return document


class CapabilityRoutingTests(unittest.TestCase):
    def setUp(self):
        selected = mock.patch.object(t._broker_config, "load_broker_base_url", return_value=base.ORIGIN)
        selected.start()
        self.addCleanup(selected.stop)
        self.boundaries = mock.patch.object(t, "_resolve_mp4_decode_verifier",
            return_value=SimpleNamespace(executable="offline-fixture", backend="test"))
        self.boundaries.start()
        self.review = mock.patch.object(t._review, "capture_inputs", return_value={})
        self.review.start()
        self.diagnostics = mock.patch.object(t._broker_transport, "_broker_log_transport_error")
        self.diagnostics.start()
        self.token_fence = mock.patch.object(t._broker_transport, "_broker_load_token",
            side_effect=AssertionError("Offline regression attempted to load a real credential"))
        self.token_fence.start()
        self.network_fence = mock.patch.object(t.urllib.request.OpenerDirector, "open",
            side_effect=AssertionError("Offline regression attempted an external request"))
        self.network_fence.start()
        self.origin_fence = mock.patch.object(t._review, "bind_task_origin")
        self.origin_fence.start()
        self.project_fence = mock.patch.object(t._review, "bind_task_project")
        self.project_fence.start()
        self.addCleanup(self.boundaries.stop)
        self.addCleanup(self.review.stop)
        self.addCleanup(self.diagnostics.stop)
        self.addCleanup(self.token_fence.stop)
        self.addCleanup(self.network_fence.stop)
        self.addCleanup(self.origin_fence.stop)
        self.addCleanup(self.project_fence.stop)

    def tearDown(self):
        while base.TEMPORARIES:
            base.TEMPORARIES.pop().cleanup()

    def test_frozen_actual_server_contract_is_portable_and_route_sensitive(self):
        fixture = function_node(Path(__file__).read_text(encoding="utf-8"))
        self.assertEqual(function_hash(fixture), SERVER_FIXTURE_AST_SHA256)
        changed = deepcopy(fixture)
        version = next(value for key, value in zip(changed.body[-1].value.keys, changed.body[-1].value.values)
                       if isinstance(key, ast.Constant) and key.value == "version")
        version.body.value = 99
        self.assertNotEqual(function_hash(changed), SERVER_FIXTURE_AST_SHA256)
        for field in ("argument", "return", "docstring"):
            with self.subTest(changed_semantic_field=field):
                changed = deepcopy(fixture)
                if field == "argument":
                    changed.args.kw_defaults[0].value = True
                elif field == "return":
                    changed.returns = ast.Name(id="dict", ctx=ast.Load())
                else:
                    changed.body[0].value.value += " changed"
                self.assertNotEqual(function_hash(changed), SERVER_FIXTURE_AST_SHA256)
        if hasattr(ast, "TypeVar"):
            generic = deepcopy(fixture)
            generic.type_params = [ast.TypeVar(name="T", bound=None)]
            self.assertNotEqual(function_hash(generic), SERVER_FIXTURE_AST_SHA256)
        ordinary = seedance_generation_capabilities()
        draft = seedance_generation_capabilities(draft=True)
        self.assertEqual((ordinary["version"], draft["version"]), (2, 3))
        profile = ordinary["models"][t.SEEDANCE_2_5_MODEL_ID]
        self.assertEqual(set(profile), {"tasks", "output_formats", "return_last_frame"})
        self.assertEqual(profile["output_formats"], ["mp4", "mov"])
        self.assertEqual(draft["models"][t.SEEDANCE_2_5_MODEL_ID]["draft_output_formats"], ["mp4", "mov"])
        # Portable CI always runs the frozen contract above. When the local
        # server source exists, extract only its pure function (never import it).
        local_server = SERVER_APP
        if local_server.is_file():
            actual = function_node(local_server.read_text(encoding="utf-8-sig"))
            actual_hash = function_hash(actual)
            self.assertIn(actual_hash, {SERVER_FIXTURE_AST_SHA256,
                                      SERVER_SHOT_METADATA_CANDIDATE_AST_SHA256,
                                      SERVER_SHARED_WRAPPER_AST_SHA256})
            namespace = {name: globals()[name] for name in (
                "SEEDANCE_DRAFT_SOURCE_TTL_SECONDS", "GENERATION_MODE_METADATA_SCHEMA",
                "GENERATION_MODE_METADATA_FIELD", "GENERATION_MODE_METADATA_CHOICES",
                "GENERATION_TASK_METADATA_FIELD", "GENERATION_TASK_METADATA_CHOICES")}
            candidate = actual_hash in {SERVER_SHOT_METADATA_CANDIDATE_AST_SHA256,
                                       SERVER_SHARED_WRAPPER_AST_SHA256}
            shot_capability = {"schema": "hmb-generation-shot-metadata", "version": 1,
                               "field": "hmb_shot", "enabled": True}
            if candidate:
                namespace["review_submission_shots"] = SimpleNamespace(
                    capability=lambda: deepcopy(shot_capability))
            if actual_hash == SERVER_SHARED_WRAPPER_AST_SHA256:
                helper = function_node(local_server.with_name("seedance_capabilities.py").read_text(
                    encoding="utf-8-sig"), name="build_capabilities")
                self.assertEqual(function_hash(helper), SERVER_SHARED_BUILDER_AST_SHA256)
                helper_namespace = {"review_submission_shots": namespace["review_submission_shots"]}
                exec(compile(ast.Module(body=[helper], type_ignores=[]),
                             "<pure-shared-capability-builder>", "exec"), helper_namespace)
                namespace["seedance_capabilities"] = SimpleNamespace(
                    build_capabilities=helper_namespace[helper.name])
            exec(compile(ast.Module(body=[actual], type_ignores=[]), "<pure-server-fixture>", "exec"), namespace)
            for selected in (False, True):
                expected = seedance_generation_capabilities(draft=selected)
                if candidate:
                    expected["generation_shot_metadata"] = deepcopy(shot_capability)
                self.assertEqual(namespace[actual.name](draft=selected), expected)

    def test_actual_bridge_ordinary_v2_route_and_wire_never_opt_into_draft(self):
        node = RoutingNode()
        asyncio.run(node._process_generation_impl())
        self.assertEqual(node.transport.capability_paths, [CAP_PATH, CAP_PATH])
        self.assertEqual(node.transport.state_paths, [])
        self.assertEqual(len(node.transport.posts), 1)
        for _, document in node.transport.responses:
            self.assertEqual(document["version"], 2)
            self.assertNotIn("draft_output_formats", document["models"][t.SEEDANCE_2_5_MODEL_ID])
        body = node.transport.posts[0]["body"]
        self.assertNotIn("draft", body)
        self.assertNotIn("draft_job_id", body)
        self.assertEqual(body["output_format"], "mov")
        self.assertEqual(node.saved[0][2]["output_format"], "mov")
        self.assertTrue(node.saved[0][1].endswith(".mov"))

    def test_five_same_draft480_mov_generators_each_submit_once_and_never_auto_final(self):
        nodes = []
        for index in range(5):
            node = RoutingNode(t.DRAFT_ACTION_PREVIEW)
            node.transport.job_id = "job-" + str(index + 1) * 32
            # Exercise the real completed-Agent fence with five independent
            # synthetic results; no Agent/model execution is part of this test.
            snapshot = mock.Mock(return_value={"status": "succeeded", "run_id": str(index),
                "output_sha256": hashlib.sha256(node.values["prompt"].encode()).hexdigest()})
            node._manual_agent_prompt_source = mock.Mock(return_value=SimpleNamespace(
                _hmb_execution_result_snapshot=snapshot))
            node._assert_agent_result_available = t.HMBSeedanceGeneration._assert_agent_result_available.__get__(node)
            asyncio.run(node._process_generation_impl())
            nodes.append(node)
            self.assertEqual(len(node.transport.posts), 1)
            body = node.transport.posts[0]["body"]
            self.assertIs(body["draft"], True)
            self.assertEqual((body["resolution"], body["quality"], body["output_format"]),
                             ("480p", "480p", "mov"))
            self.assertNotIn("draft_job_id", body)
            self.assertGreaterEqual(len(node.transport.capability_paths), 2)
            self.assertEqual(set(node.transport.capability_paths), {DRAFT_PATH})
            self.assertEqual(node.transport.state_paths, [])
            self.assertEqual(node.upload_calls, 1)
            self.assertEqual(len(node.saved), 1)
            self.assertTrue(node.saved[0][1].endswith(".mov"))
            self.assertEqual(node.saved[0][2]["output_format"], "mov")
            self.assertTrue(snapshot.called)
        self.assertEqual(len({node.transport.posts[0]["body"]["client_request_id"] for node in nodes}), 5)
        METRICS["same_draft480_mov_generators"] += len(nodes)
        METRICS["completed_agent_result_fences"] += len(nodes)

    def test_authenticated_stock_opt_in_uses_one_exact_draft_request(self):
        opener = RouteOpener()
        advertise_stock(opener)
        bridge = bridge_for(opener)
        payload = stock_draft_flat()
        frozen = deepcopy(payload)
        build = mock.AsyncMock(side_effect=fake_stock_builder)
        with (
            mock_stock_builder(build),
            mock.patch.object(t._BROKER_NATIVE_SUBMISSION_CONTEXT, "native_draft_preview", True, create=True),
        ):
            response = bridge.generate_seedance(payload, timeout=2)
        build.assert_awaited_once()
        self.assertEqual(build.await_args.kwargs, {"cloud_host": STOCK_CLOUD})
        self.assertEqual(payload, frozen)
        self.assertEqual(response["id"], opener.job_id)
        self.assertEqual(set(opener.capability_paths), {DRAFT_PATH, STOCK_DRAFT_PATH})
        self.assertEqual(opener.capability_paths.count(STOCK_DRAFT_PATH), 1)
        self.assertEqual(opener.capability_paths[-1], STOCK_DRAFT_PATH)
        self.assertEqual(len(opener.posts), 1)
        post = opener.posts[0]
        self.assertEqual(post["idempotency_key"], frozen["client_request_id"])
        self.assertEqual(post["prefer"], "respond-async")
        self.assertEqual(post["body"], asyncio.run(fake_stock_builder(frozen, cloud_host=STOCK_CLOUD)))
        self.assertEqual(post["body"][STOCK_FIELD]["payload"]["content"][0]["text"], frozen["prompt"])

    def test_missing_or_invalid_stock_profile_keeps_authenticated_legacy_draft(self):
        for profile in (None, "not-a-profile", {**STOCK_PROFILE, "draft_preview": 1},
                        {**STOCK_PROFILE, "schema": "unknown"},
                        {**STOCK_PROFILE, "cloud_host": "another.blob.core.windows.net"},
                        {key: value for key, value in STOCK_PROFILE.items() if key != "project_id"},
                        {**STOCK_PROFILE, "project_id": "superwings12"},
                        {**STOCK_PROFILE, "project_id": base.PROJECT["project_id"].upper()}):
            with self.subTest(profile=profile):
                opener = RouteOpener()
                advertise_stock(opener, profile)
                bridge = bridge_for(opener)
                build = mock.AsyncMock(side_effect=fake_stock_builder)
                payload = stock_draft_flat()
                with (
                    mock_stock_builder(build),
                    mock.patch.object(t._BROKER_NATIVE_SUBMISSION_CONTEXT, "native_draft_preview", True, create=True),
                ):
                    bridge.generate_seedance(payload, timeout=2)
                build.assert_awaited_once()
                self.assertEqual(opener.capability_paths.count(STOCK_DRAFT_PATH), 1)
                self.assertEqual(len(opener.posts), 1)
                post = opener.posts[0]
                self.assertNotIn(STOCK_FIELD, post["body"])
                self.assertIs(post["body"]["draft"], True)
                self.assertEqual(post["body"]["image_urls"], payload["image_urls"])
                self.assertEqual(post["prefer"], "respond-async")
                self.assertEqual(post["idempotency_key"], payload["client_request_id"])

    def test_scoped_nonark_stock_draft_route_is_rejected_before_create(self):
        for route in (None, "managed", "griptape", "unknown", "ARK", True):
            with self.subTest(route=route):
                opener = RouteOpener()
                profile = deepcopy(STOCK_PROFILE)
                if route is None:
                    profile.pop("route")
                else:
                    profile["route"] = route
                advertise_stock(opener, profile)
                bridge = bridge_for(opener)
                build = mock.AsyncMock(side_effect=AssertionError("Non-Ark route reached the Stock builder"))
                with (
                    mock_stock_builder(build),
                    mock.patch.object(t._BROKER_NATIVE_SUBMISSION_CONTEXT, "native_draft_preview", True, create=True),
                    self.assertRaises(t._StockDraftPreflightError),
                ):
                    bridge.generate_seedance(stock_draft_flat(), timeout=2)
                build.assert_not_awaited()
                self.assertEqual(opener.capability_paths.count(STOCK_DRAFT_PATH), 1)
                self.assertEqual(opener.posts, [])

    def test_missing_or_nonliteral_project_discovery_never_queries_scoped_capability(self):
        for discovery in (None, "PROJECT", True):
            with self.subTest(discovery=discovery):
                opener = RouteOpener()
                advertise_stock(opener, discovery=discovery)
                bridge = bridge_for(opener)
                build = mock.AsyncMock(side_effect=fake_stock_builder)
                with (
                    mock_stock_builder(build),
                    mock.patch.object(t._BROKER_NATIVE_SUBMISSION_CONTEXT, "native_draft_preview", True, create=True),
                ):
                    bridge.generate_seedance(stock_draft_flat(), timeout=2)
                build.assert_awaited_once()
                self.assertNotIn(STOCK_DRAFT_PATH, opener.capability_paths)
                self.assertEqual(len(opener.posts), 1)
                self.assertNotIn(STOCK_FIELD, opener.posts[0]["body"])

    def test_advertisement_does_not_reinterpret_nonstock_native_inputs_or_other_routes(self):
        cases = {
            "custom_expiry": {"execution_expires_after": 86400},
            "noncloud_video": {"video_urls": ["https://assets.example.invalid/video.mp4"]},
            "cloud_without_proof": {"image_urls": [stock_reference("ref.png", "a").partition("#")[0]]},
            "only": {"hmb_generation_mode": "only", "hmb_shot": None, "project_selection_schema": None},
            "normal": {"draft": False},
        }
        for name, changes in cases.items():
            with self.subTest(case=name):
                opener = RouteOpener()
                advertise_stock(opener)
                bridge = bridge_for(opener)
                build = mock.AsyncMock(side_effect=fake_stock_builder)
                payload = {**stock_draft_flat(), **changes}
                with (
                    mock_stock_builder(build),
                    mock.patch.object(t._BROKER_NATIVE_SUBMISSION_CONTEXT, "native_draft_preview", True, create=True),
                ):
                    bridge.generate_seedance(payload, timeout=2)
                (build.assert_awaited_once if name == "normal" else build.assert_not_awaited)()
                self.assertNotIn(STOCK_DRAFT_PATH, opener.capability_paths)
                self.assertEqual(len(opener.posts), 1)
                post = opener.posts[0]
                self.assertNotIn(STOCK_FIELD, post["body"])
                self.assertEqual(post["idempotency_key"], payload["client_request_id"])
                if name == "custom_expiry":
                    self.assertEqual(post["body"]["execution_expires_after"], 86400)

    def test_broken_stock_builder_stops_before_create_without_fallback(self):
        opener = RouteOpener()
        advertise_stock(opener)
        bridge = bridge_for(opener)
        build = mock.AsyncMock(side_effect=ValueError("Stock builder refused current installed contract"))
        with (
            mock_stock_builder(build),
            mock.patch.object(t._BROKER_NATIVE_SUBMISSION_CONTEXT, "native_draft_preview", True, create=True),
            self.assertRaises(t._StockDraftPreflightError) as caught,
        ):
            bridge.generate_seedance(stock_draft_flat(), timeout=2)
        build.assert_awaited_once()
        self.assertFalse(caught.exception.submission_outcome_unknown)
        self.assertEqual(opener.posts, [])

    def test_authenticated_scoped_lookup_failures_never_fall_back_to_create(self):
        for failure in (401, 403, 404, 503, "redirect", "invalid-response"):
            with self.subTest(failure=failure):
                opener = RouteOpener()
                advertise_stock(opener, status=failure if type(failure) is int else None)
                if failure == "redirect":
                    opener.response_url = lambda request: (
                        "https://redirect.invalid" + STOCK_DRAFT_PATH
                        if "?draft=1&project_id=" in request.full_url else request.full_url)
                if failure == "invalid-response":
                    opener.scoped_transform = lambda document: {**document, "version": 9}
                bridge = bridge_for(opener)
                build = mock.AsyncMock(side_effect=AssertionError("Unverified profile reached the Stock adapter"))
                with (
                    mock_stock_builder(build),
                    mock.patch.object(t._BROKER_NATIVE_SUBMISSION_CONTEXT, "native_draft_preview", True, create=True),
                    self.assertRaises(t._StockDraftPreflightError),
                ):
                    bridge.generate_seedance(stock_draft_flat(), timeout=2)
                build.assert_not_awaited()
                self.assertEqual(opener.capability_paths.count(STOCK_DRAFT_PATH), 1)
                self.assertEqual(opener.posts, [])

    def test_project_normal_text_mp4_uses_independent_stock_scope_and_literal_false_flags(self):
        opener = RouteOpener()
        advertise_stock_normal(opener)
        bridge = bridge_for(opener)
        payload = stock_normal_flat()
        frozen = deepcopy(payload)
        build = mock.AsyncMock(side_effect=fake_stock_builder)
        with (
            mock_stock_builder(build),
            mock.patch.object(t._BROKER_NATIVE_SUBMISSION_CONTEXT, "native_draft_preview", True, create=True),
        ):
            response = bridge.generate_seedance(payload, timeout=2)
        build.assert_awaited_once()
        self.assertEqual(build.await_args.kwargs, {"cloud_host": STOCK_CLOUD})
        self.assertEqual(build.await_args.args[0]["task"], t.TASK_TEXT_ONLY)
        self.assertEqual(payload, frozen)
        self.assertEqual(response["id"], opener.job_id)
        self.assertIn(CAP_PATH, opener.capability_paths)
        self.assertEqual(opener.capability_paths.count(STOCK_NORMAL_PATH), 1)
        self.assertNotIn(DRAFT_PATH, opener.capability_paths)
        self.assertNotIn(STOCK_DRAFT_PATH, opener.capability_paths)
        self.assertEqual(len(opener.posts), 1)
        post = opener.posts[0]
        self.assertEqual(post["idempotency_key"], frozen["client_request_id"])
        self.assertEqual(post["prefer"], "")
        self.assertEqual(post["body"], asyncio.run(fake_stock_builder(frozen, cloud_host=STOCK_CLOUD)))
        nested = post["body"][STOCK_FIELD]["payload"]
        self.assertEqual(nested["output_format"], "mp4")
        for flag in ("generate_audio", "watermark", "return_last_frame"):
            self.assertIs(nested[flag], False)

    def test_fixed_normal_stock_cannot_submit_as_another_account_after_scoped_get(self):
        opener = RouteOpener()
        advertise_stock_normal(opener)
        bridge = bridge_for(opener)
        payload = stock_normal_flat()
        self.assertGreater(payload["duration_seconds"], 0)

        async def switch_account_after_scope(flat, **kwargs):
            self.assertEqual(opener.capability_paths.count(STOCK_NORMAL_PATH), 1)
            bridge._load_access_token.return_value = "fixture-different-account"
            return await fake_stock_builder(flat, **kwargs)

        builder = mock.AsyncMock(side_effect=switch_account_after_scope)
        with (
            mock_stock_builder(builder),
            mock.patch.object(t._BROKER_NATIVE_SUBMISSION_CONTEXT, "native_draft_preview", True, create=True),
            mock.patch.object(bridge, "_request_json", wraps=bridge._request_json) as request,
            self.assertRaisesRegex(t._StockDraftPreflightError, "account changed"),
        ):
            bridge.generate_seedance(payload, timeout=2)

        builder.assert_awaited_once()
        scoped = [call for call in request.call_args_list if call.args == ("GET", STOCK_NORMAL_PATH)]
        self.assertEqual(len(scoped), 1)
        self.assertEqual(scoped[0].kwargs["expected_auth_digest"], hashlib.sha256(SYNTHETIC_TOKEN.encode()).hexdigest())
        self.assertEqual(opener.posts, [])

    def test_recent_draft_discovery_does_not_hide_first_normal_opt_in(self):
        opener = RouteOpener()
        advertise_stock_normal(opener)
        bridge = bridge_for(opener)
        self.assertEqual(bridge.require_seedance_draft_features(output_format="mov"), "mov")
        self.assertEqual(opener.capability_paths, [DRAFT_PATH])
        opener.calls.clear()

        build = mock.AsyncMock(side_effect=fake_stock_builder)
        payload = stock_normal_flat()
        with (
            mock_stock_builder(build),
            mock.patch.object(t._BROKER_NATIVE_SUBMISSION_CONTEXT, "native_draft_preview", True, create=True),
        ):
            bridge.generate_seedance(payload, timeout=2)
        build.assert_awaited_once()
        self.assertEqual(opener.capability_paths, [CAP_PATH, STOCK_NORMAL_PATH])
        self.assertEqual(len(opener.posts), 1)
        self.assertIn(STOCK_FIELD, opener.posts[0]["body"])
        self.assertEqual(opener.posts[0]["prefer"], "")

    def test_project_only_normal_reference_preserves_signed_original_proofs(self):
        for proven in (True, False):
            with self.subTest(proven=proven):
                opener = RouteOpener()
                advertise_stock_normal(opener)
                bridge = bridge_for(opener)
                payload = stock_normal_flat(task=t.TASK_REFERENCE_TO_VIDEO, mode="only")
                if not proven:
                    payload["video_urls"][0] = payload["video_urls"][0].partition("#")[0]
                build = mock.AsyncMock(side_effect=fake_stock_builder)
                with (
                    mock_stock_builder(build),
                    mock.patch.object(t._BROKER_NATIVE_SUBMISSION_CONTEXT, "native_draft_preview", True, create=True),
                    mock.patch.object(bridge, "require_generation_project_selection") as selection,
                ):
                    bridge.generate_seedance(payload, timeout=2)
                selection.assert_called_once()
                self.assertEqual(selection.call_args.args[0], t.ONLY_PROJECT_SELECTION_SCHEMA)
                self.assertEqual(len(opener.posts), 1)
                self.assertEqual(opener.posts[0]["prefer"], "")
                if proven:
                    build.assert_awaited_once()
                    self.assertEqual(opener.capability_paths.count(STOCK_NORMAL_PATH), 1)
                    self.assertEqual(opener.posts[0]["body"],
                                     asyncio.run(fake_stock_builder(payload, cloud_host=STOCK_CLOUD)))
                else:
                    build.assert_not_awaited()
                    self.assertNotIn(STOCK_NORMAL_PATH, opener.capability_paths)
                    self.assertNotIn(STOCK_FIELD, opener.posts[0]["body"])
                    self.assertEqual(opener.posts[0]["body"]["video_urls"], payload["video_urls"])

    def test_normal_stock_needs_normal_discovery_and_route_while_retaining_legacy(self):
        dispositions = (
            ("no_normal_discovery", False, STOCK_NORMAL_PROFILE, False),
            ("optional_normal_descriptor_missing", True, None, False),
            ("draft_only_flag", True, STOCK_PROFILE, False),
            ("normal_route_is_managed", True, {**STOCK_NORMAL_PROFILE, "route": "griptape"}, True),
        )
        for name, discovery, profile, denied in dispositions:
            with self.subTest(case=name):
                opener = RouteOpener()
                advertise_stock_normal(opener, profile, discovery=discovery)
                bridge = bridge_for(opener)
                build = mock.AsyncMock(side_effect=fake_stock_builder)
                payload = stock_normal_flat()
                with (
                    mock_stock_builder(build),
                    mock.patch.object(t._BROKER_NATIVE_SUBMISSION_CONTEXT, "native_draft_preview", True, create=True),
                ):
                    if denied:
                        with self.assertRaises(t._BrokerProtocolError):
                            bridge.generate_seedance(payload, timeout=2)
                    else:
                        bridge.generate_seedance(payload, timeout=2)
                (build.assert_not_awaited if denied else build.assert_awaited_once)()
                self.assertEqual(opener.capability_paths.count(STOCK_NORMAL_PATH), int(discovery))
                self.assertNotIn(STOCK_DRAFT_PATH, opener.capability_paths)
                if denied:
                    self.assertEqual(opener.posts, [])
                else:
                    self.assertEqual(len(opener.posts), 1)
                    self.assertNotIn(STOCK_FIELD, opener.posts[0]["body"])
                    self.assertEqual(opener.posts[0]["idempotency_key"], payload["client_request_id"])

    def test_normal_stock_does_not_reinterpret_non_native_or_explicit_expiry(self):
        for native, expires in ((False, 172800), (True, 86400)):
            with self.subTest(native=native, expires=expires):
                opener = RouteOpener()
                advertise_stock_normal(opener)
                bridge = bridge_for(opener)
                build = mock.AsyncMock(side_effect=AssertionError("Out-of-scope request reached Stock Normal"))
                payload = {**stock_normal_flat(), "execution_expires_after": expires}
                with (
                    mock_stock_builder(build),
                    mock.patch.object(t._BROKER_NATIVE_SUBMISSION_CONTEXT, "native_draft_preview", native, create=True),
                ):
                    bridge.generate_seedance(payload, timeout=2)
                build.assert_not_awaited()
                self.assertNotIn(STOCK_NORMAL_PATH, opener.capability_paths)
                self.assertEqual(len(opener.posts), 1)
                self.assertNotIn(STOCK_FIELD, opener.posts[0]["body"])
                self.assertEqual(opener.posts[0]["body"]["execution_expires_after"], expires)

    def test_native_project_normal_and_draft_preserve_auto_duration_and_audio_only_in_stock(self):
        cases = (("only", False, False), ("only", False, True), ("shot", False, True),
                 ("only", True, False), ("only", True, True), ("shot", True, True))
        for mode, draft, audio_only in cases:
            with self.subTest(mode=mode, draft=draft, audio_only=audio_only):
                opener = RouteOpener()
                advertise_stock_normal(opener)
                bridge = bridge_for(opener)
                payload = stock_normal_flat(
                    mode=mode, task=t.TASK_REFERENCE_TO_VIDEO if audio_only else t.TASK_TEXT_ONLY,
                )
                payload["duration_seconds"] = -1
                if draft:
                    payload.update(draft=True, quality="480p", resolution="480p", output_format="mov")
                if audio_only:
                    payload.pop("image_urls")
                    payload.pop("video_urls")
                    payload["audio_urls"] = [stock_reference("shared.wav", "a")]
                builder = mock.AsyncMock(side_effect=fake_stock_builder)
                with (
                    mock_stock_builder(builder),
                    mock.patch.object(t._BROKER_NATIVE_SUBMISSION_CONTEXT, "native_draft_preview", True, create=True),
                ):
                    response = bridge.generate_seedance(payload, timeout=2)
                self.assertEqual(response["id"], opener.job_id)
                self.assertEqual(len(opener.posts), 1)
                bundle = opener.posts[0]["body"][STOCK_FIELD]
                self.assertEqual(bundle["payload"].get("draft", False), draft)
                self.assertEqual(bundle["payload"]["duration"], -1)
                self.assertEqual(len(bundle["payload"]["content"]), 2 if audio_only else 1)
                if audio_only:
                    self.assertEqual(bundle["payload"]["content"][1]["role"], "reference_audio")
                    self.assertEqual(bundle["cloud_proofs"], [{"content_index": 1, "sha256": "a" * 64, "bytes": 321}])
                self.assertEqual(opener.posts[0]["idempotency_key"], payload["client_request_id"])

    def test_stock_only_options_cannot_fall_back_to_flat_wire(self):
        for name in ("legacy", "missing_scope", "managed", "foreign_proof", "custom_expiry", "web", "unbound_shot", "draft_legacy"):
            with self.subTest(case=name):
                opener = RouteOpener()
                profile = {
                    "missing_scope": None,
                    "managed": {**STOCK_NORMAL_PROFILE, "route": "griptape"},
                }.get(name, STOCK_NORMAL_PROFILE)
                if name == "draft_legacy":
                    advertise_stock(opener, discovery=None)
                else:
                    advertise_stock_normal(opener, profile, discovery=name != "legacy")
                bridge = bridge_for(opener)
                payload = stock_normal_flat(mode="shot" if name == "unbound_shot" else "only", task=t.TASK_REFERENCE_TO_VIDEO)
                if name == "unbound_shot":
                    payload.pop("hmb_shot")
                if name == "draft_legacy":
                    payload.update(draft=True, quality="480p", resolution="480p", output_format="mov")
                payload.pop("image_urls")
                payload.pop("video_urls")
                payload["audio_urls"] = [stock_reference("shared.wav", "a") if name != "foreign_proof"
                                        else "https://other.example/shared.wav"]
                if name == "custom_expiry":
                    payload["execution_expires_after"] = 86400
                builder = mock.AsyncMock(side_effect=fake_stock_builder)
                with (
                    mock_stock_builder(builder),
                    mock.patch.object(t._BROKER_NATIVE_SUBMISSION_CONTEXT, "native_draft_preview", name != "web", create=True),
                    self.assertRaises(t._StockDraftPreflightError),
                ):
                    bridge.generate_seedance(payload, timeout=2)
                if name in {"legacy", "missing_scope", "draft_legacy"}:
                    builder.assert_awaited_once()
                else:
                    builder.assert_not_awaited()
                self.assertEqual(opener.posts, [])

    def test_stock_preview_keeps_authored_options_or_stops_before_media_preparation(self):
        for output, missing in (("mp4", ""), ("mov", ""), ("mp4", "format"), ("mov", "frame")):
            with self.subTest(output=output, missing=missing):
                node = RoutingNode(t.DRAFT_ACTION_PREVIEW, output_format=output)
                node.values.update(_hmb_generation_mode="shot", execution_expires_after=172800,
                    _hmb_draft_authored_output={"output_format": output, "watermark": True, "return_last_frame": True})
                node._capture_generated_video_origin = mock.Mock(return_value=deepcopy(STOCK_SHOT))
                advertise_stock(node.transport)
                scoped = node.transport.scoped_transform

                def selected_profile(document):
                    response = scoped(document)
                    profile = response["models"][t.SEEDANCE_2_5_MODEL_ID]
                    if missing == "format":
                        profile["draft_output_formats"] = ["mov"]
                    if missing == "frame":
                        profile["return_last_frame"] = False
                    return response

                node.transport.scoped_transform = selected_profile
                with mock_stock_builder(fake_stock_builder):
                    if missing:
                        with self.assertRaises(t._StockDraftPreflightError):
                            asyncio.run(node._process_generation_impl())
                    else:
                        asyncio.run(node._process_generation_impl())

                self.assertEqual(node.upload_calls, 0 if missing else 1)
                self.assertEqual(len(node.transport.posts), 0 if missing else 1)
                self.assertEqual(node.transport.capability_paths.count(STOCK_DRAFT_PATH), 1)
                if not missing:
                    body = node.transport.posts[0]["body"][STOCK_FIELD]["payload"]
                    self.assertEqual((body["output_format"], body["watermark"], body["return_last_frame"]),
                                     (output, True, True))
                    self.assertTrue(node.saved[0][1].endswith(".mov"))
                    self.assertTrue(node._generation_recovery_state()["return_last_frame"])

    def test_stock_final_uses_authored_options_instead_of_legacy_mov(self):
        for output, unsupported in (("mp4", ""), ("mov", ""), ("mp4", "format"), ("mov", "frame")):
            with self.subTest(output=output, unsupported=unsupported):
                node = RoutingNode(t.DRAFT_ACTION_FINAL)
                node.values["_hmb_draft_authored_output"] = {
                    "output_format": output, "watermark": True, "return_last_frame": True,
                }
                advertise_stock_ark_final(node.transport, transform=lambda receipt: {**receipt, "owner_user_id": 1})
                if unsupported:
                    original = node.transport.transform

                    def unavailable(document, draft, count):
                        response = original(document, draft, count)
                        if unsupported == "format":
                            return route_formats(response, draft=["mov"])
                        response["models"][t.SEEDANCE_2_5_MODEL_ID]["return_last_frame"] = False
                        return response

                    node.transport.transform = unavailable
                with mock_stock_builder(fake_stock_ark_final_builder):
                    if unsupported:
                        with self.assertRaisesRegex(t._BrokerError, "has not enabled"):
                            asyncio.run(node._process_generation_impl())
                    else:
                        asyncio.run(node._process_generation_impl())

                self.assertEqual(node.upload_calls, 0)
                self.assertEqual(len(node.transport.posts), 0 if unsupported else 1)
                if not unsupported:
                    wire = node.transport.posts[0]["body"]
                    self.assertEqual(wire["draft_job_id"], base.JOB)
                    self.assertEqual(wire[STOCK_FIELD]["cloud_proofs"], [])
                    body = wire[STOCK_FIELD]["payload"]
                    self.assertEqual(body["content"], [{"type": "draft_task", "draft_task": {"id": STOCK_PROVIDER_DRAFT}}])
                    self.assertEqual((body["output_format"], body["watermark"], body["return_last_frame"]),
                                     (output, True, True))
                    self.assertTrue(node.saved[0][1].endswith(".mov"))

    def test_existing_stock_ark_draft_final_uses_one_bound_wire_per_resolution(self):
        owner = (7, hashlib.sha256(SYNTHETIC_TOKEN.encode()).hexdigest())
        for order in (("1080p", "4k"), ("4k", "1080p")):
            with self.subTest(order=order):
                opener = RouteOpener()
                children = {}
                advertise_stock_ark_final(opener, children)
                bridge = bridge_for(opener)
                build = mock.AsyncMock(side_effect=fake_stock_ark_final_builder)
                with mock_stock_builder(build):
                    for index, resolution in enumerate(order, 1):
                        payload = stock_ark_final_flat(resolution)
                        frozen = deepcopy(payload)
                        opener.job_id = "job-" + str(index) * 32
                        response = bridge.generate_seedance(payload, timeout=5, draft_final_identity=owner)
                        children[resolution] = response["id"]
                        self.assertEqual(payload, frozen)
                        self.assertEqual(len(opener.posts), index)
                        sent = opener.posts[-1]
                        self.assertEqual(sent["idempotency_key"], frozen["client_request_id"])
                        self.assertEqual(sent["prefer"], "")
                        self.assertEqual(sent["body"], asyncio.run(fake_stock_ark_final_builder(
                            frozen, cloud_host=STOCK_CLOUD, provider_draft_id=STOCK_PROVIDER_DRAFT)))
                        self.assertEqual(build.await_args.kwargs,
                                         {"cloud_host": STOCK_CLOUD, "provider_draft_id": STOCK_PROVIDER_DRAFT})
                self.assertEqual(len(set(children.values())), 2)
                self.assertEqual(build.await_count, 2)
                state_prefix = "/api/v1/reviews/tasks/" + base.JOB + "/draft-final?resolution="
                self.assertEqual(opener.state_paths, [state_prefix + "both"] * 2)
                self.assertNotIn(STOCK_DRAFT_PATH, opener.capability_paths)

    def test_stock_required_settings_check_project_and_cloud_before_upload(self):
        for draft in (False, True):
            for reason in ("legacy", "no_scope", "other_project", "managed", "no_cloud"):
                with self.subTest(draft=draft, reason=reason):
                    node = RoutingNode(t.DRAFT_ACTION_PREVIEW if draft else t.DRAFT_ACTION_OFF)
                    node.values.update(
                        _hmb_generation_mode="only", task=t.TASK_REFERENCE_TO_VIDEO,
                        input_mode=t.INPUT_MODE_MULTIMODAL_REFERENCES, duration=-1,
                        execution_expires_after=172800, reference_audio=["original.wav"],
                    )
                    node.selection["schema"] = t.ONLY_PROJECT_SELECTION_SCHEMA
                    profile = deepcopy(STOCK_PROFILE if draft else STOCK_NORMAL_PROFILE)
                    if reason == "other_project":
                        profile["project_id"] = "other"
                    if reason == "managed":
                        profile["route"] = "griptape"
                    if reason in {"legacy", "no_scope"}:
                        profile = None
                    if draft:
                        advertise_stock(node.transport, profile, discovery=None if reason == "legacy" else "project")
                    else:
                        advertise_stock_normal(node.transport, profile, discovery=reason != "legacy")
                    if reason == "no_cloud":
                        node.transport.cloud_preflight = {"provider_submitted": False, "files": None}

                    with self.assertRaises(t._BrokerError):
                        asyncio.run(node._process_generation_impl())

                    self.assertEqual(node.upload_calls, 0)
                    self.assertEqual(node.transport.posts, [])
                    cloud_probes = [call for call in node.transport.calls if call["path"] == "/api/v1/preflight/griptape-cloud"]
                    self.assertEqual(len(cloud_probes), int(reason == "no_cloud"))
                    self.assertEqual(node.transport.capability_paths.count(STOCK_DRAFT_PATH if draft else STOCK_NORMAL_PATH), 1)

    def test_stock_final_uses_optional_frame_without_duplicate_submission(self):
        for available in (False, True):
            with self.subTest(frame_available=available):
                node = RoutingNode(t.DRAFT_ACTION_FINAL)
                advertise_stock_ark_final(node.transport)
                node._hmb_draft_final_status_cache = {}
                target_capabilities = node.transport.transform

                def frame_capability(document, draft, occurrence):
                    document = target_capabilities(document, draft, occurrence)
                    if draft:
                        document["models"][t.SEEDANCE_2_5_MODEL_ID]["return_last_frame"] = available
                    return document

                node.transport.transform = frame_capability
                node.values["_hmb_draft_authored_output"] = {
                    "output_format": "mov", "watermark": False, "return_last_frame": True,
                }
                build = mock.AsyncMock(side_effect=fake_stock_ark_final_builder)
                with mock_stock_builder(build), mock.patch.object(node, "_active_draft_final_context", return_value={}):
                    asyncio.run(node._process_generation_impl())
                self.assertEqual(len(node.transport.posts), 1)
                self.assertEqual(build.await_count, 1)
                frame = node.transport.posts[0]["body"][STOCK_FIELD]["payload"]["return_last_frame"]
                self.assertIs(frame, available)
                self.assertTrue(node.values["_hmb_draft_authored_output"]["return_last_frame"])

    def test_stock_auto_run_reuses_same_project_check_and_blocks_account_change(self):
        for draft, changed_account in ((False, False), (True, False), (True, True)):
            with self.subTest(draft=draft, changed_account=changed_account):
                node = RoutingNode(t.DRAFT_ACTION_PREVIEW if draft else t.DRAFT_ACTION_OFF)
                node.values.update(_hmb_generation_mode="shot", duration=-1, execution_expires_after=172800)
                node._capture_generated_video_origin = mock.Mock(return_value=deepcopy(STOCK_SHOT))
                advertise_stock_normal(node.transport)
                builder = mock.AsyncMock(side_effect=fake_stock_builder)
                if changed_account:
                    prepare = node._prepare_video_references_for_run

                    def change_account(values):
                        node.bridge._load_access_token.return_value = "fixture-different-account"
                        return prepare(values)

                    node._prepare_video_references_for_run = change_account
                with mock_stock_builder(builder):
                    if changed_account:
                        with self.assertRaisesRegex(t._StockDraftPreflightError, "account changed"):
                            asyncio.run(node._process_generation_impl())
                    else:
                        asyncio.run(node._process_generation_impl())

                self.assertEqual(node.transport.capability_paths.count(STOCK_DRAFT_PATH if draft else STOCK_NORMAL_PATH), 1)
                self.assertEqual(len(node.transport.posts), int(not changed_account))
                if not changed_account:
                    body = node.transport.posts[0]["body"][STOCK_FIELD]["payload"]
                    self.assertEqual(body["duration"], -1)
                    self.assertEqual(body.get("draft", False), draft)
                    self.assertEqual(node.transport.posts[0]["prefer"], "")

    def test_stock_ark_final_with_invalid_or_conflicting_receipt_has_no_flat_fallback(self):
        owner = (7, hashlib.sha256(SYNTHETIC_TOKEN.encode()).hexdigest())
        variants = (
            ("required_without_receipt", "missing", "stock_draft_source", None),
            ("receipt_without_required", "missing", "stock_request_required", None),
            ("nonliteral_required", "row", "stock_request_required", 1),
            ("wrong_draft", "handle", "broker_job_id", "job-" + "f" * 32),
            ("bad_provider_id", "handle", "provider_draft_id", "cgt-20261129010101-x"),
            ("wrong_project", "handle", "project_id", "superwings12"),
            ("wrong_expiry", "handle", "expires_at", 1),
            ("missing_route", "missing_handle", "route", None),
            ("foreign_provider", "handle", "route", "griptape"),
            ("managed_route", "handle", "route", "managed"),
            ("unknown_route", "handle", "route", "unknown"),
            ("nonliteral_ark_route", "handle", "route", "ARK"),
            ("extra_receipt_field", "handle", "extra_url", "https://private.invalid/example"),
            ("different_target_handle", "second", "provider_draft_id", "cgt-20261129010101-otherdraft"),
        )
        for label, scope, field, value in variants:
            with self.subTest(case=label):
                def mutate(row):
                    if scope == "missing":
                        row.pop(field)
                    elif scope == "missing_handle":
                        row["stock_draft_source"].pop(field)
                    elif scope == "row":
                        row[field] = value
                    elif scope != "second" or row["resolution"] == "4k":
                        row["stock_draft_source"][field] = value
                    return row

                opener = RouteOpener()
                advertise_stock_ark_final(opener, transform=mutate)
                bridge = bridge_for(opener)
                build = mock.AsyncMock(side_effect=AssertionError("Invalid receipt reached the Stock Ark builder"))
                with (
                    mock_stock_builder(build),
                    self.assertRaises(t._DraftFinalPreflightError),
                ):
                    bridge.generate_seedance(stock_ark_final_flat("1080p"), timeout=5, draft_final_identity=owner)
                build.assert_not_awaited()
                self.assertEqual(opener.posts, [])

    def test_unmarked_existing_ark_draft_final_keeps_legacy_wire(self):
        def ordinary(row):
            row.pop("stock_request_required")
            row.pop("stock_draft_source")
            return row

        owner = (7, hashlib.sha256(SYNTHETIC_TOKEN.encode()).hexdigest())
        opener = RouteOpener()
        advertise_stock_ark_final(opener, transform=ordinary)
        bridge = bridge_for(opener)
        build = mock.AsyncMock(side_effect=AssertionError("Legacy Ark Final reached the Stock builder"))
        payload = stock_ark_final_flat("1080p")
        with mock_stock_builder(build):
            response = bridge.generate_seedance(payload, timeout=5, draft_final_identity=owner)
        build.assert_not_awaited()
        self.assertEqual(response["id"], opener.job_id)
        self.assertEqual(len(opener.posts), 1)
        sent = opener.posts[0]
        self.assertEqual(sent["idempotency_key"], payload["client_request_id"])
        self.assertEqual(sent["body"], payload)
        self.assertEqual(sent["prefer"], "")

    def test_previously_verified_stock_ark_final_blocks_withdrawn_binding(self):
        opener = RouteOpener()
        advertise_stock_ark_final(opener)
        bridge = bridge_for(opener)
        owner = (7, hashlib.sha256(SYNTHETIC_TOKEN.encode()).hexdigest())
        source = {"draft_job_id": base.JOB, "broker_server_url": bridge.server_url, **base.PROJECT}
        snapshot = bridge.get_draft_final_state(source, timeout=5)
        previously_verified = snapshot["finals_by_resolution"]["1080p"]["stock_draft_source"]

        def withdraw(row):
            row.pop("stock_request_required")
            row.pop("stock_draft_source")
            return row

        advertise_stock_ark_final(opener, transform=withdraw)
        with self.assertRaises(t._DraftFinalPreflightError):
            bridge.generate_seedance(
                stock_ark_final_flat("1080p"), timeout=5, draft_final_identity=owner,
                expected_stock_draft_source=previously_verified,
            )
        self.assertEqual(opener.posts, [])

    def test_stock_ark_final_requires_scoped_authenticated_identity(self):
        credential_digest = hashlib.sha256(SYNTHETIC_TOKEN.encode()).hexdigest()
        for identity in (None, (6, credential_digest), (7, "a" * 64)):
            with self.subTest(identity=identity):
                opener = RouteOpener()
                advertise_stock_ark_final(opener)
                bridge = bridge_for(opener)
                build = mock.AsyncMock(side_effect=fake_stock_ark_final_builder)
                with (
                    mock_stock_builder(build),
                    self.assertRaises(t._BrokerError),
                ):
                    bridge.generate_seedance(stock_ark_final_flat("1080p"), timeout=5,
                                             draft_final_identity=identity)
                self.assertEqual(opener.posts, [])

    def test_stock_ark_final_does_not_use_maintenance_admission(self):
        opener = RouteOpener()
        advertise_stock_ark_final(opener)
        bridge = bridge_for(opener)
        queue_profile = opener.transform(seedance_generation_capabilities(draft=True), True, 1)
        queue_document = {"video_models": [{"provider": "volcengine_ark", "model": t.SEEDANCE_2_5_MODEL_ID}]}
        admission = SimpleNamespace(principal_id=7, profile=lambda _name: deepcopy(queue_profile),
                                    _document=json.dumps(queue_document))
        bridge.queue_admission = mock.Mock(return_value=admission)
        bridge._queue_admission_headers = mock.Mock(return_value={})
        build = mock.AsyncMock(side_effect=AssertionError("Maintenance request reached the Stock builder"))
        owner = (7, hashlib.sha256(SYNTHETIC_TOKEN.encode()).hexdigest())
        with (
            mock_stock_builder(build),
            self.assertRaises(t._DraftFinalPreflightError),
        ):
            bridge.generate_seedance(stock_ark_final_flat("1080p"), timeout=5, draft_final_identity=owner)
        self.assertEqual(len(opener.state_paths), 1)
        build.assert_not_awaited()
        self.assertEqual(opener.posts, [])

    def test_stock_ark_final_builder_failure_has_no_flat_fallback(self):
        opener = RouteOpener()
        advertise_stock_ark_final(opener)
        bridge = bridge_for(opener)
        build = mock.AsyncMock(side_effect=ValueError("Stock builder refused the Ark Final"))
        owner = (7, hashlib.sha256(SYNTHETIC_TOKEN.encode()).hexdigest())
        with (
            mock_stock_builder(build),
            self.assertRaises(t._DraftFinalPreflightError),
        ):
            bridge.generate_seedance(stock_ark_final_flat("4k"), timeout=5, draft_final_identity=owner)
        build.assert_awaited_once()
        self.assertEqual(opener.posts, [])

    def test_only_and_shot_direct_final_query_draft_once_no_agent_or_upstream(self):
        async def scenario(bound):
            node = shot.Node(shot=bound)
            opener = RouteOpener()
            node.bridge = bridge_for(opener)
            source = shot.completed_source(node)
            node._store_draft_source(source)
            state_gets_before_click = len(opener.state_paths)
            node.parameter_values.update(prompt="preserve authored prompt {{SIGN}}", duration=29,
                                         output_format="mov", ratio="9:16")
            shot.forbid_upstream_work(node)
            with shot.run_boundaries(node), shot.engine_loop_patch(asyncio.get_running_loop()), \
                 mock.patch.object(t.GriptapeNodes, "FlowManager",
                    return_value=SimpleNamespace(check_for_existing_running_flow=lambda: False)), \
                 mock.patch.object(t.GriptapeNodes, "handle_request",
                    side_effect=AssertionError("Final executed upstream graph"), create=True), \
                 mock.patch.object(t.GriptapeNodes, "ahandle_request",
                    side_effect=AssertionError("Final executed async upstream graph"), create=True):
                first = node._on_finalize_draft_clicked(None, None,
                    action_id="route-final-first", expected_draft_job_id=base.JOB)
                self.assertTrue(first.success, first.details)
                future = node._hmb_draft_finalize_future
                duplicate = node._on_finalize_draft_clicked(None, None,
                    action_id="route-final-duplicate", expected_draft_job_id=base.JOB)
                self.assertTrue(duplicate.success)
                self.assertIs(node._hmb_draft_finalize_future, future)
                await asyncio.wrap_future(future)
                later = node._on_finalize_draft_clicked(None, None,
                    action_id="route-final-later", expected_draft_job_id=base.JOB)
                self.assertFalse(later.success)
            self.assertEqual(len(opener.posts), 1, node._set_status_results.call_args_list)
            self.assertEqual(set(opener.capability_paths), {DRAFT_PATH})
            self.assertGreater(len(opener.state_paths), state_gets_before_click)
            self.assertEqual(set(opener.state_paths), {
                "/api/v1/reviews/tasks/" + base.JOB + "/draft-final?resolution=both"})
            self.assertEqual(opener.posts[0]["body"], {"provider": "volcengine_ark",
                "model": t.SEEDANCE_2_5_MODEL_ID, "draft_job_id": base.JOB,
                "resolution": "1080p", "output_format": "mov", **base.PROJECT,
                "client_request_id": t._seedance_draft_final_request_id(base.JOB)})
            self.assertEqual(node.upload_calls, 0)
            node._manual_agent_prompt_source.assert_not_called()
            node._prepare_video_references_for_run.assert_not_called()
            node._resolve_exact_shot_generation_inputs.assert_not_called()
            self.assertEqual(node.get_parameter_value("prompt"), "preserve authored prompt {{SIGN}}")
            self.assertEqual(len(node.saved), 1)
            self.assertTrue(node.saved[0][1].endswith(".mov"))
            METRICS["direct_final_agent_or_upstream_calls"] += 0
            METRICS["direct_final_one_shot_cases"] += 1
        for bound in (False, True):
            with self.subTest(shot=bound):
                asyncio.run(scenario(bound))

    def test_mp4_only_fallback_is_proven_before_media_and_freezes_request_path_and_save(self):
        for action in (t.DRAFT_ACTION_OFF, t.DRAFT_ACTION_PREVIEW, t.DRAFT_ACTION_FINAL):
            with self.subTest(action=action):
                node = RoutingNode(action)
                node.transport.transform = lambda document, draft, count: route_formats(
                    document, ordinary=["mp4"], draft=["mp4"])
                asyncio.run(node._process_generation_impl())
                self.assertEqual(len(node.transport.posts), 1)
                self.assertEqual(node.transport.posts[0]["body"].get("output_format", "mp4"), "mp4")
                self.assertEqual(node.get_parameter_value("output_format"), "mov")
                self.assertTrue(node.get_parameter_value("output_file").endswith(".mov"))
                self.assertTrue(node.saved[0][1].endswith(".mov"))
                self.assertEqual(node.saved[0][2]["output_format"], "mp4")
                recovery = node._generation_recovery_state()
                self.assertEqual((recovery["output_format"], recovery["output_file"]),
                                 ("mp4", node.saved[0][1]))
                if action != t.DRAFT_ACTION_FINAL:
                    self.assertEqual(len(node.media_snapshots), 1)
                    self.assertEqual(node.media_snapshots[0]["output_format"], "mp4")
                    self.assertTrue(node.media_snapshots[0]["_hmb_output_file"].endswith(".mov"))
                METRICS["preupload_format_fallback_cases"] += 1

    def test_draft_and_ordinary_support_lists_are_independent_on_real_routes(self):
        for ordinary, draft, expected in ((["mp4"], ["mp4", "mov"], "mov"),
                                          (["mp4", "mov"], ["mp4"], "mp4")):
            for action in (t.DRAFT_ACTION_PREVIEW, t.DRAFT_ACTION_FINAL):
                with self.subTest(ordinary=ordinary, draft=draft, action=action):
                    node = RoutingNode(action)
                    node.transport.transform = lambda document, selected, count: route_formats(
                        document, ordinary=ordinary, draft=draft)
                    asyncio.run(node._process_generation_impl())
                    self.assertEqual(len(node.transport.posts), 1)
                    self.assertEqual(set(node.transport.capability_paths), {DRAFT_PATH})
                    self.assertEqual(node.transport.posts[0]["body"].get("output_format", "mp4"), expected)
                    self.assertTrue(node.saved[0][1].endswith(".mov"))

    def test_invalid_missing_null_and_http_failures_stop_before_output_upload_or_post(self):
        def changed_formats(document, draft, count, value, missing=False):
            profile = document["models"][t.SEEDANCE_2_5_MODEL_ID]
            field = "draft_output_formats" if draft else "output_formats"
            if missing:
                profile.pop(field)
            else:
                profile[field] = value
            return document
        cases = [lambda *_: None, lambda *_: {}, lambda *_: 401, lambda *_: 503,
                 lambda *_: TimeoutError("offline timeout"),
                 lambda doc, selected, count: changed_formats(doc, selected, count, None, missing=True)]
        for malformed in (None, [], "mp4", ["mp4", False]):
            cases.append(lambda doc, selected, count, value=malformed:
                         changed_formats(doc, selected, count, value))
        for action in (t.DRAFT_ACTION_OFF, t.DRAFT_ACTION_PREVIEW, t.DRAFT_ACTION_FINAL):
            for index, transform in enumerate(cases):
                with self.subTest(action=action, fixture=index):
                    node = RoutingNode(action)
                    node.transport.transform = transform
                    with self.assertRaises(t._BrokerError):
                        asyncio.run(node._process_generation_impl())
                    self.assertEqual(node.transport.posts, [])
                    self.assertEqual(node.upload_calls, 0)
                    self.assertEqual(node.saved, [])
                    node.build.assert_not_called()
                    self.assertEqual(node.get_parameter_value("output_format"), "mov")
                    if index == 2:
                        node.bridge._clear_access_token.assert_called_once_with()
                    METRICS["invalid_capability_no_submit_cases"] += 1

    def test_late_capability_loss_never_rewrites_frozen_body_or_submits(self):
        for action, early_formats in ((t.DRAFT_ACTION_OFF, ["mp4", "mov"]),
                                      (t.DRAFT_ACTION_PREVIEW, ["mp4", "mov"]),
                                      (t.DRAFT_ACTION_PREVIEW, ["mp4"])):
            with self.subTest(action=action, early_formats=early_formats):
                node = RoutingNode(action)
                def transform(document, draft, count):
                    document = route_formats(document, ordinary=early_formats, draft=early_formats)
                    if node.upload_calls:
                        profile = document["models"][t.SEEDANCE_2_5_MODEL_ID]
                        if draft:
                            profile.pop("draft_output_formats")
                        else:
                            profile["output_formats"] = ["mp4"]
                    return document
                node.transport.transform = transform
                expected = "mp4" if early_formats == ["mp4"] else "mov"
                with self.assertRaises(t._BrokerProtocolError):
                    asyncio.run(node._process_generation_impl())
                self.assertEqual(node.transport.posts, [])
                self.assertEqual(node.upload_calls, 1)
                self.assertEqual(node.saved, [])
                self.assertEqual(node.media_snapshots[0]["output_format"], expected)
                self.assertEqual(node._generation_recovery_state()["output_format"], expected)
                self.assertFalse(node._generation_recovery_state()["task_id"])
                self.assertFalse(node._generation_recovery_blocks_new_submission())
                self.assertEqual(node.get_parameter_value("output_format"), "mov")
                METRICS["late_loss_no_submit_cases"] += 1

    def test_legacy_mp4_contract_does_not_imply_mov_unsupported(self):
        for requested, succeeds in (("mp4", True), ("mov", False)):
            with self.subTest(requested=requested):
                node = RoutingNode(t.DRAFT_ACTION_PREVIEW, output_format=requested)
                def legacy(document, draft, count):
                    if draft:
                        document["models"][t.SEEDANCE_2_5_MODEL_ID].pop("draft_output_formats")
                    return document
                # An authenticated accepted Draft contract lacking only its
                # format list permits old MP4 callers but cannot prove a MOV
                # limitation or authorize MOV-to-MP4 fallback.
                node.transport.transform = legacy
                if succeeds:
                    asyncio.run(node._process_generation_impl())
                    self.assertEqual(len(node.transport.posts), 1)
                    self.assertEqual(node.saved[0][2]["output_format"], "mp4")
                else:
                    with self.assertRaises(t._BrokerProtocolError):
                        asyncio.run(node._process_generation_impl())
                    self.assertEqual(node.transport.posts, [])
                    node.build.assert_not_called()

    def test_frozen_mp4_and_mov_resume_uses_no_capability_or_generation_post(self):
        for action in (t.DRAFT_ACTION_PREVIEW, t.DRAFT_ACTION_FINAL):
            for frozen_format in ("mp4", "mov"):
                with self.subTest(action=action, frozen_format=frozen_format):
                    node = RoutingNode()
                    original = base.params(action)
                    saved_path = str(Path(node.base.name, "original-stage." + frozen_format))
                    frozen_frame = frozen_format == "mp4"
                    original.update(resolution="480p" if action == t.DRAFT_ACTION_PREVIEW else "1080p",
                        output_format=frozen_format, return_last_frame=frozen_frame, _hmb_output_file=saved_path,
                        _hmb_broker_server_url=base.ORIGIN, _hmb_draft_project=deepcopy(base.PROJECT))
                    node._set_generation_recovery_checkpoint(stage="pre_submit", task_id="hmb-previous",
                        task_identity="client_request", status="submitting", params=original)
                    node._set_generation_recovery_checkpoint(stage="accepted", task_id=base.JOB,
                        task_identity="broker_task", status="pending", params=original)
                    node.values.update(resume_generation_id=base.JOB, draft_action=t.DRAFT_ACTION_OFF,
                                       output_format="mov" if frozen_format == "mp4" else "mp4")
                    node.parameter_values["resume_generation_id"] = base.JOB
                    node.transport.transform = lambda *_: AssertionError("Resume checked capabilities")
                    asyncio.run(node._process_generation_impl())
                    self.assertEqual(node.transport.posts, [])
                    self.assertEqual(node.transport.capability_paths, [])
                    self.assertEqual(len(node.transport.calls), 1)
                    self.assertEqual(node.transport.calls[0]["path"], "/api/v1/jobs/" + base.JOB + "/refresh")
                    self.assertEqual((node.saved[0][1], node.saved[0][2]["output_format"]),
                                     (saved_path, frozen_format))
                    self.assertIs(node.saved[0][2]["return_last_frame"], frozen_frame)
                    METRICS["frozen_resume_no_generation_post_cases"] += 1

    def test_missing_authentication_cannot_reach_opener_or_submit(self):
        node = RoutingNode(t.DRAFT_ACTION_PREVIEW)
        node.bridge._load_access_token.side_effect = t._BrokerAuthenticationError("offline missing login")
        with self.assertRaises(t._BrokerAuthenticationError):
            asyncio.run(node._process_generation_impl())
        self.assertEqual(node.transport.calls, [])
        self.assertEqual(node.saved, [])
        node.build.assert_not_called()

    def test_failed_pending_or_changed_agent_still_blocks_generation_post(self):
        for snapshot in ({"status": "created", "code": "AGENT_CREATED"},
                         {"status": "running"}, {"status": "failed"},
                         {"status": "succeeded", "output_sha256": "a" * 64}):
            with self.subTest(snapshot=snapshot):
                node = RoutingNode(t.DRAFT_ACTION_PREVIEW)
                node._manual_agent_prompt_source = mock.Mock(return_value=SimpleNamespace(
                    _hmb_execution_result_snapshot=lambda: deepcopy(snapshot)))
                node._assert_agent_result_available = t.HMBSeedanceGeneration._assert_agent_result_available.__get__(node)
                with self.assertRaises(t._AgentResultUnavailable):
                    asyncio.run(node._process_generation_impl())
                self.assertEqual(node.transport.posts, [])
                self.assertEqual(node.saved, [])
                METRICS["failed_agent_no_generation_post_cases"] += 1


if __name__ == "__main__":
    t._broker_transport.AI_BROKER_SUBMISSION_MIN_INTERVAL_SECONDS = 0.0
    runner = unittest.main(exit=False)
    print(json.dumps({"suite": "seedance-capability-routing", "tests_run": runner.result.testsRun,
        "failures": len(runner.result.failures), "errors": len(runner.result.errors),
        "fixture_ast_sha256": SERVER_FIXTURE_AST_SHA256, "metrics": dict(sorted(METRICS.items()))}, sort_keys=True))
    raise SystemExit(0 if runner.result.wasSuccessful() else 1)
