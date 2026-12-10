"""Prepare regression fixtures from an already verified wheel or Desktop package."""
import argparse
from hashlib import sha256
from pathlib import Path
from shutil import copyfileobj
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from hmb_griptape_update_preflight import REVIEWED_HOSTS, build, inspect_editor_fixtures, version as distribution_version
from restore_rodong_local_editor import editor_profile


def extract_tree(archive: ZipFile, prefix: str, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=False)
    directory = target.resolve()
    for member in archive.infolist():
        if member.filename.startswith(prefix) and not member.is_dir():
            dest = (directory / member.filename[len(prefix):]).resolve()
            if not dest.is_relative_to(directory):
                raise ValueError("Invalid regression fixture member")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as source, dest.open("xb") as output:
                copyfileobj(source, output)


def prepare(wheel: Path, target: Path, version: str, bundle: str, *, engine_output: Path | None = None) -> None:
    prefix = "griptape_nodes_editor_dist/editor/"
    engine_prefix = "lib/app/resources/engine-bundle/"
    if wheel.suffix == ".nupkg":
        prefix = engine_prefix + "python/Lib/site-packages/" + prefix
    elif engine_output is not None:
        raise ValueError("The Windows editor wheel does not contain an engine")
    with ZipFile(wheel) as archive:
        extract_tree(archive, prefix, target)
        if engine_output is not None:
            extract_tree(archive, engine_prefix, engine_output)
    fixtures = next(files for (_, editor), (_, files) in REVIEWED_HOSTS.items() if editor == version)
    inspect_editor_fixtures(target / "assets", fixtures)
    entry = (target / "index-editor.html").read_bytes()
    profile = editor_profile(entry)
    if bundle != profile.bundle or sha256(entry).hexdigest() != profile.entry_digest:
        raise ValueError("Wheel entry and requested bundle disagree")
    candidate = build((target / "assets" / bundle).read_bytes())
    if sha256(candidate).hexdigest() != profile.overlay_digest:
        raise ValueError("Compiled overlay differs from the packaged profile")
    (target / "overlay.js").write_bytes(candidate)
    if engine_output is not None:
        python = engine_output / "python/python.exe"
        site = python.parent / "Lib/site-packages"
        sdk = distribution_version(site, "griptape_nodes")
        engine = distribution_version(site, "griptape_nodes_engine")
        editor = distribution_version(site, "griptape_nodes_editor_dist")
        reviewed = REVIEWED_HOSTS.get((sdk, editor))
        if not python.is_file() or editor != version or reviewed is None or engine != reviewed[0]:
            raise ValueError(f"Unreviewed packaged SDK/engine/editor: {sdk}/{engine}/{editor}")
        print(f"Prepared packaged SDK {sdk}, engine {engine}, editor {editor}: {python}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("version")
    parser.add_argument("bundle")
    parser.add_argument("--engine-output", type=Path)
    args = parser.parse_args()
    prepare(args.wheel, args.target, args.version, args.bundle, engine_output=args.engine_output)
