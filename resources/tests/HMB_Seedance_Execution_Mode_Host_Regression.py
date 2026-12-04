"""Actual isolated SDK: explicit mode persistence, UUID ownership and pre-run isolation.

This manual regression never processes a model, submits a render, opens a user
workflow or connects to the running desktop engine. Saved files contain only
synthetic values and are reopened by a second, cold SDK process.
"""
from __future__ import annotations

import argparse
import asyncio
from contextlib import ExitStack
from copy import deepcopy
import hashlib
import importlib
import json
import logging
import os
from pathlib import Path
import socket
import subprocess
import sys
from unittest import mock
from uuid import uuid4

ROOT = Path(os.environ.get("HMB_MODE_TEST_LIBRARY_ROOT", Path(__file__).resolve().parents[2])).resolve()
STANDARD = Path(os.environ.get("HMB_GRIPTAPE_STANDARD_LIBRARY_PATH",
    Path.home() / "Documents/GriptapeNodes/libraries/griptape-nodes-library-standard"))
CHANNEL = "11111111-1111-4111-8111-111111111111"
PUBLISHER = "22222222-2222-4222-8222-222222222222"
SHOTS = [dict(shot_uuid=f"33333333-3333-4333-8333-{n:012d}", number=n,
              name=f"Mode authored asset {n}", revision=1)
         for n in range(1, 6)]
PRODUCTS = ("HMBSeedanceGeneration.py", "_hmb_shot_basket.py", "_hmb_shot_routing.py", "widgets/HMBSeedanceGenerationWidget.js")
ATTEMPTS = []
RESULTS = []
REQUESTS = 0
_LIVE_SERVICE_PORTS = frozenset({8124, 8125, 8443, 14823})


def deny(*args, **kwargs):
    ATTEMPTS.append("forbidden_model_or_provider_or_live_transport")
    raise AssertionError("Mode SDK fixture must not execute models, renders or live transports")


def record(name, **details):
    RESULTS.append(dict(name=name, passed=True, **details))


def send(engine, request):
    global REQUESTS
    REQUESTS += 1
    request.broadcast_result = False
    result = engine.handle_request(request)
    assert result.succeeded(), str(result.result_details)
    return result


async def asend(engine, request):
    global REQUESTS
    REQUESTS += 1
    request.broadcast_result = False
    result = await engine.ahandle_request(request)
    assert result.succeeded(), str(result.result_details)
    return result


def catalog(t, *, channel=CHANNEL, shots=None, generation=1):
    document = dict(channel_uuid=channel, generation=generation, shots=deepcopy(SHOTS if shots is None else shots))
    return dict(schema="hmb-shot-routing-catalog", version=1, publisher_instance_uuid=PUBLISHER,
                **document, metadata_sha256=t.HMBSeedanceGeneration._canonical_sha256(document))


def intent(t, mode="only", shot=None, revision=1):
    value = dict(schema=t.SEEDANCE_EXECUTION_MODE_SCHEMA, version=1, mode=mode, revision=revision)
    if mode == "shot":
        value.update(channel_uuid=CHANNEL, shot_uuid=shot["shot_uuid"],
                     shot_number=shot["number"], shot_name=shot["name"])
    return value


def authored(t, node):
    names = ("model_id", "task", "prompt", "resolution", "duration", "output_format", "output_file",
             "generate_audio", "draft_action", "resume_generation_id", "draft_job_id", "only_project")
    return dict(values={key: deepcopy(node.get_parameter_value(key)) for key in names},
                reference_images=deepcopy(node._get_list_input("reference_images")),
                video_references=deepcopy(node._get_list_input(t.VIDEO_REFERENCES_PARAMETER)),
                reference_audio=deepcopy(node._get_list_input("reference_audio")))


def configure(t, node, number):
    values = dict(model_id=t.MODEL_NAME_SEEDANCE_2_5, task=t.TASK_REFERENCE_TO_VIDEO,
                  prompt=f"Literal mode {number} {{RGB(12, 34, 56)}} OFF 0 한국어",
                  resolution="480p", duration=4, output_format="mov", generate_audio=False,
                  output_file=f"mode-{number}-original.mov", only_project="까투리8")
    for key, value in values.items():
        node.set_parameter_value(key, value, initial_setup=True)
    for field, extension in (("reference_images", "png"), (t.VIDEO_REFERENCES_PARAMETER, "mp4"), ("reference_audio", "wav")):
        child = node.get_parameter_by_name(field).add_child_parameter()
        node.set_parameter_value(child.name, f"https://media.invalid/mode-{number}.{extension}", initial_setup=True)
    # A synthetic saved Task is not resumed or submitted by this fixture.
    node.set_parameter_value("resume_generation_id", "job-" + str(number) * 32, initial_setup=True)


def select(engine, t, node, shot="", *, channel=CHANNEL):
    from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
    fields = node._hmb_seedance_mode_widget_fields()
    value = t._seedance_widget_value(dict(channel_uuid=channel if shot else "", shot_uuid=shot),
                                      node._hmb_shot_catalog_snapshot)
    value.update(fields)
    value["selection_request"] = dict(schema=t.SEEDANCE_MODE_SELECTION_SCHEMA, version=1,
        mode="shot" if shot else "only", expected_revision=fields["execution_mode_revision"],
        expected_instance=fields["execution_mode_instance"])
    with mock.patch.object(node, "publish_update_to_parameter", wraps=node.publish_update_to_parameter) as published:
        send(engine, SetParameterValueRequest(node_name=node.name, parameter_name=t.SEEDANCE_SHOT_WIDGET_PARAMETER,
                                            value=value, initial_setup=False))
    snapshots = [deepcopy(call.args[1]) for call in published.call_args_list
                 if call.args and call.args[0] == t.SEEDANCE_SHOT_WIDGET_PARAMETER]
    final = deepcopy(node.get_parameter_value(t.SEEDANCE_SHOT_WIDGET_PARAMETER))
    assert snapshots and snapshots[-1] == final, (node.name, "Missing or stale final selection acknowledgement", snapshots, final)
    assert final["draft"] == node._draft_ui_state(), (node.name, "Draft controls lost during normalization")
    assert final["execution_mode"] == ("shot" if shot else "only"), final
    assert node.get_parameter_by_name("only_project").hide is bool(shot)
    assert node.get_parameter_by_name(t.SEEDANCE_ONLY_SHOT_PARAMETER).hide is bool(shot)
    record("one_selection_publishes_complete_final_state", node=node.name,
           mode=final["execution_mode"], publications=len(snapshots), controls_visible_immediately=True)
    return value


def production_code_request(t, node, code):
    widget = node.get_parameter_value(t.SEEDANCE_SHOT_WIDGET_PARAMETER)
    identity = node._shot_identity()
    return dict(code=code, expected_instance=widget["execution_mode_instance"],
                expected_revision=widget["execution_mode_state_revision"],
                channel_uuid=identity["channel_uuid"], shot_uuid=identity["shot_uuid"])


def set_production_code(engine, t, node, request):
    from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest

    send(engine, SetParameterValueRequest(node_name=node.name, parameter_name=t.SEEDANCE_SHOT_WIDGET_PARAMETER,
        value={"production_shot_code_request": request}, initial_setup=False))
    final = node.get_parameter_value(t.SEEDANCE_SHOT_WIDGET_PARAMETER)
    assert "production_shot_code_request" not in final
    assert final["production_shot_code"] == node._production_shot_code(node._shot_identity())
    return final["production_shot_code"]


