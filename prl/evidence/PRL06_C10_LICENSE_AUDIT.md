# PRL-06 C10 authorship, provenance, and license audit

**Disposition: BLOCKED — owner authorization, revocation, and identity mapping
are recorded; component-level license review remains incomplete.**

## Current evidence update — 2026-12-10

This update supersedes the earlier Linux license-inventory status below without
rewriting historical evidence:

- The current Linux candidate artifacts were re-hashed against
  `PRL06_CANDIDATE_LINUX_SBOM_20261210_V2.json`. SBOM V3 recorded the six
  former `NOASSERTION` components; successor SBOM V4 also records the two
  previously omitted NumPy native libraries. Their evidence and qualifications
  are in
  `third-party/PRL06_CANDIDATE_LINUX_LICENSE_RESOLUTION_20261210_V2.json`.
- The recovered private wheel archive was re-hashed and all 38 Linux/Windows
  wheels and their embedded license files were verified. The regenerated full
  text inventory is
  `third-party/PRL06_PYTHON_WHEEL_NOTICES_FULL_20261210_V2.md`; four missing
  root-package expressions were identified from their exact wheel license
  files. Supplemental libquadmath copyright declarations and full LGPL-2 and
  LGPL-2.1 texts are recorded in
  `third-party/PRL06_LIBQUADMATH_NOTICE_EVIDENCE_20261210.md`. These are
  technical identifications, not compatibility approval.
- The Linux candidate SBOM and its available component licenses now validate.
  The fail-closed evaluation remains BLOCKED:
  `PRL06_C10_EVALUATION_20261210_V5.json` identifies the missing Windows SBOM,
  Docker SBOM, complete candidate notice package, active pydantic-core Rust
  set, and independent review result. No commercial release is approved.
- C06/C07 historical artifact applicability and the two distinct C08 holdout
  results are reconciled in
  `PRL06_HISTORICAL_MATRIX_RECONCILIATION_20261210_V2.md`; historical statuses
  and raw run evidence remain unchanged.

The corrected inventory, resolution record, SBOM, supplemental libquadmath
notice evidence, and fail-closed evaluation have these SHA-256 values:

| Record | SHA-256 |
|---|---|
| `PRL06_PYTHON_WHEEL_NOTICE_INVENTORY_20261210_V2.json` | `34f8e944d5569efa0ae8a6805f28a535ec569b21396438115b04601b188235ff` |
| `PRL06_CANDIDATE_LINUX_LICENSE_RESOLUTION_20261210_V2.json` | `eefab3670d69c949416054a6305dea51f5e676e924443dabc4c425e841bc20ee` |
| `PRL06_CANDIDATE_LINUX_SBOM_20261210_V4.json` | `f705cb32e00e455202387d0deacdebf7695fddaf0def11d156064039f49b72f5` |
| `PRL06_LIBQUADMATH_NOTICE_EVIDENCE_20261210.md` | `bc7542514745f9e3df77278f08d342f132c729a74755d41cf71fe4e06d8ac32a` |
| `PRL06_C10_EVALUATION_20261210_V5.json` | `9af75380858011f070b2a7c16f128c9312954b2b47c338f518480aa4a50ad01f` |

Generated text evidence uses canonical LF, matching the repository attributes,
so these hashes remain stable across Windows and Linux checkouts.

Inventory V2 scans and hash-verifies all 38 archived wheels, their license
files, and all 45 native assets. The C10 evaluator independently checks the
wheel set against the lockfile and the archived asset paths/hashes. Its current
result remains **BLOCKED**: Windows and Docker SBOMs, final customer notices,
the active Rust subset, and a distinct independent review are still missing.
The focused report/C10 suite passes 29 tests, including positive integrity
controls and rejection of an omitted versioned shared library.

## Scope and requirement basis

This audit is limited to author attribution, provenance, ownership, and license
evidence for components included in the PRL-06 commercial distribution: the
frozen source bundle, product adapters and native libraries, Python wheels,
C/C++ SDK, REST/Docker distribution, shipped runtimes, and direct/transitive
dependencies. FFTW is considered only to verify that this comparison-only
dependency is excluded from product artifacts.

