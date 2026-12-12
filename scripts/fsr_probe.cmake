# Applied after the normal ModernGekko targets are defined.
function(tsb_configure_fsr_probe)
  if(NOT TARGET videovulkan OR NOT TARGET moderngekko-run)
    message(FATAL_ERROR "The FSR probe requires the Windows Vulkan runtime target")
  endif()

  set(vendor "${CMAKE_SOURCE_DIR}/vendor/dolphin")
  set(common "Source/Core/VideoCommon")
  set(vulkan "Source/Core/VideoBackends/Vulkan")
  set(probe_scripts "${CMAKE_CURRENT_FUNCTION_LIST_DIR}")

  function(tsb_replace_sources target directory)
    foreach(file IN LISTS ARGN)
      set(original "${vendor}/${directory}/${file}")
      set(replacement "${TSB_FSR_PROBE_ROOT}/${directory}/${file}")
      set_source_files_properties("${original}" TARGET_DIRECTORY "${target}"
        PROPERTIES HEADER_FILE_ONLY TRUE)
      set_source_files_properties("${replacement}" TARGET_DIRECTORY "${target}"
        PROPERTIES INCLUDE_DIRECTORIES
        "${TSB_FSR_PROBE_ROOT}/${common};${probe_scripts}/../src;${vendor}/${directory};${TSB_FSR_PROBE_SDK}/ffx-api/include;${vendor}/Externals/Vulkan-Headers/include;${vendor}/Externals/VulkanMemoryAllocator/include")
      target_sources("${target}" PRIVATE "${replacement}")
    endforeach()
  endfunction()

  tsb_replace_sources(videocommon "${common}"
    OpcodeDecoding.cpp Present.cpp TextureCacheBase.cpp VideoBackendBase.cpp VertexManagerBase.cpp)
  tsb_replace_sources(videovulkan "${vulkan}"
    VKGfx.cpp VKMain.cpp VKVertexManager.cpp VulkanContext.cpp)
  target_link_libraries(moderngekko-run PRIVATE
    "${TSB_FSR_PROBE_SDK}/PrebuiltSignedDLL/amd_fidelityfx_vk.lib")
  set_target_properties(moderngekko-run PROPERTIES OUTPUT_NAME "moderngekko-fsr-probe")
endfunction()

if(CMAKE_CURRENT_SOURCE_DIR STREQUAL CMAKE_SOURCE_DIR AND TSB_FSR_PROBE_ROOT)
  cmake_language(DEFER CALL tsb_configure_fsr_probe)
endif()
