# PRDU-NTT C/C++ SDK

This package contains the public C ABI header and the native libraries for the
matching platform. It does not contain implementation source, tests, or
development and audit records.

## Linking

Include `include/prdu_ntt.h`, link the `prdu_ntt` adapter library, and keep the
matching `n089`, `n0921`, `n093`, `n093_workspace`, and runtime files from
`lib/` available to the process. Do not mix libraries from different platform
builds.

## Input and output

The input is a balanced byte sequence containing only `0` and `1`, with an
even length from 2 through 2^22. A successful call writes exactly
`2 * length - 1` `uint32_t` coefficients in increasing lag order from
`-(length - 1)` through `length - 1`. The caller owns both buffers, must
provide sufficient output capacity, and must keep them alive through the
synchronous call.

Destroy the engine with `prdu_engine_destroy` and do not use its pointer
afterward. Stop concurrent calls before destroying an engine. Calls on one
engine are serialized.

`PRDU_MODE_SINGLE`, `PRDU_MODE_RESIDENT`, `PRDU_MODE_AUTO`, and
`PRDU_MODE_WORKSPACE` select the backends described by the public header.
Status and native error codes are returned separately; invalid inputs,
unsupported assets, insufficient output capacity, and allocation failures
are reported as errors.

## Third-party notices

This SDK depends on platform runtimes. Include the matching third-party
notices supplied with the distribution. If those notices are not present,
this archive is an internal validation candidate and is not cleared for
redistribution.
