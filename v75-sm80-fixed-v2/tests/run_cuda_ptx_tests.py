#!/usr/bin/env python3
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRISM = os.path.join(ROOT, "prism-v75-core", "prismv75")
OUT = os.path.join(ROOT, "tests", "out")
os.makedirs(OUT, exist_ok=True)

KERNELS = {
    "shared_mem": """
__global__ void k_shared(unsigned long *out) {
    unsigned long s = shared_alloc(0, 1024);
    unsigned long dyn = shared_alloc_extern();
    unsigned long tid = threadIdx.x;
    shared_store_u32(s, tid);
    shared_store_f16(dyn, tid);
    __syncthreads();
    __syncwarp();
    unsigned long v = shared_load_u32(s);
    unsigned long h = shared_load_f16(dyn);
    out[0] = v + h;
}
""",
    "atomics": """
__global__ void k_atomics(void *g, void *gf) {
    unsigned long s = shared_alloc(1, 256);
    unsigned long a1 = atomicAdd(g, 1);
    unsigned long a2 = atomicMin(g, 5);
    unsigned long a3 = atomicMax(g, 10);
    unsigned long a4 = atomicCAS(g, 1, 2);
    unsigned long a5 = atomicAdd_shared(s, 3);
    unsigned long a6 = atomicCAS_shared(s, 0, 1);
    double af = atomicAdd_f32(gf, 1.0);
    double sf = atomicAdd_shared_f32(s, 1.0);
    (void)a1; (void)a2; (void)a3; (void)a4; (void)a5; (void)a6; (void)af; (void)sf;
}
""",
    "f16_bf16": """
__global__ void k_half(double x, double y) {
    unsigned long h1 = cvt_f16_f32(x);
    unsigned long h2 = cvt_f16_f32(y);
    unsigned long hs = f16_add(h1, h2);
    unsigned long hm = f16_mul(hs, h1);
    unsigned long hf = f16_fma(h1, h2, hm);
    double back_h = cvt_f32_f16(hf);

    unsigned long b1 = cvt_bf16_f32(x);
    unsigned long b2 = cvt_bf16_f32(y);
    unsigned long bs = bf16_add(b1, b2);
    unsigned long bm = bf16_mul(bs, b1);
    unsigned long bf = bf16_fma(b1, b2, bm);
    double back_b = cvt_f32_bf16(bf);

    unsigned long hv = cvt_f16x2_f32(x, y);
    unsigned long hva = f16x2_add(hv, hv);
    unsigned long hvm = f16x2_fma(hv, hva, hv);

    unsigned long bv = cvt_bf16x2_f32(x, y);
    unsigned long bva = bf16x2_add(bv, bv);
    unsigned long bvm = bf16x2_fma(bv, bva, bv);
    (void)back_h; (void)back_b; (void)hvm; (void)bvm;
}
""",
    "mma_tensor": """
__global__ void k_mma(void *a, void *b, void *c, void *d) {
    unsigned long s = shared_alloc(0, 4096);
    mma_sync_m16n8k16_f32_f16(a, b, c);
    mma_sync_m16n8k16_f32_bf16(a, b, c);
    mma_sync_m16n8k16_f16_f16(a, b, c);
    mma_sync_m16n8k8_f32_tf32(a, b, c);
    ldmatrix_x4_m8n8(s, d);
    wmma_mma_f32_f16_16x16x16(a, b, c, d);
}
""",
    "basic_ret": """
__global__ void k_ret(void) {
    return;
}
"""
}

