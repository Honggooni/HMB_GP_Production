"""Offline saved-graph checks for the reviewed Windows Desktop pair.

Supply HMB_AUDIT_INPUTS as process-local JSON, an array of approved absolute
workflow filenames or {"path": ..., "required_shots": [...]} objects. There
is no default save or directory discovery. Use the task wrapper, for example
python -B tools/run_hmb_task.py python -B tools/audit_hmb_saved_graphs.py layout

The default target is the Local installation and the SDK selected by Start-HMB.
Use --source for the repository candidate, or --current-desktop for the stock
SDK verified against the cached official Stable package during an upgrade.

Use tabs for repeated graph reads with multiple saves open, layout for data-only checks, functional for SDK save/reopen, timing and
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
LIBRARIES = {"Griptape Nodes Library", "HMB_GP_Production"}
STANDARD = {"LoadImage", "LoadVideo", "SeedreamImageGeneration"}
NODES = STANDARD | {"HMBImageAssetLibrary", "HMBVideoPickerLibrary", "HMBPromptLibrary",
                     "HMBAgentLibrary", "HMBSeedanceGeneration", "HMBImageGeneration",
                     "HMBSoundLibrary", "HMBColorLUTLibrary", "HMBAnalysisAgent"}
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
    from set_hmb_local_launcher import (APPROVALS, PRODUCT, approved_manifest_path, check_manifest_install,
                                       manifest_selection, read_receipt)

    receipt = read_receipt(root)
    proof = json.loads((BASE / ".github/hmb-release-parity.json").read_bytes())
    check(proof["schema"] == "hmb-source-release-pair-parity" and proof["version"] == 1
          and receipt["release_version"] == proof["local_version"]
          and receipt["source_manifest_sha256"] == proof["local_manifest_sha256"]
          and receipt["runtime_fingerprint_sha256"] == proof["local_runtime_fingerprint_sha256"],
          "unexpected_installation")
    approvals = Path(os.environ["LOCALAPPDATA"]) / PRODUCT / APPROVALS
    raw = approved_manifest_path(approvals, proof["local_manifest_sha256"]).read_bytes()
    check(digest(raw) == proof["local_manifest_sha256"], "unexpected_manifest")
    manifest = json.loads(raw)
    check(all(receipt[key] == manifest[key] for key in
              ("runtime_fingerprint_sha256", "build_fingerprint_sha256", "policy_identity")), "unexpected_receipt")
    selection = manifest_selection(raw, root)
    check_manifest_install(selection, receipt)
    return dict(version=receipt["release_version"], sha256=digest(raw), verified_files=len(selection["files"]))


def reviewed_sdk(current):
    import hmb_griptape_update_preflight as preflight
    from hmb_review_upstream import REVIEWED_DESKTOP_COMPONENTS, REVIEWED_DESKTOP_SHA256
    from hmb_team_desktop_compatibility import CHANNEL, CORE, PACKAGE_ID, _verify_package
    from prepare_hmb_local_host import EDITOR, RECEIPT, verified_host

    local = Path(os.environ["LOCALAPPDATA"])
    if current:
        host = local / PACKAGE_ID / "current"
    else:
        product = local / "HMB_GP_Production"
        launcher = (product / "Start-HMB.cmd").read_text(encoding="utf-8-sig")
        profile = re.findall(r'(?i)hosts[\\/](desktop-\d+\.\d+\.\d+-[a-f0-9]{8}-[a-f0-9]{8})[\\/]resources', launcher)
        check(len(profile) == 1, "unexpected_launcher")
        host = product / "hosts" / profile[0]
    python = host / preflight.PYTHON_ROOT / "python.exe"
    check(python.resolve(strict=True) == python, "redirected_sdk")
    metadata = preflight.desktop_distribution(host)
    desktop = metadata["version"]
    site = python.parent / "Lib/site-packages"
    sdk, engine, editor = (preflight.version(site, name) for name in
                           ("griptape_nodes", "griptape_nodes_engine", "griptape_nodes_editor_dist"))
    check(metadata["channel"] == CHANNEL and REVIEWED_DESKTOP_COMPONENTS.get(desktop) == (sdk, engine, editor),
          "unexpected_sdk")
    fingerprint = REVIEWED_DESKTOP_SHA256[desktop]
    fixtures = preflight.inspect_editor_fixtures(host / EDITOR / "assets", preflight.REVIEWED_HOSTS[sdk, editor][1])
    if current:
        package = host.parent / "packages" / f"{PACKAGE_ID}-{desktop}-{CHANNEL}-full.nupkg"
        _verify_package(package, dict(desktop_package_sha256=fingerprint, desktop_metadata_sha256=metadata["metadata_sha256"],
                                      application_sha256={name: preflight.digest(host / name) for name in CORE},
                                      editor_fixture_sha256=fixtures,
                                      sdk_source_sha256=preflight.source_tree_digest(site / "griptape_nodes")))
    else:
        record = json.loads((host / RECEIPT).read_bytes())
        check(host.name.startswith(f"desktop-{desktop}-") and record["package_sha256"] == fingerprint and
              (record["sdk"], record["engine"], record["editor"]) == (sdk, engine, editor), "unexpected_host")
        verified_host(host, record)
    return python, dict(desktop=desktop, sdk=sdk, engine=engine, editor=editor, current_desktop=current)


def sdk_check(folder, samples, mode, *, source=False, current=False):
    from hmb_griptape_update_preflight import runtime_source_digest

    libraries = Path.home() / "Documents/GriptapeNodes/libraries"
    live = BASE if source else libraries / "HMB_GP_Production"
    standard = libraries / "griptape-nodes-library-standard"
    sdk, identity = reviewed_sdk(current)
    target = "source" if source else "installed"
    evidence = runtime_source_digest if source else verify
    before = evidence(live)
    report = dict(**identity, isolation="declarative-sdk-replay",
                  direct_save_execution=False, current_session=False, phases=[])
    report[target] = before
    phases = ("open",) if mode in ("assets", "tabs") else ("open", "reopen")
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
                   HMB_AUDIT_DESKTOP=identity["desktop"],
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
    report[target + "_unchanged"] = evidence(live) == before
    report["passed"] = (report[target + "_unchanged"] and len(report["phases"]) == len(phases)
                        and all(v.get("passed") and not v["code"] for v in report["phases"]))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["layout", "pilot", "functional", "profile", "timing", "tabs", "assets", "candidate", "persist", "picker", "picker_ab"])
    parser.add_argument("--source", action="store_true", help="Exercise the checkout instead of the installed Local library")
    parser.add_argument("--current-desktop", action="store_true", help="Use the official current SDK instead of the private launcher host")
    args = parser.parse_args()
    samples = inputs()
    folder = Path(os.environ["HMB_RUN_TEMP"]).resolve(strict=True)
    check(folder.name.startswith("hmb-qa-") and not (folder / "input").exists(), "requires_private_workspace")
    copies = folder / "input"
    copies.mkdir()
    table = stage(copies, samples)
    report = dict(schema="hmb-declarative-saves/v1", samples=table, mode=args.mode)
    if args.mode != "layout":
        report["sdk"] = sdk_check(folder, list(samples), args.mode, source=args.source, current=args.current_desktop)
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
