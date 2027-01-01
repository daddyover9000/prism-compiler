#!/usr/bin/env python3
"""Apples-to-apples benchmark: Prism v70 (Blood, --release) vs Original FTLC 0.5.9.
Runs identical C workloads on the exact same Linux x86_64 CPU, verifying identical
computed exit codes and measuring:
  1. Cold & warm compile+link wall time (standalone executable emission)
  2. Peak RSS of compiler process (/usr/bin/time or ru_maxrss per subprocess)
  3. Generated executable size
  4. Compiled program execution time (integer loop, recursion fib(34), SSE2 double loop)
"""
import argparse, json, os, shutil, stat, statistics, subprocess, tempfile, time

WORKDIR = None
FTLC = None
PRISM = None

def run_timed(cmd):
    t0 = time.perf_counter()
    p = subprocess.run(cmd, capture_output=True, text=True)
    dt = time.perf_counter() - t0
    return p.returncode, dt, p.stdout, p.stderr

def measure_rss_kb(cmd):
    # Use python subprocess + /usr/bin/time if available, else /proc/self/status fallback via wait4
    pid = os.fork()
    if pid == 0:
        devnull = os.open(os.devnull, os.O_RDWR)
        os.dup2(devnull, 1)
        os.dup2(devnull, 2)
        os.execvp(cmd[0], cmd)
    _, status, rusage = os.wait4(pid, 0)
    rc = os.waitstatus_to_exitcode(status)
    return rc, rusage.ru_maxrss

def gen_large_c(n_funcs=1000):
    lines = ["// Deterministic multi-function C99 benchmark (~200 KB)\n"]
    for i in range(n_funcs):
        a = (i * 7 + 3) % 31 + 1
        b = (i * 11 + 5) % 19 + 1
        prev = f"fn_{i-1}(x)" if i > 0 and i % 10 != 0 else "x"
        lines.append(f"""long fn_{i}(long x) {{
    long acc = {prev};
    long k = {a};
    for (long j = 0; j < 4; j += 1) {{
        if ((j & 1) == 0) acc += (k ^ {b}) + j;
        else acc -= (j * {a}) & 15;
    }}
    return acc & 0xFFFF;
}}
""")
    calls = " + ".join([f"fn_{i}({i % 7 + 1})" for i in range(0, n_funcs, 10)])
    lines.append(f"int main(void) {{ long s = {calls}; return (int)(s % 127); }}\n")
    return "".join(lines)

WORKLOADS = {
    "small_c99": """
int fib(int n) { if (n <= 1) return n; return fib(n - 1) + fib(n - 2); }
int main(void) { return fib(10); }
""",
    "large_1000fn_c99": gen_large_c(1000),
    "runtime_int_loop": """
int main(void) {
    long s = 0;
    for (long i = 0; i < 20000000; i += 1) {
        s = (s + i * 3 + 7) ^ (i >> 2);
    }
    return (int)(s & 127);
}
""",
    "runtime_fib34": """
long fib(long n) {
    if (n <= 1) return n;
    return fib(n - 1) + fib(n - 2);
}
int main(void) { return (int)(fib(34) & 127); }
""",
    "runtime_sse2_loop": """
int main(void) {
    double acc = 1.0;
    double step = 0.0001;
    for (long i = 0; i < 10000000; i += 1) {
        acc = acc + step;
        if (acc > 100.0) acc = acc - 50.0;
    }
    return (int)acc;
}
""",
}

