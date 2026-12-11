# Python wheel and HTTP service

The wheel is platform-specific and contains the Python API plus the native
PRL-06 adapter, frozen N08.9/N09.2.1/N09.3 libraries, isolated PRL-05.3
workspace derivative, thread router, and required OpenMP runtime files. Build one
wheel per target platform; do not copy a Windows
wheel to Linux or vice versa.

The Linux x86-64 wheel requires glibc 2.38 or newer.

```text
from prdu_ntt import UnifiedNTTEngine

with UnifiedNTTEngine(requested_threads=4) as engine:
    coefficients = engine.correlate(bytes([0, 1, 0, 1]), mode="auto")
```

Inputs must be exact `bytes` containing balanced binary values, with even length
from 2 through 2^22. Results are independent `numpy.uint32` arrays with `2L-1`
coefficients ordered from lag `-(L-1)` through `L-1`. Supported modes are
`auto`, `single`, `resident`, and `workspace`. The workspace mode uses an
isolated PRL-05.3 derivative with a separate 32 MiB retained-scratch budget.
`stats()` reports retained table and workspace accounting and cache/fallback
counters. The 128 MiB table budget is not a process RSS limit.

The optional `prdu_ntt.api:app` service requires `PRDU_NTT_API_TOKEN` to be set
to at least 32 printable ASCII characters at startup. Correlation requests must include
`Authorization: Bearer <token>`; missing or invalid tokens receive 401. The
unauthenticated `/healthz` endpoint reports only availability. The API accepts:

- `application/octet-stream`: raw binary input.
- `application/json`: exactly `{"bits":"<base64>"}`.

Both formats return binary little-endian uint32 correlation coefficients with
`X-Correlation-Length`, `X-Lag-First`, and `X-Lag-Last` headers. The service
rejects bodies larger than 6 MiB before decoding or processing. Invalid input
returns a 4xx response; a native execution failure returns 500 and is not
silently treated as a valid result.
Native work runs off the ASGI event loop in one dedicated worker. At most eight
additional correlation requests are admitted to the bounded queue; requests
exceeding the active-plus-queued capacity receive 503 with `Retry-After: 1`.
Admission occurs before reading the body, bounding buffered request payloads as
well as native work. This is an application-level bound, not a process-wide RSS
limit; deployments must still set an external memory limit and restrict network
access.

The private CI build installs the wheel into a fresh environment, runs the
exactness, lifecycle, and REST tests, and smoke-tests the Docker image. Run
`python sdk/build.py --source <verified-nnt-source>` only after recovering the
exact bundle revision and setting the verified platform C++ compiler. The
written commercial authorization from the user identifying as project owner
is recorded in
`prl/evidence/PRL06_C10_OWNER_AUTHORIZATION_20261209.json`. Mandatory
independent human review was waived by the owner in
`prl/evidence/PRL06_PROTOCOL_AMENDMENT_20261211_OWNER_REVIEW_WAIVER.md`. C10
remains blocked until candidate-bound SBOM, notice, provenance, and third-party
rights evidence requirements are met. Review the protocol and its amendment
before treating any artifact as commercially cleared.

The wheel declares its pinned NumPy runtime dependency. For a hash-verified
installation, first install `sdk/python/requirements-api.txt` with
`python -m pip install --require-hashes -r sdk/python/requirements-api.txt`,
then install the wheel with `python -m pip install --no-deps <wheel>`. The
locked requirements also include FastAPI and Uvicorn for running the HTTP API.
