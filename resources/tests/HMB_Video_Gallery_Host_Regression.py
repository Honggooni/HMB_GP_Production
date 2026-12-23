"""Isolated Griptape node + actual local media + synthetic review responses."""
from __future__ import annotations

import asyncio
from contextlib import ExitStack
import hashlib
import json
import logging
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(os.environ.get("HMB_MODE_TEST_LIBRARY_ROOT", Path(__file__).resolve().parents[2])).resolve()
STANDARD = Path(os.environ.get("HMB_GRIPTAPE_STANDARD_LIBRARY_PATH",
    Path.home() / "Documents/GriptapeNodes/libraries/griptape-nodes-library-standard"))
sys.path[:0] = [str(ROOT), str(STANDARD)]


async def capacity_and_restore(media, folder):
    gallery = media.LocalVideoGallery()
    published = []
    node = SimpleNamespace(parameter_values={}, engine=SimpleNamespace(
        static_files_manager=SimpleNamespace(storage_driver=None)),
        publish_update_to_parameter=lambda _name, state: published.append(state))
    for i in range(64):
        gallery._add(f"{i:032x}", dict(model="Seedance", path=str(folder / f"{i}.mov"), private=True))

    async def cached(fn, record, driver, **options):
        assert fn is media._gallery_media
        if options.get("playback"):
            # Losing a card during an in-flight conversion must not restore it.
            gallery.record(node, "Seedance", "in-flight", str(folder / "newer.mov"), "e"*64, private=True)
        return {"video_url": "/external/fixture.mp4"}

    def command(key, action):
        gallery.command(node, dict(schema="hmb-seedance-gallery-action-v1", action=action, id=key,
                                    runtime_id=gallery.runtime, request_id=uuid4().hex))

    with patch.object(media.asyncio, "to_thread", cached):
        gallery.publish(node)
        await gallery._prepare(node, list(gallery.records))
        counts = [sum(bool(item["video_url"]) for item in state["items"]) for state in published]
        assert counts == [0, 1, 9, 17, 25, 33, 41, 49, 57, 64], counts
        transient = dict(model="Seedance", shot="", phase="queued", mode="Only", elapsed_seconds=0, started_at_ms=0)
        gallery.set_activity(node, transient, "synthetic-only-id")
        revision = gallery.revision
        gallery.set_activity(node, transient, "synthetic-only-id")
        command("synthetic-only-id", "remove")
        assert len(gallery.items) == 64 and not gallery.removed and gallery.revision == revision
        assert gallery.value()["activity"] == transient and gallery.value(default=True)["activity"] is None
        assert "synthetic-only-id" not in str(gallery.value()) and media.VIDEO_HISTORY not in node.parameter_values
        gallery.set_activity(node, None)
        # A slow third poster must not hold back the already-ready second.
        keys = list(gallery.records)[:3]
        for key in keys:
            gallery.items[key] = {**gallery.items[key], "video_url": ""}
        start = len(published)

        async def slow_third(fn, record, driver):
            if record is gallery.records[keys[-1]]:
                await asyncio.sleep(0.15)
            return await cached(fn, record, driver)

        with patch.object(media.asyncio, "to_thread", slow_third):
            await gallery._prepare(node, keys)
        assert [sum(bool(item["video_url"]) for item in state["items"][:3])
                for state in published[start:]] == [1, 2, 3]
        for before_start in (True, False):
            key = list(gallery.records)[-1]
            command(key, "prepare_playback")
            if before_start:
                gallery.record(node, "Kling", "before", str(folder / "new.mov"), "d"*64, private=True)
            while gallery.tasks:
                await asyncio.gather(*tuple(gallery.tasks))
            assert not gallery.busy and gallery.result["status"] == "error"
            assert len(gallery.items) == 64 and key not in gallery.items and key not in gallery.records
        key = next(iter(gallery.items))
        command(key, "remove")
        assert key not in gallery.items and gallery.result["status"] == "ok"
    print("PASS 64 cards, 10 snapshots, slow poster flush, eviction before/during preparation, next removal")


def activity_projection(video, media, node):
    gallery = node._hmb_video_gallery
    origin = dict(channel_uuid=str(uuid4()), shot_uuid=str(uuid4()), source_node_instance_id=str(uuid4()),
                  name="e201_s033", number=2)
    task = "job-" + "c" * 32
    cp = dict(task_id=task, task_identity="broker_task", stage="accepted", status="running",
              generation_origin=origin, draft_action=video.DRAFT_ACTION_PREVIEW)
    history = node.get_parameter_value(media.VIDEO_HISTORY)
    node.set_parameter_value(video.SEEDANCE_RECOVERY_PARAMETER, video._seedance_recovery_value(cp),
                             initial_setup=True, emit_change=False)
    node._restore_generation_recovery_preview()
    activity = node.get_parameter_value(media.VIDEO_GALLERY)["activity"]
    assert activity == dict(phase="running", model="Seedance", shot="e201_s033", mode="Draft 480p",
                            elapsed_seconds=0, started_at_ms=0, saved_wait=True), activity
    assert not gallery.items and not gallery.records
    assert node.get_parameter_value(media.VIDEO_HISTORY) == history
    with patch.object(node, "_shot_identity", return_value={"shot_name": "e201_s055", "shot_uuid": str(uuid4())}):
        node._sync_video_gallery_activity({})
        assert gallery.value()["activity"] == activity
    with patch.object(node, "_uses_local_kling", return_value=True):
        node._generation_run_active.set()
        try:
            node._sync_video_gallery_activity({})
            # Only an actual engine operation can replace the saved-wait badge.
            assert gallery.value()["activity"] == {k:v for k,v in activity.items() if k != "saved_wait"}
        finally:
            node._generation_run_active.clear()
    node._hmb_generation_preview_state = video._seedance_generation_preview_value()
    for quality, label in (("1080p", "Final 1080p"), ("4k", "Final 4K")):
        node._sync_video_gallery_activity({"source_completed": True, "job_id": task,
            "finals_by_resolution": {quality: "reserved"}})
        assert gallery.activity["phase"] == "queued" and gallery.activity["mode"] == label
        assert gallery.activity["shot"] == origin["name"]
    node._sync_video_gallery_activity({"source_completed": True, "job_id": "other", "final_state": "running"})
    assert gallery.activity["phase"] == "running" and not gallery.activity["shot"]
    node._sync_video_gallery_activity({"source_completed": True, "status_watch": True,
                                      "finals_by_resolution": {"4k": "available", "1080p": "completed"}})
    assert gallery.activity is None

    native = dict(generation_id="gen-" + "b" * 32, status="queued", origin=origin)
    with (patch.object(node, "_uses_local_kling", return_value=True),
          patch.object(node, "_local_kling_checkpoint", return_value=native)):
        for status, phase in (("queued", "queued"), ("running", "running"), ("timed_out", "timed_out"),
                              ("cancelled_locally", "cancelled_locally"), ("result_failed", "failed")):
            native["status"] = status
            node._sync_video_gallery_activity({})
            assert gallery.activity["model"] == "Kling" and gallery.activity["phase"] == phase
            assert gallery.activity["shot"] == origin["name"] and native["generation_id"] not in str(gallery.value())
        native.update(status="submission_unknown", generation_id="", origin={})
        node._sync_video_gallery_activity({})
        assert gallery.activity["phase"] == "submission_unknown" and not gallery.activity["shot"]
        native.update(status="running", generation_id="synthetic", report={"only_shot_name": "e201s044c001__"})
        node._sync_video_gallery_activity({})
        assert gallery.activity["mode"] == "Only" and gallery.activity["shot"] == "e201s044c001__"
        native["report"]["only_shot_name"] = "https://fixture.invalid/secret"
        node._sync_video_gallery_activity({})
        assert not gallery.activity["shot"]
    with (patch.object(node, "_uses_managed_seedance", return_value=True),
          patch.object(node, "_managed_seedance_checkpoint", return_value=dict(status="queued", generation_id="native"))):
        node._sync_video_gallery_activity({})
        assert gallery.activity["model"] == "BytePlus" and gallery.activity["phase"] == "queued"
    with patch.object(video._my_box_node, "is_selected", return_value=True):
        node.parameter_values[video._my_box_node.CHECKPOINT_PARAMETER] = dict(
            stage="polling", status="pending", job_id="job-mybox-fixture", output_file="PRIVATE_PATH")
        node._sync_video_gallery_activity({})
        assert gallery.activity["mode"] == "My Box" and gallery.activity["phase"] == "queued"
        assert "PRIVATE_PATH" not in str(gallery.value()) and "job-mybox" not in str(gallery.value())
        node.parameter_values[video._my_box_node.CHECKPOINT_PARAMETER] = {}
    node._sync_video_gallery_activity({})
    assert gallery.activity is None and not gallery.records
    print("PASS transient saved Draft, two Final qualities, immutable Shot, Kling Only, BytePlus and private activity")


