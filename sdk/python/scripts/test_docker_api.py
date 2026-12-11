import argparse
import base64
import http.client
import json
import os
import platform
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def request(url, data=None, headers=None):
    call = urllib.request.Request(url, data=data, headers=headers or {})
    try:
        with urllib.request.urlopen(call, timeout=30) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read()


def request_with_declared_length(path, length, headers):
    connection = http.client.HTTPConnection("127.0.0.1", 8000, timeout=30)
    try:
        connection.putrequest("POST", path)
        for name, value in headers.items():
            connection.putheader(name, value)
        connection.putheader("Content-Length", str(length))
        connection.endheaders()
        response = connection.getresponse()
        return response.status, response.headers, response.read()
    finally:
        connection.close()


def docker_resource_evidence():
    container = os.environ.get("PRL06_DOCKER_CONTAINER", "")
    if not container:
        raise RuntimeError("PRL06_DOCKER_CONTAINER is not configured")
    memory = int(subprocess.check_output(
        ["docker", "inspect", "--format", "{{.HostConfig.Memory}}", container],
        text=True,
    ).strip())
    nano_cpus = int(subprocess.check_output(
        ["docker", "inspect", "--format", "{{.HostConfig.NanoCpus}}", container],
        text=True,
    ).strip())
    stats = json.loads(subprocess.check_output(
        ["docker", "stats", "--no-stream", "--format", "{{json .}}", container],
        text=True,
    ))
    if memory != 1024 * 1024 * 1024 or nano_cpus != 2_000_000_000:
        raise AssertionError(
            f"unexpected container limits: memory={memory}, nano_cpus={nano_cpus}"
        )
    if not isinstance(stats, dict) or not {
        "CPUPerc", "MemUsage", "MemPerc",
    }.issubset(stats):
        raise AssertionError("Docker resource snapshot is incomplete")
    return {
        "memory_limit_bytes": memory,
        "nano_cpus_limit": nano_cpus,
        "stats": stats,
    }


