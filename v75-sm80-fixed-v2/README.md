# Prism v75 — SM80 Fixed v2 (2027-01-02)

Prism is a compiler written in Blood, derived from the work around [FTLC](https://github.com/rysana-os/ftlc). This public source preview adds a native Blood frontend and an experimental NVIDIA SM80 PTX backend. The package supports bounded Blood, C, C++ and CUDA inputs; complete language standards, full FTLC parity, and arbitrary CUDA/ggml kernel replacement are **not** certified. Keep the existing native renderer fallback.

## Install and build

Use a Linux x86_64 host (including Colab A100). Install the [Blood SDK](https://github.com/anomalyco/blood) 0.0.28, a compatible Clang 18 toolchain, GCC, Python 3, and CUDA toolkit/driver for GPU tests. Gemini used CUDA 13.0.88 with NVIDIA A100-SXM4-40GB, driver 580.82.07. The SDK is needed to build Prism itself; the native Blood frontend is part of Prism, not a wrapper around the SDK.

```sh
git clone https://github.com/daddyover9000/prism-compiler.git
cd prism-compiler/v75-sm80-fixed-v2
sha256sum -c SOURCE-SHA256SUMS
cd prism-v75-core
BLOOD_JOBS=1 blood check . --all-errors
BLOOD_JOBS=1 blood build --release prismv75.main -o prismv75
./prismv75 --version
printf 'int main(void) { return 42; }\n' > /tmp/prism75-smoke.c
./prismv75 /tmp/prism75-smoke.c -o /tmp/prism75-smoke
chmod +x /tmp/prism75-smoke
/tmp/prism75-smoke; echo "$?" # expected 42
cd ..
python3 tests/run_cuda_ptx_tests.py
# Raw PTX (no manual prepatching) from the generated fixtures:
for p in tests/out/*.ptx; do ptxas -arch=sm_80 "$p" -o "$p.cubin" || exit 1; done
```

The driver also recognizes `--lang=blood`, `--target=linux-x64`, `--target=macos-x64`, `--target=windows-x64`, `--target=cuda-sm80`, `--emit-ptx`, `--emit-ir` and `-E`. Compile only trusted files in fresh output directories. Native Windows/macOS execution, broad architecture support and a standalone Blood-language execution fixture were not established by this particular A100 evidence bundle. The included test harness is the source archive's original harness, not the separate expanded parity/benchmark harness used by Gemini. The expanded harness and generated v2 PTX files were not included in the upload, so the measured results are documented rather than represented as independently reproducible by the included harness alone.

## What's fixed

The PTX emitter synchronizes floating-point results in `%fd` with their `%rd` representation after float/half conversions, shared/global loads, floating atomics and reciprocal-square-root operations. The included [patch](sm80-register-sync.patch) has normalized file paths; actual compiler source bytes are unchanged.

- Gemini's static scan: zero uninitialized `%rd` reads across nine emitted PTX files; 10/10 raw SM80 ptxas assemblies passed.
- Explicit returns: float atomic add 1.5000, FP16 conversion 3.5000, BF16 conversion 3.2500, rsqrt(4) 0.5000, shared-load float max error 0; integer and stride fixtures passed.
- The bridge still deliberately reports `can_replace_native_sm80=0`; tensor-core smoke is not full mathematical parity.

See [benchmark report](BENCHMARKS.md), [raw benchmark JSON](bench_results_v2.json), [static scan](static_scan_report_v2.json), and [parity log](sm80_parity_log_v2.txt). These are Gemini's A100 measurements supplied by the project owner, not a new GPU test by the publisher. CPU-only source integrity and archive checks were performed during publication. Older generated outputs/binaries are excluded because their timestamps precede the fix.

## Credit

Original FTLC copyright (c) 2026 Rysana, Inc., MIT, pinned upstream revision `299d60406e75694077feeba827a2e2b1acdf859a`; existing [license and notices](../LICENSE.ftlc) and [attribution](../NOTICE.md) preserved. Blood SDK authors credited above. Gemini contributed the v75 fixed source and A100 measurements. No upstream binary, model weights, developer credentials, or private notebooks are included.
