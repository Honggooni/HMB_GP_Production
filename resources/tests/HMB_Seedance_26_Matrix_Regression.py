"""Offline Generator -> authenticated Broker JSON matrix using synthetic references.

Run under tools/run_hmb_task.py. --export writes seedance-2-6-matrix.json in
HMB_RUN_TEMP for a consumer inside that run. --stdout emits the same UTF-8 JSON.
Use --stock for the explicitly advertised project Stock route. No credentials,
real media, provider calls or result publication are needed.
"""
from __future__ import annotations

import argparse
import asyncio
from contextlib import ExitStack
from copy import deepcopy
import json
import os
from pathlib import Path
import socket
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import NAMESPACE_URL, uuid5

import HMB_Seedance_Capability_Routing_Regression as fixture

hmb = fixture.t
ARK = "doubao-seedance-2-6-261215"
STOCK = "dreamina-seedance-2-6-261215"
OLD = "doubao-seedance-2-5-260628"
PROJECT = {"project_id": "superwings12", "project_name": "슈퍼윙즈12"}
SHOT = {**fixture.STOCK_SHOT, "name": "e201s001c001__"}
SCOPED_PATH = fixture.CAP_PATH + "?project_id=" + PROJECT["project_id"]
RESOLUTIONS = ("720p", "1080p", "4k")
PROFILE = {
    "tasks": ["text_to_video", "first_last_frame", "reference_to_video", "video_editing", "video_extension"],
    "output_formats": ["mp4", "mov"], "return_last_frame": True,
    "resolutions": list(RESOLUTIONS), "draft_generation": False,
}
# Ordered roles are independent expectations for both the flat and Stock builders.
MEDIA = {
    "first_frame": ("first_frame", "image", fixture.stock_reference("first.png", "1")),
    "last_frame": ("last_frame", "image", fixture.stock_reference("last.png", "2")),
    "reference_image": ("image_urls", "image", fixture.stock_reference("image.png", "3")),
    "reference_video": ("video_urls", "video", fixture.stock_reference("source.mp4", "4")),
    "reference_audio": ("audio_urls", "audio", fixture.stock_reference("audio.wav", "5")),
}
SCENARIOS = {
    "text": ("Text Only", ()),
    "first": ("First/Last Frame", ("first_frame",)),
    "first-last": ("First/Last Frame", ("first_frame", "last_frame")),
    "image": ("Reference to Video", ("reference_image",)),
    "video": ("Reference to Video", ("reference_video",)),
    "audio": ("Reference to Video", ("reference_audio",)),
    "mixed": ("Reference to Video", ("reference_image", "reference_video", "reference_audio")),
    "edit": ("Video Editing", ("reference_video",)),
    "extend-before": ("Video Extension", ("reference_video",)),
    "extend-after": ("Video Extension", ("reference_video",)),
}
PROMPTS = {
    "edit": "Edit the source video to change the sky color.",
    "extend-before": "Extend the video before its first frame.",
    "extend-after": "Extend the video after its last frame.",
}


def settings(mode, scenario, resolution):
    task, roles = SCENARIOS[scenario]
    schema = hmb.ONLY_PROJECT_SELECTION_SCHEMA if mode == "only" else hmb.PROJECT_SELECTION_SCHEMA
    refs = {role: MEDIA[role][2] for role in roles}
    return dict(
        PROJECT, model_id=ARK, task=task, input_mode=hmb.TASK_INPUT_MODES[task],
        _hmb_generation_mode=mode, _hmb_generation_origin=deepcopy(SHOT) if mode == "shot" else {},
        _hmb_production_shot_code=SHOT["name"],
        _hmb_imageasset_project_selection={"schema": schema, "project": dict(PROJECT)},
        prompt=PROMPTS.get(scenario, "테스트 {{SIGN}} A red ball rolls slowly."),
        first_frame=refs.get("first_frame"), last_frame=refs.get("last_frame"),
        reference_images=[refs["reference_image"]] if "reference_image" in refs else [],
        video_references=[refs["reference_video"]] if "reference_video" in refs else [], video_reference_slots=[],
        reference_audio=[refs["reference_audio"]] if "reference_audio" in refs else [],
        duration=-1 if scenario == "edit" else 5, ratio="adaptive", resolution=resolution,
        # Keep legacy MP4 selections in the inputs to exercise conversion on new submissions.
        output_format="mov" if resolution == "1080p" else "mp4", return_last_frame=resolution == "4k",
        generate_audio=True, watermark=False, draft_action=hmb.DRAFT_ACTION_OFF,
        execution_expires_after=172800, priority=0, poll_interval_seconds=5, generation_timeout_seconds=600,
    )


