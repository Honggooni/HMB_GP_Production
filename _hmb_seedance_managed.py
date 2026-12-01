"""Bridge HMB inputs to the installed, Griptape-authenticated Seedance node."""

from collections.abc import Callable, Mapping
import re
from typing import Any
from uuid import uuid4

from httpx import HTTPStatusError

from griptape_nodes.node_library.library_registry import LibraryRegistry, get_declared_models
from griptape_nodes.retained_mode.managers.authorization_checkpoint import (
    AuthorizationCheckpoint, CheckpointAction, CheckpointAttribute, CheckpointSubjectType,
)


BYTEPLUS_USE_TOKEN = "BytePlus Use Token"
CHECKPOINT = "HMB_SEEDANCE_BYTEPLUS_CHECKPOINT"
DRAFT_INPUT = "byteplus_draft_task_id"
DRAFT_OUTPUT = "byteplus_draft_task_id_output"
FINAL_RESOLUTION = "byteplus_final_resolution"
PROXY_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}")


def proxy_id(value: Any) -> str:
    value = str(value or "").strip()
    if not PROXY_ID.fullmatch(value) or value.startswith(("job-", "hmb-", "cgt-")):
        raise ValueError("Enter the Griptape generation ID for BytePlus Use Token in Resume Task ID.")
    return value


def stock_node(owner: Any, values: Mapping[str, Any]):
    with LibraryRegistry.constructing_node(throwaway=True):
        node = LibraryRegistry.create_node(
            "Seedance25VideoGeneration", f"BytePlus adapter {uuid4().hex}", specific_library_name="Griptape Nodes Library"
        )
        node._engine = owner.engine
        node._workflow = owner.workflow
        node._cancellation_requested = owner._cancellation_requested
        for name, value in values.items():
            if value is not None:
                # Whole-list inputs on a detached Standard node are populated
                # by creating native rows, just like a normal editor write.
                node.set_parameter_value(name, value, initial_setup=not isinstance(value, list), emit_change=False)
    node.name = owner.name
    if node._is_byok_enabled():
        raise RuntimeError("The installed Seedance node did not initialize with Griptape authentication.")
    return node


async def run_stock(node: Any, mark: Callable[[str, str], None]) -> None:
    # The native declaration is attributed to the retained HMB node. Enforce
    # the stock provider/family scope here as the Broker paths do not require
    # this catalog and must remain available under their existing permissions.
    provider_model_id = node._get_catalog_model_id()
    models = [model for model in get_declared_models(node) if model.model.provider_model_id == provider_model_id]
    if len(models) != 1:
        raise RuntimeError("The Standard Seedance model is missing from the installed Griptape catalog.")
    model = models[0]
    denial = node.engine.event_manager.evaluate_authorization_checkpoint(AuthorizationCheckpoint(
        action=CheckpointAction.INVOKE_MODEL, subject_type=CheckpointSubjectType.MODEL, subject_id=model.model_id,
        attributes={CheckpointAttribute.ID: model.model_id, CheckpointAttribute.PROVIDER_ID: model.provider_id,
                    CheckpointAttribute.MODEL_FAMILIES: [model.model.family]},
    ))
    if denial is not None:
        raise ValueError(f"BytePlus model invocation denied: {denial.reason()}")

    # Observe the native POST at its boundary. All validation, auth, upload,
    # request serialization and status/result operations stay in Griptape.
    submit = node._submit_generation

    async def observe_submit(payload, headers, model_id):
        mark("submission_unknown", "")
        try:
            generation_id = await submit(payload, headers, model_id)
        except Exception as error:
            cause = error.__cause__
            if isinstance(cause, HTTPStatusError) and cause.response.status_code in {
                400, 401, 402, 403, 404, 422, 429,
            }:
                mark("failed", "")
            raise
        if generation_id:
            mark("queued", proxy_id(generation_id))
        return generation_id

    node._submit_generation = observe_submit
    try:
        await node.aprocess()
    finally:
        node._submit_generation = submit
