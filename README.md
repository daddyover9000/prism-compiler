# Prism compiler — v75 SM80 Fixed v2

**Latest public source preview:** [Prism v75 SM80 Fixed v2](v75-sm80-fixed-v2/README.md) · [A100 benchmarks](v75-sm80-fixed-v2/BENCHMARKS.md) · [SM80 parity evidence](v75-sm80-fixed-v2/sm80_parity_log_v2.txt).

The latest update fixes PTX register synchronization. Gemini reported 10/10 raw SM80 assemblies and 23.3–31.4× faster PTX emit + ptxas versus nvcc -O2 on four small A100 workloads. It is not a claim of full CUDA or FTLC compatibility. Prior v72 source and independent verification remain below.

---

# Prism compiler — v72 source preview

A Blood-language compiler project derived from ideas and work around [FTLC](https://github.com/rysana-os/ftlc). This release publishes the exact v72 Blood compiler source and the historical Gemini v71 benchmark, plus an independently reproduced Linux build/test and a new v72 benchmark. **It is a source preview, not a claim of a complete standards-conforming or drop-in FTLC replacement.**

## Build and run (Linux x86_64)

Install [Blood SDK](https://github.com/anomalyco/blood) 0.0.28 and a compatible Clang 18 toolchain. Then:

```sh
sha256sum -c SOURCE-SHA256SUMS
cd prism-v72-core
BLOOD_JOBS=1 blood check . --all-errors
BLOOD_JOBS=1 blood build --release prismv72.main -o prism-v72
./prism-v72 --version
printf 'int main(void) { return 42; }\n' > example.c
./prism-v72 -O1 example.c -o example
chmod +x example
./example; echo "$?"  # 42
```

Output modes include native Linux ELF executable and relocatable ELF, preprocessor `-E`, IR `--emit-ir`, and explicit cross-emission for Intel macOS Mach-O and Windows x64 PE/COFF (`--target=macos-x64`, `--target=windows-x64`). The macOS/Windows files have been structurally inspected on Linux but **not executed on native macOS/Windows**. Apple Silicon, ARM and Alibaba hardware native behavior are not claimed. Current source recognizes several C/C++ standard switches but verification is bounded to the exact fixture set, not comprehensive conformance. `-O2`/`-O3` currently map to the same level as `-O1`.

Compiler output paths may be overwritten. Use trusted source inputs and fresh output directories; do not treat the six regression cases as a complete security review.

## Verification

The source bytes are unchanged from the v72 checkpoint. Independently built on Linux x86_64 with Blood 0.0.28 and Clang 18: check/build passed; 40/40 differential cases, including 37/37 standalone native ELF tests; 6/6 security regression cases; 4/4 multi-target structural cases with actual Linux execution. The original test harness labels itself v70/v71; the independent execution used v72.

```sh
# from repository root; supply your own official FTLC 0.5.9 executable
python3 tests/diff_harness_v71.py --ftlc /path/to/ftlc --prism "$PWD/prism-v72-core/prism-v72" --out diff.json
python3 tests/security_audit_v71.py --prism "$PWD/prism-v72-core/prism-v72"
python3 tests/multi_target_audit_v72.py --prism "$PWD/prism-v72-core/prism-v72" --out multi-target.json
python3 independent_benchmark_v72.py --ftlc /path/to/ftlc --prism "$PWD/prism-v72-core/prism-v72" --out bench.json
```

See [BENCHMARKS.md](BENCHMARKS.md) for actual methodology, measured v71 and v72 results and limitations. No upstream executable, model weights, tokens, credentials or private notebook files are distributed.

## Credits

Upstream FTLC, Copyright (c) 2026 Rysana, Inc., MIT license (pinned revision `299d60406e75694077feeba827a2e2b1acdf859a`). Original license and third-party runtime notices preserved in [LICENSE.ftlc](LICENSE.ftlc). See [NOTICE.md](NOTICE.md). Blood SDK is the build dependency, not included. Gemini contributed the retrieved v71/v72 source and reports; independent Linux verification is documented separately.