def broker(stock, *, profile=PROFILE, standalone=False, stock_overrides=None):
    """The real bridge sees 2.5 Stock support even when 2.6 is flat or absent."""
    opener = fixture.RouteOpener()
    stock_info = dict(fixture.STOCK_NORMAL_PROFILE, project_id=PROJECT["project_id"])
    fixture.advertise_stock_normal(opener, stock_info)
    previous = opener.transform
    previous_scoped = opener.scoped_normal_transform

    def advertise(document, draft, occurrence):
        document = previous(document, draft, occurrence)
        document["models"][OLD]["resolutions"] = ["480p", *RESOLUTIONS]
        if profile is not None:
            document["models"][ARK] = deepcopy(profile)
            if stock:
                document["models"][ARK]["stock_request_scope"] = "project"
        if standalone:
            document["models"].pop(OLD)
        return document

    def scoped(document):
        document = previous_scoped(document)
        if profile is not None:
            document["models"][ARK] = deepcopy(profile)
            if stock:
                document["models"][ARK]["stock_request"] = {**stock_info, "draft_preview": False,
                                                             **(stock_overrides or {})}
        if standalone:
            document["models"].pop(OLD)
        return document

    opener.transform = advertise
    opener.scoped_normal_transform = scoped
    return fixture.bridge_for(opener), opener


def captured_body(flat, stock, *, standalone=False, stock_overrides=None):
    bridge, opener = broker(stock, standalone=standalone, stock_overrides=stock_overrides)
    original = deepcopy(flat)
    bridge.generate_seedance(flat, timeout=5)
    assert flat == original
    assert len(opener.posts) == 1 and opener.posts[0]["idempotency_key"] == flat["client_request_id"]
    assert fixture.CAP_PATH in opener.capability_paths and fixture.DRAFT_PATH not in opener.capability_paths
    assert (SCOPED_PATH in opener.capability_paths) == stock, opener.capability_paths
    body = opener.posts[0]["body"]
    assert (fixture.STOCK_FIELD in body) == (stock and stock_overrides is None)
    return body


def verify_body(body, params, scenario, request_id):
    task, roles = SCENARIOS[scenario]
    mode = params["_hmb_generation_mode"]
    assert body["client_request_id"] == request_id and body["hmb_generation_mode"] == mode
    assert body["project_selection_schema"] == params["_hmb_imageasset_project_selection"]["schema"]
    assert all(body[key] == value for key, value in PROJECT.items())
    assert not {"draft", "draft_job_id", "my_box_selection", "my_box_title", "task"} & body.keys()
    if mode == "shot":
        assert body["hmb_shot"] == SHOT
    else:
        assert body["hmb_shot"] == {"kind": "only", "name": SHOT["name"]}
    if fixture.STOCK_FIELD in body:
        stock = body[fixture.STOCK_FIELD]
        payload = stock["payload"]
        assert payload["model"] == STOCK and "draft" not in payload
        assert payload["duration"] == params["duration"] and payload["ratio"] == params["ratio"]
        expected = [{"type": "text", "text": params["prompt"]}]
        proofs = []
        for role in roles:
            _, kind, ref = MEDIA[role]
            url, proof = ref.split("#hmb-v1=")
            digest, size = proof.split(":")
            proofs.append({"content_index": len(expected), "sha256": digest, "bytes": int(size)})
            expected.append({"type": kind + "_url", kind + "_url": {"url": url}, "role": role})
        assert payload["content"] == expected and stock["cloud_proofs"] == proofs
    else:
        payload = body
        assert body["provider"] == "volcengine_ark" and body["model"] == ARK
        assert body["hmb_generation_task"] == task and body["input_mode"] == params["input_mode"]
        assert body["prompt"] == params["prompt"] and body["quality"] == params["resolution"]
        assert body["duration_seconds"] == params["duration"] and body["aspect_ratio"] == params["ratio"]
        for role, (field, _, ref) in MEDIA.items():
            if role in roles:
                assert body[field] == [ref]
            else:
                assert field not in body
    assert payload["output_format"] == "mov", (mode, task, params["resolution"], payload.get("output_format"))
    for key in ("resolution", "generate_audio", "watermark", "return_last_frame"):
        assert type(payload[key]) is type(params[key]) and payload[key] == params[key], (key, payload.get(key))
    expected_type = {"Reference to Video": "reference", "Video Editing": "edit", "Video Extension": "extend"}
    assert payload.get("omni_reference_task_type") == expected_type.get(task)


