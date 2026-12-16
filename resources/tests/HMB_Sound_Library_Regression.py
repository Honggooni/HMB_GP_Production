from __future__ import annotations

"""Sound confinement, transactional authoring and real retained-SDK hydration.

All audio and SDK settings are disposable; no model, server or user folder write.
"""
import copy
import asyncio
import hashlib
import json
import logging
import os
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock
from uuid import NAMESPACE_URL, uuid4, uuid5
import wave

ROOT = Path(os.environ.get("HMB_TEST_LIBRARY_ROOT", Path(__file__).resolve().parents[2])).resolve(strict=True)
sys.path.insert(0, str(ROOT))
import _hmb_sound as helper
import HMBSoundLibrary as target
import _hmb_shot_routing as routing
assert all(Path(module.__file__).resolve().parent == ROOT for module in (helper, target, routing))
try:
    from griptape_nodes.retained_mode.engine import engine_scope
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
    from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
    from griptape_nodes.retained_mode.events.flow_events import SerializeFlowToCommandsRequest
    NATIVE = True
except ImportError:
    NATIVE = False

CHANNEL = "11111111-1111-4111-8111-111111111111"
SHOTS = [{"shot_uuid": f"33333333-3333-4333-8333-{n:012d}", "number": n, "name": f"Shot {n}", "revision": 1} for n in (1, 2)]
_document = {"channel_uuid": CHANNEL, "generation": 1, "shots": SHOTS}
CATALOG = {"schema": "hmb-shot-routing-catalog", "version": 1,
    "publisher_instance_uuid": "22222222-2222-4222-8222-222222222222", **_document,
    "metadata_sha256": hashlib.sha256(json.dumps(_document, sort_keys=True, separators=(",", ":")).encode()).hexdigest()}


def make_wave(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1); output.setsampwidth(2); output.setframerate(48000)
        output.writeframes(struct.pack("<h", 4000) * 12000)


class ControlledThread:
    pending = []
    def __init__(self, target=None, **_kwargs): self.target, self.running = target, False
    def start(self): self.running = True; self.pending.append(self)
    def is_alive(self): return self.running
    def run(self):
        self.pending.remove(self)
        try: self.target()
        finally: self.running = False


