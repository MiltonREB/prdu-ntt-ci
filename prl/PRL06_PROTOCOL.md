# PRL-06 Unified NTT Engine — frozen commercial validation protocol

## Scope and frozen inputs

This protocol is frozen before PRL-06 performance or release campaigns. The product
may integrate the existing N08.9, N09.2.1, N09.3, PRL-03, PRL-04.4 and PRL-05.3
implementations; it must not change their mathematical kernels. PRL-05, PRL-05.1
and PRL-05.2 remain experimental unless this protocol's gates independently pass.

- Frozen source bundle: `archive/prdu-ntt-n094-history.bundle`
- Required SHA-256: `18536f1845058ae29b356fbc6392f6ef08e9ab4c200ea885d121aaf78f40dbc4`
- Frozen source revision: `02f54e6bb4aa5805b11120a7052f0130fc25af27`
- Required recovery: verify the bundle, check out `ci/replay-all-ntt`, check the
  revision, then verify its `SHA256SUMS.txt` before compiling.
- Platforms: independent x86-64 Ubuntu and Windows GitHub-hosted runners.
- Toolchain: pinned Python 3.13; GCC/G++ C++17 and OpenMP. Windows uses the
  previously verified MSYS2 UCRT64 toolchain and DLL search-path procedure.
- Exactness reference: frozen N05 plus the independent direct integer correlation
  oracle for every input of length at most 128.
- No historical gate, result, source bundle, or branch may be rewritten.

## Frozen campaign design

| Area | Frozen cases and measurements | Acceptance |
|---|---|---|
| Correctness | lengths 2, 6, 8, 64, 126, 128, 510, 512, 1024, 4096, 20000, 100000, 500000, and 4194304; grouped and alternating balanced bytes plus seeded-random balanced bytes for seeds 606010, 606011, and 606012 at every length; compare every output coefficient to frozen N05; use brute force through length 128 | zero mismatches; any mismatch is FAIL |
| API/lifecycle | invalid type, parity, length, symbol, balance, mode, thread count, and output capacity; close twice; calls after close; repeated plans; LRU eviction and zero-budget fallback; input immutability; returned-output independence; concurrent callers; recovery after rejected input | every contract passes; no leak/crash or shared mutable output |
| Build/ABI | Linux `.so` and Windows `.dll`; C header compiles as C and C++; ABI symbol and error-code checks; build from the exact frozen bundle | both x86-64 platforms compile and all ABI tests pass |
| Python distribution | wheel built separately on each OS; install in a new virtual environment with pinned runtime dependencies; import, correlate, invalid input, and close smoke tests | both wheels install and pass on their target platform |
| REST/container | JSON/base64 and `application/octet-stream` requests; full output and malformed request coverage; body limit 6 MiB, input length at most 2^22, maximum 4 requested native threads, and maximum 128 MiB retained N09.3 root-table budget; Docker health and API smoke tests | bounded resources, correct binary-safe responses, no invalid-input success |
| Performance | lengths 4096, 100000, 500000, 4194304; requested threads 1, 2, and 4 capped by the native router; 5 training seeds 160010–160014 and 24 held-out seeds 160110–160133; 24 randomized paired observations per length/requested-thread/host; one warm-up per arm; `perf_counter_ns`; end-to-end validation included for both arms | the training-only selection is the candidate's frozen auto-policy; each held-out median candidate/selected-reference ratio <= 1.10; every core arm is still recorded and exactness-checked; no dropped/invalid pair |
| Provenance/licensing | frozen source hashes, generated-source hashes, build tool versions, dependency bill of materials, third-party notices, and authorship records | every shipped component has traceable provenance and a license compatible with private commercial distribution; unresolved rights are BLOCKED |
| Documentation/install | clean-environment installation from final wheel/native/container artifacts; API, ABI, limits, failure codes, supported platforms, and measured performance documented | all advertised install paths work independently; unsupported paths are not advertised |

Training data selects only among the predeclared N08.9, N09.2.1 single-call, and
N09.3 resident arms. For each length and effective thread count, choose the arm
with the lowest median training latency; exact ties are resolved in this fixed
order: N09.3, N09.2.1, N08.9. Persist the policy and all training rows before
opening any held-out input. The held-out set may not alter the selector,
thresholds, or exclusions. The gate reference is the chosen training arm, not a
best-of-held-out comparator; all three held-out arm timings are retained for audit.
For each configuration, randomize the order of the four measured arms by
shuffling the full set of 24 permutations once across the 24 held-out seeds;
this balances each arm's position and every pairwise execution order.
All runtimes, environment variables, CPU identity, OS image, router output, source
revision, toolchain versions, and commands are written beside raw results. A missing
platform or unexecuted case is PENDING/BLOCKED, never PASS. Negative runs and their
raw outputs are retained.

