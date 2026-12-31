cmake_minimum_required(VERSION 3.20)
project(TwinSnakesRecomp LANGUAGES CXX)
if(WIN32)
  enable_language(RC)
  add_executable(TwinSnakes WIN32 src/launcher.cpp src/launcher.rc)
  set_property(SOURCE src/launcher.rc APPEND PROPERTY OBJECT_DEPENDS
    "${CMAKE_CURRENT_SOURCE_DIR}/src/launcher.manifest")
  target_compile_features(TwinSnakes PRIVATE cxx_std_17)
  target_compile_definitions(TwinSnakes PRIVATE UNICODE _UNICODE WIN32_LEAN_AND_MEAN NOMINMAX)
  target_link_libraries(TwinSnakes PRIVATE shell32)
  if(MSVC)
    target_link_options(TwinSnakes PRIVATE /MANIFEST:NO)
    set_property(TARGET TwinSnakes PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
  endif()
endif()

enable_testing()
set(native_test_targets
  test_camera_cut_history
  test_temporal_camera
  test_room_transition
  test_refresh_grid
  test_fifo_submission
  test_guest_speed_guard
  test_replay_packet)
if(WIN32)
  list(APPEND native_test_targets
    test_capture_page_group
    test_preview_controller
    test_preview_display_bus
    test_preview_producer_exit
    test_vertex_index_bounds)
endif()
if(MSVC AND (MSVC_CXX_ARCHITECTURE_ID STREQUAL "x64" OR MSVC_CXX_ARCHITECTURE_ID STREQUAL "X86"))
  list(APPEND native_test_targets test_texture_snapshot)
endif()
foreach(test_target IN LISTS native_test_targets)
  add_executable(${test_target} EXCLUDE_FROM_ALL tests/${test_target}.cpp)
  target_compile_features(${test_target} PRIVATE cxx_std_17)
  add_test(NAME ${test_target} COMMAND ${test_target})
  set_tests_properties(${test_target} PROPERTIES TIMEOUT 60)
endforeach()
target_compile_features(test_replay_packet PRIVATE cxx_std_20)
if(TARGET test_texture_snapshot)
  target_sources(test_texture_snapshot PRIVATE src/texture_snapshot_avx2.cpp)
  set_source_files_properties(src/texture_snapshot_avx2.cpp PROPERTIES COMPILE_OPTIONS "/arch:AVX2")
  target_link_options(test_texture_snapshot PRIVATE /WX)
  set_tests_properties(test_texture_snapshot PROPERTIES SKIP_RETURN_CODE 77)
endif()
add_custom_target(native_tests DEPENDS ${native_test_targets})
if(WIN32)
  foreach(test_target IN ITEMS test_preview_display_bus test_capture_page_group test_vertex_index_bounds)
    target_compile_definitions(${test_target} PRIVATE WIN32_LEAN_AND_MEAN NOMINMAX)
  endforeach()
endif()

option(TSOB_BUILD_PREVIEW_COMPOSITOR "Build the experimental Windows compositor" OFF)
if(TSOB_BUILD_PREVIEW_COMPOSITOR)
  if(NOT WIN32)
    message(FATAL_ERROR "The experimental compositor requires Windows.")
  endif()
  add_subdirectory(src/preview)
endif()