async def offline_history(media, review, seed):
    """Travel between machines without enrolling an unverified card in the PC's index."""
    from _hmb_generator_rows import _merged_history

    target = dict(channel_uuid=str(uuid4()), shot_uuid=str(uuid4()), number=1)
    scope = media._gallery_scope(target)
    node = SimpleNamespace(parameter_values={})
    node.get_parameter_value = node.parameter_values.get
    node.engine = SimpleNamespace(static_files_manager=SimpleNamespace(storage_driver=None))
    base = dict(model="Seedance", path=str(seed), sha256=hashlib.sha256(seed.read_bytes()).hexdigest(),
                private=False, scope=scope)
    records = [dict(base, generation_id="job-" + uuid4().hex, **delta) for delta in
               ({}, {"private": True}, {"scope": "a"*64}, {}, {})]
    records[3].pop("scope")
    records[4]["generation_id"] = "job-mybox-" + uuid4().hex
    ids = [media._gallery_record_id(r) for r in records]
    rejected, removed = uuid4().hex, uuid4().hex
    media._gallery_index(scope, remove=[removed])
    history = dict(version=1, scope=scope, ids=ids + [removed, rejected, "../bad", ids[0]], removed=[])
    gallery = media.LocalVideoGallery()
    gallery.stage_history(history)
    gallery.bind(node, target)
    gallery.restore(node)
    assert not gallery.items and not gallery.records and not media._gallery_index(scope)["ids"]
    dormant = json.loads(json.dumps(node.parameter_values[media.VIDEO_HISTORY]))
    assert dormant["pending_ids"] == ids + [rejected] and not dormant["ids"] and dormant["removed"] == [removed]
    gallery.bind(node, {})
    assert not gallery.history().get("pending_ids")
    gallery.stage_history(dict(version=1, scope="", ids=[uuid4().hex], removed=[]))
    gallery.restore(node)
    only = gallery.history()
    gallery.bind(node, target)
    assert gallery.history()["only"] == only and "pending_ids" not in gallery.history()
    # Same scope, different process. Only a validated public card may now appear.
    media._gallery_index(scope, remove=[rejected])
    for key, row in zip(ids, records):
        review._write(media._gallery_root() / (key + ".json"), row)
    # The expanded view can recover a saved-only reference, but may never
    # enroll a pending ID or a private/foreign/unscoped card into this index.
    assert list(media._expanded_records(scope, dormant)) == ids[:1]
    assert not media._expanded_records(scope, dict(dormant, scope="f"*64))
    assert not media._expanded_records(scope, dict(dormant, removed=ids[:1]))
    assert media._gallery_index(scope)["ids"] == []
    restored = media.LocalVideoGallery()
    restored.stage_history(dormant)
    restored.bind(node, target)
    restored.restore(node)
    await asyncio.gather(*tuple(restored.tasks))
    assert list(restored.records) == list(restored.items) == media._gallery_index(scope)["ids"] == ids[:1]
    assert "pending_ids" not in restored.history() and rejected in restored.removed
    previous = [uuid4().hex for _ in range(64)]
    full = _merged_history(dict(dormant, ids=previous), restored.history())
    assert full["ids"] == ids[:1] + previous[:-1] and not full.get("pending_ids")
    assert _merged_history(dormant, restored.history())["pending_ids"] == ids[1:]
    print("PASS scoped offline references, Only isolation, verified recovery, privacy, removals and capacity")


async def indexed_restore(media, review, seed, kling):
    """An older save, an independently completed row and a saturated gallery."""
    def owner():
        node = SimpleNamespace(parameter_values={}, engine=SimpleNamespace(
            static_files_manager=SimpleNamespace(storage_driver=None)))
        node.get_parameter_value = node.parameter_values.get
        return node

    def card(path, **extra):
        row = dict(model="Seedance", generation_id="job-" + uuid4().hex, path=str(path),
                   sha256=hashlib.sha256(path.read_bytes()).hexdigest(), private=False, **extra)
        key = media._gallery_record_id(row)
        review._write(media._gallery_root() / (key + ".json"), row)
        return key

    async def settle(gallery):
        while gallery.tasks:
            await asyncio.gather(*tuple(gallery.tasks))

    node = owner()
    target = dict(channel_uuid=str(uuid4()), shot_uuid=str(uuid4()), number=1)
    scope = media._gallery_scope(target)
    gallery = media.LocalVideoGallery()
    with patch.object(media, "_gallery_media", return_value={"video_url": "/external/fixture.mp4"}):
        legacy = card(kling, reported=True)  # Indexed before scope and saved_at existed.
        media._gallery_index(scope, add=[legacy])
        gallery.bind(node, target)
        await settle(gallery)
        stale = gallery.history()
        fresh = card(seed, scope=scope, saved_at=200)
        middle = card(seed, scope=scope, saved_at=100)
        media._gallery_index(scope, add=[fresh, middle])
        gallery.stage_history(stale)
        gallery.restore(node)
        await settle(gallery)
        assert list(gallery.records) == [fresh, middle, legacy] and gallery.items[legacy]["reported"]
        assert gallery.value()["latest_id"] == fresh
        assert list(media._expanded_records(scope, stale)) == [fresh, middle, legacy]
        # Replay neither dates a historical delivery today nor moves it ahead.
        gallery.record(node, "Seedance", "job-" + uuid4().hex, kling,
                       hashlib.sha256(kling.read_bytes()).hexdigest(), restored=True)
        await settle(gallery)
        replay = next(reversed(gallery.records))
        assert gallery.items[replay]["saved_at"] == 0 and gallery.items[legacy]["reported"]
        assert media._gallery_index(scope)["ids"] == [fresh, middle, legacy, replay]
        media._gallery_index(scope, remove=[middle, replay])
        gallery.stage_history({**stale, "ids": [legacy, replay, middle, fresh]})
        gallery.restore(node)
        assert list(gallery.records) == [fresh, legacy] and gallery.items[legacy]["reported"]
        assert {middle, replay}.issubset(gallery.removed)
        gallery.bind(node, {})
        gallery.bind(node, target)
        await settle(gallery)
        assert list(gallery.records) == [fresh, legacy] and gallery.items[legacy]["reported"]

        full = dict(target, shot_uuid=str(uuid4()), number=2)
        scope = media._gallery_scope(full)
        ids = [card(seed, scope=scope, saved_at=100, reported=i == 0) for i in range(64)]
        media._gallery_index(scope, add=ids)
        gallery.bind(node, full)
        await settle(gallery)
        assert list(gallery.records) == ids
        stale = gallery.history()
        worker, other = media.LocalVideoGallery(), owner()
        worker.bind(other, full)
        worker.record(other, "Seedance", "job-" + uuid4().hex, kling, hashlib.sha256(kling.read_bytes()).hexdigest())
        await settle(worker)
        latest = worker.latest_id
        assert latest and media._gallery_index(scope)["ids"] == [latest, *ids[:-1]]
        gallery.stage_history({**stale, "ids": ids[::-1]})
        gallery.restore(node)
        gallery.select_latest(node, latest)
        await settle(gallery)
        assert list(gallery.records) == list(gallery.items) == [latest, *ids[:-1]]
        assert gallery.items[ids[0]]["reported"] and gallery.value()["latest_id"] == latest
        assert gallery.items[latest]["video_url"] and gallery.history()["ids"] == [latest, *ids[:-1]]
        assert not gallery.removed and node.parameter_values[media.VIDEO_HISTORY] == gallery.history()
    print("PASS same-scope index, legacy selection, stale save, report and removal, new worker at 64 cards")


async def row_open_preview(media, review, driver, clip):
    """First row acknowledgement and later poster use the same verified local URL."""
    from _hmb_project import local_original_preview_url
    source = clip.with_name("switch 02.mov")
    source.write_bytes(clip.read_bytes())
    target = dict(channel_uuid=str(uuid4()), shot_uuid=str(uuid4()), number=2)
    scope = media._gallery_scope(target)
    record = dict(model="Seedance", generation_id="job-" + uuid4().hex, scope=scope, private=False,
                  sha256=hashlib.sha256(source.read_bytes()).hexdigest(), path=str(source),
                  stamp=media._gallery_stamp(source), saved_at=200)
    key = media._gallery_record_id(record)
    sidecar = media._gallery_root() / (key + ".json")
    review._write(sidecar, record)
    older = dict(record, saved_at=100, generation_id="job-" + uuid4().hex)
    other = media._gallery_record_id(older)
    review._write(media._gallery_root() / (other + ".json"), older)
    media._gallery_index(scope, add=[key, other])
    expected = local_original_preview_url(driver, source, source.stat())
    assert expected
    latest = {"version": 1, "scope": scope, "ids": [other, key]}
    updates = []
    node = SimpleNamespace(parameter_values={}, engine=SimpleNamespace(
        static_files_manager=SimpleNamespace(storage_driver=driver)),
        publish_update_to_parameter=lambda _name, state: updates.append(state))
    node.get_parameter_value = node.parameter_values.get

    def open_row(activity=None):
        updates.clear()
        gallery = media.LocalVideoGallery()
        gallery.begin_row_open()
        node._hmb_row_opening = True
        gallery.stage_history(latest)
        gallery.bind(node, target)
        gallery.restore(node)
        assert not updates
        node._hmb_row_opening = False
        gallery.set_activity(node, activity)
        gallery.end_row_open(node)
        assert len(updates) == 1 and gallery.tasks
        return gallery

    async def settle(gallery):
        await asyncio.gather(*tuple(gallery.tasks))

    with (patch.object(media.hashlib, "file_digest") as digest,
          patch.object(media.subprocess, "run") as decode):
        gallery = open_row()
        first, second = updates[0]["items"]
        digest.assert_not_called()
        decode.assert_not_called()
    await settle(gallery)
    assert first["id"] == key and first["video_url"] == expected, "Blank first row preview"
    assert not first["can_report"] and not first["thumbnail_url"] and not second["video_url"]
    assert all(event["items"][0]["video_url"] == expected for event in updates)
    assert gallery.items[key]["can_report"] and gallery.items[key]["thumbnail_url"]

    # An older viewer may request playback before the original's poster is ready.
    worker = asyncio.to_thread
    async def delayed_poster(fn, row, storage, **options):
        if fn is media._gallery_media and not options and row is gallery.records[key]:
            await gallery._run(node, key, "prepare_playback", {}, None)
            assert gallery.result["status"] == "ok"
        return await worker(fn, row, storage, **options)

    with patch.object(media.asyncio, "to_thread", delayed_poster):
        gallery = open_row()
        await settle(gallery)
    assert gallery.items[key]["video_url"] == expected and gallery.items[key]["thumbnail_url"]
    failed = {"phase": "failed", "model": "Seedance"}
    gallery = open_row(failed)
    assert updates[0]["activity"] == failed and not updates[0]["items"][0]["video_url"]
    await settle(gallery)
    assert gallery.activity == failed

    # No original reads on the UI thread for an unstamped or changed card.
    review._write(sidecar, {k: v for k, v in record.items() if k != "stamp"})
    gallery = open_row()
    assert not updates[0]["items"][0]["video_url"]
    await settle(gallery)
    assert gallery.items[key]["video_url"] == expected
    gallery = open_row()
    assert updates[0]["items"][0]["video_url"] == expected
    source.write_bytes(b"replaced before the poster completed")
    await settle(gallery)
    assert gallery.items[key]["unavailable"] and not gallery.items[key]["video_url"]
    with patch.object(media.hashlib, "file_digest") as digest:
        gallery = open_row()
        digest.assert_not_called()
    assert not updates[0]["items"][0]["video_url"]
    await settle(gallery)
    assert gallery.items[key]["unavailable"]
    source.unlink()
    gallery = open_row()
    assert not updates[0]["items"][0]["video_url"]
    await settle(gallery)
    assert gallery.items[key]["unavailable"]
    media._gallery_index(scope, remove=[key])
    gallery = open_row()
    assert key not in gallery.items
    await settle(gallery)
    assert key not in gallery.items
    with patch.object(Path, "lstat") as probe:
        for path in ("//example.invalid/share/shot.mov", str(clip.with_suffix(".txt")), "relative.mov"):
            assert not media._gallery_stamped_preview(dict(record, path=path), driver)
        assert not media._gallery_stamped_preview(record, None)
        if os.name == "nt":
            import ctypes
            with patch.object(ctypes.windll.kernel32, "GetDriveTypeW", return_value=4):
                assert not media._gallery_stamped_preview(record, driver)
        probe.assert_not_called()
    print("PASS stamped first preview, delayed poster and original playback, failed activity, unverified, changed, missing, removed and UNC")


