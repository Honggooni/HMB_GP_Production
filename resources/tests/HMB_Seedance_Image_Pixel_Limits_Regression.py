"""Seedance media validation: real codecs, boundaries and no original mutation."""

from __future__ import annotations

import hashlib
import asyncio
import base64
from copy import deepcopy
import importlib.util
import json
import struct
import sys
import tempfile
import unittest
import zlib
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PIL import Image
from _hmb_image_limits import (
    MAX_IMAGE_BYTES,
    MAX_IMAGE_PIXELS,
    SeedanceImageLimitError,
    _inspect_image,
    inspect_seedance_image_payload,
    suggested_seedance_image_dimensions,
)


def image_bytes(format_name: str, width: int = 32, height: int = 16, **options) -> bytes:
    stream = BytesIO()
    with Image.new("RGB", (width, height), (24, 105, 188)) as image:
        image.save(stream, format=format_name, **options)
    return stream.getvalue()


def png_header(width: int, height: int) -> bytes:
    # Oversized declarations must be rejected before a decoder can allocate pixels.
    chunk = b"IHDR" + struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + chunk + struct.pack(">I", zlib.crc32(chunk))


class SeedanceImagePixelLimitsRegression(unittest.TestCase):
    def test_png_jpeg_and_webp_are_decoded_with_actual_dimensions(self):
        for codec in ("PNG", "JPEG", "WEBP"):
            with self.subTest(codec=codec):
                data = image_bytes(codec, 43, 29)
                info = inspect_seedance_image_payload(data, media_name="reference.jpg", reference_ordinal=3)
                self.assertEqual((info["width"], info["height"], info["pixels"]), (43, 29, 1247))
                self.assertEqual(info["format"], codec)
                self.assertEqual(info["mime_type"], {"PNG":"image/png", "JPEG":"image/jpeg", "WEBP":"image/webp"}[codec])
                self.assertEqual(info["bytes"], len(data))

    def test_lossless_and_alpha_webp_headers_match_the_decoder(self):
        for options in ({"lossless":True}, {"lossless":False}):
            with self.subTest(options=options):
                stream = BytesIO()
                with Image.new("RGBA", (39, 17), (10, 20, 30, 125)) as im:
                    im.save(stream, format="WEBP", **options)
                info = inspect_seedance_image_payload(stream.getvalue())
                self.assertEqual((info["width"], info["height"]), (39,17))

    def test_progressive_jpeg_is_valid(self):
        info = inspect_seedance_image_payload(image_bytes("JPEG", 25, 19, progressive=True))
        self.assertEqual((info["width"],info["height"]), (25,19))

    def test_exact_production_36_million_pixels_are_allowed(self):
        # Grayscale bounds test uses 36 MB of pixels, not a hundreds-of-MB RGB fixture.
        stream = BytesIO()
        with Image.new("L", (6000, 6000), 0) as image:
            image.save(stream, format="PNG")
        self.assertEqual(inspect_seedance_image_payload(stream.getvalue())["pixels"], MAX_IMAGE_PIXELS)

    def test_one_pixel_over_and_incident_dimensions_fail_before_decoding(self):
        for width,height in ((36_000_001,1),(8602,4301)):
            with self.subTest(dimensions=(width,height)), patch("PIL.Image.open") as decoder:
                with self.assertRaises(SeedanceImageLimitError) as caught:
                    inspect_seedance_image_payload(png_header(width,height),media_name="katurihouse_extr.jpg",reference_ordinal=3)
                decoder.assert_not_called()
                error=caught.exception
                self.assertEqual(error.code,"SEEDANCE_IMAGE_PIXEL_LIMIT")
                self.assertEqual(error.details["pixels"],width*height)
                self.assertIn("Image reference 3 (katurihouse_extr.jpg)",str(error))
                self.assertIn("36,000,000",str(error))

    def test_within_small_budget_decodes_and_one_pixel_over_is_rejected(self):
        data=image_bytes("PNG",17,13)
        self.assertEqual(_inspect_image(data,media_name="test.png",reference_ordinal=1,max_pixels=221,max_bytes=MAX_IMAGE_BYTES)["pixels"],221)
        with self.assertRaises(SeedanceImageLimitError) as caught:
            _inspect_image(data,media_name="test.png",reference_ordinal=1,max_pixels=220,max_bytes=MAX_IMAGE_BYTES)
        self.assertEqual(caught.exception.code,"SEEDANCE_IMAGE_PIXEL_LIMIT")

    def test_byte_limit_matches_broker_decimal_cap(self):
        data=image_bytes("PNG")
        self.assertEqual(_inspect_image(data,media_name="",reference_ordinal=1,max_pixels=MAX_IMAGE_PIXELS,max_bytes=len(data)+1)["bytes"],len(data))
        for maximum in (len(data),len(data)-1):
            with self.subTest(maximum=maximum), self.assertRaises(SeedanceImageLimitError) as caught:
                _inspect_image(data,media_name="",reference_ordinal=1,max_pixels=MAX_IMAGE_PIXELS,max_bytes=maximum)
            self.assertEqual(caught.exception.code,"SEEDANCE_IMAGE_BYTE_LIMIT")
        self.assertEqual(MAX_IMAGE_BYTES,30_000_000)

    def test_invalid_truncated_and_unsupported_media_cannot_be_published(self):
        malformed = (b"",b"not an image",b"<svg></svg>",image_bytes("PNG")[:-14],image_bytes("JPEG")[:45],image_bytes("WEBP")[:-1])
        for data in malformed:
            with self.subTest(data_length=len(data)), self.assertRaises(SeedanceImageLimitError) as caught:
                inspect_seedance_image_payload(data)
            self.assertEqual(caught.exception.code,"SEEDANCE_IMAGE_INVALID")

    def test_existing_animated_webp_transport_keeps_original_bytes(self):
        stream=BytesIO()
        with Image.new("RGB",(20,20),(255,0,0)) as first, Image.new("RGB",(20,20),(0,0,255)) as second:
            first.save(stream,format="WEBP",save_all=True,append_images=[second],duration=100,loop=0)
        value = stream.getvalue()
        before = hashlib.sha256(value).hexdigest()
        info = inspect_seedance_image_payload(value)
        self.assertEqual((info["width"], info["height"]), (20, 20))
        self.assertEqual(hashlib.sha256(value).hexdigest(), before)

    def test_existing_bmp_gif_and_tiff_formats_remain_accepted(self):
        for format_name in ("BMP", "GIF", "TIFF"):
            with self.subTest(format_name=format_name):
                info = inspect_seedance_image_payload(image_bytes(format_name))
                self.assertEqual(info["format"], format_name)
                self.assertLessEqual(info["pixels"], MAX_IMAGE_PIXELS)

    def test_original_bytes_and_pillow_global_limit_are_preserved(self):
        original=bytearray(image_bytes("PNG"))
        before=hashlib.sha256(original).hexdigest()
        global_limit=Image.MAX_IMAGE_PIXELS
        inspect_seedance_image_payload(original)
        with self.assertRaises(SeedanceImageLimitError):
            inspect_seedance_image_payload(png_header(8602,4301))
        self.assertEqual(hashlib.sha256(original).hexdigest(),before)
        self.assertEqual(Image.MAX_IMAGE_PIXELS,global_limit)

    def test_public_errors_never_echo_a_url_secret_or_parent_directory(self):
        for name in (r"C:\Private\Company\shot.jpg","https://host/private/shot.jpg?token=credential","authorization=secret-value"):
            with self.subTest(name=name),self.assertRaises(SeedanceImageLimitError) as caught:
                inspect_seedance_image_payload(png_header(8602,4301),media_name=name,reference_ordinal=4)
            message=str(caught.exception)
            self.assertNotIn("Private",message)
            self.assertNotIn("credential",message)
            self.assertNotIn("secret-value",message)
            self.assertNotIn("https://",message)
            self.assertIn("Image reference 4",message)

    def test_suggested_incident_dimensions_preserve_ratio_and_fit(self):
        self.assertEqual(suggested_seedance_image_dimensions(8602,4301),(8484,4242))
        self.assertEqual(suggested_seedance_image_dimensions(6000,6000),(6000,6000))
        for width,height in ((50001,70003),(1,36_000_001),(36_000_001,1),(100000,100000)):
            with self.subTest(dimensions=(width,height)):
                resized=suggested_seedance_image_dimensions(width,height)
                self.assertGreaterEqual(min(resized),1)
                self.assertLessEqual(resized[0]*resized[1],MAX_IMAGE_PIXELS)
                self.assertLessEqual(resized[0],width)
                self.assertLessEqual(resized[1],height)

    def test_unsupported_input_and_dimensions_raise_bounded_errors(self):
        with self.assertRaises(SeedanceImageLimitError):
            inspect_seedance_image_payload("raw data URL")
        for dimensions in ((True,1),(0,1),(-1,2),(1.5,4)):
            with self.subTest(dimensions=dimensions),self.assertRaises(ValueError):
                suggested_seedance_image_dimensions(*dimensions)


class SeedanceImagePipelineIntegrationRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "pixel_limits_five_generator_fixture",
            ROOT / "resources/tests/HMB_Seedance_Five_Agent_Result_Consistency_Regression.py",
        )
        cls.fixture = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = cls.fixture
        spec.loader.exec_module(cls.fixture)

    def setUp(self):
        import HMBImageAssetLibrary as image_assets

        self.temporary = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        projects = self.temporary / "Projects"
        self.project = projects / "katuri8" / "Ai_Ct_image"
        self.manifest = self.project / ".json" / image_assets.MANIFEST_NAMES[0]
        self.manifest.parent.mkdir(parents=True)
        self.enterContext(patch.object(image_assets, "PRODUCTION_PROJECTS_ROOT", projects.as_posix()))

    def register_images(self, paths):
        self.manifest.write_text(json.dumps({"assets": [
            {"path": path.relative_to(self.project).as_posix(), "asset_id": path.stem, "image_name": path.stem}
            for path in paths
        ]}), encoding="utf-8")

    def tearDown(self):
        while self.fixture.base.TEMPORARIES:
            self.fixture.base.TEMPORARIES.pop().cleanup()

    def batch(self, references):
        batch = self.fixture.Batch("katuri8", agent_count=0)
        target = self.fixture.t
        for node in batch.nodes:
            node.values.update({target.TASK_PARAMETER: target.TASK_REFERENCE_TO_VIDEO,
                                "input_mode": target.INPUT_MODE_MULTIMODAL_REFERENCES,
                                "reference_images": list(references)})
            node.parameter_values.update(node.values)
            # Use a content digest to verify the bytes supplied to Cloud without a network call.
            node._prepare_video_references_for_run = target.HMBSeedanceGeneration._prepare_video_references_for_run.__get__(node)
            node._create_gt_cloud_storage_driver = unittest.mock.Mock(return_value=object())
            node._upload_cloud_reference_bytes = lambda driver, content, name, **_opts: "https://storage.example/" + hashlib.sha256(content).hexdigest()
            node.bridge.require_seedance_features = unittest.mock.Mock(
                side_effect=lambda *, output_format, **_features: output_format,
            )
        return batch

    def test_five_oversized_third_registered_images_fail_before_cloud_or_billable_post(self):
        good = self.project / "character.png"
        good.write_bytes(image_bytes("PNG", 32, 16))
        bad = self.project / "oversized-background.png"
        stream = BytesIO()
        with Image.new("L", (8602, 4301), 0) as image:
            image.save(stream, format="PNG")
        bad.write_bytes(stream.getvalue())
        self.register_images((good, bad))
        before = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in (good, bad)}
        batch = self.batch([str(good), str(good), str(bad)])
        asyncio.run(batch.execute())
        messages = []
        for node in batch.nodes:
            self.assertIs(node.results[-1]["was_successful"], False)
            message = node.results[-1]["result_details"]
            self.assertNotIn("SEEDANCE_IMAGE_PIXEL_LIMIT", message)
            self.assertIn("가로·세로 300~6,000px", message)
            self.assertIn("참조 이미지 3번 (oversized-background.png)", message)
            self.assertIn("36,997,202", message)
            self.assertIn("36,000,000", message)
            messages.append(message)
            self.assertEqual(node.bridge.posts, [])
            self.assertEqual(node._temporary_video_uploads, [])
            node._create_gt_cloud_storage_driver.assert_not_called()
        self.assertEqual(len(set(messages)), 1)
        self.assertEqual({path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in (good, bad)}, before)

    def test_five_valid_registered_images_submit_original_bytes_without_mutation(self):
        paths = [self.project / ("image-" + str(number) + ".png") for number in range(1, 4)]
        contents = [image_bytes("PNG", 32 + number, 16 + number) for number in range(1, 4)]
        for path, content in zip(paths, contents):
            path.write_bytes(content)
        self.register_images(paths)
        batch = self.batch(list(map(str, paths)))
        # Rework one failed line with unchanged inputs alongside four fresh lines.
        first = batch.nodes[0]
        first._set_generation_recovery_checkpoint(
            stage="terminal", task_id="job-previous-failure", task_identity="broker_task",
            status="failed", terminal=True, params={"_hmb_render_input_sha256": first._render_authoring_digest()},
        )
        before = [deepcopy(node.values) for node in batch.nodes]
        asyncio.run(batch.execute())
        keys = []
        for node, authored in zip(batch.nodes, before):
            self.assertIs(node.results[-1]["was_successful"], True, node.results[-1])
            self.assertEqual(len(node.bridge.posts), 1)
            wire = node.bridge.posts[0]
            self.assertEqual(len(wire["image_urls"]), 3)
            for url, original in zip(wire["image_urls"], contents):
                self.assertEqual(url, "https://storage.example/" + hashlib.sha256(original).hexdigest())
            self.assertEqual(node.values, authored)
            keys.append(wire["client_request_id"])
        self.assertEqual(len(set(keys)), 5)
        self.assertEqual([path.read_bytes() for path in paths], contents)
        # A separate explicit Run on each completed line may reuse its inputs.
        # The five completed receipts must never swallow these five new clicks.
        for node in batch.nodes:
            # The fixture replaces the file publisher. Record the checkpoint that
            # the real publisher writes only after saving a verified local file.
            cp = node._set_generation_recovery_checkpoint(
                stage="local_succeeded", task_id=node.saved[-1][0], task_identity="broker_task",
                status="succeeded", params={"_hmb_render_input_sha256": node._render_authoring_digest()},
            )
            node._remember_completed_render(cp)
        asyncio.run(batch.execute())
        for node in batch.nodes:
            self.assertIs(node.results[-1]["was_successful"], True, node.results[-1])
            self.assertEqual(len(node.bridge.posts), 2)
            self.assertNotIn(node.bridge.posts[-1]["client_request_id"], keys)

    def test_invalid_data_uri_fails_before_cloud_or_billable_post(self):
        good = self.project / "character.png"
        good.write_bytes(image_bytes("PNG"))
        self.register_images((good,))
        invalid = "data:image/png;base64," + base64.b64encode(b"not an image").decode("ascii")
        batch = self.batch([str(good), str(good), invalid])
        asyncio.run(batch.execute())
        for node in batch.nodes:
            self.assertIs(node.results[-1]["was_successful"], False)
            message = node.results[-1]["result_details"]
            self.assertIn("소스 누락: 서버 프로젝트에 등록된 원본", message)
            self.assertIn("참조 이미지 3 (파일명 미제공)", message)
            self.assertNotIn(invalid, message)
            self.assertEqual(node.bridge.posts, [])
            node._create_gt_cloud_storage_driver.assert_not_called()

    def test_registered_wide_rgba_reference_uses_fitted_upload_without_editing_source(self):
        source = self.project / "wide-reference.png"
        with Image.new("RGBA", (6445, 3528), (20, 40, 60, 128)) as image:
            image.save(source)
        original = source.read_bytes()
        self.register_images((source,))
        target = self.fixture.t
        node = self.batch([str(source)]).nodes[0]
        uploads = []

        def capture(_driver, content, name, **options):
            uploads.append((content, name, options))
            return "https://storage.example/wide-reference.png"

        node._upload_cloud_reference_bytes = capture
        params = {**node._get_parameters(), "model_id": target.SEEDANCE_2_5_MODEL_ID, "project_id": "katuri8",
                  "reference_images": [str(source)]}
        prepared = node._prepare_video_references_for_run(node._registered_image_inputs(params))
        self.assertEqual(prepared["reference_images"], ["https://storage.example/wide-reference.png"])
        self.assertEqual(prepared["_hmb_image_fit_notices"], [
            "참조 이미지 1번 (wide-reference.png) · 원본 6,445×3,528px · 한 변 최대 6,000px 초과. "
            "렌더 전송본만 6,000×3,284px로 조정했습니다.",
        ])
        self.assertEqual(len(uploads), 1)
        encoded, name, _ = uploads[0]
        self.assertEqual(name, source.name)
        with Image.open(BytesIO(encoded)) as image:
            self.assertEqual(image.size, (6000, 3284))
            self.assertEqual(image.mode, "RGBA")
            self.assertEqual(image.getpixel((3000, 1600))[3], 128)
        self.assertEqual(source.read_bytes(), original)

    def test_https_reference_fails_at_original_gate_before_any_media_fetch(self):
        good = self.project / "character.png"
        good.write_bytes(image_bytes("PNG"))
        self.register_images((good,))
        url = "https://cdn.example/third-reference.png?signature=fixture-secret"
        batch = self.batch([str(good), str(good), url])
        for node in batch.nodes:
            node._cloud_reference_source = unittest.mock.Mock(side_effect=AssertionError("Media fetch was not authorized"))
        asyncio.run(batch.execute())
        for node in batch.nodes:
            self.assertIs(node.results[-1]["was_successful"], False)
            message = node.results[-1]["result_details"]
            self.assertIn("참조 이미지 3 (third-reference.png)", message)
            self.assertIn("소스 누락: 서버 프로젝트에 등록된 원본", message)
            self.assertNotIn("fixture-secret", message)
            self.assertEqual(node.bridge.posts, [])
            node._cloud_reference_source.assert_not_called()
            node._create_gt_cloud_storage_driver.assert_not_called()


if __name__ == "__main__":
    suite=unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    print(json.dumps({"status":"PASS" if result.wasSuccessful() else "FAIL","tests":result.testsRun,"failures":len(result.failures),"errors":len(result.errors)}))
    raise SystemExit(0 if result.wasSuccessful() else 1)