Mathematical correctness, performance certification, unrelated research
documents, and source material not included in the product are out of scope.
No scientific or private project documents are requested. Existing repository
and archived product-artifact evidence is used locally; this audit has not
shared project materials with third parties.

The owner's revocation is accepted and recorded as **REVOCADA**. The owner's
commercial authorization is accepted for the rights the owner declares they
hold; it is not being re-litigated as an account-identity question. The owner
has now mapped the seven distinct Git identity strings below and declared that
they do not represent other human contributors to the owner-held components.
The declaration is recorded as owner evidence; it does not change third-party
license obligations.

The documentary basis for this gate is the repository's own
`PRL06_PROTOCOL.md`: its Provenance/licensing criterion requires traceable
origins and compatible component licenses, and the expanded protocol addendum
states that C10 remains blocked until an independent rights and license review
is complete. This is a project-defined release criterion, not a claim that a
law or platform rule requires an external lawyer, notarization, or a particular
credential. The protocol does not specify those additional qualifications, and
this audit does not impose them.

## Owner authorization record

On 2026-12-09, the owner provided a written
instruction in this session revoking their prior owner-imposed prohibition on
commercial exploitation and authorizing commercialization, licensing,
integration, and distribution within the scope of rights they hold. This
instruction supersedes that prior owner-imposed restriction. It does not grant
rights held by another party, authorize public source publication, or itself
approve this candidate for release. The owner's statement is accepted as the
owner's authorization for rights asserted; platform/account identity
verification is not a remaining C10 issue.

The instruction and its limits are recorded in
`prl/evidence/PRL06_C10_OWNER_AUTHORIZATION_20261209.json`. The historical
`publication_authorized: false` field in frozen source provenance and earlier
audit reports are preserved as historical records; they are not edited or
misrepresented as new evidence. That historical field records the former
restriction; it does not override the later revocation.

On 2026-12-10 the user provided Addendum No. 02, expressly authorizing private
commercial sale, licensing to customers, binaries, SDK, Python, REST API, and
Docker within the rights the user holds. The revocation is therefore not a
remaining blocker, and a separate owner authorization for customer licensing
is now recorded in
`prl/evidence/PRL06_C10_OWNER_DECLARATION_ADDENDUM_02_20261210.md`. The typed
signature was supplied in the session and is recorded. Separate cryptographic
or notarized identity verification is not required by the PRL-06 protocol.
The 2026-12-10 identity and title declaration is recorded in
`prl/evidence/PRL06_C10_OWNER_IDENTITY_DECLARATION_20261210.md`.

## Evidence reviewed

- Candidate Linux native and Python/SDK artifacts were built locally at commit
  `15bca791daffcc6b5334b18fc4e77d2666b2bce4` from frozen bundle revision
  `02f54e6bb4aa5805b11120a7052f0130fc25af27` using WSL Ubuntu GCC/G++ 15.2.0.
  The wheel SHA-256 is
  `7361650c4e889c667968ae1b72d1e160f1fa75f8030e71c7aee353482a7b8d7d`;
  the Linux C/C++ SDK SHA-256 is
  `837bdfe510d382948528ee1092a34f015f337bfe421a4eba1d381a40b52adce5`.
  Native ELF inspection found the adapter and core binaries depend on
  `libstdc++.so.6`, `libgcc_s.so.1`, `libgomp.so.1`, and `libc.so.6`.
  Exact WSL package versions are `libc6 2.43-2ubuntu2.7`,
  `libgcc-s1 16-20260322-1ubuntu1`, `libgomp1 16-20260322-1ubuntu1`, and
  `libstdc++6 16-20260322-1ubuntu1`. These records are candidate evidence,
  not license compatibility approval.
