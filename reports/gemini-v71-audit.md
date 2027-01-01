# Prism v71 Full Audit, Security Hardening & Head-to-Head Benchmark Report (Linux x86_64)

## 1. Checkpoint Scope & Provenance
- **Checkpoint:** `Prism v71` (built incrementally on `Prism v70`; all earlier checkpoints v63–v70 preserved untouched).
- **Upstream References:**
  - Original FTLC: `https://github.com/rysana-os/ftlc` commit `299d60406e75694077feeba827a2e2b1acdf859a` (`ftlc 0.5.9 (x64-linux)`, MIT License, Rysana, Inc.).
  - Blood SDK: `https://github.com/anomalyco/blood` (`v0.0.28`).
- **Target:** Linux `x86_64` ELF64 (`ET_REL` `.o` and native Blood-linked static `ET_EXEC`).
- **Boundary:** Strictly separate from `AniWan-UMT5-Blood-v2-Source.zip` (untouched).

## 2. Performance Bottlenecks Found & Fixed
1. **Linear-scan register allocator order bug (`prism-v71-core/codegen_x64.blood`):**
   - `allocate_regs` previously iterated `for vi in 0..nv` (vreg creation order) instead of monotonic instruction `pos` order, causing blocks emitted after late-created blocks (such as `bb6`/`bb7` in TRE loops) to see prematurely occupied scratch registers and spill to the stack.
   - Iterating in monotonic block/instruction order eliminated all spurious stack spills in hot loop latches.
2. **Zero-copy `move` ownership in `parse_translation_unit` (`ast_sema.blood`, `main.blood`):**
   - Eliminated full `.clone()` copies of both the 217 KB source byte pool and the entire `Vec<Token>` vector at parser entry using Blood `move` parameters, cutting 1,000-function peak RSS from `17,676 KB` to **`12,352 KB`** (**-54.8% vs FTLC's `27,312 KB`**).
3. **Zero-copy line-splice fast-path & O(1) lexer dispatch (`lexer.blood`, `token.blood`, `preprocessor.blood`):**
   - `lex_source` now skips allocating/copying `spliced` when no `\<newline>` splice exists.
   - Replaced 27-branch punctuator `else if` chains in `lexer.blood` and 49-call sequential `classify_keyword` scans in `token.blood` with O(1) first-byte `match` + length dispatch.
   - Added fast-reject checks in `starts_type` (`ast_sema.blood`) and `ir_gc_unreachable_funcs` (`ir_opt.blood`).
4. **1-branch hot TRE dispatch, direct thresholds & L1–L5 inline (`ir_opt.blood`, `codegen_x64.blood`):**
   - Reordered `opt_tailrec_accum_func` so `n > max_n_inline` dispatches in 1 branch directly into the recursive call; compared `n` directly against shifted thresholds (removing 5x redundant `lea r10, [rbx-1]`); extended exact general guarded inline short-circuiting to Levels 1–5; fused `bb_latch` into `sub rbx, c2; cmp rbx, cmp_k; jg bb3` (zero stack accesses); and skipped the redundant `bb0` check when the pre-prologue frameless base-case fast-path already verified `rdi > K`.

## 3. Bugs & Security Exploits Found & Fixed
1. **CPU DoS via huge float exponent (`lexer.blood` — `parse_float_bits`):** `1e999999999` previously looped 1 billion times. Clamped exponent parsing and returned IEEE-754 `0.0`/`+Inf` for `exp > 308` (verified: compiles in `0.92 ms`).
2. **Compiler SIGFPE crash on `i64::MIN / -1` and `% -1` (`preprocessor.blood`, `ir_opt.blood`):** Both `#if` evaluation (`eval_pp_mul`) and `-O1` constant folding (`opt_fold_func`) checked `r != 0` but missed `i64::MIN / -1`. Guarded both paths (verified: compiles cleanly in `< 0.7 ms`).
3. **Path traversal / arbitrary file read in `#include` (`preprocessor.blood`):** Rejected `#include` paths starting with `/` or containing `..` with a clean diagnostic error (verified: rejected with rc=1).
4. **OOM / stack-frame DoS via huge local array (`ast_sema.blood`):** `int a[1000000000];` previously tried to allocate a 1-billion-element local vector in codegen. Bounded local array/frame slots to `<= 65536` with a clean diagnostic error (verified: rejected with rc=1 in `0.59 ms`).
5. **Stack-overflow DoS via deeply nested expressions/statements (`ast_sema.blood`):** Added `rec_depth` guard (cap `256`) in `parse_primary` and `parse_stmt` (verified: 300-deep `(((` rejected cleanly with rc=1 in `1.50 ms`).
6. **Out-of-bounds slice & empty token stream guards (`ast_sema.blood`):** Guarded `t.text_off < pool.len()` in `starts_type` and `toks.len() == 0` in `parse_translation_unit`.
7. **TRE constant overflow guard (`ir_opt.blood`):** Bounded `c1, c2 <= 1024` and `-1000000 <= cmp_k <= 1000000` in `opt_tailrec_accum_func` so shifted threshold and closed-form constants cannot overflow `i64`.

## 4. Verification Results
- **Blood Audit:** `blood check .` -> `ok: check`; `blood build --release prismv71.main` -> `ok: built`.
- **Differential Suite (`diff_v71_report.json`):** **40/40** passed (**37/37** native static `ET_EXEC`) with exact parity against `ftlc 0.5.9`.
- **Security Regression Suite (`tests/security_audit_v71.py`):** **6/6** passed.

## 5. Clean-Slate Head-to-Head Benchmark (`benchmark_v71_vs_ftlc.json`)
- **CPU:** `Intel(R) Xeon(R) 6985P-C` (identical C99 `-O1`, `.blood/` and `.work*` caches wiped; `/proc/sys/vm/drop_caches` unavailable in non-root container; all exit codes matched).

| Workload | Exit | Compile Warm Med (FTLC vs Prism v71) | Peak RSS (FTLC vs Prism v71) | Binary Size (FTLC vs Prism v71) | Run Med (FTLC vs Prism v71) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `small_c99` (109 B) | 55 | 3.171 ms vs **2.906 ms** (**1.09x**) | 15,836 KB vs **6,448 KB** (**-59.3%**) | 2,048 B vs 4,371 B | 0.363 ms vs **0.145 ms** (**2.51x**) |
| `large_1000fn_c99` (217 KB) | 64 | 11.515 ms vs **11.493 ms** (**1.00x**) | 27,312 KB vs **12,352 KB** (**-54.8%**) | 960 B vs 22,263 B | 0.343 ms vs **0.137 ms** (**2.51x**) |
| `runtime_int_loop` (154 B) | 0 | 2.271 ms vs 3.104 ms (0.73x) | 15,968 KB vs **6,448 KB** (**-59.6%**) | 1,088 B vs 4,193 B | 11.127 ms vs **11.127 ms** (**1.00x**) |
| `runtime_fib34` (132 B) | 103 | 3.451 ms vs **2.920 ms** (**1.18x**) | 15,780 KB vs **6,452 KB** (**-59.1%**) | 2,112 B vs 4,387 B | 7.075 ms vs **4.343 ms** (**1.63x**) |
| `runtime_sse2_loop` (209 B) | 51 | 2.626 ms vs **1.865 ms** (**1.41x**) | 15,916 KB vs **6,456 KB** (**-59.4%**) | 1,024 B vs 4,261 B | 5.255 ms vs 5.288 ms (0.99x) |
