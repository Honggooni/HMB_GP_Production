"""Verify native viewer revision delivery and window ownership without showing a window."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from weakref import ref

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
import _hmb_flow_map as projection
import _hmb_flow_window as viewer


def until(check, timeout=4):
    end = monotonic() + timeout
    while monotonic() < end:
        result = check()
        if result:
            return result
        sleep(.02)
    raise AssertionError("Timed out waiting for viewer")


def run(work):
    graph = {"shots": [], "slots": [], "edges": [], "instances": []}
    revision = ["idle"]
    children = []

    def project(flow, session, request):
        result = {"revision": revision[0]}
        if request["revision"] != revision[0]:
            result["snapshot"] = graph.copy()
        return result

    def launch():
        capture = work / ("received-" + str(len(children)) + ".jsonl")
        program = (
            "import sys\nwith open(sys.argv[1],'wb') as out:\n"
            " print('{\"ready\":true}',flush=True)\n"
            " for line in sys.stdin.buffer:\n  out.write(line);out.flush()\n"
        )
        child = subprocess.Popen([sys.executable, "-u", "-c", program, str(capture)],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        children.append((child, capture))
        return child

    def packets(index):
        path = children[index][1]
        return [json.loads(line) for line in path.read_bytes().splitlines()] if path.exists() else []

    def received(index):
        return [packet["snapshot"] for packet in packets(index) if "snapshot" in packet]

    first, second = str(uuid4()), str(uuid4())
    scope = ("episode", "shot flow")
    session = SimpleNamespace(flow_window=None)

    def call(key, op, context=scope):
        return viewer.native_view_response(None, session, {"native_view": op}, key, context)["native_view"]

    try:
        with patch.object(viewer, "_start_viewer", launch), patch.object(projection, "flow_map_response", project):
            assert call(first, "poll") == "closed" and not children
            assert call(first, "open") in ("starting", "ready")
            assert call(first, "open") in ("starting", "ready")
            until(lambda: call(first, "poll") == "ready")
            until(lambda: len(received(0)) == 1)
            assert len(children) == 1 and received(0) == [graph]
            assert call(second, "close") == "closed" and session.flow_window
            assert call(first, "poll", ("other", scope[1])) == "closed"
            for _ in range(10):
                assert call(first, "poll") == "ready"
            prior_shows = packets(0).count({"show": True})
            assert call(first, "open") == "ready"
            until(lambda: packets(0).count({"show": True}) == prior_shows + 1)
            assert len(children) == 1 and received(0) == [graph]
            revision[0] = "changed"
            graph["shots"] = [{"uuid": first, "label": "샷 01", "busy": True}]
            call(first, "poll")
            until(lambda: len(received(0)) == 2)
            assert received(0)[-1] == graph
            call(second, "open")
            until(lambda: call(second, "poll") == "ready")
            assert len(children) == 2
            assert call(first, "poll") == "closed"
            until(lambda: len(received(1)) == 1)
            assert received(1)[0] == graph
            # A user's next click can arrive before the poll which notices the closed window.
            session.flow_window.close()
            assert call(second, "open") in ("starting","ready")
            until(lambda: call(second, "poll") == "ready")
            until(lambda: len(received(2)) == 1)
            assert len(children) == 3 and received(2)[0] == graph
            assert call(second, "close") == "closed"
            until(lambda: all(child.poll() == 0 for child, _ in children))
            assert session.flow_window is None
            with patch.object(viewer, "_start_viewer", side_effect=OSError("unavailable")):
                assert call(first, "open") in ("starting", "unavailable")
                until(lambda: call(first, "poll") in ("unavailable", "closed"))
    finally:
        if session.flow_window:
            session.flow_window.close()
        for child, _ in children:
            child.wait(timeout=6)


def sound_receipts_stay_scoped():
    channel, first, second = "channel", "shot-one", "shot-two"
    source = SimpleNamespace(
        _state_sound={"channel_uuid": channel, "tracks": [
            {"channel_uuid": channel, "shot_uuid": second, "enabled": True,
             "purpose": "reference", "path": "fixture.wav"}]},
        _sound_pending_scope=None, _sound_preparing=False,
        parameter_output_values={"SHOT_SOUND_OUT": {"generation": 1}},
        _hmb_source_shot_key=lambda state, channel, shot: (channel, shot, "unchanged"),
    )
    target = SimpleNamespace()
    class Edge:
        source_node, target_node = source, target
        source_parameter = SimpleNamespace(name="SHOT_SOUND_OUT")
        target_parameter = SimpleNamespace(name="SHOT_SOUND_IN")

    edge = Edge()
    key = projection._media_key(source, "sound", channel, second)
    target._hmb_flow_media_reads = {
        "SHOT_SOUND_IN": (ref(edge), channel, second, key, projection._publication(source, "sound", "SHOT_SOUND_OUT"))
    }
    assert projection._media_received(edge, "sound", channel, second)
    source._sound_preparing = True
    source._sound_pending_scope = (channel, first)
    assert projection._media_received(edge, "sound", channel, second)
    source._sound_pending_scope = (channel, second)
    assert not projection._media_received(edge, "sound", channel, second)


def optional_view_cannot_interrupt_generator():
    class UnavailableWorkflow:
        lookups = 0

        @property
        def workflow(self):
            self.lookups += 1
            raise RuntimeError("closed SDK context")

    node = UnavailableWorkflow()
    projection.record_generator_media_read(node, {}, {}, {})
    assert node._hmb_flow_media_reads == {} and node.lookups == 0
    node._hmb_flow_media_reads = {"SHOT_SOUND_IN": ("previous",)}
    projection.record_generator_media_read(node, {}, {}, {})
    assert node._hmb_flow_media_reads == {} and node.lookups == 1

    def fail(_node):
        raise RuntimeError("observer disposed")

    workflow = SimpleNamespace(closed=False, _hmb_flow_observer=SimpleNamespace(changed_node=fail))
    node = SimpleNamespace(workflow=workflow, _hmb_flow_media_reads={"SHOT_ASSET_IN": ("previous",)})
    projection.record_generator_media_read(node, {}, {}, {})
    assert node._hmb_flow_media_reads == {}


if __name__ == "__main__":
    optional_view_cannot_interrupt_generator()
    sound_receipts_stay_scoped()
    if sys.platform == "win32":
        with TemporaryDirectory() as tmp:
            run(Path(tmp))
        print("Native viewer session: open, healthy, scoped refresh, deduplication, switch, close, startup failure PASS")
    else:
        session = SimpleNamespace(flow_window=None)
        assert viewer.native_view_response(None, session, {"native_view":"open"}, str(uuid4()), ("w","f"))["native_view"] == "unavailable"
        print("Non-Windows viewer fallback PASS")