- The current Linux candidate is inventoryed in
  `prl/evidence/third-party/PRL06_CANDIDATE_LINUX_SBOM_20261210_V4.json`.
  V2 remains preserved as the input snapshot and V3 as the prior resolved
  candidate SBOM. V4 adds hash-bound libgfortran and libquadmath components
  discovered by the complete wheel scan. Windows and Docker candidate SBOMs
  remain unavailable.
- The repository protocol criterion for independent review is recorded in
  `prl/evidence/PRL06_C10_INDEPENDENT_REVIEW_PROCEDURE_20261210.md`.
  It requires separate preparation and evaluation, but no external credential,
  notarization or unlisted professional qualification.
- The Linux wheel was installed in a persistent, clean Python 3.13.18 venv with
  hash-pinned API dependencies. The installed-wheel smoke test and 28 package
  tests passed. This is recorded in
  `prl/evidence/PRL06_CANDIDATE_LINUX_VALIDATION_20261210.json`; it does not
  replace Windows, Docker or C10 independent review.
- The fail-closed C10 evaluator returned BLOCKED and listed the missing
  Windows/Docker SBOMs, candidate notices, active Rust set and independent
  review result. The earlier evaluation is preserved in
  `prl/evidence/PRL06_C10_EVALUATION_CURRENT_20261210.json`; the current
  evaluation against Linux SBOM V4 is
  `prl/evidence/PRL06_C10_EVALUATION_20261210_V5.json`.
- Docker Desktop and the daemon were recovered, but a Docker build attempt
  failed because C: has 0 bytes free and BuildKit could not write
  `metadata_v2.db`. The attempt is recorded in
  `prl/evidence/PRL06_DOCKER_BUILD_ATTEMPT_20261210.json`; no image or tar was
  created.

- The frozen source bundle is pinned by SHA-256
  `18536f1845058ae29b356fbc6392f6ef08e9ab4c200ea885d121aaf78f40dbc4` and
  revision `02f54e6bb4aa5805b11120a7052f0130fc25af27`.
- Its `PROVENANCE.json` attributes the imported source to
  `MiltonREB/prdu-d-v2`, commit `7fcfd478b4a23245939f9d13a0fd04c3e0aa7787`,
  and records `publication_authorized: false`.
- The frozen source `README.md` explicitly says distribution licensing has not
  been granted and the license/ownership audit is pending. This is a
  historical statement from before the owner's recorded revocation and
  authorization, not an active prohibition.
- A file inventory found no `LICENSE`, `LICENCE`, `COPYING`, `NOTICE`, `AUTHORS`,
  or `COPYRIGHT` file in the frozen source root or the current repository root.
- The cited upstream repository and exact provenance commit were independently
  reachable read-only. Commit `7fcfd478b4a23245939f9d13a0fd04c3e0aa7787`
  records the author name `MiltonREB`; its README identifies “Milton Escobar”
  as project author. The four provenance Git blob IDs for `overlap_ntt.cpp`,
  `overlap_ntt.py`, `O03_NTT_EVIDENCE.json`, and
  `O05_OVERLAP_BUDGET_EVIDENCE.json` exactly match the upstream commit tree.
  That tree contains no license-named file. These records corroborate source
  provenance; the owner's declaration now supplies the identity mapping for
  the frozen bundle.
- The frozen bundle contains these seven distinct Git identity strings. The
  owner's declaration maps them as follows; they are not seven people:

  | Exact Git identity | Owner-declared correspondence |
  |---|---|
  | `PRDU Research <research@local.invalid>` | Owner's research-environment identity |
  | `PRDU NTT Research <research@local.invalid>` | Owner's PRDU-NTT development identity |
  | `PRDU research <research@local.invalid>` | Owner's variant research identity |
  | `PRDU NTT local research <research@local.invalid>` | Owner's local development identity |
  | `PRDU Research <research@localhost>` | Owner's local research identity |
  | `PRDU research <research@localhost>` | Owner's variant local research identity |
  | `Local continuity audit <audit@local.invalid>` | Owner's audit/continuity identity |

  The current PRL/SDK history also contains two aliases for the owner and
  Copilot co-author attribution on some commits. Git author metadata and
  AI/tool attribution do not by themselves establish legal authorship. The
  owner declares that development was directed by him with software, AI, and
  automation assistance, and that there were no other direct human
  contributors or employment/contract relationships affecting owner-held
  product components. No assignment from a nonexistent separate contributor
  is requested. The declaration does not cover third-party dependencies.