async def shot_history(engine, schema, seed, kling):
    """Exercise the host lifecycle with a real publisher and disposable local media."""
    import HMBImageAssetLibrary as assets
    import HMBSeedanceGeneration as video
    import _hmb_client_review_media as media
    import _hmb_connection_management as connections
    import _hmb_deletion_guard as guard
    import _hmb_generator_rows as rows
    import _hmb_library_bootstrap as bootstrap
    import _hmb_review as review
    import _hmb_shot_routing as routing
    from griptape.artifacts import VideoUrlArtifact
    from griptape_nodes.node_library.library_registry import LibraryRegistry
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
    from griptape_nodes.retained_mode.events.node_events import (
        CreateNodeRequest, DeleteNodeRequest, ResetNodeToDefaultsRequest,
    )
    from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
    from HMB_Seedance_Execution_Mode_Host_Regression import CHANNEL, PUBLISHER, SHOTS, asend, select, send

    await offline_history(media, review, seed)
    await indexed_restore(media, review, seed, kling)
    opened = send(engine, EnsureWorkflowAndFlowRequest(flow_name="Shot gallery fixture"))
    workflow = engine.open_workflows.get(opened.workflow_id)

    def create(name, kind="HMBSeedanceGeneration", *, detached=False):
        created = send(engine, CreateNodeRequest(node_type=kind, specific_library_name=schema.name,
            node_name=name, initial_setup=True, create_error_proxy_on_failure=False,
            metadata={connections.STATE: dict(version=1, detached=True)} if detached else {}))
        return workflow.objects.get(created.node_name)

    def set_value(node, name, value):
        send(engine, SetParameterValueRequest(node_name=node.name, parameter_name=name, value=value))

    async def cards(node):
        gallery = node._hmb_video_gallery
        async with asyncio.timeout(10):
            await asyncio.sleep(0)
            while gallery.tasks:
                await asyncio.gather(*tuple(gallery.tasks))
                await asyncio.sleep(0)
        rows = node.get_parameter_value(media.VIDEO_GALLERY)["items"]
        assert [row["id"] for row in rows] == list(gallery.records)
        return rows

    async def choose(node, number, expected):
        shot = SHOTS[number - 1]["shot_uuid"] if number else ""
        select(engine, video, node, shot)
        origin = node._capture_generated_video_origin()
        if number:
            assert (origin["channel_uuid"], origin["shot_uuid"], origin["number"]) == (CHANNEL, shot, number)
        else:
            assert origin == {}
        rows = await cards(node)
        assert [row["id"] for row in rows] == expected, (node.name, number, rows, expected)
        return origin

    async def add(node, model, path, *, private=False):
        origin = node._capture_generated_video_origin()
        generation = ("job-mybox-" if private else "gen-" if model == "Kling" else "job-") + uuid4().hex
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        node._record_local_gallery_video(model, generation, str(path), digest, origin=origin, private=private)
        first = (await cards(node))[0]
        assert first["video_url"] and first["model"] == model
        assert node._hmb_video_gallery.records[first["id"]]["generation_id"] == generation
        return first["id"]

    async def switch(node, model, path, expected):
        node.parameter_output_values["VIDEO_OUT"] = VideoUrlArtifact(value=str(path), name=path.name)
        set_value(node, "model_id", model)
        prompt = node.get_parameter_value(video.SEEDANCE_SHOT_WIDGET_PARAMETER)["model_change_confirmation"]
        assert prompt["to_model"] == model
        set_value(node, video.SEEDANCE_SHOT_WIDGET_PARAMETER,
                  dict(schema=video.MODEL_RESET_ACTION_SCHEMA, token=prompt["token"], confirm=True))
        assert node.get_parameter_value("model_id") == model
        assert not node.parameter_output_values.get("VIDEO_OUT")
        assert [row["id"] for row in await cards(node)] == expected

    with engine.bind_workflow(workflow), ExitStack() as hooks:
        owner = bootstrap.HMBProductionLibrary.__new__(bootstrap.HMBProductionLibrary)
        owner._registrations = set()
        library = LibraryRegistry.get_library(schema.name)
        hooks.enter_context(patch.object(bootstrap._Registration, "start_web_worker", return_value=None))
        hooks.enter_context(patch.object(bootstrap, "_hmb_coordinate_native_editor_update", return_value=None))
        hooks.enter_context(patch.object(assets.HMBImageAssetLibrary, "_schedule_catalog_scan", return_value=False))
        owner.before_library_nodes_loaded(schema, library)
        hooks.callback(owner.before_library_unregistered, schema, library)
        assert guard.protection_readiness(engine) == (True, "")

        # Old saves carried only a card list and the Shot quartet. Replay them
        # before ImageAsset appears, then bind before deferred restore can run.
        node = create("Gallery original")
        old_record = dict(model="Seedance", generation_id="job-" + uuid4().hex, path=str(seed),
                          sha256=hashlib.sha256(seed.read_bytes()).hexdigest(), private=False)
        old_card = media._gallery_record_id(old_record)
        review._write(media._gallery_root() / (old_card + ".json"), old_record)
        for name, value in ((video.SHOT_CHANNEL_UUID_PARAMETER, CHANNEL),
                            (video.SHOT_UUID_PARAMETER, SHOTS[0]["shot_uuid"]),
                            (video.SHOT_NUMBER_PARAMETER, 1), (video.SHOT_NAME_PARAMETER, SHOTS[0]["name"]),
                            (media.VIDEO_HISTORY, dict(version=1, ids=[old_card], removed=[]))):
            send(engine, SetParameterValueRequest(node_name=node.name, parameter_name=name,
                                                 value=value, initial_setup=True))
        scope = media._gallery_scope(node._retained_shot_identity())
        index = media._gallery_root() / "shots" / (scope + ".json")
        assert scope and not index.exists() and not node._hmb_video_gallery.scope
        assert node._hmb_gallery_restore_queued
        source = create("Gallery publisher", "HMBImageAssetLibrary")
        state = assets._default_state()
        state["shot_routing"].update(channel_uuid=CHANNEL, publisher_instance_uuid=PUBLISHER, generation=1,
            shots=[dict(row, selected_source_uids=[]) for row in SHOTS], active_shot_uuid=SHOTS[0]["shot_uuid"])
        send(engine, SetParameterValueRequest(node_name=source.name, parameter_name=assets.WIDGET_STATE_PARAMETER,
                                             value=json.dumps(state), initial_setup=True))
        source._hmb_initial_catalog_scan_pending = False
        catalog = source._hmb_shot_routing_catalog()
        node._hmb_reconcile_shot_routing(catalog)
        assert node._hmb_video_gallery.scope == scope
        restored, = await cards(node)
        assert restored["id"] == old_card and restored["video_url"]
        assert review._read(index)["ids"] == [old_card]
        await choose(node, 2, [])
        await choose(node, 0, [])
        await choose(node, 1, [old_card])
        set_value(node, media.VIDEO_GALLERY, dict(schema="hmb-seedance-gallery-action-v1", action="remove",
                  id=old_card, request_id=uuid4().hex, runtime_id=node._hmb_video_gallery.runtime))
        print("PASS unscoped legacy card survives Shot 01 binding before deferred SDK restore and rebind")
        first_origin = await choose(node, 1, [])
        first = await add(node, "Seedance", seed)
        await switch(node, video.MODEL_NAME_KLING_4, seed, [first])
        second = await add(node, "Kling", kling)
        await switch(node, video.MODEL_NAME_SEEDANCE_2_5, kling, [second, first])
        before_removal = json.loads(json.dumps(node.get_parameter_value(media.VIDEO_HISTORY)))
        set_value(node, media.VIDEO_GALLERY, dict(schema="hmb-seedance-gallery-action-v1", action="remove",
                  id=second, request_id=uuid4().hex, runtime_id=node._hmb_video_gallery.runtime))
        assert [row["id"] for row in await cards(node)] == [first] and kling.is_file()
        saved = {1: first}
        offline = seed.with_name("offline.mp4")
        offline.write_bytes(seed.read_bytes())
        for number in range(2, 6):
            await choose(node, number, [])
            saved[number] = await add(node, "Seedance", offline if number == 5 else seed)
        assert len(set(saved.values())) == 5
        await choose(node, 0, [])
        await add(node, "Kling", kling)
        await add(node, "Seedance", seed, private=True)
        for number in (5, 4, 3, 2, 1):
            await choose(node, number, [saved[number]])

        # Opening the shared player must not switch the form, mutate the
        # active history, or admit a user-supplied channel/slot or Only row.
        gallery = node._hmb_video_gallery
        def expand(action="expand", **overrides):
            set_value(node, media.VIDEO_GALLERY, {**dict(schema="hmb-seedance-gallery-action-v1",
                action=action, runtime_id=gallery.runtime, channel=gallery.channel,
                slot=gallery.slot, request_id=uuid4().hex), **overrides})

        def children():
            return {s["slot"]: s for s in node.get_parameter_value(media.VIDEO_GALLERY)["shots"]}

        active_history = json.loads(json.dumps(node.get_parameter_value(media.VIDEO_HISTORY)))
        with patch.object(media, "_expanded_records", side_effect=AssertionError("unexpected read")):
            expand(channel="0"*64)
            expand(slot=2)
            assert not children() and not gallery.tasks
        expand()
        assert list(children()) == [2, 3, 4, 5] and all(not v["items"] for v in children().values())
        await cards(node)
        for number, child in children().items():
            assert child["channel"] == gallery.channel and child["runtime_id"] != gallery.runtime
            item, = child["items"]
            assert item["id"] == saved[number] and item["video_url"] and item["can_report"]
        assert len({s["runtime_id"] for s in children().values()}) == 4
        assert node.get_parameter_value(media.VIDEO_HISTORY) == active_history
        assert gallery.value()["latest_id"] == "" and list(gallery.records) == [first]
        second_runtime = children()[2]["runtime_id"]
        expand("remove", runtime_id=second_runtime, id=saved[3])
        expand("remove", runtime_id=second_runtime, id=first)
        assert not children()[2]["result"] and list(gallery.records) == [first]
        expand("collapse")
        expand("remove", runtime_id=second_runtime, id=saved[2])
        assert not children()
        inactive_origin = await choose(node, 2, [saved[2]])
        newest = await add(node, "Seedance", seed)
        assert gallery.value()["latest_id"] == newest and newest != saved[2]
        assert gallery.items[newest]["video_url"] == gallery.items[saved[2]]["video_url"]
        original = gallery.records[saved[2]]
        gallery.record(node, "Seedance", original["generation_id"], seed, original["sha256"], restored=True)
        assert gallery.value()["latest_id"] == newest
        await choose(node, 1, [first])
        expand()
        await cards(node)
        child = children()[2]
        assert [v["id"] for v in child["items"]] == [newest, saved[2]]
        # A running row can finish while another row is visible. Preserve
        # card ownership and refresh that open slot without touching selection.
        gallery.record(node, "Seedance 2.6", "job-" + uuid4().hex, seed,
                       hashlib.sha256(seed.read_bytes()).hexdigest(), origin=inactive_origin)
        await cards(node)
        updated = children()[2]
        late, *others = updated["items"]
        assert late["video_url"] and late["model"] == "Seedance 2.6" and others == child["items"]
        assert updated["runtime_id"] == child["runtime_id"] and not gallery.value()["latest_id"]
        with (patch.object(media, "_gallery_reported", return_value=True),
              patch.object(review, "gallery_report_preview", side_effect=AssertionError("reported twice")) as report):
            expand("preview_report", runtime_id=child["runtime_id"], id=late["id"])
            await asyncio.gather(*tuple(gallery._shots[child["runtime_id"]].tasks))
            assert children()[2]["result"]["status"] == "ok" and children()[2]["items"][0]["reported"]
            report.assert_not_called()

        # A timeline can acquire a source after the viewer last painted the
        # remove button. Check both owners before any history/index writes.
        sibling = gallery._shots[child["runtime_id"]]
        def retained():
            return [(g.history(), media._gallery_index(g.scope)) for g in (gallery, sibling)], sibling._saved(node)

        before = retained()
        flow, peers = routing._same_flow_nodes(node)
        size, mtime = media._gallery_stamp(seed)[-2:]
        lut = SimpleNamespace(_hmb_lut_edit_sources=lambda: frozenset({(str(seed), f"{size}:{mtime}")}))
        assert not node.get_parameter_value(media.VIDEO_GALLERY)["items"][0].get("lut_in_use")
        with patch.object(routing, "_same_flow_nodes", return_value=(flow, [*peers, lut])):
            expand("remove", id=first)
            assert gallery.result["status"] == "error" and first in gallery.items
            gallery.publish(node)
            assert node.get_parameter_value(media.VIDEO_GALLERY)["items"][0]["lut_in_use"]
            assert all(item["lut_in_use"] for item in children()[2]["items"])
            assert not children()[5]["items"][0].get("lut_in_use")  # identical bytes in a different file
            expand("remove", runtime_id=sibling.runtime, id=late["id"])
            assert children()[2]["result"]["status"] == "error" and late["id"] in sibling.items
            assert retained() == before and node.get_parameter_value(media.VIDEO_HISTORY) == active_history
            locked_revision = children()[2]["revision"]
            lut._hmb_lut_edit_sources = lambda: frozenset()
            gallery.publish(node)
            assert children()[2]["revision"] > locked_revision
            assert not any(item.get("lut_in_use") for item in children()[2]["items"])
            assert not node.get_parameter_value(media.VIDEO_GALLERY)["items"][0].get("lut_in_use")
        expand("remove", runtime_id=child["runtime_id"], id=late["id"])
        expand("remove", runtime_id=child["runtime_id"], id=newest)
        assert children()[2]["result"]["status"] == "ok" and seed.is_file()
        assert [v["id"] for v in children()[2]["items"]] == [saved[2]]
        assert node.get_parameter_value(media.VIDEO_HISTORY) == active_history
        await choose(node, 2, [saved[2]])
        assert not children()
        await choose(node, 1, [first])
        print("PASS Binding expands all 5 slots, owned actions, same-URL latest, inactive removal and collapse")

        # Native Reset protects the connected node. Only the selected row's
        # own command can rearm it without replacing the owner or history.
        from copy import deepcopy
        history = deepcopy(node.get_parameter_value(media.VIDEO_HISTORY))
        selected = rows.active(node)
        assert selected == rows.key(first_origin)
        failure = {"status": "error", "detail": "offline gallery fixture"}
        node._hmb_row_checks[selected] = failure.copy()
        reset = await engine.ahandle_request(ResetNodeToDefaultsRequest(node_name=node.name, broadcast_result=False))
        assert not reset.succeeded() and not reset.altered_workflow_state, str(reset)
        assert guard.CODE in str(reset.result_details), str(reset)
        assert rows.active(node) == selected and node._hmb_row_checks[selected] == failure
        assert workflow.objects.get(node.name) is node and [r["id"] for r in await cards(node)] == [first]
        assert node.get_parameter_value(media.VIDEO_HISTORY) == history
        header = node.get_parameter_value(rows.HEADER)
        command = dict(schema=rows.ACTION, version=1, action="reset", channel_uuid=CHANNEL,
                       shot_uuid=SHOTS[0]["shot_uuid"], catalog_generation=catalog["generation"],
                       expected_revision=header["execution_mode_revision"],
                       expected_instance=header["execution_mode_instance"], request_id=uuid4().hex)
        with patch.object(rows, "start", side_effect=AssertionError("Reset must not submit a render")) as submit:
            set_value(node, rows.HEADER, command)
            submit.assert_not_called()
        receipt = node.get_parameter_value(rows.HEADER)["shot_manager"]
        assert receipt["request_id"] == command["request_id"] and not receipt["error"], receipt
        assert rows.active(node) == selected and selected not in node._hmb_row_checks
        assert node._hmb_generation_preview_state["phase"] == "idle"
        assert workflow.objects.get(node.name) is node and [r["id"] for r in await cards(node)] == [first]
        assert node.get_parameter_value(media.VIDEO_HISTORY) == history
        print("PASS connected native Reset blocked, selected row rearmed, gallery and binding retained")
        result = await engine.ahandle_request(DeleteNodeRequest(node_name=node.name, broadcast_result=False))
        assert not result.succeeded() and "HMB_" in str(result.result_details)
        assert workflow.objects.get(node.name) is node and [r["id"] for r in await cards(node)] == [first]
        node._generation_run_active.set()
        try:
            busy = send(engine, guard.HMBCheckNodeDeletionRequest(node_names=[node.name], confirm_libraries=True))
            assert not busy.can_delete
        finally:
            node._generation_run_active.clear()
        plan = send(engine, guard.HMBCheckNodeDeletionRequest(node_names=[node.name], confirm_libraries=True))
        assert plan.can_delete
        await asend(engine, guard.HMBDeleteCheckedNodeRequest(
            node_name=node.name, check_token=plan.check_token, confirmed=True))
        offline.unlink()
        new = create("Gallery replacement")
        new._hmb_reconcile_shot_routing(catalog)
        origin = await choose(new, 1, [first])
        assert origin["source_node_instance_id"] != first_origin["source_node_instance_id"]
        # A save made before manual removal must not resurrect the removed card.
        new.set_parameter_value(media.VIDEO_HISTORY, before_removal, initial_setup=True)
        new._restore_local_video_gallery()
        assert [row["id"] for row in await cards(new)] == [first]
        for number in range(2, 6):
            await choose(new, number, [saved[number]])
        missing, = await cards(new)
        assert missing["unavailable"] and not missing["video_url"] and not missing["can_report"] and missing["reason"]
        offline.write_bytes(seed.read_bytes())
        await choose(new, 0, [])
        await choose(new, 5, [saved[5]])
        assert (await cards(new))[0]["video_url"]
        # Same display name, number and Shot UUID under another channel must
        # not recover this channel's cards. Same channel/new UUID is also empty.
        gallery = new._hmb_video_gallery
        for changed in ("channel_uuid", "shot_uuid"):
            gallery.bind(new, {**origin, changed: str(uuid4())})
            assert not await cards(new)
        gallery.bind(new, origin)
        await choose(new, 1, [first])
        new._record_local_gallery_video("Seedance", "job-mybox-" + uuid4().hex, str(seed),
            hashlib.sha256(seed.read_bytes()).hexdigest(), origin={}, private=True)
        assert [row["id"] for row in await cards(new)] == [first]

        # A delayed Final belongs to its captured Shot, not the currently
        # displayed one. The other take survives both Final replacements.
        draft = await add(new, "Seedance", seed)
        parent = gallery.records[draft]["generation_id"]
        original = seed.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        final_paths = []
        for quality in ("1080p", "4k"):
            await choose(new, 2, [saved[2]])
            path = seed.with_name(f"final-{quality}.mp4")
            path.write_bytes(original)
            final_paths.append(path)
            generation = "job-" + uuid4().hex
            new._record_local_gallery_video("Seedance", generation, str(path), digest,
                                            origin=origin, draft_parent=parent)
            assert [row["id"] for row in await cards(new)] == [saved[2]]
            select(engine, video, new, origin["shot_uuid"])
            latest, unaffected = await cards(new)
            final = latest["id"]
            assert latest["video_url"] and unaffected["id"] == first
            assert gallery.records[final]["generation_id"] == generation
            new._record_local_gallery_video("Seedance", parent, str(seed), digest, origin=origin)
            assert [row["id"] for row in await cards(new)] == [final, first]
        assert all(path.read_bytes() == original for path in (seed, *final_paths)) and kling.is_file()

        # Recovery keeps ordinary and private cards on their original owner.
        only = create("Gallery Only", detached=True)
        await choose(only, 0, [])
        owned = await add(only, "Kling", kling)
        private = await add(only, "Seedance", seed, private=True)
        assert private not in str(only.get_parameter_value(media.VIDEO_HISTORY))
        name = only.name
        names = set(workflow.nodes.name_to_parent_flow_name)
        only._generation_run_active.set()
        try:
            blocked = await engine.ahandle_request(ResetNodeToDefaultsRequest(node_name=name, broadcast_result=False))
            assert not blocked.succeeded() and workflow.objects.get(name) is only
            assert set(workflow.nodes.name_to_parent_flow_name) == names
            assert [row["id"] for row in await cards(only)] == [private, owned]
        finally:
            only._generation_run_active.clear()
        blocked = await engine.ahandle_request(ResetNodeToDefaultsRequest(node_name=name, broadcast_result=False))
        assert not blocked.succeeded() and workflow.objects.get(name) is only
        view = send(engine, connections.HMBGetNodeConnectionsRequest(node_name=name))
        recovered = await asend(engine, connections.HMBManageNodeConnectionsRequest(
            node_name=name, operation="recover", expected_state_token=view.state_token))
        assert recovered.detached and recovered.refresh_confirmed
        reset = workflow.objects.get(name)
        assert reset is only and reset._hmb_seedance_execution_mode() == "only"
        assert [row["id"] for row in await cards(reset)] == [private, owned]
        assert [row["id"] for row in await cards(new)] == [final, first]
        print("PASS Shot 01-05 history, two confirmed model changes, SDK reset/delete/rebind, "
              "Only/private and UUID isolation, removed and offline cards, delayed Draft -> 1080p -> 4K")

        # The editor does not own the thread event of a Binding row. Exercise
        # its real publication path without invoking any provider or model.
        for _ in range(7):
            await add(new, "Seedance", seed)
        old = list(gallery.items)
        assert len(old) == 9
        target = new._shot_identity()
        run = rows._prepare_run(new, target)
        job = "job-" + uuid4().hex
        checkpoint = video._seedance_recovery_value(dict(
            task_id=job, task_identity="broker_task", stage="accepted", status="queued",
            model_id=video.SEEDANCE_2_6_MODEL_ID, generation_origin=origin))
        run.parameter_values["model_id"] = video.MODEL_NAME_SEEDANCE_2_6
        run._hmb_requested_edit_shot = target
        new._hmb_row_runs[rows.active(new)] = run
        run._generation_run_active.set()
        run._bind_video_history()
        assert not new._generation_run_active.is_set()

        def board(action):
            set_value(new, media.VIDEO_GALLERY, dict(schema="hmb-seedance-gallery-action-v1",
                action=action, runtime_id=gallery.runtime, channel=gallery.channel,
                slot=gallery.slot, request_id=uuid4().hex))

        with patch.object(new, "publish_update_to_parameter", wraps=new.publish_update_to_parameter) as events:
            try:
                run._begin_generation_preview()
                started = gallery.activity["started_at_ms"]
                assert started and gallery.activity["phase"] == "preparing"
                assert gallery.activity["shot"] == target["shot_name"] and gallery.activity["model"] == "Seedance 2.6"
                run._publish_generation_preview("submitting", generation_id="")
                assert gallery.activity["phase"] == "submitting"
                run.set_parameter_value(rows.RECOVERY, checkpoint)
                for phase in ("queued", "running", "downloading", "verifying"):
                    if phase in ("queued", "running"):
                        run._set_generation_status(phase, generation_id=job)
                    else:
                        run._publish_generation_preview(phase, generation_id=job)
                    if phase == "running":
                        # A late SDK hydration must not replay the older queued checkpoint.
                        new._restore_generation_recovery_preview()
                    board("expand")
                    await cards(new)
                    assert len(gallery.value()["shots"]) == 4
                    board("collapse")
                    assert not gallery.value()["shots"] and list(gallery.items) == old
                    assert gallery.activity["phase"] == phase and not gallery.activity.get("saved_wait"), gallery.activity
                    assert gallery.activity["model"] == "Seedance 2.6" and gallery.activity["mode"] == "Shot"
                    assert gallery.activity["started_at_ms"] == started and run._generation_run_active.is_set()
                run._record_local_gallery_video("Seedance 2.6", job, str(seed), digest, origin=origin)
                latest = run._hmb_video_gallery.latest_id
                assert latest and latest not in old
                run._publish_generation_preview("succeeded", generation_id=job)
                run.set_parameter_value(rows.RECOVERY, dict(checkpoint, stage="local_succeeded", status="succeeded"))
                assert gallery.activity["phase"] == "verifying" and gallery.activity["started_at_ms"] == started
                await asyncio.gather(*tuple(run._hmb_video_gallery.tasks))
            finally:
                run._generation_run_active.clear()
                rows._finish_run(new, run)
            assert (await cards(new))[0]["id"] == latest and gallery.items[latest]["video_url"]
            updates = [call.args[1] for call in events.call_args_list if call.args[0] == media.VIDEO_GALLERY]
            assert updates and gallery.latest_id == latest and gallery.activity is None
            settled = False
            for update in updates:
                activity = update["activity"]
                if activity:
                    assert not settled and activity.get("live") and not activity.get("saved_wait"), activity
                    assert activity["started_at_ms"] == started
                else:
                    assert update["latest_id"] == latest and update["items"][0]["id"] == latest
                    settled = True
        print("PASS live Binding row, 9 previous videos, board open/close, delayed hydration, atomic latest handoff")


