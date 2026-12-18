cmake_minimum_required(VERSION 3.22.1)
project(llama_bridge CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# prebuilt llama.cpp shared libraries shipped from _build_arm64
set(PREBUILT "${CMAKE_CURRENT_SOURCE_DIR}/../jniLibs/${ANDROID_ABI}")

add_library(llama_prebuilt SHARED IMPORTED)
set_target_properties(llama_prebuilt PROPERTIES IMPORTED_LOCATION "${PREBUILT}/libllama.so")

add_library(ggml_prebuilt SHARED IMPORTED)
set_target_properties(ggml_prebuilt PROPERTIES IMPORTED_LOCATION "${PREBUILT}/libggml.so")

add_library(ggml_base_prebuilt SHARED IMPORTED)
set_target_properties(ggml_base_prebuilt PROPERTIES IMPORTED_LOCATION "${PREBUILT}/libggml-base.so")

add_library(ggml_cpu_prebuilt SHARED IMPORTED)
set_target_properties(ggml_cpu_prebuilt PROPERTIES IMPORTED_LOCATION "${PREBUILT}/libggml-cpu.so")

add_library(llama_bridge SHARED llama_bridge.cpp)

target_include_directories(llama_bridge PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/include")

target_link_libraries(llama_bridge
        llama_prebuilt
        ggml_prebuilt
        ggml_base_prebuilt
        ggml_cpu_prebuilt
        log
        android)

# MMS voices (Uyghur) run on the onnxruntime copy that ships with sherpa-onnx,
# so the app gains no second runtime.
add_library(ort_prebuilt SHARED IMPORTED)
set_target_properties(ort_prebuilt PROPERTIES IMPORTED_LOCATION "${PREBUILT}/libonnxruntime.so")

add_library(mms_bridge SHARED mms_bridge.cpp)

target_include_directories(mms_bridge PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}")

target_link_libraries(mms_bridge
        ort_prebuilt
        log
        android)

# MeloTTS Japanese: same runtime, plain VITS graph, frontend written in Kotlin.
add_library(melo_bridge SHARED melo_bridge.cpp)

target_include_directories(melo_bridge PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}")

target_link_libraries(melo_bridge
        ort_prebuilt
        log
        android)