- The exact Linux and Windows CI artifacts from run `46900570469` were
  downloaded and their SHA-256 values matched the GitHub artifact digests.
  Their native build manifests report GCC/G++ `15.2.0-16ubuntu1` on Linux and
  MinGW G++ `16.2.0` on Windows. The run's Linux distribution manifest records
  the shipped `libgomp.so.1`; binary import inspection shows Linux native
  libraries dynamically depend on `libgomp.so.1`, `libstdc++.so.6`, and
  `libc.so.6`. Windows binaries import Windows Kernel/UCRT APIs; the build uses
  static GCC/OpenMP runtime flags, so static runtime license notices remain
  applicable even though no `libgomp-1.dll` appears in the Windows artifact.
- The complete Windows job log for run `46900570469` was recovered read-only.
  Its pacman transaction records exact versions for 24 packages, including
  GCC/G++ `16.2.0-7`, `gcc-libs`, `libgcc`, `libgomp`, `libstdc++`, and
  `winpthreads`. The package list and SHA-256 hashes of the log archive and
  Windows job log are recorded in
  `prl/evidence/third-party/PRL06_MINGW_PACKAGE_TRANSACTION_RUN_46900570469.json`.
  This resolves the historical version-record gap, but the transaction does
  not prove which files were linked into the product binaries; the archived
  logs do not contain package archive hashes or their license text files.
- The Linux container tar from run `46900570469` was hashed against its
  distribution manifest and inspected offline. Its installed Debian inventory
  has 87 packages and 85 `copyright` files; the image also contains the 19
  locked Python dependencies, the PRDU wheel, Python 3.13, pip 26.2.2, and pip's
  18 vendored packages. A generated CycloneDX SBOM and a hash-indexed third-party
  notice inventory now cover the archived Linux/Windows artifacts, Docker base,
  Debian copyright files, runtime Python wheels, pip vendors, and Rust lockfile
  crates. The report is explicitly historical to run `46900570469`; it is not
  the SBOM for the current candidate and is not legal approval.
- FFTW comparison libraries do not appear in the distribution manifests,
  product wheel/native assets, or the Linux image. Native import inspection
  also found no FFTW dependency. This supports the run-469005 scope that FFTW
  was comparison-only and was not shipped in those artifacts.
- PRL-06 adds an adapter, Python package, API, and packaging/build logic; these
  changes do not modify the frozen mathematical kernels. The private candidate
  package from the archive is not used as source.
- All 19 Python/API dependency wheels in `sdk/python/requirements-api.txt` were
  downloaded for CPython 3.13 x64 on Windows and Linux with `pip --require-hashes`.
  Their exact wheel hashes match the lockfile. Per-wheel license files and
  bundled native file hashes were initially recorded in
  `prl/evidence/third-party/PRL06_PYTHON_WHEEL_NOTICE_INVENTORY_20261210.json`.
  This verifies artifact identity and preserves available license evidence; it
  is not legal compatibility approval. NumPy's wheel notice lists bundled
  OpenBLAS, LAPACK, and GCC runtime components, so its root package field alone
  is not a complete license declaration.
- A complete suffix scan of the recovered 38-wheel archive found 45 native
  assets, not the 43 recorded by the first inventory. The two omitted files
  are NumPy's bundled `libgfortran-040039e1-0352e75f.so.5.0.0` and
  `libquadmath-96973f99-934c22de.so.0.0.0`; their SHA-256 values are
  `c6090048eccc763522c12ef016f81da6b627cb3a044f55cf0479a839c41c0980` and
  `6ed5137f412781ad7863439fb543613f620b43c32b63292a0029246162f5bbc6`.
  The original inventory is retained unchanged. Inventory V2 records all 45
  assets, re-verifies every wheel and license-file hash, and is required by the
  SBOM generator and C10 evaluator.
