"""Offline saved-graph checks for the verified 1.0.94 / Desktop 0.34 reference.

Supply HMB_AUDIT_INPUTS as process-local JSON, an array of approved absolute
workflow filenames or {"path": ..., "required_shots": [...]} objects. There
is no default save or directory discovery. Use the task wrapper, for example
python -B tools/run_hmb_task.py python -B tools/audit_hmb_saved_graphs.py layout

Use layout for data-only checks, functional for SDK save/reopen, timing and
persist for warm load and save costs, assets and candidate for the palette
experiment, and picker_ab for paired command and full-file byte equivalence.
Optional HMB_AUDIT_PROJECT_SHARE denotes the verified network root mapped to
the project drive. The SDK child receives only its digest for path comparisons.

The child reads local temporary copies through an allowlisted AST translator.
The reports keep only anonymous geometry, counts, timings and digests.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time

BASE = Path(__file__).resolve().parents[1]
MANIFEST = "6c19c6bb1e1c3ee498a41e0a2bee7adcaa67dc144a6b8b5720be771106a49c5c"
LIBRARIES = {"Griptape Nodes Library", "HMB_GP_Production"}
STANDARD = {"LoadImage", "LoadVideo", "SeedreamImageGeneration"}
NODES = STANDARD | {"HMBImageAssetLibrary", "HMBVideoPickerLibrary", "HMBPromptLibrary",
                     "HMBAgentLibrary", "HMBSeedanceGeneration", "HMBImageGeneration",
                     "HMBSoundLibrary", "HMBColorLUTLibrary"}
REQUESTS = {"CreateNodeRequest", "CreateFlowRequest", "CreateConnectionRequest",
            "RegisterLibraryFromFileRequest", "SetParameterValueRequest", "SetLockNodeStateRequest",
            "AlterParameterDetailsRequest", "AlterParameterGroupDetailsRequest", "AddParameterToNodeRequest"}
TYPES = {"griptape.artifacts.video_url_artifact:VideoUrlArtifact",
         "griptape.artifacts.image_url_artifact:ImageUrlArtifact",
         "griptape.artifacts.audio_url_artifact:AudioUrlArtifact", "builtins:tuple"}
TRAITS = {"griptape_nodes.traits." + s for s in ("button", "options", "file_system_picker")}


def check(ok, code):
    if not ok:
        raise ValueError(code)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inputs():
    raw = json.loads(os.environ.get("HMB_AUDIT_INPUTS", "[]"))
    check(isinstance(raw, list) and raw, "no_approved_inputs")
    samples = {}
    for index, item in enumerate(raw, 1):
        if isinstance(item, str):
            item = {"path": item}
        check(isinstance(item, dict) and set(item) <= {"path", "required_shots"}, "invalid_input")
        path = Path(item["path"])
        check(path.is_absolute() and path.suffix.lower() == ".py", "invalid_file")
        required = item.get("required_shots", [])
        check(isinstance(required, list) and all(isinstance(s, str) and re.fullmatch(
            r"e\d{3}s\d{3}c\d{3}", s, re.I | re.ASCII) for s in required), "invalid_shot")
        samples[f"sample{index:03d}"] = (path, {s.lower() for s in required})
    return samples


def write_json(path, obj):
    part = path.with_suffix(".new")
    part.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
    part.replace(path)


def stamp(path):
    metadata = path.stat(follow_symlinks=False)
    check(not getattr(metadata, "st_file_attributes", 0) & 0x400 and 0 < metadata.st_size < 32 * 1024**2,
          "unsafe_file")
    return metadata.st_mtime_ns, metadata.st_size


def ast_plan(data):
    """Translate a small allowlist of generated workflow requests into data.

    No import, exec, eval, unpickle, entry point or source-based callable.
    Unknown fields and runtime statements are rejected, not silently executed.
    """
    tree = ast.parse(data)
    check(all(isinstance(x, ast.ImportFrom) and x.module.startswith("griptape_nodes.")
              for x in tree.body[:-1]), "module_statements")
    fn = tree.body[-1]
    check(isinstance(fn, ast.AsyncFunctionDef) and fn.name == "build_workflow" and not fn.decorator_list,
          "unexpected_builder")
    table = {}
    symbols = {}
    ops = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Dict):
            for k, v in zip(n.keys, n.values):
                if isinstance(k, ast.Constant) and k.value == "$type":
                    check(isinstance(v, ast.Constant) and v.value in TYPES, "codec_not_allowed")
                if isinstance(k, ast.Constant) and k.value == "trait_module":
                    check(isinstance(v, ast.Constant) and v.value in TRAITS, "trait_not_allowed")

    def parse_value(expr):
        if isinstance(expr, ast.Name):
            check(expr.id in symbols, "unknown_symbol")
            return ("var", expr.id)
        if isinstance(expr, ast.Call):
            check(isinstance(expr.func, ast.Name) and expr.func.id == "decode_value"
                  and len(expr.args) == 1 and not expr.keywords, "unsupported_call")
            index = expr.args[0]
            check(isinstance(index, ast.Subscript) and isinstance(index.value, ast.Name)
                  and index.value.id == "top_level_unique_values_dict", "unexpected_decode")
            return ("value", table[ast.literal_eval(index.slice)])
        return ("raw", ast.literal_eval(expr))

    def parse_block(items):
        for row in items:
            symbol = attr = None
            if isinstance(row, ast.With):
                check(len(row.items) == 1 and not row.items[0].optional_vars, "unexpected_context")
                arg = row.items[0].context_expr
                check(isinstance(arg, ast.Call) and ast.unparse(arg.func) in {
                    "GriptapeNodes.ContextManager().flow", "GriptapeNodes.ContextManager().node"
                } and len(arg.args) == 1 and not arg.keywords, "context_method")
                check(isinstance(arg.args[0], ast.Name) and arg.args[0].id in symbols, "context_variable")
                ops.append(("begin", arg.func.attr, arg.args[0].id, None))
                parse_block(row.body)
                ops.append(("end", None, None, None))
                continue
            if isinstance(row, ast.Assign):
                check(len(row.targets) == 1 and isinstance(row.targets[0], ast.Name), "assignment")
                symbol = row.targets[0].id
                if symbol == "top_level_unique_values_dict":
                    check(not table and isinstance(row.value, ast.Dict), "value_table")
                    table.update(ast.literal_eval(row.value))
                    continue
                check(isinstance(row.value, ast.Attribute) and row.value.attr in {"node_name", "flow_name"}
                      and symbol not in symbols, "result_variable")
                attr = row.value.attr
                expr = row.value.value
            else:
                check(isinstance(row, ast.Expr), "statement")
                expr = row.value
            check(isinstance(expr, ast.Await) and isinstance(expr.value, ast.Call)
                  and ast.unparse(expr.value.func) == "GriptapeNodes.ahandle_request"
                  and len(expr.value.args) == 1 and not expr.value.keywords, "request")
            request = expr.value.args[0]
            check(isinstance(request, ast.Call) and isinstance(request.func, ast.Name)
                  and request.func.id in REQUESTS and not request.args, "request_name")
            name = request.func.id
            kwargs = {kw.arg: parse_value(kw.value) for kw in request.keywords}
            check(len(kwargs) == len(request.keywords) and None not in kwargs, "keywords")
            if name == "CreateNodeRequest":
                check(kwargs["node_type"][1] in NODES and kwargs["specific_library_name"][1] in LIBRARIES,
                      "unsupported_node")
            if name == "RegisterLibraryFromFileRequest":
                check(kwargs["library_name"][1] in LIBRARIES, "unknown_library")
            if symbol:
                check((name, attr) in {("CreateNodeRequest", "node_name"), ("CreateFlowRequest", "flow_name")},
                      "result_attr")
                symbols[symbol] = attr
            ops.append((name, kwargs, symbol, attr))

    parse_block(fn.body)
    return ops


def shape(ops, data):
    nodes = []
    edges = []
    ids = {}
    for kind, fields, symbol, _attr in ops:
        if kind == "CreateNodeRequest":
            meta = fields["metadata"][1]
            coords = [meta.get(section, {}).get(key) for section, key in (
                ("position", "x"), ("position", "y"), ("size", "width"), ("size", "height"))]
            check(all(n is None or (type(n) in (float, int) and math.isfinite(n)) for n in coords), "geometry")
            ids[symbol] = len(nodes)
            nodes.append([fields["node_type"][1], *coords])
        if kind == "CreateConnectionRequest":
            edges.append([ids[fields[k + "_node_name"][1]] for k in ("source", "target")])
    return dict(nodes=nodes, edges=edges, shot_codes=len(set(re.findall(rb"(?i)e\d{3}s\d{3}c\d{3}", data))),
                shot_uuids=len(set(re.findall(rb'["\x27]shot_uuid["\x27]\s*:\s*["\x27]([a-fA-F0-9-]{36})', data))))


def stage(folder, samples):
    table = {}
    for key, (path, required) in samples.items():
        before = stamp(path)
        data = path.read_bytes()
        check(before == stamp(path) and len(data) == before[1], "source_changed")
        ops = ast_plan(data)
        info = shape(ops, data)
        if required:
            found = {s.decode("ascii").lower() for s in re.findall(rb"(?i)e\d{3}s\d{3}c\d{3}", data)}
            check(required <= found, "selection_not_present")
            info["required_matches"] = len(required)
        copy = folder / (key + ".data")
        copy.write_bytes(data)
        table[key] = dict(sha256=digest(data), size=len(data), geometry=info, mtime_ns=before[0])
        print(key, len(data), len(info["nodes"]), len(info["edges"]), info["shot_codes"], info["shot_uuids"], flush=True)
    return table


def verify(root):
    receipt = json.loads((root / ".hmb-install-receipt.json").read_bytes())
    check(receipt["release_version"] == "1.0.94" and receipt["source_manifest_sha256"] == MANIFEST,
          "unexpected_installation")
    files = receipt["runtime_files"] + receipt["editor_support_files"]
    for entry in files:
        p = (root / entry["path"]).resolve(strict=True)
        check(p.is_relative_to(root) and digest(p.read_bytes()) == entry["sha256"], "mismatch")
    return dict(version=receipt["release_version"], sha256=MANIFEST, verified_files=len(files))


def sdk_check(folder, samples, mode):
    live = (Path.home() / "Documents/GriptapeNodes/libraries/HMB_GP_Production").resolve(strict=True)
    standard = live.parent / "griptape-nodes-library-standard"
    local = Path(os.environ["LOCALAPPDATA"]) / "HMB_GP_Production"
    launcher = (local / "Start-HMB.cmd").read_text(encoding="utf-8-sig")
    profile = re.findall(r'(?i)hosts[\\/](desktop-0\.34\.0-[a-f0-9]{8}-[a-f0-9]{8})[\\/]resources', launcher)
    check(len(profile) == 1, "unexpected_launcher")
    host = local / "hosts" / profile[0]
    sdk = host / "resources/engine-bundle/python/python.exe"
    check(sdk.is_file() and (sdk.parent / "Lib/site-packages/griptape_nodes-0.110.0.dist-info").is_dir(),
          "unexpected_sdk")
    installed = verify(live)
    report = dict(installed=installed, sdk="0.110.0", desktop="0.34.0", isolation="declarative-sdk-replay",
                  direct_save_execution=False, current_session=False, phases=[])
    phases = ("open",) if mode == "assets" else ("open", "reopen")
    for phase in phases:
        dest = folder / phase
        dest.mkdir()
        env = {k: v for k, v in os.environ.items() if k.upper() in {
            "PATH", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PATHEXT", "PROCESSOR_ARCHITECTURE",
            "PROGRAMFILES", "PROGRAMFILES(X86)", "NUMBER_OF_PROCESSORS", "COMMONPROGRAMFILES", "PROGRAMDATA"}}
        env["PATH"] = os.pathsep.join(s for s in env["PATH"].split(os.pathsep) if s.lower().startswith("c:"))
        share = os.environ.get("HMB_AUDIT_PROJECT_SHARE", "").replace("\\", "/").casefold().rstrip("/")
        if share:
            check(re.fullmatch(r"//[^/]+/[^/]+", share), "invalid_project_share")
            env["HMB_AUDIT_SHARE_SHA256"] = digest(share.encode("utf8"))
        for name in ("USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA", "GTN_ENGINE_CONFIG_DIR",
                     "GTN_ENGINE_DATA_DIR", "GTN_ENGINE_STATE_DIR", "GTN_CONFIG_WORKSPACE_DIRECTORY",
                     "TEMP", "TMP", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME",
                     "HMB_IMAGE_PROJECTS_ROOT", "HMB_CGT_SDK_PATH"):
            p = dest / name
            p.mkdir()
            env[name] = str(p)
        env.update(HMB_RUN_TEMP=str(dest), HMB_MODE_TEST_LIBRARY_ROOT=str(live),
                   HMB_GRIPTAPE_STANDARD_LIBRARY_PATH=str(standard), HMB_STANDARD_LIBRARY_ROOT=str(standard),
                   OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_NUM_THREADS="1", NUMEXPR_NUM_THREADS="1",
                   PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", OTEL_SDK_DISABLED="true", DO_NOT_TRACK="1")
        started = time.monotonic()
        with (dest / "sdk.log").open("wb") as log:
            cmd = [str(sdk), "-I", "-B", "-X", "utf8", str(BASE / "tools/_hmb_saved_graph_sdk.py"), phase, mode, *samples]
            result = subprocess.run(cmd, cwd=dest, env=env, stdout=log, stderr=subprocess.STDOUT,
                                    timeout=240 * len(samples), check=False,
                                    creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
        result_path = dest / "status.json"
        row = json.loads(result_path.read_bytes()) if result_path.exists() else {"phase": phase}
        row.update(seconds=round(time.monotonic() - started, 3), code=result.returncode)
        report["phases"].append(row)
        if result.returncode:
            print("SDK error", row.get("error", "unknown"), row.get("context"), row.get("denials"), flush=True)
            break
        print(phase, row["seconds"], [(k, value.get("status")) for k, value in row["cases"].items()], flush=True)
    report["installed_unchanged"] = verify(live) == installed
    report["passed"] = (report["installed_unchanged"] and len(report["phases"]) == len(phases)
                        and all(v.get("passed") and not v["code"] for v in report["phases"]))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["layout", "pilot", "functional", "profile", "timing", "assets", "candidate", "persist", "picker", "picker_ab"])
    args = parser.parse_args()
    samples = inputs()
    folder = Path(os.environ["HMB_RUN_TEMP"]).resolve(strict=True)
    check(folder.name.startswith("hmb-qa-") and not (folder / "input").exists(), "requires_private_workspace")
    copies = folder / "input"
    copies.mkdir()
    table = stage(copies, samples)
    report = dict(schema="hmb-declarative-saves/v1", samples=table, mode=args.mode)
    if args.mode != "layout":
        report["sdk"] = sdk_check(folder, list(samples), args.mode)
    for key, row in table.items():
        path, _ = samples[key]
        row["original_unchanged"] = (stamp(path) == (row.pop("mtime_ns"), row["size"])
                                     and digest(path.read_bytes()) == row["sha256"])
        row["copy_unchanged"] = digest((copies / (key + ".data")).read_bytes()) == row["sha256"]
    report["sources_intact"] = all(row["original_unchanged"] and row["copy_unchanged"] for row in table.values())
    target = BASE / "reports/regression-checks" / ("saved-graphs-" + str(time.time_ns()))
    target.mkdir(exist_ok=False, parents=True)
    write_json(target / ("saves-" + args.mode + ".json"), report)
    print("Report:", target.name, flush=True)
    check(report["sources_intact"], "changed_files")
    check(report.get("sdk", {}).get("passed", True), "sdk_check")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Exceptions raised while parsing or opening a save can contain its
        # name, literal content or source location.
        print("Graph audit failed:", type(error).__name__, file=sys.stderr)
        raise SystemExit(1) from None
