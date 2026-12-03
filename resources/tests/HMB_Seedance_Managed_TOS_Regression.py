"""No-network coverage of the Broker-managed TOS upload contract."""

from __future__ import annotations

import asyncio
import hashlib
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import urlencode

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import _hmb_managed_tos as tos


HOST = "unit-bucket.tos-ap-southeast-1.volces.com"
REGION = "ap-southeast-1"
AUTH_DIGEST = "a" * 64
UPLOAD_SIGNED_HEADERS = "content-length;content-type;host;x-tos-forbid-overwrite;x-tos-meta-hmb-sha256"


def signed_url(key, *, headers="host", expires=172800, proof=""):
    date = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    query = urlencode({"X-Tos-Algorithm": "TOS4-HMAC-SHA256", "X-Tos-Date": date,
                      "X-Tos-Credential": f"fixture/{date[:8]}/{REGION}/tos/request",
                      "X-Tos-Expires": str(expires), "X-Tos-SignedHeaders": headers,
                      "X-Tos-Signature": "f" * 64})
    return f"https://{HOST}/{key}?{query}{proof}"


def offered(item, *, token="b", suffix="png", reuse=False):
    key = f"griptape-references/{token * 32}.{suffix}"
    digest, size = item["sha256"], item["bytes"]
    upload = None if reuse else {
        "method": "PUT", "url": signed_url(key, headers=UPLOAD_SIGNED_HEADERS, expires=900),
        "headers": {"Content-Type": item["content_type"], "Content-Length": str(size),
                    "x-tos-forbid-overwrite": "true", "x-tos-meta-hmb-sha256": digest},
    }
    return {**item, "object_key": key, "upload": upload,
            "reference_url": signed_url(key, proof=f"#hmb-v1={digest}:{size}")}


def conflict_proof(row):
    return {"_http_status": 200, "provider_submitted": False, "files": [{
        "field": row["field"], "index": 0, "expected_sha256": row["sha256"], "expected_bytes": row["bytes"],
        "attempts": [{"http": 200, "result": "ok", "sha256": row["sha256"], "bytes": row["bytes"]}],
    }]}


