#define _POSIX_C_SOURCE 200809L
#include "prism_cuda_driver.h"

#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef int CUresult;
typedef int CUdevice;
typedef void *CUcontext;
typedef void *CUmodule;
typedef void *CUfunction;
typedef void *CUstream;

#define PRISM_CU_SUCCESS 0

typedef CUresult (*fn_cuInit)(unsigned int flags);
typedef CUresult (*fn_cuDeviceGet)(CUdevice *dev, int ordinal);
typedef CUresult (*fn_cuCtxCreate_v2)(CUcontext *pctx, unsigned int flags, CUdevice dev);
typedef CUresult (*fn_cuCtxSetCurrent)(CUcontext ctx);
typedef CUresult (*fn_cuCtxDestroy_v2)(CUcontext ctx);
typedef CUresult (*fn_cuCtxSynchronize)(void);
typedef CUresult (*fn_cuModuleLoadData)(CUmodule *mod, const void *image);
typedef CUresult (*fn_cuModuleLoad)(CUmodule *mod, const char *fname);
typedef CUresult (*fn_cuModuleGetFunction)(CUfunction *hfunc, CUmodule hmod, const char *name);
typedef CUresult (*fn_cuModuleUnload)(CUmodule hmod);
typedef CUresult (*fn_cuMemAlloc_v2)(PrismCUdeviceptr *dptr, size_t bytesize);
typedef CUresult (*fn_cuMemFree_v2)(PrismCUdeviceptr dptr);
typedef CUresult (*fn_cuMemcpyHtoD_v2)(PrismCUdeviceptr dst, const void *src, size_t bytecount);
typedef CUresult (*fn_cuMemcpyDtoH_v2)(void *dst, PrismCUdeviceptr src, size_t bytecount);
typedef CUresult (*fn_cuLaunchKernel)(
    CUfunction f,
    unsigned int gridDimX, unsigned int gridDimY, unsigned int gridDimZ,
    unsigned int blockDimX, unsigned int blockDimY, unsigned int blockDimZ,
    unsigned int sharedMemBytes,
    CUstream hStream,
    void **kernelParams,
    void **extra
);
typedef CUresult (*fn_cuGetErrorString)(CUresult error, const char **pStr);

typedef struct PrismFuncCacheEntry {
    char *name;
    CUfunction fn;
} PrismFuncCacheEntry;

struct PrismCudaCtx {
    void *libcuda;
    CUdevice device;
    CUcontext cu_ctx;
    int last_err;
    const char *last_err_str;

    fn_cuInit cuInit;
    fn_cuDeviceGet cuDeviceGet;
    fn_cuCtxCreate_v2 cuCtxCreate_v2;
    fn_cuCtxSetCurrent cuCtxSetCurrent;
    fn_cuCtxDestroy_v2 cuCtxDestroy_v2;
    fn_cuCtxSynchronize cuCtxSynchronize;
    fn_cuModuleLoadData cuModuleLoadData;
    fn_cuModuleLoad cuModuleLoad;
    fn_cuModuleGetFunction cuModuleGetFunction;
    fn_cuModuleUnload cuModuleUnload;
    fn_cuMemAlloc_v2 cuMemAlloc_v2;
    fn_cuMemFree_v2 cuMemFree_v2;
    fn_cuMemcpyHtoD_v2 cuMemcpyHtoD_v2;
    fn_cuMemcpyDtoH_v2 cuMemcpyDtoH_v2;
    fn_cuLaunchKernel cuLaunchKernel;
    fn_cuGetErrorString cuGetErrorString;
};

struct PrismCudaModule {
    CUmodule mod;
    PrismFuncCacheEntry *cache;
    size_t cache_len;
    size_t cache_cap;
};

static int set_drv_err(PrismCudaCtx *ctx, CUresult r) {
    ctx->last_err = (int)r;
    if (ctx->cuGetErrorString) {
        const char *s = NULL;
        if (ctx->cuGetErrorString(r, &s) == PRISM_CU_SUCCESS && s) {
            ctx->last_err_str = s;
            return PRISM_CUDA_ERR_DRIVER_CALL;
        }
    }
    ctx->last_err_str = "CUDA driver call failed";
    return PRISM_CUDA_ERR_DRIVER_CALL;
}

static int ensure_ctx_current(PrismCudaCtx *ctx) {
    if (!ctx || !ctx->cu_ctx) return PRISM_CUDA_ERR_NOT_INIT;
    CUresult r = ctx->cuCtxSetCurrent(ctx->cu_ctx);
    return (r == PRISM_CU_SUCCESS) ? PRISM_CUDA_OK : set_drv_err(ctx, r);
}

