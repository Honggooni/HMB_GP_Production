"""Run one local QA or install job with disposable HMB_RUN_TEMP storage."""
from __future__ import annotations

import subprocess
import sys

from audit_regression_coverage import run_workspace


def main(command: list[str]) -> int:
    maya_sdk = command[:1] == ["--maya-sdk"]
    if maya_sdk:
        command = command[1:]
    if not command or command[0] in {"-h", "--help"}:
        print("Usage: python -B tools/run_hmb_task.py [--maya-sdk] COMMAND [ARGS ...]\n"
              "Save temporary copies under HMB_RUN_TEMP. Keep backups and final receipts outside it.")
        return 0 if command else 2
    code = None
    try:
        with run_workspace(maya_sdk=maya_sdk) as (_, env):
            code = subprocess.run(command, env=env, check=False).returncode
    except OSError as exc:
        if not code:
            raise
        # Preserve both the original nonzero exit and a subsequent cleanup error.
        print(f"QA cleanup failed after child exit {code}: {exc}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
