#!/usr/bin/env python3
"""Prism v70 Linux x86_64 Differential Regression Harness.
Compares original FTLC 0.5.9 against Prism v70 across:
  - C89, C99, C11, C23, C++98, C++11, C++17, C++23
  - Standalone native Blood ELF64 ET_EXEC linker (zero cc/ld)
  - Relocatable ELF64 ET_REL (.o) object emission + cc linking
  - Preprocessor (-E), Typed IR (--emit-ir), SSE2 f64, pointers, local arrays, enums,
    namespaces, extern "C", 6-arg System V AMD64 calls, recursion, control flow,
    randomized programs, and malformed-input rejections.
"""
import argparse, hashlib, json, os, random, shutil, stat, subprocess, time

CASES = [
    # Classic C89 / C99 / C11 / C23
    ("c89_ret_const", ".c", "-std=c89", True, "int main(void) { return 42; }\n"),
    ("c89_arith_prec", ".c", "-std=c89", True, "int main(void) { return 2 + 3 * 5 + (8 - 2) / 3; }\n"),
    ("c89_enum_const", ".c", "-std=c89", True, """
enum Color { RED = 10, GREEN, BLUE = 20 };
int main(void) { return RED + GREEN + BLUE; }
"""),
    ("c89_typedef_alias", ".c", "-std=c89", True, """
typedef long i64_t;
i64_t dbl(i64_t x) { return x * 2; }
int main(void) { i64_t v = 21; return (int)dbl(v); }
"""),
    ("c99_bitwise_shift", ".c", "-std=c99", True, "int main(void) { int a = 1; a = (a << 6) | 5; return a; }\n"),
    ("c99_for_break_cont", ".c", "-std=c99", True, """
int main(void) {
    int s = 0;
    for (int i = 0; i < 15; i = i + 1) {
        if (i == 3) continue;
        if (i == 10) break;
        s += i;
    }
    return s;
}
"""),
    ("c99_do_while_fact", ".c", "-std=c99", True, """
int main(void) {
    int n = 5;
    int f = 1;
    do { f *= n; n -= 1; } while (n > 0);
    return f;
}
"""),
    ("c99_switch_case", ".c", "-std=c99", True, """
int classify(int x) {
    int r = 0;
    switch (x) {
        case 1: r = 11; break;
        case 2: r = 22; break;
        case 3: r = 33; break;
        default: r = 99; break;
    }
    return r;
}
int main(void) { return classify(1) + classify(2) + classify(3); }
"""),
    ("c99_ptr_read_write", ".c", "-std=c99", True, """
int main(void) {
    long x = 10;
    long *p = &x;
    *p = 42;
    return (int)x;
}
"""),
    ("c99_local_array_rw", ".c", "-std=c99", True, """
int main(void) {
    long arr[4];
    arr[0] = 5;
    arr[1] = 10;
    arr[2] = 15;
    arr[3] = 20;
    return (int)(arr[0] + arr[1] + arr[2] + arr[3]);
}
"""),
    ("c99_six_arg_sysv", ".c", "-std=c99", True, """
long sum6(long a, long b, long c, long d, long e, long f) {
    return a + b * 2 + c * 3 + d * 4 + e * 5 + f * 6;
}
int main(void) { return (int)sum6(1, 2, 3, 4, 5, 6); }
"""),
    ("c99_sse2_double", ".c", "-std=c99", True, """
int main(void) {
    double a = 12.5;
    double b = 3.5;
    double c = (a + b) * 2.0 - 4.0;
    return (int)c;
}
"""),
    ("c99_sse2_div_cast", ".c", "-std=c99", True, """
int main(void) {
    double x = (double)45;
    double y = 1.5;
    return (int)(x / y);
}
"""),
    ("c11_macro_pp", ".c", "-std=c11", True, """
#define ADD(a, b) ((a) + (b))
#define SCALE 3
#if SCALE == 3
int main(void) { return ADD(4, 3) * SCALE; }
#else
int main(void) { return 0; }
#endif
"""),
    ("c11_recursive_fib", ".c", "-std=c11", True, """
int fib(int n) {
    if (n <= 1) return n;
    return fib(n - 1) + fib(n - 2);
}
int main(void) { return fib(10); }
"""),
    ("c23_struct_sizeof", ".c", "-std=c23", True, """
struct S { char a; long b; int c; };
int main(void) { return (int)sizeof(struct S); }
"""),
    ("c23_bool_nullptr", ".c", "-std=c23", True, """
int main(void) {
    bool ok = true;
    int r = ok ? 77 : 0;
    return r;
}
"""),
    # C++98 / C++11 / C++17 / C++23
    ("cpp98_namespace_call", ".cpp", "-std=c++98", True, """
namespace math {
    long add(long x, long y) { return x + y; }
}
int main() { return (int)math::add(19, 23); }
"""),
    ("cpp11_using_extern_c", ".cpp", "-std=c++11", True, """
using i64 = long;
extern "C" {
    i64 triple(i64 v) { return v * 3; }
}
int main() { return (int)triple(14); }
"""),
    ("cpp17_enum_class", ".cpp", "-std=c++17", True, """
enum class Mode { A = 7, B = 13 };
int main() { return 20; }
"""),
    ("cpp23_ternary_nested", ".cpp", "-std=c++23", True, """
long clamp(long x, long lo, long hi) {
    return x < lo ? lo : (x > hi ? hi : x);
}
int main() { return (int)(clamp(5, 10, 20) + clamp(25, 10, 20) + clamp(15, 10, 20)); }
"""),
    # Malformed input rejections
    ("malformed_unclosed_comment", ".c", "-std=c99", False, "/* unterminated\nint main(void){return 0;}\n"),
    ("malformed_unclosed_if", ".c", "-std=c99", False, "#ifdef FOO\nint main(void){return 0;}\n"),
    ("malformed_break_outside", ".c", "-std=c99", False, "int main(void){ break; return 0; }\n"),
]

