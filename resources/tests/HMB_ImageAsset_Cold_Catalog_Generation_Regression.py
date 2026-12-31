"""Cold saved ImageAsset catalog revisions remain monotonic for Picker.

Detached SDK objects only; no workflow, project scan, media, provider, or write.
"""

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
import HMBImageAssetLibrary as images
import HMBVideoPickerLibrary as picker


def node_for(state, token=None):
    node = images.HMBImageAssetLibrary.__new__(images.HMBImageAssetLibrary)
    node._hmb_import_media_by_uid = {}
    node._hmb_resolution_cache = OrderedDict()
    node.parameter_output_values = (
        {images.SHOT_ASSET_OUTPUT_PARAMETER: token} if token else {}
    )
    return node


def check_project_reads():
    node = node_for({})
    other = node_for({})
    first = {"project_id": "superwings12", "project_root": "P:/projects/superwings12/Ai_Ct_image",
             "project_uid": "stable-image-library-uid"}
    second = {"project_id": "Katuri8", "project_name": "", "project_root": ""}
    a, b = json.dumps(first), json.dumps(second)
    node._hmb_normalized_widget_json = a
    other._hmb_normalized_widget_json = b
    node.get_parameter_value = lambda name: node._hmb_normalized_widget_json
    with patch.object(images.json, "loads", wraps=json.loads) as loads:
        node._hmb_normalized_project_fields(a)["project_id"] = "foreign"
        assert node._hmb_render_project_root() == first["project_root"]
        assert node._hmb_project_identity()["project_id"] == first["project_id"]
        assert node._hmb_normalized_project_fields(a) == first
        assert loads.call_count == 1
    assert other._hmb_normalized_project_fields(a) is None
    assert other._hmb_normalized_project_fields(b) == second
    for raw, expected in ((b, second), (a, first), ("{}", {})):
        node._hmb_normalized_widget_json = raw
        assert node._hmb_normalized_project_fields(raw) == expected
        assert node._hmb_normalized_project_fields(a if raw != a else b) is None
    for raw in (None, "", first, '{"project_root":null}', '{"project":{"name":"Katuri8"}}'):
        node._hmb_normalized_widget_json = raw
        assert node._hmb_normalized_project_fields(raw) is None
    node._hmb_normalized_widget_json = "{"
    try:
        node._hmb_normalized_project_fields("{")
    except json.JSONDecodeError:
        pass
    else:
        raise AssertionError("Invalid project data must not reuse an earlier project")
    node._hmb_normalized_widget_json = a
    node._hmb_node_deleted = True
    assert node._hmb_normalized_project_fields(a) is None
    node._hmb_node_deleted = False

    def read(index):
        raw, expected = (a, first) if index % 2 else (b, second)
        node._hmb_normalized_widget_json = raw
        result = node._hmb_normalized_project_fields(raw)
        # A competing update may invalidate this request, never substitute its project.
        assert result is None or result == expected

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(read, range(256)))


check_project_reads()
saved = images._default_state()
saved["shot_routing"]["generation"] = 2
saved = images._normalize_state(saved)
first_node = node_for(saved)
first = first_node._cache_shot_routing_snapshot(deepcopy(saved), normalized=True)
token = first_node._shot_asset_dependency_token(first)
assert first["generation"] == 2
assert json.loads(token)["metadata_sha256"] == first["metadata_sha256"]

# An unchanged cold restore must not churn the generation or the strict
# recipient's saved accepted hash.
unchanged_node = node_for(saved, token)
unchanged = unchanged_node._cache_shot_routing_snapshot(deepcopy(saved), normalized=True)
assert unchanged["generation"] == first["generation"]
assert unchanged["metadata_sha256"] == first["metadata_sha256"]

# A saved output token can be newer than the property generation if a save
# happened between the two writes. Keep the durable source cursor.
newer_token_node = node_for(saved)
newer_state = deepcopy(saved)
newer_state["shot_routing"]["generation"] = 3
newer_snapshot = newer_token_node._cache_shot_routing_snapshot(
    newer_state, normalized=True
)
newer_token = newer_token_node._shot_asset_dependency_token(newer_snapshot)
lagging_property_node = node_for(saved, newer_token)
lagging_property_snapshot = lagging_property_node._cache_shot_routing_snapshot(
    deepcopy(saved), normalized=True
)
assert lagging_property_snapshot["generation"] == 3
assert lagging_property_snapshot["metadata_sha256"] == newer_snapshot["metadata_sha256"]

# Before the first rich snapshot the private identity is empty. A project/Shot
# change still must publish a new generation; Picker rejects equal-generation
# different-hash catalogs by design.
changed = deepcopy(saved)
changed["shot_routing"]["shots"][0]["name"] = "Changed after reopen"
changed["shot_routing"]["shots"][0]["name_is_custom"] = True
changed = images._normalize_state(changed)
changed_node = node_for(changed, token)
revised = changed_node._cache_shot_routing_snapshot(deepcopy(changed), normalized=True)
assert revised["generation"] > first["generation"]
assert revised["metadata_sha256"] != first["metadata_sha256"]
assert changed_node._cache_shot_routing_snapshot(deepcopy(changed), normalized=True) == revised

project_changed = deepcopy(saved)
project_changed["project_id"] = "Katuri8"
project_changed = images._normalize_state(project_changed)
project_node = node_for(project_changed, token)
project_snapshot = project_node._cache_shot_routing_snapshot(
    deepcopy(project_changed), normalized=True
)
assert project_snapshot["project_id"] == "Katuri8"
assert project_snapshot["generation"] > first["generation"]
assert project_snapshot["metadata_sha256"] != first["metadata_sha256"]

# Validate the actual bounded catalog passed to VideoPicker, rather than only
# the richer source snapshot. The strict recipient must see the new generation.
changed_node._current_state = lambda: deepcopy(changed)
catalog = changed_node._hmb_shot_routing_catalog()
accepted = picker.HMBVideoPickerLibrary._validate_image_shot_catalog_snapshot(
    catalog, expected_channel_uuid=first["channel_uuid"]
)
assert accepted["generation"] > first["generation"]
assert accepted["publisher_instance_uuid"] == first["publisher_instance_uuid"]

print("PASS cold unchanged catalog stable; changed Shot/project monotonic for strict Picker")