static void *load_sym(void *lib, const char *name) {
    return dlsym(lib, name);
}

static int cache_lookup_or_load(PrismCudaCtx *ctx, PrismCudaModule *mod, const char *kernel_name, CUfunction *out_fn) {
    for (size_t i = 0; i < mod->cache_len; ++i) {
        if (strcmp(mod->cache[i].name, kernel_name) == 0) {
            *out_fn = mod->cache[i].fn;
            return PRISM_CUDA_OK;
        }
    }
    CUfunction fn = NULL;
    CUresult r = ctx->cuModuleGetFunction(&fn, mod->mod, kernel_name);
    if (r != PRISM_CU_SUCCESS) return set_drv_err(ctx, r);

    if (mod->cache_len == mod->cache_cap) {
        size_t new_cap = mod->cache_cap ? mod->cache_cap * 2 : 8;
        PrismFuncCacheEntry *nc = (PrismFuncCacheEntry *)realloc(mod->cache, new_cap * sizeof(PrismFuncCacheEntry));
        if (!nc) {
            *out_fn = fn;
            return PRISM_CUDA_OK;
        }
        mod->cache = nc;
        mod->cache_cap = new_cap;
    }
    size_t nlen = strlen(kernel_name);
    char *copy = (char *)malloc(nlen + 1);
    if (copy) {
        memcpy(copy, kernel_name, nlen + 1);
        mod->cache[mod->cache_len].name = copy;
        mod->cache[mod->cache_len].fn = fn;
        mod->cache_len++;
    }
    *out_fn = fn;
    return PRISM_CUDA_OK;
}

int prism_cuda_is_available(void) {
    void *lib = dlopen("libcuda.so.1", RTLD_LAZY | RTLD_LOCAL);
    if (!lib) {
        return 0;
    }
    dlclose(lib);
    return 1;
}

int prism_cuda_init(PrismCudaCtx **out_ctx, int device_ordinal) {
    if (!out_ctx) {
        return PRISM_CUDA_ERR_NULL_ARG;
    }
    *out_ctx = NULL;

    void *lib = dlopen("libcuda.so.1", RTLD_LAZY | RTLD_LOCAL);
    if (!lib) {
        return PRISM_CUDA_ERR_NO_DRIVER;
    }

    PrismCudaCtx *ctx = (PrismCudaCtx *)calloc(1, sizeof(PrismCudaCtx));
    if (!ctx) {
        dlclose(lib);
        return PRISM_CUDA_ERR_IO;
    }
    ctx->libcuda = lib;

    ctx->cuInit = (fn_cuInit)load_sym(lib, "cuInit");
    ctx->cuDeviceGet = (fn_cuDeviceGet)load_sym(lib, "cuDeviceGet");
    ctx->cuCtxCreate_v2 = (fn_cuCtxCreate_v2)load_sym(lib, "cuCtxCreate_v2");
    ctx->cuCtxSetCurrent = (fn_cuCtxSetCurrent)load_sym(lib, "cuCtxSetCurrent");
    ctx->cuCtxDestroy_v2 = (fn_cuCtxDestroy_v2)load_sym(lib, "cuCtxDestroy_v2");
    ctx->cuCtxSynchronize = (fn_cuCtxSynchronize)load_sym(lib, "cuCtxSynchronize");
    ctx->cuModuleLoadData = (fn_cuModuleLoadData)load_sym(lib, "cuModuleLoadData");
    ctx->cuModuleLoad = (fn_cuModuleLoad)load_sym(lib, "cuModuleLoad");
    ctx->cuModuleGetFunction = (fn_cuModuleGetFunction)load_sym(lib, "cuModuleGetFunction");
    ctx->cuModuleUnload = (fn_cuModuleUnload)load_sym(lib, "cuModuleUnload");
    ctx->cuMemAlloc_v2 = (fn_cuMemAlloc_v2)load_sym(lib, "cuMemAlloc_v2");
    ctx->cuMemFree_v2 = (fn_cuMemFree_v2)load_sym(lib, "cuMemFree_v2");
    ctx->cuMemcpyHtoD_v2 = (fn_cuMemcpyHtoD_v2)load_sym(lib, "cuMemcpyHtoD_v2");
    ctx->cuMemcpyDtoH_v2 = (fn_cuMemcpyDtoH_v2)load_sym(lib, "cuMemcpyDtoH_v2");
    ctx->cuLaunchKernel = (fn_cuLaunchKernel)load_sym(lib, "cuLaunchKernel");
    ctx->cuGetErrorString = (fn_cuGetErrorString)load_sym(lib, "cuGetErrorString");

    if (!ctx->cuInit || !ctx->cuDeviceGet || !ctx->cuCtxCreate_v2 ||
        !ctx->cuCtxSetCurrent || !ctx->cuCtxDestroy_v2 || !ctx->cuCtxSynchronize ||
        !ctx->cuModuleLoadData || !ctx->cuModuleLoad || !ctx->cuModuleGetFunction ||
        !ctx->cuModuleUnload || !ctx->cuMemAlloc_v2 || !ctx->cuMemFree_v2 ||
        !ctx->cuMemcpyHtoD_v2 || !ctx->cuMemcpyDtoH_v2 || !ctx->cuLaunchKernel) {
        dlclose(lib);
        free(ctx);
        return PRISM_CUDA_ERR_MISSING_SYM;
    }

    CUresult r = ctx->cuInit(0);
    if (r != PRISM_CU_SUCCESS) {
        set_drv_err(ctx, r);
        dlclose(lib);
        free(ctx);
        return PRISM_CUDA_ERR_DRIVER_CALL;
    }
    r = ctx->cuDeviceGet(&ctx->device, device_ordinal);
    if (r != PRISM_CU_SUCCESS) {
        set_drv_err(ctx, r);
        dlclose(lib);
        free(ctx);
        return PRISM_CUDA_ERR_DRIVER_CALL;
    }
    r = ctx->cuCtxCreate_v2(&ctx->cu_ctx, 0, ctx->device);
    if (r != PRISM_CU_SUCCESS) {
        set_drv_err(ctx, r);
        dlclose(lib);
        free(ctx);
        return PRISM_CUDA_ERR_DRIVER_CALL;
    }

    ctx->last_err = 0;
    ctx->last_err_str = "ok";
    *out_ctx = ctx;
    return PRISM_CUDA_OK;
}