def matrix(stock):
    cases = []
    for mode in ("only", "shot"):
        for scenario in SCENARIOS:
            for resolution in RESOLUTIONS:
                case_id = f"{mode}-{scenario}-{resolution}"
                request_id = "hmb-" + uuid5(NAMESPACE_URL, f"fixture/seedance-26/{stock}/{case_id}").hex
                params = settings(mode, scenario, resolution)
                original = deepcopy(params)
                if mode == "shot":
                    # A bound Shot supplies ordered images. Text and frames must
                    # not leak earlier reference slots or analysis bindings.
                    if scenario in ("text", "first", "first-last"):
                        frames = [params[key] for key in ("first_frame", "last_frame") if params[key]]
                        params.update(first_frame=None, last_frame=None,
                                      reference_images=frames or [MEDIA["reference_image"][2]],
                                      video_references=[MEDIA["reference_video"][2]],
                                      reference_audio=[MEDIA["reference_audio"][2]],
                                      _hmb_analysis_media_bindings=[{"shot_reference": "@image1"}])
                    assert hmb._bound_shot_duration(ARK, params["task"], 5) == params["duration"]
                    hmb._project_shot_task_inputs(params)
                    assert params == original
                flat = hmb.prepare_seedance_request(params)
                assert params == original and flat["model"] == ARK
                body = captured_body(dict(flat, client_request_id=request_id), stock)
                verify_body(body, params, scenario, request_id)
                cases.append(dict(id=case_id, mode=mode, scenario=scenario, resolution=resolution, body=body))
    assert len({row["body"]["client_request_id"] for row in cases}) == 60
    return {"schema": "hmb-seedance-2-6-matrix-v1", "cases": cases}


