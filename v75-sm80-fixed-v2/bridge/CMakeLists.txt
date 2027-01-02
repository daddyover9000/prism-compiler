cmake_minimum_required(VERSION 3.16)
project(prism_v75_cuda_bridge C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)

option(PRISM_V75_ENABLE_BRIDGE "Enable optional Prism v75 PTX bridge (does not replace native SM80 CUDA)" ON)

if(PRISM_V75_ENABLE_BRIDGE)
    add_library(prism_cuda_driver SHARED
        ${CMAKE_CURRENT_SOURCE_DIR}/../runtime/prism_cuda_driver.c
    )
    target_include_directories(prism_cuda_driver PUBLIC
        ${CMAKE_CURRENT_SOURCE_DIR}/../runtime
    )
    target_link_libraries(prism_cuda_driver PRIVATE dl)

    add_library(prism_ggml_cuda_bridge SHARED
        ${CMAKE_CURRENT_SOURCE_DIR}/prism_ggml_cuda_bridge.c
    )
    target_include_directories(prism_ggml_cuda_bridge PUBLIC
        ${CMAKE_CURRENT_SOURCE_DIR}
        ${CMAKE_CURRENT_SOURCE_DIR}/../runtime
    )
    target_link_libraries(prism_ggml_cuda_bridge PUBLIC prism_cuda_driver)
endif()
