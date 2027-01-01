#!/usr/bin/env python3
"""Prism v71 security & exploit regression suite."""
import argparse, subprocess, tempfile, time
from pathlib import Path

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prism", required=True)
    args = ap.parse_args()
    prism = str(Path(args.prism).resolve())

    cases = [
        ("float_exp_dos", "int main(void) { double x = 1e999999999; return 0; }\n", 0),
        ("pp_min_div_neg1", "#if (-9223372036854775807 - 1) / -1\nint main(void){return 1;}\n#else\nint main(void){return 0;}\n#endif\n", 0),
        ("ir_min_div_neg1", "long f(void){ long a = -9223372036854775807L - 1L; long b = -1L; return a / b; }\nint main(void){ return 0; }\n", 0),
        ("include_traversal", '#include "../../../etc/passwd"\nint main(void){ return 0; }\n', 1),
        ("huge_local_array_oom", "int main(void){ int a[1000000000]; return 0; }\n", 1),
        ("deep_nesting_dos", "int main(void){ return " + "(" * 300 + "1" + ")" * 300 + "; }\n", 1),
    ]

    with tempfile.TemporaryDirectory(prefix="prism_sec_") as td:
        d = Path(td)
        passed = 0
        for name, src, exp_rc in cases:
            f = d / f"{name}.c"
            o = d / f"{name}.out"
            f.write_text(src, encoding="utf-8")
            t0 = time.perf_counter()
            r = subprocess.run([prism, "-std=c99", "-O1", str(f), "-o", str(o)], capture_output=True, text=True, timeout=5)
            dt = (time.perf_counter() - t0) * 1000
            ok = (r.returncode == exp_rc)
            if ok:
                passed += 1
            print(f"[{'PASS' if ok else 'FAIL'}] {name}: rc={r.returncode} (exp {exp_rc}), {dt:.2f} ms")
        print(f"Security audit: {passed}/{len(cases)} passed")
        if passed != len(cases):
            raise SystemExit(1)

if __name__ == "__main__":
    main()