async def restore_report_stars(engine, snapshot):
    """Reopen opaque history in a new engine. No broker or previous node is available."""
    import HMBSeedanceGeneration as video
    import _hmb_client_review_media as media
    import _hmb_review as review
    from HMB_Seedance_Execution_Mode_Host_Regression import register, send
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
    from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest

    history, expected = snapshot
    schema = register(engine, {"HMBSeedanceGeneration": video})
    engine.event_manager.initialize_queue()
    opened = send(engine, EnsureWorkflowAndFlowRequest(flow_name="Gallery stars replay"))
    workflow = engine.open_workflows.get(opened.workflow_id)
    with engine.bind_workflow(workflow), patch.object(review, "_REPORT_PLANS", {}):
        created = send(engine, CreateNodeRequest(node_type="HMBSeedanceGeneration", specific_library_name=schema.name,
                       node_name="Report restored", create_error_proxy_on_failure=False))
        node = workflow.objects.get(created.node_name)
        with patch.object(node, "_create_broker_bridge", side_effect=AssertionError("No report on replay")) as bridge:
            send(engine, SetParameterValueRequest(node_name=node.name, parameter_name=media.VIDEO_HISTORY,
                                                 value=json.loads(history), initial_setup=True))
            async with asyncio.timeout(10):
                while not node._hmb_video_gallery.items or node._hmb_video_gallery.tasks:
                    await asyncio.sleep(.02)
            rows = node.get_parameter_value(media.VIDEO_GALLERY)["items"]
            assert [(r["id"], r["model"]) for r in rows] == expected
            assert all(r["reported"] and r["video_url"] for r in rows)
            bridge.assert_not_called()
    print("PASS two reported stars after a fresh SDK engine replay, no resubmission")


