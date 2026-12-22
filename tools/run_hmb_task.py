"""Run one local QA or install job with disposable HMB_RUN_TEMP storage."""
from __future__ import annotations

import subprocess
import sys

from audit_regression_coverage import run_workspace


def main(command: list[str]) -> int:
    if not command or command[0] in {"-h", "--help"}:
        print("Usage: python -B tools/run_hmb_task.py COMMAND [ARGS ...]\n"
              "Save temporary copies under HMB_RUN_TEMP. Keep backups and final receipts outside it.")
        return 0 if command else 2
    with run_workspace() as (_, env):
        return subprocess.run(command, env=env, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
