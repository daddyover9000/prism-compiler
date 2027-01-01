# Prism v72 — Multi-Target x86_64 Support (Linux ELF64, macOS Mach-O, Windows PE32+/COFF)

## Supported Targets
- `--target=linux-x64` / `--target=x86_64-linux-elf` (default): System V AMD64 ABI, ELF64 `ET_REL` (`.o`) and standalone static `ET_EXEC`.
- `--target=macos-x64` / `--target=x86_64-apple-darwin` / `--target=darwin-x64`: System V AMD64 ABI with Darwin `_` symbol prefixes, 64-bit Mach-O `MH_OBJECT` (`.o`, `-c`) and `MH_EXECUTE` (`LC_MAIN` + `dyld` + `libSystem.B.dylib`).
- `--target=windows-x64` / `--target=x86_64-pc-windows-msvc` / `--target=win64`: Microsoft x64 (Win64) ABI (`rcx, rdx, r8, r9`, 32-byte shadow space, non-volatile `rsi`/`rdi`/`xmm6..xmm15` preserved), x86_64 COFF `.obj` (`-c`) and standalone PE32+ `.exe` importing `ExitProcess` from `KERNEL32.dll`.

## Host Build Commands (Blood SDK 0.0.28)
- Linux x64: `blood build prismv72.main --release --target linux-x64 -o prism-v72`
- macOS x64: `blood build prismv72.main --release --target macos-x64 -o prism-v72` (run on macOS with Xcode CLT)
- macOS arm64: `blood build prismv72.main --release --target macos-arm64 -o prism-v72` (run on macOS with Xcode CLT)
- Windows x64: `blood build prismv72.main --release --target windows-x64 -o prism-v72.exe` (run on Windows with MSVC Build Tools)

## Verification Performed on Linux x86_64 Sandbox
- `blood check . --all-errors`: `ok: check`
- `blood build --release prismv72.main`: `ok: built`
- Cross-target host LLVM IR (`--emit ir`): 43 shards cleanly emitted for `macos-x64`, `macos-arm64`, `windows-x64`.
- Security audit (`tests/security_audit_v71.py`): 6/6 passed.
- Multi-target audit (`tests/multi_target_audit_v72.py`): 4/4 passed (native Linux ELF64 execution + Mach-O structural/symbol/entry verification + GNU `objdump` `pe-x86-64`/`pei-x86-64` disassembly & Win64 ABI verification).
- Note: Native execution of Mach-O and PE32+ binaries and final host linking against Apple SDK / Windows MSVC `.lib` files require macOS and Windows hosts respectively.
