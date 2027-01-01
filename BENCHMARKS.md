# FTLC vs Prism compiler measurements

Two distinct comparisons, not interchangeable. Both used FTLC 0.5.9 and five bounded C workloads. No full-project benchmark, comprehensive standards suite, or universal speed claim.

## Gemini-reported Prism v71 (historical)

Intel Xeon 6985P-C, -O1, original script reports one fresh-process/cold observation and warm median runs (5 large, 20 other; filesystem caches not flushed). The original script compiled repeatedly into the same path, timed compiler groups separately, did not explicitly disable FTLC cache and only verified first execution return code after all compiles. These are reported measurements, not independently reproduced on that Intel host. The original benchmark JSON is included byte-identical.

| Workload | FTLC warm ms | Prism v71 warm ms | FTLC/Prism time | Reported compiler RSS FTLC / Prism KiB |
|---|---:|---:|---:|---:|
| small C99 109 B | 3.171 | 2.906 | 1.09x | 15836 / 6448 |
| 1,000 funcs 217230 B | 11.515 | 11.493 | 1.00x | 27312 / 12352 |
| integer loop 154 B | 2.271 | 3.104 | 0.73x | 15968 / 6448 |
| Fibonacci 132 B | 3.451 | 2.920 | 1.18x | 15780 / 6452 |
| SSE2 loop 209 B | 2.626 | 1.865 | 1.41x | 15916 / 6456 |

## Independent actual Prism v72 replay

AMD EPYC 9V74 Linux, one available logical CPU, -O1, FTLC -j1 --cache=off, same exact five Gemini workload generators. One first-process sample plus five warm alternating paired trials per workload, fresh process and output each time; all 60 compiles succeeded and all 60 generated executable exit values matched. Times include process startup and full executable generation. The first sample is not cold filesystem-cache data; OS cache was not flushed. Shared-host run-to-run variation is substantial; report ranges are in the JSON. Compiler RSS is omitted from independent v72 results because every raw wait4 value was identical/inherited and not a reliable measurement.

| Workload | FTLC warm median ms | Prism v72 warm median ms | FTLC/Prism time |
|---|---:|---:|---:|
| small C99 | 20.277 | 5.045 | 4.02x |
| 1,000 funcs | 45.893 | 39.152 | 1.17x |
| integer loop | 11.242 | 4.043 | 2.78x |
| Fibonacci | 9.161 | 3.021 | 3.03x |
| SSE2 loop | 5.102 | 2.451 | 2.08x |

The generated executable runtime varied by workload: v72 was faster on some and slower on others; both versions produced different executable sizes. Exact fresh/warm results, output hashes, source hashes, timings and execution values are in reports/independent-v72-benchmark.json. The current native binary was built from the unchanged v72 Blood source (SHA256 b49dbe618367eb30094bb3eb5d9c0b2af4ef396bad8ba2b806ec002068a91982), compared with exact original FTLC binary SHA256 e80741b5bb7e77bcecc54f1d6fbe25e79a3f8346f81d8655707805db6c42d30d. Binaries not bundled.
