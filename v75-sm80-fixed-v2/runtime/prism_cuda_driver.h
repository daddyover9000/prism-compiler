#ifndef PRISM_CUDA_DRIVER_H
#define PRISM_CUDA_DRIVER_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef uint64_t PrismCUdeviceptr;

enum {
    PRISM_CUDA_OK = 0,
    PRISM_CUDA_ERR_NULL_ARG = -1,
    PRISM_CUDA_ERR_NO_DRIVER = -2,
    PRISM_CUDA_ERR_MISSING_SYM = -3,
    PRISM_CUDA_ERR_DRIVER_CALL = -4,
    PRISM_CUDA_ERR_IO = -5,
    PRISM_CUDA_ERR_NOT_INIT = -6
};

typedef struct PrismCudaCtx PrismCudaCtx;
typedef struct PrismCudaModule PrismCudaModule;

/* Lifecycle & device context */
int prism_cuda_init(PrismCudaCtx **out_ctx, int device_ordinal);
void prism_cuda_destroy(PrismCudaCtx *ctx);
int prism_cuda_is_available(void);
int prism_cuda_last_driver_err(const PrismCudaCtx *ctx);
const char *prism_cuda_last_err_str(const PrismCudaCtx *ctx);

/* Module loading (PTX text or cubin binary) */
int prism_cuda_load_ptx_memory(PrismCudaCtx *ctx, const char *ptx_text, PrismCudaModule **out_mod);
int prism_cuda_load_module_file(PrismCudaCtx *ctx, const char *path, PrismCudaModule **out_mod);
void prism_cuda_unload_module(PrismCudaCtx *ctx, PrismCudaModule *mod);

/* Device buffer management */
int prism_cuda_malloc(PrismCudaCtx *ctx, PrismCUdeviceptr *out_dptr, size_t bytes);
int prism_cuda_free(PrismCudaCtx *ctx, PrismCUdeviceptr dptr);
int prism_cuda_memcpy_htod(PrismCudaCtx *ctx, PrismCUdeviceptr dst, const void *src, size_t bytes);
int prism_cuda_memcpy_dtoh(PrismCudaCtx *ctx, void *dst, PrismCUdeviceptr src, size_t bytes);

/* Kernel launch & synchronization */
int prism_cuda_launch_named(
    PrismCudaCtx *ctx,
    PrismCudaModule *mod,
    const char *kernel_name,
    unsigned int grid_x, unsigned int grid_y, unsigned int grid_z,
    unsigned int block_x, unsigned int block_y, unsigned int block_z,
    unsigned int shared_mem_bytes,
    void **kernel_params
);
int prism_cuda_synchronize(PrismCudaCtx *ctx);

#ifdef __cplusplus
}
#endif

#endif /* PRISM_CUDA_DRIVER_H */
