# PRDU Unified NTT SDK

This tree integrates the frozen PRL N08.9, N09.2.1, and N09.3 cores with a
separately built PRL-05.3 workspace derivative. It does not modify the frozen
sources or introduce a new mathematical kernel. The reproducible platform build
recovers the source from the verified
historical bundle and writes the native binaries, a checksummed build manifest,
platform wheel, and C/C++ SDK artifact into private CI artifacts.

## C ABI and ownership

`native/include/prdu_ntt.h` is the C-compatible public ABI; the same header can
be included by C++ clients. Link the platform `prdu_ntt` adapter library and
place the matching `n089`, `n0921`, `n093`, and `n093_workspace` libraries and
their runtime dependencies in the `native_directory` passed to
`prdu_engine_create`.

The caller owns input and output buffers. Input is a balanced byte sequence
containing only `0` and `1`, with even length `2..2^22`. A successful call
writes exactly `2*length-1` `uint32_t` coefficients in increasing lag order
`-(length-1)..(length-1)`. The caller must provide an output capacity at least
that large and keep both buffers alive for the synchronous call. The engine
owns and releases all cached plans on `prdu_engine_destroy`; stop concurrent
calls before destroying the engine. Calls on one engine are serialized.
On Linux the OpenMP runtime remains loaded for the process lifetime to avoid
repeatedly unloading its process-wide state; plans and workspaces are still
released when the engine is destroyed.

`PRDU_MODE_SINGLE` executes N09.2.1 with an ephemeral plan. `PRDU_MODE_RESIDENT`
uses the N09.3 resident plan cache, falling back to N09.2.1 if the requested
plan would exceed the configured table budget. `PRDU_MODE_AUTO` uses the
platform's training-only `auto-policy.csv`; uncalibrated sizes use the
predeclared N08.9-small/N09.3-resident default and the same budget fallback.
When the policy selects N09.2.1, auto mode caches its plan under the same table
budget and eviction rules; explicit single mode continues to use an ephemeral plan.
The native thread count is capped by the caller-supplied eligibility from the
included `thread_router.exe`.

`PRDU_MODE_WORKSPACE` exercises the separately built PRL-05.3 N09.3 derivative
with an exclusively owned reusable scratch vector. The selector may choose this
backend only when the preregistered training policy selects `n093_ws`. Retained
scratch is accounted separately and capped at 32 MiB; the 128 MiB limit applies
to transform tables, not total process RSS. Callers must also apply an
application/container memory limit.
Status codes and native kernel error codes are returned separately. Invalid
input, unsupported ABI assets, insufficient output capacity, and allocation
failure are never converted into successful results. The Python wrapper rejects
calls after `close()`; after `prdu_engine_destroy`, native callers must not reuse
the invalidated pointer.

## Python SDK and REST API

See [`python/README.md`](python/README.md). The Python wheel wraps the same C ABI.
The optional FastAPI endpoint requires a configured `PRDU_NTT_API_TOKEN` of at
least 32 printable ASCII characters and a matching `Authorization: Bearer <token>` header
for correlation requests. `/healthz` is unauthenticated and reports only service
availability. The endpoint accepts raw `application/octet-stream` bytes or a
JSON object with a base64 `bits` field. Both return little-endian uint32 output
bytes (`application/vnd.prdu.correlation-u32le`) and lag metadata headers.
The request body is streamed and capped at 6 MiB.

## Provenance and release status

`prl/PRL06_PROTOCOL.md` freezes the campaign and acceptance thresholds. Build
validation also runs the separately preregistered independent holdout in
`python/scripts/independent-holdout-preregistration.json` after freezing the
same run's training policy. Its new seeds, raw records, preregistration hash,
and independent audit are retained separately; its result does not overwrite
or retroactively change earlier campaign results or thresholds. Platform and
combined reports show its status separately from the original C08 gate.
The Docker REST checks require 32 repeated requests to succeed. The separate
native-saturation probe starts 10 simultaneous length-2^20 requests under the
protocol's existing 1 GiB/2-CPU limit and requires both complete successful
responses and capacity-rejected responses.

Build manifests record the source revision, bundle checksum, source hashes, compiler,
platform, and native artifact hashes. The historical candidate package found in
the archive is not used as a kernel source: its provenance explicitly says
publication was not authorized at that historical point. The written instruction
from the user identifying as project owner (2026-12-09) revokes the prior
owner-imposed commercial prohibition and authorizes exploitation within the
rights the user asserts. The owner waived mandatory independent human review in
`prl/evidence/PRL06_PROTOCOL_AMENDMENT_20261211_OWNER_REVIEW_WAIVER.md`.
C10 remains BLOCKED until candidate-bound SBOM, notice, provenance, and
third-party rights evidence requirements are met. This amendment removes a
review prerequisite; it does not determine legal compatibility or clear this
candidate for commercial redistribution.

These CI artifacts remain private audit artifacts. The owner instruction does
not authorize public source publication, grant third-party rights, or approve
this candidate for release. Do not represent the product as cleared for
third-party distribution until C10 and the other required commercial gates pass.