class SoundLinkRegression(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Windows junction")
    def test_join_source_rejects_junction_before_publication(self):
        import _winapi
        with tempfile.TemporaryDirectory() as directory:
            audio = Path(directory) / "show" / "Ai_Ct_audio"
            audio.mkdir(parents=True)
            outside = Path(directory) / "outside"
            make_wave(outside / "voice.wav")
            link = audio / "Voice"
            _winapi.CreateJunction(str(outside), str(link))
            try:
                with self.assertRaises(helper.SoundError):
                    helper._source_path(audio, "Voice/voice.wav")
            finally:
                link.rmdir()
            self.assertTrue((outside / "voice.wav").is_file())

    def test_actual_symlink_escape_if_supported(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        audio = root / "audio"; audio.mkdir()
        outside = root / "outside.wav"; outside.write_bytes(b"outside")
        linked = audio / "linked.wav"
        try: linked.symlink_to(outside)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314 or os.environ.get("HMB_REQUIRE_SOUND_SYMLINK") == "1":
                raise
            self.skipTest("Windows symlink privilege unavailable")
        with self.assertRaises(helper.SoundError): helper._source_path(audio, "linked.wav")


class SoundConcatenationRegression(unittest.TestCase):
    stem = "e201_s003c002-s005c001__"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="hmb_sound_concat_")
        self.addCleanup(tmp.cleanup)
        self.audio = Path(tmp.name).resolve() / "show" / "Ai_Ct_audio"
        self.first = self.audio / "대사 [A], 1" / "e201s003c002__.wav"
        self.second = self.audio / "B" / "e201s005c001__.wav"
        make_wave(self.first)
        self.second.parent.mkdir(parents=True)
        with wave.open(str(self.second), "wb") as output:
            output.setparams((2, 2, 24000, 0, "NONE", "not compressed"))
            output.writeframes(struct.pack("<hh", -5000, 8000) * 12000)
        self.tracks = [helper.make_sound_track(self.audio, p.relative_to(self.audio).as_posix())
                       for p in (self.first, self.second)]
        self.snapshot = dict(schema=helper.SCHEMA, version=1, project_root=str(self.audio),
                             project_id="show", project_uid=helper.project_uid(self.audio), tracks=self.tracks)
        self.target = self.first.with_name(self.stem + ".wav")

    def prepare(self, **kwargs):
        return helper.prepare_sound_concatenation(self.snapshot, output_stem=self.stem, **kwargs)

    def test_order_trim_gain_decoded_lengths_and_catalog(self):
        originals = [p.read_bytes() for p in (self.first, self.second)]
        self.tracks[0].update(in_seconds=.05, out_seconds=.15, transcript="첫째", target="A")
        self.tracks[1].update(in_seconds=.25, gain_db=-6, transcript="둘째", target="A")
        self.tracks.insert(1, dict(self.tracks[0], instance_id="disabled", enabled=False))
        before = copy.deepcopy(self.snapshot)
        helper.scan_sound_project(self.audio)
        pending = self.prepare()
        self.assertFalse(self.target.exists())
        self.assertEqual(pending.clip_durations, (.1, .25))
        self.assertEqual(pending.track["transcript"], "첫째\n둘째")
        self.assertEqual(pending.track["target"], "A")
        pending.publish()
        pending.discard()
        with wave.open(str(self.target), "rb") as result:
            self.assertEqual(result.getparams()[:4], (2, 2, 48000, 16800))
            result.setpos(4000)
            self.assertGreater(struct.unpack("<hh", result.readframes(1))[0], 0)
            result.setpos(6000)
            left, right = struct.unpack("<hh", result.readframes(1))
            self.assertAlmostEqual(left, -2506, delta=3)
            self.assertAlmostEqual(right, 4009, delta=3)
        self.assertEqual(self.snapshot, before)
        self.assertEqual(originals, [p.read_bytes() for p in (self.first, self.second)])
        self.assertIn(pending.asset, helper.scan_sound_project(self.audio, refresh=False))
        restored = helper.resolve_sound_tracks(dict(self.snapshot, tracks=[pending.track]))
        self.assertEqual(restored[0]["path"], str(self.target))

    def test_wav_and_mp3_from_one_selected_shot_only(self):
        from _hmb_video_tools import _find_ffmpeg
        mp3 = self.second.with_suffix(".mp3")
        subprocess.run([_find_ffmpeg(), "-nostdin", "-v", "error", "-i", str(self.second), str(mp3)],
                       check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        shot = SHOTS[0]["shot_uuid"]
        self.snapshot["channel_uuid"] = CHANNEL
        self.tracks[1] = helper.make_sound_track(self.audio, mp3.relative_to(self.audio).as_posix())
        for track in self.tracks:
            track.update(channel_uuid=CHANNEL, shot_uuid=shot)
        self.tracks.insert(0, dict(self.tracks[0], instance_id="other", shot_uuid=SHOTS[1]["shot_uuid"]))
        pending = self.prepare(channel_uuid=CHANNEL, shot_uuid=shot)
        self.assertEqual(pending.clip_durations, (.25, .5))
        pending.publish()
        self.assertEqual(pending.track["shot_uuid"], shot)
        self.assertEqual(helper.probe_sound(self.target)["duration_seconds"], .75)

    def test_settings_and_inactive_sources_are_never_lost(self):
        for field, value in (("purpose", "mix"), ("role", "SFX"), ("target", "Other"), ("loop", True),
                             ("lipsync", True), ("start_seconds", .25), ("enabled", False)):
            with self.subTest(field=field), mock.patch.dict(self.tracks[1], {field: value}):
                with self.assertRaises(helper.SoundError):
                    self.prepare()
        self.assertFalse(self.target.exists())

    def test_first_track_in_registered_site_with_other_input_in_project(self):
        import _hmb_image_asset_sites as sites
        site = self.audio.with_name("등록된 폴더")
        linked = site / "VOICE" / self.first.name
        make_wave(linked)
        with mock.patch.dict(os.environ, GTN_CONFIG_WORKSPACE_DIRECTORY=str(site.parent / "workspace")):
            profile, selected = sites.add_site_folder(self.audio, str(site), "sound")
            sites.confirm_site_folder(self.audio, "sound", profile["revision"], selected)
            source = next(row for row in helper.scan_sound_project(self.audio, profile=profile)
                          if row["relative_path"].startswith("site:"))
            self.tracks[0] = helper.make_sound_track(self.audio, source["relative_path"])
            pending = self.prepare()
            pending.publish()
            self.assertEqual(Path(pending.track["path"]), linked.with_name(self.target.name))
            self.assertIn(pending.asset, helper.scan_sound_project(self.audio, profile=profile, refresh=False))
            self.assertFalse(self.target.exists())

    def test_oversized_audio_and_edit_during_decode_never_publish(self):
        with mock.patch.object(helper, "MAX_SOURCE_BYTES", 60000):
            with self.assertRaises(helper.SoundError) as error:
                self.prepare()
            self.assertEqual(error.exception.code, "SOUND_CONCAT_LIMIT")
        passes = iter((False, True, False))

        def change_first():
            if next(passes):
                self.first.write_bytes(b"edited by another artist")

        with self.assertRaises(helper.SoundError) as error:
            self.prepare(check_current=change_first)
        self.assertEqual(error.exception.code, "SOUND_SOURCE_CHANGED")
        self.assertEqual(list(self.first.parent.iterdir()), [self.first])

    def test_existing_and_concurrent_output_survive(self):
        pending = self.prepare()
        self.target.write_bytes(b"another artist's file")
        for call in (pending.publish, self.prepare):
            with self.assertRaises(helper.SoundError) as error:
                call()
            self.assertEqual(error.exception.code, "SOUND_CONCAT_EXISTS")
            self.assertEqual(self.target.read_bytes(), b"another artist's file")
        self.assertFalse(list(self.first.parent.glob("*.tmp")))

    def test_discard_cancel_and_changed_source_leave_no_output(self):
        pending = self.prepare()
        pending.discard()
        with self.assertRaises(helper.SoundError):
            pending.publish()
        interrupted = mock.Mock(side_effect=[None, helper.SoundError("CANCELLED", "취소")])
        with self.assertRaisesRegex(helper.SoundError, "취소"):
            self.prepare(check_current=interrupted)
        self.second.write_bytes(b"changed")
        with self.assertRaises(helper.SoundError) as error:
            self.prepare()
        self.assertEqual(error.exception.code, "SOUND_SOURCE_CHANGED")
        self.assertEqual(list(self.first.parent.iterdir()), [self.first])

    def test_invalid_name_read_only_folder_and_decoder_failure(self):
        for name in ("../escape", "NUL", "x:stream", "file/name"):
            with self.assertRaises(helper.SoundError):
                helper.prepare_sound_concatenation(self.snapshot, output_stem=name)
        with mock.patch.object(helper.tempfile, "NamedTemporaryFile", side_effect=PermissionError()):
            with self.assertRaises(helper.SoundError) as error:
                self.prepare()
            self.assertEqual(error.exception.code, "SOUND_CONCAT_WRITE")
        with mock.patch.object(helper.subprocess, "run", side_effect=subprocess.TimeoutExpired("ffmpeg", 180)):
            with self.assertRaises(helper.SoundError) as error:
                self.prepare()
            self.assertEqual(error.exception.code, "SOUND_CONCAT_DECODE")
        self.assertEqual(list(self.first.parent.iterdir()), [self.first])


class SoundLibraryRegression(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="hmb_sound_library_")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.audio = self.root / "showA" / "Ai_Ct_audio"
        self.path = self.audio / "Dialogue" / "voice.wav"
        make_wave(self.path)
        self.track = helper.make_sound_track(self.audio, "Dialogue/voice.wav")
        self.snapshot = {"schema": helper.SCHEMA, "version": 1, "project_id": "showA", "project_root": str(self.audio),
            "project_uid": helper.project_uid(self.audio), "channel_uuid": "", "revision": 1, "tracks": [self.track]}

    def test_catalog_preserves_originals_and_does_not_create_missing_project(self):
        before = self.path.read_bytes()
        assets = helper.scan_sound_project(self.audio)
        self.assertEqual(assets[0]["role"], "Dialogue")
        self.assertEqual(assets[0]["relative_path"], "Dialogue/voice.wav")
        missing = self.root / "missing" / "Ai_Ct_audio"
        with self.assertRaises(helper.SoundError): helper.scan_sound_project(missing)
        self.assertFalse(missing.exists())
        self.assertEqual(self.path.read_bytes(), before)

    @unittest.skipUnless(os.name == "nt", "Windows mapped project paths require Windows path semantics")
    def test_production_sound_relocates_saved_unc_without_changing_bindings(self):
        former = Path("//192.168.200.19/v/projects/showA/Ai_Ct_audio")
        current = Path("P:/projects/showA/Ai_Ct_audio")
        relative = "Dialogue/voice.wav"
        legacy_uid = str(uuid5(NAMESPACE_URL, "hmb-sound-project:" + former.as_posix().casefold()))
        legacy_source = "sound:" + hashlib.sha256((legacy_uid + "\n" + relative.casefold()).encode()).hexdigest()
        saved = dict(self.snapshot, project_root=str(former), project_uid=legacy_uid,
            tracks=[dict(self.track, source_uid=legacy_source, path=str(former / relative))])
        self.assertEqual(helper.DEFAULT_PROJECTS_ROOT, "P:/projects")
        self.assertEqual(helper.project_uid(current), legacy_uid)
        self.assertEqual(helper.source_uid(current, relative), legacy_source)

        with mock.patch.object(Path, "resolve", side_effect=AssertionError("saved-path migration must be lexical")):
            restored = helper.normalize_sound_snapshot(saved)
            vendor = Path("S:/approved/vendor-audio")
            site_id = "site-" + "1" * 32
            profile = {"links": [{"id": site_id, "root": str(vendor)}]}
            self.assertEqual(helper.relative_audio_path(former, f"site:{site_id}/{relative}", profile), vendor / relative)
        self.assertEqual(restored["project_uid"], legacy_uid)
        self.assertEqual(restored["project_root"], str(current))
        self.assertEqual(restored["tracks"][0]["source_uid"], legacy_source)
        self.assertEqual(restored["tracks"][0]["instance_id"], saved["tracks"][0]["instance_id"])
        self.assertEqual(restored["tracks"][0]["path"], str(current / relative))

        def drive_only(path):
            self.assertTrue(path.is_relative_to(Path("P:/projects")), path)
            return path

        with (mock.patch.object(helper, "resolve_project_drive_path", side_effect=drive_only),
              mock.patch.object(helper, "_reject_reparse_path", side_effect=drive_only),
              mock.patch.object(Path, "is_dir", autospec=True, side_effect=lambda path: bool(drive_only(path))),
              mock.patch.object(helper, "media_signature", side_effect=lambda path: saved["tracks"][0]["media_signature"] if drive_only(path) else None) as media):
            tracks = helper.resolve_sound_tracks(saved)
        self.assertEqual(tracks[0]["path"], str(current / relative))
        media.assert_called_once_with(current / relative)

        with (mock.patch.object(helper, "_reject_reparse_path", side_effect=drive_only),
              mock.patch.object(helper, "resolve_project_drive_path", return_value=former),
              mock.patch.object(helper, "media_signature", side_effect=AssertionError("UNC escape reached audio read"))):
            with self.assertRaisesRegex(helper.SoundError, "P:"):
                helper.resolve_sound_tracks(saved)

    def test_four_read_only_sound_roots_refresh_restart_and_detach(self):
        import subprocess
        import _hmb_image_asset_sites as sites

        vendors = [self.audio.with_name(name) for name in ("Studio A", "Studio B", "Studio C")]
        sources = [self.path, *(root / "Dialogue" / "voice.wav" for root in vendors)]
        for source in sources[1:]:
            make_wave(source)
        roots = [self.audio, *vendors]
        original_bytes = [path.read_bytes() for path in sources]
        mkdir = Path.mkdir

        def deny_media_write(path, *args, **kwargs):
            if any(path.is_relative_to(root) for root in roots):
                raise PermissionError(f"Read-only sound share: {path}")
            return mkdir(path, *args, **kwargs)

        with (mock.patch.dict(os.environ, GTN_CONFIG_WORKSPACE_DIRECTORY=str(self.root / "workspace")),
              mock.patch.object(Path, "mkdir", deny_media_write),
              mock.patch.object(helper, "_scan_sound_inventory", wraps=helper._scan_sound_inventory) as scans):
            for root in vendors:
                profile, selected = sites.add_site_folder(self.audio, str(root), "sound")
                sites.confirm_site_folder(self.audio, "sound", profile["revision"], selected)
            worker = helper.start_sound_catalog_warmup(threading.Event(), self.root)
            worker.join(10)
            self.assertFalse(worker.is_alive())
            scans.assert_not_called()

            def catalog(refresh=False):
                rows = helper.scan_sound_project(self.audio, profile=profile, refresh=refresh)
                self.assertEqual(rows.warnings, [])
                return {row["relative_path"]: row["source_uid"] for row in rows}

            expected = catalog()
            self.assertEqual(len(set(expected.values())), 4)
            for _ in range(5):
                self.assertEqual(catalog(), expected)
            self.assertEqual(scans.call_count, 4)
            self.assertEqual(catalog(refresh=True), expected)
            self.assertEqual(scans.call_count, 8)
            script = """import json, sys
from _hmb_image_asset_sites import get_site_settings
from _hmb_sound import scan_sound_project
root = sys.argv[1]
rows = scan_sound_project(root, profile=get_site_settings(root, "sound"), refresh=False)
print(json.dumps({row["relative_path"]: row["source_uid"] for row in rows}))
"""
            restart = subprocess.check_output([sys.executable, "-B", "-c", script, str(self.audio)],
                                              cwd=ROOT, timeout=30)
            self.assertEqual(json.loads(restart), expected)
            removed, *kept = profile["links"]
            profile = sites.save_site_settings(self.audio, kept, "hq", profile["revision"],
                                               media="sound", existing_only=True)
            remaining = {rel: uid for rel, uid in expected.items()
                         if not rel.startswith("site:" + removed["id"] + "/")}
            self.assertEqual(len(remaining), 3)
            self.assertEqual(catalog(), remaining)
            self.assertEqual(scans.call_count, 8)
            self.assertEqual([path.read_bytes() for path in sources], original_bytes)
            for root in roots:
                self.assertEqual(set(root.iterdir()), {root / "Dialogue"})

    def test_extra_folder_loads_on_demand_refresh_detach_and_process_restart(self):
        import subprocess
        import _hmb_image_asset_sites as sites
        vendor = self.audio.with_name("Ai_Ct_audio_Gang")
        voice = vendor / "Dialogue" / "voice.wav"
        make_wave(voice)
        for i in range(160):
            (vendor / f"take-{i}.wav").touch()
        link = {"id": "new-gang", "label": "광주", "root": str(vendor)}
        with mock.patch.dict(os.environ, GTN_CONFIG_WORKSPACE_DIRECTORY=str(self.root / "workspace")):
            profile = sites.save_site_settings(self.audio, [link], "hq", "0", media="sound")
            relative = "site:" + profile["links"][0]["id"] + "/Dialogue/voice.wav"
            with mock.patch.object(helper, "_scan_sound_inventory", wraps=helper._scan_sound_inventory) as walk:
                worker = helper.start_sound_catalog_warmup(threading.Event(), self.root)
                worker.join(10)
                self.assertFalse(worker.is_alive())
                walk.assert_not_called()
                self.assertFalse((self.audio / ".json").exists())
                self.assertFalse((vendor / ".json").exists())
                make_wave(vendor / ".json" / "not-a-catalog-item.wav")
                site = "site:" + profile["links"][0]["id"]
                folder_names = helper.browse_sound_folder(self.audio, None, profile=profile, refresh=False)
                self.assertEqual(folder_names, [])
                self.assertCountEqual(folder_names.folders, ["Dialogue", site])
                self.assertEqual(walk.call_args.kwargs, dict(directory=self.audio, recursive=False, include_assets=False))
                selected = helper.browse_sound_folder(self.audio, site + "/Dialogue", profile=profile, refresh=False)
                self.assertEqual([row["relative_path"] for row in selected], [relative])
                self.assertEqual(walk.call_args.kwargs["directory"], vendor / "Dialogue")
                self.assertFalse(walk.call_args.kwargs["recursive"])
                self.assertEqual(walk.call_count, 2)
                for _ in range(5):
                    rows = helper.scan_sound_project(self.audio, profile=profile, refresh=False)
                    self.assertEqual(len(rows), 162)
                self.assertEqual(walk.call_count, 4)
                duplicate = [a for a in rows if a["name"] == "voice"]
                self.assertEqual(len({row["source_uid"] for row in duplicate}), 2)
                chosen = helper.make_sound_track(self.audio, relative, channel_uuid=CHANNEL, shot_uuid=SHOTS[0]["shot_uuid"])
                chosen["gain_db"] = -4.0
                doc = {**self.snapshot, "channel_uuid": CHANNEL, "tracks": [chosen]}
                self.assertEqual(helper.normalize_sound_snapshot(doc)["tracks"][0]["path"], str(voice))
                chosen_scope = {"shot_uuid": SHOTS[0]["shot_uuid"], "channel_uuid": CHANNEL}
                self.assertEqual(helper.resolve_sound_tracks(doc, **chosen_scope)[0]["path"], str(voice))
                new = vendor / "another.wav"
                make_wave(new)
                self.assertEqual(len(helper.scan_sound_project(self.audio, profile=profile, refresh=False)), 162)
                refreshed = helper.scan_sound_project(self.audio, profile=profile, refresh=True)
                self.assertEqual(len(refreshed), 163)
                self.assertEqual(walk.call_count, 6)
            save = self.root / "shot.json"
            save.write_text(json.dumps(doc), encoding="utf-8")
            script = """import json,sys,threading
from pathlib import Path
from _hmb_sound import start_sound_catalog_warmup,resolve_sound_tracks
root=Path(sys.argv[1])
start_sound_catalog_warmup(threading.Event(),root).join(10)
doc=json.loads((root/'shot.json').read_text(encoding='utf-8'))
track=doc['tracks'][0]
rows=resolve_sound_tracks(doc,channel_uuid=track['channel_uuid'],shot_uuid=track['shot_uuid'])
assert rows[0]['instance_id']==track['instance_id'] and rows[0]['gain_db']==-4
assert Path(rows[0]['path'])==root/'showA'/'Ai_Ct_audio_Gang'/'Dialogue'/'voice.wav'
"""
            subprocess.run([sys.executable, "-B", "-c", script, str(self.root)], cwd=ROOT, check=True, timeout=30)
            removed = sites.save_site_settings(self.audio, [], "hq", profile["revision"], media="sound")
            self.assertEqual(helper.normalize_sound_snapshot(doc)["tracks"][0]["instance_id"], chosen["instance_id"])
            with self.assertRaisesRegex(helper.SoundError, "다시 연결"):
                helper.resolve_sound_tracks(doc, **chosen_scope)
            sites.save_site_settings(self.audio, [link], "hq", removed["revision"], media="sound")
            self.assertEqual(helper.resolve_sound_tracks(doc, **chosen_scope)[0]["media_signature"], chosen["media_signature"])

    def test_real_folder_names_empty_nested_add_and_remove(self):
        empty = self.audio / "새 폴더" / "비어 있음"
        empty.mkdir(parents=True)
        before = helper.scan_sound_project(self.audio)
        self.assertIn("새 폴더/비어 있음", before.folders)
        self.assertIn("새 폴더", before.folders)
        self.assertEqual(copy.deepcopy(before).folders, before.folders)
        make_wave(empty / "추가한 소리.wav")
        after = helper.scan_sound_project(self.audio, previous_assets=before)
        self.assertEqual(len(after), len(before) + 1)
        self.assertEqual(next(a for a in after if a["name"] == "추가한 소리")["relative_path"], "새 폴더/비어 있음/추가한 소리.wav")
        (empty / "추가한 소리.wav").unlink()
        empty.rmdir()
        refreshed = helper.scan_sound_project(self.audio, previous_assets=after)
        self.assertNotIn("새 폴더/비어 있음", refreshed.folders)
        self.assertIn("새 폴더", refreshed.folders)
        self.assertEqual(refreshed, before)
        saved = {**target.default_state(), "folders": ["빈 폴더", "../escape", "/outside", "C:/outside"]}
        self.assertEqual(target.HMBSoundLibrary._normalize_saved_state(saved)["folders"], ["빈 폴더"])

    def test_catalog_failure_never_returns_partial_inventory_and_unchanged_scan_reads_no_audio(self):
        assets = helper.scan_sound_project(self.audio)
        real_scan = os.scandir
        def denied(path):
            if Path(path) == self.audio / 'Dialogue':
                raise PermissionError('injected inaccessible subtree')
            return real_scan(path)
        with mock.patch.object(os, 'scandir', side_effect=denied), self.assertRaises(helper.SoundError) as error:
            helper.scan_sound_project(self.audio, previous_assets=assets)
        self.assertEqual(error.exception.code, 'SOUND_SCAN_INCOMPLETE')
        self.assertEqual(len(assets), 1)
        with mock.patch.object(Path, 'open', side_effect=AssertionError('catalog must not open media')):
            self.assertEqual(helper.scan_sound_project(self.audio, previous_assets=assets), assets)
        fresh = self.audio / 'new.wav'; fresh.write_bytes(self.path.read_bytes())
        added = helper.scan_sound_project(self.audio, previous_assets=assets)
        self.assertEqual(len(added), 2)
        fresh.unlink()
        self.assertEqual(helper.scan_sound_project(self.audio, previous_assets=added), assets)

    def test_folder_browse_keeps_all_sounds_current_without_rewalking_unchanged_roots(self):
        import _hmb_image_asset_sites as sites
        vendor = self.audio.with_name("vendor")
        make_wave(vendor / "Dialogue" / "vendor.wav")
        with mock.patch.dict(os.environ, GTN_CONFIG_WORKSPACE_DIRECTORY=str(self.root / "workspace")):
            profile = sites.save_site_settings(self.audio, [
                {"id": "new-vendor", "label": "vendor", "root": str(vendor)}], "hq", "0", media="sound")
            site = "site:" + profile["links"][0]["id"]
            def browse(name, *, refresh=False):
                return helper.browse_sound_folder(self.audio, name, profile=profile, refresh=refresh)
            with mock.patch.object(helper, "_scan_sound_inventory", wraps=helper._scan_sound_inventory) as scans:
                def walks():
                    return [call.args[0] for call in scans.call_args_list if call.kwargs.get("recursive", True)]
                original = browse("")
                self.assertEqual(len(original), 2)
                for folder in (None, "Dialogue", site, site + "/Dialogue"):
                    browse(folder, refresh=True)
                    self.assertEqual(browse(""), original)
                self.assertEqual(walks(), [self.audio, vendor])
                added = vendor / "Dialogue" / "new.wav"
                make_wave(added)
                selected = browse(site + "/Dialogue", refresh=True)
                self.assertIn(selected[0], browse(""))
                self.assertEqual(len(browse("")), 3)
                self.assertEqual(walks(), [self.audio, vendor, vendor])
                added.unlink()
                browse(site + "/Dialogue")
                self.assertEqual(browse(""), original)
                self.assertEqual(walks(), [self.audio, vendor, vendor, vendor])
                added = self.audio / "Dialogue" / "local.wav"
                make_wave(added)
                selected = browse("Dialogue", refresh=True)
                self.assertIn(selected[0], browse(""))
                self.assertEqual(len(browse("")), 3)
                self.assertEqual(walks()[-1], self.audio)
                new_folder = self.audio / "Dialogue" / "sub"
                new_folder.mkdir()
                browse("Dialogue")
                self.assertIn("Dialogue/sub", browse("").folders)
                self.assertEqual(len(walks()), 6)
                self.assertEqual(len(original), 2)
                stamp = self.path.stat().st_mtime_ns + 2_000_000_000
                os.utime(self.path, ns=(stamp, stamp))
                changed = browse("Dialogue", refresh=True)
                self.assertIn(next(row for row in changed if row["name"] == "voice"), browse(""))
                self.assertEqual(len(walks()), 7)

    def test_successful_folder_browse_rechecks_previous_full_error_without_claiming_recovery(self):
        def browse(folder, refresh=False):
            return helper.browse_sound_folder(self.audio, folder, profile={"links": []}, refresh=refresh)
        initial = browse("")
        real_scan = helper._scan_sound_inventory
        def fail_all(*args, **kwargs):
            if kwargs.get("recursive", True):
                raise helper.SoundError("SOUND_SCAN_INCOMPLETE", "unreadable sibling")
            return real_scan(*args, **kwargs)
        with mock.patch.object(helper, "_scan_sound_inventory", side_effect=fail_all) as scan:
            with self.assertRaises(helper.SoundError):
                browse("", True)
            with self.assertRaises(helper.SoundError):
                browse("")
            self.assertEqual(scan.call_count, 1)
            self.assertEqual(browse("Dialogue"), initial)
            with self.assertRaises(helper.SoundError):
                browse("")
            self.assertEqual(scan.call_count, 3)
        self.assertEqual(browse("Dialogue", True), initial)
        self.assertEqual(browse(""), initial)

    def test_folder_browse_clears_error_under_authored_drive_spelling(self):
        alias = self.root / "mapped" / "Ai_Ct_audio"
        def browse(folder):
            return helper.browse_sound_folder(alias, folder, profile={"links": []}, refresh=False)
        with mock.patch.object(helper, "_resolve_sound_project_path", return_value=self.audio):
            with mock.patch.object(helper, "_scan_sound_inventory", side_effect=OSError("offline")):
                with self.assertRaises(OSError):
                    browse("")
            self.assertEqual(browse("Dialogue"), browse(""))

    def test_concurrent_folder_observation_prevents_stale_recursive_publication(self):
        from concurrent.futures import ThreadPoolExecutor
        real_scan = helper._scan_sound_inventory
        def browse(folder, refresh=False):
            return helper.browse_sound_folder(self.audio, folder, profile={"links": []}, refresh=refresh)
        for scenario in ("same", "changed", "failed"):
            entered, release = threading.Event(), threading.Event()
            walks = []
            def delayed(*args, **kwargs):
                result = real_scan(*args, **kwargs)
                if kwargs.get("recursive", True):
                    walks.append(result)
                    if len(walks) == 1:
                        entered.set()
                        self.assertTrue(release.wait(5))
                        if scenario == "failed":
                            raise helper.SoundError("SOUND_SCAN_INCOMPLETE", "older scan")
                return result
            with self.subTest(scenario=scenario), mock.patch.object(
                    helper, "_scan_sound_inventory", side_effect=delayed), ThreadPoolExecutor(2) as pool:
                owner = pool.submit(browse, "", True)
                self.assertTrue(entered.wait(3))
                try:
                    if scenario != "same":
                        make_wave(self.path.with_name(scenario + ".wav"))
                    current = browse("Dialogue", True)
                    other = pool.submit(browse, "")
                finally:
                    release.set()
                self.assertEqual(owner.result(5), current)
                self.assertEqual(other.result(5), current)
                self.assertEqual(browse(""), current)
                self.assertEqual(len(walks), 1 if scenario == "same" else 2)

    def test_five_shots_reuse_probe_but_check_exact_current_bytes(self):
        info = {'duration_seconds':.25, 'sample_rate':48000, 'channels':1}
        with mock.patch.object(helper, 'probe_sound', return_value=info) as probe, \
             mock.patch.object(helper, 'media_signature', wraps=helper.media_signature) as read:
            tracks = [helper.make_sound_track(self.audio, 'Dialogue/voice.wav', channel_uuid=CHANNEL,
                      shot_uuid=f'33333333-3333-4333-8333-{n:012d}') for n in range(1,6)]
            self.assertEqual(probe.call_count, 1)
            self.assertEqual(read.call_count, 6)
            self.assertEqual(len({track['instance_id'] for track in tracks}), 5)
            self.assertEqual(len({track['shot_uuid'] for track in tracks}), 5)
            before = self.path.stat()
            changed = bytearray(self.path.read_bytes()); changed[-1] ^= 1
            self.path.write_bytes(changed)
            os.utime(self.path, ns=(before.st_atime_ns,before.st_mtime_ns))
            changed_track = helper.make_sound_track(self.audio,'Dialogue/voice.wav')
            self.assertEqual(probe.call_count, 2)
            self.assertNotEqual(changed_track['media_signature'], tracks[0]['media_signature'])
        self.assertEqual(tracks[0]['start_seconds'],0)
        self.assertEqual(tracks[0]['gain_db'],0)

    def test_simultaneous_catalog_and_probe_share_work_without_sharing_mutable_results(self):
        from concurrent.futures import ThreadPoolExecutor
        entered, release = threading.Event(), threading.Event()
        real_scan = helper._scan_sound_inventory
        def delayed(*args):
            entered.set(); self.assertTrue(release.wait(3)); return real_scan(*args)
        with mock.patch.object(helper, '_scan_sound_inventory', side_effect=delayed) as scan, ThreadPoolExecutor(2) as pool:
            first=pool.submit(helper.scan_sound_project,self.audio)
            self.assertTrue(entered.wait(2))
            second=pool.submit(helper.scan_sound_project,self.audio)
            # Prove the second reader has joined the in-flight Event before releasing.
            time_limit=__import__('time').monotonic()+2
            while __import__('time').monotonic()<time_limit:
                if len(helper._CATALOG_FLIGHTS) == 1 and second.running(): break
            __import__('time').sleep(.03)
            release.set()
            left,right=first.result(3),second.result(3)
            self.assertEqual(scan.call_count,1)
            left[0]['name']='changed'
            self.assertNotEqual(left,right)
        entered.clear();release.clear()
        def probe(path):
            entered.set();self.assertTrue(release.wait(3));return {'duration_seconds':.25,'sample_rate':48000,'channels':1}
        with mock.patch.object(helper,'probe_sound',side_effect=probe) as decode,ThreadPoolExecutor(2) as pool:
            first=pool.submit(helper.make_sound_track,self.audio,'Dialogue/voice.wav',channel_uuid=CHANNEL,shot_uuid=SHOTS[0]['shot_uuid'])
            self.assertTrue(entered.wait(2))
            second=pool.submit(helper.make_sound_track,self.audio,'Dialogue/voice.wav',channel_uuid=CHANNEL,shot_uuid=SHOTS[1]['shot_uuid'])
            __import__('time').sleep(.03);release.set()
            left,right=first.result(3),second.result(3)
            self.assertEqual(decode.call_count,1)
            self.assertNotEqual(left['instance_id'],right['instance_id'])

    def test_escape_absolute_alias_and_unsupported_source_are_rejected(self):
        for relative in ("../voice.wav", "/voice.wav", "C:/voice.wav", "Dialogue/../voice.wav", "./Dialogue/voice.wav", "Dialogue//voice.wav", "Dialogue/voice.json"):
            with self.subTest(relative=relative), self.assertRaises(helper.SoundError): helper._source_path(self.audio, relative)
        forged = copy.deepcopy(self.snapshot); forged["tracks"][0]["path"] = str(self.root / "outside.wav")
        with self.assertRaises(helper.SoundError): helper.normalize_sound_snapshot(forged)

    def test_ancestor_reparse_is_checked_before_resolve_hides_it(self):
        original = Path.lstat
        def fake_lstat(path, *args, **kwargs):
            if path == self.audio.parent:
                return types.SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0x400)
            return original(path, *args, **kwargs)
        with mock.patch.object(Path, "lstat", autospec=True, side_effect=fake_lstat), self.assertRaises(helper.SoundError):
            helper.resolve_sound_tracks(self.snapshot)

    def test_size_and_exact_bytes_are_verified_at_execution(self):
        with mock.patch.object(helper, "MAX_SOURCE_BYTES", 16), self.assertRaises(helper.SoundError): helper.media_signature(self.path)
        self.assertEqual(len(helper.resolve_sound_tracks(self.snapshot)), 1)
        self.path.write_bytes(self.path.read_bytes() + b"changed")
        with self.assertRaises(helper.SoundError) as failure: helper.resolve_sound_tracks(self.snapshot)
        self.assertEqual(failure.exception.code, "SOUND_SOURCE_CHANGED")

    def test_ffmpeg_header_fallback_when_ffprobe_lookup_raises(self):
        import _hmb_video_tools
        # A non-PCM WAV container remains on the external decoder path.
        with mock.patch.object(helper.wave, "open", side_effect=helper.wave.Error("unsupported format")), \
                mock.patch.object(_hmb_video_tools, "_find_ffprobe", side_effect=ValueError("probe not bundled")) as probe:
            self.assertAlmostEqual(helper.probe_sound(self.path)["duration_seconds"], .25, places=2)
            probe.assert_called_once()

    def test_pcm_wave_selection_uses_real_frames_and_rejects_a_truncated_payload(self):
        with mock.patch.object(helper.subprocess, "run", side_effect=AssertionError("unexpected decoder launch")):
            with helper.wave.open(str(self.path), "rb") as wav:
                expected = {"duration_seconds": wav.getnframes() / wav.getframerate(),
                            "channels": wav.getnchannels(), "sample_rate": wav.getframerate()}
            self.assertEqual(helper.probe_sound(self.path), expected)
            self.path.write_bytes(self.path.read_bytes()[:-8])
            with self.assertRaises(helper.SoundError) as failure:
                helper.probe_sound(self.path)
            self.assertEqual(failure.exception.code, "SOUND_DECODE_UNAVAILABLE")

    def test_only_and_numbered_shot_rows_never_cross_scopes(self):
        numbered = copy.deepcopy(self.track)
        numbered.update(instance_id=str(uuid4()), channel_uuid=CHANNEL, shot_uuid=SHOTS[0]["shot_uuid"])
        value = {**self.snapshot, "channel_uuid": CHANNEL, "tracks": [self.track, numbered]}
        self.assertEqual([t["instance_id"] for t in helper.resolve_sound_tracks(value)], [self.track["instance_id"]])
        self.assertEqual(helper.resolve_sound_tracks(value, channel_uuid=CHANNEL, shot_uuid=SHOTS[1]["shot_uuid"]), [])
        self.assertEqual(len(helper.resolve_sound_tracks(value, channel_uuid=CHANNEL, shot_uuid=SHOTS[0]["shot_uuid"], project_id="showA")), 1)
        for context in ({"channel_uuid": "foreign", "shot_uuid": SHOTS[0]["shot_uuid"]}, {"project_id": "other"}):
            with self.assertRaises(helper.SoundError): helper.resolve_sound_tracks(value, **context)

    def test_literal_zero_false_eof_and_public_directions_are_preserved(self):
        value = copy.deepcopy(self.snapshot)
        literal = '  supplied "words"\nNo invented speech.  '
        value["tracks"][0].update(transcript=literal, gain_db=0, start_seconds=0, out_seconds=None, lipsync=False, enabled=False)
        normalized = helper.normalize_sound_snapshot(value)["tracks"][0]
        self.assertEqual(normalized["transcript"], literal)
        self.assertEqual((normalized["gain_db"], normalized["start_seconds"], normalized["out_seconds"], normalized["lipsync"]), (0, 0, None, False))
        self.assertEqual(helper.public_sound_directions(value), [])
        value["tracks"][0]["enabled"] = True
        direction = helper.public_sound_directions(value)[0]
        self.assertEqual(direction["transcript"], literal)
        self.assertFalse({"path", "media_signature", "project_root"} & direction.keys())

    def test_preparing_and_failed_selection_block_before_any_file_hash(self):
        with mock.patch.object(helper,"media_signature",side_effect=AssertionError("preparation must stop before file reads")):
            pending={**self.snapshot,"preparing":True}
            self.assertTrue(helper.normalize_sound_snapshot(pending)["preparing"])
            with self.assertRaises(helper.SoundPreparingError) as failure:helper.resolve_sound_tracks(pending)
            self.assertIs(failure.exception.hmb_sound_preparing,True)
            with self.assertRaises(helper.SoundError) as failure:helper.resolve_sound_tracks({**self.snapshot,"preparation_error":"SOUND_PREPARATION_FAILED"})
            self.assertEqual(failure.exception.code,"SOUND_PREPARATION_FAILED")
            self.assertFalse(getattr(failure.exception,"hmb_sound_preparing",False))

    def test_six_sound_instances_are_preserved_five_limits_shots_only(self):
        value={**self.snapshot,"tracks":[{**copy.deepcopy(self.track),"instance_id":str(uuid4())} for _ in range(6)]}
        self.assertEqual(len(helper.normalize_sound_snapshot(value)["tracks"]),6)
        self.assertEqual(len(helper.resolve_sound_tracks(value)),6)

    def test_authoring_normalization_never_opens_or_resolves_originals(self):
        value={**self.snapshot,"tracks":[{**copy.deepcopy(self.track),"instance_id":str(uuid4())} for _ in range(64)]}
        with mock.patch.object(Path,"resolve",side_effect=AssertionError("authoring must not resolve SMB")), \
             mock.patch.object(Path,"lstat",side_effect=AssertionError("authoring must not stat SMB")), \
             mock.patch.object(helper,"media_signature",side_effect=AssertionError("authoring must not hash media")), \
             mock.patch.object(helper,"probe_sound",side_effect=AssertionError("authoring must not decode media")):
            normalized=helper.normalize_sound_snapshot(value)
        self.assertEqual(len(normalized["tracks"]),64)
        self.assertEqual(normalized["tracks"][0]["source_uid"],self.track["source_uid"])

    def test_public_tokens_match_provider_reference_order_and_only_namespace(self):
        rows=[]
        for purpose in ("mix","both","mix","reference"):
            rows.append({**copy.deepcopy(self.track),"instance_id":str(uuid4()),"purpose":purpose,"channel_uuid":CHANNEL,"shot_uuid":SHOTS[0]["shot_uuid"]})
        value={**self.snapshot,"channel_uuid":CHANNEL,"tracks":rows}
        self.assertEqual([r["audio"] for r in helper.public_sound_directions(value,channel_uuid=CHANNEL,shot_uuid=SHOTS[0]["shot_uuid"])],["@mix1","@audio1","@mix2","@audio2"])
        for row in rows:row.update(channel_uuid="",shot_uuid="")
        self.assertEqual([r["audio"] for r in helper.public_sound_directions({**self.snapshot,"tracks":rows})],["@mix1","@sound1","@mix2","@sound2"])


@unittest.skipUnless(NATIVE, "Installed retained SDK required for authoring lifecycle")
class SoundNodeRegression(SoundLibraryRegression):
    # Keep helper checks separate in discovery; this fixture tests retained state.
    def setUp(self):
        super().setUp()
        self.addCleanup(logging.shutdown)
        environment = {key: str(self.root / key) for key in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME")}
        patch = mock.patch.dict(os.environ, environment); patch.start(); self.addCleanup(patch.stop)
        if NATIVE:
            scope = engine_scope(); self.engine = scope.__enter__(); self.addCleanup(scope.__exit__, None, None, None)
            self.engine.event_manager.initialize_queue()
            ensured = self.engine.handle_request(EnsureWorkflowAndFlowRequest(flow_name="SoundFixture"))
            self.assertTrue(ensured.succeeded(), str(ensured.result_details))
            if getattr(ensured, "open_workflow", None) is not None:
                workflow = self.engine.open_workflows.get(ensured.workflow_id)
                self.enterContext(self.engine.bind_workflow(workflow))
            self.flow = self.engine.flow_manager.get_flow_by_name(ensured.flow_name)
        ControlledThread.pending = []
        self.notify_consumers = target.HMBSoundLibrary._notify_consumers
        for patch in (mock.patch.object(routing, "schedule_post_registration_reconcile"),
                      mock.patch.object(target.HMBSoundLibrary, "_notify_consumers"),
                      mock.patch.object(target, "threading", types.SimpleNamespace(RLock=threading.RLock,Thread=ControlledThread))):
            patch.start(); self.addCleanup(patch.stop)
        if NATIVE:
            from griptape_nodes.node_library.library_registry import LibraryRegistry, LibrarySchema
            from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
            schema=LibrarySchema.model_validate_json((ROOT/"griptape-nodes-library.json").read_text("utf-8-sig"))
            library=LibraryRegistry.generate_new_library(schema)
            definition=next((d for d in schema.nodes if d.class_name=="HMBSoundLibrary"),next(d for d in schema.nodes if d.class_name=="HMBImageAssetLibrary"))
            library.register_lazy_node_type("HMBSoundLibrary",definition.metadata,lambda:target.HMBSoundLibrary)
            self.addCleanup(LibraryRegistry.unregister_library,schema.name,event_manager=self.engine.event_manager)
            created=self.engine.handle_request(CreateNodeRequest(node_type="HMBSoundLibrary",node_name="Sound Fixture",specific_library_name=schema.name,initial_setup=True))
            self.assertTrue(created.succeeded(),str(created.result_details))
            self.node=self.engine.node_manager.get_node_by_name(created.node_name)
        else:
            self.node = target.HMBSoundLibrary(name="Sound Fixture")
        self.node.publish_update_to_parameter = mock.Mock()
        state = target.default_state()
        state.update(**{k:self.snapshot[k] for k in ("project_id", "project_root", "project_uid", "channel_uuid", "revision", "tracks")})
        state["projects"] = [{"project_id":"showA","project_root":str(self.audio)}]
        assets = helper.scan_sound_project(self.audio)
        self.node.set_parameter_value(target.UI, state, initial_setup=True)
        self.node._state_sound.update(assets=list(assets), folders=list(assets.folders), catalog_folder="")

    def command(self, action, **changes): self.node._command({"id":str(uuid4()),"action":action,**changes})
    def drain(self):
        while ControlledThread.pending: ControlledThread.pending[0].run()

    def concat_selection(self):
        state = self.node._state_sound
        make_wave(self.audio / "SFX" / "second.wav")
        second = helper.make_sound_track(self.audio, "SFX/second.wav")
        quiet = dict(second, instance_id=str(uuid4()), enabled=False)
        state["tracks"].extend((quiet, second))
        return dict(shot_uuid="", instance_ids=[self.track["instance_id"], second["instance_id"]],
                    context=dict(project_uid=state["project_uid"], channel_uuid="", shot_uuid="", revision=state["revision"]))

    def test_concat_uses_group_name_and_rejects_reordered_or_foreign_selection(self):
        names = ["e206s187c001__dialogue", "e206s188c001", "e206s189c001__"]
        tracks = [{"relative_path": f"Voice/{name}.wav"} for name in names]
        self.assertEqual(target._concat_output_stem("Shot 1", tracks), "e206_s187c001-s188c001-s189c001__")
        self.assertEqual(target._concat_output_stem("e201_s004c002-s005c001__", tracks), "e201_s004c002-s005c001__")
        request = self.concat_selection()
        for changes in (dict(instance_ids=request["instance_ids"][::-1]), dict(shot_uuid=SHOTS[0]["shot_uuid"]),
                        dict(instance_ids=request["instance_ids"][:1]), dict(context=None)):
            with self.assertRaises(helper.SoundError):
                self.command("concat", **{**request, **changes})
        self.assertFalse(ControlledThread.pending)

    def test_concat_only_keeps_muted_and_rejects_changed_prompt_or_locked_shot(self):
        request = self.concat_selection()
        state = self.node._state_sound
        before = copy.deepcopy(state["tracks"])
        destination = self.path.with_name("voice+second.wav")
        with mock.patch.object(self.node, "_concat_prompt_controls", side_effect=[{}, {42: None}]):
            self.command("concat", **request)
            self.assertTrue(self.node._snapshot()["preparing"])
            self.drain()
        self.assertEqual(state["error_code"], "SOUND_CONTEXT_CHANGED")
        self.assertEqual(before, state["tracks"])
        self.assertFalse(self.node._snapshot().get("preparation_error"))
        self.assertFalse(destination.exists())
        self.assertFalse(list(self.path.parent.glob("*.tmp")))
        request["context"]["revision"] = state["revision"]
        with mock.patch.object(routing, "assert_shot_editable", side_effect=[None, ValueError("locked")]):
            self.command("concat", **request)
            self.drain()
        self.assertEqual(before, state["tracks"])
        self.assertFalse(destination.exists())
        request["context"]["revision"] = state["revision"]
        self.command("concat", **request)
        self.drain()
        self.assertEqual(state["error_code"], "", state["status"])
        self.assertEqual(len(state["tracks"]), 2)
        self.assertEqual(state["tracks"][1], before[1])
        self.assertEqual(Path(state["tracks"][0]["path"]), destination)
        self.assertEqual(len(helper.resolve_sound_tracks(self.node._snapshot())), 1)

    def test_concat_uses_live_cgt_representative_over_unrelated_source_filenames(self):
        request = self.concat_selection()
        state = self.node._state_sound
        shot = SHOTS[0]["shot_uuid"]
        state.update(channel_uuid=CHANNEL, shot_catalog=CATALOG, shot=dict(SHOTS[0], channel_uuid=CHANNEL))
        for item in state["tracks"]:
            item.update(channel_uuid=CHANNEL, shot_uuid=shot)
        request["context"].update(channel_uuid=CHANNEL, shot_uuid=shot)
        request["shot_uuid"] = shot
        members = [{"member_id": str(i), "gp_shot_uuid": row["shot_uuid"], "parent_id": "0" if i else None,
                    **routing.hierarchy_parse_name(code)}
                   for i, (row, code) in enumerate(zip(SHOTS, ["e206s189c001__", "e206s187c001__"]))]
        with mock.patch.object(routing, "capture_shot_hierarchy", return_value={"members": members}):
            self.command("concat", **request)
            self.drain()
        self.assertEqual(state["error_code"], "", state["status"])
        self.assertEqual(Path(state["tracks"][0]["path"]), self.path.with_name("e206_s189c001-s187c001__.wav"))

    def test_concat_cancel_and_existing_wav_leave_originals_usable(self):
        request = self.concat_selection()
        before = copy.deepcopy(self.node._state_sound["tracks"])
        self.command("concat", **request)
        self.command("cancel")
        self.drain()
        self.assertEqual(self.node._state_sound["tracks"], before)
        destination = self.path.with_name("voice+second.wav")
        self.assertFalse(destination.exists())
        destination.write_bytes(b"previous output")
        request["context"]["revision"] = self.node._state_sound["revision"]
        self.command("concat", **request)
        self.drain()
        self.assertEqual(self.node._state_sound["error_code"], "SOUND_CONCAT_EXISTS")
        self.assertEqual(destination.read_bytes(), b"previous output")
        self.assertEqual(len(helper.resolve_sound_tracks(self.node._snapshot())), 2)

    def test_image_publication_clock_updates_catalog_without_changing_audio_outputs(self):
        self.node._hmb_reconcile_shot_routing(CATALOG)
        snapshot = self.node._snapshot()
        updated = copy.deepcopy(CATALOG)
        updated["generation"] += 1
        updated["shots"][0]["revision"] += 1
        def sign(catalog):
            document = {key: catalog[key] for key in ("channel_uuid", "generation", "shots")}
            catalog["metadata_sha256"] = hashlib.sha256(json.dumps(document, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

        sign(updated)
        self.node._hmb_reconcile_shot_routing(updated)
        self.assertEqual(self.node._state_sound["shot_catalog"]["generation"], updated["generation"])
        self.assertEqual(self.node._snapshot(), snapshot)
        updated["generation"] += 1
        updated["shots"][0]["name"] = "Renamed"
        sign(updated)
        self.node._hmb_reconcile_shot_routing(updated)
        self.assertGreater(self.node._snapshot()["revision"], snapshot["revision"])

    def test_sound_completion_rejects_edits_and_unrelated_invalidation(self):
        from griptape_nodes.retained_mode.managers import event_manager
        states = type(self.node.state)
        request_id = str(uuid4())
        image = types.SimpleNamespace(_hmb_sound_unchanged_image_request_id=request_id)
        traversal = {states.RESOLVING, states.RESOLVED}
        with mock.patch.object(self.node, "_wired_image_catalog", return_value=image), \
                mock.patch.object(event_manager, "current_request_type", return_value=SetParameterValueRequest), \
                mock.patch.object(event_manager, "current_request_id", return_value=request_id):
            self.node.process()
            self.node.state = states.RESOLVED
            self.node.make_node_unresolved(traversal)
            self.assertEqual(self.node.state, states.RESOLVED)
            self.command("edit", instance_id=self.track["instance_id"], changes={"transcript": "new audio direction"})
            self.assertIsNone(self.node._completed_image_source())
            self.node.make_node_unresolved(traversal)
            self.assertEqual(self.node.state, states.UNRESOLVED)
            self.node.process()
            self.node.state = states.RESOLVED
            image._hmb_sound_unchanged_image_request_id = str(uuid4())
            self.node.make_node_unresolved(traversal)
            self.assertEqual(self.node.state, states.UNRESOLVED)
            self.assertIsNone(self.node._resolved_sound_inputs)

    def test_folder_refresh_keeps_tracks_shot_and_saved_directory_names(self):
        preserved = copy.deepcopy({k: self.node._state_sound[k] for k in ('tracks','shot','shot_catalog','channel_uuid')})
        (self.audio/'자유 폴더'/'빈 폴더').mkdir(parents=True)
        self.command('refresh'); self.drain()
        self.assertIn('자유 폴더/빈 폴더', self.node._state_sound['folders'])
        self.assertEqual({k: self.node._state_sound[k] for k in preserved}, preserved)
        restored = target.HMBSoundLibrary._normalize_saved_state(json.loads(json.dumps(self.node._state_sound)))
        self.assertEqual(restored['folders'], self.node._state_sound['folders'])
        self.assertEqual(restored['tracks'], preserved['tracks'])

    def test_confirm_folder_while_sound_busy_without_reading_catalog(self):
        import _hmb_image_asset_sites as sites
        folder = self.audio.with_name("Ai_Ct_audio_Gang")
        folder.mkdir()
        uid = self.node._state_sound["project_uid"]
        tracks = copy.deepcopy(self.node._state_sound["tracks"])
        self.node._state_sound["busy"] = True
        def request(key):
            self.command("site_settings", site_settings_request={
                "request_id":key, "project_uid":uid, "action":"browse_add"})
        with (mock.patch.object(sites, "_workspace", return_value=self.root / "workspace"),
              mock.patch.object(sites, "threading", types.SimpleNamespace(Thread=ControlledThread)),
              mock.patch.object(sites, "choose_site_folder", side_effect=[str(folder), ""]) as choose,
              mock.patch.object(target, "browse_sound_folder", side_effect=AssertionError("No catalog scan"))):
            request("browse")
            request("browse")
            self.drain()
            ui = self.node._sound_ui_state()[0]
            saved = ui["site_settings_result"]
            self.assertTrue(saved["ok"], saved)
            self.assertEqual(saved["links"][0]["id"], saved["added_site_id"])
            self.assertEqual(ui["site_profiles"][uid]["revision"], saved["revision"])
            request("cancel-browse")
            self.drain()
            receipt = self.node._sound_ui_state()[0]["site_settings_result"]
            self.assertTrue(receipt["cancelled"])
            self.assertEqual(receipt["revision"], saved["revision"])
            self.assertEqual(choose.call_count, 2)
            self.assertEqual(self.node._state_sound["tracks"], tracks)
            self.assertTrue(self.node._state_sound["busy"])

    def test_done_exposes_the_added_folder_without_scanning_audio(self):
        import _hmb_image_asset_sites as sites
        vendor = self.audio.with_name("Ai_Ct_audio_Gang")
        make_wave(vendor / "Dialogue" / "vendor.wav")
        uid = self.node._state_sound["project_uid"]
        tracks = copy.deepcopy(self.node._state_sound["tracks"])
        with (mock.patch.object(sites, "_workspace", return_value=self.root / "workspace"),
              mock.patch.object(sites, "threading", types.SimpleNamespace(Thread=ControlledThread, Lock=threading.Lock)),
              mock.patch.object(sites, "choose_site_folder", return_value=str(vendor)),
              mock.patch.object(helper, "_scan_sound_inventory", wraps=helper._scan_sound_inventory) as scans):
            def issue(action, key, **fields):
                self.command("site_settings", site_settings_request=dict(
                    action=action, request_id=key, project_uid=uid, **fields))
                self.drain()
                receipt = self.node._sound_ui_state()[0]["site_settings_result"]
                self.assertTrue(receipt["ok"], receipt)
                return receipt
            saved = issue("browse_add","browse")
            for key in ("done","done-again"):
                done = issue("confirm", key, selected_site_id=saved["added_site_id"], expected_revision=saved["revision"])
                self.assertEqual(done["revision"], saved["revision"])
                self.assertFalse(any(a["relative_path"].endswith("/Dialogue/vendor.wav") for a in self.node._state_sound["assets"]))
                self.assertEqual(self.node._state_sound["tracks"], tracks)
            scans.assert_not_called()
            site = "site:" + saved["added_site_id"]
            self.command("browse", folder=site); self.drain()
            self.assertEqual(self.node._state_sound["assets"], [])
            self.command("browse", folder=site + "/Dialogue"); self.drain()
            self.assertEqual([a["relative_path"] for a in self.node._state_sound["assets"]],
                             [site + "/Dialogue/vendor.wav"])
            self.assertEqual(scans.call_count, 2)
            self.assertEqual(scans.call_args.kwargs["directory"], vendor / "Dialogue")

    def test_committed_folder_receipt_survives_cancel_during_settings_write(self):
        import _hmb_image_asset_sites as sites
        vendor = self.audio.with_name("Ai_Ct_audio_Gang")
        make_wave(vendor / "Dialogue" / "new.wav")
        uid = self.node._state_sound["project_uid"]
        tracks = copy.deepcopy(self.node._state_sound["tracks"])
        def send(action, **fields):
            envelope = {"__hmb_sound_command": {"id": str(uuid4()), "action": action, **fields}}
            if NATIVE:
                response = self.engine.handle_request(SetParameterValueRequest(
                    node_name=self.node.name, parameter_name=target.UI, value=envelope))
                self.assertTrue(response.succeeded(), str(response.result_details))
            else:
                self.node.after_value_set(types.SimpleNamespace(name=target.UI), envelope)
        saved_settings = target.save_site_settings
        def cancel_during_write(*args, **kwargs):
            self.assertTrue(self.node._state_sound["busy"])
            result = saved_settings(*args, **kwargs)
            self.assertEqual(len(sites.get_site_settings(self.audio, "sound", fresh=True)["links"]), 1)
            send("cancel")
            return result
        with mock.patch.object(sites, "_workspace", return_value=self.root / "workspace"):
            send("site_settings", site_settings_request={"action":"get", "request_id":"first-open","project_uid":uid})
            profile = self.node.get_parameter_value(target.UI)["site_settings_result"]
            self.assertTrue(profile["ok"])
            with mock.patch.object(target, "save_site_settings", side_effect=cancel_during_write):
                send("site_settings", site_settings_request={"action":"save","request_id":"link-while-open",
                     "project_uid":uid, "expected_revision":profile["revision"],"write_site_id":"hq",
                     "links":[{"id":"new","label":"광주","root":str(vendor)}]})
                self.drain()
            ui = self.node.get_parameter_value(target.UI)
            receipt = ui["site_settings_result"]
            self.assertEqual(receipt["request_id"], "link-while-open")
            self.assertTrue(receipt["ok"])
            self.assertEqual(ui["site_settings"]["revision"], receipt["revision"])
            self.assertEqual(self.node._state_sound["tracks"], tracks)
            self.assertFalse(self.node._state_sound["busy"])
            self.assertIn("취소", self.node._state_sound["status"])

    def test_folder_dialog_and_native_sound_add_preserve_current_shot(self):
        import _hmb_image_asset_sites as sites
        vendor = self.audio.with_name("Ai_Ct_audio_Gang")
        make_wave(vendor / "Dialogue" / "voice.wav")
        self.assertIsNotNone(self.node.get_parameter_by_name("HMB_SITE_FOLDER_DRAFT"))
        uid = self.node._state_sound["project_uid"]
        first = copy.deepcopy(self.node._state_sound["tracks"])
        def folders(action, **kwargs):
            self.command("site_settings", site_settings_request={
                "request_id": str(uuid4()), "project_uid": uid, "action": action, **kwargs})
            self.drain()
            result = self.node._sound_ui_state()[0]["site_settings_result"]
            self.assertTrue(result["ok"], result)
            return result
        with mock.patch.object(sites, "_workspace", return_value=self.root / "workspace"):
            original = folders("get")
            linked = {"id": "new-test", "label": "광주", "root": str(vendor)}
            profile = folders("save", links=[linked], write_site_id="hq", expected_revision=original["revision"])
            site = "site:" + profile["links"][0]["id"]
            self.command("browse", folder=site); self.drain()
            self.command("browse", folder=site + "/Dialogue"); self.drain()
            src = next(row for row in self.node._state_sound["assets"] if row["relative_path"].startswith("site:"))
            self.command("add", relative_path=src["relative_path"], source_uid=src["source_uid"])
            self.drain()
            self.assertEqual(self.node._state_sound["tracks"][:len(first)], first)
            chosen = self.node._state_sound["tracks"][-1]
            self.assertEqual(chosen["source_uid"], src["source_uid"])
            self.assertEqual(Path(chosen["path"]), vendor / "Dialogue" / "voice.wav")
            snapshot = self.node._snapshot()
            self.command("refresh")
            self.drain()
            self.assertEqual(self.node._snapshot()["tracks"], snapshot["tracks"])
            self.assertEqual(helper.resolve_sound_tracks(snapshot)[-1]["path"], chosen["path"])
            current = folders("save", links=[], write_site_id="hq", expected_revision=profile["revision"])
            self.assertFalse((vendor / ".json").exists())
            self.assertEqual(self.node._snapshot()["tracks"][-1]["instance_id"], chosen["instance_id"])
            folders("save", links=[linked], write_site_id="hq", expected_revision=current["revision"])
            self.assertEqual(self.node._snapshot()["tracks"], snapshot["tracks"])

    def test_failed_refresh_keeps_catalog_tracks_order_and_binding(self):
        shots=[dict(SHOTS[0],shot_uuid=f'33333333-3333-4333-8333-{n:012d}',number=n,name=f'Shot {n}') for n in range(1,6)]
        catalog=copy.deepcopy(CATALOG)
        catalog['shots']=shots
        document={key:catalog[key] for key in ('channel_uuid','generation','shots')}
        catalog['metadata_sha256']=hashlib.sha256(json.dumps(document,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        tracks=[]
        for n in (3,1,5,2,4):
            row=copy.deepcopy(self.track)
            row.update(instance_id=str(uuid4()),channel_uuid=CHANNEL,shot_uuid=shots[n-1]['shot_uuid'],enabled=n!=2)
            tracks.append(row)
        self.node._state_sound.update(tracks=tracks,channel_uuid=CHANNEL,shot_catalog=catalog,
                                      shot={'channel_uuid':CHANNEL,**shots[2]})
        before=copy.deepcopy(self.node._state_sound)
        self.command('refresh');self.drain()
        for key in ('assets','tracks','shot','shot_catalog','channel_uuid','project_uid'):
            self.assertEqual(self.node._state_sound[key],before[key],key)
        with mock.patch.object(target,'browse_sound_folder',side_effect=helper.SoundError('SOUND_SCAN_INCOMPLETE','injected')):
            self.command('refresh');self.drain()
        for key in ('assets','tracks','shot','shot_catalog','channel_uuid','project_uid'):
            self.assertEqual(self.node._state_sound[key],before[key],key)
        self.assertFalse(self.node._state_sound['busy'])
        self.assertEqual(self.node._state_sound['error_code'],'SOUND_SCAN_INCOMPLETE')

    def test_actual_running_host_loop_receives_worker_completion(self):
        async def exercise():
            seen={};host_thread=threading.get_ident()
            def operation():
                seen['work']=threading.get_ident()
                return lambda:seen.update(commit=threading.get_ident())
            with mock.patch.object(target,'threading',threading),mock.patch.object(self.node,'_publish') as publish:
                self.node._start_job(operation,'fixture')
                deadline=asyncio.get_running_loop().time()+3
                while self.node._worker is not None and asyncio.get_running_loop().time()<deadline:
                    await asyncio.sleep(.01)
                self.assertIsNone(self.node._worker)
                self.assertNotEqual(seen['work'],host_thread)
                self.assertEqual(seen['commit'],host_thread)
                self.assertFalse(self.node._state_sound['busy'])
                self.assertEqual(publish.call_count,2)
        asyncio.run(exercise())

    def test_native_initial_setup_restores_without_hook_or_command_replay(self):
        state = copy.deepcopy(self.node._state_sound);state["__hmb_sound_command"]={"id":"saved","action":"remove","instance_id":self.track["instance_id"]}
        with mock.patch.object(self.node,"after_value_set",wraps=self.node.after_value_set) as hook, mock.patch.object(self.node,"_command") as command:
            with mock.patch.object(routing,"schedule_post_hydration_reconcile") as schedule:
                self.node.set_parameter_value(target.UI,state,initial_setup=True)
                schedule.assert_called_once_with(self.node)
            hook.assert_not_called();command.assert_not_called()
        self.assertEqual(self.node._state_sound["tracks"], helper.normalize_sound_snapshot(self.snapshot)["tracks"])
        self.assertNotIn("__hmb_sound_command",self.node.get_parameter_value(target.UI))
        self.node.publish_update_to_parameter.assert_not_called()

    def test_malformed_save_and_live_browser_state_cannot_replace_sources(self):
        before=copy.deepcopy(self.node._state_sound)
        forged=copy.deepcopy(before);forged["tracks"][0]["path"]=str(self.root/"outside.wav")
        with mock.patch.object(routing,"schedule_post_hydration_reconcile") as schedule:
            self.node.set_parameter_value(target.UI,forged,initial_setup=True)
            schedule.assert_not_called()
        self.assertEqual(self.node._state_sound,before)
        self.node.after_value_set(types.SimpleNamespace(name=target.UI),forged)
        self.assertEqual(self.node._state_sound,before)
        self.assertEqual(self.node.get_parameter_value(target.UI)["tracks"][0]["path"],before["tracks"][0]["path"])

    def test_invalid_edit_is_atomic_and_duplicate_is_explicit(self):
        before=copy.deepcopy(self.node._state_sound["tracks"])
        with self.assertRaises(helper.SoundError):self.command("edit",instance_id=self.track["instance_id"],changes={"gain_db":999})
        self.assertEqual(self.node._state_sound["tracks"],before)
        self.command("add",relative_path="Dialogue/voice.wav")
        self.assertEqual(ControlledThread.pending,[])
        self.command("duplicate",instance_id=self.track["instance_id"])
        self.assertEqual(len(self.node._state_sound["tracks"]),2)
        self.assertNotEqual(*[t["instance_id"] for t in self.node._state_sound["tracks"]])

    def test_add_limit_and_stale_context_preserve_all_existing_tracks(self):
        self.node._state_sound["tracks"]=[{**copy.deepcopy(self.track),"instance_id":str(uuid4())} for _ in range(64)]
        before=copy.deepcopy(self.node._state_sound["tracks"])
        with self.assertRaises(helper.SoundError):self.command("add",relative_path="Dialogue/voice.wav")
        with self.assertRaises(helper.SoundError):self.command("duplicate",instance_id=before[0]["instance_id"])
        with self.assertRaises(helper.SoundError):self.command("remove",instance_id=before[0]["instance_id"],context={"revision":0})
        self.assertEqual(self.node._state_sound["tracks"],before)

    def test_project_switch_with_tracks_is_rejected_before_scan(self):
        other=self.root/"showB"/"Ai_Ct_audio";other.mkdir(parents=True)
        self.node._state_sound["projects"].append({"project_id":"showB","project_root":str(other)})
        with mock.patch.object(target,"browse_sound_folder") as scan, self.assertRaises(helper.SoundError):self.command("project",project_id="showB")
        scan.assert_not_called();self.assertEqual(self.node._state_sound["project_id"],"showA")

    def test_cancel_and_valid_restore_retire_late_worker_commits(self):
        self.command("refresh")
        with self.assertRaises(helper.SoundError):self.command("remove",instance_id=self.track["instance_id"])
        self.command("cancel");self.drain()
        self.assertFalse(self.node._state_sound["busy"])
        self.assertEqual(len(self.node._state_sound["tracks"]),1)
        self.command("refresh")
        saved=copy.deepcopy(self.node._state_sound);saved["tracks"][0]["transcript"]="restored authored words"
        self.node.set_parameter_value(target.UI,saved,initial_setup=True)
        self.drain()
        self.assertEqual(self.node._state_sound["tracks"][0]["transcript"],"restored authored words")
        self.assertFalse(self.node._state_sound["busy"])

    def test_rapid_project_changes_coalesce_and_retire_older_scan(self):
        other=self.root/"showB"/"Ai_Ct_audio";other.mkdir(parents=True)
        self.node._state_sound["tracks"]=[]
        self.node._state_sound["projects"].append({"project_id":"showB","project_root":str(other)})
        self.command("project",project_id="showB")
        self.command("project",project_id="showA")
        self.assertEqual(len(ControlledThread.pending),1,"Only one read worker may be active; the newest project is queued.")
        self.drain()
        self.assertEqual(self.node._state_sound["project_id"],"showA")
        self.assertEqual(len(self.node._state_sound["assets"]),0)
        self.assertFalse(self.node._state_sound["busy"])

    def test_add_commit_limit_is_atomic_even_if_another_author_changes_state(self):
        second=self.audio/"SFX"/"second.wav";make_wave(second)
        self.node._state_sound["assets"]=helper.scan_sound_project(self.audio)
        self.command("add",relative_path="SFX/second.wav")
        self.node._state_sound["tracks"]=[{**copy.deepcopy(self.track),"instance_id":str(uuid4())} for _ in range(64)]
        before=copy.deepcopy(self.node._state_sound["tracks"])
        self.drain()
        self.assertEqual(self.node._state_sound["tracks"],before)
        self.assertEqual(self.node._state_sound["error_code"],"SOUND_TRACK_LIMIT")

    def test_pending_add_is_typed_and_scoped_while_refresh_is_optional(self):
        self.node._hmb_reconcile_shot_routing(CATALOG)
        second=self.audio/"SFX"/"second.wav";make_wave(second)
        self.node._state_sound["assets"]=helper.scan_sound_project(self.audio)
        self.command("refresh")
        self.assertNotIn("preparing",self.node._snapshot())
        self.drain()
        self.command("add",relative_path="SFX/second.wav")
        pending=self.node._hmb_sound_snapshot_for(channel_uuid="",shot_uuid="")
        with self.assertRaises(helper.SoundPreparingError):helper.resolve_sound_tracks(pending)
        other=self.node._hmb_sound_snapshot_for(channel_uuid=CHANNEL,shot_uuid=SHOTS[1]["shot_uuid"])
        self.assertNotIn("preparing",other)
        self.assertEqual(helper.resolve_sound_tracks(other,channel_uuid=CHANNEL,shot_uuid=SHOTS[1]["shot_uuid"]),[])
        self.drain()
        self.assertNotIn("preparing",self.node._snapshot())
        self.assertEqual(len(self.node._state_sound["tracks"]),2)

    def test_failed_pending_add_cannot_silently_revert_to_old_audio(self):
        second=self.audio/"SFX"/"failed.wav";make_wave(second)
        self.node._state_sound["assets"]=helper.scan_sound_project(self.audio)
        before=copy.deepcopy(self.node._state_sound["tracks"])
        with mock.patch.object(target,"make_sound_track",side_effect=helper.SoundError("SOUND_SOURCE_UNAVAILABLE","Synthetic failure")):
            self.command("add",relative_path="SFX/failed.wav");self.drain()
        self.assertEqual(self.node._state_sound["tracks"],before)
        with self.assertRaises(helper.SoundError) as failure:helper.resolve_sound_tracks(self.node._snapshot())
        self.assertEqual(failure.exception.code,"SOUND_PREPARATION_FAILED")
        self.command("cancel")
        self.assertNotIn("preparation_error",self.node._snapshot())

    @unittest.skipUnless(NATIVE,"Installed retained SDK required")
    def test_native_event_hydration_and_serialization_keep_sound_data(self):
        state=copy.deepcopy(self.node._state_sound);state["tracks"][0]["transcript"]="actual SDK saved text"
        result=self.engine.handle_request(SetParameterValueRequest(node_name=self.node.name,parameter_name=target.UI,value=state,initial_setup=True,broadcast_result=False))
        self.assertTrue(result.succeeded(),str(result.result_details))
        self.assertEqual(self.node._state_sound["tracks"][0]["transcript"],"actual SDK saved text")
        serialized=self.engine.handle_request(SerializeFlowToCommandsRequest(flow_name=self.flow.name))
        self.assertTrue(serialized.succeeded(),str(serialized.result_details))
        self.assertIn("actual SDK saved text",str(serialized.serialized_flow_commands))
        self.assertIn("str",self.node.get_parameter_by_name(target.CATALOG_IN).input_types)

    def test_native_initial_geometry_preserves_saved_custom_size(self):
        from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
        self.assertEqual(self.node.metadata["size"],{"width":1600,"height":710})
        widget_options = self.node.get_parameter_by_name(target.UI).ui_options
        self.assertEqual((widget_options["width"], widget_options["height"]), (1560, 620))
        for width, height in ((1035, 845), (1470, 710)):
            with self.subTest(saved_width=width):
                custom={"width":width,"height":height}
                result=self.engine.handle_request(CreateNodeRequest(node_type="HMBSoundLibrary",node_name=f"Saved sound {width}",
                    specific_library_name="HMB_GP_Production",initial_setup=True,metadata={"size":custom}))
                self.assertTrue(result.succeeded(),str(result.result_details))
                node=self.engine.node_manager.get_node_by_name(result.node_name)
                self.assertEqual(node.metadata["size"],{"width":width,"height":height})
                node.set_parameter_value(target.UI,copy.deepcopy(self.node._state_sound),initial_setup=True)
                self.assertEqual(node.metadata["size"],{"width":width,"height":height})

    def test_native_saved_sixtyfour_offline_sources_never_probe_on_hydration(self):
        root=Path(r"\\offline.invalid\share\showA\Ai_Ct_audio")
        uid=helper.project_uid(root)
        state=target.default_state()
        state.update(project_id="showA",project_root=str(root),project_uid=uid,revision=10)
        for index in range(64):
            relative=f"voice-{index}.wav"
            state["tracks"].append({**copy.deepcopy(self.track),"instance_id":str(uuid4()),"relative_path":relative,
                "source_uid":helper.source_uid(root,relative),"path":str(root/relative)})
        with mock.patch.object(Path,"resolve",side_effect=AssertionError("native hydrate must not resolve offline media")), \
             mock.patch.object(Path,"lstat",side_effect=AssertionError("native hydrate must not stat offline media")), \
             mock.patch.object(helper,"media_signature",side_effect=AssertionError("native hydrate must not hash offline media")), \
             mock.patch.object(helper,"probe_sound",side_effect=AssertionError("native hydrate must not decode offline media")):
            self.node.set_parameter_value(target.UI,state,initial_setup=True)
        self.assertEqual(len(self.node._state_sound["tracks"]),64)
        self.assertEqual(self.node._state_sound["project_uid"],uid)

    def test_native_module_loading_alias_is_accepted_through_real_sound_lut_wire(self):
        from griptape_nodes.retained_mode.managers.library.module_loading import LibraryModuleLoading
        from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest
        import HMBColorLUTLibrary as color
        loader=LibraryModuleLoading(self.engine)
        dynamic=loader.load_module_from_file(ROOT/"HMBSoundLibrary.py","HMB_GP_Production")
        self.assertIsNot(dynamic.HMBSoundLibrary,target.HMBSoundLibrary,"The actual loader must produce the distinct runtime alias class.")
        alias=dynamic.HMBSoundLibrary(name="Dynamic Sound Publisher")
        alias.set_parameter_value(target.UI,copy.deepcopy(self.node._state_sound),initial_setup=True)
        alias._publish(notify=False)
        with mock.patch.object(color,"_profiles_path",return_value=self.root/"profiles.json"):
            lut=color.HMBColorLUTLibrary(name="Dynamic Sound LUT")
        for node in (alias,lut):
            from _hmb_fixture_sdk import register_fixture_node
            register_fixture_node(self.engine, self.flow, node)
        result=self.engine.handle_request(CreateConnectionRequest(source_node_name=alias.name,source_parameter_name="SOUND_OUT",
            target_node_name=lut.name,target_parameter_name=color.SOUND_IN))
        self.assertTrue(result.succeeded(),str(result.result_details))
        captured=lut._capture_sound_snapshot(lut._hmb_color_lut_state)
        self.assertEqual(captured["tracks"][0]["source_uid"],self.track["source_uid"])
        self.assertEqual(captured["project_id"],"showA")

    def test_automatic_context_roundtrip_preserves_six_tracks_and_monotonic_revision(self):
        def catalog(channel,shots,generation):
            document={"channel_uuid":channel,"generation":generation,"shots":shots}
            return {"schema":"hmb-shot-routing-catalog","version":1,"publisher_instance_uuid":"22222222-2222-4222-8222-222222222222",**document,
                "metadata_sha256":hashlib.sha256(json.dumps(document,sort_keys=True,separators=(",",":")).encode()).hexdigest()}
        state=copy.deepcopy(self.node._state_sound)
        state.update(channel_uuid=CHANNEL,shot_catalog=copy.deepcopy(CATALOG),shot={"channel_uuid":CHANNEL,**SHOTS[0]})
        state["tracks"]=[{**copy.deepcopy(self.track),"instance_id":str(uuid4()),"channel_uuid":CHANNEL,
            "shot_uuid":SHOTS[0]["shot_uuid"] if i<5 else "orphan-original-shot"} for i in range(6)]
        self.node.set_parameter_value(target.UI,state,initial_setup=True)
        context_a={"project_id":"showA","project_root":str(self.audio),"catalog":CATALOG,"source":None}
        self.node._activate_sound_context(context_a);self.drain()
        ids=[row["instance_id"] for row in self.node._state_sound["tracks"]]
        old_context={"project_uid":self.node._state_sound["project_uid"],"channel_uuid":CHANNEL,
            "shot_uuid":self.node._state_sound["shot"]["shot_uuid"],"revision":self.node._state_sound["revision"]}
        root_b=self.root/"showB"/"Ai_Ct_audio";make_wave(root_b/"own.wav")
        channel_b="44444444-4444-4444-8444-444444444444"
        shots_b=[{**SHOTS[0],"shot_uuid":"55555555-5555-4555-8555-555555555555","name":"Project B only"}]
        context_b={"project_id":"showB","project_root":str(root_b),"catalog":catalog(channel_b,shots_b,1),"source":None}
        self.node._activate_sound_context(context_b);self.drain()
        self.assertEqual(self.node._state_sound["tracks"],[])
        self.command("browse", folder=""); self.drain()
        self.command("shot_add",source_uid=self.node._state_sound["assets"][0]["source_uid"],shot_uuid=shots_b[0]["shot_uuid"])
        self.drain();revision_b=self.node._state_sound["revision"]
        renamed=[{**SHOTS[0],"name":"A renamed exact UUID"}]
        context_a["catalog"]=catalog(CHANNEL,renamed,2)
        self.node._activate_sound_context(context_a);self.drain()
        self.assertEqual([r["instance_id"] for r in self.node._state_sound["tracks"]],ids)
        self.assertEqual(self.node._state_sound["shot_catalog"]["shots"][0]["name"],"A renamed exact UUID")
        self.assertGreater(self.node._state_sound["revision"],revision_b)
        self.assertEqual(self.node._track_total(self.node._state_sound),7)
        with self.assertRaises(helper.SoundError):self.command("remove",instance_id=ids[0],context=old_context)
        # Existing data remains after a source replaces a Shot at the same number.
        replacement=[{**renamed[0],"shot_uuid":"66666666-6666-4666-8666-666666666666"}]
        context_a["catalog"]=catalog(CHANNEL,replacement,3)
        self.node._activate_sound_context(context_a)
        self.assertEqual([r["instance_id"] for r in self.node._state_sound["tracks"]],ids)
        selected=self.node._hmb_sound_snapshot_for(channel_uuid=CHANNEL,shot_uuid=replacement[0]["shot_uuid"])
        self.assertEqual(helper.resolve_sound_tracks(selected,channel_uuid=CHANNEL,shot_uuid=replacement[0]["shot_uuid"]),[])
        saved=copy.deepcopy(self.node._state_sound)
        with mock.patch.object(Path,"resolve",side_effect=AssertionError("hydrate must not resolve media")),mock.patch.object(Path,"lstat",side_effect=AssertionError("hydrate must not stat media")):
            normalized=target.HMBSoundLibrary._normalize_saved_state(saved)
        self.assertEqual(target.HMBSoundLibrary._track_total(normalized),7)

    def test_atomic_shot_add_uses_catalog_uuid_not_current_tab(self):
        self.node._hmb_reconcile_shot_routing(CATALOG)
        state=self.node._state_sound
        context={"project_uid":state["project_uid"],"channel_uuid":CHANNEL,"shot_uuid":"optimistic-ui-tab","revision":state["revision"]}
        self.command("shot_add",source_uid=state["assets"][0]["source_uid"],shot_uuid=SHOTS[1]["shot_uuid"],context=context)
        state["shot"]={"channel_uuid":CHANNEL,**SHOTS[0]}
        self.drain()
        self.assertEqual(state["tracks"][-1]["shot_uuid"],SHOTS[1]["shot_uuid"])
        with self.assertRaises(helper.SoundError):self.command("shot_add",source_uid=state["assets"][0]["source_uid"],shot_uuid="invented-shot")

    def test_sound_change_notifies_its_generator_and_shared_or_unknown_consumers(self):
        def peer(name, port, mode, identity):
            return types.SimpleNamespace(name=name, port=port, identity=identity,
                _hmb_seedance_execution_mode=lambda: mode, _hmb_hydrate_sound_source=mock.Mock())
        def sub(shot):
            return types.SimpleNamespace(kind=routing.KIND_SEEDANCE, enabled=True, channel_uuid="c", shot_uuid=shot)
        peers = [peer("current", "SHOT_SOUND_IN", "shot", sub("1")),
                 peer("sibling", "SHOT_SOUND_IN", "shot", sub("2")),
                 peer("only", "SHOT_SOUND_IN", "only", sub("2")),
                 peer("unknown", "SHOT_SOUND_IN", "shot", None),
                 peer("prompt", "SOUND_IN", "", None)]
        def edge(node):
            return [types.SimpleNamespace(source_node_name=self.node.name, source_parameter_name="SHOT_SOUND_OUT",
                                          target_parameter_name=node.port)]
        workflow = getattr(self.node, "_workflow", None)
        connections = workflow.flows.connections if workflow is not None else self.node.engine.flow_manager.get_connections()
        with (mock.patch.object(type(connections), "get_outgoing_connections_from_parameter",
                                side_effect=AttributeError("synthetic SDK without outgoing index"), create=True),
              mock.patch.object(routing, "_same_flow_nodes", return_value=("test", peers)),
              mock.patch.object(routing, "_incoming_connections", side_effect=edge),
              mock.patch.object(routing, "_subscription_for", side_effect=lambda node: node.identity),
              mock.patch("_hmb_connection_management.is_detached", return_value=False)):
            self.notify_consumers(self.node, ("c", "1"))
            self.assertEqual([p._hmb_hydrate_sound_source.call_count for p in peers], [1, 0, 1, 1, 1])
            self.notify_consumers(self.node)
            self.assertEqual([p._hmb_hydrate_sound_source.call_count for p in peers], [2, 1, 2, 2, 2])

    def test_running_shot_is_readable_and_sibling_is_editable(self):
        self.node._hmb_reconcile_shot_routing(CATALOG)
        state = self.node._state_sound
        shot_a, shot_b = (shot["shot_uuid"] for shot in SHOTS)
        scope = {"channel_uuid":CHANNEL,"shot_uuid":shot_a}
        with mock.patch.object(routing,"shot_edit_locks",return_value=[scope]):
            self.node._hmb_sound_snapshot_for(**scope)
            self.assertNotIn(scope, routing.source_shot_status_fields(self.node,state)["verified_shots"])
            with routing.collect_prompt_source_reads(self.node) as reads:
                self.node._hmb_sound_snapshot_for(**scope)
            self.assertTrue(routing.accept_prompt_source_reads(reads, CHANNEL, shot_a))
            self.assertIn(scope, routing.source_shot_status_fields(self.node,state)["verified_shots"])
            source = state["assets"][0]["source_uid"]
            with self.assertRaisesRegex(ValueError,"Generator"):
                self.command("shot_add",source_uid=source,shot_uuid=shot_a)
            self.command("shot_add",source_uid=source,shot_uuid=shot_b)
            self.drain()
            self.assertEqual(state["tracks"][-1]["shot_uuid"],shot_b)
            self.assertIn(scope, routing.source_shot_status_fields(self.node,state)["verified_shots"])

    def test_standalone_discovery_chooses_one_and_ambiguity_needs_shot_context(self):
        self.node.set_parameter_value(target.UI,target.default_state(),initial_setup=True)
        row={"project_id":"showA","project_root":str(self.audio)}
        with mock.patch.object(target,"discover_sound_projects",return_value=[row]),mock.patch.object(self.node,"_has_image_peer",return_value=False):
            self.node._discover_standalone_context();self.drain()
        self.assertEqual(self.node._state_sound["project_root"],str(self.audio))
        self.assertEqual(len(self.node._state_sound["assets"]),0)
        snapshot=self.node._snapshot()
        self.command("browse", folder="Dialogue"); self.drain()
        self.assertEqual(len(self.node._state_sound["assets"]),1)
        self.assertEqual(self.node._snapshot(),snapshot)
        scans=self.node._scan_requested_root
        with mock.patch.object(target,"browse_sound_folder",side_effect=AssertionError("route echo must not rescan")):
            self.node._activate_sound_context({**row,"catalog":{},"source":None})
        self.assertEqual(self.node._scan_requested_root,scans)
        self.node.set_parameter_value(target.UI,target.default_state(),initial_setup=True)
        self.node._standalone_discovery_started=False
        with mock.patch.object(target,"discover_sound_projects",return_value=[row,{"project_id":"other","project_root":str(self.root/"other"/"Ai_Ct_audio")}]),mock.patch.object(self.node,"_has_image_peer",return_value=False):
            self.node._discover_standalone_context();self.drain()
        self.assertEqual(self.node._state_sound["project_root"],"")
        self.assertEqual(self.node._state_sound["error_code"],"SOUND_CONTEXT_REQUIRED")


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    # Do not run the base helper test methods twice through fixture inheritance.
    suite=unittest.TestSuite()
    for cls in (SoundLinkRegression,SoundConcatenationRegression,SoundLibraryRegression,SoundNodeRegression):
        for name in cls.__dict__:
            if name.startswith("test_"):suite.addTest(cls(name))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(not result.wasSuccessful())