async def check_production_shot_codes(engine, t, node, source, images):
    from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest

    def publish(shots):
        state = source._current_state()
        routing = state["shot_routing"]
        previous = {row["shot_uuid"]: row for row in routing["shots"]}
        routing["generation"] += 1
        routing["shots"] = [{**previous[row["shot_uuid"]], **row, "name_is_custom": True} for row in shots]
        state[images.UI_EDIT_REVISION_KEY] += 1
        send(engine, SetParameterValueRequest(node_name=source.name, parameter_name=images.WIDGET_STATE_PARAMETER,
            value=json.dumps(state, ensure_ascii=False), initial_setup=False))
        current = source._hmb_shot_routing_catalog()
        node._hmb_reconcile_shot_routing(current)
        return current

    def blocked(expected):
        try:
            node._require_production_shot_code()
        except ValueError as error:
            assert str(error) == expected
        else:
            raise AssertionError("Missing or invalid new production code was accepted")

    notice = t.PRODUCTION_ONLY_PLAY_SHOT_CODE_REQUIRED
    before = authored(t, node)
    assert node._shot_identity()["shot_name"] == t.SHOT_ONLY_LABEL
    for invalid in ("", "Shot 1", "e202s079c001__", "e202_s0790", "e202_s079/folder"):
        assert set_production_code(engine, t, node, production_code_request(t, node, invalid)) == ""
        blocked(notice)
    old_only = production_code_request(t, node, "e202_s079")
    assert set_production_code(engine, t, node, old_only) == node._require_production_shot_code() == "e202_s079"
    assert set_production_code(engine, t, node, {**old_only, "code": "e202_s090"}) == "e202_s079"
    wrong_instance = {**production_code_request(t, node, "e202_s091"), "expected_instance": "stale-editor"}
    assert set_production_code(engine, t, node, wrong_instance) == "e202_s079"

    canonical, legacy = "e202_s055", "e202s056c001-s057c003__"
    shots = [SHOTS[0], dict(SHOTS[1], name=legacy), *SHOTS[2:]]
    publish(shots)
    first, second = [shot["shot_uuid"] for shot in shots[:2]]
    saved_codes = {"[\"\",\"\"]": "e202_s079",
                   t._production_shot_scope({"channel_uuid": CHANNEL, "shot_uuid": first}): "e202_s099",
                   t._production_shot_scope({"channel_uuid": CHANNEL, "shot_uuid": second}): "e202_s098"}
    node.metadata[t.PRODUCTION_SHOT_CODES_METADATA] = deepcopy(saved_codes)
    select(engine, t, node, first)
    widget = node.get_parameter_value(t.SEEDANCE_SHOT_WIDGET_PARAMETER)
    assert widget["production_shot_code"] == "" and not widget["production_shot_code_editable"]
    assert widget["production_shot_code_notice"] == t.PRODUCTION_BOUND_SHOT_CODE_REQUIRED
    blocked(t.PRODUCTION_BOUND_SHOT_CODE_REQUIRED)
    assert set_production_code(engine, t, node, production_code_request(t, node, "e202_s097")) == ""
    with mock.patch.object(node, "_process_generation", new_callable=mock.AsyncMock) as boundary:
        node.set_parameter_value("resume_generation_id", "", initial_setup=True)
        await node.aprocess()
        boundary.assert_not_awaited()
        assert node.parameter_output_values["result_details"] == t.PRODUCTION_BOUND_SHOT_CODE_REQUIRED
        node.set_parameter_value("resume_generation_id", before["values"]["resume_generation_id"], initial_setup=True)
    with mock.patch.object(node, "_reuse_saved_generation_result", new_callable=mock.AsyncMock, return_value=True) as recover:
        await node._process_generation_impl()
        assert recover.await_args.args[0] == before["values"]["resume_generation_id"]

    shots[0] = dict(shots[0], name=canonical, revision=2)
    publish(shots)
    assert node._require_production_shot_code() == canonical
    assert node.get_parameter_value(t.SEEDANCE_SHOT_WIDGET_PARAMETER)["production_shot_code"] == canonical
    assert node._production_shot_code({**node._shot_identity(), "shot_name": "e202_s096"}) == canonical
    assert node._production_shot_code({**node._shot_identity(), "shot_uuid": second}) == ""
    assert node._production_shot_code({**node._shot_identity(), "channel_uuid": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"}) == ""

    select(engine, t, node, second)
    normalized = "e202_s056c001-s057c003__"
    assert node._shot_identity()["shot_name"] == legacy and node._require_production_shot_code() == normalized
    original_origin = node._capture_generated_video_origin()
    assert original_origin["name"] == legacy and original_origin["shot_uuid"] == second
    public_origin = t._generation_submission_shot(original_origin, production_shot_code=normalized)
    assert public_origin == {**original_origin, "name": normalized}
    assert node._capture_generated_video_origin() == original_origin
    assert set_production_code(engine, t, node, production_code_request(t, node, "e202_s095")) == normalized
    assert node.metadata[t.PRODUCTION_SHOT_CODES_METADATA] == saved_codes

    shots[:2] = [dict(shots[1], number=1, revision=2), dict(shots[0], number=2, revision=3)]
    current = publish(shots)
    assert node._shot_identity()["shot_number"] == 1 and node._require_production_shot_code() == normalized
    select(engine, t, node, first)
    assert node._shot_identity()["shot_number"] == 2 and node._require_production_shot_code() == canonical
    node._hmb_clear_shot_routing_catalog()
    for unresolved in (None, {"channel_uuid": CHANNEL, "shots": None},
                       {"channel_uuid": CHANNEL, "shots": [{"shot_uuid": first}]}):
        with mock.patch.object(node, "_hmb_shot_catalog_snapshot", unresolved):
            fields = node._hmb_seedance_mode_widget_fields()
            assert fields["execution_mode"] == "waiting" and not fields["production_shot_code_editable"]
            assert fields["production_shot_code"] == ""
            blocked(t.PRODUCTION_SHOT_CATALOG_WAITING)
    node._hmb_reconcile_shot_routing(current)
    assert node._require_production_shot_code() == canonical
    select(engine, t, node)
    assert node._require_production_shot_code() == "e202_s079" and authored(t, node) == before
    publish([dict(shot, revision=5) for shot in SHOTS])
    node._hmb_clear_shot_routing_catalog()
    record("production_shot_code_only_manual_bound_exact_source_name",
        legacy_bound_overrides_preserved_but_ignored=True, renamed_same_uuid=True,
        compact_cgt_name_preserved=True, reordered_slots=2, invalid_catalog_waiting=True,
        rejected_new_bound_before_submission=True, existing_bound_resume_keeps_captured_id=True, provider_calls=0)


async def check_production_code_before_submission(engine, t, node):
    from griptape_nodes.retained_mode.events.parameter_events import AlterElementEvent

    for key, value in dict(model_id=t.MODEL_NAME_SEEDANCE_2_5, task=t.TASK_TEXT_ONLY,
                           prompt="Disposable prompt without an upstream Agent", resolution="480p",
                           duration=4, only_project=t.project_display_name("superwings12")).items():
        node.set_parameter_value(key, value, initial_setup=True)
    select(engine, t, node)
    token_key = "production_shot_code_run_error"
    with (mock.patch.object(node, "_process_generation", new_callable=mock.AsyncMock) as boundary,
          mock.patch.object(engine.event_manager, "aput_event", wraps=engine.event_manager.aput_event) as events):
        def notice_tokens():
            tokens = []
            for call in events.await_args_list:
                payload = getattr(getattr(call.args[0], "wrapped_event", None), "payload", None)
                if not isinstance(payload, AlterElementEvent):
                    continue
                element = payload.element_details
                value = element.get("value")
                if (element.get("node_name") == node.name
                        and element.get("parameter_name") == t.SEEDANCE_SHOT_WIDGET_PARAMETER
                        and isinstance(value, dict) and token_key in value):
                    tokens.append(value[token_key])
            return tokens

        await node.aprocess()
        boundary.assert_not_awaited()
        assert node.parameter_output_values["result_details"] == "프로젝트 · 샷 선택을 눌러 CGT 샷을 선택하세요."
        assert node.parameter_output_values["was_successful"] is False
        await node.aprocess()
        boundary.assert_not_awaited()
        tokens = notice_tokens()
        assert len(tokens) == len(set(tokens)) == 2
        assert token_key not in node.get_parameter_value(t.SEEDANCE_SHOT_WIDGET_PARAMETER)
        assert token_key not in (node.parameter_output_values.get(t.SEEDANCE_SHOT_WIDGET_PARAMETER) or {})
        assert set_production_code(engine, t, node, production_code_request(t, node, "e202_s079")) == "e202_s079"
        await node.aprocess()
        boundary.assert_awaited_once()
        assert set_production_code(engine, t, node, production_code_request(t, node, "")) == ""
        node.set_parameter_value("resume_generation_id", "job-" + "7" * 32, initial_setup=True)
        await node.aprocess()
        assert boundary.await_count == 2, node.parameter_output_values.get("result_details")
        assert notice_tokens() == tokens
    record("native_new_render_requires_code_and_resume_does_not", guarded_before_submission=True,
        unique_transient_only_run_notices=2, valid_new_boundary_calls=1,
        existing_resume_boundary_calls=1, provider_calls=0)


async def check_only_cgt_cut(engine, t, node):
    import _hmb_cgt as cgt
    from _hmb_shot_basket import BasketError, _handle_only_shot_request

    select(engine, t, node)
    node.set_parameter_value(t.ONLY_PROJECT_PARAMETER, t.project_display_name("katuri8"))
    context = engine.context_manager
    destination = node._selected_only_project()
    peers = {name: deepcopy(peer.metadata) for name, peer in context.get_current_flow().nodes.items() if peer is not node}

    def target(**fields):
        current = node.get_parameter_value(t.SEEDANCE_ONLY_SHOT_PARAMETER)
        assert current["node_name"] == node.name
        return {"node_name":current["node_name"], "workflow_name":context.get_current_workflow_name(),
                "flow_name":context.get_current_flow().name, "instance":current["execution_mode_instance"],
                "revision":current["execution_mode_state_revision"], **fields}

    rows = [{"task_id":f"ABCDEF01-2345-F789-0123-{i:012X}", "episode":"e201", "artist":"QA",
             "source_name":f"e201s{i:03}c002__", "status":status}
            for i, status in enumerate(("Wait", "Work", "Approve"), start=2)]
    launcher_projects = [{"project_id":"Katuri8","name":"Katuri8"}, {"project_id":"superwings12","name":"superwings12"}]
    def catalog(project, *, cancel):
        tasks = rows if project == "superwings12" else [dict(row, episode="e008", source_name=row["source_name"].replace("e201", "e008")) for row in rows]
        return {"status":"ready", "project":{"entity": project} if project else None,
                "projects":[{"entity":"Archive9"}, {"entity":"superwings12"}], "tasks":tasks if project else []}
    with (mock.patch("_hmb_shot_basket._project_options", return_value=(launcher_projects, False, "")),
          mock.patch.object(cgt, "catalog", side_effect=catalog) as cgt_read,
          mock.patch.object(cgt, "start_own_wait_after_commit") as cgt_write):
        prepared = await _handle_only_shot_request(engine,target(action="only_shot_prepare"),workflow=True)
        assert prepared == {"prepared":True}
        menu = await _handle_only_shot_request(engine,target(action="only_shot_catalog"),workflow=True)
        assert menu["projects"] == [{"id":p["project_id"], "label":p["name"]} for p in launcher_projects]
        hidden = await _handle_only_shot_request(engine,target(action="only_shot_catalog",project_id="Archive9"),workflow=True)
        assert hidden["project_id"] == "" and not hidden["tasks"]
        wings = await _handle_only_shot_request(engine,target(action="only_shot_catalog",project_id="superwings12"),workflow=True)
        assert {row["episode"] for row in wings["tasks"]} == {"e201"}
        assert sorted(call.args[0] for call in cgt_read.call_args_list) == ["superwings12"]
        # Desktop's registered class can come from a different module alias.
        with mock.patch.object(t, "HMBSeedanceGeneration", type("DifferentImport", (), {})):
            browse = await _handle_only_shot_request(engine,target(action="only_shot_catalog",project_id="katuri8"),workflow=True)
        await _handle_only_shot_request(engine,target(action="only_shot_catalog",project_id="Katuri8"),workflow=True)
        assert [call.args[0] for call in cgt_read.call_args_list].count("katuri8") == 1
        await _handle_only_shot_request(engine,target(action="only_shot_catalog",project_id="Katuri8",refresh=True),workflow=True)
        assert [call.args[0] for call in cgt_read.call_args_list].count("katuri8") == 2
        assert {row["episode"] for row in browse["tasks"]} == {"e008"}
        assert browse["project_id"] == "Katuri8" and browse["projects"] == menu["projects"]
        assert [row["status"] for row in browse["tasks"]] == ["Wait","Work","Approve"]
        assert all("task_id" not in row for row in browse["tasks"])
        assert node._selected_only_project() == destination and not node._only_browsed_shot_name()
        cgt_read.reset_mock(side_effect=True)
        cgt_read.side_effect = AssertionError("Confirm must succeed with no CGT connection")
        expected = "e201_s002c002-s003c002-s004c002__"
        first = target(action="only_shot_select",name=expected)
        await _handle_only_shot_request(engine,first,workflow=True)
        assert node._production_shot_code(node._shot_identity()) == expected
        assert node.get_parameter_value(t.SEEDANCE_ONLY_SHOT_PARAMETER)["production_shot_code"] == expected
        assert node._selected_only_project() == destination
        assert node.metadata[t.ONLY_SHOT_NAME_METADATA] == expected and t.ONLY_CGT_CUT_METADATA not in node.metadata
        with mock.patch.object(node._output_file,"build_file",return_value=mock.Mock(resolve=lambda:"volcengine_seedance_video.mov")):
            assert Path(node._build_generation_output_destination().resolve()).stem == expected
        for invalid in (first, target(action="only_shot_select",name="e201_s002/unsafe")):
            try:
                await _handle_only_shot_request(engine,invalid,workflow=True)
            except BasketError:
                pass
            else:
                raise AssertionError("A stale or unsafe name was accepted")
        replacement = "e202s055c001__"
        await _handle_only_shot_request(engine,target(action="only_shot_select",name=replacement),workflow=True)
        assert node._production_shot_code(node._shot_identity()) == replacement
        cgt_read.assert_not_called()
        cgt_write.assert_not_called()
    assert {name: peer.metadata for name, peer in context.get_current_flow().nodes.items() if peer is not node} == peers
    record("only_project_shot_prepares_and_reuses_catalog_but_confirms_local_text_without_cgt_reads",
           catalog_statuses=3, stored_cgt_ids=0, provider_calls=0)


async def check_only_shot_stock_parameter(engine, t, node):
    from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
    from _hmb_shot_basket import read_only_shot_catalog

    select(engine, t, node)
    prop = t.SEEDANCE_ONLY_SHOT_PARAMETER
    read_started, read_release = asyncio.Event(), asyncio.Event()
    fixture = {"project_id": "superwings12", "projects": [{"id": "superwings12", "label": "superwings12"}],
               "tasks": [{"episode": "e201", "source_name": "e201s002c002__", "artist": "QA", "status": "Wait"}]}

    async def read_catalog(actual_engine, project_id, *, refresh, ensure_current):
        assert actual_engine is engine and project_id == "superwings12" and refresh is False
        read_started.set()
        await read_release.wait()
        ensure_current()
        return fixture

    def action(action, **fields):
        widget = node.get_parameter_value(prop)
        assert widget["action_protocol"] == 1
        payload = {"schema": t.SEEDANCE_ONLY_SHOT_ACTION_SCHEMA, "action": action, "request_id": uuid4().hex,
                   "instance": widget["execution_mode_instance"], "revision": widget["execution_mode_state_revision"], **fields}
        result = send(engine, SetParameterValueRequest(node_name=node.name, parameter_name=prop, value=payload, initial_setup=False))
        assert "action" not in node.get_parameter_value(prop)
        if action == "select":
            receipt = node.get_parameter_value(prop)["action_result"]
            assert receipt["request_id"] == payload["request_id"]
            assert result.finalized_value["action_result"] == receipt
        else:
            assert "action_result" not in node.get_parameter_value(prop)
        return payload["request_id"]

    def response(published, request_id):
        return next(call.args[1]["action_result"] for call in reversed(published.call_args_list)
                    if call.args[0] == prop and call.args[1].get("action_result", {}).get("request_id") == request_id)

    with (mock.patch("_hmb_shot_basket.prepare_only_shot_catalog") as prepare,
          mock.patch("_hmb_shot_basket.read_only_shot_catalog", wraps=read_only_shot_catalog, side_effect=read_catalog) as read,
          mock.patch.object(node, "publish_update_to_parameter", wraps=node.publish_update_to_parameter) as published):
        action("prepare")
        prepare.assert_called_once_with(engine)
        req = action("catalog", project_id="superwings12")
        await asyncio.wait_for(read_started.wait(), timeout=1)
        read_release.set()
        await asyncio.wait_for(node._hmb_only_shot_catalog_task, timeout=1)
        assert response(published, req) == {"request_id": req, "ok": True, "data": fixture}
        assert "action_result" not in node.get_parameter_value(prop)
        stale = action("select", name="e201s002c002__", instance="f" * 32)
        assert not response(published, stale)["ok"] and not node._only_browsed_shot_name()
        chosen = action("select", name="e201s002c002__", node_name="Other Seedance", flow_name="Other Flow")
        assert response(published, chosen) == {"request_id": chosen, "ok": True,
            "data": {"changed": True, "name": "e201s002c002__"}}
        assert node._only_browsed_shot_name() == "e201s002c002__"
        same = action("select", name="e201s002c002__")
        assert response(published, same)["ok"]
        read.assert_awaited_once()
        assert t.ONLY_CGT_CUT_METADATA not in node.metadata
    record("stock_only_shot_parameter_uses_sdk_node_owner_and_local_name", provider_calls=0)


def register(engine, modules):
    from griptape_nodes.node_library.library_registry import LibraryRegistry, LibrarySchema
    schema = LibrarySchema.model_validate_json((ROOT / "griptape-nodes-library.json").read_text("utf-8-sig"))
    library = LibraryRegistry.generate_new_library(schema)
    for definition in schema.nodes:
        if definition.class_name in modules:
            cls = getattr(modules[definition.class_name], definition.class_name)
            library.register_lazy_node_type(definition.class_name, definition.metadata, lambda cls=cls: cls)
    return schema


def check_registered_only_workspace_image(engine, t, images, node, out):
    from griptape.artifacts import ImageUrlArtifact
    from griptape_nodes.node_library.library_registry import LibraryRegistry, LibrarySchema
    from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest, DeleteConnectionRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
    from griptape_nodes_library.image.load_image import LoadImage

    schema = LibrarySchema.model_validate_json((STANDARD / "griptape_nodes_library.json").read_bytes())
    library = LibraryRegistry.get_library(schema.name)
    definition = next(row for row in schema.nodes if row.class_name == "LoadImage")
    library.register_lazy_node_type("LoadImage", definition.metadata, lambda: LoadImage)
    result = send(engine, CreateNodeRequest(node_type="LoadImage", specific_library_name=schema.name,
        node_name="Disposable direct Image source", initial_setup=True, create_error_proxy_on_failure=False))
    loader = engine.node_manager.get_node_by_name(result.node_name)
    projects = out / "registered-load-image"
    project = projects / "superwings12" / "Ai_Ct_image"
    project.mkdir(parents=True, exist_ok=True)
    registered = project / "Studio character guide.png"
    current = out / registered.name
    original = b"Disposable selected project image bytes"
    registered.write_bytes(original)
    images._write_asset_manifest_record(project, {"path": registered.name, "asset_id": "fixture-guide",
        "image_name": "Fixture guide", "image_main_type": "Character", "image_sub_type": "Full Appearance"})
    source = "{project_dir}/staticfiles/" + registered.name
    artifact = ImageUrlArtifact(value=source)
    field = node.get_parameter_by_name("reference_images").add_child_parameter().name
    edge = dict(source_node_name=loader.name, source_parameter_name="image",
                target_node_name=node.name, target_parameter_name=field)
    send(engine, CreateConnectionRequest(**edge))
    loader.parameter_output_values["image"] = artifact
    node.set_parameter_value(field, artifact, initial_setup=True)
    digest_key = next(iter(node._local_reference_paths(source)))
    expected = hashlib.sha256(original).hexdigest()
    node.set_parameter_value(t.ONLY_REFERENCE_DIGESTS_PARAMETER, {digest_key:expected}, initial_setup=True)
    params = {"_hmb_generation_mode":"only", "task":t.TASK_VIDEO_EDITING,
              "project_id":"superwings12", "reference_images":[artifact]}

    def reject(parameters):
        try:
            node._registered_image_inputs(parameters)
        except ValueError as error:
            assert "참조 이미지 1" in str(error), str(error)
        else:
            raise AssertionError("An unverified image was substituted for the selected input")

    with (mock.patch.object(images, "DEFAULT_PROJECTS_ROOT", str(projects)),
          mock.patch.object(t, "_generation_file", return_value=mock.Mock(resolve=lambda: str(current)))):
        fixed = node._registered_image_inputs(params)
        assert fixed["reference_images"] == [str(registered.resolve())]
        assert fixed["_hmb_only_restored_image_digests"] == {str(registered.resolve()):expected}
        loader.parameter_output_values["image"] = ImageUrlArtifact(value=str(registered.resolve()))
        assert node._registered_image_inputs(params)["reference_images"] == fixed["reference_images"]
        loader.parameter_output_values["image"] = artifact
        for task in (t.TASK_REFERENCE_TO_VIDEO, t.TASK_VIDEO_EXTENSION):
            assert node._registered_image_inputs({**params, "task":task})["reference_images"] == fixed["reference_images"]
        reject({**params, "project_id":"katuri8"})
        reject({**params, "_hmb_generation_mode":"shot"})
        current.write_bytes(original)
        node.set_parameter_value(t.ONLY_REFERENCE_DIGESTS_PARAMETER, {}, initial_setup=True)
        assert node._registered_image_inputs(params)["reference_images"] == fixed["reference_images"]
        node.set_parameter_value(t.ONLY_REFERENCE_DIGESTS_PARAMETER, {digest_key:expected}, initial_setup=True)
        current.write_bytes(b"New locally authored bytes with no registered original")
        reject(params)
        current.unlink()
        other = out / "ambiguous-file.png"
        other.write_bytes(original)
        with mock.patch.object(images, "registered_render_image_candidates", return_value=(registered, other)):
            reject(params)
        moved = ImageUrlArtifact(value=str(out / "old-workspace" / registered.name))
        loader.parameter_output_values["image"] = moved
        node.set_parameter_value(field, moved, initial_setup=True)
        moved_key = next(iter(node._local_reference_paths(moved)))
        node.set_parameter_value(t.ONLY_REFERENCE_DIGESTS_PARAMETER, {moved_key:expected}, initial_setup=True)
        assert node._registered_image_inputs({**params, "reference_images":[moved]})["reference_images"] == fixed["reference_images"]
        if os.name == "nt":
            remote = rf"\\unavailable-workstation.invalid\project\{registered.name}"
            remote_artifact = ImageUrlArtifact(value=remote)
            loader.parameter_output_values["image"] = remote_artifact
            node.set_parameter_value(field, remote_artifact, initial_setup=True)
            remote_key = next(iter(node._local_reference_paths(remote)))
            node.set_parameter_value(t.ONLY_REFERENCE_DIGESTS_PARAMETER, {remote_key:expected}, initial_setup=True)
            with mock.patch.object(t, "_local_reference_file_identity", wraps=t._local_reference_file_identity) as reads:
                assert node._only_registered_workspace_image(params, 1, remote, "superwings12") == (
                    str(registered.resolve()), expected)
            assert [call.args[0] for call in reads.call_args_list] == [str(registered.resolve())]
        send(engine, DeleteConnectionRequest(**edge))
        node.set_parameter_value(field, artifact, initial_setup=True)
        node.set_parameter_value(t.ONLY_REFERENCE_DIGESTS_PARAMETER, {digest_key:expected}, initial_setup=True)
        reject(params)
    record("only_workspace_image_uses_current_or_saved_sha_and_project_registration",
        direct_native_source=True, alternative_project_rejected=True, ambiguous_sha_rejected=True,
        removed_connection_rejected=True, changed_workspace_bytes_rejected=True,
        portable_absolute_source=True, missing_unc_not_reprobed=os.name == "nt", provider_calls=0)


async def check_restored_loader_preview(engine, t, images, node, out):
    from griptape.artifacts import ImageUrlArtifact
    from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
    from PIL import Image

    projects = out / "preview-catalog"
    root = projects / "superwings12" / "Ai_Ct_image"
    root.mkdir(parents=True, exist_ok=True)
    original = root / "PreviewGuide.png"
    Image.new("RGB", (22, 16), "#d1824f").save(original)
    images._write_asset_manifest_record(root, {"path": original.name, "asset_id": "preview-guide",
        "image_name": "Preview guide", "image_main_type": "Character", "image_sub_type": "Full Appearance"})
    digest = hashlib.sha256(original.read_bytes()).hexdigest()
    old_path = str(out / "other-workstation" / original.name)
    macro = "{project_dir}/staticfiles/" + original.name
    result = send(engine, CreateNodeRequest(node_type="LoadImage", specific_library_name="Griptape Nodes Library",
        node_name="Portable image preview", initial_setup=True, create_error_proxy_on_failure=False))
    loader = engine.node_manager.get_node_by_name(result.node_name)
    loader.set_parameter_value("image", ImageUrlArtifact(old_path), initial_setup=True)
    loader.set_parameter_value("path", macro, initial_setup=True)
    loader.parameter_output_values.update(image=ImageUrlArtifact(macro), path=old_path)
    child = node.get_parameter_by_name("reference_images").add_child_parameter()
    send(engine, CreateConnectionRequest(source_node_name=loader.name, source_parameter_name="image",
        target_node_name=node.name, target_parameter_name=child.name, initial_setup=True))
    node.set_parameter_value("task", t.TASK_VIDEO_EDITING, initial_setup=True)
    node.set_parameter_value(t.ONLY_PROJECT_PARAMETER, "superwings12", initial_setup=True)
    node.set_parameter_value(child.name, ImageUrlArtifact(macro), initial_setup=True)
    key, = node._local_reference_paths(macro)
    with mock.patch.object(images, "DEFAULT_PROJECTS_ROOT", projects):
        node.set_parameter_value(t.ONLY_REFERENCE_DIGESTS_PARAMETER, {key: digest}, initial_setup=True)
        async with asyncio.timeout(8):
            while loader.get_parameter_value("image").value != str(original):
                await asyncio.sleep(0.03)
    assert loader.get_parameter_value("path") == loader.parameter_output_values["path"] == str(original)
    assert loader.parameter_output_values["image"].value == node.get_parameter_value(child.name).value == str(original)
    loader._verify_image_loadable(loader.get_parameter_value("image"))
    alias, = node._local_reference_paths(str(original))
    assert node.get_parameter_value(t.ONLY_REFERENCE_DIGESTS_PARAMETER)[alias] == digest
    record("saved_loader_preview_restored_before_play", image_width=22, image_height=16, provider_calls=0)


async def check_only_load_image_path(engine, t, images, node, out):
    from griptape.artifacts import ImageUrlArtifact
    from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest, DeleteConnectionRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
    from PIL import Image

    fixture = out / "portable-path-image"
    original = fixture / "source" / "CloseUp.png"
    original.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (320, 320), "#d1824f").save(original)
    content = original.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    cached = fixture / "old-workstation" / "staticfiles" / original.name
    cached.parent.mkdir(parents=True, exist_ok=True)
    missing = "{project_dir}/staticfiles/" + original.name
    portable = "{project_dir}/source/" + original.name
    result = send(engine, CreateNodeRequest(node_type="LoadImage", specific_library_name="Griptape Nodes Library",
        node_name="Portable image Path wire", initial_setup=True, create_error_proxy_on_failure=False))
    loader = engine.node_manager.get_node_by_name(result.node_name)
    child = node.get_parameter_by_name("reference_images").add_child_parameter().name
    edge = dict(source_node_name=loader.name, source_parameter_name="path",
                target_node_name=node.name, target_parameter_name=child)
    send(engine, CreateConnectionRequest(**edge, initial_setup=True))
    node.set_parameter_value("task", t.TASK_REFERENCE_TO_VIDEO, initial_setup=True)
    node.set_parameter_value(t.ONLY_PROJECT_PARAMETER, "superwings12", initial_setup=True)

    def retained(authored, displayed=None, output=None):
        loader.set_parameter_value("path", authored, initial_setup=True)
        loader.set_parameter_value("image", ImageUrlArtifact(displayed or authored), initial_setup=True)
        loader.parameter_output_values.update(path=output, image=ImageUrlArtifact(output) if output else None)
        node.set_parameter_value(child, output or authored, initial_setup=True)

    def checked(mode="only"):
        return node._registered_image_inputs({"_hmb_generation_mode": mode, "task": t.TASK_REFERENCE_TO_VIDEO,
            "project_id": "superwings12", "reference_images": [node.get_parameter_value(child)]})

    def rejected(mode="only"):
        try:
            checked(mode)
        except ValueError as exc:
            assert "참조 이미지 1" in str(exc), str(exc)
        else:
            raise AssertionError("Only accepted an unauthorised or changed Path source")

    def fixture_path(value):
        prefix = "{project_dir}/"
        return str(fixture / value.removeprefix(prefix)) if value.startswith(prefix) else value

    render_import = images.resolve_render_import
    with (mock.patch.object(images, "DEFAULT_PROJECTS_ROOT", str(fixture / "empty-registry")),
          mock.patch.object(node, "_schedule_saved_loader_previews"),
          mock.patch.object(t, "_generation_file", side_effect=lambda value, workflow: mock.Mock(resolve=lambda: fixture_path(value))),
          mock.patch.object(images, "resolve_render_import", side_effect=lambda value, **kwargs: render_import(fixture_path(value), **kwargs)),
          mock.patch.object(node, "_upload_cloud_reference_bytes", return_value="https://offline.invalid/CloseUp.png") as upload):
        retained(str(original))  # No runtime output is required on a cold open.
        prepared = checked()
        assert prepared["reference_images"] == [str(original)]
        assert prepared["_hmb_only_restored_image_digests"] == {str(original): digest}
        node._prepare_video_references_for_run(prepared, cloud_driver=object())
        assert upload.call_args.args[1:3] == (content, original.name)
        rejected("shot")

        original.write_bytes(b"corrupt data pretending to be a PNG")
        before = upload.call_count
        try:
            node._prepare_video_references_for_run(checked(), cloud_driver=object())
        except ValueError:
            assert upload.call_count == before
        else:
            raise AssertionError("Invalid image reached cloud upload")
        original.write_bytes(content)

        retained(missing, output=str(cached))
        rejected()
        key, = node._local_reference_paths(str(cached))
        node.set_parameter_value(t.ONLY_REFERENCE_DIGESTS_PARAMETER, {key: digest}, initial_setup=True)
        assert checked()["reference_images"] == [str(original)]
        macro_key, = node._local_reference_paths(missing)
        node.set_parameter_value(t.ONLY_REFERENCE_DIGESTS_PARAMETER, {key: digest, macro_key: "f" * 64}, initial_setup=True)
        rejected()
        node.set_parameter_value(t.ONLY_REFERENCE_DIGESTS_PARAMETER, {key: digest}, initial_setup=True)
        cached.write_bytes(content)
        assert checked()["reference_images"] == [str(original)]
        cached.write_bytes(b"another image at the old absolute path")
        rejected()
        cached.unlink()
        original.write_bytes(b"changed workspace sibling")
        rejected()
        original.write_bytes(content)

        await node._await_manual_reference_content()
        assert node.get_parameter_value(child) == loader.get_parameter_value("path") == portable
        assert loader.get_parameter_value("image").value == portable
        assert not (fixture / "staticfiles" / original.name).exists()
        assert checked()["reference_images"] == [str(original)]

        static = fixture / "staticfiles" / original.name
        static.parent.mkdir()
        static.write_bytes(content)
        retained(missing, output=str(cached))
        assert checked()["reference_images"] == [str(static)]
        await node._await_manual_reference_content()
        assert node.get_parameter_value(child) == loader.get_parameter_value("path") == missing
        assert checked()["reference_images"] == [str(static)]

        static.unlink()
        original.write_bytes(b"unrelated original in the configured project directory")
        standalone = fixture / "standalone" / "saved.py"
        standalone.parent.mkdir()
        standalone.write_text("# SDK fixture registered outside its configured project directory\n", encoding="utf-8")
        standalone_original = standalone.parent / "source" / original.name
        standalone_original.parent.mkdir()
        registry = node.workflow.engine.workflow_registry
        registry.set_file_path(registry.get(node.workflow.workflow_id), standalone)
        retained(missing, output=str(cached))
        rejected()
        standalone_original.write_bytes(content)
        assert checked()["reference_images"] == [str(standalone_original)]
        await node._await_manual_reference_content()
        assert node.get_parameter_value(child) == loader.get_parameter_value("path") == str(standalone_original)
        assert loader.get_parameter_value("image").value == str(standalone_original)
        assert checked()["reference_images"] == [str(standalone_original)]

        send(engine, DeleteConnectionRequest(**edge))
        retained(str(original))
        rejected()
    record("only_load_image_path_exact_source_and_cold_workspace_sibling", provider_calls=0)


def check_connected_only_agent(engine, t, agents, generator):
    from griptape_nodes.node_library.library_registry import LibraryRegistry, LibrarySchema
    from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest, DeleteConnectionRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
    from _hmb_native_agent.llm.agent_state import AgentState
    from _hmb_native_agent.llm.model_config import ModelConfig, ModelProvider

    schema = LibrarySchema.model_validate_json((STANDARD / "griptape_nodes_library.json").read_bytes())
    library = LibraryRegistry.generate_new_library(schema)
    metadata = next(n.metadata for n in schema.nodes if n.class_name == "Agent")
    library.register_lazy_node_type("Agent", metadata, lambda: agents._BuiltinAgent)
    created = send(engine, CreateNodeRequest(node_type="Agent", specific_library_name=schema.name,
        node_name="Only delivery Agent", initial_setup=True, create_error_proxy_on_failure=False))
    source = engine.node_manager.get_node_by_name(created.node_name)
    native = importlib.import_module(type(source).__module__)
    custom = {"name": "Artist", "rules": ["Keep the on-screen title verbatim."]}
    state = AgentState(model=ModelConfig(provider=ModelProvider.OLLAMA, model="offline-fixture"), rulesets=[custom])
    brief = "Keep the timing. Preserve the sign {{TITLE_0}}."
    source.set_parameter_value("agent", state.to_wire(), initial_setup=True)
    source.set_parameter_value("prompt", brief, initial_setup=True)

    def check(expected_default):
        # Capture the native model-construction boundary without loading a model or running inference.
        with mock.patch.object(native, "build_agent_from_state", return_value=mock.sentinel.model) as build, \
             mock.patch.object(native, "run_agent", return_value=None) as run:
            steps = source.process()
            step = next(steps)
            assert step() is None and next(steps, None) is None
        build.assert_called_once()
        run.assert_called_once()
        assert run.call_args.args == (mock.sentinel.model, brief)
        rules = build.call_args.args[0].rulesets
        if expected_default:
            assert len(rules) == 2 and rules[0]["rules"] == [t._ONLY_AGENT_PRODUCTION_RULE]
        assert rules[int(expected_default):] == [custom]
        assert source.parameter_output_values["agent"]["rulesets"] == [custom]
        assert source.get_parameter_value("agent") == state.to_wire()

    edge = dict(source_node_name=source.name, source_parameter_name="output",
                target_node_name=generator.name, target_parameter_name="prompt")
    generator.set_parameter_value("only_project", t.project_display_name("superwings12"), initial_setup=True)
    check(False)
    send(engine, CreateConnectionRequest(**edge, initial_setup=True))
    check(True)
    source.set_parameter_value("output_schema", {"type": "object", "properties": {"cue": {"type": "string"}}})
    check(False)
    source.set_parameter_value("output_schema", None)
    generator.set_parameter_value("only_project", t.project_display_name("katuri8"), initial_setup=True)
    check(False)
    generator.set_parameter_value("only_project", t.project_display_name("superwings12"), initial_setup=True)
    check(True)
    send(engine, DeleteConnectionRequest(**edge))
    check(False)
    record("only_agent_defaults_follow_actual_route_and_preserve_authored_state", model_calls=0)


async def exercise(engine, phase, out):
    t = importlib.import_module("HMBSeedanceGeneration")
    agents = importlib.import_module("HMBAgentLibrary")
    images = importlib.import_module("HMBImageAssetLibrary")
    routing = importlib.import_module("_hmb_shot_routing")
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
    from griptape_nodes.retained_mode.events.flow_events import SerializeFlowToCommandsRequest, CreateFlowRequest
    from griptape_nodes.retained_mode.events.workflow_events import SaveWorkflowFileFromSerializedFlowRequest, RunWorkflowWithCurrentStateRequest
    from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest, DeleteConnectionRequest
    from griptape_nodes.retained_mode.events.execution_events import StartFlowRequest
    schema = register(engine, {"HMBSeedanceGeneration": t, "HMBAgentLibrary": agents,
                               "HMBImageAssetLibrary": images})
    engine.event_manager.initialize_queue()
    saved = out / "synthetic-mode-workflow.py"
    expected_file = out / "expected.json"
    with ExitStack() as guards:
        if phase != "reopen":
            for key in ("schedule_post_registration_reconcile", "schedule_post_hydration_reconcile"):
                guards.enter_context(mock.patch.object(routing, key, lambda *a, **k: False))
        guards.enter_context(mock.patch.object(t._HMBAIBrokerBridge, "_request_json", deny))
        guards.enter_context(mock.patch.object(t.HMBSeedanceGeneration, "_process_generation", deny))
        if phase == "reopen":
            result = await asend(engine, RunWorkflowWithCurrentStateRequest(file_path=str(saved)))
            assert str(getattr(result.status, "name", result.status)) == "GOOD", str(result.status)
            if getattr(result, "open_workflow", None) is not None:
                guards.enter_context(engine.bind_workflow(engine.open_workflows.get(result.workflow_id)))
            expected = json.loads(expected_file.read_text("utf-8"))
            restored = []
            for name, wanted in expected.items():
                node = engine.node_manager.get_node_by_name(name)
                assert isinstance(node, t.HMBSeedanceGeneration), name
                assert node.metadata[t.SEEDANCE_EXECUTION_MODE_METADATA] == wanted["intent"]
                assert node.metadata["preserved_literal"] == wanted["literal"]
                assert node.metadata.get(t.PRODUCTION_SHOT_CODES_METADATA, {}) == wanted["production_codes"]
                assert authored(t, node) == wanted["authored"], (name, authored(t, node), wanted["authored"])
                if wanted["authored"]["values"]["duration"] == -1:
                    assert node.get_parameter_by_name("duration").ui_options["simple_dropdown"] == list(t.DURATION_STORAGE_CHOICES)
                    node._validate_local_render_preflight()
                actual = node._hmb_seedance_execution_mode()
                if wanted["intent"]["mode"] == "only":
                    assert actual == "only" and not node._hmb_shot_channel_subscription()["enabled"]
                else:
                    assert actual in {"shot", "waiting"} and node._hmb_seedance_requested_shot_identity()["shot_uuid"] == wanted["intent"]["shot_uuid"]
                # First getter is observed before any manual restore/reconcile.
                first = deepcopy(node.get_parameter_value(t.SEEDANCE_SHOT_WIDGET_PARAMETER))
                observation = dict(node=name, actual_mode=actual,
                    widget_mode=first.get("execution_mode"), widget_requested_mode=first.get("requested_mode"),
                    metadata_intent=node._hmb_seedance_mode_intent())
                with (out / "cold-first-getter-observations.jsonl").open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(observation, ensure_ascii=False) + "\n")
                if wanted["intent"]["mode"] == "only":
                    assert first["execution_mode"] == actual == "only", observation
                    if wanted["production_codes"]:
                        assert first["production_shot_code"] == node._require_production_shot_code() == "e202_s079"
                        assert len(wanted["production_codes"]) == 3
                        record("native_cold_restore_retains_only_and_legacy_metadata", scopes=3)
                else:
                    # Actual native source discovery can advance its private
                    # catalog between two reads. Both first snapshots must keep
                    # the requested Shot, never report independent Only.
                    assert first["execution_mode"] in {"shot", "waiting"}, observation
                    assert first["requested_mode"] == "shot", observation
                    assert first["pending_shot"]["shot_uuid"] == wanted["intent"]["shot_uuid"], observation
                restored.append((node, wanted))
                record("cold_saved_file_first_getter", node=name, mode=actual,
                       widget_mode=first["execution_mode"],
                       requested_uuid=node._hmb_seedance_requested_shot_identity().get("shot_uuid", ""))
            deadline = asyncio.get_running_loop().time() + 3
            while True:
                coherent = all(n._hmb_seedance_execution_mode() == n.get_parameter_value(t.SEEDANCE_SHOT_WIDGET_PARAMETER).get("execution_mode")
                    and n._hmb_seedance_execution_mode() == ("only" if wanted["intent"]["mode"] == "only" else "shot")
                    for n, wanted in restored)
                if coherent:
                    break
                assert asyncio.get_running_loop().time() < deadline, "Natural source restore did not settle"
                await asyncio.sleep(.02)
            for node, wanted in restored:
                assert authored(t, node) == wanted["authored"]
                widget = node.get_parameter_value(t.SEEDANCE_SHOT_WIDGET_PARAMETER)
                if wanted["intent"]["mode"] == "shot":
                    assert node._shot_identity()["shot_uuid"] == wanted["intent"]["shot_uuid"]
                    assert widget["shot"]["shot_uuid"] == wanted["intent"]["shot_uuid"]
                else:
                    assert not node._hmb_shot_channel_subscription()["enabled"]
                record("cold_natural_restore_settled_exact_mode", node=node.name,
                       mode=node._hmb_seedance_execution_mode(), manual_hook_calls=0)
            return

        ensured = send(engine, EnsureWorkflowAndFlowRequest(flow_name="ExplicitOnlySDK"))
        if getattr(ensured, "open_workflow", None) is not None:
            guards.enter_context(engine.bind_workflow(engine.open_workflows.get(ensured.workflow_id)))
        flow = engine.flow_manager.get_flow_by_name(ensured.flow_name)
        source_result = send(engine, CreateNodeRequest(node_type="HMBImageAssetLibrary", specific_library_name=schema.name,
            node_name="Disposable Image publisher", initial_setup=True, create_error_proxy_on_failure=False))
        source = engine.node_manager.get_node_by_name(source_result.node_name)
        state = images._default_state()
        state["shot_routing"].update(channel_uuid=CHANNEL, publisher_instance_uuid=PUBLISHER,
            generation=1, shots=[dict(row, selected_source_uids=[]) for row in SHOTS], active_shot_uuid=SHOTS[0]["shot_uuid"])
        from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
        send(engine, SetParameterValueRequest(node_name=source.name, parameter_name=images.WIDGET_STATE_PARAMETER,
            value=json.dumps(state, ensure_ascii=False), initial_setup=True))
        source._hmb_initial_catalog_scan_pending = False
        assert source._hmb_shot_channel_subscription()["channel_uuid"] == CHANNEL
        def create(name, mode="only", shot=None):
            value = {t.SEEDANCE_EXECUTION_MODE_METADATA: intent(t, mode, shot), "preserved_literal": {"OFF": False, "zero": 0, "text": "한글 {literal}"}}
            result = send(engine, CreateNodeRequest(node_type="HMBSeedanceGeneration", specific_library_name=schema.name,
                node_name=name, initial_setup=True, metadata=value, create_error_proxy_on_failure=False))
            return engine.node_manager.get_node_by_name(result.node_name)
        only = create("Mode Only")
        configure(t, only, 6)
        only._hmb_clear_shot_routing_catalog()
        select(engine, t, only)
        assert only.get_parameter_value(t.SEEDANCE_SHOT_WIDGET_PARAMETER)["draft"]["preview_available"]
        record("cold_only_without_catalog_has_draft_controls_on_first_selection")
        # A late serialized quartet must not become authority over explicit Only.
        for key, value in ((t.SHOT_CHANNEL_UUID_PARAMETER, CHANNEL), (t.SHOT_UUID_PARAMETER, SHOTS[0]["shot_uuid"]),
                           (t.SHOT_NUMBER_PARAMETER, 1), (t.SHOT_NAME_PARAMETER, "Late obsolete Shot")):
            only.set_parameter_value(key, value, initial_setup=True)
        assert only._hmb_seedance_execution_mode() == "only" and not only._hmb_shot_channel_subscription()["enabled"]
        record("metadata_before_late_quartet_keeps_only")
        await check_production_shot_codes(engine, t, only, source, images)
        generators = []
        for number, shot in enumerate(SHOTS, 1):
            node = create(f"Mode Shot {number}", "shot", shot)
            configure(t, node, number)
            node._hmb_reconcile_shot_routing(catalog(t))
            assert node._hmb_seedance_execution_mode() == "shot"
            generators.append(node)
        record("five_exact_shot_bindings", UUIDs=[node._shot_identity()["shot_uuid"] for node in generators])
        only._hmb_reconcile_shot_routing(catalog(t))
        before = authored(t, only)
        # Release one claimed Shot only inside this disposable graph.
        target = generators.pop()
        target._hmb_commit_seedance_mode()
        target._apply_seedance_shot_selection("", fallback_to_available=False)
        request = select(engine, t, only, SHOTS[4]["shot_uuid"])
        assert only._hmb_seedance_execution_mode() == "shot"
        select(engine, t, only)
        assert only._hmb_seedance_execution_mode() == "only" and authored(t, only) == before
        # Stale request replays the old instance/revision and cannot bind again.
        from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
        send(engine, SetParameterValueRequest(node_name=only.name, parameter_name=t.SEEDANCE_SHOT_WIDGET_PARAMETER, value=request))
        assert only._hmb_seedance_execution_mode() == "only"
        record("native_only_shot_only_and_stale_request", authored_values_preserved=True)

        node = generators[0]
        preserved = authored(t, node)
        wanted = node._hmb_seedance_requested_shot_identity()["shot_uuid"]
        node._hmb_clear_shot_routing_catalog()
        assert node._hmb_seedance_execution_mode() == "waiting" and not node._draft_only_mode()
        altered = [dict(row, shot_uuid="44444444-4444-4444-8444-444444444444") if row["shot_uuid"] == wanted else row for row in SHOTS]
        node._hmb_reconcile_shot_routing(catalog(t, shots=altered, generation=2))
        assert node._hmb_seedance_execution_mode() == "waiting"
        node._hmb_reconcile_shot_routing(catalog(t, channel=PUBLISHER, generation=3))
        assert node._hmb_seedance_execution_mode() == "waiting" and node._hmb_seedance_requested_shot_identity()["shot_uuid"] == wanted
        node._hmb_reconcile_shot_routing(catalog(t, generation=4, shots=[dict(row, name="Renamed exact UUID") if row["shot_uuid"] == wanted else row for row in SHOTS]))
        assert node._hmb_seedance_execution_mode() == "shot" and node._shot_identity()["shot_uuid"] == wanted
        assert node._shot_identity()["shot_name"] == "Renamed exact UUID" and authored(t, node) == preserved
        record("waiting_new_uuid_and_foreign_channel_rejected_exact_uuid_restored")

        # Legacy auto-bound nodes have no mode intent. A missing single Shot
        # must gain a durable exact pending identity, not claim its replacement.
        legacy = create("Legacy pending Shot 5", "shot", SHOTS[4])
        configure(t, legacy, 7)
        legacy._hmb_reconcile_shot_routing(catalog(t))
        legacy.metadata.pop(t.SEEDANCE_EXECUTION_MODE_METADATA)
        without_five = SHOTS[:4]
        legacy._hmb_reconcile_shot_routing(catalog(t, shots=without_five, generation=2))
        assert legacy._hmb_seedance_execution_mode() == "waiting"
        assert legacy._hmb_seedance_requested_shot_identity()["shot_uuid"] == SHOTS[4]["shot_uuid"]
        assert legacy.metadata[t.SEEDANCE_EXECUTION_MODE_METADATA]["mode"] == "shot"
        replacement = [*without_five, dict(SHOTS[4], shot_uuid="55555555-5555-4555-8555-555555555555")]
        legacy._hmb_reconcile_shot_routing(catalog(t, shots=replacement, generation=3))
        assert legacy._hmb_seedance_execution_mode() == "waiting"
        legacy._hmb_reconcile_shot_routing(catalog(t, generation=4))
        assert legacy._shot_identity()["shot_uuid"] == SHOTS[4]["shot_uuid"]
        legacy._hmb_reconcile_shot_routing(catalog(t, shots=without_five, generation=5))
        record("legacy_missing_shot_keeps_exact_durable_owner_and_rejects_same_number_new_uuid")

        # Preserve waiting bindings across native save; they must not open as Only.
        node._hmb_clear_shot_routing_catalog()
        automatic = create("Project Only Auto audio")
        saved_intent = automatic.metadata.pop(t.SEEDANCE_EXECUTION_MODE_METADATA)
        for key, value in (
            ("model_id", t.MODEL_NAME_SEEDANCE_2_5), ("resolution", "720p"),
            ("draft_action", t.DRAFT_ACTION_OFF), ("duration", -1),
            ("only_project", t.project_display_name("superwings12")),
        ):
            automatic.set_parameter_value(key, value, initial_setup=True)
        assert automatic.get_parameter_value("duration") == -1
        automatic.metadata[t.SEEDANCE_EXECUTION_MODE_METADATA] = saved_intent
        automatic._restore_seedance_shot_route()
        assert automatic.get_parameter_by_name("duration").ui_options["simple_dropdown"] == list(t.DURATION_STORAGE_CHOICES)
        audio = automatic.get_parameter_by_name("reference_audio").add_child_parameter()
        automatic.set_parameter_value(audio.name, "https://media.invalid/synthetic-audio.wav", initial_setup=True)
        effective = automatic._validate_local_render_preflight()
        assert effective["duration"] == -1 and len(effective["reference_audio"]) == 1
        assert not effective["reference_images"] and not effective["video_references"]
        record("project_only_keeps_saved_auto_and_validates_audio_only", providers=0)
        all_nodes = [only, *generators, target, legacy, automatic]
        expected = {n.name: dict(intent=deepcopy(n.metadata[t.SEEDANCE_EXECUTION_MODE_METADATA]),
            literal=deepcopy(n.metadata["preserved_literal"]), authored=authored(t, n),
            production_codes=deepcopy(n.metadata.get(t.PRODUCTION_SHOT_CODES_METADATA, {}))) for n in all_nodes}
        serialized = send(engine, SerializeFlowToCommandsRequest(flow_name=flow.name)).serialized_flow_commands
        await asend(engine, SaveWorkflowFileFromSerializedFlowRequest(serialized_flow_commands=serialized,
            file_name=saved.stem, file_path=str(saved), display_name="Offline explicit-mode fixture"))
        tree = __import__("ast").parse(saved.read_text("utf-8"))
        calls = {__import__("ast").unparse(n.func).rsplit(".", 1)[-1] for n in __import__("ast").walk(tree) if isinstance(n, __import__("ast").Call)}
        assert not calls & {"StartFlowRequest", "StartFlowFromNodeRequest", "ExecuteNodeRequest", "ResolveNodeRequest"}, calls
        expected_file.write_text(json.dumps(expected, ensure_ascii=False, indent=2), encoding="utf-8")
        record("actual_native_save_including_legacy_pending_and_auto", path=str(saved), SHA256=hashlib.sha256(saved.read_bytes()).hexdigest(), execute_calls=0)

        # Separate disposable flow: a manually connected HMB manager is a local
        # admission failure. Native StartFlow must finish, without inference.
        blocked_flow = engine.flow_manager.get_flow_by_name(send(engine, CreateFlowRequest(
            parent_flow_name=None, flow_name="OnlyBlockedManagerSDK", set_as_new_context=True)).flow_name)
        if hasattr(engine, "bind_workflow"):
            guards.enter_context(engine.context_manager.flow(blocked_flow))
        # Keep a deliberately invalid pre-existing wire long enough to inspect
        # the native pre-run guard. Normal HMB routing removes this wire earlier.
        reconcile_live = routing.reconcile_shot_routing
        guards.enter_context(mock.patch.object(routing, "reconcile_shot_routing",
            lambda *a, **k: dict(ok=True, changed=0, failures=[])))
        gen = create("Blocked Only")
        for key, value in dict(model_id=t.MODEL_NAME_SEEDANCE_2_5, task=t.TASK_TEXT_ONLY, prompt="", only_project="까투리8", resolution="480p").items():
            gen.set_parameter_value(key, value, initial_setup=True)
        select(engine, t, gen)
        assert set_production_code(engine, t, gen, production_code_request(t, gen, "e202_s084")) == "e202_s084"
        manager_result = send(engine, CreateNodeRequest(node_type="HMBAgentLibrary", specific_library_name=schema.name,
            node_name="Shared HMB Manager", initial_setup=True, create_error_proxy_on_failure=False))
        manager = engine.node_manager.get_node_by_name(manager_result.node_name)
        assert manager._hmb_shot_manager_enabled()
        manager.parameter_output_values["output"] = "Synthetic cached manager text"
        connection = dict(source_node_name=manager.name, source_parameter_name="output", target_node_name=gen.name, target_parameter_name="prompt")
        send(engine, CreateConnectionRequest(**connection, initial_setup=True))
        assert gen._manual_agent_prompt_source() is manager
        node_errors = gen.validate_before_node_run() or []
        workflow_errors = gen.validate_before_workflow_run() or []
        assert not node_errors and not workflow_errors
        assert "Only mode cannot run" in gen._hmb_local_preflight_failure
        process_calls = []
        with mock.patch.object(manager, "validate_before_workflow_run", return_value=None), mock.patch.object(manager, "validate_before_node_run", return_value=None), mock.patch.object(manager, "process", side_effect=lambda *a, **k: process_calls.append("manager")):
            # The SDK's unqualified start queue includes every top-level flow.
            # Restrict this single-invalid-wire case to its own retained node;
            # the separate five-Shot fixture covers the complete Flow queue.
            result = await engine.ahandle_request(StartFlowRequest(flow_name=blocked_flow.name, flow_node_name=gen.name, broadcast_result=False))
        (out / "start-flow-observation.json").write_text(json.dumps(dict(
            result_type=type(result).__name__, errors=[str(e) for e in getattr(result, "validation_exceptions", [])],
            upstream_process_calls=len(process_calls), Generator_node_hook_errors=[str(e) for e in node_errors],
            Generator_workflow_hook_errors=[str(e) for e in workflow_errors],
            Generator_outputs={key: str(value) for key, value in gen.parameter_output_values.items()},
            Generator_values={key: str(gen.get_parameter_value(key)) for key in ("generation_status", "was_successful", "result_details")}), ensure_ascii=False, indent=2), encoding="utf-8")
        assert result.succeeded(), str(result)
        assert "SKIPPED:" in gen.parameter_output_values.get("result_details", "")
        assert "Only mode cannot run" in gen.parameter_output_values.get("result_details", "")
        assert gen.parameter_output_values.get("was_successful") is False
        assert gen.parameter_output_values.get("generation_status") == "skipped"
        assert not process_calls
        record("native_StartFlow_locally_skips_only_manager_without_inference", upstream_process_calls=0,
               scope="Native invalid-wire validation with automatic route cleanup held; normal routing removes the wire earlier.")
        send(engine, DeleteConnectionRequest(**connection))

        manager.set_parameter_value("HMB_AGENT_UI", {**manager._hmb_widget_value(), "execution_mode": "only"})
        assert manager._hmb_native_only_enabled() and not manager._hmb_shot_manager_enabled()
        send(engine, CreateConnectionRequest(**connection, initial_setup=True))
        reconcile_live(gen)
        assert gen._manual_agent_prompt_source() is manager
        gen._assert_only_mode_inputs()
        gen._assert_agent_result_available("Synthetic native Agent output", allow_resume=False)
        record("wired_HMB_Only_Agent_to_Only_Generator_after_route_refresh", provider_calls=0)
        send(engine, DeleteConnectionRequest(**connection))

        # A true installed Standard Agent and an ordinary SDK text source have
        # no HMB manager authority; validation allows their explicit inputs.
        from griptape_nodes.exe_types.node_types import DataNode
        from griptape_nodes.exe_types.core_types import ParameterMode
        from griptape_nodes.exe_types.param_types.parameter_string import ParameterString
        standard = agents._BaseAgent(name="Native Standard input")
        class OrdinaryText(DataNode):
            def process(self):
                deny()
        plain = OrdinaryText(name="Ordinary literal input")
        plain.add_parameter(ParameterString(name="text", default_value="Ordinary {{literal}}", allowed_modes={ParameterMode.OUTPUT}))
        for source, port in ((standard, "output"), (plain, "text")):
            source.metadata.update(library=schema.name, node_type=type(source).__name__)
            blocked_flow.add_node(source)
            workflow = engine.current_workflow()
            engine.object_manager.add_object_by_name_in(workflow, source.name, source)
            workflow.nodes.name_to_parent_flow_name[source.name] = blocked_flow.name
            source.parameter_output_values[port] = "Native retained input without model execution"
            edge = dict(source_node_name=source.name, source_parameter_name=port, target_node_name=gen.name, target_parameter_name="prompt")
            send(engine, CreateConnectionRequest(**edge, initial_setup=True))
            assert gen._manual_agent_prompt_source() is None
            gen._assert_only_mode_inputs()
            params = gen._get_parameters_for_start_validation()
            assert params["_hmb_generation_mode"] == "only"
            send(engine, DeleteConnectionRequest(**edge))
        record("native_standard_and_ordinary_prompt_inputs_allowed_without_execution")
        check_connected_only_agent(engine, t, agents, gen)
        await check_production_code_before_submission(engine, t, create("Production Code Admission"))
        await check_only_cgt_cut(engine, t, create("Only CGT Cut"))
        await check_only_shot_stock_parameter(engine, t, create("Only CGT Stock Parameter"))
        check_registered_only_workspace_image(engine, t, images, create("Registered Image Admission"), out)
        await check_restored_loader_preview(engine, t, images, create("Restored Load Image Preview"), out)
        await check_only_load_image_path(engine, t, images, create("Direct Load Image Path"), out)


