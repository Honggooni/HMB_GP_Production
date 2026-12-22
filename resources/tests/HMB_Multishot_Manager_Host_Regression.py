"""Real installed-SDK DAG: one Prompt/Agent manager and five Generator intents.

The exact source snapshot, model call and video generation are deterministic
offline boundaries. Routing, registered ownership, Prompt document compilation,
native Agent processing, Generator entry points and host scheduling stay real.
No user graph, credentials, provider, Broker, DCC or render filesystem is used.
"""
from __future__ import annotations

import asyncio
from contextlib import ExitStack
from copy import deepcopy
import hashlib
import importlib.util
import inspect
import json
import logging
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(os.environ.get("HMB_MODE_TEST_LIBRARY_ROOT") or Path(__file__).resolve().parents[2]).resolve()
sys.path.insert(0, str(ROOT))
os.environ.setdefault("HMB_GRIPTAPE_STANDARD_LIBRARY_PATH", str(
    Path.home() / "Documents/GriptapeNodes/libraries/griptape-nodes-library-standard"))
try:
    HOST = importlib.util.find_spec("griptape_nodes.machines.parallel_resolution") is not None
except (ImportError, ModuleNotFoundError):
    HOST = False
if not HOST:
    print("HMB_MULTISHOT_MANAGER_HOST=SKIP (installed SDK required)")
    raise SystemExit(0)

CHANNEL = "11111111-1111-4111-8111-111111111111"
PUBLISHER = "22222222-2222-4222-8222-222222222222"
SHOTS = [dict(shot_uuid=f"33333333-3333-4333-8333-{i:012d}", number=i,
              name=f"e201s{i:03d}c001__", revision=1,
              selected_source_uids=[f"import:manager-image-{i}"]) for i in range(1, 6)]
PROJECT = {"project_id": "katuri8", "project_name": "까투리8"}


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def no_network(*args, **kwargs):
    raise AssertionError("Offline manager integration must not access transport or authorization.")


