"""Bridge HMB inputs to the installed, Griptape-authenticated Seedance node."""

from asyncio import CancelledError, to_thread
import base64
from collections.abc import Callable, Mapping
from contextlib import suppress
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from urllib.parse import urlsplit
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
_KLING_REQUEST_LIMIT = 100_000_000
_KLING_IMAGE_ITEMS = {"first_frame", "middle_frame", "last_frame", "refer_image"}


def _write_kling_reference(destination: Path, encoded: str) -> None:
    data = base64.b64decode(encoded, validate=True)
    if len(data) > 30_000_000:
        raise ValueError("Kling 4.0 참조 이미지 한 장이 30MB를 넘습니다. 생성 요청을 보내지 않았습니다.")
    destination.write_bytes(data)


async def _fit_kling_request(node: Any, payload: dict[str, Any], image_uploads: list) -> dict[str, Any]:
    contents = payload.get("contents")
    if not isinstance(contents, list):
        return payload
    candidates = []
    for index, entry in enumerate(contents):
        if not isinstance(entry, dict) or entry.get("type") not in _KLING_IMAGE_ITEMS:
            continue
        value = entry.get("url")
        if not isinstance(value, str):
            continue
        extension = ".png" if value.startswith("iVBORw0KGgo") else ".jpg" if value.startswith("/9j/") else ""
        if extension:
            candidates.append((index, value, extension))
    smaller = list(contents)
    for index, _, _ in candidates:
        smaller[index] = {**contents[index], "url": ""}
    # Serialized base64 consists of ASCII characters that JSON does not escape.
    overhead = len(json.dumps({**payload, "contents": smaller}, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    size = overhead + sum(len(image) for _, image, _ in candidates)
    if size <= _KLING_REQUEST_LIMIT:
        return payload

    from griptape_nodes_library.media.public_urls import PublicListItemUrl

    smaller = list(contents)
    with TemporaryDirectory(prefix="hmb-kling-reference-") as directory:
        for index, image, extension in sorted(candidates, key=lambda item: len(item[1]), reverse=True):
            # The stock node already assembled these exact image bytes. Use
            # the same Cloud storage helper and cleanup as the video inputs.
            path = Path(directory) / f"reference-{index}{extension}"
            await to_thread(_write_kling_reference, path, image)
            upload = PublicListItemUrl(node, str(path), name=f"hmb_kling_image_{index}")
            image_uploads.append(upload)
            url = await upload.aget_public_url_for_parameter()
            uri = urlsplit(url)
            if uri.scheme != "https" or not uri.hostname or uri.username or uri.password:
                raise ValueError("Kling 4.0 참조 이미지의 HTTPS 주소를 확인하지 못했습니다. 생성 요청을 보내지 않았습니다.")
            size += len(json.dumps(url, ensure_ascii=False).encode("utf-8")) - 2 - len(image)
            smaller[index] = {**contents[index], "url": url}
            if size <= _KLING_REQUEST_LIMIT:
                return {**payload, "contents": smaller}
    raise ValueError("Kling 4.0 요청 한도 100MB를 넘습니다. 생성 요청을 보내지 않았습니다.")


def proxy_id(value: Any, *, route: str = BYTEPLUS_USE_TOKEN) -> str:
    value = str(value or "").strip()
    if not PROXY_ID.fullmatch(value) or value.startswith(("job-", "hmb-", "cgt-")):
        raise ValueError(f"Enter the Griptape generation ID for {route} in Resume Task ID.")
    return value


def stock_node(owner: Any, values: Mapping[str, Any], *, kling: bool = False):
    node_type = "KlingOmniVideoGeneration" if kling else "Seedance25VideoGeneration"
    route = "Kling 4.0" if kling else BYTEPLUS_USE_TOKEN
    with LibraryRegistry.constructing_node(throwaway=True):
        node = LibraryRegistry.create_node(
            node_type, f"{route} adapter {uuid4().hex}", specific_library_name="Griptape Nodes Library"
        )
        node._engine = owner.engine
        node._workflow = owner.workflow
        node._cancellation_requested = owner._cancellation_requested
        for name, value in values.items():
            if value is not None:
                # Whole-list inputs on a detached Standard node are populated
                # by creating native rows, just like a normal editor write.
                node.set_parameter_value(
                    name, value, initial_setup=not kling and not isinstance(value, list), emit_change=False,
                )
    node.name = owner.name
    uses_customer_key = node._uses_customer_api_key if kling else node._is_byok_enabled
    if uses_customer_key():
        raise RuntimeError(f"The installed {route} node did not initialize with Griptape authentication.")
    return node


async def run_stock(
    node: Any,
    mark: Callable[[str, str], None],
    *,
    route: str = BYTEPLUS_USE_TOKEN,
    progress: Callable[[str, str], None] | None = None,
) -> None:
    # The native declaration is attributed to the retained HMB node. Enforce
    # the stock provider/family scope here as the Broker paths do not require
    # this catalog and must remain available under their existing permissions.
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
    image_uploads = []

    async def observe_submit(payload, headers, model_id):
        nonlocal active_id, visible_phase
        if route == "Kling 4.0":
            try:
                payload = await _fit_kling_request(node, payload, image_uploads)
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
            kling_size_rejected = route == "Kling 4.0" and (code == 413 or (
                isinstance(error, HTTPStatusError) and error.response.status_code == 413
            ))
            if code in {400, 401, 402, 403, 404, 422, 429} or kling_size_rejected:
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
        if image_uploads:
            from griptape_nodes_library.media.public_urls import adelete_uploaded_artifacts

            await adelete_uploaded_artifacts(image_uploads, node_name=node.name)
