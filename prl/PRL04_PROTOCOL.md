# PRL-04 — preregistered resident API experiment

Frozen NTT bundle SHA-256: 18536f1845058ae29b356fbc6392f6ef08e9ab4c200ea885d121aaf78f40dbc4.
Frozen source revision: 02f54e6bb4aa5805b11120a7052f0130fc25af27.

Laboratory patterns independently adapted, not importing other optimization engines:
- Lab Hipotesis .github/workflows/ci.yml blob 53a7b56d41d138a20946aa56083ed3a8917fdb92: integrity and contract separation.
- PRDU-D General Engine verify_benchmark.py blob 9a75db7916b0123a468914bd3e41806225e7c5d0: independently check witnesses and unique cases.
- PRDU-D V2 lab/verify_consensus.py blob 41b70bb88613484028f24f77adae50518b781f58: frozen inputs, evidence summary, scope separation.
- PRDU-D V2 benchmark_timing_1203.py blob 2377c462520747e32a077413022f3389a8964f7a: separate CPU and wall.

Protocol: exactness plus API lifecycle, shared transform cache, rejection and bounded retained table bytes. 7 new seeds at each of five sizes. Resident N093 vs resident N089, single N0921 API vs direct N0921, identical per-arm thread counts, balanced binary input validation included on both sides. Randomized paired order. New performance criterion median candidate/baseline <=1.10 in each size and mode. Report FAIL honestly, never change historic gates. One diagnostic host per OS; no commercial certification. No persistent disk imports, no extrapolated length thresholds, no batch concurrency yet. N05 is reference; historical frozen reference may share algorithms, so direct brute force also for small lengths. Native thread ceiling is a snapshot, not a comprehensive cgroup hierarchy or Windows job object detector. Cache budget counts retained table bytes, not RSS.