- The successor Linux SBOM records both omitted NumPy libraries as separate
  hash-bound components. The GCC copyright record identifies libquadmath's
  LGPL-2.0-or-later grant, file-level LGPL-2.1-or-later declarations, and
  Sun Microsystems permission terms; its extracted notice evidence includes
  the complete LGPL-2 and LGPL-2.1 texts. This is technical identification,
  not an independent compatibility decision or final customer notice package.
- The wheel inventory covers 38 platform wheels (19 per platform). All 38
  wheel hashes and license-file hashes are recorded. Five package records
  (`annotated-types`, `colorama`, `fastapi`,
  `idna`, and `numpy`) do not have a normalized license expression in the
  original wheel inventory, although each has an embedded license file. Local
  inspection of the wheel metadata/license files identifies `annotated-types`
  and `fastapi` as MIT, `colorama` and `idna` as BSD-3-Clause, and NumPy's root
  package license as BSD-3-Clause. The superseding resolution record binds these
  identifiers to the recovered archive and exact license-file hashes, and
  records NumPy's additional component licenses. Full wheel license texts were
  regenerated and independently hash-verified. Independent compatibility and
  redistribution review remains pending.
- The Rust source archive for `pydantic-core==2.33.2` and its `Cargo.lock` were
  hash-verified. All 92 registry crate archives match their lockfile
  checksums; crate license expressions, license-file paths, and file hashes are
  recorded in `prl/evidence/third-party/PRL06_RUST_LOCK_LICENSE_INVENTORY_20261210.json`.
  The lockfile contains target/feature-conditional dependencies, so the exact
  crate subset active in each platform wheel remains unresolved.
- The generated
  `prl/evidence/third-party/PRL06_DISTRIBUTION_SBOM_RUN_46900570469.json` covers
  307 components, including the 87 Debian packages, 18 pip-vendored packages,
  19 locked Python runtime packages on each platform, wheel-bundled native
  files, Rust lock crates, and product artifacts. The companion
  `THIRD_PARTY_NOTICES_RUN_46900570469.md` records license/copyright file
  hashes, not the full license texts. It is an audit inventory, not yet a
  customer-ready notice package. 181 SBOM records have `NOASSERTION` or no
  normalized license expression. This does not mean 181 components are
  unlicensed: the wheel, Rust, Debian, and pip-vendor inventories contain
  separate license-file evidence for many of them. The SBOM's assertions need
  to be reconciled with those records before the notice set can be approved.
- A deterministic reconciliation record now categorizes the 307 historical SBOM
  entries: 177 have `NOASSERTION`, 4 have no license field, and 126 carry a
  normalized assertion. The record is
  `prl/evidence/third-party/PRL06_SBOM_LICENSE_RECONCILIATION_RUN_46900570469.json`.
  It reconciles the five previously unresolved root wheel expressions and
  explicitly preserves pending items for NumPy native libraries, Rust's
  active feature set, Debian package compatibility, MSYS2 runtime linkage,
  pip vendors, and final-candidate notice assembly.
- A local scan of the 85 Debian copyright files found multiple distinct
  `License:` labels in 72 files and no top-level `License:` field in three
  files. These Debian files can describe multiple source files and licenses
  within a package, so their labels are not safely reducible to one license
  expression per package without reviewing the referenced records. The scan
  is recorded in
  `prl/evidence/third-party/PRL06_DEBIAN_COPYRIGHT_LICENSE_LABELS_RUN_46900570469.json`.
  The 87 package entries map to 84 distinct package copyright paths; the 85th
  image copyright file is a nested ca-certificates example. The scan and file
  hashes are evidence from the archived image, not a legal compatibility
  conclusion.