EXPECT_PATTERNS = {
    "shared_mem": [
        r"\.shared \.align 16 \.b8 __shared_0\[1024\];",
        r"\.extern \.shared \.align 16 \.b8 __shared_dyn\[\];",
        r"cvta\.shared\.u64 %rd\d+, __shared_0;",
        r"cvta\.shared\.u64 %rd\d+, __shared_dyn;",
        r"st\.shared\.u32 \[%rd\d+\], %r0;",
        r"st\.shared\.b16 \[%rd\d+\], %h0;",
        r"ld\.shared\.u32 %r0, \[%rd\d+\];",
        r"ld\.shared\.b16 %h0, \[%rd\d+\];",
        r"bar\.sync 0;",
        r"bar\.warp\.sync 0xffffffff;",
    ],
    "atomics": [
        r"atom\.global\.add\.u32",
        r"atom\.global\.min\.s32",
        r"atom\.global\.max\.s32",
        r"atom\.global\.cas\.b32",
        r"atom\.shared\.add\.u32",
        r"atom\.shared\.cas\.b32",
        r"atom\.global\.add\.f32",
        r"atom\.shared\.add\.f32",
    ],
    "f16_bf16": [
        r"cvt\.rn\.f16\.f32",
        r"cvt\.f32\.f16",
        r"add\.f16",
        r"mul\.f16",
        r"fma\.rn\.f16",
        r"cvt\.rn\.bf16\.f32",
        r"cvt\.f32\.bf16",
        r"add\.rn\.bf16",
        r"mul\.rn\.bf16",
        r"fma\.rn\.bf16",
        r"cvt\.rn\.f16x2\.f32",
        r"add\.f16x2",
        r"fma\.rn\.f16x2",
        r"cvt\.rn\.bf16x2\.f32",
        r"add\.rn\.bf16x2",
        r"fma\.rn\.bf16x2",
    ],
    "mma_tensor": [
        r"mma\.sync\.aligned\.m16n8k16\.row\.col\.f32\.f16\.f16\.f32",
        r"mma\.sync\.aligned\.m16n8k16\.row\.col\.f32\.bf16\.bf16\.f32",
        r"mma\.sync\.aligned\.m16n8k16\.row\.col\.f16\.f16\.f16\.f16",
        r"mma\.sync\.aligned\.m16n8k8\.row\.col\.f32\.tf32\.tf32\.f32",
        r"ldmatrix\.sync\.aligned\.m8n8\.x4\.shared\.b16",
        r"wmma\.load\.a\.sync\.aligned\.m16n16k16\.row\.f16",
        r"wmma\.load\.b\.sync\.aligned\.m16n16k16\.col\.f16",
        r"wmma\.load\.c\.sync\.aligned\.m16n16k16\.row\.f32",
        r"wmma\.mma\.sync\.aligned\.row\.col\.m16n16k16\.f32\.f16\.f16\.f32",
        r"wmma\.store\.d\.sync\.aligned\.m16n16k16\.row\.f32",
    ],
    "basic_ret": [
        r"ret;",
    ],
}


def validate_ptx(ptx_text, name):
    errors = []
    if ".version 8.0" not in ptx_text:
        errors.append("missing .version 8.0")
    if ".target sm_80" not in ptx_text:
        errors.append("missing .target sm_80")
    if ".address_size 64" not in ptx_text:
        errors.append("missing .address_size 64")
    if ptx_text.count("{") != ptx_text.count("}"):
        errors.append(f"unbalanced braces: {{={ptx_text.count('{')} }}={ptx_text.count('}')}")

    # Validate each function body
    decls = {}
    for m in re.finditer(r"\.reg\s+\.\w+\s+(%[a-z]+)<(\d+)>;", ptx_text):
        decls[m.group(1)] = int(m.group(2))
    if not decls:
        errors.append("no .reg declarations found")

    for m in re.finditer(r"(%(?:rd|r|fd|f|h|p))(\d+)", ptx_text):
        prefix, idx = m.group(1), int(m.group(2))
        if prefix not in decls:
            errors.append(f"register {prefix}{idx} used without declaration")
        elif idx >= decls[prefix]:
            errors.append(f"register {prefix}{idx} out of declared range <{decls[prefix]}>")

    labels = set(re.findall(r"^(BB_\d+):$", ptx_text, flags=re.M))
    for tgt in re.findall(r"\bbra\s+(BB_\d+);", ptx_text):
        if tgt not in labels:
            errors.append(f"branch to undeclared label {tgt}")

    # Ensure no consecutive duplicate ret;
    if re.search(r"ret;\s*\n\s*ret;", ptx_text):
        errors.append("duplicate consecutive ret; instructions found")

    for pat in EXPECT_PATTERNS.get(name, []):
        if not re.search(pat, ptx_text):
            errors.append(f"missing expected PTX pattern: {pat}")

    return errors


