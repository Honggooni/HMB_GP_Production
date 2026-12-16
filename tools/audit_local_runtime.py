"""Read-only checkout vs installed HMB audit. Does not start Desktop or run tests.

Run with Python 3.11+ from the repository: python -B tools/audit_local_runtime.py
Exit 1 means installed contents differ from the checkout, 2 means verification failed.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter

if __package__:
    from . import audit_regression_coverage as coverage, package_runtime_release as pack, set_hmb_local_launcher as launcher
else:
    import audit_regression_coverage as coverage
    import package_runtime_release as pack
    import set_hmb_local_launcher as launcher


def audit(library: Path, approvals: Path) -> dict:
    start = perf_counter()
    receipt = launcher.read_receipt(library)
    installed = launcher.check_all_library(library, approvals, receipt)
    descriptor = "griptape-nodes-library.json"
    if json.loads((library / descriptor).read_bytes())["metadata"]["library_version"] != installed:
        raise ValueError("Installed descriptor version does not match its receipt.")
    policies = {}
    for member, project in pack.BUNDLED_PROJECT_POLICIES.items():
        identity = pack.verify_signed_agent_policy_bytes((library / member).read_bytes(), project)
        if member == pack.BUNDLED_AGENT_POLICY_MEMBER and identity != receipt["policy_identity"]:
            raise ValueError("Policy identity does not match its receipt.")
        policies[project] = identity["final_policy_version"]

    owned = {row["path"] for key in launcher.RECEIPT_INVENTORIES for row in receipt[key]}
    expected = set(pack.RUNTIME_INSTALL_FILES) | {
        name for name in pack.DISTRIBUTION_ONLY_FILES if name.startswith(("tools/", "resources/editor/"))
    }
    differences = sorted(owned ^ expected)
    for name in sorted(owned & expected):
        source = pack.ROOT / name
        if not source.is_file() or (pack.parity_normalized_source_data(name, source.read_bytes())
                                    != pack.parity_normalized_source_data(name, (library / name).read_bytes())):
            differences.append(name)
    tests = coverage.validate_registry()
    untracked = subprocess.check_output(
        ["git", "ls-files", "--others", "--exclude-standard", "-z", "--", "resources/tests"],
        cwd=pack.ROOT, encoding="utf-8",
    ).split("\0")
    registered = {"resources/tests/" + row["name"] for row in tests}
    return {
        "local": installed, "checkout_version": pack.RELEASE_VERSION,
        "manifest": receipt["source_manifest_sha256"], "files_verified": len(owned),
        "signed_policies": policies, "source_differences_except_version": differences,
        "registered_tests_not_executed": len(tests),
        "registered_tests_not_tracked": sorted(registered.intersection(untracked)),
        "seconds": round(perf_counter() - start, 3),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, default=Path.home() / "Documents/GriptapeNodes/libraries" / launcher.PRODUCT)
    parser.add_argument("--approvals", type=Path, default=Path(os.environ["LOCALAPPDATA"]) / launcher.PRODUCT / launcher.APPROVALS)
    args = parser.parse_args()
    try:
        report = audit(args.library.absolute(), args.approvals.absolute())
    except (KeyError, TypeError, ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        print(f"Local verification failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(bool(report["source_differences_except_version"]))


if __name__ == "__main__":
    raise SystemExit(main())
