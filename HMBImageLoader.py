"""Compact, read-only image references created by HMB canvas drops."""

from __future__ import annotations

import asyncio
from concurrent.futures import Future
import json
import re
from os import stat_result
from pathlib import Path
from stat import S_ISREG
from typing import Any
from urllib.parse import urlsplit

import _hmb_common as _hmb_runtime

_HAS_GRIPTAPE = _hmb_runtime.griptape_nodes_installed()
if _HAS_GRIPTAPE:
    from griptape.artifacts import ImageUrlArtifact
    from griptape_nodes.exe_types.core_types import ParameterMode
    from griptape_nodes.exe_types.node_types import DataNode
    from griptape_nodes.exe_types.param_types.parameter_image import ParameterImage
    from griptape_nodes.exe_types.param_types.parameter_string import ParameterString
    from griptape_nodes.files.file import File, FileLoadError
    from griptape_nodes.traits.widget import Widget
else:
    DataNode = _hmb_runtime.GriptapeNodeUnavailable

from _hmb_project import (
    local_original_preview_url as _original_preview_url,
    relocate_production_projects_path,
    resolve_project_drive_path,
    strip_windows_long_path_prefix,
)


IMAGE_LOADER_SOURCE = "HMB_IMAGE_LOADER_SOURCE"
_IMAGE_LOADER_UI = "HMB_IMAGE_LOADER_UI"
_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp", ".gif", ".exr"}
_EMPTY_VIEW = '{"kind":"image-loader","name":"","url":"","state":"empty"}'
_CATALOG_SOURCE_PREFIX = "hmb-catalog-image-v1:"


def _catalog_reference(source: str) -> tuple[str, str, str, str] | None:
    if not source.startswith(_CATALOG_SOURCE_PREFIX):
        return None
    try:
        parts = json.loads(source[len(_CATALOG_SOURCE_PREFIX):])
    except ValueError:
        return None
    if (isinstance(parts, list) and len(parts) == 4 and all(isinstance(part, str) and part for part in parts)
            and re.fullmatch(r"[a-f0-9]{24}", parts[3])):
        return parts[0], parts[1], parts[2], parts[3]
    return None


def catalog_canvas_source(reference: tuple[str, str, str, str]) -> str:
    return _CATALOG_SOURCE_PREFIX + json.dumps(reference, ensure_ascii=False)


def _catalog_preview_url(driver: Any, url: str) -> str:
    """Accept a thumbnail only from this engine's local static file server."""
    from griptape_nodes.drivers.storage.local_storage_driver import LocalStorageDriver

    if (not isinstance(driver, LocalStorageDriver) or not url
            or len(url) > 4096 or re.search(r"[\x00-\x1f\x7f]", url)):
        return ""
    try:
        base, parsed = urlsplit(driver.base_url), urlsplit(url)
        if (parsed.scheme not in {"http", "https"} or parsed.scheme != base.scheme
                or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
                or base.hostname not in {"localhost", "127.0.0.1", "::1"}
                or parsed.port != base.port or parsed.username or parsed.password or parsed.fragment):
            return ""
        workspace = base.path.rstrip("/")
        external = f"{workspace.rsplit('/workspace', 1)[0]}/external/"
        if not (parsed.path.startswith(external) or workspace and parsed.path.startswith(f"{workspace}/")):
            return ""
        filename = parsed.path.rsplit("/", 1)[-1]
        if not re.fullmatch(r"(?:[a-f0-9]{64}|hmb_asset_thumb_[0-9A-Za-z_-]{1,32}_[a-f0-9]{24})(?:_[0-9]+)?\.(?:webp|png)", filename):
            return ""
    except ValueError:
        return ""
    return url


def read_local_original(source: str) -> tuple[Path, stat_result] | None:
    """Inspect an explicit image path without catalog lookups or SDK macros."""
    if not source or len(source) > 4096 or re.search(r"[\x00-\x1f\x7f]", source):
        return None
    try:
        candidate = _hmb_runtime.offline_local_path(source)
        if candidate.suffix.casefold() in _IMAGE_SUFFIXES:
            return _inspect_original(candidate)
    except (OSError, ValueError, RuntimeError):
        return None
    return None


def _inspect_original(candidate: Path) -> tuple[Path, stat_result] | None:
    original = resolve_project_drive_path(candidate, strict=True)
    details = original.stat()
    return (original, details) if S_ISREG(details.st_mode) else None


