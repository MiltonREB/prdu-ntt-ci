import asyncio
import unittest
import base64
from concurrent.futures import ThreadPoolExecutor
import json
import os
import threading
import time
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from prdu_ntt import api


class FakeEngine:
    block_calls = False
    execution_started = threading.Event()
    release_execution = threading.Event()
    call_count = 0
    call_lock = threading.Lock()

    def __init__(self, **_):
        pass

    def correlate(self, bits, mode):
        with type(self).call_lock:
            type(self).call_count += 1
        if self.block_calls:
            self.execution_started.set()
            if not self.release_execution.wait(timeout=5):
                raise RuntimeError("test execution was not released")
        if mode not in ("auto", "single", "resident"):
            raise ValueError("invalid mode")
        if bits != b"\x00\x01":
            raise ValueError("invalid binary input")
        import numpy as np

        return np.array([0, 0, 1], dtype=np.uint32)

    def close(self):
        pass


class RestApiTests(unittest.TestCase):
    def setUp(self):
        FakeEngine.block_calls = False
        FakeEngine.execution_started = threading.Event()
        FakeEngine.release_execution = threading.Event()
        FakeEngine.call_count = 0
        self.token = "prl06-test-token-with-at-least-32-characters"
        self.env_patch = patch.dict(os.environ, {"PRDU_NTT_API_TOKEN": self.token})
        self.env_patch.start()
        self.queue_patch = patch.object(api, "_API_QUEUE_CAPACITY", 1)
        self.queue_patch.start()
        self.engine_patch = patch.object(api, "UnifiedNTTEngine", FakeEngine)
        self.engine_patch.start()
        self.client_context = TestClient(api.app)
        self.client = self.client_context.__enter__()

    def tearDown(self):
        FakeEngine.release_execution.set()
        self.client_context.__exit__(None, None, None)
        self.engine_patch.stop()
        self.queue_patch.stop()
        self.env_patch.stop()

    def authorized(self, **headers):
        normalized = {key.replace("_", "-"): value for key, value in headers.items()}
        return {"authorization": f"Bearer {self.token}", **normalized}

    def test_requires_valid_bearer_token(self):
        response = self.client.post(
            "/v1/correlate",
            content=b"\x00\x01",
            headers={"content-type": "application/octet-stream"},
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["www-authenticate"], "Bearer")
        response = self.client.post(
            "/v1/correlate",
            content=b"\x00\x01",
            headers=self.authorized(authorization="Bearer invalid"),
        )
        self.assertEqual(response.status_code, 401)
    def test_health_endpoint_is_unauthenticated_and_minimal(self):
        response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_binary_response(self):
        response = self.client.post(
            "/v1/correlate",
            content=b"\x00\x01",
            headers=self.authorized(content_type="application/octet-stream"),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"],
                         "application/vnd.prdu.correlation-u32le")
        self.assertEqual(response.content, b"\x00" * 8 + b"\x01\x00\x00\x00")
        self.assertEqual(response.headers["x-correlation-length"], "3")
        self.assertEqual(response.headers["x-lag-first"], "-1")
        self.assertEqual(response.headers["x-lag-last"], "1")

    def test_repeated_requests_remain_consistent_and_release_capacity(self):
        headers = self.authorized(content_type="application/octet-stream")
        for _ in range(32):
            response = self.client.post(
                "/v1/correlate", content=b"\x00\x01", headers=headers
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.content, b"\x00" * 8 + b"\x01\x00\x00\x00")
            self.assertEqual(api.app.state.correlation_queue.qsize(), 0)

    def test_json_base64_input_still_returns_binary(self):
        response = self.client.post(
            "/v1/correlate",
            json={"bits": base64.b64encode(b"\x00\x01").decode("ascii")},
            headers=self.authorized(),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"],
                         "application/vnd.prdu.correlation-u32le")
        self.assertEqual(len(response.content), 12)

    def test_rejects_wrong_content_type_invalid_data_and_oversized_body(self):
        response = self.client.post(
            "/v1/correlate", content=b"\x00\x01", headers=self.authorized()
        )
        self.assertEqual(response.status_code, 415)
        response = self.client.post(
            "/v1/correlate",
            content=b"\x00\x00",
            headers=self.authorized(content_type="application/octet-stream"),
        )
        self.assertEqual(response.status_code, 422)
        response = self.client.post(
            "/v1/correlate",
            content=b"x" * (6 * 1024 * 1024 + 1),
            headers=self.authorized(content_type="application/octet-stream"),
        )
        self.assertEqual(response.status_code, 413)
        response = self.client.post(
            "/v1/correlate",
            content=json.dumps({"bits": "not-base64"}),
            headers=self.authorized(content_type="application/json"),
        )
        self.assertEqual(response.status_code, 400)

    def test_invalid_mode_is_not_a_success_response(self):
        response = self.client.post(
            "/v1/correlate?mode=invalid",
            content=b"\x00\x01",
            headers=self.authorized(content_type="application/octet-stream"),
        )
        self.assertEqual(response.status_code, 422)

    def test_native_execution_does_not_block_loop_and_queue_is_bounded(self):
        FakeEngine.block_calls = True
        headers = self.authorized(content_type="application/octet-stream")
        def post():
            return self.client.post(
                "/v1/correlate", content=b"\x00\x01", headers=headers
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(post)
            self.assertTrue(FakeEngine.execution_started.wait(timeout=2))

            second = pool.submit(post)
            deadline = time.monotonic() + 2
            while api.app.state.correlation_queue.qsize() != 1:
                if time.monotonic() >= deadline:
                    self.fail("second request did not enter the bounded queue")
                time.sleep(0.01)

            saturated = self.client.post(
                "/v1/correlate", content=b"\x00\x01", headers=headers
            )
            self.assertEqual(saturated.status_code, 503)
            self.assertEqual(saturated.headers["retry-after"], "1")
            self.assertEqual(self.client.get("/healthz").status_code, 200)

            FakeEngine.release_execution.set()
            self.assertEqual(first.result(timeout=3).status_code, 200)
            self.assertEqual(second.result(timeout=3).status_code, 200)


class ApiConfigurationTests(unittest.TestCase):
    def test_rejects_short_token_at_startup(self):
        with patch.dict(os.environ, {"PRDU_NTT_API_TOKEN": "short"}):
            with self.assertRaisesRegex(RuntimeError, "at least 32"):
                with TestClient(api.app):
                    self.fail("API startup unexpectedly accepted a short token")


class RestCancellationTests(unittest.TestCase):
    def test_cancelled_active_and_queued_rest_requests_do_not_run_queued_work(self):
        async def exercise_cancellation():
            with patch.dict(os.environ, {
                "PRDU_NTT_API_TOKEN": "prl06-test-token-with-at-least-32-characters",
            }), patch.object(api, "UnifiedNTTEngine", FakeEngine), patch.object(
                api, "_API_QUEUE_CAPACITY", 1
            ):
                FakeEngine.block_calls = True
                FakeEngine.execution_started = threading.Event()
                FakeEngine.release_execution = threading.Event()
                FakeEngine.call_count = 0
                async with api.lifespan(api.app):
                    transport = httpx.ASGITransport(app=api.app)
                    async with httpx.AsyncClient(
                        transport=transport, base_url="http://test"
                    ) as client:
                        headers = {
                            "authorization": (
                                "Bearer prl06-test-token-with-at-least-32-characters"
                            ),
                            "content-type": "application/octet-stream",
                        }
                        first = asyncio.create_task(client.post(
                            "/v1/correlate", content=b"\x00\x01", headers=headers
                        ))
                        started = await asyncio.to_thread(
                            FakeEngine.execution_started.wait, 2
                        )
                        if not started:
                            raise AssertionError("first request did not start execution")
                        queued = asyncio.create_task(client.post(
                            "/v1/correlate", content=b"\x00\x01", headers=headers
                        ))
                        deadline = asyncio.get_running_loop().time() + 2
                        while api.app.state.correlation_queue.qsize() != 1:
                            if asyncio.get_running_loop().time() >= deadline:
                                raise AssertionError(
                                    "second request did not enter the bounded queue"
                                )
                            await asyncio.sleep(0.01)
                        queued.cancel()
                        try:
                            await queued
                        except asyncio.CancelledError:
                            pass
                        else:
                            raise AssertionError("queued REST request was not cancelled")
                        first.cancel()
                        try:
                            await first
                        except asyncio.CancelledError:
                            pass
                        else:
                            raise AssertionError("active REST request was not cancelled")
                        FakeEngine.release_execution.set()
                        await asyncio.wait_for(
                            api.app.state.correlation_queue.join(), timeout=3
                        )
                        if FakeEngine.call_count != 1:
                            raise AssertionError(
                                "cancellation call count was "
                                f"{FakeEngine.call_count}, expected one active request"
                            )

        asyncio.run(exercise_cancellation())


if __name__ == "__main__":
    unittest.main()