- The base image is digest-pinned and its Debian copyright files are hashed.
  Linux ships dynamic `libgomp.so.1`; Windows uses static GCC/G++/OpenMP flags.
  The Windows artifact does not ship `libgomp-1.dll`, contrary to the earlier
  2026-12-09 inventory. Exact MSYS2 package versions have now been recovered
  from the CI transaction log and hash-indexed in the evidence inventory.
  Package archive hashes, the exact runtime files linked into the binary, and
  their applicable license/redistribution notices remain unresolved. The
  workflow pins the MSYS2 setup action and installs
  `mingw-w64-ucrt-x86_64-gcc` and `mingw-w64-ucrt-x86_64-gcc-libs`, but enables
  package updates. Its
  `mingw-w64-ucrt-x86_64-fftw` package is a comparison dependency, not a product
  component.
  `setuptools` and
  `wheel` are pinned build-only dependencies and are not in the runtime lock.
- FFTW is installed for audit comparisons in CI and is not linked into the
  product build by the inspected SDK build procedure. It remains comparison-only
  and must continue to be excluded from product packages.
- Hashes and reproducible builds establish artifact identity, not copyright
  ownership or license compatibility.

## Requirement-by-requirement disposition

| C10 sub-requirement | State | Evidence / resolution |
|---|---|---|
| Revoke the prior owner-imposed commercial prohibition | **PASS — REVOKED** | The user's explicit instruction is recorded in `PRL06_C10_OWNER_AUTHORIZATION_20261209.json`. It is no longer an active project restriction. |
| Owner authorization for private commercial distribution and customer licensing | **PASS, limited to rights held** | Addendum No. 02 authorizes the listed private commercialization and customer licensing while expressly excluding third-party rights and public source/artifact release. |
| Record source origin and preserve frozen inputs | **PASS** | Bundle SHA-256 and revision verified; four declared upstream blobs match the cited upstream commit; historical provenance is retained unchanged. |
| Map the seven distinct frozen-history Git identities | **PASS, owner declaration recorded** | The 2026-12-10 declaration maps all seven strings to technical identities used by the owner and states that they are not seven people or additional rights holders. No separate human contributor or employment/contract relationship affecting owner-held components is declared. This is the owner's evidence, not an independent legal finding. |
| Inventory product and third-party components | **PASS, historical inventory** | Run 46900570469 has a hash-verified 307-component SBOM, 38 platform wheels, 43 wheel-bundled native assets, 92 Rust lock crates, 87 Debian packages, and 18 pip-vendored packages. This is inventory evidence, not compatibility approval or a current-candidate SBOM. |
| Identify Python wheel license expressions | **PASS, hash-linked technical identification** | The five formerly unspecified/free-form package records are resolved from the recovered wheel bytes and exact license-file hashes. NumPy's wheel-bundled native libraries are separately recorded in `PRL06_CANDIDATE_LINUX_LICENSE_RESOLUTION_20261210_V2.json`; independent compatibility review remains pending. |
| Review bundled native library licenses | **PENDING — technical evidence advanced** | The candidate Linux `libgomp.so.1` package, version, binary hash, GCC copyright evidence, and GPL-3.0-or-later with GCC Runtime Library Exception 3.1 text are linked. The corrected Python wheel inventory records all 45 native assets, including NumPy's libgfortran and libquadmath; libquadmath's upstream notice declarations and full LGPL-2/LGPL-2.1 texts are separately hash-linked. Independent review and final customer-package notice assembly remain pending. |
| Resolve the Rust dependency set in each pydantic-core wheel | **PENDING** | All 92 locked crate archives and their license expressions/files are hash-verified. The target/feature-activated subset in each built wheel has not been identified. |
| Map Linux base-image and pip-vendored license evidence | **PASS, inventory only** | The 87 Debian packages, 85 image copyright files, and 18 pip-vendored packages are inventoried and hash-linked. The Debian declaration supplement records the raw labels; package-level compatibility and complete notice obligations remain pending. |
| Resolve Windows static GCC/OpenMP runtime provenance | **PENDING — versions recovered** | The hash-indexed Windows job log records the exact 24-package pacman transaction, including GCC/G++ `16.2.0-7`, `gcc-libs`, `libgcc`, `libgomp`, `libstdc++`, and `winpthreads`, in `PRL06_MINGW_PACKAGE_TRANSACTION_RUN_46900570469.json`. Package archive hashes, the exact runtime files linked into the product binary, and their applicable license/redistribution notices remain unverified. This is a technical evidence gap, not an owner-document request. |
| Review and assemble third-party notices for the candidate | **PENDING** | Complete Python wheel license texts are available in `PRL06_PYTHON_WHEEL_NOTICES_FULL_20261210_V2.md`; supplemental libquadmath declarations and LGPL texts are in `PRL06_LIBQUADMATH_NOTICE_EVIDENCE_20261210.md`. The six former Linux candidate SBOM `NOASSERTION` entries are resolved in SBOM V4. A complete notice package for the final Linux/Windows/Docker candidate, including its Windows static runtime and Docker/pip-vendored components, is not yet available or independently reviewed. The historical 181-record count remains tied to run 469 and is not the current Linux candidate count. |
| Exclude comparison-only FFTW from product artifacts | **PASS, scoped to run 46900570469** | Linux/Windows manifests and native imports contain no FFTW runtime/library dependency; the Linux container artifact contains no FFTW. |
| Independent rights and license review | **PENDING** | The expanded `PRL06_PROTOCOL.md` says C10 remains blocked until this review is complete. It does not require a lawyer, external reviewer, notarization, or any particular credential; this is not represented as a legal mandate. |

