"""Verify the adjacent Team and Local release pair from a loose Local install."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from package_runtime_release import (
    RELEASE_MANIFEST_PATH,
    canonical_source_fingerprint,
    digest,
    make_release_records,
    release_label_for_version,
    release_version_parts,
    validate_release_inventory,
    validate_sources,
)
from set_hmb_local_launcher import check_manifest_install, manifest_selection, read_receipt


VERSION_FILES = {"griptape-nodes-library.json": 1, "SBOM.spdx.json": 3}


def source_pair() -> tuple[dict[str, Any], list[dict[str, Any]], bytes]:
    team_version, team_sources = validate_sources()
    major, minor, patch = release_version_parts(team_version)
    if patch % 2 != 1:
        raise RuntimeError("Team releases require an odd technical patch version.")
    local_version = f"{major}.{minor}.{patch + 1}"
    team_version_bytes = team_version.encode("ascii")
    local_sources = []
    for row in team_sources:
        count = VERSION_FILES.get(row["path"])
        if count is None:
            local_sources.append(row)
            continue
        data = row["data"]
        if data.count(team_version_bytes) != count:
            raise RuntimeError(f"Unexpected release metadata version layout: {row['path']}")
        local_data = data.replace(team_version_bytes, local_version.encode("ascii"))
        local_sources.append({**row, "data": local_data, "bytes": len(local_data), "sha256": digest(local_data)})

    fingerprint = canonical_source_fingerprint(team_sources)
    if canonical_source_fingerprint(local_sources) != fingerprint:
        raise RuntimeError("Team and Local source release behaviors differ.")
    local_records = make_release_records(local_version, local_sources)
    validate_release_inventory(local_version, local_records)
    manifest_row = next(row for row in local_records if row["path"] == RELEASE_MANIFEST_PATH)
    manifest_bytes = manifest_row["data"]
    manifest = json.loads(manifest_bytes)
    proof = {
        "schema": "hmb-source-release-pair-parity",
        "version": 1,
        "canonical_source_sha256": fingerprint,
        "team_release_label": release_label_for_version(team_version),
        "team_version": team_version,
        "local_release_label": release_label_for_version(local_version),
        "local_version": local_version,
        "local_manifest_sha256": manifest_row["sha256"],
        "local_runtime_fingerprint_sha256": manifest["runtime_fingerprint_sha256"],
    }
    return proof, local_records, manifest_bytes


def verify_local_install(
    local_source: Path,
    installed_library: Path,
    proof: dict[str, Any],
    local_records: list[dict[str, Any]],
    manifest_bytes: bytes,
) -> None:
    for row in local_records:
        path = local_source / row["path"]
        if path.resolve(strict=True) != path or path.read_bytes() != row["data"]:
            raise RuntimeError(f"Local release source has changed: {row['path']}")

    receipt = read_receipt(installed_library)
    manifest = json.loads(manifest_bytes)
    if (
        receipt.get("source_kind") != "loose_release_directory"
        or receipt.get("runtime_fingerprint_sha256") != proof["local_runtime_fingerprint_sha256"]
        or receipt.get("build_fingerprint_sha256") != manifest["build_fingerprint_sha256"]
        or receipt.get("policy_identity") != manifest["policy_identity"]
    ):
        raise RuntimeError("The Local install receipt differs from the loose release source.")
    check_manifest_install(manifest_selection(manifest_bytes, installed_library), receipt)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proof", required=True, type=Path)
    parser.add_argument("--write-proof", action="store_true")
    parser.add_argument("--local-source", type=Path)
    parser.add_argument("--installed-library", type=Path)
    args = parser.parse_args()
    if args.write_proof and (args.local_source is None or args.installed_library is None):
        parser.error("--write-proof requires --local-source and --installed-library")
    if not args.write_proof and (args.local_source is not None or args.installed_library is not None):
        parser.error("Local paths require --write-proof")

    proof, local_records, manifest_bytes = source_pair()
    if args.write_proof:
        verify_local_install(
            args.local_source.absolute(), args.installed_library.absolute(), proof, local_records, manifest_bytes,
        )
        args.proof.write_text(json.dumps(proof, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    else:
        actual = json.loads(args.proof.read_text(encoding="utf-8"))
        if actual != proof:
            raise RuntimeError("The Team source and approved installed Local parity proof differ.")

    print(json.dumps(proof, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
