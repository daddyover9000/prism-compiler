#!/usr/bin/env python3
"""Prism v72 Multi-Target Verification Suite (Linux ELF64 + macOS Mach-O + Windows COFF/PE32+)."""
import argparse, json, os, re, struct, subprocess, tempfile

CASES = [
    ("sum6_abi", "c", 21, """
int sum6(int a, int b, int c, int d, int e, int f) { return a + b + c + d + e + f; }
int main() { return sum6(1, 2, 3, 4, 5, 6); }
"""),
    ("fib34_tre", "c", 231, """
int fib(int n) { if (n <= 1) return n; return fib(n - 1) + fib(n - 2); }
int main() { return fib(34) & 255; }
"""),
    ("sse2_loop", "c", 136, """
int main() {
    double acc = 0.0;
    for (int i = 0; i < 10000; i = i + 1) { acc = acc + 0.5; }
    return ((int)acc) & 255;
}
"""),
    ("cpp_namespace", "cpp", 42, """
namespace math {
    int add_scaled(int a, int b) { return a + b * 2; }
}
int main() {
    int x = 18;
    int y = 12;
    return math::add_scaled(x, y);
}
"""),
]

def verify_macho_obj(path):
    b = open(path, "rb").read()
    magic, cputype, _, filetype, ncmds, _, _, _ = struct.unpack_from("<IIIIIIII", b, 0)
    assert magic == 0xfeedfacf and cputype == 0x01000007 and filetype == 1
    off, syms = 32, []
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from("<II", b, off)
        if cmd == 0x02:
            symoff, nsyms, stroff, _ = struct.unpack_from("<IIII", b, off + 8)
            for si in range(nsyms):
                n_strx = struct.unpack_from("<I", b, symoff + si * 16)[0]
                end = b.index(b"\0", stroff + n_strx)
                syms.append(b[stroff + n_strx:end].decode())
        off += cmdsize
    assert "_main" in syms, f"missing _main in {syms}"
    return len(b), syms

def verify_macho_exec(path):
    b = open(path, "rb").read()
    magic, cputype, _, filetype, ncmds, _, _, _ = struct.unpack_from("<IIIIIIII", b, 0)
    assert magic == 0xfeedfacf and cputype == 0x01000007 and filetype == 2
    off, entryoff = 32, None
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from("<II", b, off)
        if cmd == 0x80000028:
            entryoff, _ = struct.unpack_from("<QQ", b, off + 8)
        off += cmdsize
    assert entryoff is not None and 4096 <= entryoff < len(b)
    return len(b), entryoff

def verify_win_obj(path):
    out = subprocess.check_output(["objdump", "-h", "-t", "-r", path], text=True)
    assert "file format pe-x86-64" in out
    assert " main" in out
    return os.path.getsize(path)

def verify_win_pe(path):
    hdr = subprocess.check_output(["objdump", "-p", path], text=True)
    assert "file format pei-x86-64" in hdr
    assert "Magic\t\t\t020b\t(PE32+)" in hdr
    assert "DLL Name: KERNEL32.dll" in hdr
    assert "ExitProcess" in hdr
    dis = subprocess.check_output(["objdump", "-d", path], text=True)
    # Verify Win64 non-volatile registers xmm6..xmm15 and rdi/rsi are never clobbered
    for reg in ["%xmm6", "%xmm7", "%xmm8", "%xmm9", "%xmm10", "%xmm11", "%xmm12", "%xmm13", "%xmm14", "%xmm15", "%rdi", "%rsi"]:
        assert reg not in dis, f"Win64 non-volatile register {reg} used in {path}!"
    return os.path.getsize(path)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prism", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    results = []
    with tempfile.TemporaryDirectory() as td:
        for name, ext, exp_rc, code in CASES:
            src = os.path.join(td, f"{name}.{ext}")
            open(src, "w").write(code)
            # 1. Linux x64 native exec
            lin_exe = os.path.join(td, f"{name}_linux")
            subprocess.check_call([args.prism, "--target=linux-x64", "-O1", src, "-o", lin_exe])
            os.chmod(lin_exe, 0o755)
            rc = subprocess.run([lin_exe]).returncode
            assert rc == exp_rc, f"{name} linux rc={rc} expected={exp_rc}"
            # 2. macOS Mach-O .o + MH_EXECUTE
            mac_o = os.path.join(td, f"{name}_mac.o")
            mac_e = os.path.join(td, f"{name}_mac")
            subprocess.check_call([args.prism, "--target=macos-x64", "-O1", "-c", src, "-o", mac_o])
            subprocess.check_call([args.prism, "--target=macos-x64", "-O1", src, "-o", mac_e])
            mac_o_sz, mac_syms = verify_macho_obj(mac_o)
            mac_e_sz, mac_entry = verify_macho_exec(mac_e)
            # 3. Windows COFF .obj + PE32+ .exe
            win_o = os.path.join(td, f"{name}_win.obj")
            win_e = os.path.join(td, f"{name}_win.exe")
            subprocess.check_call([args.prism, "--target=windows-x64", "-O1", "-c", src, "-o", win_o])
            subprocess.check_call([args.prism, "--target=windows-x64", "-O1", src, "-o", win_e])
            win_o_sz = verify_win_obj(win_o)
            win_e_sz = verify_win_pe(win_e)
            rec = {
                "case": name,
                "linux_native_rc": rc,
                "expected_rc": exp_rc,
                "macos_obj_bytes": mac_o_sz,
                "macos_exec_bytes": mac_e_sz,
                "macos_entry_off": hex(mac_entry),
                "windows_obj_bytes": win_o_sz,
                "windows_pe64_bytes": win_e_sz,
                "win64_abi_clean": True,
            }
            results.append(rec)
            print(f"[PASS] {name}: linux_rc={rc}, mac_o={mac_o_sz}B, mac_exec={mac_e_sz}B, win_obj={win_o_sz}B, win_exe={win_e_sz}B (Win64 ABI clean)")
    open(args.out, "w").write(json.dumps({"passed": len(results), "total": len(CASES), "results": results}, indent=2))
    print(f"Multi-target audit: {len(results)}/{len(CASES)} passed")

if __name__ == "__main__":
    main()