async def exercise(engine):
    from griptape_nodes.exe_types.node_types import NodeResolutionState
    from griptape_nodes.machines.dag_builder import DagBuilder
    from griptape_nodes.machines.parallel_resolution import ParallelResolutionMachine
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest, EnsureWorkflowAndFlowResultSuccess
    from griptape_nodes.retained_mode.events.connection_events import ListConnectionsForNodeRequest, ListConnectionsForNodeResultSuccess
    from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest, CreateConnectionResultSuccess
    from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
    import _hmb_shot_routing as routing
    import HMBImageAssetLibrary as image_module
    import HMBPromptLibrary as prompt_module
    import HMBAgentLibrary as agent_module
    import HMBFinishLookLibrary as finish_module
    import HMBSeedanceGeneration as seedance_module
    from griptape_nodes.node_library.library_registry import LibraryRegistry, LibrarySchema

    # Register the source-under-test classes through the real host library
    # registry. Canonical Prompt topology must not be faked by a lookup stub.
    schema = LibrarySchema.model_validate_json((ROOT / "griptape-nodes-library.json").read_text(encoding="utf-8"))
    library = LibraryRegistry.generate_new_library(schema)
    classes = {cls.__name__: cls for cls in (image_module.HMBImageAssetLibrary,
        prompt_module.HMBPromptLibrary, agent_module.HMBAgentLibrary, finish_module.HMBFinishLookLibrary, seedance_module.HMBSeedanceGeneration)}
    for definition in schema.nodes:
        cls = classes.get(definition.class_name)
        if cls is not None:
            library.register_lazy_node_type(definition.class_name, definition.metadata, lambda cls=cls: cls)

    engine.event_manager.initialize_queue()
    ensured = engine.handle_request(EnsureWorkflowAndFlowRequest(
        display_name="Offline manager integration", flow_name="OfflineMultishotManagers"))
    assert isinstance(ensured, EnsureWorkflowAndFlowResultSuccess), ensured
    flow = engine.flow_manager.get_flow_by_name(ensured.flow_name)
    events = []
    event_lock = threading.Lock()
    release = threading.Event()
    entered = threading.Event()
    native_mode = {"block": None, "fail": None, "parallel_probe": None}
    policy_observations = []
    executions = []
    model_owners = []
    finish_authored = {}
    finish_observations = []
    agent_receipts = {}
    finish_manager = None
    original_policy_readiness = agent_module.HMBAgentLibrary._hmb_web_rerender_policy_status

    def record(kind, number):
        with event_lock:
            events.append((kind, number, time.monotonic()))

    def register(node):
        node.metadata["library"] = schema.name
        node.metadata["node_type"] = type(node).__name__
        flow.add_node(node)
        if callable(getattr(engine.object_manager, "add_object_by_name_in", None)):
            workflow = engine.current_workflow()
            engine.object_manager.add_object_by_name_in(workflow, node.name, node)
            workflow.nodes.name_to_parent_flow_name[node.name] = flow.name
        else:
            engine.object_manager.add_object_by_name(node.name, node)
            engine.node_manager._name_to_parent_flow_name[node.name] = flow.name

    native_context = threading.local()
    native_states = []

    def process_owner(self, state, prompt, output_type):
        assert isinstance(state, native_module.AgentState)
        native_states.append(state)
        native_context.owner = self
        native_context.state = state
        try:
            return original_native_process(self, state, prompt, output_type)
        finally:
            native_context.owner = None
            native_context.state = None

    def test_model(_config):
        from pydantic_ai.models.test import TestModel
        number = native_context.owner._hmb_shot_subscription["shot_number"]
        return TestModel(custom_output_text=f"Exact final instruction for authored asset {number}.")

    def model_fixture(native_agent, prompt, **kwargs):
        self = native_context.owner
        number = self._hmb_shot_subscription["shot_number"]
        model_owners.append((number, self._hmb_shot_owner.name))
        executions.append(self)
        if self._hmb_rules_active and not self._hmb_policy_omitted:
            scopes = self.get_parameter_list_value("rulesets")
            private = [row for row in scopes if row.get("name") in self._hmb_ruleset_names]
            assert len(private) == 2 and all(len(row["rules"]) == 4 for row in private)
            assert self._hmb_ruleset_names[0] != self._hmb_ruleset_names[1]
            assert self._hmb_run_policy_applied is True
            runtime_private = [row for row in native_context.state.rulesets if row.get("name") in self._hmb_ruleset_names]
            assert runtime_private == private
            parts = prompt if isinstance(prompt, (list, tuple)) else (prompt,)
            text = [part for part in parts if isinstance(part, str)]
            assert sum(part.count(self._hmb_shot_source.machine) for part in text) == 1
            policy_observations.append({"shot": number, "policy_applied": True,
                "identity": deepcopy(self._hmb_policy_identity),
                "rule_hashes": [[hashlib.sha256(value.encode("utf-8")).hexdigest() for value in row["rules"]] for row in private]})
        record("model_started", number)
        if native_mode["parallel_probe"] is not None:
            # A 30 ms sleep measured host preparation speed, not concurrency.
            # Hold the first call until a second provider call really starts.
            probe = native_mode["parallel_probe"]
            with event_lock:
                if sum(kind == "model_started" for kind, _, _ in events) >= 2:
                    probe.set()
            assert probe.wait(4), "Distinct Shot provider calls did not overlap"
        if native_mode["block"] == number:
            entered.set()
            assert release.wait(5), "Offline model fixture was not released"
        time.sleep(0.03)
        if native_mode["fail"] == number:
            raise TimeoutError("PRIVATE_MODEL_FIXTURE_DETAILS")
        result = original_run_agent(native_agent, prompt, **kwargs)
        assert isinstance(result, native_module.AgentRunResult)
        assert result.output == f"Exact final instruction for authored asset {number}."
        assert result.new_messages()
        record("model_finished", number)
        return result

    async def generation_fixture(self):
        number = self._hmb_shot_channel_subscription()["shot_number"]
        if self.get_parameter_value("resume_generation_id"):
            record("retrieved", number)
            return
        if self._draft_final_requested():
            record("final", number)
            return
        params = self._get_parameters()
        assert params["prompt"] == f"Exact final instruction for authored asset {number}.", params["prompt"]
        assert params["resolution"] == "480p", params["resolution"]
        assert self.get_parameter_value("resolution") == "480p"
        assert self.get_parameter_value("prompt") != params["prompt"] or self._hmb_managed_agent_request
        self._assert_agent_result_available(params["prompt"], allow_resume=False)
        shot_record = self._hmb_managed_agent_request["record"]
        agent_receipts.setdefault(number, []).append((shot_record["result"]["run_id"],
                                                      shot_record["result"].get("reused_from_run_id")))
        assert shot_record["shot"]["shot_uuid"] == SHOTS[number - 1]["shot_uuid"]
        prepared = self._resolve_exact_shot_generation_inputs(params)
        assert prepared["reference_images"] == [f"https://fixture.invalid/manager-image-{number}.png"], prepared["reference_images"]
        assert not prepared["video_references"] and not prepared["reference_audio"]
        exact_finish = finish_manager._hmb_finish_look_shot_snapshot_for(
            channel_uuid=CHANNEL, shot_uuid=SHOTS[number - 1]["shot_uuid"])
        finish_observations.append((number, params["prompt"], prepared, exact_finish,
            finish_manager._hmb_shot_channel_subscription()))
        record("generation_finished", number)
        self._set_status_results(was_successful=True, result_details="Offline video boundary completed.")

    native_base = agent_module.HMBAgentLibrary.__mro__[1]
    native_module = inspect.getmodule(native_base)
    assert agent_module._BuiltinAgent is not None and native_module is not None
    from _hmb_native_agent.llm import runner as native_runner
    original_native_process = native_base._process
    original_run_agent = native_module.run_agent
    with ExitStack() as stack:
        # Registration/discovery is driven synchronously below. Only the
        # deferred timer is suppressed, never the router or retained edges.
        for name in ("schedule_post_registration_reconcile", "schedule_post_hydration_reconcile"):
            stack.enter_context(mock.patch.object(routing, name, lambda *a, **k: False))
        stack.enter_context(mock.patch.object(native_base, "_process", process_owner))
        stack.enter_context(mock.patch.object(native_runner, "build_model", test_model))
        stack.enter_context(mock.patch.object(native_module, "run_agent", model_fixture))
        stack.enter_context(mock.patch.object(native_module, "resolve_cloud_api_key", lambda: "offline-unused"))
        stack.enter_context(mock.patch.object(native_module, "require_model_invocation_sync", lambda *a, **k: None))
        stack.enter_context(mock.patch.object(agent_module.HMBAgentLibrary, "validate_before_node_run", lambda self: None))
        stack.enter_context(mock.patch.object(seedance_module.HMBSeedanceGeneration, "validate_before_node_run", lambda self: None))
        stack.enter_context(mock.patch.object(agent_module.HMBAgentLibrary, "_hmb_web_rerender_policy_status",
            lambda self, *a, **k: {"ready": True, "reason": "project_policy_pending", "policy_verified": False, "policy_status": "absent"}))
        stack.enter_context(mock.patch.object(agent_module._hmb, "_bootstrap_agent_policy_session", no_network))
        stack.enter_context(mock.patch.object(seedance_module.HMBSeedanceGeneration, "_process_generation", generation_fixture))
        stack.enter_context(mock.patch.object(seedance_module._HMBAIBrokerBridge, "account_snapshot", no_network))

        # Use one private catalog for both retained setup and DAG execution.
        catalog_root = Path.cwd() / "synthetic-projects"
        catalog_root.mkdir(parents=True, exist_ok=True)
        stack.enter_context(mock.patch.object(image_module, "DEFAULT_PROJECTS_ROOT", catalog_root))
        stack.enter_context(mock.patch.object(image_module, "PRODUCTION_PROJECTS_ROOT", catalog_root.as_posix()))
        source = image_module.HMBImageAssetLibrary(name="offline_manager_image")
        source._hmb_initial_catalog_scan_pending = False
        source._hmb_hydration_adopted = True
        # The current Prompt uses the exact scoped ImageAsset API, which reads
        # canonical authored state rather than the broad routing snapshot.
        # Author that real state as well as the media-free discovery fixture;
        # keep the scoped validation/materialization implementation unmocked.
        project_root = catalog_root / "Katuri8"
        project_root.mkdir(parents=True, exist_ok=True)
        (project_root / "hmb_image_assets.json").write_text('{"assets": []}', encoding="utf-8")
        from PIL import Image

        registered_fixture = {}
        for number in range(1, 6):
            path = project_root / f"manager-image-{number}.png"
            Image.new("RGB", (320, 320), (number, 20, 30)).save(path)
            registered_fixture[f"https://fixture.invalid/{path.name}"] = path

        def resolve_registered_fixture(value):
            path = registered_fixture.get(str(value))
            if path is None:
                raise ValueError("Only the current test fixture's images are registered.")
            return path

        stack.enter_context(mock.patch.object(image_module, "require_registered_shared_image", resolve_registered_fixture))
        source_state = image_module._select_catalog_project(
            image_module._load_project_catalog(project_root.parent, source._current_state()), project_root)
        # A bound Shot intentionally uses Reference to Video. Supply one
        # distinct synthetic URL record per Shot; no URL is fetched because
        # the existing native model/video boundaries remain offline fixtures.
        source_state["assets"] = [dict(
            asset_library_id=f"import:manager-image-{n}", source_uid=f"import:manager-image-{n}",
            source_kind="user", asset_id=f"manager-actor-{n}", image_name=f"Manager Actor {n}",
            path=f"https://fixture.invalid/manager-image-{n}.png", selected=True,
            selection_order=n, import_index=n, connected=True, registered=False,
            media_ref_kind="url") for n in range(1, 6)]
        source_state["shot_routing"].update(channel_uuid=CHANNEL,
            publisher_instance_uuid=PUBLISHER, generation=1,
            shots=deepcopy(SHOTS), active_shot_uuid=SHOTS[0]["shot_uuid"])
        # Match the real selection publication, including the native root and
        # ASSET_OUT projections. process() is intentionally an offline no-op
        # below, so a widget-only initial_setup write cannot publish them later.
        source._publish_state(source_state)
        snapshot = deepcopy(source._hmb_shot_routing_snapshot(CHANNEL, cached_only=True))
        catalog_document = dict(channel_uuid=CHANNEL, generation=1,
            shots=[{key: row[key] for key in ("shot_uuid", "number", "name", "revision")} for row in SHOTS])
        catalog = dict(schema="hmb-shot-routing-catalog", version=1, publisher_instance_uuid=PUBLISHER,
                       **catalog_document, metadata_sha256=digest(catalog_document))
        source._hmb_shot_routing_snapshot = lambda *a, **k: deepcopy(snapshot)
        source._hmb_shot_routing_catalog = lambda: deepcopy(catalog)
        source._hmb_project_identity = lambda: dict(PROJECT)
        source._hmb_shot_channel_subscription = lambda: dict(schema=routing.SUBSCRIPTION_SCHEMA, version=1,
            participant_kind="image_asset", enabled=True, channel_uuid=CHANNEL,
            shot_uuid=SHOTS[0]["shot_uuid"], shot_number=1, shot_name=SHOTS[0]["name"])
        source.process = lambda: None
        register(source)
        source.set_parameter_value("SHOT_ASSET_OUT", "offline-media-snapshot-token", initial_setup=True)
        source.parameter_output_values["SHOT_ASSET_OUT"] = "offline-media-snapshot-token"
        prompt = prompt_module.HMBPromptLibrary(name="offline_prompt_manager")
        register(prompt)
        prompt_state = prompt._current_state()
        prompt_state["multi_shot_enabled"] = True
        prompt_state["text"]["PRESERVED_TEXT"] = "Animate the authored asset in its own shot."
        prompt.set_parameter_value(prompt_module.WIDGET_PARAMETER_NAME, prompt_module._json_dumps(prompt_state), initial_setup=True)
        manager = agent_module.HMBAgentLibrary(name="offline_agent_manager")
        register(manager)
        assert manager.metadata["size"] == {"width": 720, "height": 1100}
        restored_size = {"width": 641, "height": 853}
        restored_manager = agent_module.HMBAgentLibrary(name="offline_saved_size_fixture", metadata={"size": deepcopy(restored_size)})
        assert restored_manager.metadata["size"] == restored_size
        finish_manager = finish_module.HMBFinishLookLibrary(name="offline_finish_manager")
        register(finish_manager)
        stack.enter_context(mock.patch.object(type(manager._model_access), "raise_if_selection_denied", lambda self: None))
        generators = []
        # Restore the five pre-manager identities before first reconciliation,
        # as a legacy workflow does. Fresh additional generators intentionally
        # start in Only mode and cannot claim an already bound channel.
        for number, shot in enumerate(SHOTS, 1):
            generator = seedance_module.HMBSeedanceGeneration(name=f"offline_managed_generator_{number}")
            for key, value in ((seedance_module.SHOT_CHANNEL_UUID_PARAMETER, CHANNEL),
                               (seedance_module.SHOT_UUID_PARAMETER, shot["shot_uuid"]),
                               (seedance_module.SHOT_NUMBER_PARAMETER, shot["number"]),
                               (seedance_module.SHOT_NAME_PARAMETER, shot["name"]),
                               (seedance_module.SHOT_SELECTOR_PARAMETER, shot["name"])):
                generator.set_parameter_value(key, value, initial_setup=True)
            generator.set_parameter_value("model_id", seedance_module.MODEL_NAME_SEEDANCE_2_5, initial_setup=True)
            generator.set_parameter_value("resolution", "480p", initial_setup=True)
            generator.set_parameter_value("draft_action", seedance_module.DRAFT_ACTION_OFF, initial_setup=True)
            register(generator)
            generators.append(generator)

        # Populate real manager catalogs before the explicit Agent opt-in.
        result = routing.reconcile_shot_routing(source, _allow_unready_cleanup=True)
        assert result["ok"], result
        widget = manager._hmb_widget_value(shot_catalog=catalog, shot_manager=True)
        manager.set_parameter_value(agent_module._AGENT_WIDGET_PARAMETER, widget)
        assert manager._hmb_shot_manager_enabled()
        # Read-only UI response clocks are not authoring commands. Exercise the
        # official native request lifecycle with an acknowledged client lease,
        # then select/edit each exact target using the latest per-target CAS.
        finish_ui_sequence = 0
        finish_ui_epoch = ""
        def set_finish_ui(value):
            result = engine.handle_request(SetParameterValueRequest(
                node_name=finish_manager.name, parameter_name=finish_module.WIDGET_PARAMETER_NAME,
                value=deepcopy(value), initial_setup=False))
            assert result.succeeded(), str(result.result_details)
            return deepcopy(finish_manager.get_parameter_value(finish_module.WIDGET_PARAMETER_NAME))
        def finish_ui_command(operation, value=None):
            nonlocal finish_ui_sequence, finish_ui_epoch
            finish_ui_sequence += 1
            value = deepcopy(finish_manager._widget_state if value is None else value)
            clock = deepcopy(finish_manager.get_parameter_value(finish_module.WIDGET_PARAMETER_NAME)[finish_module.UI_TRANSPORT_KEY])
            key = finish_manager._hmb_finish_key(value["shot"]["channel_uuid"], value["shot"]["shot_uuid"])
            request_id = f"offline-finish-{finish_ui_sequence}"
            value[finish_module.UI_TRANSPORT_KEY] = dict(
                schema=finish_module.UI_TRANSPORT_SCHEMA, version=1, operation=operation,
                session_id=clock["session_id"], base_revision=clock["revision"],
                base_target_revision=clock["target_revisions"][key], client_id="offline-combined-finish-ui",
                client_epoch=finish_ui_epoch, request_id=request_id, sequence=finish_ui_sequence)
            response = set_finish_ui(value)
            acknowledgement = response[finish_module.UI_TRANSPORT_KEY]
            assert acknowledgement["status"] == ("refreshed" if operation == "refresh" else "accepted"), acknowledgement
            assert acknowledgement["request_id"] == request_id and acknowledgement["sequence"] == finish_ui_sequence, acknowledgement
            assert acknowledgement["session_id"] == clock["session_id"], acknowledgement
            finish_ui_epoch = acknowledgement["client_epoch"]
            assert finish_ui_epoch
            return response
        finish_ui_command("refresh")
        for number, shot in enumerate(SHOTS, 1):
            finish_widget = deepcopy(finish_manager._widget_state)
            finish_widget["shot"] = {"channel_uuid": CHANNEL, **shot}
            finish_ui_command("select", finish_widget)
            assert finish_manager._widget_state["shot"]["shot_uuid"] == shot["shot_uuid"]
            finish_widget = deepcopy(finish_manager._widget_state)
            beauty = finish_widget["finish_look"]["beauty"]
            beauty.update(enabled=number % 2 == 1, brightness=1 + number / 10,
                saturation=number / 2, glow_width=number * 7, soften_shadows=number / 10)
            finish_authored[number] = deepcopy(finish_widget["finish_look"])
            finish_ui_command("edit", finish_widget)
        # Transport-free legacy nine-key native API remains compatible. Restore
        # the authored fifth document before the unchanged Generator assertions.
        legacy = deepcopy(finish_manager._widget_state)
        assert len(legacy) == 9 and finish_module.UI_TRANSPORT_KEY not in legacy
        legacy["finish_look"]["beauty"]["brightness"] = 1.4
        set_finish_ui(legacy)
        legacy_snapshot = finish_manager._hmb_finish_look_shot_snapshot_for(
            channel_uuid=CHANNEL, shot_uuid=SHOTS[4]["shot_uuid"])
        assert legacy_snapshot["finish_look_state"] == legacy["finish_look"]
        legacy["finish_look"] = deepcopy(finish_authored[5])
        set_finish_ui(legacy)
        assert finish_manager._hmb_finish_look_shot_snapshot_for(
            channel_uuid=CHANNEL, shot_uuid=SHOTS[4]["shot_uuid"])["finish_look_state"] == finish_authored[5]
        finish_widget = deepcopy(finish_manager._widget_state)
        finish_widget["shot"] = {"channel_uuid": CHANNEL, **SHOTS[0]}
        finish_ui_command("select", finish_widget)
        assert finish_manager._last_valid_state == finish_authored[1]
        print("PASS actual SDK Finish refresh/select/edit lease+CAS authors five exact documents; legacy nine-key native API remains compatible")
        result = routing.reconcile_shot_routing(source, _allow_unready_cleanup=True)
        assert result["ok"], result
        for node in [source, prompt, manager, *generators]:
            routing._mark_authoritative(node)
        assert prompt._hmb_shot_manager_enabled()
        assert len(prompt._hmb_prompt_shot_subscriptions()) == 5
        assert len(manager._hmb_agent_shot_subscriptions()) == 5
        result = engine.handle_request(ListConnectionsForNodeRequest(node_name=manager.name))
        assert isinstance(result, ListConnectionsForNodeResultSuccess)
        assert sum(edge.target_parameter_name == "SHOT_PROMPT_IN" for edge in result.incoming_connections) == 1
        for generator, shot in zip(generators, SHOTS):
            assert generator._shot_identity()["shot_uuid"] == shot["shot_uuid"]
            assert generator._manual_agent_prompt_source() is manager
        print("PASS new Agent default size reserves header/rows/body; saved size preserved; one Finish manager owns five distinct Beauty documents")

        # The official SDK root holds five lightweight rows and exactly one
        # native Agent body. Selecting row3 moves the same element objects/IDs.
        body = list(manager._hmb_native_editor_elements)
        body_identity = [(id(item), item.element_id) for item in body]
        assert body and len({identity for identity, _ in body_identity}) == len(body)
        manager.set_parameter_value(agent_module._AGENT_WIDGET_PARAMETER,
            manager._hmb_widget_value(shot={"channel_uuid": CHANNEL, **SHOTS[2]}, shot_catalog=catalog, shot_manager=True))
        root_children = list(manager.root_ui_element.children)
        row3 = manager.get_parameter_by_name(agent_module._AGENT_SHOT_ROW_PREFIX + "3")
        row4 = manager.get_parameter_by_name(agent_module._AGENT_SHOT_ROW_PREFIX + "4")
        start = root_children.index(row3) + 1
        assert root_children[start:start + len(body)] == body and root_children[start + len(body)] is row4
        assert all(sum(item is element for item in root_children) == 1 for element in body)
        visible = {str(item.name): bool(item.ui_options.get("hide", False)) for item in body}
        collapsed = deepcopy(manager.get_parameter_value(agent_module._AGENT_WIDGET_PARAMETER))
        collapsed["shot_editor_expanded"] = False
        manager.set_parameter_value(agent_module._AGENT_WIDGET_PARAMETER, collapsed)
        assert {str(item.name): bool(item.ui_options.get("hide", False)) for item in body} == visible
        assert manager.get_parameter_value(row3.name)["expanded"]
        assert manager.get_parameter_value(agent_module._AGENT_WIDGET_PARAMETER)["shot_editor_expanded"]
        collapsed["shot_editor_expanded"] = True
        manager.set_parameter_value(agent_module._AGENT_WIDGET_PARAMETER, collapsed)
        assert {str(item.name): bool(item.ui_options.get("hide", False)) for item in body} == visible
        assert [(id(item), item.element_id) for item in manager._hmb_native_editor_elements] == body_identity
        with mock.patch.object(manager, "reorder_elements", wraps=manager.reorder_elements) as reorder:
            for _ in range(100):
                manager._hmb_layout_shot_editor()
            assert reorder.call_count == 0
        # Recovery only republishes a canonical row ACK. Inactive target2
        # must not move the active editor3, overwrite inputs or start a worker.
        before_refresh = deepcopy(manager.get_parameter_value(agent_module._AGENT_WIDGET_PARAMETER))
        before_prompt = manager.get_parameter_value("prompt")
        row2 = manager.get_parameter_by_name(agent_module._AGENT_SHOT_ROW_PREFIX + "2")
        manager._hmb_handle_row_action(row2, {"shot": {"channel_uuid": CHANNEL, **SHOTS[1]},
            "action": {"kind": "refresh", "request_id": "a" * 32}})
        assert manager.get_parameter_value(agent_module._AGENT_WIDGET_PARAMETER) == before_refresh
        assert manager.get_parameter_value("prompt") == before_prompt and not manager._hmb_shot_workers
        refreshed = manager.get_parameter_value(row2.name)
        assert refreshed["request_id"] == "a" * 32 and not refreshed["selected"]
        current = prompt._current_state()
        first = current["shot"]
        scope = {"channel_uuid": CHANNEL, "shot_uuid": first["shot_uuid"]}
        # Two busy Generators lock only their own rows. Releasing one owner
        # must leave the other lock intact.
        scopes = [{"channel_uuid": CHANNEL, "shot_uuid": shot["shot_uuid"]} for shot in SHOTS]
        from types import SimpleNamespace
        from _hmb_flow_map import flow_map_response
        map_session = SimpleNamespace(flow_map_ids={})
        def map_locks():
            snapshot = flow_map_response(flow, map_session, {})["snapshot"]
            assert {r["uuid"] for r in snapshot["shots"]} == {s["shot_uuid"] for s in scopes}
            return {r["uuid"] for r in snapshot["shots"] if r["busy"]}
        assert not map_locks()
        try:
            for i in (3, 4):
                routing.set_shot_edit_lock(generators[i], scopes[i])
            assert {lock["shot_uuid"] for lock in routing.shot_edit_locks(prompt)} == {
                scopes[3]["shot_uuid"], scopes[4]["shot_uuid"]}
            assert map_locks() == {scopes[3]["shot_uuid"], scopes[4]["shot_uuid"]}
            for free in scopes[:3]:
                routing.assert_shot_editable(prompt, free["channel_uuid"], free["shot_uuid"])
            routing.set_shot_edit_lock(generators[4], None)
            assert routing.shot_edit_locks(prompt) == [scopes[3]]
            assert map_locks() == {scopes[3]["shot_uuid"]}
        finally:
            for i in (3, 4):
                routing.set_shot_edit_lock(generators[i], None)
        assert not map_locks()
        with mock.patch.object(routing, "publish_source_widget_view", wraps=routing.publish_source_widget_view) as publish:
            routing.set_shot_edit_lock(generators[0], scope)
            prompt_events = [call.args[-1] for call in publish.call_args_list if call.args[0] is prompt]
            assert len(prompt_events) == 1, "Mounted Prompt needs one real SDK value event per lock transition"
            packet = json.loads(prompt_events[0])
            assert packet["schema"] == "hmb-prompt-shot-status" and packet["status"]["shot_edit_locks"] == [scope]
            assert packet["document"]["shot"]["shot_uuid"] == first["shot_uuid"]
            assert json.loads(prompt.get_parameter_value(prompt_module.WIDGET_PARAMETER_NAME)) == packet["document"]
            prompt._hmb_shot_edit_locks_changed()
            assert sum(call.args[0] is prompt for call in publish.call_args_list) == 1
        try:
            row = manager.get_parameter_value(agent_module._AGENT_SHOT_ROW_PREFIX + str(first["number"]))
            assert row["shot_edit_locks"] == [scope] and not row["stage_completed"]
            widget = prompt.get_parameter_by_name(prompt_module.WIDGET_PARAMETER_NAME)
            assert widget.ui_options["shot_edit_locks"] == [scope]
            attempted = deepcopy(current)
            attempted["text"]["SCENE_CONTEXT"] = "Locked text must never reach the Agent."
            attempted[prompt_module.UI_EDIT_REVISION_KEY] += 1
            try:
                prompt.set_parameter_value(prompt_module.WIDGET_PARAMETER_NAME, prompt_module._json_dumps(attempted))
            except ValueError:
                pass
            else:
                raise AssertionError("Locked active Prompt accepted an authored edit.")
            assert prompt._current_state()["text"] == current["text"]
            other = next(item for item in prompt_module._verified_prompt_shot_catalog(current)
                         if item["shot_uuid"] != first["shot_uuid"])
            other_page = prompt_module._select_prompt_shot_document(deepcopy(current), other)
            other_page[prompt_module.UI_EDIT_REVISION_KEY] = current[prompt_module.UI_EDIT_REVISION_KEY] + 1
            other_page[prompt_module.SOURCE_SYNC_REVISION_KEY] = current[prompt_module.SOURCE_SYNC_REVISION_KEY]
            prompt.set_parameter_value(prompt_module.WIDGET_PARAMETER_NAME, prompt_module._json_dumps(other_page))
            assert prompt._current_state()["shot"]["shot_uuid"] == other["shot_uuid"]
            other_page = prompt._current_state()
            first_key = prompt_module._prompt_document_key(first)
            archived = json.loads(other_page["shot_documents"][first_key])
            archived["text"]["SCENE_CONTEXT"] = "Tampered dormant locked Shot."
            other_page["shot_documents"][first_key] = json.dumps(archived)
            try:
                prompt._hmb_check_locked_prompt_documents(other_page)
            except ValueError:
                pass
            else:
                raise AssertionError("Nested Prompt document bypassed its Shot lock.")
            manager.set_parameter_value(agent_module._AGENT_WIDGET_PARAMETER,
                manager._hmb_widget_value(shot=first, shot_catalog=catalog))
            try:
                manager.set_parameter_value("additional_context", "Locked mutation")
            except ValueError:
                pass
            else:
                raise AssertionError("Locked native Agent accepted a setting edit.")
            manager.set_parameter_value(agent_module._AGENT_WIDGET_PARAMETER,
                manager._hmb_widget_value(shot=other, shot_catalog=catalog))
            saved_context = manager.get_parameter_value("additional_context")
            manager.set_parameter_value("additional_context", "Other Shot is editable")
            assert manager.get_parameter_value("additional_context") == "Other Shot is editable"
            manager.set_parameter_value("additional_context", saved_context)
        finally:
            routing.set_shot_edit_lock(generators[0], None)
        assert not prompt.get_parameter_by_name(prompt_module.WIDGET_PARAMETER_NAME).ui_options["shot_edit_locks"]
        current[prompt_module.UI_EDIT_REVISION_KEY] = prompt._current_state()[prompt_module.UI_EDIT_REVISION_KEY] + 1
        prompt.set_parameter_value(prompt_module.WIDGET_PARAMETER_NAME, prompt_module._json_dumps(current))
        manager.set_parameter_value(agent_module._AGENT_WIDGET_PARAMETER, before_refresh)
        print("PASS registered Generator lease protects exact active and archived Prompt and Agent settings; other Shot stays editable")
        print("PASS native SDK accordion row3/body/row4 order; original IDs, hide restoration, 100 unchanged layouts reorder zero")

        async def resolve(targets):
            workflow = engine.current_workflow() if callable(getattr(engine, "current_workflow", None)) else None
            dag = (DagBuilder(connections=engine.flow_manager.get_connections())
                   if "connections" in inspect.signature(DagBuilder).parameters else DagBuilder(engine=engine))
            for node in targets:
                node.prepare_to_run_again()
                dag.add_node_with_dependencies(node, node.name)
            participants = [node.node_reference for node in dag.node_to_reference.values()]
            options = {"workflow": workflow} if "workflow" in inspect.signature(ParallelResolutionMachine).parameters else {}
            machine = ParallelResolutionMachine(flow.name, max_nodes_in_parallel=5, dag_builder=dag, engine=engine, **options)
            await asyncio.wait_for(machine.resolve_node(), timeout=15)
            assert machine.is_complete() and not machine.is_errored(), machine.get_error_message()
            return participants

        # Only the physically connected receiver may acknowledge the latest issued Shot document.
        identity = dict(channel_uuid=CHANNEL, shot_uuid=SHOTS[2]["shot_uuid"])
        verified_prompt = f"{CHANNEL}/{identity['shot_uuid']}"
        def image_render_badges():
            return routing.source_shot_status_fields(source, source._current_state(), require_render=True)["verified_shots"]

        assert image_render_badges() == [], "Opening and linking the Shot graph must not mark source reads."
        selected_finish = finish_manager._widget_state["shot"]
        finish_manager._hmb_source_checks = {}
        finish_manager.process()
        assert not finish_manager._hmb_source_checks
        finish_snapshot = finish_manager._hmb_finish_look_shot_snapshot_for(
            channel_uuid=CHANNEL, shot_uuid=selected_finish["shot_uuid"])
        finish_link = routing.shot_receiver_link(finish_manager, generators[2])
        finish_manager._hmb_confirm_finish_shot_read({**finish_snapshot, "state_sha256": "0" * 64},
                                                     receiver=generators[2], link=finish_link)
        assert not finish_manager._hmb_source_checks
        prompt._hmb_set_prompt_completion([verified_prompt], False)
        delivered = prompt._hmb_prompt_document_for_agent_run(**identity)
        assert verified_prompt not in prompt._hmb_completed_prompt_shots
        wrong_agent = mock.Mock()
        wrong_agent._hmb_manager_prompt_owner.return_value = prompt
        assert not prompt._hmb_ack_agent_shot_document(agent=wrong_agent, document=delivered, **identity)
        assert not prompt._hmb_ack_agent_shot_document(agent=manager, document=deepcopy(delivered), **identity)
        assert prompt._hmb_ack_agent_shot_document(agent=manager, document=delivered, **identity)
        assert verified_prompt in prompt._hmb_completed_prompt_shots
        assert image_render_badges() == [], "An independent Prompt/Agent receipt cannot authorize render badges."
        prompt._hmb_set_prompt_completion([verified_prompt], False)
        assert not prompt._hmb_ack_agent_shot_document(agent=manager, document=delivered, **identity)

        # Simulate Run immediately after a range selection without relying on clock timing.
        prompt._sync_prompt_output_now()
        saved = prompt._current_state()
        active = dict(channel_uuid=CHANNEL, shot_uuid=saved["shot"]["shot_uuid"])
        active_key = prompt_module._prompt_document_key(saved["shot"])
        loop = asyncio.get_running_loop()
        schedule = loop.call_soon_threadsafe

        def queued_edit(state):
            callbacks = []

            def enqueue(callback, *args, **kwargs):
                if getattr(callback, "__name__", "") == "run_sync":
                    callbacks.append(callback)
                else:
                    return schedule(callback, *args, **kwargs)

            state[prompt_module.UI_EDIT_REVISION_KEY] = prompt._current_state()[prompt_module.UI_EDIT_REVISION_KEY] + 1
            with mock.patch.object(loop, "call_soon_threadsafe", enqueue):
                prompt.set_parameter_value(prompt_module.WIDGET_PARAMETER_NAME, prompt_module._json_dumps(state))
            assert len(callbacks) == 1
            return callbacks[0]

        packet = deepcopy(saved)
        packet["images"][0].update(color_picks=["Red"], binding_video_slots=[1], marker_video=1,
            frame_range_intent={"version": 1, "enabled": True, "start_frame": 0, "end_frame": 120,
                "ranges": [{"start": 1, "end": 11}, {"start": 13, "end": 13}], "selected_index": 1})
        queued_edit(packet)()
        packet = prompt._current_state()
        packet["images"][0]["frame_range_intent"]["selected_index"] = 0
        pending = queued_edit(packet)
        receipt = prompt._hmb_prompt_document_for_agent_run(**active)
        pending()
        assert prompt._hmb_ack_agent_shot_document(agent=manager, document=receipt, **active), "Queued edit revoked its own receipt"
        print("PASS queued Prompt range selection keeps the immediate Agent receipt")

        # A visible Shot's pending Picker must not block a different requested Shot.
        assert manager._hmb_managed_prompt_input_digest(prompt, **active)
        sibling = next(scope for scope in scopes if scope != active)
        previous_sibling = prompt._hmb_prompt_document_for_agent_run(**sibling)
        sibling_digest = manager._hmb_managed_prompt_input_digest(prompt, **sibling)
        assert previous_sibling and sibling_digest
        packet = prompt._current_state()
        packet["text"]["PROJECT_STYLE_LOOK"] = "Next visible edit"
        pending = queued_edit(packet)
        # Check in the same host turn. The cached view still contains the
        # previous text, but Generator must no longer accept its receipt.
        assert not manager._hmb_managed_prompt_input_digest(prompt, **active)
        assert not prompt._hmb_ack_agent_shot_document(agent=manager, document=receipt, **active)
        assert manager._hmb_managed_prompt_input_digest(prompt, **sibling) == sibling_digest
        picker = mock.Mock(spec=["_hmb_shot_routing_snapshot"])
        picker._hmb_shot_routing_snapshot.side_effect = ValueError("VideoPicker automatic Shot route is incomplete.")
        original_routes = type(prompt)._apply_exact_shot_routes

        def pending_picker(node, state, **kwargs):
            if prompt_module._prompt_document_key(state["shot"]) == active_key:
                kwargs["picker_source_node"] = picker
            return original_routes(node, state, **kwargs)

        with mock.patch.object(type(prompt), "_apply_exact_shot_routes", pending_picker):
            sibling_receipt = prompt._hmb_prompt_document_for_agent_run(**sibling)
            pending()
            assert picker._hmb_shot_routing_snapshot.called
            assert "Next visible edit" not in sibling_receipt["machine_prompt"]
            assert prompt._hmb_ack_agent_shot_document(agent=manager, document=sibling_receipt, **sibling)
        prompt._sync_prompt_output_now()
        assert not prompt._hmb_ack_agent_shot_document(agent=manager, document=receipt, **active)
        prompt._hmb_set_prompt_completion([active_key, prompt_module._prompt_document_key(sibling)], False)
        saved[prompt_module.SOURCE_SYNC_REVISION_KEY] = prompt._current_state()[prompt_module.SOURCE_SYNC_REVISION_KEY]
        queued_edit(saved)()
        print("PASS pending Picker on visible Shot leaves sibling receipt valid; later edits revoke old receipts")

        # One selected Generator invokes exactly one model although the shared
        # manager declares five available Shots.
        participants = await resolve([generators[2]])
        assert image_render_badges() == [identity], "Only the selected Generator may authorize its Shot badge."
        assert (CHANNEL, identity["shot_uuid"]) in finish_manager._hmb_source_checks
        assert sum(node is manager for node in participants) == 1, [node.name for node in participants]
        assert [number for kind, number, _ in events if kind == "model_started"] == [3], (events,
            {key: generators[2].parameter_output_values.get(key) for key in ("was_successful", "result_details", "generation_status")},
            manager._hmb_shot_run_status)
        assert [number for kind, number, _ in events if kind == "generation_finished"] == [3], (events,
            {key: generators[2].parameter_output_values.get(key) for key in ("was_successful", "result_details", "generation_status")})
        assert manager.get_parameter_value(agent_module._AGENT_SHOT_ROW_PREFIX + "3")["stage_completed"]
        assert not manager.get_parameter_value(agent_module._AGENT_SHOT_ROW_PREFIX + "2")["stage_completed"]
        from HMBAnalysisAgent import _notify_prompt_media_changed
        verified_prompt = f"{CHANNEL}/{SHOTS[2]['shot_uuid']}"
        assert verified_prompt in prompt._hmb_completed_prompt_shots
        _notify_prompt_media_changed(prompt, CHANNEL, SHOTS[2]["shot_uuid"], changed_role="after")
        assert verified_prompt in prompt._hmb_completed_prompt_shots
        assert not manager.get_parameter_value(agent_module._AGENT_SHOT_ROW_PREFIX + "3")["stage_completed"]
        _notify_prompt_media_changed(prompt, CHANNEL, SHOTS[2]["shot_uuid"], changed_role="before")
        assert verified_prompt not in prompt._hmb_completed_prompt_shots
        for number, literal, prepared, exact_finish, visible in finish_observations:
            assert prepared["prompt"] == literal, ("literal_prompt", prepared["prompt"], literal)
            assert exact_finish["finish_look_state"] == finish_authored[number], ("finish_state", number, exact_finish["finish_look_state"], finish_authored[number])
            assert prepared["_hmb_finish_look_out"] == finish_module.compile_finish_look_prompt(finish_authored[number]), ("finish_prose", number, prepared["_hmb_finish_look_out"], finish_module.compile_finish_look_prompt(finish_authored[number]))
            assert visible["shot_uuid"] == SHOTS[0]["shot_uuid"], ("finish_ui", visible)
        events.clear()

        # Source/Prompt/manager are shared SDK dependencies, not five visible
        # model nodes. Each Generator independently pulls its frozen Shot.
        native_mode["parallel_probe"] = threading.Event()
        try:
            await resolve(generators)
        finally:
            native_mode["parallel_probe"] = None
        assert sorted(number for kind, number, _ in events if kind == "model_started") == [1, 2, 4, 5], events
        first_third, next_third = agent_receipts[3]
        assert next_third[0] != first_third[0] and next_third[1] == first_third[0]
        assert sorted(number for kind, number, _ in events if kind == "generation_finished") == [1, 2, 3, 4, 5], events
        started = sorted(at for kind, _, at in events if kind == "model_started")
        first_finished = min(at for kind, _, at in events if kind == "model_finished")
        assert started[1] < first_finished, "The manager serialized distinct Shot model calls."
        assert all(generator.get_parameter_value("resolution") == "480p" for generator in generators)
        assert all(generator.state == NodeResolutionState.RESOLVED for generator in generators)
        assert all(state.to_wire()["format"] == "pydantic_ai_agent" for state in native_states)
        assert all(state.messages for state in native_states)
        events.clear()

        # One Agent retains native ParameterList/schema settings per Shot.
        # The five row controls move this one native body; there is no Only view.
        manager.set_parameter_value(agent_module._AGENT_WIDGET_PARAMETER,
            manager._hmb_widget_value(shot={"channel_uuid": CHANNEL, **SHOTS[3]}, shot_catalog=catalog, shot_manager=True))
        fourth_rule = manager.get_parameter_by_name("rulesets").add_child_parameter()
        fourth_tool = manager.get_parameter_by_name("tools").add_child_parameter()
        manager.set_parameter_value(fourth_rule.name, "FOURTH_SHOT_RULE")
        assert not manager.get_parameter_value(agent_module._AGENT_SHOT_ROW_PREFIX + "4")["stage_completed"]
        assert manager.get_parameter_value(agent_module._AGENT_SHOT_ROW_PREFIX + "3")["stage_completed"]
        manager.set_parameter_value(fourth_tool.name, {"name": "Fourth fixture tool", "configuration": {"value": 0}})
        fourth_schema = {"type": "object", "properties": {"fourth": {"type": "string"}}}
        manager.set_parameter_value("output_schema", deepcopy(fourth_schema))
        manager.set_parameter_value(agent_module._AGENT_WIDGET_PARAMETER,
            manager._hmb_widget_value(shot={"channel_uuid": CHANNEL, **SHOTS[4]}, shot_catalog=catalog, shot_manager=True))
        assert manager.get_parameter_list_value("rulesets") == []
        assert manager.get_parameter_list_value("tools") == []
        fifth_rule = manager.get_parameter_by_name("rulesets").add_child_parameter()
        fifth_tool = manager.get_parameter_by_name("tools").add_child_parameter()
        manager.set_parameter_value(fifth_rule.name, "FIFTH_SHOT_RULE")
        manager.set_parameter_value(fifth_tool.name, {"name": "Fifth fixture tool", "configuration": {"value": False}})
        fifth_schema = {"type": "object", "properties": {"fifth": {"type": "number"}}}
        manager.set_parameter_value("output_schema", deepcopy(fifth_schema))
        manager.set_parameter_value(agent_module._AGENT_WIDGET_PARAMETER,
            manager._hmb_widget_value(shot={"channel_uuid": CHANNEL, **SHOTS[3]}, shot_catalog=catalog, shot_manager=True))
        assert manager.get_parameter_list_value("rulesets") == ["FOURTH_SHOT_RULE"]
        assert manager.get_parameter_list_value("tools") == [{"name": "Fourth fixture tool", "configuration": {"value": 0}}]
        assert manager.get_parameter_value("output_schema") == fourth_schema
        manager.set_parameter_value(agent_module._AGENT_WIDGET_PARAMETER,
            manager._hmb_widget_value(shot={"channel_uuid": CHANNEL, **SHOTS[4]}, shot_catalog=catalog, shot_manager=True))
        assert manager.get_parameter_list_value("rulesets") == ["FIFTH_SHOT_RULE"]
        assert manager.get_parameter_list_value("tools") == [{"name": "Fifth fixture tool", "configuration": {"value": False}}]
        assert manager.get_parameter_value("output_schema") == fifth_schema
        assert all(generator._manual_agent_prompt_source() is manager for generator in generators)
        events.clear()

        # Identical authored inputs get a new intent backed by the same Agent receipt.
        # Resume and Draft Final skip the Agent stage entirely.
        await resolve([generators[0]])
        assert [kind for kind, _, _ in events] == ["generation_finished"], events
        assert agent_receipts[1][-1][1] == agent_receipts[1][0][0]
        assert agent_receipts[1][-1][0] != agent_receipts[1][0][0]
        events.clear()
        generators[0].set_parameter_value("resume_generation_id", "job-" + "a" * 32, initial_setup=True)
        await resolve([generators[0]])
        assert [kind for kind, _, _ in events] == ["retrieved"], events
        events.clear()
        generators[0].set_parameter_value("resume_generation_id", "", initial_setup=True)
        with mock.patch.object(generators[0], "_draft_final_requested", return_value=True):
            await resolve([generators[0]])
        assert [kind for kind, _, _ in events] == ["final"], events
        events.clear()

        # A failed one-shot request cannot consume a previous successful text
        # or abort another Generator that shares the manager.
        manager.set_parameter_value(agent_module._AGENT_WIDGET_PARAMETER,
            manager._hmb_widget_value(shot={"channel_uuid": CHANNEL, **SHOTS[0]}, shot_catalog=catalog, shot_manager=True))
        manager.set_parameter_value("additional_context", "Changed Shot 1 instructions before failure")
        native_mode["fail"] = 1
        await resolve(generators[:2])
        assert [n for kind, n, _ in events if kind == "generation_finished"] == [2], events
        assert generators[0].parameter_output_values.get("was_successful") is False
        assert not routing.shot_edit_locks(source), "A pre-submit Agent failure must release its Shot"
        assert "PRIVATE_MODEL_FIXTURE_DETAILS" not in str(generators[0].parameter_output_values)
        assert manager._hmb_agent_shot_result(channel_uuid=CHANNEL, shot_uuid=SHOTS[0]["shot_uuid"]) == {}
        events.clear()
        native_mode["fail"] = None

        # An editor switch while two requests are running cannot change their
        # frozen subscriptions or turn cancel-one into cancel-all.
        native_mode["block"] = 1
        first = asyncio.create_task(generators[0].aprocess())
        second = asyncio.create_task(generators[1].aprocess())
        deadline = time.monotonic() + 5
        while not entered.is_set() and time.monotonic() < deadline:
            await asyncio.sleep(0.005)
        assert entered.is_set(), "Selected worker did not enter its model boundary"
        locked = {"channel_uuid": CHANNEL, "shot_uuid": SHOTS[0]["shot_uuid"]}
        assert locked in routing.shot_edit_locks(source)
        if callable(getattr(engine, "open_workflow", None)):
            # Tab B can be active when tab A's worker completes. Use the same
            # node and flow names in B, as happens on reopening a saved copy.
            entry = engine.workflow_registry.register_unsaved("Shot lock isolation", listed=False)
            open_workflows = engine._open_workflows
            if hasattr(open_workflows, "_allow_several_open"):
                # SDK 0.104 exposes concurrent workflow tabs through its test seam.
                with mock.patch.object(open_workflows, "_allow_several_open", True):
                    sibling_workflow = engine.open_workflow(entry.workflow_id)
            else:
                sibling_workflow = engine.open_workflow(entry.workflow_id)
            with engine.bind_workflow(sibling_workflow):
                other_flow = engine.handle_request(EnsureWorkflowAndFlowRequest(flow_name=flow.name))
                assert other_flow.succeeded(), other_flow
                other_node = agent_module.DataNode(name=source.name)
                engine.flow_manager.get_flow_by_name(flow.name).add_node(other_node)
                engine.object_manager.add_object_by_name_in(sibling_workflow, other_node.name, other_node)
                sibling_workflow.nodes.name_to_parent_flow_name[other_node.name] = flow.name
                assert routing.shot_edit_locks(other_node) == []
                assert locked in routing.shot_edit_locks(source)
                assert engine.current_workflow() is sibling_workflow
        gen = generators[0]
        widget = gen.get_parameter_value(seedance_module.SEEDANCE_SHOT_WIDGET_PARAMETER)
        assert locked in widget["shot_edit_locks"] and "duration" in widget["shot_edit_fields"]
        assert set(widget["shot_edit_fields"]).isdisjoint({
            seedance_module.SEEDANCE_SHOT_WIDGET_PARAMETER, seedance_module.SEEDANCE_REFRESH_COMMAND_PARAMETER,
            "generation_refresh", "generation_status", "provider_response"})
        old_ratio = gen.get_parameter_value("ratio")
        try:
            gen.set_parameter_value("ratio", "1:1" if old_ratio != "1:1" else "16:9")
        except ValueError as exc:
            assert "Generator" in str(exc)
        else:
            raise AssertionError("An in-flight Shot accepted a Generator setting edit")
        assert gen.get_parameter_value("ratio") == old_ratio
        selection = {**widget, "shot": {"channel_uuid": "", "shot_uuid": ""},
            "selection_request": {"schema": seedance_module.SEEDANCE_MODE_SELECTION_SCHEMA, "version": 1,
                "expected_revision": widget["execution_mode_revision"],
                "expected_instance": widget["execution_mode_instance"], "mode": "only"}}
        try:
            gen.set_parameter_value(seedance_module.SEEDANCE_SHOT_WIDGET_PARAMETER, selection)
        except ValueError as exc:
            assert "Generator" in str(exc)
        else:
            raise AssertionError("An in-flight Shot accepted reassignment")
        assert gen.get_parameter_value(seedance_module.SEEDANCE_SHOT_WIDGET_PARAMETER)["shot"] == widget["shot"]
        routing.assert_shot_editable(generators[3], CHANNEL, SHOTS[3]["shot_uuid"])
        assert not generators[3].get_parameter_value(seedance_module.SEEDANCE_SHOT_WIDGET_PARAMETER)["shot_edit_fields"]
        manager.set_parameter_value(agent_module._AGENT_WIDGET_PARAMETER,
            manager._hmb_widget_value(shot={"channel_uuid": CHANNEL, **SHOTS[3]}, shot_catalog=catalog, shot_manager=True))
        state = prompt._current_state()
        state["shot"] = {"channel_uuid": CHANNEL, **SHOTS[4]}
        state[prompt_module.UI_EDIT_REVISION_KEY] += 1
        prompt.set_parameter_value(prompt_module.WIDGET_PARAMETER_NAME, prompt_module._json_dumps(state))
        worker = manager._hmb_shot_workers[manager._hmb_slot_key(CHANNEL, SHOTS[0]["shot_uuid"])]
        assert worker._hmb_shot_subscription["shot_number"] == 1
        assert prompt._hmb_shot_channel_subscription()["shot_number"] == 5
        assert manager._hmb_shot_channel_subscription()["shot_number"] == 4
        generators[0].request_cancellation()
        release.set()
        outcomes = await asyncio.wait_for(asyncio.gather(first, second, return_exceptions=True), timeout=10)
        assert isinstance(outcomes[0], asyncio.CancelledError), outcomes
        assert outcomes[1] is None, outcomes
        assert locked not in routing.shot_edit_locks(source)
        assert [n for kind, n, _ in events if kind == "generation_finished"] == [2], events
        generators[0].clear_cancellation()
        native_mode["block"] = None
        assert not manager._hmb_shot_workers
        events.clear()

        # Verify the new per-Shot facade with the exact signed v7 DAT. Seed an
        # isolated authorized session offline; no auth endpoint is contacted.
        sys.path.insert(0, str(Path(__file__).parent))
        from _hmb_bundled_policy_session import install_bundled_policy_session
        install_bundled_policy_session(agent_module._hmb)
        policy_payload = agent_module._hmb._load_agent_rule_payload()
        assert policy_payload["final_policy_version"] == agent_module._hmb._validate_agent_policy_payload(
            agent_module._hmb._decode_signed_agent_policy_envelope(
                agent_module._hmb._read_agent_policy_envelope()))["final_policy_version"]
        PROJECT.update(project_id="superwings12", project_name="슈퍼윙즈12")
        project_root = catalog_root / "superwings12"
        project_root.mkdir(parents=True, exist_ok=True)
        (project_root / "hmb_image_assets.json").write_text('{"assets": []}', encoding="utf-8")
        authored_routing = deepcopy(source._current_state()["shot_routing"])
        authored_images = deepcopy(source._current_state()["assets"])
        # This project was created after the session's first catalog read.
        # Discover it through the same explicit refresh used by the widget.
        source_state = image_module._select_catalog_project(
            image_module._load_project_catalog(project_root.parent, source._current_state(), use_shared_cache=False), project_root)
        source_state["assets"] = authored_images
        source_state["shot_routing"] = dict(authored_routing, generation=2)
        source._publish_state(source_state)
        snapshot.update(project_id=PROJECT["project_id"], generation=2)
        snapshot["metadata_sha256"] = digest({key: snapshot[key] for key in
            ("channel_uuid", "generation", "project_id", "shots", "ordered_assets")})
        catalog_document["generation"] = 2
        catalog.update(generation=2, metadata_sha256=digest(catalog_document))
        result = routing.reconcile_shot_routing(source, _allow_unready_cleanup=True)
        assert result["ok"], result
        with mock.patch.object(agent_module._hmb, "_bootstrap_agent_policy_session", lambda *a, **k: None), \
             mock.patch.object(agent_module.HMBAgentLibrary, "_hmb_web_rerender_policy_status", original_policy_readiness):
            await resolve([generators[2]])
        assert [n for kind, n, _ in events if kind == "model_started"] == [3], events
        assert [n for kind, n, _ in events if kind == "generation_finished"] == [3], events
        assert len(policy_observations) == 1 and policy_observations[0]["policy_applied"]
        ready_record = manager._hmb_agent_shot_result(channel_uuid=CHANNEL, shot_uuid=SHOTS[2]["shot_uuid"])
        assert ready_record["policy_identity"]["version"] == policy_payload["final_policy_version"]
        assert ready_record["result"]["policy_applied"] is True
        assert not manager._hmb_rules_active and not manager._hmb_policy_rules and not manager._hmb_binding_rules
        assert not manager._hmb_shot_workers
        assert all(node.get_parameter_value("resolution") == "480p" for node in generators)
        assert all(not worker._hmb_rules_active and not worker._hmb_policy_rules
                   and not worker._hmb_binding_rules and not worker.parameter_values
                   and not worker.parameter_output_values for worker in executions)
        assert {number for number, *_ in finish_observations} == {1, 2, 3, 4, 5}
        for number, literal, prepared, exact_finish, visible in finish_observations:
            assert prepared["prompt"] == literal
            assert exact_finish["finish_look_state"] == finish_authored[number]
            assert prepared["_hmb_finish_look_out"] == finish_module.compile_finish_look_prompt(finish_authored[number])
            assert visible["shot_uuid"] == SHOTS[0]["shot_uuid"]
        assert manager.metadata["size"] == {"width": 720, "height": 1100}
        manager.metadata["size"] = {"width": 811, "height": 777}
        for _ in range(100):
            manager._hmb_layout_shot_editor()
        assert manager.metadata["size"] == {"width": 811, "height": 777}
        print("PASS real Prompt1/Agent1/Finish1 to five Generators: exact per-Shot Beauty at every mocked render boundary, literal prompt/480p retained; user resize never forced")

        from HMBAnalysisAgent import HMBAnalysisAgent
        from HMBSoundLibrary import HMBSoundLibrary
        from HMBVideoPickerLibrary import HMBVideoPickerLibrary
        independent = [HMBVideoPickerLibrary(name="Unchanged Video Picker"),
                       HMBSoundLibrary(name="Unchanged Sound"),
                       HMBAnalysisAgent(name="Unchanged Video Analyst")]
        for node in independent:
            register(node)
        await resolve(independent)
        await resolve(generators)
        resolved, stale = NodeResolutionState.RESOLVED, NodeResolutionState.UNRESOLVED
        chain = [source, prompt, manager, *generators]
        assert all(node.state == resolved for node in chain + independent)
        events.clear()
        scope = (prompt, CHANNEL, SHOTS[0]["shot_uuid"])
        _notify_prompt_media_changed(*scope, changed_role="after")
        assert [node.state for node in chain] == [resolved, resolved, stale, stale, *([resolved] * 4)]
        assert all(node.state == resolved for node in independent) and not events, ([n.state for n in independent], events)
        await resolve([generators[0]])
        assert all(n == 1 for _, n, _ in events), events
        # Native run scheduling dirties siblings of a shared Agent. Establish
        # the original five completed badges again before testing the next edit.
        await resolve(generators)
        assert all(node.state == resolved for node in chain + independent)
        events.clear()
        _notify_prompt_media_changed(*scope, changed_role="before")
        assert [node.state for node in chain] == [resolved, stale, stale, stale, *([resolved] * 4)], [n.state for n in chain]
        assert all(node.state == resolved for node in independent) and not events, ([n.state for n in independent], events)
        await resolve([generators[0]])
        events.clear()
        state = source._current_state()
        routing_state = deepcopy(state["shot_routing"])
        edited_shot = routing_state["shots"][0]
        edited_shot["selected_source_uids"].append(state["assets"][1]["source_uid"])
        edited_shot.update(revision=edited_shot["revision"] + 1, media_count=0, metadata_sha256="", media_sha256="")
        routing_state["generation"] += 1
        edit = {"schema": image_module.IMAGE_ASSET_EDIT_SCHEMA, "version": 1,
                image_module.WIDGET_RUNTIME_LEASE_KEY: source._hmb_widget_runtime_lease,
                image_module.UI_EDIT_REVISION_KEY: state[image_module.UI_EDIT_REVISION_KEY] + 1,
                "catalog_identity": {field: state[field] for field in image_module.IMAGE_ASSET_EDIT_CATALOG_FIELDS},
                "selected_source_uids": [row["source_uid"] for row in state["assets"]],
                "edits": {"shot_routing": routing_state}}
        event = await engine.event_manager.ahandle_request(SetParameterValueRequest(node_name=source.name,
            parameter_name=image_module.WIDGET_STATE_PARAMETER, value=json.dumps(edit), data_type="str"),
            result_context={"request_id": "desktop-edit-image-selection-1"})
        changed = event.result
        assert changed.succeeded(), changed.result_details
        assert source._hmb_sound_unchanged_image_request_id == "desktop-edit-image-selection-1"
        assert all(badge["shot_uuid"] != SHOTS[0]["shot_uuid"] for badge in image_render_badges())
        assert identity in image_render_badges(), "Editing Shot 1 must preserve Shot 3's receipt."
        assert all(node.state == stale for node in chain)
        assert all(node.state == resolved for node in independent) and not events, ([n.state for n in independent], events)
        print("PASS native green checks: image edit invalidates its downstream DAG, independent Video/Sound/Analysis stay resolved; before/after Analysis invalidates exact Shot recipients; no model or render on edit")

        # A media revision leaves the compact delivery shape intact. A renamed
        # Shot or a physically removed Agent wire must force the full route.
        from griptape_nodes.retained_mode.events.connection_events import DeleteConnectionRequest
        def delivery_shape(snapshot):
            nodes = list(flow.nodes.values())
            participants = [sub for node in nodes if (sub := routing._subscription_for(node)) is not None]
            return routing._image_catalog_route_shape(source, snapshot, participants, nodes)
        before = delivery_shape(catalog)
        assert before is not None
        edited = deepcopy(catalog)
        edited["shots"][0]["revision"] += 1
        assert delivery_shape(edited) == before
        edited["shots"][0]["name"] += " renamed"
        assert delivery_shape(edited) != before
        edge = next(e for e in engine.flow_manager.get_connections().connections.values()
                    if e.source_node is manager and e.target_node in generators and e.target_parameter.name == "prompt")
        removed = engine.handle_request(DeleteConnectionRequest(source_node_name=edge.source_node.name,
            source_parameter_name=edge.source_parameter.name, target_node_name=edge.target_node.name,
            target_parameter_name=edge.target_parameter.name))
        assert removed.succeeded() and delivery_shape(catalog) != before

    print("HMB_MULTISHOT_MANAGER_HOST=PASS (real DAG; one Prompt; one Agent; five Shot rows; native ParameterList/schema isolation; five concurrent intents; single selection; rerender; Resume/Final Agent zero; failure/cancel isolation; editor switch; signed v7 policy; 480p retained)")


def main():
    previous = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="hmb-multishot-manager-host-") as directory:
        root = Path(directory)
        overrides = {name: str(root / leaf) for name, leaf in (("XDG_CONFIG_HOME", "config"),
            ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("LOCALAPPDATA", "local"),
            ("APPDATA", "app"), ("GTN_CONFIG_WORKSPACE_DIRECTORY", "workspace"))}
        with mock.patch.dict(os.environ, overrides), mock.patch.object(socket, "create_connection", no_network):
            os.chdir(root)
            logging.disable(logging.CRITICAL)
            try:
                from griptape_nodes.retained_mode.engine import engine_scope
                from hmb_host_workflow import run_in_fixture_workflow
                with engine_scope() as engine:
                    asyncio.run(run_in_fixture_workflow(engine, "OfflineMultishotManagers", exercise))
            finally:
                os.chdir(previous)


if __name__ == "__main__":
    main()
