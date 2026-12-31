"""Recover unambiguous shared-media bindings when a saved Shot graph is opened."""
from __future__ import annotations

import asyncio
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from copy import copy, deepcopy
from hashlib import file_digest, sha256
import json
import logging
from pathlib import Path, PureWindowsPath
import re


_LOG = logging.getLogger(__name__)
_SHOT = re.compile(r"(e\d{3})s(\d{3})c\d{3}_*", re.I)
_DIVERGED_FIELDS = ("channel_uuid", "accepted_shot_catalog_channel_uuid")


def _kind(node, library="HMB_GP_Production"):
    metadata = node.metadata
    return metadata.get("node_type") if metadata.get("library") == library else None


def stage_saved_image_dimensions(node, value):
    """Let the initial setter share its decode of a large immutable catalog."""
    finish_saved_image_dimensions(node)
    if type(value) is str and len(value) >= 65536:
        node._hmb_pending_image_dimensions_wire = value
    else:
        capture_saved_image_dimensions(node, value)


def finish_saved_image_dimensions(node, wire=None, parsed=None):
    """Keep only dimensions. Never use a parsed value from a different assignment."""
    pending = getattr(node, "_hmb_pending_image_dimensions_wire", None)
    if pending is not None:
        node._hmb_pending_image_dimensions_wire = None
        capture_saved_image_dimensions(node, parsed if pending is wire and parsed else pending)