The 2026-12-09 component inventory and run-469 SBOM are historical records.
Linux SBOM V4 and its wheel/notice evidence are tied to the current local Linux
candidate and recovered private wheel archive. They are not a complete
multi-platform release notice package or an approved license compatibility
decision. The historical `NOASSERTION` counts are not current candidate counts,
and `NOASSERTION` alone is not evidence that a component lacks a license.

## Unresolved items

The owner's voluntary restriction is revoked and is not a remaining blocker.
The owner's commercial authorization and identity mapping are recorded and
accepted as the owner's declarations for rights asserted. No further owner
identity or contributor document is presently identified as necessary. C10
remains blocked by the unresolved active Rust dependency set, absent current
Windows and Docker SBOMs, incomplete final multi-platform notice assembly,
unresolved Windows static-runtime linkage, and the independent review required
by the project protocol. Historical MSYS2 package versions are recorded, but
they do not establish the current Windows artifact's linked runtime files.

## Required to unblock

1. **Owner attribution:** addressed by the 2026-12-10 declaration. No further
   owner document is requested for the seven identities or the declared
   absence of other direct human contributors to owner-held components. If
   future product evidence identifies a different rights-holder, reassess only
   that shipped contribution.
2. **Technical license evidence, handled within the repository:** the current
   Linux candidate's six former `NOASSERTION` entries and the five wheel
   package expressions are hash-linked to license evidence. Remaining work is
   to determine the active Rust set in each wheel, resolve Windows static
   runtime linkage and notices, inventory the actual Docker image and pip
   vendors, and assemble notices for the exact final candidate. The historical
   package transaction does not substitute for current artifact evidence. These
   tasks do not require private documents from the owner.
3. **Independent review:** complete the independent rights and license review
   required by the repository's expanded PRL-06 protocol and record its scope
   and outcome. The protocol does not define a reviewer credential or require
   a lawyer, notarized signature, or external organization.

The commercial authorization is recorded and the prior voluntary prohibition
is **REVOCADA**. The limited attribution question is now addressed by the
owner's declaration. C10 remains `BLOCKED` until component-license evidence
and the project-required independent review are resolved. The remaining
C01/C06/C07/C12 rebuild and installation work is tracked
separately in the consolidated product matrix; it is not an additional owner
identity or private-document requirement for C10. The consolidated C01–C12
assessment and the reconciliation of historical matrices are recorded in
`PRL06_COMMERCIAL_MATRIX_CURRENT_20261210.json` and
`PRL06_HISTORICAL_MATRIX_RECONCILIATION_20261210.md`. A passing technical CI run
does not itself change this disposition.