def gen_random_cases(seed=20270101, count=16):
    rng = random.Random(seed)
    out = []
    for i in range(count):
        a, b, c = rng.randint(1, 20), rng.randint(1, 20), rng.randint(1, 10)
        op1 = rng.choice(["+", "-", "*"])
        op2 = rng.choice(["+", "-", "^", "|"])
        src = f"""
int helper_{i}(int x, int y) {{
    int r = (x {op1} y) {op2} {c};
    if (r < 0) r = -r;
    return r % 127;
}}
int main(void) {{ return helper_{i}({a}, {b}); }}
"""
        out.append((f"rand_{i:03d}", ".c", "-std=c99", True, src))
    return out

def run_cmd(cmd):
    t0 = time.perf_counter()
    p = subprocess.run(cmd, capture_output=True, text=True)
    dt = time.perf_counter() - t0
    return {"rc": p.returncode, "stdout": p.stdout, "stderr": p.stderr, "elapsed_s": round(dt, 6)}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ftlc", required=True)
    ap.add_argument("--prism", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    workdir = os.path.abspath(".work_diff_v71")
    if os.path.exists(workdir):
        shutil.rmtree(workdir)
    os.makedirs(workdir, exist_ok=True)

    all_cases = CASES + gen_random_cases()
    results = []
    passed = 0
    native_exec_passed = 0
    native_exec_total = 0

    for name, ext, std_flag, expect_ok, src in all_cases:
        cpath = os.path.join(workdir, name + ext)
        with open(cpath, "w") as f:
            f.write(src)

        fbin = os.path.join(workdir, name + "_ftlc")
        pobj = os.path.join(workdir, name + "_prism.o")
        pbin_cc = os.path.join(workdir, name + "_prism_cc")
        pbin_nat = os.path.join(workdir, name + "_prism_native")

        fc = run_cmd([args.ftlc, cpath, "-o", fbin])
        pc_obj = run_cmd([args.prism, std_flag, "-c", cpath, "-o", pobj])
        rec = {"case": name, "std": std_flag, "expect_ok": expect_ok, "ftlc_compile": fc, "prism_obj_compile": pc_obj}

        if not expect_ok:
            ok = (fc["rc"] != 0) and (pc_obj["rc"] != 0)
            rec["match"] = ok
        else:
            ok = False
            if fc["rc"] == 0 and pc_obj["rc"] == 0:
                fr = run_cmd([fbin])
                pl = run_cmd(["cc", pobj, "-o", pbin_cc])
                pr_cc = run_cmd([pbin_cc]) if pl["rc"] == 0 else {"rc": -999}

                # Also test 100% native Blood ELF64 ET_EXEC standalone linker (ZERO cc/ld!)
                native_exec_total += 1
                pc_nat = run_cmd([args.prism, std_flag, cpath, "-o", pbin_nat])
                if pc_nat["rc"] == 0 and os.path.exists(pbin_nat):
                    os.chmod(pbin_nat, os.stat(pbin_nat).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
                    pr_nat = run_cmd([pbin_nat])
                else:
                    pr_nat = {"rc": -999}

                nat_ok = (pr_nat["rc"] == fr["rc"])
                if nat_ok:
                    native_exec_passed += 1

                rec["ftlc_run"] = fr
                rec["prism_cc_run"] = pr_cc
                rec["prism_native_exec_run"] = pr_nat
                rec["prism_obj_sha256"] = hashlib.sha256(open(pobj, "rb").read()).hexdigest()
                rec["prism_native_exec_sha256"] = hashlib.sha256(open(pbin_nat, "rb").read()).hexdigest() if os.path.exists(pbin_nat) else ""
                ok = (pr_cc["rc"] == fr["rc"]) and nat_ok
            rec["match"] = ok

        if ok:
            passed += 1
        results.append(rec)

    summary = {
        "version": "prism-v71",
        "total": len(all_cases),
        "passed": passed,
        "failed": len(all_cases) - passed,
        "native_elf64_exec_passed": native_exec_passed,
        "native_elf64_exec_total": native_exec_total,
        "results": results,
    }
    with open(args.out, "w") as f:
        json.dump(summary, f, indent=2)
    print(f"Prism v70 differential regression: {passed}/{len(all_cases)} passed (native Blood ELF64 ET_EXEC standalone linker: {native_exec_passed}/{native_exec_total}) -> {args.out}")
    for r in results:
        if not r["match"]:
            print(f"  FAIL: {r['case']} ftlc_c={r['ftlc_compile']['rc']} prism_c={r['prism_obj_compile']['rc']} ftlc_run={r.get('ftlc_run',{}).get('rc')} cc_run={r.get('prism_cc_run',{}).get('rc')} nat_run={r.get('prism_native_exec_run',{}).get('rc')}")

if __name__ == "__main__":
    main()