def capture_saved_image_dimensions(node, value):
    """Keep the authored image facts before a missing file clears its local thumbnail."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return
    if not isinstance(value, dict) or not isinstance(value.get("assets", ()), (list, tuple)):
        return
    node._hmb_legacy_saved_image_dimensions = {
        (item["source_uid"], PureWindowsPath(item["path"]).as_posix().casefold()):
        (item.get("width"), item.get("height")) for item in value.get("assets", ())
        if isinstance(item, dict) and isinstance(item.get("source_uid"), str) and isinstance(item.get("path"), str)
    }


def _readable(path, root):
    try:
        actual = path.resolve(strict=True)
        return actual if actual.is_relative_to(root) and actual.is_file() else None
    except (OSError, ValueError, RuntimeError):
        return None


def _unique_media(paths, root, dimensions=None, size=None):
    from PIL import Image

    matches = []
    for path in paths:
        present = _readable(path, root)
        if present is None:
            continue
        try:
            if size is not None and present.stat().st_size != size:
                continue
            with Image.open(present) as image:
                if dimensions and tuple(dimensions) != image.size:
                    continue
                image.verify()
            if present not in matches:
                matches.append(present)
        except (OSError, ValueError, SyntaxError):
            continue
    if len(matches) > 1:
        digests = set()
        for path in matches:
            with path.open("rb") as handle:
                digests.add(file_digest(handle, "sha256").digest())
        if len(digests) != 1:
            return None
    return sorted(matches, key=lambda p: p.as_posix().casefold())[0] if matches else None


def _project_sources(root, images):
    from HMBImageAssetLibrary import _manifest_asset_relative_path, _read_asset_manifest

    wanted = {row.get("asset_id") for row in images}
    results = defaultdict(list)
    if wanted:
        for entry in _read_asset_manifest(root).values():
            asset_id = entry.get("asset_id")
            if asset_id in wanted:
                relative = _manifest_asset_relative_path(root, entry)
                if relative:
                    results[asset_id].append(relative)
    return results


_IMPORT_FOLDERS = {"{project_dir}": "staticfiles", "{inputs}": "images"}


def _legacy_import_key(path):
    path = PureWindowsPath(path)
    name = path.name.casefold()
    if not name or name in {".", ".."} or any(char in name for char in ":{}"):
        return None
    if len(path.parts) == 3:
        macro, folder, _ = (part.casefold() for part in path.parts)
        if _IMPORT_FOLDERS.get(macro) == folder:
            return f"{macro}/{folder}/{name}"
    if path.is_absolute():
        if path.parent.name.casefold() == "staticfiles":
            return f"{{project_dir}}/staticfiles/{name}"
        if tuple(part.casefold() for part in path.parts[-4:-1]) == ("griptapenodes", "inputs", "images"):
            return f"{{inputs}}/images/{name}"
    return None


def _shot_preview_files(workdir, original):
    if original.parent.name.casefold() != "staticfiles":
        return ()
    previews = workdir / ".griptape-nodes-previews" / "staticfiles"
    return previews / (original.name + ".json"), previews / (original.name + ".webp")


def _shot_entry_present(path):
    """Only a confirmed absence may permit a neighbouring-shot fallback."""
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    except OSError:
        # Unreadable or disconnected source. Keep the authored wire intact.
        return True
    return True


def _matches_preview_source(value, original):
    """Compare a saved identity only. Never open a path from a preview sidecar."""
    if not isinstance(value, str) or not value or any(ord(c) < 32 for c in value):
        return False
    parts = value.replace("\\", "/").split("/")
    if any(part in {".", ".."} for part in parts):
        return False
    path = PureWindowsPath(value)
    if path.is_absolute():
        # Some Desktop builds serialized the author's local staticfiles
        # directory instead of the equivalent project macro.
        if not re.fullmatch(r"[a-zA-Z]:", path.drive):
            return False
        parts[0] = path.drive[0]
    elif not parts or parts[0].casefold() != "{project_dir}":
        return False
    if any(not part or part.endswith((" ", ".")) or any(c in part for c in ':*?"<>|') for part in parts):
        return False
    expected = _legacy_import_key(original)
    return bool(expected and expected.startswith("{project_dir}/staticfiles/")
                and _legacy_import_key(path) == expected)


def _verified_shot_preview(path, workdir, original, dimensions, *, loader_facts=None):
    """A replaced local import may still carry the first LoadImage size.
    Accept only a current-shot file corroborated by its own Griptape sidecar
    and a matching preview. Never turn the thumbnail into an original.
    """
    from PIL import Image, ImageChops, ImageStat
    files = _shot_preview_files(workdir, original)
    if not files:
        return False
    info, preview = (_readable(file, workdir) for file in files)
    if not info or not preview:
        return False
    try:
        if info.stat().st_size > 65536 or preview.stat().st_size > 8388608:
            return False
        saved = json.loads(info.read_text(encoding="utf-8-sig"))
        if not isinstance(saved, dict):
            return False
        meta = saved.get("artifact_metadata") or {}
        if (not isinstance(meta, dict) or saved.get("source_file_size") != path.stat().st_size
                or (meta.get("width"), meta.get("height")) != tuple(dimensions)
                or saved.get("preview_file_names") != preview.name
                or not _matches_preview_source(saved.get("source_macro_path"), original)):
            return False
        if loader_facts:
            absolute, size, fmt, channels = loader_facts
            if ((info, preview) != files or PureWindowsPath(saved["source_macro_path"]) not in (absolute, original)
                    or saved["source_file_size"] != size or meta.get("file_size") != size
                    or (channels and meta.get("channels") != channels)
                    or _image_format(meta.get("format")) != fmt):
                return False
        with Image.open(path) as image, Image.open(preview) as thumb:
            if loader_facts and (_image_format(image.format) != fmt or (channels and len(image.getbands()) != channels)):
                return False
            if (image.size != tuple(dimensions) or image.width * image.height > 64_000_000
                    or thumb.format != "WEBP" or max(thumb.size) > 2048 or max(thumb.size) < 128
                    or abs(image.width * thumb.height - image.height * thumb.width) > max(image.size)):
                return False
            target = image.convert("RGBA").resize(thumb.size, Image.Resampling.LANCZOS)
            delta = ImageStat.Stat(ImageChops.difference(target, thumb.convert("RGBA")))
            return max(delta.mean) < 5 and max(delta.rms) < 14
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return False


def _locate_images(workdir, root, state, import_sizes, saved_dimensions=None, *,
                   import_roots=None, loader_imports=None):
    from HMBImageAssetLibrary import _canonical_import_path, _import_identity_uid

    routing = state["shot_routing"]
    selected = {uid for shot in routing["shots"] for uid in shot.get("selected_source_uids", ())}
    workspace = state.get("image_bash_workspace") or {}
    selected.update(row.get("source_uid") for row in workspace.get("instances", ()))
    imports, registered = [], []
    for row in state["assets"]:
        kind = row.get("source_kind")
        registered_selection = kind == "project" and row.get("registered") and row["source_uid"] in selected
        if kind != "user" and not registered_selection:
            continue
        old = Path(row.get("path") or "")
        if registered_selection:
            if old.is_absolute() and not old.is_file():
                registered.append(row)
        elif key := _legacy_import_key(old):
            if old.is_absolute() and not old.is_file() and (
                    key.startswith("{project_dir}/") or old.as_posix().casefold() in (loader_imports or {})):
                imports.append(row)
            elif (not old.is_absolute() and (base := (import_roots or {}).get(key.split("/", 1)[0]))
                  and key in (loader_imports or {}) and not (base / old.parent.name / old.name).is_file()):
                imports.append(row)
    entries = _project_sources(root, registered)
    shot = _SHOT.fullmatch(workdir.name)
    neighbors = []
    if imports and shot:
        episode, number = shot.group(1).casefold(), int(shot.group(2))
        neighbors = sorted(directory for directory in workdir.parent.iterdir()
            if (other := _SHOT.fullmatch(directory.name)) and other.group(1).casefold() == episode
            and 0 < abs(int(other.group(2)) - number) <= 10)
    def locate(row):
        original = Path(row["path"])
        identity = (row["source_uid"], original.as_posix().casefold())
        dimensions = (saved_dimensions or {}).get(identity, (row.get("width"), row.get("height")))
        size = import_sizes.get(identity[1])
        aliases = ()
        if row.get("source_kind") == "user" and identity[1] in (loader_imports or {}):
            loader_dimensions, size, aliases = loader_imports[identity[1]]
            if all(type(v) is int and v > 0 for v in dimensions) and tuple(dimensions) != loader_dimensions:
                return None
            dimensions = loader_dimensions
            aliases = tuple(alias for alias in aliases if not Path(alias).is_file())
        if not all(isinstance(v, int) and v > 0 for v in dimensions):
            return None
        if row.get("source_kind") == "user":
            # The saved workflow's shot wins over a same-named neighbouring
            # cut. An ambiguous or changed original cannot fall through to it.
            local = [workdir / sub / original.name for sub in ("source/img", "source", "image")]
            has_preview = any(_shot_entry_present(item) for item in _shot_preview_files(workdir, original))
            if has_preview or any(_shot_entry_present(candidate) for candidate in local):
                path = _unique_media(local, workdir, dimensions, size)
                if path is None and size and has_preview:
                    path = _unique_media(local, workdir, dimensions)
                # A same-size edit can also change the image. A shot-specific
                # preview must agree even when the saved byte count matches.
                if path is not None and has_preview and not _verified_shot_preview(path, workdir, original, dimensions):
                    return None
            else:
                candidates = [directory / "source" / sub / original.name
                              for directory in neighbors for sub in ("", "img")]
                path = _unique_media(candidates, root.parent, dimensions, size)
            if path is None:
                return None
            uid = _import_identity_uid("path", _canonical_import_path(path.as_posix()))
            return row, path, uid, "", dimensions, aliases
        candidates = [root / relative for relative in entries[row["asset_id"]]
                      if Path(relative).name.casefold() == original.name.casefold()]
        path = _unique_media(candidates, root, dimensions)
        if path is None:
            return None
        relative = path.relative_to(root).as_posix()
        library_id = sha256(f"{state['project_id']}\n{relative.casefold()}".encode()).hexdigest()[:24]
        return row, path, f"project:{library_id}", relative, dimensions, ()

    with ThreadPoolExecutor(max_workers=4, thread_name_prefix="hmb-shared-reference") as workers:
        return [found for found in workers.map(locate, imports + registered) if found is not None]


def _image_artifact(value):
    path = getattr(value, "value", None)
    if not isinstance(path, str) or not isinstance(getattr(value, "meta", None), dict):
        return "", None
    size = value.meta.get("size_bytes")
    return PureWindowsPath(path).as_posix().casefold(), size if type(size) is int and size > 0 else None


def _saved_loader_imports(loaders):
    """Use image metadata only from a Load Image wired to IMAGE_IMPORT_IN."""
    facts = defaultdict(set)
    aliases = defaultdict(set)
    sizes = {}
    for loader in loaders:
        paths = (loader.get_parameter_value("path"), loader.parameter_output_values.get("path"))
        path_keys = {_legacy_import_key(path) for path in paths if isinstance(path, str)}
        for value in (loader.parameter_output_values.get("image"), loader.get_parameter_value("image")):
            key, size = _image_artifact(value)
            if key and size is not None:
                sizes.setdefault(key, size)
            macro = _legacy_import_key(key)
            if not size or not macro or macro not in path_keys:
                continue
            dimensions = value.meta.get("width"), value.meta.get("height")
            if not all(type(v) is int and v > 0 for v in dimensions):
                continue
            for reference in {macro, key}:
                facts[reference].add((dimensions, size))
                aliases[reference].update((macro, key))
    imports = {key: (*next(iter(rows)), tuple(sorted(aliases[key])))
               for key, rows in facts.items() if len(rows) == 1}
    return sizes, imports


def _repoint(value, paths):
    if isinstance(value, str):
        return paths.get(PureWindowsPath(value).as_posix().casefold(), value)
    if isinstance(value, list):
        return [_repoint(item, paths) for item in value]
    original, _ = _image_artifact(value)
    if original in paths:
        result = copy(value)
        result.value = paths[original]
        return result
    return value


def _image_format(value):
    fmt = str(value).upper()
    return "JPEG" if fmt == "JPG" else fmt


def _direct_loader_facts(loader, target, slot):
    """A native loader must agree with its own outputs and the one saved recipient."""
    inputs, outputs = loader.parameter_values, loader.parameter_output_values
    macro = inputs.get("path")
    artifact = inputs.get("image")
    author = getattr(artifact, "value", None)
    if (inputs.get("mask_channel", "none") != "none" or not isinstance(macro, str)
            or not macro.casefold().startswith("{project_dir}") or not _matches_preview_source(macro, macro)
            or not _matches_preview_source(author, macro)):
        return None
    original, absolute = PureWindowsPath(macro), PureWindowsPath(author)
    if (not absolute.is_absolute() or absolute.drive.casefold() not in {"c:", "d:"}
            or absolute.parent.parent.name.casefold() != "griptapenodes"
            or original.suffix.casefold() not in {".png", ".jpg", ".jpeg", ".webp"}):
        return None
    metadata = getattr(artifact, "meta", None)
    if not isinstance(metadata, dict):
        return None
    dimensions = metadata.get("width"), metadata.get("height")
    size, fmt, channels = metadata.get("size_bytes"), _image_format(metadata.get("format")), metadata.get("channels")
    if (not all(type(n) is int and n > 0 for n in (*dimensions, size))
            or (channels is not None and (type(channels) is not int or channels not in range(1, 5)))
            or dimensions[0] * dimensions[1] > 64_000_000 or fmt not in {"PNG", "JPEG", "WEBP"}):
        return None
    for value in (artifact, outputs.get("path"), outputs.get("image"), target.parameter_values.get(slot)):
        text = getattr(value, "value", value)
        meta = getattr(value, "meta", {})
        if (not _matches_preview_source(text, original) or PureWindowsPath(text) not in (original, absolute)
                or not isinstance(meta, dict) or meta.get("content_hash")
                or _image_format(meta.get("format", fmt)) != fmt
                or any(meta.get(key, metadata.get(key)) != metadata.get(key)
                       for key in ("width", "height", "size_bytes", "channels", "colorSpace", "hasAlpha"))):
            return None
    return original, absolute, dimensions, size, fmt, channels


def _direct_loader_bindings(nodes, wires, workflow):
    """Limit migration to passive, unambiguous Load Image → reference list edges."""
    from _hmb_connection_management import _busy, is_detached

    by_name = {node.name: node for node in nodes}
    outgoing = defaultdict(list)
    incoming = defaultdict(list)
    for source, port, target, slot in wires:
        outgoing[source].append((port, target, slot))
        incoming[target, slot].append(source)
    bindings = {}
    for name, edges in outgoing.items():
        loader = by_name.get(name)
        if (not loader or _kind(loader, "Griptape Nodes Library") != "LoadImage" or len(edges) != 1
                or (name, "image") in incoming or (name, "path") in incoming):
            continue
        port, receiver, slot = edges[0]
        target = by_name.get(receiver)
        recovering = getattr(target, "_generation_recovery_blocks_new_submission", None)
        if (port not in {"image", "path"} or not target or len(incoming[receiver, slot]) != 1
                or not isinstance(slot, str) or not re.fullmatch(r"reference_images_ParameterListUniqueParamID_[0-9a-f]{32}", slot)
                or (_kind(target) not in {"HMBImageGeneration", "HMBSeedanceGeneration"}
                    and _kind(target, "Griptape Nodes Library") != "Seedance25VideoGeneration")
                or any(getattr(node, "workflow", None) is not workflow or _busy(node) or is_detached(node)
                       for node in (loader, target))
                or getattr(target, "_hmb_render_edit_lock", None) or (callable(recovering) and recovering())
                or target.parameter_values.get("HMB_SEEDANCE_ONLY_REFERENCE_DIGESTS")
                or target.parameter_output_values.get(slot) is not None):
            continue
        if facts := _direct_loader_facts(loader, target, slot):
            bindings[name] = facts
    return bindings


def _locate_direct_loaders(workdir, root, project_dir, bindings):
    """No neighbours, no thumbnail upscaling and no alias fallback over an existing file."""
    if (not bindings or not project_dir or not project_dir.is_dir() or not _SHOT.fullmatch(workdir.name)
            or workdir.parent != root.parent / "pipelines" / "shot" / "ai_shot"):
        return {}
    from PIL import Image

    shot = workdir.name.rstrip("_").casefold()
    identities = defaultdict(set)
    for facts in bindings.values():
        identities[facts[0]].add(facts)

    def locate(facts):
        original, absolute, dimensions, size, fmt, channels = facts
        if len(identities[original]) != 1 or not Path(absolute.anchor).is_dir():
            return None
        if any(code.replace("_", "").casefold() != shot
               for code in re.findall(r"e\d{3}_?s\d{3}c\d{3}", original.name, re.I)):
            return None
        authored = (Path(absolute), project_dir / "staticfiles" / original.name, workdir / "staticfiles" / original.name)
        if (any(_shot_entry_present(item) for item in authored)
                or not all(item.is_file() for item in _shot_preview_files(workdir, original))):
            return None
        try:
            candidates = [workdir / sub / original.name for sub in ("source/img", "source", "image")]
            present = [item for item in candidates if _shot_entry_present(item)]
            if len(present) != 1 or _unique_media(present, workdir, dimensions, size) != present[0]:
                return None
            if (_verified_shot_preview(present[0], workdir, original, dimensions,
                                       loader_facts=(absolute, size, fmt, channels))
                    and not any(_shot_entry_present(item) for item in authored)):
                return present[0]
        except (OSError, ValueError, SyntaxError, RuntimeError, Image.DecompressionBombError):
            return None
        return None

    unique = tuple(dict.fromkeys(bindings.values()))
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="hmb-direct-reference") as workers:
        found = dict(zip(unique, workers.map(locate, unique)))
    return {name: found[facts] for name, facts in bindings.items() if found[facts]}


def _commit_direct_loaders(nodes, wires, bindings, found):
    by_name = {node.name: node for node in nodes}
    for source, _, receiver, slot in wires:
        if source not in found:
            continue
        loader, target = by_name[source], by_name[receiver]
        paths = {item.as_posix().casefold(): found[source].as_posix() for item in bindings[source][:2]}
        # Only change retained media values. Do not invoke generation, connection
        # callbacks or reference-digest updates on the receiving node.
        target.parameter_values[slot] = _repoint(target.parameter_values[slot], paths)
        for key in ("path", "image"):
            loader.parameter_values[key] = _repoint(loader.parameter_values[key], paths)
            loader.parameter_output_values[key] = _repoint(loader.parameter_output_values[key], paths)


def _commit_images(image, prompt, loaders, current, changes):
    from HMBImageAssetLibrary import _remap_shot_routing_source_uid

    state = deepcopy(current)
    rows = {row["source_uid"]: row for row in state["assets"]}
    paths = {}
    aliases = {}
    imported = dict(getattr(image, "_hmb_import_media_by_uid", {}))
    for old, path, uid, relative, dimensions, artifact_paths in changes:
        row = rows[old["source_uid"]]
        if uid in rows and uid != old["source_uid"]:
            duplicate = rows[uid]
            if any(uid in shot["selected_source_uids"] for shot in state["shot_routing"]["shots"]):
                continue  # Never collapse two user-authored slots.
            state["assets"].remove(duplicate)
        if not relative:
            row["media_ref_kind"] = "path"
            old_key = PureWindowsPath(old["path"]).as_posix().casefold()
            paths[old_key] = path.as_posix()
            paths[_legacy_import_key(old["path"])] = path.as_posix()
            for artifact_path in artifact_paths:
                paths[artifact_path] = path.as_posix()
            imported.pop(old["source_uid"], None)
            imported[uid] = path.as_posix()
        row.update(source_uid=uid, asset_library_id=uid.removeprefix("project:"), path=path.as_posix(),
                   width=dimensions[0], height=dimensions[1], thumbnail_url="", media_signature="", catalog_file_stamp="")
        if uid != old["source_uid"]:
            aliases[old["source_uid"]] = uid
        if relative:
            row.update(relative_path=relative, registration_relative_path=relative)
        _remap_shot_routing_source_uid(state, old["source_uid"], uid)
    for node, names in [(loader, ("path", "image")) for loader in loaders] + [
            (image, tuple(name for name in image.parameter_values if name.startswith("IMAGE_IMPORT_IN")))]:
        for name in names:
            param = node.get_parameter_by_name(name)
            if param is None:
                continue
            value = node.parameter_values.get(name)
            updated = _repoint(value, paths)
            if updated != value:
                node.set_parameter_value(name, updated, initial_setup=True, emit_change=False)
            value = node.parameter_output_values.get(name)
            updated = _repoint(value, paths)
            if updated != value:
                node.parameter_output_values[name] = updated
    if prompt is not None:
        prompt._hmb_legacy_image_aliases = aliases
    image._replace_import_media(imported)
    image._hmb_commit_restored_image_media(state)


def _video_paths(state, root, workdir, inputs_root):
    replacements = {}
    active_shot = _SHOT.fullmatch(workdir.name)
    for video in state.get("videos", ()):
        origin = video.get("import_source_path")
        stored = video.get("video_path")
        project_copy = video.get("project_video_path")
        if (video.get("generation_role") != "imported"
                or not isinstance(origin, str) or not origin or not isinstance(stored, str) or not stored):
            continue
        current = Path(stored)
        source = Path(origin)
        if not current.is_absolute() or not source.is_absolute() or current.is_file():
            continue
        if (source.name.casefold() != str(video.get("label", "")).casefold()
                or source.suffix.lower() not in {".mp4", ".mov"}):
            continue
        if not project_copy:
            path = _readable(source, root)
        else:
            parts = PureWindowsPath(project_copy).parts
            old_shot = _SHOT.fullmatch(source.parent.name)
            if (inputs_root is None or len(parts) != 3
                    or tuple(part.casefold() for part in parts[:2]) != ("{inputs}", "videos")
                    or not re.fullmatch(re.escape(source.stem) + r"(?:_\d{3})?" + re.escape(source.suffix), parts[2], re.I)
                    or (inputs_root / "videos" / parts[2]).is_file()
                    or current != source or not active_shot or not old_shot
                    or active_shot[1].casefold() != old_shot[1].casefold()
                    or abs(int(active_shot[2]) - int(old_shot[2])) > 10):
                continue
            # Recover the exact original name under the same shot's Maya source.
            path = _readable(workdir.parent / source.parent.name / "source" / "maya" / source.name, root)
        if path is not None:
            replacements[video["video_uid"]] = path.as_posix()
    return replacements


def _picker_bindings(catalog, state, generators, wires, image, picker, prompt):
    """Match fully disjoint legacy channels only with corroborating per-shot paths and wires."""
    old_channel = state.get("channel_uuid")
    if not old_channel or old_channel == catalog["channel_uuid"]:
        return {}
    old_rows, new_rows = state.get("picker_shots", ()), catalog["shots"]
    names = lambda row: str(row["name"]).casefold().rstrip("_")
    by_name = {names(row): row for row in new_rows}
    if not old_rows or len(old_rows) != len(new_rows) or len(by_name) != len(new_rows):
        return {}
    if {names(row) for row in old_rows} != set(by_name) or len({names(row) for row in old_rows}) != len(old_rows):
        return {}
    if (image.name,"SHOT_ASSET_OUT",prompt.name,"SHOT_ASSET_IN") not in wires:
        return {}
    if any(target == prompt.name and output in {"SHOT_PICKER_IN", "PICKER_IN"} for _,_,target,output in wires):
        return {}
    videos = {row["video_uid"]: row for row in state["videos"]}
    mapped = {}
    for row in old_rows:
        label = names(row)
        if not _SHOT.fullmatch(label) or row.get("bound_shot_uuid") in (None, ""):
            return {}
        uids = row.get("selected_video_uids") or []
        if not uids or any(uid not in videos or not re.match(re.escape(label) + r"(?:_|\.)",
                Path(videos[uid].get("import_source_path") or videos[uid].get("video_path") or "").name.casefold()) for uid in uids):
            return {}
        mapped[row["bound_shot_uuid"]] = by_name[label]
    if len(mapped) != len(old_rows) or mapped.keys() & {item["shot_uuid"] for item in new_rows}:
        return {}
    bound = [node for node in generators if node.get_parameter_value("shot_channel_uuid") == old_channel]
    if not bound or any(node.get_parameter_value("shot_uuid") not in mapped or
        names({"name":node.get_parameter_value("shot_name")}) != names(mapped[node.get_parameter_value("shot_uuid")]) or
        (picker.name,"SHOT_PICKER_OUT",node.name,"SHOT_PICKER_IN") not in wires for node in bound):
        return {}
    return mapped


def _retire_orphan_fences(engine, flow):
    from _hmb_connection_management import FENCES, _fences, _inventory, _missing_records, _persist, _record_key, is_detached

    nodes, parents = _inventory(engine)
    for node in flow.nodes.values():
        if is_detached(node) or not _fences(node):
            continue
        missing, invalid = _missing_records(node, nodes, parents, flow.name)
        if missing and not invalid:
            keys = {_record_key(row) for row in missing}
            _persist(engine, node, {FENCES:[row for row in _fences(node) if _record_key(row) not in keys]})


def _rebind_picker(picker, state, mapped, catalog, generators):
    old_channel = state["channel_uuid"]
    for key in _DIVERGED_FIELDS:
        state[key] = catalog["channel_uuid"]
    state.update(shot_publisher_instance_uuid=catalog["publisher_instance_uuid"],
                 accepted_shot_catalog_publisher_instance_uuid=catalog["publisher_instance_uuid"],
                 accepted_shot_catalog_generation=catalog["generation"],
                 accepted_shot_catalog_metadata_sha256=catalog["metadata_sha256"])
    for row in state["picker_shots"]:
        shot = mapped[row["bound_shot_uuid"]]
        row.update(bound_shot_uuid=shot["shot_uuid"],name=shot["name"],number=shot["number"])
    for row in state.get("shot_selections", ()):
        shot = mapped.get(row.get("shot_uuid"))
        if shot:
            row.update(shot_uuid=shot["shot_uuid"],name=shot["name"],number=shot["number"])
    selected = mapped.get(state.get("shot_uuid"))
    if selected:
        state.update(shot_uuid=selected["shot_uuid"],shot_name=selected["name"],shot_number=selected["number"])
    picker._hmb_shot_catalog_snapshot = None
    for node in generators:
        if node.get_parameter_value("shot_channel_uuid") == old_channel:
            shot = mapped[node.get_parameter_value("shot_uuid")]
            for key,value in {"shot_channel_uuid":catalog["channel_uuid"], "shot_uuid":shot["shot_uuid"],
                              "shot_number":shot["number"], "shot_name":shot["name"]}.items():
                node.set_parameter_value(key,value,initial_setup=True,emit_change=False)


def _image_selection(state):
    routing = state["shot_routing"]
    return (state.get("project_id"), state.get("project_root"), routing["channel_uuid"],
            tuple((row["shot_uuid"], tuple(row["selected_source_uids"])) for row in routing["shots"]))


def _picker_selection(state):
    return (state.get("channel_uuid"), tuple((row["workspace_uuid"], row.get("bound_shot_uuid"),
                tuple(row["selected_video_uids"])) for row in state.get("picker_shots", ())))


async def restore_shared_shot_media(engine, flow, prompt):
    """Plan read-only recovery off-loop, then update only this hydrated workflow."""
    from griptape_nodes.files.file import File
    from _hmb_connection_management import is_detached
    from _hmb_shot_routing import _mark_authoritative
    from _hmb_workflow_migration import _edge_records, _engine_has_running_flow, read_shared_media_for_migration

    nodes = tuple(flow.nodes.values())
    images = [node for node in nodes if _kind(node) == "HMBImageAssetLibrary"]
    pickers = [node for node in nodes if _kind(node) == "HMBVideoPickerLibrary"]
    if len(images) != 1 or len(pickers) > 1 or is_detached(images[0]) or (prompt is not None and is_detached(prompt)):
        return {}
    image = images[0]
    picker = pickers[0] if pickers and not is_detached(pickers[0]) else None
    generators = [node for node in nodes if _kind(node) == "HMBSeedanceGeneration" and not is_detached(node)]
    def edge_snapshot():
        keys = ("source_node_name","source_parameter_name","target_node_name","target_parameter_name")
        return {tuple(edge[key] for key in keys) for edge in _edge_records(engine, set(flow.nodes))}
    wires = edge_snapshot()
    loaders = [node for node in nodes if _kind(node,"Griptape Nodes Library") == "LoadImage" and any(
            source == node.name and port in {"image", "path"} and target == image.name and input_name.startswith("IMAGE_IMPORT_IN")
            for source,port,target,input_name in wires)]
    def generator_bindings():
        return tuple(tuple(node.get_parameter_value(key) for key in (
            "shot_channel_uuid", "shot_uuid", "shot_number", "shot_name")) for node in generators)
    original_bindings = generator_bindings()
    image_state = image._current_state()
    picker_state = picker._picker_state() if picker else {}
    root = Path(image_state.get("project_root") or "")
    if not root.is_absolute() or not image_state.get("project_id"):
        return {}
    try:
        workdir = Path(File("{workflow_dir}",workflow=image.workflow).resolve())
    except (AttributeError, OSError, ValueError, RuntimeError):
        return {}
    if not workdir.is_absolute():
        return {}
    sizes, loader_imports = _saved_loader_imports(loaders)
    direct_bindings = _direct_loader_bindings(nodes, wires, image.workflow)
    import_roots = {}
    for macro in _IMPORT_FOLDERS:
        try:
            path = Path(File(macro, workflow=image.workflow).resolve())
        except (AttributeError, OSError, ValueError, RuntimeError):
            continue
        if path.is_absolute():
            import_roots[macro] = path
    finish_saved_image_dimensions(image)
    saved_dimensions = getattr(image, "_hmb_legacy_saved_image_dimensions", None)
    def read_sources():
        resolved_root = root.resolve(strict=True)
        resolved_workdir = workdir.resolve(strict=True)
        if not resolved_workdir.is_relative_to(resolved_root.parent) or not resolved_workdir.is_dir():
            return [], {}, {}
        return (_locate_images(resolved_workdir,resolved_root,image_state,sizes,saved_dimensions,
                               import_roots=import_roots,loader_imports=loader_imports),
                _video_paths(picker_state,resolved_root.parent,resolved_workdir,import_roots.get("{inputs}")),
                _locate_direct_loaders(resolved_workdir, resolved_root, import_roots.get("{project_dir}"), direct_bindings))
    try:
        with read_shared_media_for_migration(engine, flow.name):
            changes, videos, direct = await asyncio.wait_for(asyncio.to_thread(read_sources), timeout=45)
    except TimeoutError:
        return {"status": "share_timeout"}
    except (OSError, ValueError):
        return {"status": "share_unavailable"}
    live_images = image._current_state()
    live_picker = picker._picker_state() if picker else {}
    if (_engine_has_running_flow(engine) or tuple(flow.nodes.values()) != nodes or getattr(image.workflow,"closed",False)
            or wires != edge_snapshot() or _image_selection(live_images) != _image_selection(image_state)
            or generator_bindings() != original_bindings or _saved_loader_imports(loaders) != (sizes, loader_imports)
            or _picker_selection(live_picker) != _picker_selection(picker_state)):
        return {"status": "selection_changed", "image_candidates": len(changes), "video_candidates": len(videos)}
    live_rows = {row["source_uid"]:row.get("path") for row in live_images["assets"]}
    changes = [item for item in changes if live_rows.get(item[0]["source_uid"]) == item[0]["path"]]
    saved_videos = {row["video_uid"]: (row.get("video_path"),row.get("import_source_path"),row.get("project_video_path"))
                     for row in picker_state.get("videos", ())}
    videos = {row["video_uid"]: videos[row["video_uid"]] for row in live_picker.get("videos", ())
              if row["video_uid"] in videos and saved_videos[row["video_uid"]] ==
              (row.get("video_path"),row.get("import_source_path"),row.get("project_video_path"))}
    with engine.context_manager.flow(flow):
        if changes:
            _commit_images(image,prompt,loaders,live_images,changes)
        if direct and direct_bindings == _direct_loader_bindings(nodes, wires, image.workflow):
            _commit_direct_loaders(nodes, wires, direct_bindings, direct)
        else:
            direct = {}
        catalog = image._hmb_shot_routing_catalog()
        mapped = _picker_bindings(catalog,live_picker,generators,wires,image,picker,prompt) if picker and prompt is not None else {}
        if picker and (videos or mapped):
            current = deepcopy(live_picker)
            for row in current.get("videos", ()):
                if row["video_uid"] in videos:
                    row.update(video_path=videos[row["video_uid"]],project_video_path="",video_url="",thumbnail_url="",
                               thumbnail_runtime_id="",thumbnail_source_signature="")
            if mapped:
                _rebind_picker(picker,current,mapped,catalog,generators)
                _retire_orphan_fences(engine,flow)
            picker._write_state(current)
            if mapped:
                picker._hmb_restore_accepted_shot_catalog(catalog)
    if changes or mapped or videos:
        for node in (node for node in (image, prompt, picker, *generators) if node is not None):
            _mark_authoritative(node)
        _LOG.info("Restored shared Shot references for %s",flow.name)
    return {"images":len(changes),"videos":len(videos),"picker_bindings":len(mapped),
            **({"direct_loaders": len(direct)} if direct else {})}
