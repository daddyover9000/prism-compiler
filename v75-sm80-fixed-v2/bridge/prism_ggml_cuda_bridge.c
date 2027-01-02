#define _POSIX_C_SOURCE 200809L
#include "prism_ggml_cuda_bridge.h"

#include <limits.h>
#include <stdio.h>
#include <stdlib.h>

#define PRISM_MAX_PTX_BYTES (64u * 1024u * 1024u)

static char *read_entire_file(const char *path) {
    FILE *fp = fopen(path, "rb");
    if (!fp) return NULL;
    if (fseek(fp, 0, SEEK_END) != 0) { fclose(fp); return NULL; }
    long sz = ftell(fp);
    if (sz <= 0 || (unsigned long)sz > PRISM_MAX_PTX_BYTES) { fclose(fp); return NULL; }
    rewind(fp);
    char *buf = (char *)malloc((size_t)sz + 1);
    if (!buf) { fclose(fp); return NULL; }
    size_t got = fread(buf, 1, (size_t)sz, fp);
    fclose(fp);
    if (got != (size_t)sz) { free(buf); return NULL; }
    buf[sz] = '\0';
    return buf;
}

int prism_ggml_bridge_open_ptx_file(PrismGgmlBridge *b, const char *ptx_path, int device_ordinal) {
    if (!b || !ptx_path) return PRISM_CUDA_ERR_NULL_ARG;
    b->ctx = NULL;
    b->mod = NULL;
    b->hw_parity_verified = 0;

    char *ptx = read_entire_file(ptx_path);
    if (!ptx) return PRISM_CUDA_ERR_IO;

    int rc = prism_cuda_init(&b->ctx, device_ordinal);
    if (rc != PRISM_CUDA_OK) {
        free(ptx);
        return rc;
    }

    rc = prism_cuda_load_ptx_memory(b->ctx, ptx, &b->mod);
    free(ptx);
    if (rc != PRISM_CUDA_OK) {
        prism_cuda_destroy(b->ctx);
        b->ctx = NULL;
        return rc;
    }
    return PRISM_CUDA_OK;
}

void prism_ggml_bridge_close(PrismGgmlBridge *b) {
    if (!b) return;
    if (b->ctx && b->mod) prism_cuda_unload_module(b->ctx, b->mod);
    if (b->ctx) prism_cuda_destroy(b->ctx);
    b->ctx = NULL;
    b->mod = NULL;
    b->hw_parity_verified = 0;
}

int prism_ggml_launch_1d(
    PrismGgmlBridge *b,
    const char *kernel_name,
    PrismCUdeviceptr d_a,
    PrismCUdeviceptr d_b,
    PrismCUdeviceptr d_out,
    int64_t n_elems,
    unsigned int block_size
) {
    if (!b || !b->ctx || !b->mod || !kernel_name) return PRISM_CUDA_ERR_NULL_ARG;
    if (d_a == 0 || d_b == 0 || d_out == 0) return PRISM_CUDA_ERR_NULL_ARG;
    if (n_elems <= 0) return PRISM_CUDA_OK;
    if (block_size == 0) block_size = 256;
    if (n_elems > INT64_MAX - (int64_t)block_size + 1) return PRISM_CUDA_ERR_NULL_ARG;
    int64_t grid_64 = (n_elems + (int64_t)block_size - 1) / (int64_t)block_size;
    if (grid_64 <= 0 || grid_64 > (int64_t)UINT_MAX) return PRISM_CUDA_ERR_NULL_ARG;
    unsigned int grid_x = (unsigned int)grid_64;
    void *params[4] = { &d_a, &d_b, &d_out, &n_elems };
    return prism_cuda_launch_named(b->ctx, b->mod, kernel_name, grid_x, 1, 1, block_size, 1, 1, 0, params);
}

int prism_ggml_launch_mma_tile(
    PrismGgmlBridge *b,
    const char *kernel_name,
    PrismCUdeviceptr d_a,
    PrismCUdeviceptr d_b,
    PrismCUdeviceptr d_c,
    unsigned int grid_x,
    unsigned int grid_y,
    unsigned int shared_mem_bytes
) {
    if (!b || !b->ctx || !b->mod || !kernel_name) return PRISM_CUDA_ERR_NULL_ARG;
    if (d_a == 0 || d_b == 0 || d_c == 0) return PRISM_CUDA_ERR_NULL_ARG;
    if (grid_x == 0 || grid_y == 0) return PRISM_CUDA_ERR_NULL_ARG;
    void *params[3] = { &d_a, &d_b, &d_c };
    return prism_cuda_launch_named(b->ctx, b->mod, kernel_name, grid_x, grid_y, 1, 32, 1, 1, shared_mem_bytes, params);
}

int prism_ggml_can_replace_native_sm80(const PrismGgmlBridge *b) {
    (void)b;
    /* Keep returning 0 until full ggml operator parity passes on SM80 hardware. */
    return 0;
}
