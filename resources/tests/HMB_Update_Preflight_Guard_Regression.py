"""Offline admission failures must never be reported as an approved update."""
from __future__ import annotations

import json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import hmb_griptape_update_preflight as preflight
import check_griptape_upgrade as installed
import hmb_team_desktop_compatibility as team
import publish_team_tag as publisher


class PreflightGuardTests(unittest.TestCase):
    def test_background_assertion_fails_an_otherwise_successful_host_check(self):
        with tempfile.TemporaryDirectory() as temporary:
            log = Path(temporary) / "test.log"
            log.write_text("Exception in thread snapshot:\nTraceback (most recent call last):\n"
                           "AssertionError\nHMB_HOST=PASS\n", encoding="utf-8")
            self.assertEqual(preflight.required_check_outcome(0, log), "unhandled_thread_exception")

    def test_missing_standard_agent_cannot_pass_a_required_host_check(self):
        with tempfile.TemporaryDirectory() as temporary:
            log = Path(temporary) / "test.log"
            log.write_text("HMB_REAL_STANDARD_AGENT_BOUNDARY=SKIP (standard Agent not importable)\n", encoding="utf8")
            self.assertEqual(preflight.required_check_outcome(0, log), "required_coverage_skipped")
            log.write_text("HMB_DESKTOP031_WORKFLOW_ENVELOPE=PASS\n", encoding="utf8")
            self.assertEqual(preflight.required_check_outcome(0, log), 0)
            self.assertEqual(preflight.required_check_outcome(1, log), 1)

    def test_every_registered_node_has_a_mandatory_check(self):
        coverage = preflight.check_inventory()
        descriptor = json.loads((ROOT / "griptape-nodes-library.json").read_bytes())
        self.assertEqual(set(coverage), {node["class_name"] for node in descriptor["nodes"]})
        self.assertEqual(len(preflight.PUBLIC_LIBRARY_NODES), 11)
        self.assertEqual(coverage["HMBImageLoader"], preflight.IMAGE_LOADER_CHECK)
        self.assertIn(preflight.IMAGE_LOADER_CHECK, preflight.BROWSER_CHECKS)

    def test_image_loader_check_cannot_be_removed_from_mandatory_checks(self):
        checks = tuple(name for name in preflight.BROWSER_CHECKS if name != preflight.IMAGE_LOADER_CHECK)
        with mock.patch.object(preflight, "BROWSER_CHECKS", checks):
            with self.assertRaisesRegex(ValueError, "coverage .* incomplete"):
                preflight.check_inventory()

    def test_new_node_is_not_silently_uncovered(self):
        descriptor = json.loads((ROOT / "griptape-nodes-library.json").read_bytes())
        descriptor["nodes"].append({"class_name": "HMBNewLibrary"})
        with mock.patch.object(preflight.json, "loads", return_value=descriptor):
            with self.assertRaisesRegex(ValueError, "coverage differs"):
                preflight.check_inventory()

    def test_missing_duplicate_or_swapped_widget_declarations_block(self):
        descriptor = json.loads((ROOT / "griptape-nodes-library.json").read_bytes())
        widget = next(row for row in descriptor["widgets"] if row["name"] == "HMBVideoPickerCommandBridgeWidget")
        others = [row for row in descriptor["widgets"] if row != widget]
        for broken in (others, [*others, widget, widget], [*others, {**widget, "path": others[0]["path"]}]):
            with self.subTest(entries=len(broken)), mock.patch.object(
                    preflight.json, "loads", return_value={**descriptor, "widgets": broken}):
                with self.assertRaisesRegex(RuntimeError, "widget"):
                    preflight.check_inventory()

    def test_missing_required_check_blocks(self):
        with mock.patch.object(preflight, "BROWSER_CHECKS", (*preflight.BROWSER_CHECKS, "Missing.mjs")):
            with self.assertRaisesRegex(ValueError, "Missing mandatory"):
                preflight.check_inventory()

    def test_duplicate_check_cannot_inflate_pass_count(self):
        with mock.patch.object(preflight, "CHECKS", (*preflight.CHECKS, preflight.CHECKS[0])):
            with self.assertRaisesRegex(ValueError, "duplicate"):
                preflight.check_inventory()

    def test_unreviewed_sdk_stops_before_tests_and_never_activates(self):
        with tempfile.TemporaryDirectory(prefix="hmb-update-guard-") as temporary:
            output = Path(temporary)
            with mock.patch.object(preflight, "version", side_effect=["0.105.0", "0.130.0"]), \
                    mock.patch.object(preflight.subprocess, "run", side_effect=AssertionError("Must not execute")):
                self.assertEqual(preflight.run(output / "candidate", output / "standard", output, "node"), 1)
            result = json.loads((output / "upgrade-check.json").read_bytes())
            self.assertEqual(result["status"], "BLOCKED")
            self.assertEqual(result["checks"], {})
            self.assertFalse(result["activation_approved"])
            self.assertFalse(result["desktop_interaction_checked"])
            self.assertFalse(result["release_ready"])
            self.assertEqual(result["check_counts"], {
                "required": len(result["mandatory_checks"]), "passed": 0, "failed": 0,
                "not_run": len(result["mandatory_checks"]),
            })
            self.assertIn(preflight.HEADER_CHECK, result["mandatory_checks"])
            self.assertIn("0.105.0/0.130.0", result["error"])

    def test_same_desktop_versions_cannot_hide_an_unreviewed_engine(self):
        with tempfile.TemporaryDirectory(prefix="hmb-update-engine-") as temporary:
            output = Path(temporary)
            with (mock.patch.object(preflight, "version", side_effect=["0.110.0", "0.135.0", "0.117.0"]),
                  mock.patch.object(preflight, "inspect_editor_fixtures", side_effect=AssertionError("Wrong engine")),
                  mock.patch.object(preflight.subprocess, "run", side_effect=AssertionError("Must not execute"))):
                self.assertEqual(preflight.run(output / "candidate", output / "standard", output, "node"), 1)
            result = json.loads((output / "upgrade-check.json").read_bytes())
            self.assertEqual(result["status"], "BLOCKED")
            self.assertEqual(result["checks"], {})
            self.assertFalse(result["activation_approved"])
            self.assertIn("Unreviewed Griptape Nodes engine: 0.117.0", result["error"])

    def test_retired_or_crossed_desktop_blocks_before_editor_build(self):
        self.assertEqual(set(preflight.REVIEWED_HOSTS), {("0.110.0", "0.135.0"), ("0.111.0", "0.136.0")})
        for desktop, sdk, editor, engine in [
            ("0.32.0", "0.107.0", "0.133.0", "0.115.0"),
            ("0.33.0", "0.109.0", "0.135.0", "0.117.0"),
            ("0.33.0", "0.110.0", "0.135.0", "0.119.0"),
            ("0.34.0", "0.111.0", "0.136.0", "0.121.0"),
            ("0.35.0", "0.110.0", "0.135.0", "0.119.0"),
            ("0.35.0", "0.111.0", "0.135.0", "0.121.0"),
        ]:
            metadata = {"version": desktop, "channel": team.CHANNEL}
            with (self.subTest(desktop=desktop, sdk=sdk),
                  mock.patch.object(preflight, "version", side_effect=[sdk, editor, engine]),
                  mock.patch.object(preflight, "desktop_distribution", return_value=metadata),
                  mock.patch.object(preflight, "inspect_editor_fixtures", side_effect=AssertionError("Unapproved")),
                  self.assertRaisesRegex(ValueError, "Unreviewed|Unsupported Desktop")):
                preflight.inspect_candidate(Path("candidate"))

    def test_reviewed_editors_keep_workflow_scoped_checks_mandatory(self):
        for editor in ("0.135.0", "0.136.0"):
            with self.subTest(editor=editor), tempfile.TemporaryDirectory(prefix="hmb-update-workflow-") as temporary:
                output = Path(temporary)
                with (mock.patch.object(preflight, "inspect_candidate", return_value={"editor": editor}),
                      mock.patch.object(preflight, "product_digest", side_effect=ValueError("Stop after admission"))):
                    self.assertEqual(preflight.run(output / "candidate", output / "standard", output, "node"), 1)
                result = json.loads((output / "upgrade-check.json").read_bytes())
                required = set(result["mandatory_checks"])
                self.assertTrue(required.issuperset(name for name, _ in preflight.WORKFLOW_SCOPED_CHECKS))
                self.assertTrue(required.issuperset(preflight.WORKFLOW_SCOPED_BROWSER_CHECKS))

    def test_same_entry_bundle_cannot_hide_a_changed_editor_dependency(self):
        with tempfile.TemporaryDirectory(prefix="hmb-editor-fixture-") as temporary:
            assets = Path(temporary)
            stock = assets / preflight.STOCK_EDITOR_ASSET
            react = assets / "react-Cwox1F5v.js"
            stock.write_bytes(b"fixture entry")
            react.write_bytes(b"fixture react")
            fixtures = {path.name: preflight.digest(path) for path in (stock, react)}
            with mock.patch.object(preflight, "EDITOR_0130_FIXTURES", fixtures):
                self.assertEqual(preflight.inspect_editor_fixtures(assets), fixtures)
                react.write_bytes(b"changed fixture react")
                with self.assertRaisesRegex(ValueError, "react-Cwox1F5v"):
                    preflight.inspect_editor_fixtures(assets)

    def test_old_header_receipt_cannot_validate_new_overlay(self):
        with tempfile.TemporaryDirectory(prefix="hmb-header-proof-") as temporary:
            proof = Path(temporary) / "header-0130.json"
            report = {"passed": True, "editor_source_sha256": preflight.STOCK_SHA256,
                      "header_sha256": "candidate-one", "integrated_headers": 11}
            proof.write_text(json.dumps(report), encoding="utf-8")
            preflight.validate_header_evidence(proof, "candidate-one")
            with self.assertRaisesRegex(ValueError, "header evidence"):
                preflight.validate_header_evidence(proof, "candidate-two")
            proof.write_text(json.dumps({**report, "integrated_headers": len(preflight.LIBRARY_CHECKS)}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "header evidence"):
                preflight.validate_header_evidence(proof, "candidate-one")

    def test_legacy_deletion_receipt_cannot_validate_editor_0130(self):
        with tempfile.TemporaryDirectory(prefix="hmb-deletion-proof-") as temporary:
            proof = Path(temporary) / "native-safety.json"
            report = {"schema": "hmb-native-stock-deletion-safety/v1", "passed": True,
                      "editor_source_sha256": "legacy", "paid_calls": 0, "live_app_calls": 0,
                      "external_requests": 0, "cases": ["editor_0130_link_identity_and_checked_deletion"]}
            proof.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "deletion safety evidence"):
                preflight.validate_deletion_evidence(proof)
            report["editor_source_sha256"] = preflight.STOCK_SHA256
            proof.write_text(json.dumps(report), encoding="utf-8")
            preflight.validate_deletion_evidence(proof)

    def test_wheel_receipt_must_cover_current_widgets_and_behaviors(self):
        with tempfile.TemporaryDirectory(prefix="hmb-wheel-proof-") as temporary:
            proof = Path(temporary) / "wheel.json"
            fields = {"only_selected": True, "middle_pan": True, "selected_viewport_outline_without_reflow": True,
                      "unmount_releases_outline": True, "four_edges_visible_in_pixels": True}
            names = {name: preflight.WIDGET_FILES[name] for name in preflight.WHEEL_WIDGETS}
            self.assertEqual(len(names), len(preflight.PUBLIC_LIBRARY_NODES))
            self.assertNotIn("HMBImageLoaderWidget", names)
            hashes = {path: preflight.digest(ROOT / path) for path in names.values()}
            cases = {name: dict(fields) for name in names}
            cases["HMBImageAssetLibraryWidget"]["refresh_keeps_same_grid_only"] = True
            cases["HMBPromptLibraryScopedBindingWidget"]["prompt_wheel_over_select_scrolls_table_with_value_preserved"] = True
            report = {"passed": True, "editor_sha256": "stock", "widget_sha256": hashes, "cases": cases,
                      "errors": [], "paid_calls": 0, "external_requests": 0}
            proof.write_text(json.dumps(report))
            preflight.validate_wheel_evidence(proof, "stock")
            name, path = next(iter(names.items()))
            for overrides in (
                {"cases": {key: value for key, value in cases.items() if key != name}},
                {"cases": {**cases, name: {**fields, "middle_pan": False}}},
                {"widget_sha256": {**hashes, path: "prior build"}},
                {"external_requests": 1},
            ):
                with self.subTest(fields=list(overrides)):
                    proof.write_text(json.dumps({**report, **overrides}))
                    with self.assertRaisesRegex(ValueError, "Wheel evidence"):
                        preflight.validate_wheel_evidence(proof, "stock")

    def test_same_version_source_change_is_detected(self):
        with tempfile.TemporaryDirectory(prefix="hmb-update-source-") as temporary:
            root = Path(temporary)
            source = root / "api.py"
            source.write_text("def bind(workflow): pass\n", encoding="utf-8")
            before = preflight.source_tree_digest(root)
            cache = root / "__pycache__"
            cache.mkdir()
            (cache / "noise.py").write_text("ignored", encoding="utf-8")
            self.assertEqual(preflight.source_tree_digest(root), before)
            source.write_text("def bind(workflow, owner): pass\n", encoding="utf-8")
            self.assertNotEqual(preflight.source_tree_digest(root), before)

    def test_desktop_distribution_reports_griptape_version_and_channel(self):
        with tempfile.TemporaryDirectory() as temporary:
            candidate = Path(temporary)
            metadata = candidate / "sq.version"
            valid = ('<package xmlns="http://schemas.microsoft.com/packaging/2010/07/nuspec.xsd">'
                     '<metadata><id>ai.griptape.nodes.desktop</id><version>0.34.0</version>'
                     '<channel>win-x64-stable</channel></metadata></package>')
            metadata.write_text(valid, encoding="utf-8")
            self.assertEqual(preflight.desktop_distribution(candidate), {
                "version": "0.34.0", "channel": "win-x64-stable", "metadata_sha256": preflight.digest(metadata),
            })
            metadata.write_text(valid.replace("ai.griptape.nodes.desktop", "other.desktop"), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "does not identify Griptape"):
                preflight.desktop_distribution(candidate)

    def test_desktop_evidence_requires_exact_new_host_and_all_observed_interactions(self):
        scope = {"sdk": "0.111.0", "standard": {"version": "0.92.0"}, "hmb_source_sha256": "new",
                 "hmb_runtime_source_sha256": "runtime"}
        checks = dict.fromkeys(preflight.DESKTOP_SMOKE_CHECKS, True)
        nodes = list(preflight.LIBRARY_CHECKS)
        widgets = [name for name in preflight.WIDGET_FILES if "BridgeWidget" not in name]
        valid = {"schema": preflight.DESKTOP_SMOKE_SCHEMA, "scope": scope, "checks": checks,
                 "registered_node_types": nodes, "tested_widgets": widgets, "paid_calls": 0,
                 "installation": {"mode": "all", "manifest_sha256": "1" * 64, "runtime_source_sha256": "runtime"}}
        with tempfile.TemporaryDirectory() as temporary:
            proof = Path(temporary) / "desktop-smoke.json"
            proof.write_text(json.dumps(valid))
            preflight.validate_desktop_evidence(proof, scope)
            cases = (
                {"scope": {**scope, "standard": {"version": "0.91.1"}}},
                {"scope": {**scope, "hmb_source_sha256": "previous install"}},
                {"checks": {**checks, "workflow_saved_closed_reopened": False}},
                {"registered_node_types": [name for name in nodes if name != "HMBImageLoader"]},
                {"tested_widgets": [name for name in widgets if name != "HMBImageLoaderWidget"]},
                {"tested_widgets": widgets + [1]},
                {"paid_calls": 1},
                {"installation": {**valid["installation"], "runtime_source_sha256": "previous install"}},
            )
            for changes in cases:
                with self.subTest(changes=changes):
                    proof.write_text(json.dumps({**valid, **changes}))
                    with self.assertRaisesRegex(ValueError, "Desktop smoke evidence"):
                        preflight.validate_desktop_evidence(proof, scope)

    def test_installed_check_refuses_a_different_desktop_interpreter_before_tests(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            with mock.patch.object(installed, "inspect_candidate", side_effect=AssertionError("Tests must not run")):
                report = installed.inspect_installed(directory / "other-desktop", directory / "standard", directory)
            self.assertEqual(report["status"], "BLOCKED")
            self.assertIn("bundled Python", report["error"])
            self.assertEqual(report["sdk_checks"], {})
            self.assertFalse(report["desktop_interaction_checked"])
            self.assertFalse(report["release_ready"])

    def test_test_environment_does_not_inherit_user_tokens(self):
        with tempfile.TemporaryDirectory(prefix="hmb-update-env-") as temporary:
            root = Path(temporary)
            with mock.patch.dict(preflight.os.environ, {
                "OPENAI_API_KEY": "secret", "HMB_BROKER_TOKEN": "secret",
                "HMB_STANDARD_LIBRARY_ROOT": "wrong standard fixture",
            }):
                env = preflight.isolated_environment(root, root / "standard", root / "editor")
            self.assertNotIn("OPENAI_API_KEY", env)
            self.assertNotIn("HMB_BROKER_TOKEN", env)
            self.assertEqual(env["HMB_STANDARD_LIBRARY_ROOT"], str(root / "standard"))
            self.assertEqual(env["PYTHONDONTWRITEBYTECODE"], "1")
            for key in ("APPDATA", "LOCALAPPDATA", "HOME", "GTN_CONFIG_WORKSPACE_DIRECTORY"):
                self.assertTrue(Path(env[key]).is_relative_to(root))

    def test_empty_runtime_source_cannot_pass_identity(self):
        with tempfile.TemporaryDirectory(prefix="hmb-update-empty-") as temporary:
            with self.assertRaisesRegex(ValueError, "No runtime source"):
                preflight.source_tree_digest(Path(temporary))

    def test_team_approval_requires_the_pinned_pair_and_local_cap(self):
        def profile(desktop, sdk, editor, digit):
            engine, fixtures = preflight.REVIEWED_HOSTS[sdk, editor]
            return {"desktop_version": desktop, "desktop_metadata_sha256": digit * 64,
                    "desktop_package_sha256": digit * 64, "application_sha256": dict.fromkeys(team.CORE, digit * 64),
                    "sdk": sdk, "sdk_source_sha256": digit * 64,
                    "engine": engine, "editor": editor, "editor_fixture_sha256": fixtures,
                    "overlay_sha256": digit * 64, "preflight_sha256": digit * 64, "desktop_evidence_sha256": digit * 64}

        valid = {"schema": team.SCHEMA, "channel": team.CHANNEL, "max_team_desktop_version": "0.35.0",
                 "standard": {"version": "0.92.0", "manifest_sha256": "d" * 64, "source_sha256": "e" * 64},
                 "release": {"team_commit": "c" * 40, "team_version": "1.0.37", "local_version": "1.0.38",
                             "team_manifest_sha256": "1" * 64, "team_runtime_fingerprint_sha256": "2" * 64,
                             "local_manifest_sha256": "3" * 64, "local_runtime_fingerprint_sha256": "4" * 64,
                             "runtime_source_sha256": "5" * 64},
                 "profiles": {"previous_stable": profile("0.34.0", "0.110.0", "0.135.0", "a"),
                              "candidate_latest": profile("0.35.0", "0.111.0", "0.136.0", "b")}}
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "approval.json"

            def write(value):
                raw = json.dumps(value).encode("utf-8")
                path.write_bytes(raw)
                return sha256(raw).hexdigest()

            pin = write(valid)
            self.assertEqual(team.load_team_compatibility(path, pin), valid)
            with self.assertRaisesRegex(ValueError, "administrator's pin"):
                team.load_team_compatibility(path, "0" * 64)
            invalid = [
                {**valid, "profiles": {"candidate_latest": valid["profiles"]["candidate_latest"]}},
                {**valid, "max_team_desktop_version": "0.36.0"},
                {**valid, "release": {**valid["release"], "local_version": "1.0.40"}},
                {**valid, "release": {**valid["release"], "team_commit": "dirty"}},
            ]
            for name, overrides in [
                ("previous_stable", {"desktop_version": "0.33.0"}),
                ("candidate_latest", {"sdk": "0.110.0", "engine": "0.119.0", "editor": "0.135.0",
                                      "editor_fixture_sha256": preflight.EDITOR_1350_FIXTURES}),
            ]:
                mismatch = deepcopy(valid)
                mismatch["profiles"][name].update(overrides)
                invalid.append(mismatch)
            copied = deepcopy(valid)
            copied["profiles"]["candidate_latest"]["desktop_evidence_sha256"] = "a" * 64
            invalid.append(copied)
            without_sdk_digest = deepcopy(valid)
            del without_sdk_digest["profiles"]["candidate_latest"]["sdk_source_sha256"]
            invalid.append(without_sdk_digest)
            for value in invalid:
                with self.subTest(value=value), self.assertRaises(ValueError):
                    team.load_team_compatibility(path, write(value))

    def test_team_profile_cannot_promote_an_incomplete_preflight_even_with_desktop_smoke(self):
        standard = {"version": "0.92.0", "manifest_sha256": "e" * 64, "source_sha256": "f" * 64}
        identity = {"desktop": {"version": "0.35.0", "channel": team.CHANNEL, "metadata_sha256": "a" * 64},
                    "files_sha256": dict.fromkeys(team.CORE, "b" * 64), "sdk": "0.111.0", "engine": "0.121.0",
                    "editor": "0.136.0", "sdk_source_sha256": "c" * 64,
                    "editor_fixture_sha256": preflight.EDITOR_1360_FIXTURES, "compiled_overlay_sha256": "d" * 64}
        scope = preflight.desktop_evidence_scope(identity, standard, "7" * 64, "8" * 64)
        record = {"status": "DESKTOP_CHECKS_PASSED", "desktop_interaction_checked": True,
                  "activation_approved": False, "release_ready": True, "identity": identity,
                  "desktop_evidence_scope": scope, "standard": standard, "hmb_source_sha256": "7" * 64,
                  "hmb_runtime_source_sha256": "8" * 64,
                  "checks": dict.fromkeys(team._mandatory_checks("0.136.0"), 0)}
        with tempfile.TemporaryDirectory() as temporary:
            report = Path(temporary) / "preflight.json"
            smoke = Path(temporary) / "smoke.json"
            archive = Path(temporary) / "desktop.nupkg"
            evidence = {"schema": preflight.DESKTOP_SMOKE_SCHEMA, "scope": scope,
                        "checks": dict.fromkeys(preflight.DESKTOP_SMOKE_CHECKS, True),
                        "registered_node_types": list(preflight.LIBRARY_CHECKS), "tested_widgets": list(preflight.DESKTOP_WIDGETS),
                        "paid_calls": 0, "installation": {"mode": "all", "manifest_sha256": "9" * 64,
                                                          "runtime_source_sha256": "8" * 64}}
            raw_smoke = json.dumps(evidence).encode("utf-8")
            smoke.write_bytes(raw_smoke)
            record["desktop_evidence_sha256"] = sha256(raw_smoke).hexdigest()
            official = ("0.35.0", "a" * 64)
            args = (report, smoke, archive, official, standard, "7" * 64, "8" * 64, "9" * 64)
            with mock.patch.object(team, "_verify_package") as verify:
                report.write_text(json.dumps(record))
                profile = team.verified_profile(*args)
                self.assertEqual(profile["desktop_version"], "0.35.0")
                self.assertEqual(profile["sdk_source_sha256"], scope["sdk_source_sha256"])
                verify.assert_called_once()
                verify.reset_mock()
                for overrides in (
                    {"status": "AUTOMATED_CHECKS_PASSED"},
                    {"hmb_runtime_source_sha256": "0" * 64},
                    {"identity": {**identity, "sdk_source_sha256": "0" * 64}},
                    {"checks": {**record["checks"], preflight.IMAGE_LOADER_CHECK: 1}},
                    {"checks": {key: value for key, value in record["checks"].items()
                                if key != preflight.IMAGE_LOADER_CHECK}},
                    {"desktop_evidence_sha256": "0" * 64},
                ):
                    report.write_text(json.dumps({**record, **overrides}))
                    with self.assertRaises(ValueError):
                        team.verified_profile(*args)
                verify.assert_not_called()

    def test_team_stable_pair_preserves_local_cap_and_verifies_official_members(self):
        def package(version, digest, kind="Full"):
            return {"Type": kind, "Version": version, "PackageId": team.PACKAGE_ID,
                    "FileName": f"{team.PACKAGE_ID}-{version}-{team.CHANNEL}-full.nupkg", "SHA256": digest}

        items = [package("0.35.0", "B" * 64), package("0.33.0", "c" * 64),
                 package("0.34.0", "a" * 64), package("0.36.0", "d" * 64), package("0.35.0", "e" * 64, "Delta")]
        self.assertEqual(team.stable_pair({"Assets": items}, "0.34.0", "0.35.0"),
                         (("0.34.0", "a" * 64), ("0.35.0", "b" * 64)))
        with self.assertRaisesRegex(ValueError, "supported"):
            team.stable_pair({"Assets": items}, "0.33.0", "0.35.0")
        with self.assertRaisesRegex(ValueError, "conflicting"):
            team.stable_pair({"Assets": items + [package("0.35.0", "d" * 64)]}, "0.34.0", "0.35.0")
        with self.assertRaisesRegex(ValueError, "both selected"):
            team.stable_pair({"Assets": items[1:]}, "0.34.0", "0.35.0")
        with tempfile.TemporaryDirectory() as temporary:
            archive = Path(temporary) / "desktop.nupkg"
            sdk_prefix = f"lib/app/{team.PYTHON_ROOT.as_posix()}/Lib/site-packages/griptape_nodes"
            sdk_digest = sha256(b"reviewed SDK source").hexdigest()
            with ZipFile(archive, "w") as package_zip:
                package_zip.writestr("lib/app/sq.version", b"official metadata")
                package_zip.writestr("lib/app/griptape-nodes-desktop.exe", b"reviewed executable")
                package_zip.writestr(f"{sdk_prefix}/sdk.py", b"reviewed SDK source")
                package_zip.writestr(f"{sdk_prefix}/__pycache__/ignored.py", b"ignored cache")
            profile = {"desktop_package_sha256": sha256(archive.read_bytes()).hexdigest(),
                       "desktop_metadata_sha256": sha256(b"official metadata").hexdigest(),
                       "application_sha256": {"griptape-nodes-desktop.exe": sha256(b"reviewed executable").hexdigest()},
                       "sdk_source_sha256": preflight.source_inventory_digest([("sdk.py", sdk_digest)]),
                       "editor_fixture_sha256": {}}
            team._verify_package(archive, profile)
            with self.assertRaisesRegex(ValueError, "does not belong"):
                team._verify_package(archive, {**profile, "desktop_metadata_sha256": "0" * 64})
            with self.assertRaisesRegex(ValueError, "official Stable feed"):
                team._verify_package(archive, {**profile, "desktop_package_sha256": "0" * 64})
            with self.assertRaisesRegex(ValueError, "SDK sources do not match"):
                team._verify_package(archive, {**profile, "sdk_source_sha256": "0" * 64})


class TeamPublicationGuardTests(unittest.TestCase):
    @staticmethod
    def _job(name, *steps):
        return {"name": name, "conclusion": "success",
                "steps": [{"name": step, "conclusion": "success"} for step in steps]}

    def test_parallel_release_checks_require_both_suites_and_their_own_receipts(self):
        jobs = [
            self._job(publisher.WIDGET_JOB, publisher.WIDGET_STEP, publisher.RECEIPT_STEP),
            self._job(publisher.PYTHON_JOB, *publisher.PYTHON_STEPS, publisher.RECEIPT_STEP),
            self._job(publisher.WINDOWS_JOB, "Require both Windows regression suites"),
        ]
        publisher.require_windows_checks(jobs)
        for idx, job in enumerate(jobs):
            with self.subTest(job=job["name"]):
                with self.assertRaises(ValueError):
                    publisher.require_windows_checks(jobs[:idx] + jobs[idx + 1:])
                with self.assertRaises(ValueError):
                    publisher.require_windows_checks([*jobs, job])
                for status in ("failure", "skipped", "cancelled"):
                    partial = deepcopy(jobs)
                    partial[idx]["conclusion"] = status
                    with self.assertRaises(ValueError):
                        publisher.require_windows_checks(partial)
                for step in range(len(job["steps"])):
                    partial = deepcopy(jobs)
                    partial[idx]["steps"][step]["conclusion"] = "skipped"
                    with self.assertRaises(ValueError):
                        publisher.require_windows_checks(partial)

    def test_previous_single_job_runs_still_need_both_suites_and_package_checks(self):
        prior = self._job(publisher.WINDOWS_JOB, publisher.WIDGET_STEP, *publisher.PYTHON_STEPS)
        publisher.require_windows_checks([prior])
        with self.assertRaises(ValueError):
            publisher.require_windows_checks([prior, self._job(publisher.WIDGET_JOB)])
        prior["steps"].pop(0)
        with self.assertRaises(ValueError):
            publisher.require_windows_checks([prior])

    def test_team_push_requires_approval_for_the_exact_commit_before_remote_access(self):
        commit = "a" * 40
        approval = Path("approved-desktop-pair.json")
        digest = "d" * 64
        with (mock.patch.object(publisher, "run", return_value=commit) as git,
              mock.patch.object(publisher, "load_team_compatibility", return_value={
                  "release": {"team_commit": "b" * 40, "team_version": "1.0.39"}}) as read,
              mock.patch.object(publisher, "remote_refs") as remote):
            with self.assertRaisesRegex(ValueError, "requires the Local Desktop approval"):
                publisher.publish("1.0.39", push=True)
            with self.assertRaisesRegex(ValueError, "different Team Git commit"):
                publisher.publish("1.0.39", push=True, desktop_approval=approval, desktop_approval_sha256=digest)
        read.assert_called_once_with(approval, digest)
        remote.assert_not_called()
        self.assertEqual(git.call_args_list, [mock.call("git", "rev-parse", "HEAD")] * 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