void prism_cuda_destroy(PrismCudaCtx *ctx) {
    if (!ctx) return;
    if (ctx->cu_ctx && ctx->cuCtxDestroy_v2) {
        ctx->cuCtxDestroy_v2(ctx->cu_ctx);
    }
    if (ctx->libcuda) {
        dlclose(ctx->libcuda);
    }
    free(ctx);
}

int prism_cuda_last_driver_err(const PrismCudaCtx *ctx) {
    return ctx ? ctx->last_err : PRISM_CUDA_ERR_NOT_INIT;
}

const char *prism_cuda_last_err_str(const PrismCudaCtx *ctx) {
    return (ctx && ctx->last_err_str) ? ctx->last_err_str : "uninitialized";
}

int prism_cuda_load_ptx_memory(PrismCudaCtx *ctx, const char *ptx_text, PrismCudaModule **out_mod) {
    if (!ctx || !ptx_text || !out_mod) return PRISM_CUDA_ERR_NULL_ARG;
    *out_mod = NULL;
    int rc = ensure_ctx_current(ctx);
    if (rc != PRISM_CUDA_OK) return rc;
    CUmodule mod = NULL;
    CUresult r = ctx->cuModuleLoadData(&mod, (const void *)ptx_text);
    if (r != PRISM_CU_SUCCESS) return set_drv_err(ctx, r);
    PrismCudaModule *m = (PrismCudaModule *)calloc(1, sizeof(PrismCudaModule));
    if (!m) {
        ctx->cuModuleUnload(mod);
        return PRISM_CUDA_ERR_IO;
    }
    m->mod = mod;
    *out_mod = m;
    return PRISM_CUDA_OK;
}

int prism_cuda_load_module_file(PrismCudaCtx *ctx, const char *path, PrismCudaModule **out_mod) {
    if (!ctx || !path || !out_mod) return PRISM_CUDA_ERR_NULL_ARG;
    *out_mod = NULL;
    int rc = ensure_ctx_current(ctx);
    if (rc != PRISM_CUDA_OK) return rc;
    CUmodule mod = NULL;
    CUresult r = ctx->cuModuleLoad(&mod, path);
    if (r != PRISM_CU_SUCCESS) return set_drv_err(ctx, r);
    PrismCudaModule *m = (PrismCudaModule *)calloc(1, sizeof(PrismCudaModule));
    if (!m) {
        ctx->cuModuleUnload(mod);
        return PRISM_CUDA_ERR_IO;
    }
    m->mod = mod;
    *out_mod = m;
    return PRISM_CUDA_OK;
}

