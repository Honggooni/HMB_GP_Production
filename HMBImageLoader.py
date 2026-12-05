"""Compact, read-only image references created by HMB canvas drops."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

from griptape.artifacts import ImageUrlArtifact
from griptape_nodes.exe_types.core_types import ParameterMode
from griptape_nodes.exe_types.node_types import DataNode
from griptape_nodes.exe_types.param_types.parameter_image import ParameterImage
from griptape_nodes.exe_types.param_types.parameter_string import ParameterString
from griptape_nodes.files.file import File, FileLoadError
from griptape_nodes.files.path_utils import canonicalize_to_posix, strip_windows_long_path_prefix
from griptape_nodes.traits.widget import Widget
from _hmb_project import relocate_production_projects_path, resolve_project_drive_path


IMAGE_LOADER_SOURCE = "HMB_IMAGE_LOADER_SOURCE"
_IMAGE_LOADER_UI = "HMB_IMAGE_LOADER_UI"
_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp", ".gif", ".exr"}
_EMPTY_VIEW = '{"kind":"image-loader","name":"","url":"","state":"empty"}'


def _original_preview_url(driver: Any, path: Path) -> str:
    """Encode the native local download route without changing the file output."""
    from griptape_nodes.drivers.storage.local_storage_driver import LocalStorageDriver

    if not isinstance(driver, LocalStorageDriver):
        return ""
    base = urlsplit(driver.base_url)
    if (base.scheme not in {"http", "https"} or base.hostname not in {"localhost", "127.0.0.1", "::1"}
            or base.username or base.password or base.query or base.fragment):
        return ""
    absolute = Path(strip_windows_long_path_prefix(path))
    workspace = Path(strip_windows_long_path_prefix(driver.workspace_directory)).resolve()
    try:
        display_path = f"{base.path}/{absolute.relative_to(workspace).as_posix()}"
    except ValueError:
        external = canonicalize_to_posix(str(absolute)).removeprefix("/")
        display_path = f"{base.path.rsplit('/workspace', 1)[0]}/external/{external}"
    native_url = driver.create_signed_download_url(path)
    expected = base._replace(path=display_path).geturl()
    if not native_url.startswith(expected):
        return ""
    version = native_url[len(expected):]
    if re.fullmatch(r"\?v=[A-Za-z0-9_-]{1,128}", version) is None:
        return ""
    return base._replace(path=quote(display_path, safe="/:"), query=version[1:]).geturl()


class HMBImageLoader(DataNode):
    """Point at the dropped original while keeping the card and ports independent."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.add_parameter(ParameterString(name=IMAGE_LOADER_SOURCE, default_value="", allow_variable_substitution=False,
            allowed_modes={ParameterMode.PROPERTY}, hide=True, hide_property=True,
            ui_options={"hide": True, "hide_property": True, "hide_handles": True}))
        self.add_parameter(ParameterImage(name="IMAGE_OUT", default_value=None, settable=False,
            allowed_modes={ParameterMode.OUTPUT}, hide_property=True, clickable_file_browser=False,
            ui_options={"display_name": "Image Out", "hide_property": True, "hide_handles": False,
                "hmb_blue_image_output": True},
            tooltip="The dropped original image."))
        self.add_parameter(ParameterString(name=_IMAGE_LOADER_UI, default_value=_EMPTY_VIEW,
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
            # Initial workflow assignments bypass the SDK after-value hook.
            self._refresh_source()

    def process(self) -> None:
        self._refresh_source()

    def _read_original(self, source: str) -> Path | None:
        if not source or len(source) > 4096 or re.search(r"[\x00-\x1f\x7f]", source):
            return None
        candidate = Path(relocate_production_projects_path(source))
        if candidate.suffix.casefold() not in _IMAGE_SUFFIXES:
            return None
        try:
            if not candidate.is_absolute():
                if not source.startswith("{"):
                    return None
                candidate = Path(relocate_production_projects_path(File(source, workflow=self.workflow).resolve()))
            if candidate.is_absolute() and candidate.is_file():
                return resolve_project_drive_path(candidate, strict=True)
        except (FileLoadError, OSError, ValueError, RuntimeError):
            return None
        return None

    def _refresh_source(self) -> None:
        source = self.get_parameter_value(IMAGE_LOADER_SOURCE) or ""
        original = self._read_original(source)
        output_path = str(original) if original else None
        artifact = ImageUrlArtifact(value=output_path, name=original.name) if original else None
        preview_url = ""
        if original:
            try:
                driver = self.engine.static_files_manager.storage_driver
                preview_url = _original_preview_url(driver, original)
            except (AttributeError, OSError, ValueError, RuntimeError):
                pass  # Reference outputs remain usable without a browser preview.
        view = json.dumps({"kind": "image-loader", "name": original.name if original else Path(source).name,
            "url": preview_url, "state": "ready" if original else "missing" if source else "empty"},
            ensure_ascii=False)
        values = {"IMAGE_OUT": artifact, "path": output_path, _IMAGE_LOADER_UI: view}
        self.parameter_values.update(values)
        self.parameter_output_values.update(values)