def main():
    failures = 0
    results = []

    # 1. Version / smoke checks
    for flag, expected in [
        (["--version"], "prism-v75 75.0.0"),
        (["-dumpversion"], "75.0.0"),
        (["-dumpmachine"], "x86_64-pc-linux-gnu"),
    ]:
        p = subprocess.run([PRISM] + flag, capture_output=True, text=True)
        ok = (p.returncode == 0 and expected in p.stdout)
        results.append((f"cli {' '.join(flag)}", ok, p.stdout.strip()))
        if not ok:
            failures += 1

    # 2. C smoke test (return 42)
    c_src = os.path.join(OUT, "smoke42.c")
    c_bin = os.path.join(OUT, "smoke42")
    with open(c_src, "w") as f:
        f.write("int main(void) { return 42; }\n")
    p = subprocess.run([PRISM, c_src, "-o", c_bin], capture_output=True, text=True)
    if p.returncode == 0:
        os.chmod(c_bin, 0o755)
        r = subprocess.run([c_bin])
        ok = (r.returncode == 42)
        results.append(("C smoke return 42", ok, f"rc={r.returncode}"))
    else:
        ok = False
        results.append(("C smoke return 42", False, p.stderr.strip()))
    if not ok:
        failures += 1

    # 3. Compile & strictly validate each CUDA/PTX feature kernel + host bridge emission
    for name, code in KERNELS.items():
        cu_path = os.path.join(OUT, f"{name}.cu")
        ptx_path = os.path.join(OUT, f"{name}.ptx")
        host_path = f"{ptx_path}.host.c"
        with open(cu_path, "w") as f:
            f.write(code)
        p = subprocess.run(
            [PRISM, "--emit-cuda-bridge", "-arch=sm_80", cu_path, "-o", ptx_path],
            capture_output=True,
            text=True,
        )
        if p.returncode != 0:
            results.append((f"ptx {name}", False, f"compile rc={p.returncode}: {p.stderr.strip()}"))
            failures += 1
            continue
        with open(ptx_path, "r") as f:
            ptx_text = f.read()
        errs = validate_ptx(ptx_text, name)
        host_ok = os.path.exists(host_path) and os.path.getsize(host_path) > 0
        if not host_ok:
            errs.append("missing generated .host.c bridge")
        if errs:
            results.append((f"ptx {name}", False, "; ".join(errs)))
            failures += 1
        else:
            results.append((f"ptx {name}", True, f"{len(ptx_text)} B PTX + host bridge"))

    # 4. Build libprism_cuda_driver.so, libprism_ggml_cuda_bridge.so, generated host stub, and run C test harness
    drv_so = os.path.join(OUT, "libprism_cuda_driver.so")
    br_so = os.path.join(OUT, "libprism_ggml_cuda_bridge.so")
    host_o = os.path.join(OUT, "shared_mem.host.o")
    test_bin = os.path.join(OUT, "test_runtime_bridge")

    cmds = [
        ("build libprism_cuda_driver.so", [
            "gcc", "-Wall", "-Wextra", "-Werror", "-O2", "-fPIC", "-shared",
            os.path.join(ROOT, "runtime", "prism_cuda_driver.c"),
            "-ldl", "-o", drv_so,
        ]),
        ("build libprism_ggml_cuda_bridge.so", [
            "gcc", "-Wall", "-Wextra", "-Werror", "-O2", "-fPIC", "-shared",
            f"-I{os.path.join(ROOT, 'runtime')}",
            f"-I{os.path.join(ROOT, 'bridge')}",
            os.path.join(ROOT, "bridge", "prism_ggml_cuda_bridge.c"),
            f"-L{OUT}", f"-Wl,-rpath,{OUT}", "-lprism_cuda_driver",
            "-o", br_so,
        ]),
        ("compile generated shared_mem.ptx.host.c", [
            "gcc", "-Wall", "-Wextra", "-Werror", "-O2", "-fPIC", "-c",
            f"-I{os.path.join(ROOT, 'runtime')}",
            os.path.join(OUT, "shared_mem.ptx.host.c"),
            "-o", host_o,
        ]),
        ("build test_runtime_bridge", [
            "gcc", "-Wall", "-Wextra", "-Werror", "-O2",
            f"-I{os.path.join(ROOT, 'runtime')}",
            f"-I{os.path.join(ROOT, 'bridge')}",
            os.path.join(ROOT, "tests", "test_runtime_bridge.c"),
            f"-L{OUT}", f"-Wl,-rpath,{OUT}", "-lprism_ggml_cuda_bridge", "-lprism_cuda_driver",
            "-o", test_bin,
        ]),
        ("run test_runtime_bridge", [test_bin, os.path.join(OUT, "shared_mem.ptx")]),
    ]
    for label, cmd in cmds:
        p = subprocess.run(cmd, capture_output=True, text=True)
        ok = (p.returncode == 0)
        detail = (p.stdout.strip() or p.stderr.strip() or "ok").replace("\n", " | ")
        results.append((label, ok, detail))
        if not ok:
            failures += 1

    print("=== PRISM v75 CUDA/PTX EXPANSION TEST REPORT ===")
    for label, ok, detail in results:
        print(f"[{'PASS' if ok else 'FAIL'}] {label}: {detail}")
    passed = sum(1 for _, ok, _ in results if ok)
    print(f"SUMMARY: {passed}/{len(results)} passed, {failures} failed")
    sys.exit(0 if failures == 0 else 1)


if __name__ == "__main__":
    main()
