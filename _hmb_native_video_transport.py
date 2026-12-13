"""Shared lifecycle and authorization for detached Griptape video proxy nodes."""

from asyncio import CancelledError
from collections.abc import Awaitable, Callable, Mapping
from contextlib import suppress
import re
from typing import Any
from uuid import uuid4

import _hmb_common as _hmb_runtime

_HAS_GRIPTAPE = _hmb_runtime.griptape_nodes_installed()
if _HAS_GRIPTAPE:
    from httpx import HTTPStatusError

    from griptape_nodes.node_library.library_registry import LibraryRegistry, get_declared_models
    from griptape_nodes.retained_mode.managers.authorization_checkpoint import (
        AuthorizationCheckpoint, CheckpointAction, CheckpointAttribute, CheckpointSubjectType,
    )


PROXY_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}")


def proxy_id(value: Any, *, route: str) -> str:
    value = str(value or "").strip()
    if not PROXY_ID.fullmatch(value) or value.startswith(("job-", "hmb-", "cgt-")):
        raise ValueError(f"Enter the Griptape generation ID for {route} in Resume Task ID.")
    return value


def detached_node(owner: Any, values: Mapping[str, Any], *, class_name: str, route: str, initialize_scalars: bool):
    _hmb_runtime.require_griptape_adapter(_HAS_GRIPTAPE)
    with LibraryRegistry.constructing_node(throwaway=True):
        node = LibraryRegistry.create_node(
            class_name, f"{route} adapter {uuid4().hex}", specific_library_name="Griptape Nodes Library"
        )
        node._engine = owner.engine
        node._workflow = owner.workflow
        node._cancellation_requested = owner._cancellation_requested
        for name, value in values.items():
            if value is not None:
                # Whole-list inputs on a detached Standard node are populated
                # by creating native rows, just like a normal editor write.
                node.set_parameter_value(
                    name, value, initial_setup=initialize_scalars and not isinstance(value, list), emit_change=False,
                )
    node.name = owner.name
    return node


async def run_stock(
    node: Any,
    mark: Callable[[str, str], None],
    *,
    route: str,
    progress: Callable[[str, str], None] | None = None,
    prepare_payload: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]] | None = None,
    rejected_request: Callable[[Exception], bool] | None = None,
) -> None:
    # The native declaration is attributed to the retained HMB node. Enforce
    # the stock provider/family scope here as the Broker paths do not require
    # this catalog and must remain available under their existing permissions.
    _hmb_runtime.require_griptape_adapter(_HAS_GRIPTAPE)
    provider_model_id = node._get_catalog_model_id()
    models = [model for model in get_declared_models(node) if model.model.provider_model_id == provider_model_id]
    if len(models) != 1:
        raise RuntimeError(f"The Standard {route} model is missing from the installed Griptape catalog.")
    model = models[0]
    denial = node.engine.event_manager.evaluate_authorization_checkpoint(AuthorizationCheckpoint(
        action=CheckpointAction.INVOKE_MODEL, subject_type=CheckpointSubjectType.MODEL, subject_id=model.model_id,
        attributes={CheckpointAttribute.ID: model.model_id, CheckpointAttribute.PROVIDER_ID: model.provider_id,
                    CheckpointAttribute.MODEL_FAMILIES: [model.model.family]},
    ))
    if denial is not None:
        raise ValueError(f"{route} model invocation denied: {denial.reason()}")

    # Observe the native POST at its boundary. All validation, auth, upload,
    # request serialization and status/result operations stay in Griptape.
    submit = node._submit_generation
    inspect_status = getattr(node, "_handle_terminal_status", None)
    active_id = ""
    visible_phase = ""

    async def observe_submit(payload, headers, model_id):
        nonlocal active_id, visible_phase
        if prepare_payload is not None:
            try:
                payload = await prepare_payload(payload)
            except Exception:
                mark("failed", "")
                raise
        # With progress support the caller persists the same uncertain
        # checkpoint but displays "submitting" until the POST returns.
        mark("submitting" if progress is not None else "submission_unknown", "")
        try:
            generation_id = await submit(payload, headers, model_id)
        except CancelledError:
            if progress is not None:
                mark("submission_unknown", "")
            raise
        except Exception as error:
            cause = error.__cause__
            code = cause.response.status_code if isinstance(cause, HTTPStatusError) else None
            if code in {400, 401, 402, 403, 404, 422, 429} or (rejected_request and rejected_request(error)):
                mark("failed", "")
            elif progress is not None:
                mark("submission_unknown", "")
            raise
        try:
            active_id = proxy_id(generation_id, route=route) if generation_id else ""
        except ValueError:
            if progress is not None:
                mark("submission_unknown", "")
            raise
        if active_id:
            mark("queued", active_id)
            visible_phase = "queued"
        elif progress is not None:
            mark("submission_unknown", "")
        return generation_id

    def observe_status(status, payload):
        nonlocal visible_phase
        outcome = inspect_status(status, payload)
        if not active_id or not isinstance(status, str):
            return outcome
        phase = {"QUEUED": "queued", "RUNNING": "running", "COMPLETED": "downloading"}.get(status)
        if phase and phase != visible_phase:
            visible_phase = phase
            # A presentation update cannot interfere with stock polling or
            # commit a result before native download/save is complete.
            with suppress(Exception):
                progress(phase, active_id)
        return outcome

    node._submit_generation = observe_submit
    observe_progress = progress is not None and callable(inspect_status)
    if observe_progress:
        node._handle_terminal_status = observe_status
    try:
        await node.aprocess()
    finally:
        node._submit_generation = submit
        if observe_progress:
            node._handle_terminal_status = inspect_status
