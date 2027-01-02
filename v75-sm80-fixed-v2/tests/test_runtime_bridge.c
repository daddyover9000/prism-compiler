#include <assert.h>
#include <stdio.h>
#include "../runtime/prism_cuda_driver.h"
#include "../bridge/prism_ggml_cuda_bridge.h"

int main(int argc, char **argv) {
    const char *ptx_path = (argc > 1) ? argv[1] : "tests/out/shared_mem.ptx";

    int avail = prism_cuda_is_available();
    printf("[runtime] prism_cuda_is_available() = %d\n", avail);

    PrismCudaCtx *ctx = NULL;
    assert(prism_cuda_init(NULL, 0) == PRISM_CUDA_ERR_NULL_ARG);
    int rc = prism_cuda_init(&ctx, 0);
    if (!avail) {
        assert(rc == PRISM_CUDA_ERR_NO_DRIVER);
        assert(ctx == NULL);
        printf("[runtime] no libcuda.so.1 on host -> clean PRISM_CUDA_ERR_NO_DRIVER PASS\n");
    } else {
        printf("[runtime] driver present, prism_cuda_init rc=%d\n", rc);
        if (ctx) prism_cuda_destroy(ctx);
    }

    PrismGgmlBridge b;
    assert(prism_ggml_bridge_open_ptx_file(NULL, ptx_path, 0) == PRISM_CUDA_ERR_NULL_ARG);
    assert(prism_ggml_can_replace_native_sm80(NULL) == 0);

    rc = prism_ggml_bridge_open_ptx_file(&b, ptx_path, 0);
    if (!avail) {
        assert(rc == PRISM_CUDA_ERR_NO_DRIVER);
        assert(prism_ggml_can_replace_native_sm80(&b) == 0);
        printf("[bridge] open_ptx_file clean PRISM_CUDA_ERR_NO_DRIVER & parity guard == 0 PASS\n");
    }
    prism_ggml_bridge_close(&b);

    assert(prism_ggml_launch_1d(&b, "k", 0, 0, 0, 16, 256) == PRISM_CUDA_ERR_NULL_ARG);
    assert(prism_ggml_launch_mma_tile(&b, "k", 0, 0, 0, 1, 1, 0) == PRISM_CUDA_ERR_NULL_ARG);
    printf("[bridge] null/uninitialized launch guards PASS\n");
    return 0;
}
