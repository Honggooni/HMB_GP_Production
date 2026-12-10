"""Transport for the installed Griptape-authenticated Kling Omni video node."""

from asyncio import to_thread
import base64
from collections.abc import Callable, Mapping
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from urllib.parse import urlsplit

from httpx import HTTPStatusError

import _hmb_native_video_transport as _native


_ROUTE = "Kling 4.0"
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


def proxy_id(value: Any, *, route: str = _ROUTE) -> str:
    return _native.proxy_id(value, route=route)


def stock_node(owner: Any, values: Mapping[str, Any]):
    node = _native.detached_node(owner, values, class_name="KlingOmniVideoGeneration",
                                 route=_ROUTE, initialize_scalars=False)
    if node._uses_customer_api_key():
        raise RuntimeError(f"The installed {_ROUTE} node did not initialize with Griptape authentication.")
    return node


def _size_rejected(error: Exception) -> bool:
    return any(isinstance(exc, HTTPStatusError) and exc.response.status_code == 413
               for exc in (error, error.__cause__))


async def run_stock(
    node: Any,
    mark: Callable[[str, str], None],
    *,
    route: str = _ROUTE,
    progress: Callable[[str, str], None] | None = None,
) -> None:
    image_uploads = []

    async def prepare_payload(payload):
        return await _fit_kling_request(node, payload, image_uploads)

    try:
        await _native.run_stock(node, mark, route=route, progress=progress,
                                prepare_payload=prepare_payload, rejected_request=_size_rejected)
    finally:
        if image_uploads:
            from griptape_nodes_library.media.public_urls import adelete_uploaded_artifacts

            await adelete_uploaded_artifacts(image_uploads, node_name=node.name)
