"""Small real-Blender regression for the Picker's private .blend worker."""

from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from PIL import Image, ImageStat


ROOT = Path(__file__).resolve().parents[2]
WORKER = ROOT / "resources" / "blender" / "HMB_Blender_Background_Preview.py"
CATALOG = ROOT / "resources" / "picker" / "HMB_Marker_Catalog.json"
V5_CATALOG = Path(__file__).parent / "fixtures" / "marker_catalog_v5.json"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe")


def blender_binary():
    override = os.environ.get("HMB_BLENDER_EXE", "")
    return Path(override) if override else DEFAULT_BLENDER


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class BlenderPaletteGraphRegression(unittest.TestCase):
    def test_original_color_bindings_are_explicit_solid_and_hierarchical(self):
        with patch.dict("sys.modules", {"bpy": MagicMock(), "bpy_extras.object_utils": MagicMock(), "mathutils": MagicMock()}):
            worker = runpy.run_path(str(WORKER))
        _, markers = worker["_catalog"]({"marker_catalog_path": str(CATALOG)})
        parent = SimpleNamespace(name="Group", type="EMPTY", parent=None)
        objects = {"|Group": parent}
        for name in ("Left", "Right", "Other"):
            obj = SimpleNamespace(name=name, type="MESH", parent=None if name == "Other" else parent)
            objects[worker["_object_path"](obj)] = obj
        rows = [{"full_dag_path": "|Group", "color": "Red"}, {"full_dag_path": "|Group|Right", "color": "Green"}]
        resolve = worker["_bindings"]
        self.assertEqual(resolve({"bindings": rows}, objects, markers, original=True), [])
        colors = resolve({"original_color_bindings": rows}, objects, markers, original=True)
        visible = worker["_visible_geometry"]
        with patch.dict(visible.__globals__, {"_visible": lambda obj: True}):
            active = visible(colors, objects, whole_scene=True)
        self.assertEqual(active["|Group|Left"]["color"], "Red")
        self.assertEqual(active["|Group|Right"]["color"], "Green")
        self.assertEqual(active["|Other"], {})
        objects["|Group|RightTwo"] = SimpleNamespace(name="RightTwo", type="MESH", parent=parent)
        objects["|Group|Right|Tip"] = SimpleNamespace(name="Tip", type="MESH", parent=objects["|Group|Right"])
        tip = {"full_dag_path": "|Group|Right|Tip", "color": "Green"}
        solid = dict(rows[0], excluded_pattern_paths=["|Group|Right"])
        mixed = {"original_color_bindings": [tip, solid],
                 "bindings": [rows[0], dict(rows[1], color="Floor Grid"), tip]}
        with patch.dict(visible.__globals__, {"_visible": lambda obj: True}):
            original = visible(resolve(mixed, objects, markers, original=True), objects, whole_scene=True)
            mask = visible(resolve(mixed, objects, markers), objects, whole_scene=False)
        self.assertEqual(original["|Group|Right"], {})
        self.assertEqual(mask["|Group|Right"]["color"], "Floor Grid")
        for active in (original, mask):
            self.assertEqual(active["|Group|Left"]["color"], "Red")
            self.assertEqual(active["|Group|RightTwo"]["color"], "Red")
            self.assertEqual(active["|Group|Right|Tip"]["color"], "Green")
        for name, entry in markers.items():
            job = {"original_color_bindings": [{"full_dag_path": "|Other", "color": name}]}
            original = resolve(job, objects, markers, original=True)
            self.assertEqual(original, resolve({"bindings": job["original_color_bindings"]}, objects, markers))
            self.assertEqual(original[0]["kind"], entry["kind"])
        current = resolve({"original_color_bindings": mixed["bindings"]}, objects, markers, original=True)
        with patch.dict(visible.__globals__, {"_visible": lambda obj: True}):
            self.assertEqual(visible(current, objects, whole_scene=True), dict(mask, **{"|Other": {}}))
            hidden = visible(current, objects, whole_scene=True, hidden=["|Group|Right"])
        self.assertNotIn("|Group|Right", hidden)
        self.assertNotIn("|Group|Right|Tip", hidden)
        self.assertIn("|Group|RightTwo", hidden)

    def test_palette_bindings_and_checker_nodes_without_blender(self):
        bpy = MagicMock()
        with patch.dict("sys.modules", {"bpy": bpy, "bpy_extras.object_utils": MagicMock(), "mathutils": MagicMock()}):
            worker = runpy.run_path(str(WORKER))
        catalog, markers = worker["_catalog"]({"marker_catalog_path": str(CATALOG)})
        self.assertEqual(catalog["version"], 8)
        self.assertEqual(len(markers), 35)
        objects = {f"|obj{i}": SimpleNamespace(name=f"obj{i}", parent=None) for i in range(len(markers))}
        rows = [{"full_dag_path": path, "color": color} for path, color in zip(objects, markers)]
        bindings = worker["_bindings"]({"bindings": rows}, objects, markers)
        self.assertEqual([item["color"] for item in bindings], list(markers))
        checker_colors = {
            "Direction Checker": ((1, 0, 1, 1), (0, 1, 0.9, 1)),
            "Contrast Checker": ((1, 214 / 255, 0, 1), (8 / 255, 24 / 255, 64 / 255, 1)),
        }
        for item in bindings:
            color = item["color"]
            if item["kind"] != "solid" and color not in checker_colors:
                continue
            nodes = {}
            tree = bpy.data.materials.new.return_value.node_tree
            tree.nodes.new.side_effect = lambda kind: nodes.setdefault(kind, SimpleNamespace(
                inputs=defaultdict(SimpleNamespace), outputs=defaultdict(SimpleNamespace)))
            worker["_pattern_material"](item)
            emission = nodes["ShaderNodeEmission"].inputs["Color"]
            if color not in checker_colors:
                self.assertEqual(emission.default_value, (*markers[color]["rgb"], 1.0))
                continue
            checker = nodes["ShaderNodeTexChecker"]
            for i, expected in enumerate(checker_colors[color], 1):
                self.assertEqual(checker.inputs[f"Color{i}"].default_value, expected)
            tree.links.new.assert_called_with(checker.outputs["Color"], emission)


class BlenderWorkerRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.binary = blender_binary()
        if not cls.binary.is_file():
            raise unittest.SkipTest("Installed Blender 5.2 executable was not found.")

    def _make_scene(self, directory, unsafe_driver=False, palette_extra=False, grouped=False):
        scene = directory / "animated.blend"
        expression = (
            "import bpy;"
            "s=bpy.context.scene;"
            "s.frame_start=1;s.frame_end=3;s.render.fps=24;"
            "o=bpy.data.objects['Cube'];"
            "o.location.x=-0.3;o.location.z=0;o.keyframe_insert(data_path='location',frame=1);"
            "o.location.x=0.3;o.location.z=2;o.keyframe_insert(data_path='location',frame=3);"
            "a=o.copy();a.data=o.data.copy();a.animation_data_clear();a.name='PatternSky';s.collection.objects.link(a);a.location.x=-1.5;"
            "b=o.copy();b.data=o.data.copy();b.animation_data_clear();b.name='PatternFloor';s.collection.objects.link(b);b.location.x=1.5;"
            "c=o.copy();c.data=o.data.copy();c.animation_data_clear();c.name='PatternPosition';s.collection.objects.link(c);c.location.y=1.5;"
            + ("p=o.copy();p.data=o.data.copy();p.animation_data_clear();p.name='PaletteExtra';s.collection.objects.link(p);p.location=(0,-1.8,0);" if palette_extra else "") +
            "d=o.copy();d.data=o.data.copy();d.animation_data_clear();d.name='HiddenRenderCube';"
            "hc=bpy.data.collections.new('HiddenRender');hc.hide_render=True;s.collection.children.link(hc);hc.objects.link(d);"
            + ("o.driver_add('scale',0).driver.expression='sin(frame)';" if unsafe_driver else "") +
            ("g=bpy.data.objects.new('Group',None);s.collection.objects.link(g);"
               "o.parent=g;a.parent=g;b.parent=g;c.parent=g;" if grouped else "") +
            "s.camera=bpy.data.objects['Camera'];"
            "bpy.ops.wm.save_as_mainfile(filepath=" + repr(str(scene)) + ")"
        )
        command = [
            str(self.binary), "--background", "--factory-startup", "--disable-autoexec",
            "--python-exit-code", "5", "--python-expr", expression,
        ]
        run = subprocess.run(command, capture_output=True, text=True, timeout=90)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertTrue(scene.is_file())
        return scene

    def _run_job(self, directory, scene, operation, **fields):
        root = directory / operation
        root.mkdir()
        job = {
            "operation": operation,
            "scene_path": str(scene),
            "result_path": str(root / "result.json"),
            "progress_path": str(root / "progress.json"),
            "frames_folder": str(root / "frames"),
            "sidecar_path": str(root / "sidecar.json"),
            "output_name": "preview",
            "camera": "|Camera",
            "start_frame": 1,
            "end_frame": 2,
            "width": 96,
            "height": 64,
            "fps": 24,
        }
        job.update(fields)
        job_path = root / "job.json"
        job_path.write_text(json.dumps(job), encoding="utf-8")
        before = digest(scene)
        command = [
            str(self.binary), "--background", "--factory-startup", "--disable-autoexec",
            "--python-exit-code", "5", str(scene), "--python", str(WORKER),
            "--", str(job_path),
        ]
        run = subprocess.run(command, capture_output=True, text=True, timeout=180)
        self.assertEqual(digest(scene), before, "Worker modified the saved Blender scene")
        self.assertTrue(Path(job["result_path"]).is_file(), run.stdout + run.stderr)
        return job, json.loads(Path(job["result_path"]).read_text(encoding="utf-8")), run

    def _assert_auxiliary_only_capture(self, capture_pass):
        """A selected pass owns all publication aliases and writes no Mask files."""
        with tempfile.TemporaryDirectory(prefix="hmb-blender-single-pass-") as temporary:
            directory = Path(temporary)
            scene = self._make_scene(directory)
            source_before = digest(scene)
            root = directory / "render"
            markers = [{"group_name": "Cube", "full_dag_path": "|Cube",
                        "asset_id": "Cube", "color": "Red", "enabled": True}]
            job, result, process = self._run_job(
                directory, scene, "render", capture_pass=capture_pass,
                start_frame=1, end_frame=3, apply_marker_shaders=True,
                bindings=markers,
                # Explicit capture_pass must override both enabled legacy flags.
                generate_depth_playblast=True,
                depth_frames_folder=str(root / "depth"),
                depth_sidecar_path=str(root / "depth.json"),
                depth_output_name="depth_only",
                generate_motion_guide=True,
                motion_guide_frames_folder=str(root / "motion"),
                motion_guide_sidecar_path=str(root / "motion.json"),
                motion_guide_output_name="motion_only",
            )
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            self.assertTrue(result["ok"], result.get("error"))
            self.assertEqual(result["capture_pass"], capture_pass)
            self.assertEqual(result["frame_count"], 3)
            self.assertEqual(result["fps"], 24)
            self.assertEqual(result["camera"], "|Camera")
            for role in ("color", "depth", "motion_guide"):
                self.assertEqual(result["artifacts"][role]["requested"], role == capture_pass)
                self.assertEqual(result["artifacts"][role]["ok"], role == capture_pass)
            for field in ("frames_folder", "sidecar_path", "output_name", "frame_count", "frame_map"):
                self.assertEqual(result[field], result[capture_pass + "_" + field])
            expected_profile = (
                "hmb_blender_camera_depth_v1" if capture_pass == "depth"
                else "hmb_blender_motion_guide_v1"
            )
            self.assertEqual(result["render_profile"], expected_profile)
            self.assertEqual(result["render_profile"], result[capture_pass + "_profile"])
            self.assertFalse(Path(job["frames_folder"]).exists(), "An auxiliary pass rendered a Mask folder")
            self.assertFalse(Path(job["sidecar_path"]).exists(), "An auxiliary pass published a Mask sidecar")
            unselected = "motion_guide" if capture_pass == "depth" else "depth"
            self.assertFalse(Path(job[unselected + "_frames_folder"]).exists())
            self.assertFalse(Path(job[unselected + "_sidecar_path"]).exists())
            self.assertNotIn(unselected + "_frame_map", result)
            self.assertNotIn("[rendering_frames]", process.stdout)
            self.assertNotIn("[rendering_" + unselected + "]", process.stdout)
            sidecar = json.loads(Path(result["sidecar_path"]).read_text(encoding="utf-8"))
            self.assertEqual(sidecar["profile"], expected_profile)
            self.assertEqual(sidecar["frame_count"], 3)
            self.assertEqual(sidecar["frame_map"], result["frame_map"])
            self.assertEqual(sidecar["resolution"], {"width": 96, "height": 64})
            self.assertEqual([row["blender_frame"] for row in result["frame_map"]], [1, 2, 3])
            self.assertEqual([row["sequence_index"] for row in result["frame_map"]], [0, 1, 2])
            files = sorted(Path(result["frames_folder"]).glob("*.png"))
            self.assertEqual(len(files), 3)
            self.assertEqual(set(root.rglob("*.png")), set(files), "An unselected pass wrote PNG output")
            for index, frame in enumerate(files):
                self.assertEqual(frame.name, result["output_name"] + ".{:06d}.png".format(index))
                self.assertEqual(result["frame_map"][index]["file"], frame.name)
                with Image.open(frame) as image:
                    self.assertEqual(image.size, (96, 64))
                    self.assertGreater(max(ImageStat.Stat(image.convert("RGB")).stddev), 1)
            if capture_pass == "depth":
                self.assertEqual(result["depth_range_report"]["sampled_frame_count"], 3)
            else:
                self.assertTrue(result["motion_guide_report"]["motion_detected"])
            self.assertEqual(digest(scene), source_before)

    def test_depth_only_capture_writes_only_depth_artifacts(self):
        self._assert_auxiliary_only_capture("depth")

    def test_linked_mesh_copies_keep_numbered_names_and_separate_markers(self):
        with tempfile.TemporaryDirectory(prefix="hmb-blender-linked-copies-") as temporary:
            directory = Path(temporary)
            scene = directory / "linked.blend"
            expression = (
                "import bpy;"
                "s=bpy.context.scene;"
                "o=bpy.data.objects['Cube'];o.name='FireflyAa';o.location.x=-1.5;"
                "a=o.copy();a.name='FireflyAa';s.collection.objects.link(a);a.location.x=1.5;"
                "assert a.data==o.data;"
                "bpy.ops.wm.save_as_mainfile(filepath=" + repr(str(scene)) + ")"
            )
            run = subprocess.run([
                str(self.binary), "--background", "--factory-startup", "--disable-autoexec",
                "--python-exit-code", "5", "--python-expr", expression,
            ], capture_output=True, text=True, timeout=90)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            _, scan, process = self._run_job(directory, scene, "scan")
            self.assertTrue(scan['ok'], scan.get('error'))
            roots = [r for r in scan['outliner_nodes'] if r['name'].startswith('FireflyAa')]
            self.assertEqual({r['name'] for r in roots}, {'FireflyAa', 'FireflyAa.001'})
            rows = [dict(full_dag_path=r['full_path'], group_name=r['name'], color=color)
                    for r, color in zip(sorted(roots, key=lambda r:r['name']), ['Red','Green'])]
            job, result, process = self._run_job(directory, scene, "render", capture_pass='color',
                apply_marker_shaders=True, bindings=rows, width=320, height=180, end_frame=1)
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            self.assertTrue(result['ok'], result.get('error'))
            with Image.open(next(Path(job['frames_folder']).glob('*.png'))) as image:
                pixels=list(image.convert('RGB').getdata())
                self.assertGreater(sum(r>100 and r>g*2 and r>b*2 for r,g,b in pixels), 20)
                self.assertGreater(sum(g>100 and g>r*2 and g>b*2 for r,g,b in pixels), 20)

    def test_missing_saved_path_cannot_rebind_by_group_name(self):
        with tempfile.TemporaryDirectory(prefix="hmb-blender-exact-path-") as temporary:
            directory=Path(temporary)
            scene=self._make_scene(directory)
            _, result, process=self._run_job(directory, scene, "render", capture_pass='color',
                apply_marker_shaders=True,
                bindings=[dict(full_dag_path='|RemovedParent|Cube',group_name='Cube',color='Red')])
            self.assertNotEqual(process.returncode,0)
            self.assertFalse(result['ok'])
            self.assertIn('Blender marker target is missing: |RemovedParent|Cube',result['error'])

    def test_motion_only_capture_writes_only_motion_artifacts(self):
        self._assert_auxiliary_only_capture("motion_guide")

    def test_motion_guide_tracks_active_children_of_a_stationary_group(self):
        with tempfile.TemporaryDirectory(prefix="hmb-blender-group-motion-") as temporary:
            directory = Path(temporary)
            scene = self._make_scene(directory, grouped=True)
            # The camera and Group are fixed. Cube moves and PatternSky stays still.
            for moving in (True, False):
                with self.subTest(moving=moving):
                    case = directory / ("moving" if moving else "static")
                    case.mkdir()
                    hidden = ["|Group|PatternFloor", "|Group|PatternPosition"]
                    if not moving:
                        hidden.append("|Group|Cube")
                    _, result, process = self._run_job(
                        case, scene, "render", capture_pass="motion_guide",
                        start_frame=1, end_frame=3, width=240, height=160,
                        apply_marker_shaders=True, hidden_paths=hidden,
                        bindings=[{"full_dag_path": "|Group", "color": "Red"}],
                        motion_guide_frames_folder=str(case / "render" / "motion"),
                        motion_guide_sidecar_path=str(case / "render" / "motion.json"),
                    )
                    self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
                    report = result["motion_guide_report"]
                    self.assertEqual(report["armature_bone_count"], 0)
                    self.assertEqual(report["motion_detected"], moving)
                    files = sorted(Path(result["frames_folder"]).glob("*.png"))
                    self.assertEqual(len(files), 3)
                    anchors = []
                    for frame in files:
                        with Image.open(frame) as image:
                            luma = image.convert("L").tobytes()
                            lit = {i for i, value in enumerate(luma) if value > 60}
                            self.assertTrue(lit, "The guide must contain visible anchors.")
                            anchors.append(lit)
                    if moving:
                        self.assertTrue(anchors[0] - anchors[-1], "The moving anchor left its first position.")
                        self.assertTrue(anchors[-1] - anchors[0], "The moving anchor reached a new position.")
                        self.assertTrue(set.intersection(*anchors), "The static sibling must also be tracked.")
                    else:
                        self.assertEqual(anchors[0], anchors[1])
                        self.assertEqual(anchors[0], anchors[-1])

    def test_explicit_color_capture_overrides_enabled_auxiliary_flags(self):
        with tempfile.TemporaryDirectory(prefix="hmb-blender-color-only-") as temporary:
            directory = Path(temporary)
            scene = self._make_scene(directory)
            root = directory / "render"
            job, result, process = self._run_job(
                directory, scene, "render", capture_pass="color",
                apply_marker_shaders=True,
                bindings=[{"full_dag_path": "|Cube", "color": "Red", "enabled": True}],
                original_color_bindings=[{"full_dag_path": "|Cube", "color": "Blue"}],
                generate_depth_playblast=True,
                depth_frames_folder=str(root / "depth"),
                depth_sidecar_path=str(root / "depth.json"),
                generate_motion_guide=True,
                motion_guide_frames_folder=str(root / "motion"),
                motion_guide_sidecar_path=str(root / "motion.json"),
            )
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            self.assertTrue(result["ok"], result.get("error"))
            self.assertEqual(result["render_profile"], "hmb_blender_workbench_flat_markers_v1")
            self.assertEqual(result["frame_count"], 2)
            self.assertTrue(Path(job["sidecar_path"]).is_file())
            sidecar = json.loads(Path(job["sidecar_path"]).read_text(encoding="utf-8"))
            self.assertNotIn("original_color_bindings", sidecar)
            self.assertEqual(sidecar["markers"][0]["color"], "Red")
            self.assertEqual(len(list(Path(job["frames_folder"]).glob("*.png"))), 2)
            for role in ("depth", "motion_guide"):
                self.assertFalse(result["artifacts"][role]["requested"])
                self.assertFalse(result["artifacts"][role]["ok"])
                self.assertFalse(Path(job[role + "_frames_folder"]).exists())
                self.assertFalse(Path(job[role + "_sidecar_path"]).exists())

    def test_original_solid_colors_preserve_unassigned_geometry_and_shading(self):
        with tempfile.TemporaryDirectory(prefix="hmb-blender-original-colors-") as temporary:
            directory = Path(temporary)
            scene = self._make_scene(directory)
            palette = json.loads(CATALOG.read_text(encoding="utf-8"))
            colors = [{"full_dag_path": "|Cube", "color": "Red", "group_name": "Cube", "picker_order": 1}]
            for operation in ("snapshot", "render"):
                job, result, process = self._run_job(
                    directory, scene, operation, apply_marker_shaders=False, capture_pass="color",
                    width=320, height=180, end_frame=1 if operation == "snapshot" else 2,
                    bindings=[{"full_dag_path": "|PatternFloor", "color": "Green"}],
                    original_color_bindings=colors, marker_catalog_snapshot=palette,
                    marker_catalog_version=palette["version"],
                )
                self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
                self.assertEqual(result["render_profile"], "hmb_blender_workbench_original_colors_v1")
                self.assertEqual(result["frame_count"], job["end_frame"])
                sidecar = json.loads(Path(job["sidecar_path"]).read_text(encoding="utf-8"))
                self.assertEqual(sidecar["assignment_mode"], "blender_original_solid_colors")
                self.assertEqual(sidecar["original_color_bindings"], colors)
                self.assertEqual(sidecar["markers"], [])
                for frame in sidecar["frame_map"]:
                    with Image.open(Path(job["frames_folder"]) / frame["file"]) as image:
                        pixels = list(image.convert("RGB").get_flattened_data())
                    red = [r for r, g, b in pixels if r > 90 and r > 2 * max(g, b)]
                    self.assertGreater(len(red), 100)
                    self.assertGreater(max(red) - min(red), 15, "Original keeps studio shading")
                    self.assertGreater(sum(min(p) > 95 and max(p) - min(p) < 10 for p in pixels), 100,
                                       "Unassigned objects must remain visible in grayscale")
                    self.assertFalse(any(g > 100 and g > 2 * max(r, b) for r, g, b in pixels))

    def test_original_nested_pattern_matches_explicit_neutral_branches(self):
        with tempfile.TemporaryDirectory(prefix="hmb-blender-original-branches-") as temporary:
            directory = Path(temporary)
            scene = self._make_scene(directory, grouped=True)
            pixels = []
            for index, colors in enumerate((
                [{"full_dag_path": "|Group", "color": "Red",
                  "excluded_pattern_paths": ["|Group|PatternSky", "|Group|PatternFloor", "|Group|PatternPosition"]}],
                [{"full_dag_path": "|Group|Cube", "color": "Red"}],
                [{"full_dag_path": "|Group", "color": "Red"}],
            )):
                work = directory / str(index)
                work.mkdir()
                job, result, process = self._run_job(
                    work, scene, "snapshot", apply_marker_shaders=False, capture_pass="color",
                    original_color_bindings=colors, marker_catalog_path=str(CATALOG),
                    width=320, height=180, end_frame=1,
                )
                self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
                self.assertTrue(result["ok"])
                with Image.open(next(Path(job["frames_folder"]).glob("*.png"))) as image:
                    pixels.append(image.convert("RGB").tobytes())
            self.assertEqual(pixels[0], pixels[1], "Pattern objects must retain their normal Original shading.")
            self.assertNotEqual(pixels[0], pixels[2], "Rendering the whole group red must be visibly different.")

    def test_original_patterns_match_mask_and_keep_unassigned_siblings(self):
        with tempfile.TemporaryDirectory(prefix="hmb-blender-original-patterns-") as temporary:
            directory = Path(temporary)
            scene = self._make_scene(directory, grouped=True, palette_extra=True)
            colors = [
                {"full_dag_path": "|Group", "color": "Direction Checker"},
                {"full_dag_path": "|Group|PatternSky", "color": "Sky Grid"},
                {"full_dag_path": "|Group|PatternFloor", "color": "Floor Grid"},
                {"full_dag_path": "|Group|PatternPosition", "color": "Position Pattern"},
                {"full_dag_path": "|PaletteExtra", "color": "Contrast Checker"},
            ]
            def capture(case, **fields):
                work = directory / case
                work.mkdir()
                job, result, process = self._run_job(
                    work, scene, "render" if case == "original" else "snapshot",
                    apply_marker_shaders=case == "mask", capture_pass="color",
                    width=320, height=180, end_frame=1, marker_catalog_path=str(CATALOG), **fields,
                )
                self.assertEqual(process.returncode, 0, result.get("error", process.stdout + process.stderr))
                sidecar = json.loads(Path(job["sidecar_path"]).read_text(encoding="utf-8"))
                with Image.open(next(Path(job["frames_folder"]).glob("*.png"))) as image:
                    return sidecar, image.convert("RGB")
            _, mask = capture("mask", bindings=colors)
            metadata, original = capture("original", original_color_bindings=colors, hidden_paths=["|Group"])
            self.assertEqual(metadata["assignment_mode"], "blender_original_world_patterns")
            self.assertEqual(metadata["render_profile"], "hmb_blender_eevee_original_patterns_v1")
            self.assertEqual(metadata["original_color_bindings"], colors)
            self.assertEqual(metadata["markers"], [])
            self.assertEqual(metadata["hidden_paths"], [])
            self.assertEqual(original.tobytes(), mask.tobytes(), "All five assigned patterns must match Mask")
            mixed = [colors[-1], {"full_dag_path": "|Group|PatternSky", "color": "Red"}]
            hidden = ["|Group|PatternPosition", "|Group|PatternFloor"]
            metadata, original = capture("mixed", original_color_bindings=mixed, original_hidden_paths=hidden)
            self.assertEqual(metadata["original_hidden_paths"], hidden)
            self.assertEqual(metadata["original_color_bindings"], mixed)
            pixels = list(original.get_flattened_data())
            self.assertGreater(sum(min(p) > 32 and max(p) - min(p) < 6 for p in pixels), 100)
            self.assertGreater(sum(r > 100 and r > 2 * max(g, b) for r, g, b in pixels), 100)
            self.assertGreater(sum(min(r, g) > 130 and b < 20 for r, g, b in pixels), 50)
            _, visible = capture("visible", original_color_bindings=mixed)
            self.assertNotEqual(original.tobytes(), visible.tobytes(), "Original must honor explicit hiding")
            metadata, default = capture("off", bindings=colors, hidden_paths=["|Group"])
            self.assertNotIn("original_color_bindings", metadata)
            self.assertNotIn("original_hidden_paths", metadata)
            self.assertEqual(metadata["hidden_paths"], [])
            metadata, hidden_only = capture("hidden", original_hidden_paths=["|Group"])
            self.assertEqual(metadata["original_hidden_paths"], ["|Group"])
            self.assertEqual(metadata["assignment_mode"], "blender_original_neutral_grayscale")
            self.assertNotEqual(default.tobytes(), hidden_only.tobytes())

    def test_original_pattern_snapshot_batch_restores_depth_and_mask(self):
        with tempfile.TemporaryDirectory(prefix="hmb-blender-original-batch-") as temporary:
            directory = Path(temporary)
            scene = self._make_scene(directory, grouped=True, palette_extra=True)
            rows = {}
            for role in ("original", "depth", "mask"):
                root = directory / "snapshot_batch" / role
                rows[role] = {
                    "operation": "snapshot", "scene_path": str(scene), "camera": "|Camera",
                    "capture_pass": "depth" if role == "depth" else "color",
                    "start_frame": 1, "end_frame": 1, "fps": 24, "width": 160, "height": 96,
                    "apply_marker_shaders": role == "mask", "marker_catalog_path": str(CATALOG),
                    "result_path": str(root / "result.json"), "output_name": "preview",
                    "frames_folder": str(root / "frames"), "sidecar_path": str(root / "sidecar.json"),
                }
            pattern = [{"full_dag_path": "|Group", "color": "Direction Checker"}]
            rows["original"].update(original_color_bindings=pattern, original_hidden_paths=["|PaletteExtra"])
            rows["depth"].update(
                hidden_paths=["|Group|PatternSky"],
                depth_frames_folder=str(directory / "snapshot_batch/depth/depth_frames"),
                depth_sidecar_path=str(directory / "snapshot_batch/depth/depth.json"),
            )
            # The only visible Mask object was hidden in Original. Its parent pattern
            # is not active, but the requested shader profile still includes it.
            rows["mask"].update(
                bindings=pattern + [{"full_dag_path": "|PaletteExtra", "color": "Green"}],
                hidden_paths=["|Group"],
            )
            _, result, process = self._run_job(directory, scene, "snapshot_batch", snapshot_jobs=rows)
            self.assertEqual(process.returncode, 0, result.get("traceback", process.stdout + process.stderr))
            self.assertTrue(result["isolation_verified"])
            for role, row in rows.items():
                prefix = "depth_" if role == "depth" else ""
                metadata = json.loads(Path(row[prefix + "sidecar_path"]).read_text(encoding="utf-8"))
                with Image.open(next(Path(row[prefix + "frames_folder"]).glob("*.png"))) as image:
                    pixels = list(image.convert("RGB").get_flattened_data())
                if role == "original":
                    self.assertEqual(metadata["original_color_bindings"], pattern)
                    self.assertEqual(metadata["original_hidden_paths"], ["|PaletteExtra"])
                    continue
                self.assertNotIn("original_color_bindings", metadata)
                self.assertNotIn("original_hidden_paths", metadata)
                self.assertEqual(metadata["hidden_paths"], row["hidden_paths"])
                if role == "depth":
                    self.assertEqual(metadata["markers"], [])
                    self.assertTrue(all(max(p) - min(p) <= 1 for p in pixels))
                else:
                    self.assertEqual(metadata["render_profile"], "hmb_blender_eevee_world_patterns_v1")
                    self.assertGreater(sum(g > 100 and g > 2 * max(r, b) for r, g, b in pixels), 50)

    def test_invalid_capture_pass_fails_before_frame_publication(self):
        with tempfile.TemporaryDirectory(prefix="hmb-blender-invalid-pass-") as temporary:
            directory = Path(temporary)
            scene = self._make_scene(directory)
            job, result, process = self._run_job(directory, scene, "render", capture_pass="unknown")
            self.assertNotEqual(process.returncode, 0)
            self.assertFalse(result["ok"])
            self.assertIn("Unsupported Blender capture pass", result["error"])
            self.assertFalse(Path(job["frames_folder"]).exists())
            self.assertFalse(Path(job["sidecar_path"]).exists())

    @unittest.skipUnless(os.name == "nt", "Windows long-path regression")
    def test_extended_scene_argument_retains_original_scene_identity(self):
        with tempfile.TemporaryDirectory(prefix="hmb-b-") as temp:
            base = Path(temp).resolve()
            sample = self._make_scene(base)
            scene = base / ("a" * 100) / ("b" * 100) / ("c" * 60) / sample.name
            scene.parent.mkdir(parents=True)
            shutil.copyfile(sample, scene)
            before = digest(scene), scene.stat().st_mtime_ns
            extended = Path("\\\\?\\" + str(scene))
            _, result, run = self._run_job(base, extended, "scan", scene_path=str(scene))
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertTrue(result["ok"])
            self.assertEqual(Path(result["scene_path"]), scene)
            _, result, run = self._run_job(base, extended, "snapshot", scene_path=str(sample))
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("differs from the Picker job scene", result["error"])
            self.assertFalse(list(base.rglob("*.png")))
            self.assertEqual((digest(scene), scene.stat().st_mtime_ns), before)

    def test_render_uses_literal_private_folder_names(self):
        with tempfile.TemporaryDirectory(prefix="hmb-raw-") as temporary:
            base = Path(temporary).resolve()
            scene = self._make_scene(base)
            before = digest(scene), scene.stat().st_mtime_ns
            guard = base / "Scene" / "keep.txt"
            guard.parent.mkdir()
            guard.write_bytes(b"other folder")
            expected = set()
            for name in ("{scene_name}", "{de7893af-c1d6-4823-9a99-008fc3f98f02}"):
                with self.subTest(folder=name):
                    jobs = base / name / ".hmb_video_picker"
                    jobs.mkdir(parents=True)
                    job, result, process = self._run_job(
                        jobs, scene, "snapshot", apply_marker_shaders=False, end_frame=1,
                    )
                    self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
                    self.assertTrue(result["ok"], result.get("error"))
                    folder = Path(job["frames_folder"])
                    self.assertEqual(Path(result["frames_folder"]), folder)
                    frame = folder / "preview.000000.png"
                    expected.add(frame)
                    with Image.open(frame) as image:
                        self.assertEqual(image.size, (96, 64))
                        self.assertGreater(ImageStat.Stat(image.convert("L")).stddev[0], 10)
                    self.assertEqual(set(base.rglob("*.png")), expected)
                    self.assertEqual(list(guard.parent.iterdir()), [guard])
                    self.assertEqual(guard.read_bytes(), b"other folder")
                    self.assertEqual((digest(scene), scene.stat().st_mtime_ns), before)

    def test_scan_render_snapshot_and_auxiliary_profiles(self):
        with tempfile.TemporaryDirectory(prefix="hmb-blender-worker-") as temporary:
            directory = Path(temporary)
            scene = self._make_scene(directory)
            job, scan, process = self._run_job(directory, scene, "scan")
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            self.assertTrue(scan["ok"])
            self.assertEqual(scan["fps"], 24)
            self.assertEqual(scan["selected_camera"], "|Camera")
            self.assertTrue(scan["outliner_nodes"])
            root = next(item for item in scan["outliner_nodes"] if item["name"] == "Cube")
            self.assertTrue(root["maya_uuid"].startswith("blender-"))
            self.assertEqual(root["full_path"], "|Cube")
            hidden = next(item for item in scan["outliner_nodes"] if item["name"] == "HiddenRenderCube")
            self.assertFalse(hidden["scene_visible"])

            markers = [{"group_name": "Cube", "full_dag_path": "|Cube", "asset_id": "Cube", "color": "Red", "enabled": True}]
            fields = {
                "apply_marker_shaders": True,
                "bindings": markers,
                "generate_depth_playblast": True,
                "depth_frames_folder": str(directory / "render" / "depth"),
                "depth_sidecar_path": str(directory / "render" / "depth.json"),
                "depth_output_name": "depth",
                "generate_motion_guide": True,
                "motion_guide_frames_folder": str(directory / "render" / "motion"),
                "motion_guide_sidecar_path": str(directory / "render" / "motion.json"),
                "motion_guide_output_name": "motion",
            }
            job, render, process = self._run_job(directory, scene, "render", **fields)
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            self.assertTrue(render["ok"], render.get("error"))
            self.assertEqual(render["frame_count"], 2)
            self.assertTrue(render["artifacts"]["color"]["ok"])
            self.assertTrue(render["artifacts"]["depth"]["ok"])
            self.assertTrue(render["artifacts"]["motion_guide"]["ok"])
            self.assertEqual(render["depth_profile"], "hmb_blender_camera_depth_v1")
            self.assertEqual(render["motion_guide_profile"], "hmb_blender_motion_guide_v1")
            self.assertTrue(render["motion_guide_report"]["motion_detected"])
            self.assertEqual(render["depth_range_report"]["sampled_frame_count"], 2)
            for folder, name in (("frames", "preview"), ("depth", "depth"), ("motion", "motion")):
                self.assertTrue((directory / "render" / folder / (name + ".000000.png")).is_file())
                self.assertTrue((directory / "render" / folder / (name + ".000001.png")).is_file())

            job, original, process = self._run_job(directory, scene, "snapshot", apply_marker_shaders=False, start_frame=1, end_frame=1)
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            self.assertTrue(original["ok"], original.get("error"))
            self.assertEqual(original["frame_count"], 1)
            self.assertEqual(original["render_profile"], "hmb_blender_workbench_midgray_v1")
            with Image.open(directory / "snapshot" / "frames" / "preview.000000.png") as image:
                self.assertGreater(ImageStat.Stat(image.convert("L")).stddev[0], 10)

    def test_all_pattern_markers_render_without_changing_source(self):
        with tempfile.TemporaryDirectory(prefix="hmb-blender-worker-") as temporary:
            directory = Path(temporary)
            scene = self._make_scene(directory)
            job, result, process = self._run_job(
                directory, scene, "render",
                apply_marker_shaders=True,
                width=512, height=320,
                start_frame=1, end_frame=1,
                bindings=[
                    {"group_name": "Cube", "full_dag_path": "|Cube", "color": "Direction Checker", "enabled": True},
                    {"group_name": "PatternSky", "full_dag_path": "|PatternSky", "color": "Sky Grid", "enabled": True},
                    {"group_name": "PatternFloor", "full_dag_path": "|PatternFloor", "color": "Floor Grid", "enabled": True},
                    {"group_name": "PatternPosition", "full_dag_path": "|PatternPosition", "color": "Position Pattern", "enabled": True},
                ],
            )
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            self.assertTrue(result["ok"], result.get("error"))
            self.assertEqual(result["render_profile"], "hmb_blender_eevee_world_patterns_v1")
            pattern_frame = Path(job["frames_folder"]) / "preview.000000.png"
            self.assertTrue(pattern_frame.is_file())
            retained = os.environ.get("HMB_BLEND_KEEP_PATTERN_QA", "")
            if retained:
                destination = Path(retained)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(pattern_frame, destination)
            with Image.open(pattern_frame) as image:
                rgb = image.convert("RGB")
                self.assertGreater(len(rgb.getcolors(maxcolors=100000) or []), 20)
                pixels = list(rgb.get_flattened_data())
                self.assertGreater(sum(r > 180 and b > 180 and g < 100 for r, g, b in pixels), 100)
                self.assertGreater(sum(r < 100 and g > 180 and b > 180 for r, g, b in pixels), 100)
                self.assertGreater(sum(r > 180 and g > 110 and b < 100 for r, g, b in pixels), 100)
                self.assertGreater(sum(r < 170 and g > 110 and b < 170 for r, g, b in pixels), 100)
            self.assertEqual(
                json.loads(Path(job["sidecar_path"]).read_text(encoding="utf-8"))["assignment_mode"],
                "blender_object_world_pattern_marker",
            )

    def test_extended_actor_and_ghost_render_all_auxiliary_outputs(self):
        with tempfile.TemporaryDirectory(prefix="hmb-blender-palette-") as temporary:
            directory = Path(temporary)
            scene = self._make_scene(directory, palette_extra=True)
            job, result, process = self._run_job(
                directory, scene, "render", width=384, height=240,
                apply_marker_shaders=True,
                marker_catalog_version=8,
                marker_catalog_snapshot=json.loads(CATALOG.read_text(encoding="utf-8")),
                marker_catalog_path=str(V5_CATALOG),
                bindings=[
                    {"full_dag_path": "|Cube", "color": "Cyan", "enabled": True},
                    {"full_dag_path": "|PatternSky", "color": "Lavender", "enabled": True},
                    {"full_dag_path": "|PaletteExtra", "color": "Teal", "enabled": True},
                    {"full_dag_path": "|PatternFloor", "color": "Brown", "enabled": True},
                    {"full_dag_path": "|PatternPosition", "color": "Olive", "enabled": True},
                ],
                generate_depth_playblast=True,
                depth_frames_folder=str(directory / "render" / "depth"),
                depth_sidecar_path=str(directory / "render" / "depth.json"),
                depth_output_name="depth",
                generate_motion_guide=True,
                motion_guide_frames_folder=str(directory / "render" / "motion"),
                motion_guide_sidecar_path=str(directory / "render" / "motion.json"),
                motion_guide_output_name="motion",
            )
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            self.assertTrue(result["ok"], result.get("error"))
            self.assertEqual(result["render_profile"], "hmb_blender_workbench_flat_markers_v1")
            for kind in ("color", "depth", "motion_guide"):
                self.assertTrue(result["artifacts"][kind]["ok"], result["artifacts"][kind])
            sidecar = json.loads(Path(job["sidecar_path"]).read_text(encoding="utf-8"))
            markers = {row["color"]: row for row in sidecar["markers"]}
            self.assertEqual(markers["Cyan"]["rgb"], [0.0, 217 / 255, 217 / 255])
            self.assertEqual(markers["Lavender"]["rgb"], [184 / 255, 166 / 255, 217 / 255])
            self.assertEqual(markers["Teal"]["rgb"], [0.0, 128 / 255, 128 / 255])
            self.assertEqual(markers["Brown"]["rgb"], [139 / 255, 69 / 255, 19 / 255])
            self.assertEqual(markers["Olive"]["rgb"], [128 / 255, 128 / 255, 0.0])
            self.assertEqual(sidecar["marker_catalog_version"], 8)
            for folder, name in (("frames", "preview"), ("depth", "depth"), ("motion", "motion")):
                for index in (0, 1):
                    frame = directory / "render" / folder / (name + ".{:06d}.png".format(index))
                    self.assertTrue(frame.is_file(), str(frame))
                    with Image.open(frame) as image:
                        self.assertEqual(image.size, (384, 240))
                        self.assertGreater(max(ImageStat.Stat(image.convert("RGB")).stddev), 5)
            retained = os.environ.get("HMB_BLEND_KEEP_PALETTE_QA", "")
            if retained:
                destination = Path(retained)
                destination.mkdir(parents=True, exist_ok=True)
                shutil.copytree(directory / "render", destination / "render", dirs_exist_ok=True)
            with Image.open(directory / "render" / "frames" / "preview.000000.png") as image:
                pixels = list(image.convert("RGB").get_flattened_data())
                self.assertGreater(sum(g - r > 35 and b - r > 35 and abs(g - b) < 15 for r, g, b in pixels), 100)
                # Workbench keeps the scene's authored display transform; AgX
                # compresses this pastel's hue while the sidecar stays exact.
                self.assertGreater(sum(b - r > 2 and r - g > 2 and g > 100 for r, g, b in pixels), 100)
            _, original, process = self._run_job(
                directory, scene, "snapshot", width=384, height=240,
                start_frame=1, end_frame=2, apply_marker_shaders=False,
            )
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            self.assertTrue(original["ok"], original.get("error"))
            self.assertEqual(original["frame_count"], 2)
            self.assertEqual(original["render_profile"], "hmb_blender_workbench_midgray_v1")
            for index in (0, 1):
                frame = directory / "snapshot" / "frames" / ("preview.{:06d}.png".format(index))
                with Image.open(frame) as image:
                    self.assertGreater(ImageStat.Stat(image.convert("L")).stddev[0], 10)
            if retained:
                shutil.copytree(directory / "snapshot", destination / "snapshot", dirs_exist_ok=True)

    def test_extended_solid_colors_survive_pattern_render_path(self):
        cases = [
            ("Sky Grid", ("Cyan", (0, 217, 217)), ("Lavender", (184, 166, 217))),
            ("Sky Grid", ("Dusty Plum", (147, 107, 168)), ("Sage", (120, 162, 143))),
            ("Contrast Checker", ("Azure", (0, 115, 255)), ("Peach", (255, 176, 143))),
        ]
        for pattern, *pair in cases:
            with self.subTest(pair=pair, pattern=pattern), tempfile.TemporaryDirectory(prefix="hmb-blender-palette-pattern-") as temporary:
                self._check_palette_pair_with_pattern(Path(temporary), pair, pattern)

    def _check_palette_pair_with_pattern(self, directory, pair, pattern):
        scene = self._make_scene(directory)
        job, result, process = self._run_job(
            directory, scene, "render", width=320, height=200,
            start_frame=1, end_frame=1, apply_marker_shaders=True,
            bindings=[
                {"full_dag_path": "|Cube", "color": pair[0][0], "enabled": True},
                {"full_dag_path": "|PatternSky", "color": pair[1][0], "enabled": True},
                {"full_dag_path": "|PatternFloor", "color": pattern, "enabled": True},
            ],
        )
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertTrue(result["ok"], result.get("error"))
        self.assertEqual(result["render_profile"], "hmb_blender_eevee_world_patterns_v1")
        with Image.open(Path(job["frames_folder"]) / "preview.000000.png") as image:
            pixels = list(image.convert("RGB").get_flattened_data())
            # Raw emission keeps the new solids distinct from the pure
            # cyan Pattern ID and from one another in the mixed pass.
            for name, expected_rgb in pair:
                matching = sum(max(abs(channel - expected) for channel, expected in zip(pixel, expected_rgb)) <= 2 for pixel in pixels)
                self.assertGreater(matching, 100, name)
            if pattern == "Contrast Checker":
                for expected in ((8, 24, 64), (255, 214, 0)):
                    self.assertGreater(sum(max(abs(c - e) for c, e in zip(pixel, expected)) <= 2 for pixel in pixels), 30)

    def test_job_palette_snapshot_survives_missing_file_and_rejects_mismatch(self):
        with tempfile.TemporaryDirectory(prefix="hmb-blender-job-palette-") as temporary:
            directory = Path(temporary)
            scene = self._make_scene(directory)
            snapshot = json.loads(CATALOG.read_text(encoding="utf-8"))
            fields = {
                "marker_catalog_snapshot": snapshot, "apply_marker_shaders": True,
                "bindings": [{"full_dag_path": "|Cube", "color": "Teal"}], "end_frame": 1,
            }
            job, result, process = self._run_job(
                directory, scene, "snapshot", marker_catalog_version=snapshot["version"],
                marker_catalog_path=str(directory / "removed.json"), **fields,
            )
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            self.assertTrue(result["ok"], result.get("error"))
            sidecar = json.loads(Path(job["sidecar_path"]).read_text(encoding="utf-8"))
            self.assertEqual(sidecar["marker_catalog_version"], snapshot["version"])
            self.assertEqual(sidecar["markers"][0]["rgb"], [0, 128 / 255, 128 / 255])
            self.assertEqual(len(list(Path(job["frames_folder"]).glob("*.png"))), 1)

            job, result, process = self._run_job(
                directory, scene, "render", marker_catalog_version=5,
                marker_catalog_path=str(V5_CATALOG), **fields,
            )
            self.assertNotEqual(process.returncode, 0)
            self.assertFalse(result["ok"])
            self.assertIn("marker catalog snapshot", result["error"])
            self.assertFalse(Path(job["sidecar_path"]).exists())
            self.assertFalse(list(Path(job["frames_folder"]).glob("*.png")))

    def test_scripted_driver_is_reported_and_render_fails_closed(self):
        with tempfile.TemporaryDirectory(prefix="hmb-blender-driver-") as temporary:
            directory = Path(temporary)
            scene = self._make_scene(directory, unsafe_driver=True)
            _, scan, process = self._run_job(directory, scene, "scan")
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            self.assertGreater(scan["script_node_report"]["scripted_driver_count"], 0)
            _, render, process = self._run_job(
                directory, scene, "render", apply_marker_shaders=False,
                start_frame=1, end_frame=1,
            )
            self.assertNotEqual(process.returncode, 0)
            self.assertFalse(render["ok"])
            self.assertIn("scripted driver", render["error"])

    def test_user_scissors_sample_remains_unchanged(self):
        sample = Path(os.environ.get(
            "HMB_BLEND_TEST_SCENE",
            Path.home() / "Documents/Codex/2026-09-15/qm/outputs/scissors.blend",
        ))
        if not sample.is_file():
            self.skipTest("User's read-only scissors.blend sample is not available.")
        with tempfile.TemporaryDirectory(prefix="hmb-blender-sample-") as temporary:
            directory = Path(temporary)
            before = digest(sample)
            _, scan, process = self._run_job(directory, sample, "scan")
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            self.assertTrue(scan["ok"])
            self.assertEqual(scan["selected_camera"], "|Product_camera")
            self.assertEqual(scan["fps"], 24)
            self.assertEqual(scan["end_frame"], 250)
            self.assertIn("|Scissors_ROOT", {item["full_path"] for item in scan["outliner_nodes"]})

            _, original, process = self._run_job(
                directory, sample, "snapshot",
                camera="|Product_camera", width=160, height=96,
                start_frame=1, end_frame=1,
                apply_marker_shaders=False,
            )
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            self.assertTrue(original["ok"])
            self.assertEqual(original["frame_count"], 1)
            retained = os.environ.get("HMB_BLEND_KEEP_QA", "")
            if retained:
                destination = Path(retained)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(directory / "snapshot" / "frames" / "preview.000000.png", destination)
            with Image.open(directory / "snapshot" / "frames" / "preview.000000.png") as image:
                self.assertGreater(
                    ImageStat.Stat(image.convert("L")).stddev[0], 10,
                    "Original Blender preview must show neutral geometry against a distinct background",
                )

            marker = [{
                "group_name": "Scissors_ROOT", "full_dag_path": "|Scissors_ROOT",
                "asset_id": "Scissors_ROOT", "color": "Red", "enabled": True,
            }]
            _, render, process = self._run_job(
                directory, sample, "render",
                camera="|Product_camera", width=160, height=96,
                start_frame=1, end_frame=1,
                apply_marker_shaders=True, bindings=marker,
                generate_depth_playblast=True,
                depth_frames_folder=str(directory / "render" / "depth"),
                depth_sidecar_path=str(directory / "render" / "depth.json"),
                depth_output_name="depth",
                generate_motion_guide=True,
                motion_guide_frames_folder=str(directory / "render" / "motion"),
                motion_guide_sidecar_path=str(directory / "render" / "motion.json"),
                motion_guide_output_name="motion",
            )
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            self.assertTrue(render["ok"], render.get("error"))
            self.assertTrue(render["artifacts"]["depth"]["ok"])
            self.assertTrue(render["artifacts"]["motion_guide"]["ok"])
            self.assertEqual(digest(sample), before)


if __name__ == "__main__":
    unittest.main()
