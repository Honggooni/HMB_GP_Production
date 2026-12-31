"""Exercise the saved Load Image path handoff without opening a user graph."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import json
import os
import sys
import tempfile

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, os.environ.get("HMB_IMAGE_ASSET_TEST_ROOT", str(ROOT)))

import HMBImageAssetLibrary as library
from _hmb_legacy_shared_media import (
    _commit_direct_loaders, _commit_images, _direct_loader_bindings, _locate_direct_loaders, _locate_images,
    finish_saved_image_dimensions, stage_saved_image_dimensions,
)
from _hmb_workflow_migration import restore_current_flow_ui


def check_dimension_capture():
    node = SimpleNamespace()
    row = {"source_uid": "a", "path": r"D:\missing\Original.PNG", "width": 640, "height": 360}
    state = {"assets": [row], "padding": "x" * 65536}
    wire = json.dumps(state)
    expected = {("a", "d:/missing/original.png"): (640, 360)}
    with patch.object(json, "loads", wraps=json.loads) as decode:
        stage_saved_image_dimensions(node, wire)
        parsed = library._parse_mapping(wire)
        finish_saved_image_dimensions(node, wire, parsed)
        parsed["assets"][0]["width"] = 0
        assert decode.call_count == 1
        assert node._hmb_pending_image_dimensions_wire is None
        assert node._hmb_legacy_saved_image_dimensions == expected
    # Modified setter inputs, an omitted setter and two successive requests
    # must all retain the original, unnormalized dimensions.
    stage_saved_image_dimensions(node, wire)
    finish_saved_image_dimensions(node, wire + " ", parsed)
    assert node._hmb_legacy_saved_image_dimensions == expected
    stage_saved_image_dimensions(node, wire)
    finish_saved_image_dimensions(node)
    assert node._hmb_legacy_saved_image_dimensions == expected
    stage_saved_image_dimensions(node, wire)
    stage_saved_image_dimensions(node, {"assets": [dict(row, width=720)]})
    finish_saved_image_dimensions(node, wire, parsed)
    assert list(node._hmb_legacy_saved_image_dimensions.values()) == [(720, 360)]
    stage_saved_image_dimensions(node, "{" + " " * 65536)
    finish_saved_image_dimensions(node, wire, {})
    stage_saved_image_dimensions(node, json.dumps(dict(state, assets=None)))
    finish_saved_image_dimensions(node)
    assert list(node._hmb_legacy_saved_image_dimensions.values()) == [(720, 360)]
    assert node._hmb_pending_image_dimensions_wire is None


def check_local_selection(folder):
    project = folder / "fixture"
    root = project / "Ai_Ct_image"
    root.mkdir(parents=True)
    shot = project / "pipelines/shot/ai_shot/e205s074c001__"
    other = shot.parent / "e205s075c001__"
    current = shot / "source/img/test.png"
    duplicate = shot / "image/test.png"
    neighbour = other / "source/img/test.png"
    sidecar = shot / ".griptape-nodes-previews/staticfiles/test.png.json"
    preview = sidecar.with_suffix(".webp")
    for file in (current, duplicate, neighbour, sidecar):
        file.parent.mkdir(parents=True)
    dimensions = (320, 180)
    actual = Image.new("RGB", dimensions, (18, 90, 180))
    different = Image.new("RGB", dimensions, (214, 71, 18))
    # Same dimensions and byte count do not establish image identity.
    different.save(neighbour, compress_level=0)
    prior_size = neighbour.stat().st_size
    reference = "{project_dir}/staticfiles/test.png"
    state, _ = library._merge_import_input({}, [reference], defer_thumbnail=True)
    loader = {reference: (dimensions, prior_size, (reference,))}

    def locate():
        return [item[1] for item in _locate_images(
            shot, root, state, {}, import_roots={"{project_dir}": folder / "local"}, loader_imports=loader,
        )]

    actual.save(current, compress_level=0)
    different.save(duplicate)
    assert current.stat().st_size == prior_size != duplicate.stat().st_size
    assert locate() == [current], "A local size match must win without requiring a preview."
    different.save(duplicate, compress_level=0)
    assert duplicate.stat().st_size == prior_size
    assert not locate(), "Different local originals with equal sizes must never be merged."
    duplicate.unlink()
    actual.save(current)
    assert current.stat().st_size != prior_size
    assert not locate(), "A changed local file must not fall through to an exact-size neighbour."
    info = {
        "source_file_size": current.stat().st_size,
        "artifact_metadata": {"width": dimensions[0], "height": dimensions[1]},
        "preview_file_names": preview.name,
        "source_macro_path": reference,
    }
    sidecar.write_text(json.dumps(info), encoding="utf-8")
    different.resize((160, 90)).save(preview, lossless=True)
    assert not locate(), "A different preview cannot verify the current original."
    actual.resize((160, 90)).save(preview, lossless=True)
    assert locate() == [current], "Only the matched current-shot original is usable."
    for legacy in (r"C:\Users\author\Documents\GriptapeNodes\staticfiles\test.png",
                   "D:/Griptape/staticfiles/TEST.PNG", r"{project_dir}\staticfiles\test.png"):
        sidecar.write_text(json.dumps({**info, "source_macro_path": legacy}), encoding="utf-8")
        assert locate() == [current]
        different.resize((160, 90)).save(preview, lossless=True)
        assert not locate(), "An old path cannot override a different preview."
        actual.resize((160, 90)).save(preview, lossless=True)
    for mismatch in (
        {"source_file_size": prior_size},
        {"source_macro_path": "{project_dir}/staticfiles/other.png"},
        {"source_macro_path": "D:/other/test.png"},
        {"source_macro_path": "D:/Griptape/../staticfiles/test.png"},
        {"source_macro_path": "D:/Griptape/staticfiles/test.png:stream"},
        {"source_macro_path": "//host/share/staticfiles/test.png"},
        {"source_macro_path": "{inputs}/images/test.png"},
        {"source_macro_path": None},
        {"artifact_metadata": {"width": dimensions[0], "height": 1}},
        {"preview_file_names": "other.webp"},
    ):
        sidecar.write_text(json.dumps({**info, **mismatch}), encoding="utf-8")
        assert not locate(), mismatch
    sidecar.write_text("invalid", encoding="utf-8")
    assert not locate()
    actual.save(current, compress_level=0)
    assert current.stat().st_size == prior_size
    sidecar.write_text(json.dumps({**info, "source_file_size": prior_size}), encoding="utf-8")
    assert locate() == [current]
    different.resize((160, 90)).save(preview, lossless=True)
    assert not locate(), "A size match cannot override contradictory preview content."
    actual.resize((160, 90)).save(preview, lossless=True)
    current.unlink()
    assert not locate(), "A missing original with its own preview cannot be replaced by a different shot."
    preview.unlink()
    assert not locate(), "A partial current-shot sidecar still prevents neighbour substitution."
    sidecar.unlink()
    assert locate() == [neighbour], "Keep historical shared imports without competing shot evidence."
    assert neighbour.stat().st_size == prior_size


def check_direct_reference(folder):
    root = folder / "project/Ai_Ct_image"
    shot = root.parent / "pipelines/shot/ai_shot/e205s080c001__"
    source = shot / "source/frame.png"
    preview = shot / ".griptape-nodes-previews/staticfiles/frame.png.webp"
    sidecar = preview.with_suffix(".json")
    local = folder / "current"
    active = local / "staticfiles/frame.png"
    for path in (source, preview, active):
        path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (320, 180), (10, 90, 180))
    image.save(source)
    image.resize((160, 90)).save(preview, lossless=True)
    macro = "{project_dir}/staticfiles/frame.png"
    author = r"C:\Users\former\Documents\GriptapeNodes\staticfiles\frame.png"
    size = source.stat().st_size
    meta = dict(width=320, height=180, format="PNG", size_bytes=size)
    info = dict(source_macro_path=author, source_file_size=size, preview_file_names=preview.name,
                artifact_metadata=dict(width=320, height=180, format="PNG", file_size=size))
    workflow = object()
    slot = "reference_images_ParameterListUniqueParamID_" + "a" * 32
    original = SimpleNamespace(value=author, meta=meta)
    output = SimpleNamespace(value=macro, meta={})
    loader = SimpleNamespace(name="source", workflow=workflow,
        metadata={"library": "Griptape Nodes Library", "node_type": "LoadImage"},
        parameter_values=dict(path=macro, image=original, mask_channel="none"),
        parameter_output_values=dict(path=author, image=output))
    target = SimpleNamespace(name="generator", workflow=workflow,
        metadata={"library": "HMB_GP_Production", "node_type": "HMBImageGeneration"},
        parameter_values={slot: output, "prompt": "unchanged"}, parameter_output_values={})
    nodes = (loader, target)
    wires = {("source", "image", "generator", slot)}

    def snapshot(edges=wires):
        return _direct_loader_bindings(nodes, edges, workflow)

    saved = snapshot()
    assert set(saved) == {"source"}

    def locate():
        return _locate_direct_loaders(shot, root, local, saved)

    assert not locate(), "A filename, dimensions and byte count alone are insufficient."
    sidecar.write_text(json.dumps(info), encoding="utf-8")
    assert locate() == {"source": source}
    assert not _locate_direct_loaders(shot, root.parent / "other/Ai_Ct_image", local, saved)
    conflicting = list(saved["source"])
    conflicting[3] = size + 1
    assert not _locate_direct_loaders(shot, root, local, {**saved, "other": tuple(conflicting)})
    other_shot = shot.parent / "e205s081c001__"
    assert not _locate_direct_loaders(other_shot, root, local, saved)
    image.save(active)
    assert not locate(), "A usable current project import must stay untouched."
    active.unlink()
    duplicate = shot / "image/frame.png"
    duplicate.parent.mkdir()
    image.save(duplicate)
    assert not locate(), "Do not choose between two candidate files, even identical copies."
    duplicate.unlink()
    for mismatch in ({"source_macro_path": author.replace("former", "different")},
                     {"artifact_metadata": {**info["artifact_metadata"], "file_size": size + 1}},
                     {"artifact_metadata": {**info["artifact_metadata"], "format": "JPEG"}}):
        sidecar.write_text(json.dumps({**info, **mismatch}), encoding="utf-8")
        assert not locate()
    sidecar.write_text(json.dumps(info), encoding="utf-8")
    Image.new("RGB", (160, 90), (240, 100, 10)).save(preview)
    assert not locate(), "The sidecar's actual image must match."
    image.resize((160, 90)).save(preview, lossless=True)
    assert not snapshot(wires | {("another", "image", "source", "image")})
    assert not snapshot(wires | {("source", "path", "other", "path")})
    assert not snapshot(wires | {("another", "image", "generator", slot)})
    assert not snapshot({("source", "image", "generator", "manual_slot")})
    for node in nodes:
        with patch.object(node, "lock", True, create=True):
            assert not snapshot()
        with patch.object(node, "_hmb_process_running", True, create=True):
            assert not snapshot()
        with patch.dict(node.metadata, {"hmb_connection_management_v1": {"version": 1, "detached": True}}):
            assert not snapshot()
    with patch.object(target, "_generation_recovery_blocks_new_submission", lambda: True, create=True):
        assert not snapshot()
    with patch.dict(target.parameter_values, {slot: "other.png"}):
        assert not snapshot()
    with patch.dict(target.parameter_values, {"HMB_SEEDANCE_ONLY_REFERENCE_DIGESTS": {"saved": "hash"}}):
        assert not snapshot()
    with patch.dict(output.meta, {"size_bytes": size + 1}):
        assert not snapshot()
    with patch.dict(original.meta, {"content_hash": "existing"}):
        assert not snapshot()
    with patch.dict(loader.parameter_values, {"mask_channel": "alpha"}):
        assert not snapshot()
    found = locate()
    assert found and saved == snapshot()
    _commit_direct_loaders(nodes, wires, saved, found)
    for store in (loader.parameter_values, loader.parameter_output_values):
        assert store["path"] == store["image"].value == source.as_posix()
    assert target.parameter_values[slot].value == source.as_posix()
    assert target.parameter_values["prompt"] == "unchanged" and not target.parameter_output_values
    assert original.value == author and output.value == macro and not snapshot()


def check_restore(folder):
    node = library.HMBImageAssetLibrary(name="Legacy Images")
    node.metadata.update(library="HMB_GP_Production", node_type="HMBImageAssetLibrary")
    flow = SimpleNamespace(nodes={node.name: node})
    # The SDK-free fixture has no dynamic native loader slots. Supply their
    # retained values only, exactly as a restore of four path wires would.
    macros = [f"{{project_dir}}/staticfiles/saved-{index}.png" for index in range(4)]
    state, _ = library._merge_import_input(node._current_state(), macros, defer_thumbnail=True)
    channel = state["shot_routing"]["channel_uuid"]
    shot = state["shot_routing"]["shots"][0]
    prior_ids = []
    for index, row in enumerate(state["assets"]):
        uid = library._import_identity_uid("path", f"old-pc/staticfiles/saved-{index}.png")
        prior_ids.append(uid)
        row.update(asset_library_id=uid, source_uid=uid, image_name=f"Saved {index}")
    order = [2, 0, 1, 3]
    shot["selected_source_uids"] = [prior_ids[index] for index in order]
    with patch.object(library, "_canonical_import_path", return_value=""):
        state, media = library._merge_import_input(state, macros, defer_thumbnail=True)
        assert list(media) == prior_ids
        assert state["shot_routing"]["shots"][0]["selected_source_uids"] == shot["selected_source_uids"]
        other, _ = library._normalize_import_input(["{inputs}/staticfiles/saved-0.png"], state["assets"])
        assert other[0]["source_uid"] not in prior_ids
    with patch.object(library, "_resolve_import_file_reference", return_value=None):
        old_results = library._hydrate_live_import_thumbnails(list(zip(prior_ids, macros)), lambda: True)
    state = library._merge_live_import_thumbnail_result(state, old_results)
    assert all(row["import_thumbnail_failed"] for row in state["assets"])
    node._replace_import_media(media)
    node._publish_state(state, reconcile_graph=False)
    retained = {f"IMAGE_IMPORT_IN_{n}": path for n, path in enumerate(macros)}
    if hasattr(node, "parameter_values"):
        node.parameter_values.update(retained)
    else:
        node.parameter_values = dict(retained)
    getter = getattr(node, "get_parameter_by_name", lambda name: node.parameters.get(name))
    imported = getter(library.IMAGE_IMPORT_PARAMETER)
    assert imported is not None
    node.get_parameter_by_name = lambda name: imported if name in retained else getter(name)
    setter = node.set_parameter_value

    def set_value(name, value, **kwargs):
        if name in retained:
            node.parameter_values[name] = retained[name] = value
        else:
            setter(name, value, **kwargs)

    node.set_parameter_value = set_value
    paths, new_ids, changes = [], [], []
    for index, row in enumerate(state["assets"]):
        path = folder / f"saved-{index}.png"
        Image.new("RGB", (13, 7), (10, 20, index)).save(path)
        uid = library._import_identity_uid("path", library._canonical_import_path(path.as_posix()))
        paths.append(path.as_posix())
        new_ids.append(uid)
        changes.append((row, path, uid, "", (13, 7), ()))
    prompt = SimpleNamespace()
    _commit_images(node, prompt, [], state, changes)
    assert list(retained.values()) == paths
    assert prompt._hmb_legacy_image_aliases == dict(zip(prior_ids, new_ids))
    assert node.parameter_output_values[library.MEDIA_OUTPUT_PARAMETER] == macros
    # This synthetic owner sits in a minimal flow, outside the SDK registry.
    with patch.object(node, "_scan_owner_is_current", return_value=True), patch.object(library, "_asset_thumbnail_url_for_media",
                      side_effect=lambda path, uid, signature: f"https://example.invalid/{uid}.webp") as preview:
        restore_current_flow_ui(flow)
        worker = node._hmb_import_thumbnail_thread
        assert worker
        worker.join(timeout=5)
        assert not worker.is_alive()
        assert node._consume_pending_import_thumbnail_result()
        restore_current_flow_ui(flow)
        assert preview.call_count == 4
    restored = node._current_state()
    assert restored["shot_routing"]["channel_uuid"] == channel
    assert restored["shot_routing"]["shots"][0]["shot_uuid"] == shot["shot_uuid"]
    assert restored["shot_routing"]["shots"][0]["selected_source_uids"] == [new_ids[index] for index in order]
    assert node.parameter_output_values[library.MEDIA_OUTPUT_PARAMETER] == paths
    assert all(row["media_ref_kind"] == "path" and not row["registered"]
               and row["thumbnail_url"].endswith(row["source_uid"] + ".webp")
               and not row.get("import_thumbnail_failed") for row in restored["assets"])
    assert library._merge_live_import_thumbnail_result(restored, old_results) is None
    replay, _ = library._merge_import_input(restored, paths, defer_thumbnail=True)
    assert replay["shot_routing"]["shots"][0]["selected_source_uids"] == [new_ids[index] for index in order]
    assert [row["image_name"] for row in replay["assets"]] == [f"Saved {i}" for i in range(4)]


with tempfile.TemporaryDirectory(prefix="hmb-legacy-wires-") as temp:
    check_dimension_capture()
    check_local_selection(Path(temp).resolve())
    check_direct_reference(Path(temp).resolve())
    check_restore(Path(temp).resolve())
print("ImageAsset legacy shot precedence, preview checks, direct references, import identity, delayed output, four previews, replay: PASS")