void prism_cuda_unload_module(PrismCudaCtx *ctx, PrismCudaModule *mod) {
    if (!ctx || !mod) return;
    for (size_t i = 0; i < mod->cache_len; ++i) {
        free(mod->cache[i].name);
    }
    free(mod->cache);
    if (mod->mod && ctx->cuModuleUnload) {
        if (ctx->cu_ctx && ctx->cuCtxSetCurrent) {
            ctx->cuCtxSetCurrent(ctx->cu_ctx);
        }
        ctx->cuModuleUnload(mod->mod);
    }
    free(mod);
}

int prism_cuda_malloc(PrismCudaCtx *ctx, PrismCUdeviceptr *out_dptr, size_t bytes) {
    if (!ctx || !out_dptr || bytes == 0) return PRISM_CUDA_ERR_NULL_ARG;
    *out_dptr = 0;
    int rc = ensure_ctx_current(ctx);
    if (rc != PRISM_CUDA_OK) return rc;
    CUresult r = ctx->cuMemAlloc_v2(out_dptr, bytes);
    return (r == PRISM_CU_SUCCESS) ? PRISM_CUDA_OK : set_drv_err(ctx, r);
}

int prism_cuda_free(PrismCudaCtx *ctx, PrismCUdeviceptr dptr) {
    if (!ctx) return PRISM_CUDA_ERR_NULL_ARG;
    if (dptr == 0) return PRISM_CUDA_OK;
    int rc = ensure_ctx_current(ctx);
    if (rc != PRISM_CUDA_OK) return rc;
    CUresult r = ctx->cuMemFree_v2(dptr);
    return (r == PRISM_CU_SUCCESS) ? PRISM_CUDA_OK : set_drv_err(ctx, r);
}

int prism_cuda_memcpy_htod(PrismCudaCtx *ctx, PrismCUdeviceptr dst, const void *src, size_t bytes) {
    if (!ctx || !src || dst == 0 || bytes == 0) return PRISM_CUDA_ERR_NULL_ARG;
    int rc = ensure_ctx_current(ctx);
    if (rc != PRISM_CUDA_OK) return rc;
    CUresult r = ctx->cuMemcpyHtoD_v2(dst, src, bytes);
    return (r == PRISM_CU_SUCCESS) ? PRISM_CUDA_OK : set_drv_err(ctx, r);
}

int prism_cuda_memcpy_dtoh(PrismCudaCtx *ctx, void *dst, PrismCUdeviceptr src, size_t bytes) {
    if (!ctx || !dst || src == 0 || bytes == 0) return PRISM_CUDA_ERR_NULL_ARG;
    int rc = ensure_ctx_current(ctx);
    if (rc != PRISM_CUDA_OK) return rc;
    CUresult r = ctx->cuMemcpyDtoH_v2(dst, src, bytes);
    return (r == PRISM_CU_SUCCESS) ? PRISM_CUDA_OK : set_drv_err(ctx, r);
}

int prism_cuda_launch_named(
    PrismCudaCtx *ctx,
    PrismCudaModule *mod,
    const char *kernel_name,
    unsigned int grid_x, unsigned int grid_y, unsigned int grid_z,
    unsigned int block_x, unsigned int block_y, unsigned int block_z,
    unsigned int shared_mem_bytes,
    void **kernel_params
) {
    if (!ctx || !mod || !kernel_name) return PRISM_CUDA_ERR_NULL_ARG;
    if (grid_x == 0 || grid_y == 0 || grid_z == 0 ||
        block_x == 0 || block_y == 0 || block_z == 0) {
        return PRISM_CUDA_ERR_NULL_ARG;
    }
    int rc = ensure_ctx_current(ctx);
    if (rc != PRISM_CUDA_OK) return rc;
    CUfunction fn = NULL;
    rc = cache_lookup_or_load(ctx, mod, kernel_name, &fn);
    if (rc != PRISM_CUDA_OK) return rc;
    CUresult r = ctx->cuLaunchKernel(
        fn,
        grid_x, grid_y, grid_z,
        block_x, block_y, block_z,
        shared_mem_bytes,
        NULL,
        kernel_params,
        NULL
    );
    return (r == PRISM_CU_SUCCESS) ? PRISM_CUDA_OK : set_drv_err(ctx, r);
}

int prism_cuda_synchronize(PrismCudaCtx *ctx) {
    if (!ctx) return PRISM_CUDA_ERR_NULL_ARG;
    int rc = ensure_ctx_current(ctx);
    if (rc != PRISM_CUDA_OK) return rc;
    CUresult r = ctx->cuCtxSynchronize();
    return (r == PRISM_CU_SUCCESS) ? PRISM_CUDA_OK : set_drv_err(ctx, r);
}
