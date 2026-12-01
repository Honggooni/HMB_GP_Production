"""Network-free tests of the exact isolated TOS helper and caller."""

import ast
import hashlib
import mimetypes
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest
from urllib.parse import urlparse


SOURCE = Path(__file__).resolve().parents[2] / "HMBSeedanceGeneration.py"
tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
helper_source = next(ast.literal_eval(stmt.value) for stmt in tree.body if isinstance(stmt, ast.Assign)
                     and getattr(stmt.targets[0], "id", "") == "_TOS_HELPER_SOURCE")
sender = next(stmt for stmt in tree.body if isinstance(stmt, ast.ClassDef) and stmt.name == "HMBSeedanceGeneration")
helper_defs = [stmt for stmt in ast.parse(helper_source).body if isinstance(stmt, ast.FunctionDef)]
upload_def = next(stmt for stmt in sender.body if getattr(stmt, "name", "") == "_upload_local_video_to_tos")
namespace = {**globals(), "Any": object, "TOS_TEMP_OBJECT_PREFIX": "griptape-references"}
exec(compile(ast.Module(body=[*helper_defs, upload_def], type_ignores=[]), str(SOURCE), "exec"), namespace)
reuse_or_create = namespace["reuse_or_create_blob"]
upload = namespace["_upload_local_video_to_tos"]


DATA = b"sample-media-bytes"
DIGEST = hashlib.sha256(DATA).hexdigest()
CANONICAL = "griptape-references/" + DIGEST[:32] + ".png"
LEGACY = "griptape-references/" + "a" * 32 + ".png"
OTHER = "griptape-references/" + "b" * 32 + ".png"


class StorageError(Exception):
    def __init__(self, status):
        self.status_code = status


class TestBucket:
    def __init__(self, files=()):
        self.files = dict(files)
        self.operations = []
        self.list_error = None
        self.race = False
        self.sign_error = False

    def head_object(self, bucket, key):
        self.operations.append(("HEAD", key))
        if key not in self.files:
            raise StorageError(404)
        return SimpleNamespace(content_length=len(self.files[key]), etag="same-opaque-etag")

    def get_object(self, bucket, key, *, if_match):
        self.operations.append(("GET", key))
        assert if_match == "same-opaque-etag"
        return iter((self.files[key][:3], self.files[key][3:]))

    def list_objects_type2(self, bucket, *, prefix, continuation_token, **kwargs):
        self.operations.append(("LIST", prefix))
        if self.list_error:
            raise StorageError(self.list_error)
        keys = list(self.files)
        page = keys[:1] if continuation_token is None else keys[1:]
        more = continuation_token is None and len(keys) > 1
        return SimpleNamespace(contents=[SimpleNamespace(key=key, size=len(self.files[key])) for key in page],
                               is_truncated=more, next_continuation_token="second" if more else None)

    def put_object_from_file(self, bucket, key, path, **kwargs):
        self.operations.append(("PUT", key))
        assert kwargs == {"content_type": "image/png", "content_length": len(DATA), "content_sha256": DIGEST,
                          "forbid_overwrite": True}
        data = Path(path).read_bytes()
        assert data == DATA
        self.files[key] = data
        if self.race:
            raise StorageError(409)
        return SimpleNamespace(status_code=200)

    def reuse_or_create_object(self, bucket, key, path, *, content_type, size, digest):
        return reuse_or_create(self, bucket, key, Path(path), content_type, size, digest)[0]

    def pre_signed_url(self, method, bucket, key, *, expires):
        self.operations.append(("SIGN", key))
        if self.sign_error:
            raise RuntimeError("signature unavailable")
        return SimpleNamespace(signed_url=f"https://approved.test/{key}?sig={len(self.operations)}")

    def delete_object(self, *args):
        raise AssertionError("A shared reference must never enter the delete path")


class TOSReuse(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(folder) / "reference.png"
        self.path.write_bytes(DATA)

    def run_helper(self, storage):
        return reuse_or_create(storage, "fixture", CANONICAL, self.path, "image/png", len(DATA), DIGEST)

    def sign(self, storage):
        owner = SimpleNamespace(_temporary_tos_video_uploads=[],
            _append_cloud_upload_proof=lambda url, digest, size: f"{url}#hmb-v1={digest}:{size}")
        module = SimpleNamespace(HttpMethodType=SimpleNamespace(Http_Method_Get="GET"))
        url = upload(owner, self.path, {"tos_url_validity_seconds": 3600, "_hmb_tos_reference_host": "approved.test"},
                     (module, storage, "fixture"), content_type="image/png")
        self.assertFalse(owner._temporary_tos_video_uploads)
        return url

    def test_existing_object_requires_content_not_etag_or_size(self):
        storage = TestBucket(((OTHER, b"x" * len(DATA)), (LEGACY, DATA)))
        self.assertEqual(self.run_helper(storage), (LEGACY, "reused"))
        self.assertEqual([key for verb, key in storage.operations if verb == "GET"], [OTHER, LEGACY])
        self.assertFalse(any(verb == "PUT" for verb, _ in storage.operations))

    def test_two_consumers_share_one_put_and_get_fresh_signatures(self):
        storage = TestBucket()
        first, second = self.sign(storage), self.sign(storage)
        self.assertNotEqual(first, second)
        self.assertTrue(first.endswith(f"#hmb-v1={DIGEST}:{len(DATA)}"))
        self.assertEqual([key for verb, key in storage.operations if verb == "PUT"], [CANONICAL])
        self.assertEqual(storage.files[CANONICAL], DATA)

    def test_signature_failure_preserves_object_for_later_consumer(self):
        storage = TestBucket()
        storage.sign_error = True
        with self.assertRaisesRegex(RuntimeError, "signature unavailable"):
            self.sign(storage)
        storage.sign_error = False
        self.sign(storage)
        self.assertEqual([key for verb, key in storage.operations if verb == "PUT"], [CANONICAL])

    def test_listing_denial_prevents_new_upload(self):
        storage = TestBucket()
        storage.list_error = 403
        with self.assertRaises(StorageError):
            self.run_helper(storage)
        self.assertFalse(any(verb == "PUT" for verb, _ in storage.operations))

    def test_condition_conflict_verifies_the_object_that_won(self):
        storage = TestBucket()
        storage.race = True
        self.assertEqual(self.run_helper(storage), (CANONICAL, "reused"))
        self.assertIn(("GET", CANONICAL), storage.operations)

    def test_hash_conflict_preserves_existing_object(self):
        wrong = b"x" * len(DATA)
        storage = TestBucket(((CANONICAL, wrong),))
        with self.assertRaisesRegex(ValueError, "content-addressed object conflict"):
            self.run_helper(storage)
        self.assertEqual(storage.files[CANONICAL], wrong)
        self.assertFalse(any(verb == "PUT" for verb, _ in storage.operations))

    def test_local_path_mutation_prevents_new_upload(self):
        storage = TestBucket()
        self.path.write_bytes(b"x" * len(DATA))
        with self.assertRaisesRegex(ValueError, "file changed"):
            self.run_helper(storage)
        self.assertFalse(any(verb == "PUT" for verb, _ in storage.operations))


if __name__ == "__main__":
    unittest.main()