def main():
    global WORKDIR, FTLC, PRISM
    ap = argparse.ArgumentParser()
    ap.add_argument("--ftlc", required=True)
    ap.add_argument("--prism", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    FTLC = os.path.abspath(args.ftlc)
    PRISM = os.path.abspath(args.prism)
    WORKDIR = tempfile.mkdtemp(prefix="prism-v71-bench-")

    report = {"cpu": open("/proc/cpuinfo").read().splitlines()[4], "workloads": {}}
    for name, src in WORKLOADS.items():
        cpath = os.path.join(WORKDIR, name + ".c")
        open(cpath, "w").write(src)
        src_bytes = os.path.getsize(cpath)

        fbin = os.path.join(WORKDIR, name + "_ftlc")
        pbin = os.path.join(WORKDIR, name + "_prism")

        # Cold compile+link
        fc_rc, fc_cold, _, fc_err = run_timed([FTLC, "-O1", cpath, "-o", fbin])
        pc_rc, pc_cold, _, pc_err = run_timed([PRISM, "-O1", cpath, "-o", pbin])
        assert fc_rc == 0, f"ftlc failed on {name}: {fc_err}"
        assert pc_rc == 0, f"prism failed on {name}: {pc_err}"
        os.chmod(pbin, os.stat(pbin).st_mode | stat.S_IXUSR)

        # Warm compile+link (median of 5 runs for large, 20 for small)
        reps = 5 if name == "large_1000fn_c99" else 20
        ftlc_warm = [run_timed([FTLC, "-O1", cpath, "-o", fbin])[1] for _ in range(reps)]
        prism_warm = [run_timed([PRISM, "-O1", cpath, "-o", pbin])[1] for _ in range(reps)]
        os.chmod(pbin, os.stat(pbin).st_mode | stat.S_IXUSR)

        # Peak RSS
        _, ftlc_rss = measure_rss_kb([FTLC, "-O1", cpath, "-o", fbin])
        _, prism_rss = measure_rss_kb([PRISM, "-O1", cpath, "-o", pbin])
        os.chmod(pbin, os.stat(pbin).st_mode | stat.S_IXUSR)

        # Execution verification & timing (3 runs for runtime_* workloads, 1 for compile workloads)
        run_reps = 3 if name.startswith("runtime_") else 1
        ftlc_runs = [run_timed([fbin]) for _ in range(run_reps)]
        prism_runs = [run_timed([pbin]) for _ in range(run_reps)]
        f_exit = ftlc_runs[0][0]
        p_exit = prism_runs[0][0]
        assert f_exit == p_exit, f"EXIT MISMATCH on {name}: ftlc={f_exit} vs prism={p_exit}"

        ftlc_med_c = statistics.median(ftlc_warm)
        prism_med_c = statistics.median(prism_warm)
        ftlc_med_r = statistics.median([x[1] for x in ftlc_runs])
        prism_med_r = statistics.median([x[1] for x in prism_runs])

        rec = {
            "source_bytes": src_bytes,
            "exit_code": f_exit,
            "outputs_match": True,
            "ftlc_compile_cold_ms": round(fc_cold * 1000, 3),
            "prism_compile_cold_ms": round(pc_cold * 1000, 3),
            "ftlc_compile_warm_med_ms": round(ftlc_med_c * 1000, 3),
            "prism_compile_warm_med_ms": round(prism_med_c * 1000, 3),
            "compile_speedup_prism_over_ftlc": round(ftlc_med_c / prism_med_c, 2),
            "ftlc_peak_rss_kb": ftlc_rss,
            "prism_peak_rss_kb": prism_rss,
            "ftlc_bin_bytes": os.path.getsize(fbin),
            "prism_bin_bytes": os.path.getsize(pbin),
            "ftlc_run_med_ms": round(ftlc_med_r * 1000, 3),
            "prism_run_med_ms": round(prism_med_r * 1000, 3),
            "runtime_ratio_ftlc_over_prism": round(ftlc_med_r / prism_med_r, 2) if prism_med_r > 0 else 0,
        }
        report["workloads"][name] = rec
        print(f"{name:18s} ({src_bytes:6d} B, exit={f_exit:3d}): "
              f"compile warm FTLC={rec['ftlc_compile_warm_med_ms']:7.2f}ms vs Prism={rec['prism_compile_warm_med_ms']:7.2f}ms ({rec['compile_speedup_prism_over_ftlc']}x) | "
              f"RSS FTLC={ftlc_rss}KB vs Prism={prism_rss}KB | "
              f"run FTLC={rec['ftlc_run_med_ms']:7.2f}ms vs Prism={rec['prism_run_med_ms']:7.2f}ms")

    with open(args.out, "w") as f:
        json.dump(report, f, indent=2)
    print("Saved " + args.out)

if __name__ == "__main__":
    main()