## Expanded campaign addendum (v2)

This addendum governs new expanded campaigns only. It does not replace, rewrite,
or reinterpret the v1 runs or their evidence. The expanded results must be
preregistered and committed before any new performance measurement or policy
adjustment.

- Use the same four lengths, requested thread caps, x86-64 Linux/Windows runners,
  exact N05 oracle, and unchanged `<= 1.10` median regression threshold.
- Use eight training seeds `260010` through `260017` and 36 independent holdout
  seeds `260110` through `260145`; neither set may overlap earlier PRL-06 or
  PRL-05.3 campaigns.
- Train the product policy only over N08.9, N09.2.1, N09.3, and the isolated
  PRL-05.3 reusable-workspace backend. The frozen policy may select `n093_ws`;
  N05, PRL-03, PRL-04.4, and FFTW are comparison-only arms.
- Resolve exact training ties in the preserved order N09.3, N09.2.1, N08.9,
  then PRL-05.3 workspace. Create each plan once before timing its training
  calls, so plan construction is not charged to only one selector arm.
- Record eight comparator arms plus the PRL-06 candidate: N05, N08.9, N09.2.1,
  N09.3, PRL-03 adaptive facade, PRL-04.4 hot-path facade, PRL-05.3 workspace,
  and FFTW. FFTW is an audit comparator only and is never included in the
  distributable package.
- Record six measurements per arm and seed: setup wall time, setup process CPU time,
  first-call wall time, first-call process CPU time, warm-call wall time, and
  warm-call process CPU time. Object/plan creation is included in setup;
  lazy initialization is attributed to the first call, while process startup
  and Python module import are excluded. Both first and warm outputs are
  compared in full to frozen N05.
- For each of nine arms, counterbalance all positions and pairwise ordering
  across the 36 holdout observations. Persist every raw row, output digest,
  exception, and failed comparison; no failed or missing row may be discarded.
- The commercial performance gate remains the median candidate/selected-training
  reference warm-wall ratio `<= 1.10` in every required length/thread/platform
  configuration. All six measurements and eight comparator ratios are reported;
  comparator results do not authorize an unsupported superiority claim.
- Keep FFTW and its runtime libraries out of wheels, Docker images, SDK archives,
  and product runtime dependencies. C10 remains BLOCKED until independent rights
  and license review is complete.

## Prospective evidence extension (v3)

This extension is committed before the next measurement run. It adds coverage and
observational memory reporting only; it does not change any frozen acceptance
threshold, selector input, exclusion, or historical result.

- Exactness additionally enumerates every balanced binary input of each even
  length 2, 4, ..., 16: 17,576 inputs total. Every input is checked against frozen
  N05 and direct integer correlation, and against each of the four product modes.
  The evidence records each input digest, enumeration index, mode, output digest,
  and result. Any missing input or comparison is FAIL.
- Each expanded-campaign performance arm/holdout row additionally records
  process resident-memory snapshots immediately before setup, after setup,
  after first call, after warm
  call, and after close. Linux uses `/proc/self/status` `VmRSS`; Windows uses
  PSAPI `WorkingSetSize`. These whole-process snapshots include the common runtime
  and are observational, not per-allocation RSS, a new product memory limit, or
  an additional C08 threshold. No row may be excluded because of its memory
  result; measurement errors remain in the raw evidence and fail the audit.
- The independent report includes medians for all six existing time measurements,
  memory increments and post-close deltas for each arm, plus candidate runtime
  reduction percentages against every comparator. The C08 limit remains the
  preregistered median warm-wall ratio `<= 1.10` against the training-selected
  reference in every required configuration.
- Run PRL-05.3 ownership/reuse/release/ABI contract tests on both native runners.
  Add an ASGI cancellation case that cancels one executing and one queued request;
  only the executing request may reach the native engine. Require 32 repeated
  Docker REST requests to succeed. Under the existing 1 GiB/2-CPU Docker limit,
  launch 10 simultaneous length-2^20 requests and require both accepted 200
  responses with complete output and capacity-rejection 503 responses. Capture
  per-request latency, Docker's configured limits, and an observed resource
  snapshot.
- Trace historical technologies separately as product-integrated, verified, and
  used by the selector. Comparison-only and historical experimental components
  must not be presented as product backends. C10 remains BLOCKED.

