"""Paired isolated benchmark of two real _normalize_asset functions, never a saved Python module."""
from __future__ import annotations

import json
from pathlib import Path
from statistics import median
import time
from unittest import mock

from audit_hmb_saved_graphs import BASE, check, digest


INSTALLED_SHA = "474dcf37affa18098355686df6a10cfb0968d2464ffcc9133d5e7731009f89ce"
CANDIDATE_SHA = "d5c1427e3053d9098e1a270820cd7cfa2e0c18e92257edf5bdfaf077e83a30a1"


def load_trial(module, report):
    path = Path(module.__file__)
    original = path.read_bytes()
    check(path.name == "HMBImageAssetLibrary.py" and digest(original) == INSTALLED_SHA, "unreviewed_assets")
    source = (BASE / path.name).read_bytes()
    check(digest(source) == CANDIDATE_SHA, "workspace_changed")
    report.update(installed=INSTALLED_SHA, candidate=CANDIDATE_SHA, workspace=digest(source))
    names = vars(module).copy()
    # Parse only the reviewed library function. Workflow data is never code.
    updated = source.decode("utf8")
    start = updated.index("_DEFAULT_ASSET_COLORS =")
    code = updated[start:updated.index("def _normalize_folder_paths(", start)]
    exec(compile(code, "<reviewed_asset_candidate>", "exec"), names)
    return names["_normalize_asset"]


def trial(rows, module, candidate, report):
    original = module._normalize_asset
    common = candidate.__globals__["_DEFAULT_ASSET_COLORS"]
    check(len(common) == len(set(common)) == 35, "wrong_palette")
    variants = [None, [], (), True, False, 0, 1, list(common), tuple(common),
                list(reversed(common)), [*common, "  Test ", "Test", " "], ["", "X", 3, 0, None, False, True, " X "],
                ["one"], ["A", "B", "A"], [" \t", "\n"], [common[0]] * 35]
    for key, value in rows.items():
        assets = value.get("assets", [])
        check(assets, "empty_catalog")
        sample = assets[0]
        for colors in variants:
            row = {**sample, "color_pick_candidates": colors}
            check(original(row) == candidate(row), "noncanonical_color_difference")
        shared = {**sample, "color_pick_candidates": list(common)}
        x, y = candidate(shared), candidate(shared)
        x["color_pick_candidates"].clear()
        check(y["color_pick_candidates"] == common == shared["color_pick_candidates"], "alias")
        before = json.dumps(value, ensure_ascii=False)
        expected = module._normalize_state(value)
        with mock.patch.object(module, "_normalize_asset", candidate):
            check(module._normalize_state(value) == expected, "catalog_difference")
        measurements = []
        def one(impl):
            with mock.patch.object(module, "_normalize_asset", impl):
                cpu = time.process_time_ns()
                wall = time.perf_counter_ns()
                result = module._normalize_state(value)
                elapsed = time.perf_counter_ns() - wall
                process = time.process_time_ns() - cpu
            check(expected == result, "catalog_drift")
            return [round(elapsed / 1e6, 3), round(process / 1e6, 3)]
        for i in range(18):
            while True:
                sec = time.time() % 60
                if 10 <= sec < 15:
                    time.sleep(15 - sec)
                begin = time.time()
                order = [original, candidate] if i % 2 == 0 else [candidate, original]
                pair = [one(impl) for impl in order]
                if begin % 60 < 11 and time.time() - begin + begin % 60 >= 11:
                    continue
                measurements.append(pair if i % 2 == 0 else pair[::-1])
                break
        check(json.dumps(value, ensure_ascii=False) == before, "mutated_input")
        def stats(k):
            aa = [a[k] for a, b in measurements]
            bb = [b[k] for a, b in measurements]
            # A Windows CPU timer can report 0 on short catalogs.
            gains = [(1 - b / a) * 100 for a, b in zip(aa, bb) if a and b]
            return dict(original=round(median(aa), 3), candidate=round(median(bb), 3),
                        wins=sum(a > b for a, b in zip(aa, bb)),
                        paired_gain_pct=round(median(gains), 2) if len(gains) == len(aa) else None)
        report[key] = dict(assets=len(assets), canonical=sum(x.get("color_pick_candidates") == common for x in assets),
                           variants=len(variants), matches=True, isolated_copies=True, samples=len(measurements),
                           wall_ms=stats(0), process_ms=stats(1), pairs=measurements)
