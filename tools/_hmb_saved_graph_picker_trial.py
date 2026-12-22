"""Compare serialization with SDK throwaway detection on the same isolated live flow."""
from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
import asyncio
from pathlib import Path
import textwrap
import time
from unittest import mock
from audit_hmb_saved_graphs import BASE, ast_plan, check, digest


ORIGINAL = "ed96ac1fda7f4cb28df392e36669d9781ef8245f14f52d66841d2787b874739e"
CANDIDATE = "5371545616019868fceaf916c99959f576770ae40c5f7a1585a5e0993f6c5ae6"


def setup(module, guards, record):
    path = Path(module.__file__)
    original = path.read_bytes()
    check(digest(original) == ORIGINAL and path.name == "HMBVideoPickerLibrary.py", "picker_hash")
    cls = module.HMBVideoPickerLibrary
    source = (BASE / path.name).read_bytes()
    check(digest(source) == CANDIDATE, "picker_changed")
    record.update(installed=ORIGINAL, candidate=CANDIDATE, workspace=digest(source))
    text = source.decode("utf8")
    start = text.index("    def _seed_python_runtime_state(")
    after = text[start:text.index("\n    def ", start + 1)]
    scope = {}
    # The reviewed product method only. Never compile workflow content.
    exec(compile(textwrap.dedent(after), "<reviewed_picker_method>", "exec"), vars(module), scope)
    current = cls._seed_python_runtime_state
    candidate = scope["_seed_python_runtime_state"]
    record["ordinary_discovery"] = {}
    for name in ("_find_mayabatch", "_find_blender"):
        function = getattr(module, name)
        def discovery(_fn=function, _name=name):
            from griptape_nodes.node_library.library_registry import LibraryRegistry
            resolved = _fn()
            if not LibraryRegistry.is_constructing_throwaway_node():
                record["ordinary_discovery"].setdefault(_name, []).append(bool(resolved))
            return resolved
        guards.enter_context(mock.patch.object(module, name, discovery))
    guards.enter_context(mock.patch.object(cls, "_seed_python_runtime_state", candidate))
    return cls, current, candidate, module


async def pair(engine, flow, methods, row, rounds=2):
    from griptape_nodes.retained_mode.events.flow_events import SerializeFlowToCommandsRequest
    cls, current, candidate, module = methods
    times = []
    output = {}
    for i in range(rounds):
        order = [("A", current), ("B", candidate)]
        if i % 2:
            order.reverse()
        while True:
            sec = time.time() % 60
            if 7 < sec < 15:
                await asyncio.sleep(15 - sec)
            begin = time.time()
            timing = {}
            for kind, fn in order:
                with mock.patch.object(cls, "_seed_python_runtime_state", fn), \
                     mock.patch.object(module, "_find_mayabatch", wraps=module._find_mayabatch) as maya, \
                     mock.patch.object(module, "_find_blender", wraps=module._find_blender) as blender:
                    t = time.perf_counter()
                    result = await engine.ahandle_request(SerializeFlowToCommandsRequest(
                        flow_name=flow.name, broadcast_result=False))
                    timing[kind] = round((time.perf_counter() - t) * 1000, 3)
                    check(result.succeeded(), "pair_serialize")
                    output[kind] = result
                    expected = int(kind == "A")
                    check(maya.call_count == blender.call_count == expected, "wrong_probe_count")
                await asyncio.sleep(.06)
            if begin % 60 < 11 and time.time() - begin + begin % 60 >= 11:
                continue
            times.append([timing["A"], timing["B"]])
            break
    row["paired_ms"] = times
    row["probes_per_serializer"] = {"baseline": 2, "candidate": 0}
    return output["A"], output["B"]


@contextmanager
def compare_generation(other, row):
    from griptape_nodes.retained_mode.managers.workflow.codegen import WorkflowCodeGenerator
    original = WorkflowCodeGenerator.generate_workflow_file_content
    def generate(self, serialized_flow_commands, workflow_metadata, workflow=None):
        # One fresh header and the same bound workflow for both. The SDK
        # sometimes assigns new dictionary IDs to unchanged parameter values.
        before = original(self, other.serialized_flow_commands, workflow_metadata, workflow)
        after = original(self, serialized_flow_commands, workflow_metadata, workflow)
        a, b = ast_plan(before), ast_plan(after)
        changes = Counter()
        altered = Counter()
        for left, right in zip(a, b):
            if left != right:
                changes[left[0]] += 1
                if left[0] == right[0] == "SetParameterValueRequest":
                    field = left[1]["parameter_name"][1]
                    if field in {"HMB_PICKER_STATE", "HMB_PICKER_COMMAND", "HMB_IMAGE_ASSET_STATE", "HMB_AGENT_UI"}:
                        altered[field] += 1
        row.update(byte_equal=before == after, commands_equal=a == b, counts=[len(a),len(b)],
                   changed_kinds=dict(changes), changed_picker_fields=dict(altered))
        return after
    with mock.patch.object(WorkflowCodeGenerator, "generate_workflow_file_content", generate):
        yield
