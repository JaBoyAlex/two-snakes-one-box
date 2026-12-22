# Local preview only. Neither dependency is downloaded by a normal launcher build.
if(NOT MSVC OR NOT CMAKE_SIZEOF_VOID_P EQUAL 8 OR NOT MSVC_CXX_ARCHITECTURE_ID STREQUAL "x64")
  message(FATAL_ERROR "The preview compositor requires x64 MSVC")
endif()
set(TSOB_NVAPI_DIR "" CACHE PATH "NVIDIA/nvapi at 51e5aae4bc40c3ccd3fb7d4dfd94256e7bfc496e")
set(TSOB_XXHASH_DIR "" CACHE PATH "Pinned runtime Externals/xxhash/xxHash directory")

function(check_preview_text path expected)
  file(READ "${path}" contents)
  string(REPLACE "\r\n" "\n" contents "${contents}")
  string(SHA256 actual "${contents}")
  if(NOT actual STREQUAL expected)
    message(FATAL_ERROR "Unexpected preview dependency: ${path}")
  endif()
endfunction()

check_preview_text("${TSOB_NVAPI_DIR}/nvapi.h"
  "9f301d0b362a017143d833ccb64d55b2d9cbd6a5c9705c11032c1d74335a6858")
check_preview_text("${TSOB_NVAPI_DIR}/nvapi_lite_common.h"
  "06ad8425f599025043fd8acb9ac35ab41b4f25dd314edd5ededed14f93884dde")
check_preview_text("${TSOB_NVAPI_DIR}/nvapi_lite_d3dext.h"
  "2322db28a2f7384ff6df6fd1110b48e99660fa29956a2cbcd28a9d7157017e1a")
check_preview_text("${TSOB_NVAPI_DIR}/nvapi_lite_salend.h"
  "92017f8e26f585601f4eaac475fa9e542eaa2f99a80e376dde52f2f73ab18e67")
check_preview_text("${TSOB_NVAPI_DIR}/nvapi_lite_salstart.h"
  "9db770e52947b33d68b0c1f17bc21edd9d736b824ccecee2c5c527d48a89be93")
check_preview_text("${TSOB_NVAPI_DIR}/nvapi_lite_sli.h"
  "2a9c75faecb32bc7a5237a4b83cc28a6a488c75493e44bf28688abf3fec01a34")
check_preview_text("${TSOB_NVAPI_DIR}/nvapi_lite_stereo.h"
  "bd6fe69136cff36c73a9967a7cef37186791d9b7c3eb3ae7ac61b4efa628325b")
check_preview_text("${TSOB_NVAPI_DIR}/nvapi_lite_surround.h"
  "197ad1e4762b2243904b0a13418747436ae70e4824099bf56be4804c4c29956f")
check_preview_text("${TSOB_NVAPI_DIR}/License.txt"
  "84726b60c17fe0f71f92a6c074c3d4087370886eba5d21ccc4ec55db37d6c8ba")
check_preview_text("${TSOB_XXHASH_DIR}/xxhash.h"
  "17973c0dc49d9854ca26caa191f0e12f7a424b68858d9a78de3860d959d85e4b")
check_preview_text("${TSOB_XXHASH_DIR}/LICENSE"
  "6ffedbc0f7878612d2b23589f1ff2ab15633e1df7963a5d9fc750ec5500c7e7a")

set(nvapi_lib "${TSOB_NVAPI_DIR}/amd64/nvapi64.lib")
file(SHA256 "${nvapi_lib}" actual)
if(NOT actual STREQUAL "2c595daa4acbaf2ba7b6d762464184cbbe181473f64e840ff85ae492dadc590b")
  message(FATAL_ERROR "Unexpected NVAPI x64 library")
endif()

add_executable(tsob-compositor compositor.cpp)
target_compile_features(tsob-compositor PRIVATE cxx_std_20)
target_compile_definitions(tsob-compositor PRIVATE NOMINMAX)
target_include_directories(tsob-compositor PRIVATE .. "${TSOB_NVAPI_DIR}" "${TSOB_XXHASH_DIR}")
target_link_libraries(tsob-compositor PRIVATE "${nvapi_lib}" d3d11 dxgi user32 d3dcompiler avrt dwmapi winmm)
set_property(TARGET tsob-compositor PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
add_custom_command(TARGET tsob-compositor POST_BUILD
  COMMAND "${CMAKE_COMMAND}" -E make_directory "$<TARGET_FILE_DIR:tsob-compositor>/licenses"
  COMMAND "${CMAKE_COMMAND}" -E copy_if_different "${TSOB_NVAPI_DIR}/License.txt"
          "$<TARGET_FILE_DIR:tsob-compositor>/licenses/NVAPI.txt"
  COMMAND "${CMAKE_COMMAND}" -E copy_if_different "${TSOB_XXHASH_DIR}/LICENSE"
          "$<TARGET_FILE_DIR:tsob-compositor>/licenses/xxHash.txt"
  VERBATIM)
