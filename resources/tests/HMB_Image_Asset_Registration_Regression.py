from __future__ import annotations

from copy import deepcopy
import base64
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]

def assert_conflict_guidance(error, existing_path):
    for message, phrases in (
        (str(error), ("already registered", "moved", "Confirm cleanup", "original name and ID", "copied", "unique image name and asset ID")),
        (error.korean_message(), ("이미 등록", "이동", "‘확인’", "기존 이름과 ID", "복사", "이미지 이름과 에셋 ID")),
    ):
        assert existing_path in message and all(phrase in message for phrase in phrases), message


def load_module():
    path = ROOT / "HMBImageAssetLibrary.py"
    spec = importlib.util.spec_from_file_location(
        "hmb_image_asset_registration_regression",
        path,
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    module._ASSET_CATALOG_INDEX_ROOT = test_root / "workstation-index"
    module._ASSET_THUMBNAIL_CACHE_ROOT = test_root / "workstation-thumbnails"
    return module


PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4////fwAJ+wP9KobjigAAAABJRU5ErkJggg=="
)

tmp_parent = ROOT / ".tmp"
tmp_parent.mkdir(parents=True, exist_ok=True)
test_root = Path(tempfile.mkdtemp(prefix="hmb_asset_registration_", dir=tmp_parent))
try:
    asset_library = load_module()
    catalog_root = test_root / "Projects"
    project_root = catalog_root / "shot_registration" / "Ai_Ct_image"
    existing_path = project_root / "Environment" / "Background" / "existing.png"
    candidate_path = (
        project_root
        / "Character Appearance"
        / "Full body - full appearance"
        / "candidate.png"
    )
    existing_path.parent.mkdir(parents=True)
    candidate_path.parent.mkdir(parents=True)
    existing_path.write_bytes(PNG_1X1)
    candidate_path.write_bytes(PNG_1X1)
    legacy_manifest_path = project_root / "hmb_image_assets.json"
    manifest_path = project_root / ".json" / "hmb_image_assets.json"
    legacy_manifest_path.write_text(
        json.dumps(
            {
                "schema": "legacy-project-metadata",
                "note": "preserve top-level metadata",
                "assets": [
                    {
                        "path": existing_path.relative_to(project_root).as_posix(),
                        "asset_id": "ExistingBackground",
                        "image_name": "Existing Background",
                        "source_type": "Environment / Background",
                        "scope": "Main background",
                    }
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    state = asset_library._load_project_catalog(
        catalog_root,
        asset_library._default_state(),
    )
    state = asset_library._select_catalog_project(state, project_root)
    existing = next(
        item for item in state["assets"] if item["image_name"] == "Existing Background"
    )
    candidate = next(
        item for item in state["assets"] if item["relative_path"].endswith("candidate.png")
    )
    assert existing["registered"] is True
    assert candidate["registered"] is False
    assert state["status"]["registered_asset_count"] == 1
    assert state["status"]["unregistered_asset_count"] == 1

    # A forged frontend flag cannot grant project authority without membership
    # in the server-read manifest.
    forged = deepcopy(state)
    forged_candidate = next(
        item for item in forged["assets"] if item["asset_library_id"] == candidate["asset_library_id"]
    )
    forged_candidate["registered"] = True
    forged_candidate["selected"] = True
    forged_candidate["selection_order"] = 1
    forged_output = asset_library._build_output_payload(forged)
    assert forged_output["ordered_images"] == []
    assert forged_output["verified_assets"] == []
    assert forged_output["imported_images"] == []
    assert asset_library._selected_media_values(forged, {}) == []

    request = {
        "request_id": "register-candidate-1",
        "project_uid": state["project_uid"],
        "asset_library_id": candidate["asset_library_id"],
        "relative_path": candidate["relative_path"],
        "image_name": "Hero Final",
        "asset_id": "HeroRig",
        "image_main_type": "Character",
        "image_sub_type": "Full Appearance",
        "custom_source_type": "",
    }
    original_replace = asset_library.os.replace
    observed_swaps = []

    def deny_manifest_replace(source, target, error_code):
        if Path(target) != manifest_path or Path(source).suffix != ".tmp":
            return original_replace(source, target)
        observed_swaps.append((str(source), Path(source).read_bytes()))
        if error_code is not None:
            error = PermissionError("simulated SMB registration sharing violation")
            error.winerror = error_code
            raise error
        return original_replace(source, target)

    codes = iter((5, 32, 33, None))
    with patch.object(asset_library.os, "replace",
                      side_effect=lambda src, dst: deny_manifest_replace(src, dst, next(codes, None)
                          if Path(dst) == manifest_path and Path(src).suffix == ".tmp" else None)):
        registered_state = asset_library._apply_asset_registration(state, request)
    assert len(observed_swaps) == 4 and len(set(observed_swaps)) == 1
    assert manifest_path.is_file()
    assert not legacy_manifest_path.exists()
    assert (
        project_root / ".json" / asset_library.ASSET_MANIFEST_LOCK_NAME
    ).is_file()
    assert not (project_root / asset_library.ASSET_MANIFEST_LOCK_NAME).exists()
    registered_candidate = next(
        item
        for item in registered_state["assets"]
        if item["asset_library_id"] == candidate["asset_library_id"]
    )
    assert registered_candidate["registered"] is True
    assert registered_candidate["image_name"] == "Hero Final"
    assert registered_candidate["asset_id"] == "HeroRig"
    assert registered_candidate["image_main_type"] == "Character"
    assert registered_candidate["image_sub_type"] == "Full Appearance"
    assert registered_candidate["source_type"] == "Character Appearance"
    assert registered_candidate["scope_candidate"] == "Full body / full appearance"
    assert registered_state["project_cache_uid"] == state["project_cache_uid"]
    assert registered_candidate["media_signature"] == asset_library._asset_file_facts(
        candidate_path,
        project_uid=registered_state["project_cache_uid"],
        relative_path=candidate["relative_path"],
    )[3]
    assert registered_state["asset_registration_request"] == {}
    assert registered_state["asset_registration_result"] == {
        "request_id": "register-candidate-1",
        "ok": True,
        "asset_library_id": candidate["asset_library_id"],
        "message": "Registered in hmb_image_assets.json.",
    }

    document = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert document["schema"] == "legacy-project-metadata"
    assert document["note"] == "preserve top-level metadata"
    assert document["project_cache_uid"] == state["project_cache_uid"]
    assert len(document["assets"]) == 2
    persisted = next(
        item for item in document["assets"] if item.get("asset_id") == "HeroRig"
    )
    owner = asset_library._asset_registration_owner()
    if owner:
        assert persisted["registration_owner"] == owner
        assert persisted["registration_revision"] == registered_candidate["registration_revision"]
    assert {key: value for key, value in persisted.items()
            if key not in ("registration_owner", "registration_revision")} == {
        "path": candidate_path.relative_to(project_root).as_posix(),
        "asset_id": "HeroRig",
        "image_name": "Hero Final",
        "image_main_type": "Character",
        "image_sub_type": "Full Appearance",
        "source_type": "Character Appearance",
        "custom_source_type": "",
        "scope": "Full body / full appearance",
    }
    assert not list((project_root / ".json").glob(".hmb_image_assets.json.*.tmp"))

    # Independent client with an incorrect local registration bit still reads the shared record.
    second = load_module()
    second._ASSET_CATALOG_INDEX_ROOT = test_root / "second-workstation"
    cached = deepcopy(registered_state)
    for row in cached["assets"]:
        row["registered"] = False
        row["image_name"] = "Local stale name"
    second._write_catalog_index(cached)
    reopened = second._read_catalog_index(project_root, registered_state)
    assert reopened is not None
    restored_by_id = {a["asset_id"]: a for a in reopened["assets"]}
    assert restored_by_id["HeroRig"]["registered"] and restored_by_id["HeroRig"]["image_name"] == "Hero Final"
    selected_state = deepcopy(registered_state)
    selected_candidate = next(
        item
        for item in selected_state["assets"]
        if item["asset_library_id"] == candidate["asset_library_id"]
    )
    selected_candidate["selected"] = True
    selected_candidate["selection_order"] = 1
    selected_output = asset_library._build_output_payload(selected_state)
    assert [item["asset_id"] for item in selected_output["verified_assets"]] == [
        "HeroRig"
    ]
    assert selected_output["imported_images"] == []
    assert asset_library._selected_media_values(selected_state, {}) == [
        str(candidate_path.resolve()).replace("\\", "/")
    ]

    server_projects = test_root / "authorized" / "Projects"
    source_root = server_projects / "SourceShow" / "Ai_Ct_image"
    source_manifest = source_root / ".json" / "hmb_image_assets.json"
    source_manifest.parent.mkdir(parents=True)
    source_files = {name: PNG_1X1 for name in (
        "external_source.png", "macro_character.png", "optional_role_source.png", "rollback_source.png"
    )}
    source_files["corrupt_source.png"] = b"this-is-not-a-decodable-image"
    for name, payload in source_files.items():
        (source_root / name).write_bytes(payload)
    source_manifest.write_text(json.dumps({
        "schema": asset_library.ASSET_MANIFEST_SCHEMA,
        "version": asset_library.ASSET_MANIFEST_VERSION,
        "assets": [{"path": name, "asset_id": Path(name).stem, "image_name": Path(name).stem}
                   for name in source_files],
    }), encoding="utf-8")

    def register_import(state, request, media):
        with patch.object(asset_library, "PRODUCTION_PROJECTS_ROOT", server_projects.resolve().as_posix()):
            return asset_library._apply_asset_registration(state, request, media)

    # A registered server original wired through IMAGE_IMPORT_IN can be copied
    # into the selected project's existing asset folder.
    external_source = source_root / "external_source.png"
    imported_state, media_by_uid = asset_library._merge_import_input(
        registered_state,
        [str(external_source)],
    )
    imported_asset = next(
        item for item in imported_state["assets"] if item["source_kind"] == "user"
    )
    assert imported_asset["selected"] is True
    import_request = {
        "request_id": "register-import-1",
        "project_uid": imported_state["project_uid"],
        "asset_library_id": imported_asset["asset_library_id"],
        "source_kind": "user",
        "source_uid": imported_asset["source_uid"],
        "relative_path": "",
        "target_folder": "Environment/Background",
        "image_name": "Imported Forest Final",
        "asset_id": "ImportedForestFinal",
        "image_main_type": "Environment / Background",
        "image_sub_type": "Main Background",
        "custom_source_type": "",
    }
    manifest_before_root_rejection = manifest_path.read_bytes()
    for rejected_folder in ("", "$root"):
        rejected_request = dict(import_request)
        rejected_request["request_id"] = f"reject-root-{rejected_folder or 'blank'}"
        rejected_request["target_folder"] = rejected_folder
        try:
            asset_library._apply_asset_registration(
                imported_state,
                rejected_request,
                media_by_uid,
            )
        except ValueError as exc:
            assert "Folder" in str(exc)
        else:
            raise AssertionError("External Add must reject the project root.")
        assert not (project_root / "external_source.png").exists()
        assert manifest_path.read_bytes() == manifest_before_root_rejection

    unregistered_shared = source_root / "unregistered_server_source.png"
    unregistered_shared.write_bytes(PNG_1X1)
    for value, reason in ((str(unregistered_shared), "서버 프로젝트에 등록된 원본"),
                          ("https://example.invalid/remote.png", "읽을 수 있는 원본 파일")):
        rejected_state, rejected_media = asset_library._merge_import_input(registered_state, [value])
        rejected_asset = next(item for item in rejected_state["assets"] if item["source_kind"] == "user")
        rejected_request = dict(import_request, request_id="reject-unverified-import",
                                asset_library_id=rejected_asset["asset_library_id"],
                                source_uid=rejected_asset["source_uid"])
        try:
            register_import(rejected_state, rejected_request, rejected_media)
        except ValueError as exc:
            assert reason in str(exc)
        else:
            raise AssertionError("An unregistered shared source or an unresolved URL cannot be registered.")
        assert manifest_path.read_bytes() == manifest_before_root_rejection
        assert not (project_root / "Environment" / "Background" / Path(value).name).exists()

    imported_registered = register_import(
        imported_state,
        import_request,
        media_by_uid,
    )
    copied_path = (
        project_root
        / "Environment"
        / "Background"
        / "external_source.png"
    )
    assert copied_path.read_bytes() == PNG_1X1
    assert not (
        project_root / "Environment" / "Background" / "ImportedForestFinal"
    ).exists(), "Add must not create an Asset ID directory."
    collision_copy = asset_library._copy_import_to_project(
        imported_asset,
        str(external_source),
        project_root,
        "Environment/Background",
    )
    assert collision_copy.name == "external_source_2.png"
    collision_copy.unlink()
    assert not any(
        item["source_kind"] == "user" and item["source_uid"] == imported_asset["source_uid"]
        for item in imported_registered["assets"]
    )
    copied_asset = next(
        item
        for item in imported_registered["assets"]
        if item["relative_path"]
        == "Environment/Background/external_source.png"
    )
    assert copied_asset["registered"] is True
    assert copied_asset["selected"] is True
    assert copied_asset["selection_order"] == 1
    assert copied_asset["import_source_uid"] == imported_asset["source_uid"]
    # Another workflow can Add the same image to the shared registry. The
    # saved external wire still owns its selection and Shot membership.
    legacy = deepcopy(imported_registered)
    old_wire = dict(imported_asset, selected=True, asset_id=copied_asset["asset_id"])
    old_wire.pop("import_shot_initialized", None)
    legacy["assets"] = [dict(copied_asset, selected=False), old_wire]
    legacy["shot_routing"]["shots"][0]["selected_source_uids"] = []
    restored, media = asset_library._merge_import_input(legacy, [str(external_source)])
    assert set(media) == {old_wire["source_uid"]}
    assert restored["shot_routing"]["shots"][0]["selected_source_uids"] == [old_wire["source_uid"]]
    assert [row["source_uid"] for row in restored["assets"] if row["selected"]] == [old_wire["source_uid"]]
    for row in restored["assets"]:
        row["selected"] = False
    restored, _ = asset_library._merge_import_input(restored, [str(external_source)])
    assert not restored["shot_routing"]["shots"][0]["selected_source_uids"]
    reconnected, _ = asset_library._merge_import_input(
        imported_registered, [str(external_source)], reconnected_uids={old_wire["source_uid"]},
    )
    assert old_wire["source_uid"] in reconnected["shot_routing"]["shots"][0]["selected_source_uids"]
    assert any(row["source_uid"] == copied_asset["source_uid"] for row in reconnected["assets"])
    registration_output = asset_library._build_output_payload(imported_registered)
    registered_output = next(item for item in registration_output["verified_assets"]
                             if item["source_uid"] == copied_asset["source_uid"])
    assert registered_output["import_source_uid"] == imported_asset["source_uid"]
    # Handover comes from the durable manifest, never a modified widget alias.
    tampered_alias = deepcopy(imported_registered)
    for item in tampered_alias["assets"]:
        if item["source_uid"] == copied_asset["source_uid"]:
            item["import_source_uid"] = "import:unrelated-source"
    resolved_alias = asset_library._resolve_selected_assets(tampered_alias)
    durable_item = next(item for item in resolved_alias["resolved"]
                        if item["source_uid"] == copied_asset["source_uid"])
    assert asset_library._shot_asset_metadata(durable_item)["import_source_uid"] == imported_asset["source_uid"]
    merged_again, _media_again = asset_library._merge_import_input(
        imported_registered,
        [str(external_source)],
    )
    assert not any(
        item["source_kind"] == "user" and item["source_uid"] == imported_asset["source_uid"]
        for item in merged_again["assets"]
    ), "A copied import must not return as a duplicate external card."
    persisted_import = next(
        item
        for item in json.loads(manifest_path.read_text(encoding="utf-8"))["assets"]
        if item.get("asset_id") == "ImportedForestFinal"
    )
    assert (
        persisted_import["path"]
        == "Environment/Background/external_source.png"
    )
    assert persisted_import["import_source_uid"] == imported_asset["source_uid"]

    # LoadImage publishes portable Griptape project macros such as {inputs}/...
    # rather than absolute paths. Registration must resolve that reference on
    # the server and still place the file directly in the selected asset folder.
    macro_source = source_root / "macro_character.png"
    macro_input = SimpleNamespace(
        value="{inputs}/macro_character.png",
        name="macro_character.png",
    )
    macro_state, macro_media = asset_library._merge_import_input(
        imported_registered,
        [macro_input],
    )
    macro_asset = next(
        item for item in macro_state["assets"] if item["source_kind"] == "user"
    )
    macro_request = {
        "request_id": "register-macro-import",
        "project_uid": macro_state["project_uid"],
        "asset_library_id": macro_asset["asset_library_id"],
        "source_kind": "user",
        "source_uid": macro_asset["source_uid"],
        "relative_path": "",
        "target_folder": "Character Appearance/Full body - full appearance",
        "image_name": "Macro Character",
        "asset_id": "MacroCharacter",
        "image_main_type": "Character",
        "image_sub_type": "Full Appearance",
        "custom_source_type": "",
    }
    original_resolver = asset_library._resolve_import_file_reference
    asset_library._resolve_import_file_reference = (
        lambda value: macro_source.resolve()
        if value == "{inputs}/macro_character.png"
        else original_resolver(value)
    )
    try:
        macro_registered = register_import(
            macro_state,
            macro_request,
            macro_media,
        )
    finally:
        asset_library._resolve_import_file_reference = original_resolver
    macro_copy = (
        project_root
        / "Character Appearance"
        / "Full body - full appearance"
        / "macro_character.png"
    )
    assert macro_copy.read_bytes() == PNG_1X1
    assert any(
        item["registered"] and item["asset_id"] == "MacroCharacter"
        for item in macro_registered["assets"]
    )

    embedded_input = SimpleNamespace(
        value=PNG_1X1,
        name="generated_frame.png",
    )
    embedded_state, embedded_media = asset_library._merge_import_input(
        macro_registered,
        [embedded_input],
    )
    embedded_asset = next(
        item for item in embedded_state["assets"] if item["source_kind"] == "user"
    )
    embedded_request = {
        "request_id": "register-embedded-import",
        "project_uid": embedded_state["project_uid"],
        "asset_library_id": embedded_asset["asset_library_id"],
        "source_kind": "user",
        "source_uid": embedded_asset["source_uid"],
        "relative_path": "",
        "target_folder": "Character Appearance/Full body - full appearance",
        "image_name": "Generated Hero Frame",
        "asset_id": "GeneratedHeroFrame",
        "image_main_type": "Character",
        "image_sub_type": "Full Appearance",
        "custom_source_type": "",
    }
    embedded_registered = register_import(embedded_state, embedded_request, embedded_media)
    embedded_copy = (
        project_root
        / "Character Appearance"
        / "Full body - full appearance"
        / "generated_frame.png"
    )
    assert embedded_copy.read_bytes() == PNG_1X1
    assert embedded_registered["asset_registration_result"]["ok"]
    embedded_relative = embedded_copy.relative_to(project_root).as_posix()
    assert asset_library._read_asset_manifest(project_root)[embedded_relative.casefold()]["import_source_uid"] == embedded_asset["source_uid"]

    # A freshly imported image starts unclassified. The backend can preserve an
    # explicit unclassified record for compatibility, while the UI requires the
    # new Main/Sub pair before a user can submit registration.
    optional_role_source = source_root / "optional_role_source.png"
    optional_state, optional_media = asset_library._merge_import_input(
        macro_registered,
        [str(optional_role_source)],
    )
    optional_asset = next(
        item for item in optional_state["assets"] if item["source_kind"] == "user"
    )
    assert optional_asset["image_main_type"] == "Select Image Main Type"
    assert optional_asset["image_sub_type"] == ""
    assert optional_asset["source_type"] == "Role Required / Select Source Type"
    optional_request = {
        "request_id": "register-without-creative-role",
        "project_uid": optional_state["project_uid"],
        "asset_library_id": optional_asset["asset_library_id"],
        "source_kind": "user",
        "source_uid": optional_asset["source_uid"],
        "relative_path": "",
        "target_folder": "Environment/Background",
        "image_name": "Unclassified User Idea",
        "asset_id": "UnclassifiedUserIdea",
        "image_main_type": "",
        "image_sub_type": "",
        "custom_source_type": "",
    }
    optional_registered = register_import(
        optional_state,
        optional_request,
        optional_media,
    )
    optional_copy = (
        project_root
        / "Environment"
        / "Background"
        / "optional_role_source.png"
    )
    assert optional_copy.read_bytes() == PNG_1X1
    optional_project_asset = next(
        item
        for item in optional_registered["assets"]
        if item["asset_id"] == "UnclassifiedUserIdea"
    )
    assert optional_project_asset["registered"] is True
    assert optional_project_asset["image_main_type"] == ""
    assert optional_project_asset["image_sub_type"] == ""
    assert optional_project_asset["source_type"] == "Role Required / Select Source Type"
    assert optional_project_asset["custom_source_type"] == ""
    assert optional_project_asset["scope_candidate"] == ""

    # A manifest failure removes only the copied file and keeps the user's
    # existing selected asset folder intact.
    rollback_source = source_root / "rollback_source.png"
    rollback_state, rollback_media = asset_library._merge_import_input(
        optional_registered,
        [str(rollback_source)],
    )
    rollback_asset = next(
        item for item in rollback_state["assets"] if item["source_kind"] == "user"
    )
    rollback_request = {
        "request_id": "rollback-manifest-failure",
        "project_uid": rollback_state["project_uid"],
        "asset_library_id": rollback_asset["asset_library_id"],
        "source_kind": "user",
        "source_uid": rollback_asset["source_uid"],
        "relative_path": "",
        "target_folder": "Environment/Background",
        "image_name": "Rollback Asset",
        "asset_id": "RollbackAsset",
        "image_main_type": "Environment / Background",
        "image_sub_type": "Main Background",
        "custom_source_type": "",
    }
    original_registry = manifest_path.read_bytes()
    observed_swaps.clear()
    with patch.object(asset_library.os, "replace",
                      side_effect=lambda src, dst: deny_manifest_replace(src, dst, 5)), \
         patch.object(asset_library.time, "sleep"):
        try:
            register_import(
                rollback_state,
                rollback_request,
                rollback_media,
            )
        except PermissionError as exc:
            assert exc.winerror == 5
        else:
            raise AssertionError("A manifest failure must reject the registration.")
    assert len(observed_swaps) == 7 and len(set(observed_swaps)) == 1
    assert manifest_path.read_bytes() == original_registry
    assert not Path(observed_swaps[0][0]).exists()
    assert not (
        project_root / "Environment" / "Background" / "rollback_source.png"
    ).exists()
    assert (project_root / "Environment" / "Background").is_dir()

    corrupt_source = source_root / "corrupt_source.png"
    corrupt_state, corrupt_media = asset_library._merge_import_input(
        optional_registered,
        [str(corrupt_source)],
    )
    corrupt_asset = next(
        item for item in corrupt_state["assets"] if item["source_kind"] == "user"
    )
    corrupt_request = {
        "request_id": "reject-corrupt-image",
        "project_uid": corrupt_state["project_uid"],
        "asset_library_id": corrupt_asset["asset_library_id"],
        "source_kind": "user",
        "source_uid": corrupt_asset["source_uid"],
        "relative_path": "",
        "target_folder": "Environment/Background",
        "image_name": "Corrupt Image",
        "asset_id": "CorruptImage",
        "image_main_type": "Custom / Context",
        "image_sub_type": "Context",
        "custom_source_type": "",
    }
    manifest_before_corrupt = manifest_path.read_bytes()
    try:
        register_import(
            corrupt_state,
            corrupt_request,
            corrupt_media,
        )
    except ValueError as exc:
        assert "could not be decoded" in str(exc)
    else:
        raise AssertionError("Corrupt image media must not be copied or registered.")
    assert manifest_path.read_bytes() == manifest_before_corrupt
    assert not (
        project_root
        / "Environment"
        / "Background"
        / "corrupt_source.png"
    ).exists()

    validation_path = project_root / "Validation" / "unregistered.png"
    validation_path.parent.mkdir(parents=True)
    validation_path.write_bytes(PNG_1X1)
    validation_relative = validation_path.relative_to(project_root).as_posix()
    validation_request = dict(request)
    validation_request.update(
        {
            "asset_library_id": asset_library._asset_library_id(
                registered_state["project_id"],
                validation_relative,
            ),
            "relative_path": validation_relative,
            "image_name": "Validation Candidate",
            "asset_id": "ValidationCandidate",
        }
    )

    manifest_before_main_only = manifest_path.read_bytes()
    main_only_request = dict(validation_request)
    main_only_request["request_id"] = "main-only"
    main_only_request["image_sub_type"] = "Main Background"
    main_only_state = asset_library._apply_asset_registration(
        registered_state,
        main_only_request,
    )
    main_only_asset = next(
        item
        for item in main_only_state["assets"]
        if item["asset_id"] == "ValidationCandidate"
    )
    assert main_only_asset["image_main_type"] == "Character"
    assert main_only_asset["image_sub_type"] == "Main Background"
    assert main_only_asset["source_type"] == "Role Required / Select Source Type"
    manifest_after_main_only = manifest_path.read_bytes()
    assert manifest_after_main_only != manifest_before_main_only

    duplicate_path = project_root / "Validation" / "duplicate.png"
    duplicate_path.write_bytes(PNG_1X1)
    duplicate_relative = duplicate_path.relative_to(project_root).as_posix()
    duplicate_id = dict(validation_request)
    duplicate_id["request_id"] = "duplicate-id"
    duplicate_id["asset_library_id"] = asset_library._asset_library_id(
        main_only_state["project_id"],
        duplicate_relative,
    )
    duplicate_id["relative_path"] = duplicate_relative
    duplicate_id["asset_id"] = "ExistingBackground"
    try:
        asset_library._apply_asset_registration(main_only_state, duplicate_id)
    except asset_library._RegistrationFieldConflict as exc:
        assert exc.field == "Asset ID"
        assert_conflict_guidance(exc, existing_path.relative_to(project_root).as_posix())
    else:
        raise AssertionError("A duplicate registered Asset ID must be rejected.")
    assert manifest_path.read_bytes() == manifest_after_main_only

    stale = dict(request)
    stale["request_id"] = "stale-project"
    stale["project_uid"] = "another-project"
    try:
        asset_library._apply_asset_registration(registered_state, stale)
    except ValueError as exc:
        assert "stale project" in str(exc)
    else:
        raise AssertionError("A stale project request must be rejected.")
    assert manifest_path.read_bytes() == manifest_after_main_only

    # Registration is create-only. Even a forged/stale Edit request cannot
    # change Image Name, Asset ID, Main Type, or Sub Type after Add succeeds.
    manifest_before_registered_edit = manifest_path.read_bytes()
    forbidden_registered_edit = dict(request)
    forbidden_registered_edit.update(
        {
            "request_id": "reject-registered-edit",
            "image_name": "Edited Hero",
            "asset_id": "EditedHero",
            "image_main_type": "Look Reference",
            "image_sub_type": "Color Mood",
        }
    )
    try:
        asset_library._apply_asset_registration(
            registered_state,
            forbidden_registered_edit,
        )
    except ValueError as exc:
        assert "already registered and cannot be edited" in str(exc)
    else:
        raise AssertionError("A registered asset must not expose an Edit operation.")
    assert manifest_path.read_bytes() == manifest_before_registered_edit

    # The writer repeats the same check while holding both manifest locks so a
    # concurrent Add cannot turn into an accidental update.
    forged_record = dict(persisted)
    forged_record.update(
        {
            "image_name": "Race Edited Hero",
            "asset_id": "RaceEditedHero",
        }
    )
    try:
        asset_library._write_asset_manifest_record(project_root, forged_record)
    except ValueError as exc:
        assert "already registered and cannot be edited" in str(exc)
    else:
        raise AssertionError("The locked manifest writer must reject existing paths.")
    assert manifest_path.read_bytes() == manifest_before_registered_edit
    # Another workstation starts after the team reorganizes files into episodes.
    stale_registration = deepcopy(registered_state)
    for row in stale_registration["assets"]:
        row["selected"] = row["asset_id"] == existing["asset_id"]
        if row["selected"]:
            row.update(asset_id="HistoricalId", image_name="Historical name", selection_order=1)
    revalidated = asset_library._resolve_selected_assets(stale_registration, wait_for_catalog=True)
    assert not revalidated["unresolved"]
    assert revalidated["resolved"][0]["asset"]["asset_id"] == existing["asset_id"]
    assert Path(revalidated["resolved"][0]["media"]) == existing_path
    moved = existing_path.parent / "e202" / existing_path.name
    moved.parent.mkdir()
    existing_path.rename(moved)
    restarted = load_module()
    saved = deepcopy(registered_state)
    saved_existing = next(row for row in saved["assets"] if row["asset_id"] == existing["asset_id"])
    for row in saved["assets"]:
        row["selected"] = row is saved_existing
        row["selection_order"] = int(row["selected"])
    saved["shot_routing"]["shots"][0]["selected_source_uids"] = [saved_existing["source_uid"]]
    before_browse = restarted._resolve_selected_assets(saved, wait_for_catalog=True)
    assert before_browse["unresolved"] and not before_browse["resolved"]
    data = restarted._load_project_catalog(catalog_root, registered_state, use_shared_cache=False)
    new_path = moved.relative_to(project_root).as_posix()
    relocated = next(a for a in data["assets"] if a["relative_path"] == new_path)
    assert not relocated["registered"] and not relocated.get("registration_revision")
    assert not restarted._verified_project_relative_path(relocated, data)
    merged = restarted._merge_scan_with_state(data, saved)
    assert relocated["source_uid"] not in merged["shot_routing"]["shots"][0]["selected_source_uids"]
    duplicate = existing_path.parent / "e203" / existing_path.name
    duplicate.parent.mkdir()
    duplicate.write_bytes(PNG_1X1)
    review = restarted._audit_project_manifest_refresh(project_root)
    assert not review["error"] and existing["relative_path"] in review["missing_paths"]
    assert {new_path, duplicate.relative_to(project_root).as_posix()} <= set(review["unregistered_paths"])
    assert manifest_path.read_bytes() == manifest_before_registered_edit
    restarted._clean_project_manifest_refresh(review, lambda: True)
    assert existing["relative_path"].casefold() not in restarted._read_asset_manifest(project_root)
    refreshed = restarted._load_project_catalog(catalog_root, data, use_shared_cache=False)
    added_again = restarted._apply_asset_registration(refreshed, {
        "request_id": "add-moved-image", "project_uid": refreshed["project_uid"],
        "source_kind": "project", "asset_library_id": relocated["asset_library_id"], "relative_path": new_path,
        "asset_id": existing["asset_id"], "image_name": existing["image_name"],
        "image_main_type": "Environment / Background", "image_sub_type": "Main Background",
    })
    by_path = {row["relative_path"]: row for row in added_again["assets"]}
    assert by_path[new_path]["registered"] and by_path[new_path]["image_name"] == existing["image_name"]
    assert not by_path[duplicate.relative_to(project_root).as_posix()]["registered"]

    # Two workstation sessions can keep editing their own catalogs while
    # merging each writer's single registration in the same server manifest.
    shared = test_root / "separate-clients" / "Ai_Ct_image"
    shared.mkdir(parents=True)
    for name in ("Author", "Peer"):
        (shared / f"{name}.png").write_bytes(PNG_1X1)
    author, peer = load_module(), load_module()
    author._ASSET_CATALOG_INDEX_ROOT = test_root / "author-cache"
    peer._ASSET_CATALOG_INDEX_ROOT = test_root / "peer-cache"
    author_state = author._load_project_catalog(shared, {})
    peer_state = peer._load_project_catalog(shared, {})

    def add(client, state, name):
        row = next(item for item in state["assets"] if item["relative_path"] == f"{name}.png")
        return client._apply_asset_registration(state, {
            "request_id": f"add-{name}", "project_uid": state["project_uid"],
            "asset_library_id": row["asset_library_id"], "relative_path": row["relative_path"],
            "asset_id": name, "image_name": name, "image_main_type": "Character",
            "image_sub_type": "Full Appearance",
        })

    def registered_names(state):
        return {item["image_name"] for item in state["assets"] if item["registered"]}

    peer_state = add(peer, peer_state, "Peer")
    assert registered_names(peer_state) == {"Peer"}
    assert not registered_names(author._load_project_catalog(shared, author_state))
    author_state = add(author, author_state, "Author")
    assert registered_names(author_state) == {"Author"}
    assert registered_names(author._load_project_catalog(shared, author_state)) == {"Author"}
    assert registered_names(peer._load_project_catalog(shared, peer_state)) == {"Peer"}
    refreshed = author._load_project_catalog(shared, author_state, use_shared_cache=False)
    assert registered_names(refreshed) == {"Author", "Peer"}
    fresh_process = load_module()
    fresh_process._ASSET_CATALOG_INDEX_ROOT = test_root / "after-restart"
    assert registered_names(fresh_process._load_project_catalog(shared, {})) == {"Author", "Peer"}
    (shared / "Peer.png").unlink()
    assert registered_names(author._load_project_catalog(shared, refreshed)) == {"Author", "Peer"}
    assert registered_names(author._load_project_catalog(shared, refreshed, use_shared_cache=False)) == {"Author"}

    # A registered image in another episode may be outside the widget's
    # current page. Its name is still reserved in this physical registry.
    case = test_root / "duplicate-names" / "new_project" / "Ai_Ct_image"
    stem = "DrBugBaseFirstFloor_ASheet_Front_"
    folders = ["BG/e201", "BG/e202", "BG/e202/Tone"]
    for folder in folders:
        (case / folder).mkdir(parents=True, exist_ok=True)
        (case / folder / (stem + ".png")).write_bytes(PNG_1X1)
    first = {"path": f"{folders[0]}/{stem}.png", "asset_id": stem, "image_name": stem,
             "image_main_type": "Environment / Background", "image_sub_type": "Main Background"}
    asset_library._write_asset_manifest_record(case, first)
    scan = asset_library._scan_project_assets(case)
    def name_rows(state):
        return {r["relative_path"].rsplit("/", 1)[0]: r for r in state["assets"]}
    by_folder = name_rows(scan)
    for folder in folders[1:]:
        assert by_folder[folder]["registration_default_name"] == f"{stem} [{folder}]"
        assert by_folder[folder]["image_name"] == stem
    assert "registration_default_name" not in by_folder[folders[0]]

    # Materialize a v0.9.34 cache without hints; first paint should rebuild
    # them from its rows even while the network inventory is unavailable.
    live = asset_library._load_project_catalog(case, {})
    asset_library._write_catalog_index(live)
    index = asset_library._catalog_index_path_for_verified_uid(live["project_cache_uid"])
    legacy = json.loads(index.read_bytes())
    for row in legacy["assets"]:
        row.pop("registration_default_name", None)
    index.write_text(json.dumps(legacy), encoding="utf-8")
    offline = load_module()
    with patch.object(offline, "_catalog_file_inventory", side_effect=AssertionError("network scan")), \
         patch.object(offline, "_read_asset_manifest", side_effect=AssertionError("shared manifest read")):
        cached = name_rows(offline._read_local_catalog_snapshot(case, {"catalog_root": live["catalog_root"]}))
    assert [cached[f].get("registration_default_name") for f in folders] == [
        by_folder[f].get("registration_default_name") for f in folders]

    same_names = [dict(by_folder[folders[0]]),
                  {**by_folder[folders[1]], "relative_path": f"site:separate/{stem}.png"}]
    same_names[1].pop("registration_default_name")
    asset_library._suggest_registration_names(same_names)
    assert "registration_default_name" not in same_names[1]

    def submit(folder, name, state):
        row = name_rows(state)[folder]
        return asset_library._apply_asset_registration(state, {
            "request_id": folder.replace("/","-"), "project_uid": state["project_uid"],
            "source_kind":"project", "asset_library_id":row["asset_library_id"], "relative_path":row["relative_path"],
            "asset_id":row["asset_id"], "image_name":name, "image_main_type":"Environment / Background",
            "image_sub_type":"Main Background",
        })
    try:
        submit(folders[1], stem, live)
    except asset_library._RegistrationFieldConflict as exc:
        assert exc.field == "Image Name" and first["path"] in exc.korean_message() and "이미지 이름" in exc.korean_message()
        assert_conflict_guidance(exc, first["path"])
    else:
        raise AssertionError("An explicit duplicate must fail without silently renaming it")
    live = submit(folders[1], by_folder[folders[1]]["registration_default_name"], live)
    live = submit(folders[2], "사용자 지정 이름", live)
    fresh = load_module()
    fresh._ASSET_CATALOG_INDEX_ROOT = test_root / "fresh-names-index"
    saved = name_rows(fresh._load_project_catalog(case, {}))
    for folder in folders:
        assert saved[folder]["registered"]
        assert (case/folder/(stem+".png")).read_bytes() == PNG_1X1
    assert [saved[f]["image_name"] for f in folders] == [stem, f"{stem} [BG/e202]", "사용자 지정 이름"]
    assert saved[folders[0]]["asset_id"] == stem

    # The workstation file stays outside the shared project until an explicit Add.
    workstation = test_root / "workstation-original.png"
    workstation.write_bytes(PNG_1X1)
    connected, data = asset_library._merge_import_input(live, [str(workstation)])
    uid, = data
    imported = next(item for item in connected["assets"] if item["source_uid"] == uid)
    assert imported["source_kind"] == "user" and imported["registered"] is False
    relative = f"{folders[2]}/{workstation.name}"
    future_file = case / relative
    assert not future_file.exists()
    live = register_import(connected, dict(import_request, request_id="add-workstation-original",
        project_uid=connected["project_uid"], asset_library_id=imported["asset_library_id"],
        source_uid=uid, target_folder=folders[2], image_name="External Workstation Original",
        asset_id="WorkstationOriginal"), data)
    assert live["asset_registration_result"]["ok"] and future_file.read_bytes() == PNG_1X1
    selected = asset_library._resolve_selected_assets(live)["resolved"]
    assert any(item["relative_path"] == relative for item in selected)
    assert asset_library._read_asset_manifest(case)[relative.casefold()]["import_source_uid"] == uid
    assert workstation.read_bytes() == PNG_1X1
finally:
    shutil.rmtree(test_root, ignore_errors=True)

print("HMB image asset explicit registration and manifest authority regression: PASS")
