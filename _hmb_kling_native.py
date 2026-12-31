"""Transport for the installed Griptape-authenticated Kling Omni video node."""

from collections.abc import Callable, Mapping
from typing import Any

from httpx import HTTPStatusError

import _hmb_native_video_transport as _native


_ROUTE = "Kling 4.0"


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
    # The Griptape node owns the complete request, including its media encoding.
    await _native.run_stock(node, mark, route=route, progress=progress, rejected_request=_size_rejected)