class HMBImageLoader(DataNode):
    """Point at the dropped original while keeping the card and ports independent."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._hmb_source_generation = 0
        self._hmb_source_state = "empty"
        self._hmb_source_load: tuple[int, Future[None]] | None = None
        self.add_parameter(ParameterString(name=IMAGE_LOADER_SOURCE, default_value="", allow_variable_substitution=False,
            allowed_modes={ParameterMode.PROPERTY}, hide=True, hide_property=True,
            ui_options={"hide": True, "hide_property": True, "hide_handles": True}))
        self.add_parameter(ParameterImage(name="IMAGE_OUT", default_value=None, settable=False,
            allowed_modes={ParameterMode.OUTPUT}, hide_property=True, clickable_file_browser=False,
            ui_options={"display_name": "Image Out", "hide_property": True, "hide_handles": False,
                "hmb_blue_image_output": True},
            tooltip="The dropped original image."))
        self.add_parameter(ParameterString(name=_IMAGE_LOADER_UI, hide_label=True, default_value=_EMPTY_VIEW,
            allowed_modes={ParameterMode.PROPERTY}, settable=False, serializable=False,
            traits={Widget(name="HMBImageLoaderWidget", library="HMB_GP_Production")},
            ui_options={"hide_label": True, "hide_handles": True, "is_full_width": True,
                "expandable": False, "resizable": False}))
        self.add_parameter(ParameterString(name="path", default_value=None, settable=False, allow_variable_substitution=False,
            allowed_modes={ParameterMode.OUTPUT}, hide_property=True,
            ui_options={"display_name": "Path", "hide_property": True, "hide_handles": False},
            tooltip="File path of the dropped original image."))

    def set_parameter_value(self, param_name: str, value: Any, *, initial_setup: bool = False,
                            emit_change: bool = True, skip_before_value_set: bool = False) -> None:
        super().set_parameter_value(param_name, value, initial_setup=initial_setup,
                                   emit_change=emit_change, skip_before_value_set=skip_before_value_set)
        if param_name == IMAGE_LOADER_SOURCE:
            self._hmb_source_generation += 1
            source = self.get_parameter_value(IMAGE_LOADER_SOURCE) or ""
            workflow = self.workflow
            if initial_setup and source and workflow is not None and workflow.objects.get(self.name) is self:
                loop = getattr(self.engine.event_manager, "event_loop", None)
                if loop is not None and loop.is_running():
                    # Restoring a workflow may set dozens of paths pointing to a
                    # mapped drive. Let the editor finish opening every node first.
                    self._show_loading(source, "")
                    self.schedule_catalog_load(loop, source)
                    return
            self._publish_source(source, self._read_original(source))

    def process(self) -> None:
        _hmb_runtime.require_griptape_adapter(_HAS_GRIPTAPE)
        source = self.get_parameter_value(IMAGE_LOADER_SOURCE) or ""
        self._publish_source(source, self._read_original(source))

    async def aprocess(self) -> None:
        _hmb_runtime.require_griptape_adapter(_HAS_GRIPTAPE)
        source = self.get_parameter_value(IMAGE_LOADER_SOURCE) or ""
        generation = self._hmb_source_generation
        pending = self._hmb_source_load
        if pending and generation == pending[0] and not pending[1].done():
            await self.wait_for_canvas_source(generation)
            return
        verified = await asyncio.to_thread(self._read_original, source)
        if (generation == self._hmb_source_generation and source == self.get_parameter_value(IMAGE_LOADER_SOURCE)):
            self._publish_source(source, verified)

    def canvas_source_state(self) -> tuple[int, str]:
        return self._hmb_source_generation, self._hmb_source_state

    def canvas_catalog_reference(self) -> tuple[str, str, str, str] | None:
        if self._hmb_source_state in {"ready", "preview_unavailable"}:
            return _catalog_reference(self.get_parameter_value(IMAGE_LOADER_SOURCE) or "")
        return None

    async def wait_for_canvas_source(self, generation: int) -> tuple[int, str]:
        pending = self._hmb_source_load
        if pending and pending[0] == generation:
            await asyncio.shield(asyncio.wrap_future(pending[1]))
        return self.canvas_source_state()

    def set_catalog_preview_hint(self, preview_url: str) -> None:
        """Use a server-verified catalog thumbnail on this assignment."""
        self._hmb_catalog_preview_hint = preview_url

    def set_canvas_drop_ticket(self, ticket: str | None) -> None:
        self._hmb_canvas_drop_ticket = ticket

    def set_pending_catalog_source(self, reference: tuple[str, str, str, str], preview_hint: str) -> str:
        # A save while the original is loading can replay this exact catalog
        # reference. The preview is transient and never enters the output ports.
        source = catalog_canvas_source(reference)
        super().set_parameter_value(IMAGE_LOADER_SOURCE, source, emit_change=False)
        self._hmb_source_generation += 1
        self._show_loading(source, preview_hint)
        return source

    def _show_loading(self, source: str, preview_hint: str) -> None:
        self.set_catalog_preview_hint(preview_hint)
        url = ""
        if preview_hint:
            try:
                url = _catalog_preview_url(self.engine.static_files_manager.storage_driver, preview_hint)
            except (AttributeError, OSError, ValueError, RuntimeError):
                pass
        reference = _catalog_reference(source)
        self.parameter_values.update(IMAGE_OUT=None, path=None)
        self.parameter_output_values.update(IMAGE_OUT=None, path=None)
        self._hmb_source_state = "loading"
        self.parameter_values[_IMAGE_LOADER_UI] = self._view(Path(reference[2] if reference else source).name, url, "loading")

    def _view(self, name: str, url: str, state: str) -> str:
        view = {"kind": "image-loader", "name": name, "url": url, "state": state}
        if ticket := getattr(self, "_hmb_canvas_drop_ticket", None):
            view["drop_ticket"] = ticket
        return json.dumps(view, ensure_ascii=False)

    def schedule_catalog_load(self, loop: asyncio.AbstractEventLoop, source: str) -> None:
        from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest

        workflow = self.workflow
        generation = self._hmb_source_generation

        def owns_source() -> bool:
            return bool(workflow is not None and not workflow.closed and workflow.objects.get(self.name) is self
                and generation == self._hmb_source_generation and source == self.get_parameter_value(IMAGE_LOADER_SOURCE))

        async def load() -> None:
            if not owns_source():
                return
            verified = await asyncio.to_thread(self._read_original, source)
            if not owns_source():
                return
            self._publish_source(source, verified)
            # The durable source may still have the same path after reopening.
            # Publish the newly available output values even when the source
            # parameter itself is unchanged.
            for name in ("IMAGE_OUT", "path"):
                parameter = self.get_parameter_by_name(name)
                for target, input_parameter in self.engine.flow_manager.get_connected_output_parameters_in(
                        workflow, self, parameter):
                    if not target.lock:
                        workflow.handle_request(SetParameterValueRequest(node_name=target.name,
                            parameter_name=input_parameter.name, value=self.parameter_output_values[name],
                            data_type=parameter.output_type, incoming_connection_source_node_name=self.name,
                            incoming_connection_source_parameter_name=name))
            self.publish_update_to_parameter(_IMAGE_LOADER_UI, self.parameter_values[_IMAGE_LOADER_UI])

        operation = load()
        try:
            self._hmb_source_load = generation, asyncio.run_coroutine_threadsafe(operation, loop)
        except RuntimeError:
            # A closing desktop can restore the serialized reference on reopen.
            operation.close()

    def _read_original(self, source: str) -> tuple[Path, stat_result] | None:
        if not source or len(source) > 4096 or re.search(r"[\x00-\x1f\x7f]", source):
            return None
        try:
            reference = _catalog_reference(source)
            if reference is not None:
                from HMBImageAssetLibrary import resolve_image_asset_canvas_original

                original = resolve_image_asset_canvas_original(*reference)
                details = original.stat()
                return (original, details) if original.suffix.casefold() in _IMAGE_SUFFIXES and S_ISREG(details.st_mode) else None
            candidate = Path(relocate_production_projects_path(strip_windows_long_path_prefix(source)))
            if candidate.suffix.casefold() not in _IMAGE_SUFFIXES:
                return None
            if not candidate.is_absolute():
                if not source.startswith("{"):
                    return None
                resolved = strip_windows_long_path_prefix(File(source, workflow=self.workflow).resolve())
                candidate = Path(relocate_production_projects_path(resolved))
            if candidate.is_absolute():
                return _inspect_original(candidate)
        except (FileLoadError, OSError, ValueError, RuntimeError):
            return None
        return None

    def _publish_source(self, source: str, verified: tuple[Path, stat_result] | None) -> None:
        hint = getattr(self, "_hmb_catalog_preview_hint", "")
        self._hmb_catalog_preview_hint = ""
        reference = _catalog_reference(source)
        original = verified[0] if verified else None
        output_path = str(original) if original else None
        artifact = ImageUrlArtifact(value=output_path, name=original.name) if original else None
        preview_url = ""
        cached = getattr(self, "_hmb_catalog_preview", None)
        self._hmb_catalog_preview = None
        if verified:
            try:
                driver = self.engine.static_files_manager.storage_driver
                path, details = verified
                identity = (path, details.st_ino, details.st_size, details.st_mtime_ns)
                if not hint and cached and cached[0] == identity:
                    hint = cached[1]
                preview_url = _catalog_preview_url(driver, hint)
                if preview_url:
                    self._hmb_catalog_preview = (identity, preview_url)
                else:
                    preview_url = _original_preview_url(driver, path, details)
            except (AttributeError, OSError, ValueError, RuntimeError):
                pass  # Reference outputs remain usable without a browser preview.
        state = "ready" if preview_url else "preview_unavailable" if original else "missing" if source else "empty"
        self._hmb_source_state = state
        name = original.name if original else Path(reference[2] if reference else source).name
        view = self._view(name, preview_url, state)
        values = {"IMAGE_OUT": artifact, "path": output_path, _IMAGE_LOADER_UI: view}
        self.parameter_values.update(values)
        self.parameter_output_values.update(values)