## Prospective measurement correction (v4)

Run 7 revealed that the expanded benchmark omitted input validation for its
direct comparison arms, contrary to the frozen equal-validation requirement.
Its results and failures remain historical evidence and are not reinterpreted.
For the next campaign, include the same Python input validation in each
direct comparator's timed call; candidate and facade calls perform their own
validation. Use fresh holdout seeds `260210` through `260245` with the same
36-observation schedule, training policy, comparators and C08 threshold.
Record the process CPU timer's zero readings as measured: they can occur when
a call is shorter than the clock resolution, and a ratio with a zero
denominator is not reported. Wall timings must remain strictly positive.
Audit complete or failed campaign evidence independently whenever it exists;
an audit cannot turn a failed holdout into a passing gate.

## Prospective N09.2.1 auto-plan correction (v5)

Runs 8–10 showed that auto mode rebuilt the N09.2.1 plan on every call when
selected, although training and the expanded warm comparator reuse their
plans. In the next candidate, auto mode reuses an N09.2.1 plan under the same
table budget and LRU rules as the other cached backends. Explicit single mode
and budget fallback continue to use ephemeral plans. No frozen kernel changes.
The next campaign retains the training procedure, all comparators, 36 balanced
observations and the unchanged C08 threshold; use fresh holdout seeds `260310`
through `260345`. Historical runs and their failures remain unchanged.

## Prospective Python input-pointer optimization (v6)

Run 11 failed C08 on Linux for length 4096 and one requested thread, with a
median ratio of 1.1022471378967231 against the selected workspace backend.
The next candidate removes an unnecessary Python ctypes pointer cast while
still passing the full binary input and its explicit length to the unchanged
native ABI and preserving input validation. The next campaign uses fresh
holdout seeds `260410` through `260445`. The training procedure, comparator
arms, 36 balanced observations, exclusions and C08 threshold remain unchanged.
Prior runs, including their failures, remain historical evidence.

## Commercial gates

Only `PASS`, `FAIL`, `PENDING`, and `BLOCKED` are valid states. Before campaigns all
gates are PENDING. A gate can pass only on its complete row above; partial platform
success does not pass a multiplatform gate.

| Gate | Requirement | State at protocol freeze |
|---|---|---|
| C01 | Reproducible assembly, source/build manifests and SHA-256 | PENDING |
| C02 | Zero exactness discrepancies | PENDING |
| C03 | Lifecycle, ownership, memory release and error recovery | PENDING |
| C04 | Linux and Windows x86-64 build and tests | PENDING |
| C05 | Native library and documented C/C++ ABI | PENDING |
| C06 | Independently installable Python wheels | PENDING |
| C07 | Functional FastAPI and Docker, including binary responses | PENDING |
| C08 | Frozen paired performance gate, <=10% median regression in every required configuration | PENDING |
| C09 | Input validation and resource bounds | PENDING |
| C10 | Authorship, provenance and commercial license audit | PENDING |
| C11 | Complete technical documentation | PENDING |
| C12 | Independent installation from final artifacts | PENDING |

Commercial progress is `100 * count(PASS) / 12`; FAIL, PENDING, and BLOCKED count
as not approved. Do not average away a failed platform or configuration.

## Historical evidence (not PRL-06 approvals)

The GitHub Actions run IDs and artifact digests recorded in
`prl/evidence/reference-actions.json` are historical evidence only. PRL-04.4 and
PRL-05.2 contain negative performance audits; their failed gates remain visible.
PRL-05.3 success is not a blanket approval of the integrated commercial product.
The local Python 3.14 environment has no C++ compiler and the Docker daemon is
unavailable; local native results therefore remain unavailable unless a verified
runner completes the corresponding campaign.

## Prospective owner-authorization record (2026-12-09)

The user identifying as project owner provided a written instruction revoking
their prior owner-imposed commercial prohibition and authorizing commercial
exploitation within the rights they hold. The instruction is recorded in
`prl/evidence/PRL06_C10_OWNER_AUTHORIZATION_20261209.json` and assessed in
`prl/evidence/PRL06_C10_LICENSE_AUDIT.md`. It does not grant third-party rights,
authenticate chain of title independently, authorize public source publication,
or approve this candidate for release. The historical provenance record and
earlier campaign reports remain unchanged. C10 remains BLOCKED until independent
chain-of-title, component-license, notice, and redistribution review is complete;
this is not continuation of the revoked owner-imposed prohibition.