def run_phase(phase, out, *, workspace=None, exercise_flow=None, use_standard=True, expected_cases=()):
    if exercise_flow is None:
        exercise_flow = exercise
    first_case = len(RESULTS)
    private = out / (phase + "-profile")
    for key, leaf in (("XDG_CONFIG_HOME", "config"), ("XDG_DATA_HOME", "data"), ("XDG_STATE_HOME", "state"),
                      ("XDG_CACHE_HOME", "cache"), ("LOCALAPPDATA", "local"), ("APPDATA", "app"),
                      ("GTN_CONFIG_WORKSPACE_DIRECTORY", "workspace"), ("HMB_IMAGE_PROJECTS_ROOT", "projects")):
        folder = workspace if key == "GTN_CONFIG_WORKSPACE_DIRECTORY" and workspace is not None else private / leaf
        folder.mkdir(parents=True, exist_ok=True)
        os.environ[key] = str(folder)
    os.environ["HMB_GRIPTAPE_STANDARD_LIBRARY_PATH"] = str(STANDARD)
    sys.path[:0] = [str(ROOT), str(ROOT / "resources/tests")]
    if use_standard:
        sys.path.insert(2, str(STANDARD))
        sys.path.append(str(STANDARD / ".venv/Lib/site-packages"))
    sys.dont_write_bytecode = True
    attempts = []
    local_socketpair_collisions = 0
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex
    original_create = socket.create_connection
    original_addrinfo = socket.getaddrinfo
    def allowed(address):
        host = address[0] if isinstance(address, tuple) else address
        port = address[1] if isinstance(address, tuple) and len(address) > 1 else None
        if port in _LIVE_SERVICE_PORTS or host is not None and str(host).lower() not in {"localhost", "127.0.0.1", "::1", "0.0.0.0"}:
            attempts.append("blocked_network")
            raise AssertionError("No live engine, Broker or external network in ModeHost")
    def connect(sock, address, *a, **k):
        nonlocal local_socketpair_collisions
        if (os.name == "nt" and isinstance(address, tuple) and len(address) == 2
                and address[0] in {"127.0.0.1", "::1"} and address[1] in _LIVE_SERVICE_PORTS):
            # Windows socketpair binds a private listener on port zero. Its
            # OS-assigned port can overlap a protected engine port on this PC.
            caller = sys._getframe(1)
            if caller.f_code is getattr(socket.socketpair, "__code__", None):
                listener = caller.f_locals.get("lsock")
                if (isinstance(listener, socket.socket) and caller.f_locals.get("csock") is sock
                        and listener.getsockname()[:2] == address
                        and listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN)):
                    local_socketpair_collisions += 1
                    return original_connect(sock, address, *a, **k)
        allowed(address)
        return original_connect(sock, address, *a, **k)
    def connect_ex(sock, address, *a, **k):
        allowed(address)
        return original_connect_ex(sock, address, *a, **k)
    def create(address, *a, **k):
        allowed(address)
        return original_create(address, *a, **k)
    def addrinfo(host, *a, **k):
        allowed(host)
        return original_addrinfo(host, *a, **k)
    error = None
    try:
        with mock.patch.object(socket.socket, "connect", connect), mock.patch.object(socket.socket, "connect_ex", connect_ex), mock.patch.object(socket, "create_connection", create), mock.patch.object(socket, "getaddrinfo", addrinfo):
            logging.disable(logging.CRITICAL)
            from griptape_nodes.retained_mode.engine import engine_scope
            with engine_scope() as engine:
                asyncio.run(exercise_flow(engine, phase, out))
                observed = {case["name"] for case in RESULTS[first_case:] if case["passed"]}
                missing = set(expected_cases) - observed
                assert not missing, (phase, "Expected SDK cases did not run", sorted(missing), sorted(observed))
    except BaseException as exc:
        error = exc
        raise
    finally:
        logging.shutdown()
        result = dict(schema="hmb-seedance-execution-mode-installed-sdk/v1", phase=phase,
            passed=error is None and not attempts and not ATTEMPTS, cases=RESULTS[first_case:], native_requests=REQUESTS,
            forbidden_execution_attempts=len(ATTEMPTS), external_or_live_socket_attempts=len(attempts),
            private_socketpairs_on_protected_ports=local_socketpair_collisions,
            provider_or_paid_calls=0, live_graph_actions=0,
            source_sha256={name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in PRODUCTS})
        (out / (phase + "-result.json")).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("save", "reopen"))
    parser.add_argument("--out", type=Path, default=ROOT / "reports/only-explicit-mode-local808-20261019/sdk/manual")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.phase:
        run_phase(args.phase, args.out.resolve())
        return
    source = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in PRODUCTS}
    results = []
    for phase in ("save", "reopen"):
        child = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--phase", phase, "--out", str(args.out.resolve())],
            cwd=ROOT, env=dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1"),
            capture_output=True, timeout=180)
        (args.out / (phase + "-stdout-stderr.txt")).write_bytes(child.stdout + child.stderr)
        if child.returncode:
            print((child.stdout + child.stderr).decode("utf-8", errors="replace"))
            raise SystemExit(child.returncode)
        results.append(json.loads((args.out / (phase + "-result.json")).read_text("utf-8")))
    after = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in PRODUCTS}
    summary = dict(schema="hmb-seedance-execution-mode-host-summary/v1", passed=all(r["passed"] for r in results) and source == after,
        source_stable=source == after, source_before=source, source_after=after, results=results,
        actual_cold_processes=2, scope="Real installed SDK native save and cold file-open; native mode/parameter/connection/StartFlow validation. No provider or current desktop graph.")
    (args.out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(dict(passed=summary["passed"], cases=sum(len(r["cases"]) for r in results), source_stable=source == after)))
    assert summary["passed"]


if __name__ == "__main__":
    main()
