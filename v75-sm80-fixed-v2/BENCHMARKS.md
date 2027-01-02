# Prism v75 SM80 Fixed v2 benchmarks

Gemini's reported measurements from an NVIDIA A100-SXM4-40GB (SM80), CUDA 13.0.88, GCC 13.3.0, Blood SDK 0.0.28. Same-session, matching described workload and launch geometry; 20 warm-ups and 100 timed GPU trials. CPU tests used 5 warm-ups and 25 timed trials. Medians below. This publication checked the source archive SHA and evidence, but did not independently rerun the A100 jobs. No new FTLC measurement (FTLC unavailable in this session).

## GPU compilation (Prism PTX emission + ptxas versus nvcc -O2)

| Workload | Prism total ms | nvcc ms | nvcc / Prism |
|---|---:|---:|---:|
| Empty return | 13.1010 | 398.8931 | 30.45× |
| Atomics | 17.2103 | 401.5895 | 23.33× |
| Shared memory | 15.9967 | 402.3002 | 25.15× |
| FP16/BF16 | 20.5872 | 647.0803 | 31.43× |

Launch medians: Prism 0.0100–0.0111 ms; nvcc 0.0102–0.0111 ms. Essentially similar on these small tests; not evidence of faster rendering, kernels generally, or end-to-end application compilation. Cubin size differs for some kernels. The timing compares two distinct compiler paths (direct PTX emission plus assembly vs CUDA C compilation).

## CPU

| Workload | Prism compile ms | GCC -O0 compile ms | GCC -O2 compile ms | Prism run ms | GCC -O0 run ms | GCC -O2 run ms |
|---|---:|---:|---:|---:|---:|---:|
| smoke42 | 1.1133 | 35.7718 | 36.9432 | 0.2175 | 0.6611 | 0.6498 |
| loop10m | 0.9899 | 36.0912 | 38.0913 | 7.3040 | 32.8668 | 0.6757 |

GCC -O2 is about 10.8× faster than Prism at executing loop10m. Faster compile time is not automatic runtime speed. CPU workloads returned matching 42 and 192.

## Storage baseline

fio 3.36 direct I/O: sequential read 4,571.43 MiB/s (~4.46 GiB/s); sequential write 2,000 MiB/s (~1.95 GiB/s); random 4 KiB read 182,264 IOPS; write 170,689 IOPS. Storage is a machine baseline, not a compiler speedup.

## Source evidence and video-safe wording

The supplied 94,837-byte source archive SHA-256 was `d2d263d8c9509293d1b71d3bcfd7ed00576009866cd78f2376d6c48c72dc9374`. Fixed PTX emitter SHA-256: `4ee3fac3acacbf3d021d876ea3de80e10fee62dfe8fc046654e09124f51b67e8`. Original patch SHA-256: `9683d2bb5847705c17a325bf30f8fe497be86d2b4671908f0bc6ec4af192728f`. The public patch paths were normalized; source files were not edited. Raw [benchmark JSON](bench_results_v2.json) and [parity report](sm80_parity_log_v2.txt) are included. Previous FTLC comparisons are in the [v72 benchmark report](../BENCHMARKS.md), not a current v75 claim.

Accurate tagline: **"Prism v75: on four small A100 workloads, its GPU compile path was 23.3–31.4× faster than nvcc -O2, with comparable launch latency."** Do not claim faster full renders, 31× faster than FTLC, or universal language/device compatibility from this benchmark.