def rejects(error, function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except error:
        return
    raise AssertionError(f"{function.__name__} accepted unsupported input")


def check_native_attribution_and_discovery():
    """Exercise omissions and capability changes separately from the exported cases."""
    for mode in ("only", "shot"):
        params = dict(settings(mode, "text", "720p"), duration=-1)
        request_id = "hmb-" + "d" * 32
        flat = dict(hmb.prepare_seedance_request(params), client_request_id=request_id)
        for stock in (False, True):
            bridge, opener = broker(stock)
            with patch.object(bridge, "queue_admission", return_value=object()):
                try:
                    bridge.generate_seedance(flat, timeout=5)
                except hmb._BrokerError as exc:
                    assert "점검 종료" in str(exc) and exc._hmb_seedance_preflight_failed is True
                else:
                    raise AssertionError("Maintenance admission cannot verify the live model")
            assert not opener.posts
            bridge, opener = broker(stock)
            previous = opener.transform
            def change_account(*args):
                result = previous(*args)
                bridge._load_access_token.return_value = "other-synthetic-account"
                return result
            opener.transform = change_account
            rejects(hmb._BrokerError, bridge.generate_seedance, flat, timeout=5)
            assert not opener.posts
        for stock in (False, True):
            body = captured_body(flat, stock, standalone=True)
            verify_body(body, params, "text", request_id)
        for override in ({"normal_generation": False}, {"draft_preview": True}, {"project_id": "katuri8"}):
            body = captured_body(flat, True, stock_overrides=override)
            verify_body(body, params, "text", request_id)
        bridge, opener = broker(False)
        rejects(hmb._BrokerError, bridge.generate_seedance, dict(flat, episode="e202"), timeout=5)
        assert not opener.posts
        for field in ("hmb_generation_mode", "hmb_generation_task", "hmb_shot", "project_selection_schema"):
            bridge, opener = broker(False)
            incomplete = dict(flat)
            incomplete.pop(field)
            try:
                bridge.generate_seedance(incomplete, timeout=5)
            except hmb._BrokerError:
                assert not opener.posts
            else:
                raise AssertionError(f"{mode} accepted a native 2.6 request without {field}")
    conflict = dict(settings("shot", "text", "720p"), _hmb_production_shot_code="e202s001c001__")
    rejects(ValueError, hmb.prepare_seedance_request, conflict)


def check_limits_and_compatibility():
    assert hmb.MODEL_ID_ALIASES["Seedance 2.6"] == ARK
    assert hmb.MODEL_DEFAULT_RESOLUTIONS[ARK] == "720p" and tuple(hmb.MODEL_RESOLUTIONS[ARK]) == RESOLUTIONS
    assert not any("flash" in alias.lower() for alias in hmb.MODEL_ID_ALIASES)
    assert hmb.MODEL_DEFAULT_RESOLUTIONS[OLD] == "480p"
    assert hmb.MODEL_DEFAULT_RESOLUTIONS[hmb.KLING_4_MODEL_ID] == "1080p"
    controls = {"resolution": "480p", "draft_action": hmb.DRAFT_ACTION_PREVIEW}
    node = SimpleNamespace(get_parameter_value=controls.get, set_parameter_value=controls.__setitem__,
                           get_parameter_by_name=lambda name: None, _has_incoming_parameter_connection=lambda name: False)
    hmb.HMBSeedanceGeneration._reset_model_generation_settings(node, ARK)
    assert controls == {"resolution": "720p", "draft_action": hmb.DRAFT_ACTION_OFF}
    hmb.HMBSeedanceGeneration._reset_model_generation_settings(node, OLD)
    assert controls == {"resolution": "480p", "draft_action": hmb.DRAFT_ACTION_PREVIEW}
    too_many = settings("shot", "first-last", "720p")
    too_many["reference_images"] = [MEDIA["reference_image"][2]] * 3
    rejects(ValueError, hmb._project_shot_task_inputs, too_many)
    for mode in ("only", "shot"):
        params = settings(mode, "text", "720p")
        draft = dict(params, _hmb_draft_only=mode == "only", _hmb_draft_supported=mode == "shot",
                     draft_action=hmb.DRAFT_ACTION_PREVIEW, resolution="480p")
        final = dict(draft, draft_action=hmb.DRAFT_ACTION_FINAL, draft_job_id=fixture.base.JOB, resolution="1080p")
        for blocked in (dict(params, resolution="480p"), draft, final, dict(draft, resolution="720p"),
                        dict(params, model_id="doubao-seedance-2-6-flash-261215"),
                        dict(settings(mode, "edit", "720p"), duration=5),
                        dict(settings(mode, "extend-after", "720p"), ratio="16:9"),
                        dict(settings(mode, "first-last", "720p"), first_frame=None)):
            rejects(ValueError, hmb.prepare_seedance_request, blocked)
        flat = hmb.prepare_seedance_request(params)
        flat["client_request_id"] = "hmb-" + "a" * 32
        for stock in (False, True):
            bridge, opener = broker(stock, profile=dict(PROFILE, output_formats=["mp4"]))
            rejects(hmb._BrokerError, bridge.generate_seedance, flat, timeout=5)
            assert fixture.CAP_PATH in opener.capability_paths and not opener.posts
        for profile in (None, dict(PROFILE, resolutions=["1080p", "4k"]),
                        dict(PROFILE, tasks=["video_editing"])):
            bridge, opener = broker(False, profile=profile)
            rejects(hmb._BrokerError, bridge.generate_seedance, flat, timeout=5)
            assert not opener.posts
        bridge, opener = broker(False)
        for changes in (dict(resolution="480p", quality="480p"), dict(draft=True),
                        dict(draft_job_id=fixture.base.JOB), dict(model="doubao-seedance-2-6-flash-261215")):
            rejects(hmb._BrokerError, bridge.generate_seedance, dict(flat, **changes), timeout=5)
            assert not opener.posts
        # 2.5 keeps its independently advertised Stock scope, Draft and Final.
        old = hmb.prepare_seedance_request(dict(params, model_id=OLD))
        wire = captured_body(dict(old, client_request_id="hmb-" + "b" * 32), True)
        assert wire[fixture.STOCK_FIELD]["payload"]["model"] == "dreamina-seedance-2-5-260628"
        assert wire[fixture.STOCK_FIELD]["payload"]["output_format"] == "mp4"
        assert wire["project_selection_schema"] == flat["project_selection_schema"]
        assert all(wire[key] == flat[key] for key in PROJECT)
        old = hmb.prepare_seedance_request(dict(draft, model_id=OLD))
        assert old["model"] == OLD and old["draft"] is True and old["resolution"] == "480p"
        if mode == "shot":
            old_final = hmb.prepare_seedance_request(dict(final, model_id=OLD))
            assert old_final["model"] == OLD and old_final["draft_job_id"] == fixture.base.JOB
        kling = hmb.prepare_kling_request(dict(params, model_id=hmb.KLING_4_MODEL_ID, ratio="16:9"),
                                          private_destination=False)
        assert kling["model_name"] == hmb.KLING_4_MODEL_ID and kling["prompt"] == params["prompt"]


def check_720p_returned_frame():
    assert hmb._seedance_supports_last_frame(ARK, "720p")
    assert not hmb._seedance_supports_last_frame(OLD, "720p")
    values = settings("only", "text", "720p")
    assert not values["return_last_frame"]
    values.update(return_last_frame=True, _hmb_broker_server_url=fixture.base.ORIGIN)
    for stock in (False, True):
        body = captured_body(dict(hmb.prepare_seedance_request(values), client_request_id="hmb-" + "f"*32), stock)
        assert (body[fixture.STOCK_FIELD]["payload"] if stock else body)["return_last_frame"] is True

    for model_id in (ARK, "Seedance 2.6", STOCK):
        check_legacy_mp4_delivery(deepcopy(values), model_id)


def check_legacy_mp4_delivery(values, model_id):
    """A completed MP4 keeps its download contract but must publish as MOV for every 2.6 alias."""
    assert values["output_format"] == "mp4"
    node = fixture.base.Node(values)
    job = fixture.base.JOB
    for stage, task, identity, status in (("pre_submit", "hmb-client", "client_request", "submitting"),
                                           ("remote_succeeded", job, "broker_task", "succeeded")):
        node._set_generation_recovery_checkpoint(stage=stage, task_id=task, task_identity=identity,
                                                  status=status, params=values)
    with ExitStack() as stack:
        stack.enter_context(patch.object(node, "_extract_video_url", return_value="https://example.invalid/result.mp4"))
        stack.enter_context(patch.object(node, "_download_broker_video", new=AsyncMock(return_value=b"video")))
        saved = SimpleNamespace(location="result.mov", name="result.mov")
        publish = stack.enter_context(patch.object(node, "_atomic_publish_completed_video", new=AsyncMock(return_value=saved)))
        for name in ("_publish_generation_preview", "_record_completed_video_source", "_schedule_review_sync", "_set_status_results"):
            stack.enter_context(patch.object(node, name, create=True))
        stack.enter_context(patch.object(hmb._review, "update_case"))
        extract = stack.enter_context(patch.object(node, "_extract_completed_video_last_frame"))
        gallery = stack.enter_context(patch.object(node, "_record_local_gallery_video"))
        asyncio.run(hmb.HMBSeedanceGeneration._save_completed_task(
            node, {}, job, node.destination, model_id=model_id, output_format="mp4", return_last_frame=True))
        publish.assert_awaited_once()
        assert publish.await_args.args[2] == "mp4" and publish.await_args.kwargs.get("normalize_delivery") is True, model_id
        extract.assert_not_called()
        assert gallery.call_args.args[:2] == ("Seedance 2.6", job)
        assert node.parameter_output_values["VIDEO_OUT"] and node.parameter_output_values["last_frame_url"] is None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true", help="Write to the current HMB_RUN_TEMP only.")
    parser.add_argument("--stdout", action="store_true", help="Emit the complete fixture JSON as UTF-8.")
    parser.add_argument("--stock", action="store_true", help="Export the Stock matrix instead of flat JSON.")
    args = parser.parse_args()
    if not os.environ.get("HMB_RUN_TEMP"):
        parser.error("Run under python -B tools/run_hmb_task.py")
    with ExitStack() as stack:
        # Windows asyncio uses a local socketpair for its event loop.
        stack.enter_context(patch.dict(os.environ, {"LOCALAPPDATA": os.environ["HMB_RUN_TEMP"]}))
        for owner, name in ((socket, "create_connection"), (socket, "getaddrinfo"),
                            (hmb.urllib.request.OpenerDirector, "open"), (hmb._broker_transport, "_broker_load_token")):
            stack.enter_context(patch.object(owner, name, side_effect=AssertionError("Offline fixture boundary")))
        stack.enter_context(patch.object(hmb._broker_transport, "_broker_log_transport_error"))
        stack.enter_context(patch.object(hmb._broker_transport, "_broker_wait_for_http_submission", return_value=True))
        stack.enter_context(patch.object(hmb._BROKER_NATIVE_SUBMISSION_CONTEXT, "native_draft_preview", True, create=True))
        stack.enter_context(patch.object(fixture, "STOCK_NORMAL_PATH", SCOPED_PATH))
        check_limits_and_compatibility()
        check_720p_returned_frame()
        check_native_attribution_and_discovery()
        flat = matrix(False)
        stock = matrix(True)
    result = stock if args.stock else flat
    data = json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    if args.export:
        target = Path(os.environ["HMB_RUN_TEMP"]).resolve(strict=True) / "seedance-2-6-matrix.json"
        with target.open("xb") as output:
            output.write(data)
    if args.stdout:
        sys.stdout.buffer.write(data + b"\n")
    else:
        print("PASS Seedance 2.6 offline: Only/Shot x 10 scenarios x 3 resolutions, "
              "60 flat + 60 Stock MOV, MP4-only rejection, legacy MP4 delivery, 2.5 Draft/Final and Kling.")


if __name__ == "__main__":
    main()