def native_saturation(url, auth):
    saturation_length = 1 << 20
    saturation_body = bytes([0, 1]) * (saturation_length // 2)
    # 32 simultaneous requests, not 10: with 9 admission slots and a warm plan
    # cache, ten requests can all be admitted inside the 50 ms admission window
    # on a fast runner, so the ten-request probe does not exercise the bound.
    saturation_requests = 32
    barrier = threading.Barrier(saturation_requests)

    def saturated_request():
        barrier.wait(timeout=10)
        started = time.perf_counter_ns()
        status, headers, body = request(
            url + "/v1/correlate",
            saturation_body,
            {**auth, "Content-Type": "application/octet-stream"},
        )
        return {
            "status": status,
            "latency_ns": time.perf_counter_ns() - started,
            "response_bytes": len(body),
            "valid_response": (
                headers.get("X-Correlation-Length")
                == str(2 * saturation_length - 1)
                and len(body) == (2 * saturation_length - 1) * 4
            ) if status == 200 else status == 503,
        }

    with ThreadPoolExecutor(max_workers=saturation_requests) as pool:
        return list(pool.map(lambda _: saturated_request(), range(saturation_requests)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    token = os.environ.get("PRDU_NTT_API_TOKEN", "")
    if len(token) < 32:
        raise RuntimeError("PRDU_NTT_API_TOKEN is not configured for the Docker test")

    checks = []

    def check(name, expected_status, operation, validate=None):
        started = time.perf_counter_ns()
        status, headers, body = operation()
        latency_ns = time.perf_counter_ns() - started
        passed = status == expected_status and (validate is None or validate(headers, body))
        checks.append({
            "case": name,
            "expected_status": expected_status,
            "actual_status": status,
            "status": "PASS" if passed else "FAIL",
            "response_bytes": len(body),
            "latency_ns": latency_ns,
        })
        if not passed:
            raise AssertionError(f"{name}: expected HTTP {expected_status}, got {status}")
        return headers, body

    url = "http://127.0.0.1:8000"
    auth = {"Authorization": f"Bearer {token}"}
    resource_evidence = None
    try:
        check(
            "healthz",
            200,
            lambda: request(url + "/healthz"),
            lambda _, body: json.loads(body) == {"status": "ok"},
        )
        check(
            "missing-token-rejected",
            401,
            lambda: request(
                url + "/v1/correlate",
                b"\x00\x01",
                {"Content-Type": "application/octet-stream"},
            ),
        )
        for name, headers, body in (
            (
                "binary",
                {**auth, "Content-Type": "application/octet-stream"},
                b"\x00\x01",
            ),
            (
                "json-base64",
                {**auth, "Content-Type": "application/json"},
                json.dumps({"bits": base64.b64encode(b"\x00\x01").decode("ascii")})
                .encode("ascii"),
            ),
        ):
            check(
                name,
                200,
                lambda headers=headers, body=body: request(
                    url + "/v1/correlate", body, headers
                ),
                lambda response_headers, response_body: (
                    response_headers.get_content_type()
                    == "application/vnd.prdu.correlation-u32le"
                    and response_headers.get("X-Correlation-Length") == "3"
                    and response_headers.get("X-Lag-First") == "-1"
                    and response_headers.get("X-Lag-Last") == "1"
                    and response_body == struct.pack("<3I", 0, 0, 1)
                ),
            )
        check(
            "invalid-input",
            422,
            lambda: request(
                url + "/v1/correlate",
                b"\x00\x00",
                {**auth, "Content-Type": "application/octet-stream"},
            ),
        )
        check(
            "unsupported-media-type",
            415,
            lambda: request(
                url + "/v1/correlate",
                b"\x00\x01",
                {**auth, "Content-Type": "text/plain"},
            ),
        )
        check(
            "oversized-content-length-rejected",
            413,
            lambda: request_with_declared_length(
                "/v1/correlate",
                6 * 1024 * 1024 + 1,
                {**auth, "Content-Type": "application/octet-stream"},
            ),
        )
        for index in range(32):
            check(
                f"stability-request-{index + 1}",
                200,
                lambda: request(
                    url + "/v1/correlate",
                    b"\x00\x01",
                    {**auth, "Content-Type": "application/octet-stream"},
                ),
                lambda response_headers, response_body: (
                    response_headers.get("X-Correlation-Length") == "3"
                    and response_body == struct.pack("<3I", 0, 0, 1)
                ),
            )
        stability_checks = [
            item for item in checks
            if item["case"].startswith("stability-request-")
        ]
        checks.append({
            "case": "stability-32",
            "requests": len(stability_checks),
            "latency_ns": [
                item["latency_ns"] for item in stability_checks
            ],
            "status": (
                "PASS" if len(stability_checks) == 32
                and all(item["status"] == "PASS" for item in stability_checks)
                else "FAIL"
            ),
        })

        saturation_results = native_saturation(url, auth)
        saturation_statuses = [item["status"] for item in saturation_results]
        saturation_passed = (
            200 in saturation_statuses
            and 503 in saturation_statuses
            and all(item["valid_response"] for item in saturation_results)
            and all(status in (200, 503) for status in saturation_statuses)
        )
        checks.append({
            "case": "native-saturation",
            "requests": len(saturation_results),
            "accepted": saturation_statuses.count(200),
            "rejected": saturation_statuses.count(503),
            "latency_ns": [item["latency_ns"] for item in saturation_results],
            "response_bytes": [
                item["response_bytes"] for item in saturation_results
            ],
            "status": "PASS" if saturation_passed else "FAIL",
        })
        if not saturation_passed:
            raise AssertionError(
                f"native saturation failed with HTTP statuses {saturation_statuses}"
            )
        resource_evidence = docker_resource_evidence()
    except Exception as error:
        result = {
            "schema": "prl06-docker-api-v1",
            "repository_commit": os.environ.get("GITHUB_SHA", "local"),
            "run_id": os.environ.get("GITHUB_RUN_ID", "local"),
            "platform": platform.system(),
            "status": "FAIL",
            "checks": checks,
            "resource_limits": resource_evidence,
            "error_type": type(error).__name__,
            "error": str(error),
        }
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2))
        raise

    result = {
        "schema": "prl06-docker-api-v1",
        "repository_commit": os.environ.get("GITHUB_SHA", "local"),
        "run_id": os.environ.get("GITHUB_RUN_ID", "local"),
        "platform": platform.system(),
        "status": "PASS",
        "checks": checks,
        "resource_limits": resource_evidence,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