class ManagedTOSContract(unittest.TestCase):
    def stage(self, entries, *, planner=None, storage=None, conflict=None, check_live=lambda: None):
        self.puts = []

        def broker(method, path, *, payload, timeout, expected_auth_digest):
            self.assertEqual(method, "POST")
            self.assertEqual(expected_auth_digest, AUTH_DIGEST)
            self.assertGreater(timeout, 0)
            if path == tos.PREPARE_PATH:
                self.assertEqual(set(payload), {"items"})
                self.requested = payload["items"]
                for item in self.requested:
                    self.assertEqual(set(item), {"field", "sha256", "bytes", "content_type"})
                result = ((planner or (lambda rows: [offered(row) for row in rows]))(self.requested))
                self.offers = result
                return {"_http_status": 200, "items": result}
            self.assertEqual(path, tos.CLOUD_REFERENCE_PREFLIGHT_PATH)
            self.assertIsNotNone(conflict)
            return conflict(payload)

        def receive(request):
            self.puts.append(request)
            self.assertEqual(request.method, "PUT")
            self.assertEqual(request.url.scheme, "https")
            self.assertEqual(request.url.host, HOST)
            self.assertFalse(request.url.fragment)
            self.assertNotIn("authorization", request.headers)
            self.assertNotIn("cookie", request.headers)
            self.assertEqual(request.headers["x-tos-forbid-overwrite"], "true")
            self.assertEqual(request.headers["content-length"], str(len(request.content)))
            self.assertEqual(request.headers["x-tos-meta-hmb-sha256"], hashlib.sha256(request.content).hexdigest())
            return storage(request) if storage else httpx.Response(200)

        bridge = Mock()
        bridge._request_json.side_effect = broker
        self.bridge = bridge
        with patch.object(tos.httpx, "HTTPTransport", return_value=httpx.MockTransport(receive)) as factory:
            self.transport = factory
            return tos.stage_references(bridge, host=HOST, expected_auth_digest=AUTH_DIGEST,
                                        entries=entries, check_live=check_live)

    def test_exact_capability(self):
        capability = {"path": tos.PREPARE_PATH, "max_items": 64, "put_expires_seconds": 900,
                      "get_expires_seconds": 172800}
        self.assertTrue(tos.managed_upload_advertised(capability))
        for invalid in (None, {}, dict(capability, path=tos.PREPARE_PATH.replace("/v1/", "/v3/")),
                        dict(capability, max_items=True), dict(capability, put_expires_seconds=901)):
            with self.subTest(invalid=invalid):
                self.assertFalse(tos.managed_upload_advertised(invalid))

    def test_mixed_put_and_existing_reuse_uses_exact_bytes_and_order(self):
        def planner(rows):
            return [offered(rows[0]), offered(rows[1], token="c", suffix="mov"),
                    offered(rows[2], token="d", suffix="mp3", reuse=True)]

        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder, "source.mov")
            source.write_bytes(b"video media")
            results = self.stage([("image_urls", "image/png", b"image media"),
                                  ("video_urls", "video/quicktime", source),
                                  ("audio_urls", "audio/mpeg", b"audio media")], planner=planner,
                                 storage=lambda _: httpx.Response(200, headers={"Set-Cookie": "private=fixture"}))
        self.transport.assert_called_once_with(trust_env=False, retries=0)
        self.bridge._request_json.assert_called_once()
        self.assertEqual(results, [row["reference_url"] for row in self.offers])
        self.assertEqual([request.content for request in self.puts], [b"image media", b"video media"])

    def test_repeated_object_puts_once_and_verified_reuse_skips_all(self):
        entries = [("first_frame", "image/png", b"same"), ("last_frame", "image/png", b"same")]
        for reuse in (False, True):
            with self.subTest(already_present=reuse):
                result = self.stage(entries, planner=lambda rows: [offered(rows[0]), offered(rows[1], reuse=reuse)])
                self.assertEqual(len(result), 2)
                self.assertEqual(len(self.puts), 0 if reuse else 1)
                if reuse:
                    self.transport.assert_not_called()

    def test_inconsistent_duplicate_object_scope_fails_before_put(self):
        with self.assertRaisesRegex(RuntimeError, "전송 계획"):
            self.stage([("image_urls", "image/png", b"first"), ("image_urls", "image/png", b"second")])
        self.transport.assert_not_called()

    def test_entire_bad_plan_is_rejected_before_any_put(self):
        def bad_url(row, name, old, new):
            target = row if name == "reference_url" else row["upload"]
            target[name] = target[name].replace(old, new)

        updates = {
            "mismatched requested bytes": lambda item: item.update(bytes=99),
            "mismatched requested MIME": lambda item: item.update(content_type="image/jpeg"),
            "cross-origin GET": lambda item: bad_url(item, "reference_url", HOST, "outside.invalid"),
            "cross-origin PUT": lambda item: bad_url(item, "url", HOST, "outside.invalid"),
            "port": lambda item: bad_url(item, "url", HOST, HOST + ":443"),
            "wrong URL object": lambda item: bad_url(item, "url", "c" * 32, "e" * 32),
            "wrong reference proof": lambda item: bad_url(item, "reference_url", "#hmb-v1=", "#hmb-v1=0"),
            "excess PUT lifetime": lambda item: bad_url(item, "url", "Expires=900", "Expires=901"),
            "unsigned header substitution": lambda item: bad_url(item, "url", urlencode({"h": UPLOAD_SIGNED_HEADERS})[2:], "host"),
            "unapproved bearer header": lambda item: item["upload"]["headers"].update(Authorization="fixture"),
            "missing overwrite protection": lambda item: item["upload"]["headers"].pop("x-tos-forbid-overwrite"),
            "wrong overwrite protection": lambda item: item["upload"]["headers"].update({"x-tos-forbid-overwrite": "false"}),
            "incorrect upload verb": lambda item: item["upload"].update(method="POST"),
        }
        for name, update in updates.items():
            with self.subTest(name=name):
                def planner(rows):
                    first, second = offered(rows[0]), offered(rows[1], token="c")
                    update(second)
                    return [first, second]

                with self.assertRaisesRegex(RuntimeError, "전송 계획"):
                    self.stage([("image_urls", "image/png", b"first"), ("image_urls", "image/png", b"second")],
                               planner=planner)
                self.transport.assert_not_called()

    def test_storage_redirect_is_never_followed(self):
        with self.assertRaisesRegex(RuntimeError, "HTTP 307"):
            self.stage([("image_urls", "image/png", b"first")],
                       storage=lambda _: httpx.Response(307, headers={"Location": "https://outside.invalid/upload"}))
        self.assertEqual(len(self.puts), 1)
        self.bridge._request_json.assert_called_once()

    def test_409_requires_existing_broker_proof_even_for_first_frame(self):
        def existing(body):
            self.assertEqual(body, {"first_frame": [self.offers[0]["reference_url"]]})
            return conflict_proof(self.requested[0])

        result = self.stage([("first_frame", "image/png", b"same")], storage=lambda _: httpx.Response(409),
                            conflict=existing)
        self.assertEqual(result, [self.offers[0]["reference_url"]])
        self.assertEqual(len(self.puts), 1)
        self.assertEqual(self.bridge._request_json.call_count, 2)

    def test_transient_put_replays_the_same_object_and_proves_uncertain_write(self):
        def storage(request):
            if len(self.puts) == 1:
                return httpx.Response(408)
            if len(self.puts) == 2:
                raise httpx.ReadTimeout("uncertain response", request=request)
            return httpx.Response(409)

        with tempfile.TemporaryDirectory() as folder, patch.object(tos, "sleep") as delay:
            source = Path(folder, "source.mov")
            source.write_bytes(b"video media")
            results = self.stage(
                [("video_urls", "video/quicktime", source)],
                planner=lambda rows: [offered(rows[0], suffix="mov")],
                storage=storage, conflict=lambda _: conflict_proof(self.requested[0]),
            )
        self.assertEqual(results, [self.offers[0]["reference_url"]])
        self.assertEqual([call.args[0] for call in delay.call_args_list], [1.0, 2.0])
        self.assertEqual(len(self.puts), 3)
        self.assertEqual(len({(request.url, request.content) for request in self.puts}), 1)
        self.assertEqual(self.bridge._request_json.call_count, 2)

    def test_transient_put_stops_after_the_bounded_attempts(self):
        with patch.object(tos, "sleep"), self.assertRaisesRegex(RuntimeError, "HTTP 503"):
            self.stage([("image_urls", "image/png", b"same")], storage=lambda _: httpx.Response(503))
        self.assertEqual(len(self.puts), 3)
        self.bridge._request_json.assert_called_once()

    def test_malformed_409_proof_and_other_failure_never_return_reference(self):
        def wrong_digest(_):
            evidence = conflict_proof(self.requested[0])
            evidence["files"][0]["attempts"][0]["sha256"] = "f" * 64
            return evidence

        with self.assertRaisesRegex(RuntimeError, "참조와 일치하지"):
            self.stage([("image_urls", "image/png", b"same")], storage=lambda _: httpx.Response(409),
                       conflict=wrong_digest)
        self.assertEqual(len(self.puts), 1)
        with self.assertRaisesRegex(RuntimeError, "HTTP 412"):
            self.stage([("image_urls", "image/png", b"same")], storage=lambda _: httpx.Response(412))
        self.bridge._request_json.assert_called_once()

    def test_changed_original_refused_before_upload_and_cancellation_is_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder, "original.mov")
            source.write_bytes(b"initial")

            def replace_after_plan(rows):
                source.write_bytes(b"changed")
                return [offered(rows[0], suffix="mov")]

            with self.assertRaisesRegex(ValueError, "파일 내용이 변경"):
                self.stage([("video_urls", "video/quicktime", source)], planner=replace_after_plan)
        self.assertEqual(self.puts, [])

        def cancel_after_put():
            if self.puts:
                raise asyncio.CancelledError()

        with self.assertRaises(asyncio.CancelledError):
            self.stage([("image_urls", "image/png", b"same")], check_live=cancel_after_put)
        self.assertEqual(len(self.puts), 1)

    def test_transport_error_never_includes_signed_upload_url(self):
        def fail(request):
            raise httpx.ConnectError(str(request.url), request=request)

        with patch.object(tos, "sleep"), self.assertRaisesRegex(RuntimeError, "통신 오류") as error:
            self.stage([("image_urls", "image/png", b"same")], storage=fail)
        self.assertEqual(len(self.puts), 3)
        self.assertNotIn(HOST, str(error.exception))
        self.assertTrue(error.exception.__suppress_context__)


if __name__ == "__main__":
    unittest.main()
