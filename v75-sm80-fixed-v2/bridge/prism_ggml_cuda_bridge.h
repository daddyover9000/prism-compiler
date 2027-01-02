#ifndef PRISM_GGML_CUDA_BRIDGE_H
#define PRISM_GGML_CUDA_BRIDGE_H

#include "prism_cuda_driver.h"
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/*
 * Minimal integration bridge connecting Prism v75 PTX kernels to ggml / sd-cli.
 * STATUS: Interface + Driver-API dispatch implemented.
 *         NOT yet parity-verified against native SM80 CUDA (requires ptxas + GPU).
 */

typedef struct PrismGgmlBridge {
    PrismCudaCtx *ctx;
    PrismCudaModule *mod;
    int hw_parity_verified; /* 0 until real SM80 ptxas + GPU parity suite passes */
} PrismGgmlBridge;

int prism_ggml_bridge_open_ptx_file(PrismGgmlBridge *b, const char *ptx_path, int device_ordinal);
void prism_ggml_bridge_close(PrismGgmlBridge *b);

/* Generic 1D elementwise launch (e.g., add, mul, f16/bf16 cast) */
int prism_ggml_launch_1d(
    PrismGgmlBridge *b,
    const char *kernel_name,
    PrismCUdeviceptr d_a,
    PrismCUdeviceptr d_b,
    PrismCUdeviceptr d_out,
    int64_t n_elems,
    unsigned int block_size
);

/* SM80 MMA tile kernel launch (m16n8k16 / wmma m16n16k16) */
int prism_ggml_launch_mma_tile(
    PrismGgmlBridge *b,
    const char *kernel_name,
    PrismCUdeviceptr d_a,
    PrismCUdeviceptr d_b,
    PrismCUdeviceptr d_c,
    unsigned int grid_x,
    unsigned int grid_y,
    unsigned int shared_mem_bytes
);

/* Explicit capability guard: returns 0 until SM80 GPU parity tests pass. */
int prism_ggml_can_replace_native_sm80(const PrismGgmlBridge *b);

#ifdef __cplusplus
}
#endif

#endif /* PRISM_GGML_CUDA_BRIDGE_H */
