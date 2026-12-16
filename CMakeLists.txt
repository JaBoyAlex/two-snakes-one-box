cmake_minimum_required(VERSION 3.20)
project(TwinSnakesRecomp LANGUAGES CXX)
if(NOT WIN32)
  message(FATAL_ERROR "The packaged launcher currently targets Windows. Use the Python entry point on other platforms.")
endif()
enable_language(RC)
add_executable(TwinSnakes WIN32 src/launcher.cpp src/launcher.rc)
set_property(SOURCE src/launcher.rc APPEND PROPERTY OBJECT_DEPENDS
  "${CMAKE_CURRENT_SOURCE_DIR}/src/launcher.manifest")
target_compile_features(TwinSnakes PRIVATE cxx_std_17)
target_compile_definitions(TwinSnakes PRIVATE UNICODE _UNICODE WIN32_LEAN_AND_MEAN NOMINMAX)
target_link_libraries(TwinSnakes PRIVATE shell32)

enable_testing()
set(native_test_targets
  test_camera_cut_history
  test_capture_page_group
  test_temporal_camera
  test_room_transition
  test_refresh_grid
  test_guest_speed_guard
  test_preview_producer_exit
  test_vertex_index_bounds)
foreach(test_target IN LISTS native_test_targets)
  add_executable(${test_target} EXCLUDE_FROM_ALL tests/${test_target}.cpp)
  target_compile_features(${test_target} PRIVATE cxx_std_17)
  add_test(NAME ${test_target} COMMAND ${test_target})
  set_tests_properties(${test_target} PROPERTIES TIMEOUT 60)
endforeach()
add_custom_target(native_tests DEPENDS ${native_test_targets})
target_compile_definitions(test_capture_page_group PRIVATE WIN32_LEAN_AND_MEAN NOMINMAX)
target_compile_definitions(test_vertex_index_bounds PRIVATE WIN32_LEAN_AND_MEAN NOMINMAX)

if(MSVC)
  target_link_options(TwinSnakes PRIVATE /MANIFEST:NO)
  set_property(TARGET TwinSnakes PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
endif()