async def exercise(engine, folder):
    import HMBSeedanceGeneration as video
    import HMBImageLoader as loader_module
    import HMBImageAssetLibrary as assets
    import _hmb_project as project
    import _hmb_node_controls as controls
    import _hmb_review as review
    import _hmb_broker_transport as transport
    import _hmb_client_review_media as media
    import _hmb_local_render_report as publication
    import HMB_Gallery_Report_Regression as report_fixture
    from griptape_nodes.node_library.library_registry import LibraryRegistry
    from HMB_Seedance_Execution_Mode_Host_Regression import register, select, send
    from HMB_Gallery_Report_Regression import MockPortal, ORIGIN, TASK, PROJECT
    from _hmb_video_tools import _find_ffmpeg
    from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
    from griptape_nodes.retained_mode.events.parameter_events import (
        AddParameterToNodeRequest, GetNodeElementDetailsRequest, SetParameterValueRequest,
    )
    from griptape.artifacts import VideoUrlArtifact
    assert all(Path(mod.__file__).resolve().parent == ROOT for mod in (video, media, review, publication))
    await capacity_and_restore(media, folder)
    schema = register(engine, {"HMBSeedanceGeneration": video, "HMBImageLoader": loader_module,
                               "HMBImageAssetLibrary": assets})
    engine.event_manager.initialize_queue()
    opened = send(engine, EnsureWorkflowAndFlowRequest(flow_name="Gallery fixture"))
    workflow = engine.open_workflows.get(opened.workflow_id)
    portal = MockPortal()
    # The owner's star can default to self-completion. The gallery may only
    # offer a fresh ordinary report, even when the owner is also a lead.
    portal.current_contract(direct=False)
    portal.star_plan = json.loads(json.dumps(portal.plan))
    portal.star_plan.update(action="self_complete", phase="submit", check_token="f" * 64)
    portal.star_plan["request_payload"]["action"] = "self_complete"

    def create(name):
        result = send(engine, CreateNodeRequest(node_type="HMBSeedanceGeneration", specific_library_name=schema.name,
                                               node_name=name, create_error_proxy_on_failure=False))
        return workflow.objects.get(result.node_name)

    async def settle(node):
        gallery = node._hmb_video_gallery
        if gallery.tasks:
            await asyncio.wait_for(asyncio.gather(*gallery.tasks), 20)
        return node.get_parameter_value(media.VIDEO_GALLERY)

    with (engine.bind_workflow(workflow),
          patch.object(project, "PRODUCTION_PROJECTS_ROOT", (folder / "projects").as_posix()),
          patch.multiple(assets, DEFAULT_PROJECTS_ROOT=folder / "projects",
                         PRODUCTION_PROJECTS_ROOT=(folder / "projects").as_posix()),
          patch.object(transport, "_broker_load_token", return_value="SYNTHETIC_ONLY"),
          patch.object(transport, "_broker_clear_token", side_effect=AssertionError("Token writes forbidden"))):
        activity_projection(video, media, create("Activity fixture"))
        node = create("Review one")
        def verify_single_gallery():
            doc = send(engine, GetNodeElementDetailsRequest(node_name=node.name)).element_details
            rows = {row["name"]: row for row in doc["children"] if row.get("name")}
            assert "Volcengine Advanced" not in rows
            advanced = next(r for r in rows["AI Broker"]["children"] if r["name"] == "Volcengine Advanced")
            assert "resume_generation_id" in {r["name"] for r in advanced["children"]}
            route = "local_video_upload_service"
            settings = rows["Generation Settings"]["children"]
            assert route not in {r["name"] for r in advanced["children"]}
            assert [r["name"] for r in settings][-2:] == ["output_format", route]
            ui = settings[-1]["ui_options"]
            assert ui["display_name"] == "Render Route" and not ui.get("hide")
            assert list(ui["simple_dropdown"]) == ["Griptape Cloud", "Volcengine TOS", "BytePlus Use Token"]
            assert rows["video_url"]["ui_options"]["hide"] and node.get_parameter_by_name("video_url").hide
            assert rows["VIDEO_OUT"]["ui_options"]["display_name"] == "video_url"
            assert not rows["VIDEO_OUT"]["ui_options"]["hide_handles"]
            assert "video_url" in node.get_parameter_by_name("VIDEO_OUT").tooltip
            assert not node.get_parameter_by_name("VIDEO_OUT").hide
            order = list(rows)
            assert max(order.index("output_file"), order.index("kling_output_file")) < order.index("VIDEO_OUT")
            assert order.index("VIDEO_OUT") + 1 == order.index(media.VIDEO_GALLERY)
            assert not node.get_parameter_by_name(media.VIDEO_GALLERY).hide

        verify_single_gallery()
        node.get_parameter_by_name("video_url").update_ui_options({"hide": False, "hide_property": False})
        node._update_parameter_visibility()
        verify_single_gallery()
        gallery = node._hmb_video_gallery
        node.set_parameter_value("prompt", "New edition")
        shot = folder / "projects/show/pipelines/shot/ai_shot/e206s001c001__"
        seed, kling = shot / "staticfiles/영상 01.mp4", folder / "영상 02.mov"
        seed.parent.mkdir(parents=True)
        for path, size in ((seed, "320x180"), (kling, "1440x810")):
            subprocess.run([_find_ffmpeg(), "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i",
                "testsrc2=size=" + size + ":r=24", "-f", "lavfi", "-i", "sine=frequency=360",
                "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(path)], check=True)
        sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
        hashes = sha(seed), sha(kling)
        # A saved video may be restored by two generator nodes at once.
        # They share derivatives, never the caller's source verification.
        driver = node.engine.static_files_manager.storage_driver
        with patch.object(media, "_gallery_root", return_value=folder / "row-preview"):
            await row_open_preview(media, review, driver, kling)
        record = {"path": str(seed), "sha256": hashes[0]}
        with (patch.object(media, "_gallery_root", return_value=folder / "cache-test"),
              patch.object(media.subprocess, "run", wraps=subprocess.run) as run):
            async def prepare_pair(playback):
                return await asyncio.gather(*(asyncio.to_thread(
                    media._gallery_media, dict(record), driver, playback=playback) for _ in range(2)))
            a, b = await prepare_pair(False)
            assert a == b and a["thumbnail_url"] and a["video_url"] and run.call_count == 1
            cmd = run.call_args.args[0]
            assert cmd.index("-threads") < cmd.index("-i") and cmd[cmd.index("-threads") + 1] == "1"
            original_url = a["video_url"]
            a, b = await prepare_pair(True)
            assert a == b and a["video_url"] == original_url and run.call_count == 1
            assert (await prepare_pair(False))[0]["thumbnail_url"] and run.call_count == 1
            try:
                await asyncio.to_thread(media._gallery_media, {**record, "path": str(kling)}, driver)
            except ValueError as exc:
                assert str(exc) == "Video changed"
            else:
                raise AssertionError("A cached poster must never authorize a different original")
            assert run.call_count == 1
        print("PASS simultaneous restore, one poster and no transcode, warm cache and wrong source rejected")
        # Output-only workflows predate VIDEO_HISTORY. Let the actual SDK replay
        # them with no manual restore callback, and check removal survives replay.
        legacy = create("Legacy original")
        original = VideoUrlArtifact(value=str(seed), name=seed.name)
        def replay_output(target, name="VIDEO_OUT"):
            send(engine, SetParameterValueRequest(node_name=target.name, parameter_name=name,
                 value=original, initial_setup=True, is_output=True))
            send(engine, GetNodeElementDetailsRequest(node_name=target.name))
        async def restored_cards(target):
            for _ in range(200):
                await asyncio.sleep(.02)
                if not getattr(target, "_hmb_legacy_gallery_pending", False) and not target._hmb_video_gallery.tasks:
                    break
            return target._hmb_video_gallery.value()["items"]

        replay_output(legacy)
        cards = await restored_cards(legacy)
        assert len(cards) == 1 and cards[0]["video_url"] and cards[0]["thumbnail_url"], cards
        assert not cards[0]["can_report"] and cards[0]["model"] == "Local"
        assert legacy.parameter_output_values["VIDEO_OUT"].value == str(seed)
        key = cards[0]["id"]
        old_gallery = legacy._hmb_video_gallery
        try:
            media._gallery_report_target(old_gallery.records[key])
        except review.GalleryReportError:
            pass
        else:
            raise AssertionError("Local original without a receipt was reportable")
        old_gallery.command(legacy, dict(schema="hmb-seedance-gallery-action-v1", action="remove",
                            id=key, request_id=uuid4().hex, runtime_id=old_gallery.runtime))
        removed = create("Removed old original")
        replay_output(removed, "video_url")
        removed.set_parameter_value(media.VIDEO_HISTORY, legacy.get_parameter_value(media.VIDEO_HISTORY), initial_setup=True)
        assert not await restored_cards(removed) and sha(seed) == hashes[0]
        private = create("Private saved output")
        replay_output(private)
        private.parameter_output_values["generation_id"] = "job-mybox-private"
        assert not await restored_cards(private)
        assert media._legacy_gallery_original(str(kling), folder / "GTN_CONFIG_WORKSPACE_DIRECTORY") is None
        assert media._legacy_gallery_original("https://example.invalid/video.mov", folder) is None
        print("PASS legacy local gallery, private and unrelated paths excluded, deletion retained, no report")
        # Replay a previous local video AND a different queued Task. The old
        # movie has no receipt for this Task and must never inherit its ID.
        from urllib.parse import quote
        old_url = ("http://localhost:8124/external/" + quote(seed.as_posix(), safe="/:") + "?v=deadbeef"
                   if os.name == "nt" else str(seed))
        for bad in ("https://remote.invalid/external/P:/private.mov", "http://localhost/external/C:/%2e%2e/o.mov",
                    "http://other@localhost/workspace/a.mp4", "http://localhost/workspace/%5cshare/video.mov"):
            assert not video._legacy_player_path(bad, folder)
        assert video._legacy_player_path(old_url, folder) == str(seed)
        pending = create("Saved wait and previous movie")
        cp = video._seedance_recovery_value({"task_id": "job-" + uuid4().hex, "task_identity": "broker_task",
            "status": "queued", "stage": "refresh", "output_file": str(seed.with_name("pending.mov")),
            "generation_origin": {"channel_uuid": str(uuid4()), "shot_uuid": str(uuid4()), "number": 1,
                                  "name": "e206s001c001__", "source_node_instance_id": str(uuid4())}})
        pending.set_parameter_value(video.SEEDANCE_RECOVERY_PARAMETER, cp, initial_setup=True, emit_change=False)
        send(engine, SetParameterValueRequest(node_name=pending.name, parameter_name="video_url",
             value=VideoUrlArtifact(value=old_url, name=seed.name), initial_setup=True, is_output=True))
        pending._hmb_restore_current_ui()
        restored = await restored_cards(pending)
        assert len(restored) == 1 and restored[0]["video_url"] and not restored[0]["can_report"], restored
        assert pending._hmb_video_gallery.activity["saved_wait"] is True
        assert pending._generation_recovery_blocks_new_submission()
        assert pending._generation_recovery_state()["task_id"] == cp["task_id"]
        assert video._pending_render_shot(cp) and pending._saved_broker_wait(cp)
        with patch.object(video._shot_routing, "set_shot_edit_lock") as lock:
            pending._sync_render_edit_lock(cp)
            assert lock.call_args.args[1] is None
            pending._generation_run_active.set()
            try:
                pending._sync_render_edit_lock(cp)
                assert lock.call_args.args[1]["shot_uuid"] == cp["generation_origin"]["shot_uuid"]
            finally:
                pending._generation_run_active.clear()
        assert not pending._saved_broker_wait({**cp, "status":"submission_unknown"})
        print("PASS saved wait, previous player, no inherited Task, active lease and resubmission protection")
        latest = VideoUrlArtifact(value=str(kling), name=kling.name)
        node.parameter_output_values["VIDEO_OUT"] = latest
        review.bind_task_project(TASK, PROJECT)
        review.bind_task_origin(TASK, ORIGIN)
        node._begin_generation_preview()
        assert gallery.activity["phase"] == "preparing"
        node._publish_generation_preview("source_preparing", generation_id="")
        assert gallery.activity["phase"] == "source_preparing" and not gallery.activity["started_at_ms"]
        node._publish_generation_preview("queued", generation_id=TASK)
        assert gallery.activity["phase"] == "queued" and gallery.activity["started_at_ms"] > 0
        assert gallery.activity["shot"] == "" and not gallery.items
        node._publish_generation_preview("verifying", generation_id=TASK)
        node._record_local_gallery_video("Seedance", TASK, str(seed), hashes[0])
        assert gallery.activity is None and len(gallery.items) == 1
        node._publish_generation_preview("verifying", generation_id=TASK)
        assert gallery.activity is None
        node._publish_generation_preview("succeeded", generation_id=TASK)
        node._publish_generation_preview("running", generation_id="job-other")
        assert gallery.activity["phase"] == "running" and len(gallery.items) == 1
        node._publish_generation_preview("failed", generation_id="job-other")
        assert gallery.activity["phase"] == "failed" and len(gallery.items) == 1
        node._publish_generation_preview("idle", generation_id="")
        assert gallery.activity is None
        node._record_local_gallery_video("Seedance", TASK, str(seed), hashes[0])
        kling_id = "gen-" + "d" * 32
        node._record_local_gallery_video("Kling", kling_id, str(kling), hashes[1])
        state = await settle(node)
        assert len(state["items"]) == 2, state
        second, first = state["items"]
        assert [second["model"], first["model"]] == ["Kling", "Seedance"]
        assert all(item["video_url"] and item["thumbnail_url"] and item["can_report"] for item in state["items"]), state
        assert not portal.calls
        assert not node.get_parameter_by_name(media.VIDEO_GALLERY).serializable
        assert node.get_parameter_by_name(media.VIDEO_HISTORY).serializable

        async def command(action, card, **fields):
            value = dict(schema="hmb-seedance-gallery-action-v1", action=action, id=card["id"],
                         request_id=uuid4().hex, runtime_id=gallery.runtime)
            value.update(fields)
            send(engine, SetParameterValueRequest(node_name=node.name, parameter_name=media.VIDEO_GALLERY, value=value))
            return await settle(node)

        assert len((await command("remove", first, runtime_id=uuid4().hex))["items"]) == 2
        original_url = second["video_url"]
        playback = await command("prepare_playback", second)
        assert playback["items"][0]["video_url"] == original_url and ".mov" in original_url
        assert playback["result"]["status"] == "ok", playback
        # A paused original delivers the exact full-size frame.
        drops = []
        with patch.object(project, "PRODUCTION_PROJECTS_ROOT", (folder / "projects").as_posix()):
            fields = dict(paused=True, time_us=291666, duration_us=1000000, x=-10.25, y=0,
                          drop_selection="hmb-image-canvas-drop-" + uuid4().hex)
            names = set(workflow.nodes.name_to_parent_flow_name)
            for change in (dict(paused=False), dict(time_us=-1), dict(time_us=True), dict(time_us=1000001),
                           dict(duration_us=2000000), dict(path=str(kling)), dict(x=None), dict(drop_selection="bad")):
                result = await command("frame_to_loader", first, **{**fields, **change})
                assert result["result"]["status"] == "error", change
            async def lost_card(fn, *args):
                assert fn is media._gallery_frame
                gallery.items.pop(first["id"])
                return seed, 0, b"stale", ""

            with patch.dict(gallery.items), patch.object(media.asyncio, "to_thread", lost_card):
                result = await command("frame_to_loader", first, **fields)
                assert result["result"]["status"] == "error"
            async def cancel_decode(fn, *args):
                assert fn is media._gallery_frame
                gallery.close()
                await asyncio.sleep(0)
                raise AssertionError("Decoder ignored gallery close")

            with patch.object(media.asyncio, "to_thread", cancel_decode):
                try:
                    await command("frame_to_loader", first, **fields)
                except asyncio.CancelledError:
                    pass
                else:
                    raise AssertionError("Expected a cancelled gallery job")
            assert names == set(workflow.nodes.name_to_parent_flow_name) and not (shot / "image").exists()
            for card, path, parent in ((first, seed, shot), (second, kling, folder)):
                fields["drop_selection"] = "hmb-image-canvas-drop-" + uuid4().hex
                request_id = uuid4().hex
                state = await command("frame_to_loader", card, request_id=request_id, **fields)
                assert state["result"]["status"] == "ok", state["result"]
                created, = set(workflow.nodes.name_to_parent_flow_name) - names
                names.add(created)
                loader = workflow.objects.get(created)
                assert isinstance(loader, loader_module.HMBImageLoader)
                image = Path(loader.parameter_output_values["IMAGE_OUT"].value)
                assert image == Path(loader.parameter_output_values["path"]) and image.parent == parent / "image"
                assert loader.metadata["position"] == {"x": -10.25, "y": 0}
                expected = subprocess.check_output([_find_ffmpeg(), "-nostdin", "-loglevel", "error", "-i", str(path),
                    "-vf", r"select=eq(n\,7)", "-frames:v", "1", "-c:v", "png", "-f", "image2pipe", "pipe:1"])
                assert image.read_bytes() == expected
                assert loader.metadata[controls.GENERATED_IMAGE_ORIGIN] == {"file_name": image.name, "sha256": sha(image)}
                drops.append((image, expected))
                await command("frame_to_loader", card, request_id=request_id, **fields)
                collision = await command("frame_to_loader", card, **fields)
                assert collision["result"]["status"] == "error" and names == set(workflow.nodes.name_to_parent_flow_name)
            fields["drop_selection"] = "hmb-image-canvas-drop-" + uuid4().hex
            with patch.object(controls, "create_image_canvas_loader", side_effect=ValueError("closed")):
                assert (await command("frame_to_loader", first, **fields))["result"]["status"] == "error"
            assert list((shot / "image").iterdir()) == [drops[0][0]]
            raw = seed.read_bytes()
            seed.write_bytes(kling.read_bytes())
            try:
                assert (await command("frame_to_loader", first, **fields))["result"]["status"] == "error"
            finally:
                seed.write_bytes(raw)
            assert names == set(workflow.nodes.name_to_parent_flow_name) and not portal.calls
            print("PASS video frame -> native HMB Image Loader, Shot and standalone, original 1440x810, duplicate, rollback")
        with (patch.object(node, "_selected_broker_server_url", return_value=ORIGIN),
              patch.object(node, "_create_broker_bridge", side_effect=lambda **kw: video._HMBAIBrokerBridge(opener=portal, **kw))):
            unavailable = await command("preview_report", second)
            assert unavailable["result"]["status"] == "error" and not portal.calls
            check = await command("preview_report", first)
            assert check["result"]["status"] == "confirm" and portal.calls == ["star-preview", "preview"], check
            assert "check_token" not in json.dumps(check)
            token = check["result"]["confirmation_id"]
            submitted = await command("submit_report", first, confirmation_id=token)
            assert submitted["result"]["status"] == "ok" and submitted["items"][1]["reported"], submitted
            assert not submitted["items"][0]["reported"] and portal.receipt["task_id"] == TASK
            assert portal.calls == ["star-preview", "preview", "apply"]
            await command("submit_report", first, confirmation_id=token)
            # Another node may have opened the same card before the first
            # receipt arrived. Its stale preview and late stamp must be safe.
            card_id = first["id"]
            stored = media._gallery_root() / (card_id + ".json")
            assert review._read(stored)["reported"] is True
            for action in ("preview_report", "submit_report"):
                gallery.records[card_id]["reported"] = False
                gallery.items[card_id]["reported"] = False
                existing = await command(action, first, confirmation_id=token)
                assert existing["result"]["status"] == "ok" and existing["items"][1]["reported"]
                assert "이미" in existing["result"]["message"] and "confirmation_id" not in existing["result"]
            gallery.records[card_id].pop("stamp", None)
            gallery.records[card_id]["reported"] = gallery.items[card_id]["reported"] = False
            await gallery._prepare(node, [card_id])
            assert review._read(stored)["reported"] and gallery.items[card_id]["reported"]
            assert portal.calls == ["star-preview", "preview", "apply"]
            print("PASS lead star -> ordinary report only, stale preview, replay and late stamp sent no further requests")
        # Direct generation IDs need an exact published receipt, never a filename guess.
        task = "job-" + "e" * 32
        event = {"event_key": publication.event_key_for_generation("kling-4.0", kling_id), "state": "sent",
                 "receipt": {"publication_status":"published", "status":"completed","task_id":task},
                 "broker_url":ORIGIN, "expected_original_sha256":hashes[1],
                 "metadata":{"generation_id":kling_id, "model":"kling-4.0", "project_id":PROJECT, "export_sha256":hashes[1]}}
        # The portal validates the URL, payload, owner, cut keys and single-use request.
        # Kling must use the *published* task, never the local generation ID.
        route = f"{ORIGIN}/api/v1/reviews/tasks/{task}/cut-workflow/"
        with (patch.object(publication, "_read_journal", return_value=event),
              patch.multiple(report_fixture, TASK=task, ROUTE=route, BASE={**report_fixture.BASE, "task_id": task}),
              patch.object(node, "_selected_broker_server_url", return_value=ORIGIN),
              patch.object(node, "_create_broker_bridge",
                           side_effect=lambda **kw: video._HMBAIBrokerBridge(opener=kling_portal, **kw)),
              patch.object(transport, "_broker_log_transport_error")):
            kling_portal = MockPortal()
            kling_portal.current_contract()
            assert media._gallery_report_target(gallery.records[second["id"]]) == (ORIGIN, task, PROJECT)
            event["metadata"]["export_sha256"] = hashes[0]
            assert (await command("preview_report", second))["result"]["status"] == "error"
            assert not kling_portal.calls
            event["metadata"]["export_sha256"] = hashes[1]

            async def preview_kling():
                snapshot = await command("preview_report", second)
                result = snapshot["result"]
                assert result["status"] == "confirm" and result["id"] == second["id"], result
                assert "CGT" in result["message"] and "PRIVATE_TEXT" not in json.dumps(snapshot)
                assert not snapshot["items"][0]["reported"] and snapshot["items"][1]["reported"]
                return result["confirmation_id"]

            # Closing the confirmation emits no submit command. A new preview
            # must invalidate the abandoned confirmation on the SDK side.
            abandoned = await preview_kling()
            assert await preview_kling() != abandoned
            stale = await command("submit_report", second, confirmation_id=abandoned)
            assert stale["result"]["status"] == "error"
            assert kling_portal.calls == ["star-preview", "preview"] * 2
            changed = await preview_kling()
            with patch.dict(event["receipt"], task_id="job-" + "f" * 32):
                rejected = await command("submit_report", second, confirmation_id=changed)
                assert rejected["result"]["status"] == "error" and "apply" not in kling_portal.calls

            # A failed report cannot remove the movie, mark the star, or retry itself.
            kling_portal.mode = "conflict"
            denied = await preview_kling()
            failed = await command("submit_report", second, confirmation_id=denied)
            assert failed["result"]["status"] == "error" and not failed["items"][0]["reported"]
            assert failed["items"][0]["video_url"] and failed["items"][1]["reported"]
            assert kling_portal.calls.count("apply") == 1 and not kling_portal.receipt
            assert hashes == (sha(seed), sha(kling)) and node.parameter_output_values["VIDEO_OUT"] is latest

            # Explicitly retry with a fresh confirmation, then lose the response.
            # The client may retrieve that one operation, never send another apply.
            kling_portal.mode = "lost"
            fresh = await preview_kling()
            start = len(kling_portal.calls)
            request_id = uuid4().hex
            accepted = await command("submit_report", second, confirmation_id=fresh, request_id=request_id)
            assert accepted["result"]["status"] == "ok" and all(r["reported"] for r in accepted["items"])
            assert kling_portal.receipt["task_id"] == task
            await command("submit_report", second, confirmation_id=fresh, request_id=request_id)
            await command("submit_report", second, confirmation_id=fresh)
            assert kling_portal.calls[start:] == ["apply", "status?request_id=" + kling_portal.receipt["request_id"]]
            assert portal.calls == ["star-preview", "preview", "apply"]
            report_snapshot = (json.dumps(node.get_parameter_value(media.VIDEO_HISTORY)),
                               [(second["id"], "Kling"), (first["id"], "Seedance")])
            assert "reported" not in report_snapshot[0] and fresh not in report_snapshot[0]
            print("PASS exact Kling receipt, cancelled preview, changed Task, 409, lost reply, duplicate protection")
        after = await command("remove", second)
        assert all(path.read_bytes() == expected for path, expected in drops)
        # The Loader survives deleting the original card and admits its own
        # bytes as a manual reference, even without an ImageAsset catalog row.
        for port in ("IMAGE_OUT", "path"):
            receiver = create(f"Only {port}")
            receiver.set_parameter_value("task", video.TASK_REFERENCE_TO_VIDEO, initial_setup=True)
            receiver.set_parameter_value("prompt", "Use the selected frame.", initial_setup=True)
            receiver.set_parameter_value(video.ONLY_PROJECT_PARAMETER, "superwings12", initial_setup=True)
            select(engine, video, receiver)
            slot = send(engine, AddParameterToNodeRequest(node_name=receiver.name,
                                                         parent_container_name="reference_images")).parameter_name
            send(engine, CreateConnectionRequest(source_node_name=loader.name, source_parameter_name=port,
                                                  target_node_name=receiver.name, target_parameter_name=slot))
            await receiver._await_connected_hmb_image_loaders()
            await receiver._await_manual_reference_content()
            params = receiver._resolve_exact_shot_generation_inputs(receiver._get_parameters())
            admitted = receiver._registered_image_inputs(params)
            assert admitted["reference_images"] == [str(image)]
            assert admitted["_hmb_only_restored_image_digests"] == {str(image): sha(image)}
        print("PASS retained frame -> Only through IMAGE_OUT and path after history removal")
        assert [item["id"] for item in after["items"]] == [first["id"]]
        assert hashes == (sha(seed), sha(kling))
        assert node.parameter_output_values["VIDEO_OUT"] is latest
        assert node.get_parameter_value("prompt") == "New edition"
        history = json.loads(json.dumps(node.get_parameter_value(media.VIDEO_HISTORY)))
        assert str(folder) not in str(history) and "token" not in str(history)
        restored = create("Review restored")
        restored.set_parameter_value(media.VIDEO_HISTORY, history, initial_setup=True)
        for _ in range(80):
            if restored._hmb_video_gallery.items:
                break
            await asyncio.sleep(0.025)
        assert restored._hmb_video_gallery.items, "No gallery after serialized SDK replay"
        restored._record_local_gallery_video("Kling", kling_id, str(kling), hashes[1])
        same = await settle(restored)
        assert len(same["items"]) == 1 and same["items"][0]["id"] == first["id"], same
        assert same["items"][0]["video_url"] and same["items"][0]["reported"]
        restored._record_local_gallery_video("Seedance", "job-mybox-private", str(kling), hashes[1], private=True)
        restored._record_local_gallery_video("BytePlus", "native-1", str(seed), hashes[0])
        restored_items = (await settle(restored))["items"]
        assert not any(item["can_report"] for item in restored_items[:2])
        assert all(item["video_url"] for item in restored_items[:2])
        print("PASS real SDK gallery, 2 local files, no proxy, 2 simulated reports, verified restore, zero network")

    with (patch.object(project, "PRODUCTION_PROJECTS_ROOT", (folder / "projects").as_posix()),
          patch.multiple(assets, DEFAULT_PROJECTS_ROOT=folder / "projects",
                         PRODUCTION_PROJECTS_ROOT=(folder / "projects").as_posix())):
        await shot_history(engine, schema, seed, kling)
    LibraryRegistry.unregister_library(schema.name, event_manager=engine.event_manager)
    return report_snapshot


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    with tempfile.TemporaryDirectory(prefix="hmb-gallery-host-") as temp, ExitStack() as guards:
        folder = Path(temp).resolve(strict=True)
        for key in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME",
                    "GTN_ENGINE_CONFIG_DIR", "GTN_ENGINE_DATA_DIR", "GTN_ENGINE_STATE_DIR", "GTN_CONFIG_WORKSPACE_DIRECTORY"):
            (folder / key).mkdir()
            os.environ[key] = str(folder / key)
        from griptape_nodes.retained_mode.engine import engine_scope
        loop = asyncio.new_event_loop()
        for obj, method in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection")):
            guards.enter_context(patch.object(obj, method, side_effect=AssertionError("Network prohibited")))
        try:
            with engine_scope() as engine:
                snapshot = loop.run_until_complete(exercise(engine, folder))
            with engine_scope() as restarted:
                loop.run_until_complete(restore_report_stars(restarted, snapshot))
        finally:
            loop.close()
            logging.shutdown()
