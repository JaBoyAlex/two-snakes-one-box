# Applied after the normal ModernGekko targets are defined.
function(tsb_configure_fsr_probe)
  if(NOT TARGET videovulkan OR NOT TARGET moderngekko-run)
    message(FATAL_ERROR "The FSR probe requires the Windows Vulkan runtime target")
  endif()

  set(vendor "${CMAKE_SOURCE_DIR}/vendor/dolphin")
  set(common "Source/Core/VideoCommon")
  set(vulkan "Source/Core/VideoBackends/Vulkan")
  set(probe_scripts "${CMAKE_CURRENT_FUNCTION_LIST_DIR}")

  # Keep the PostProcessing class definition consistent across its consumers.
  foreach(target videocommon videod3d dolphin-emu)
    if(TARGET "${target}")
      target_include_directories("${target}" BEFORE PRIVATE "${TSB_FSR_PROBE_ROOT}/Source/Core")
    endif()
  endforeach()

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
    OpcodeDecoding.cpp PostProcessing.cpp Present.cpp TextureCacheBase.cpp VideoBackendBase.cpp
    VertexManagerBase.cpp VertexShaderManager.cpp)
  tsb_replace_sources(core "Source/Core/Core/Boot" BootManager.cpp)
  tsb_replace_sources(core "Source/Core/Core/HW/SI" SI_DeviceGCController.cpp)
  tsb_replace_sources(videovulkan "${vulkan}"
    CommandBufferManager.cpp VKGfx.cpp VKMain.cpp VKSwapChain.cpp VKVertexManager.cpp VulkanContext.cpp)
  set(vulkan_probes "${probe_scripts}/../src/dlss_probe_runtime.cpp"
                    "${probe_scripts}/../src/reflex_vulkan_trace.cpp")
  set_source_files_properties(${vulkan_probes} TARGET_DIRECTORY videovulkan PROPERTIES
    INCLUDE_DIRECTORIES "${TSB_FSR_PROBE_ROOT}/${common};${vendor}/Externals/Vulkan-Headers/include;${vendor}/Externals/VulkanMemoryAllocator/include")
  target_sources(videovulkan PRIVATE ${vulkan_probes})

  if(TSB_DLSS_PROBE_SDK)
    add_library(tsb-dlss-probe SHARED "${probe_scripts}/dlss_probe_provider.cpp")
    target_include_directories(tsb-dlss-probe PRIVATE
      "${probe_scripts}/../src" "${TSB_DLSS_PROBE_SDK}/include"
      "${vendor}/Externals/Vulkan-Headers/include")
    target_link_libraries(tsb-dlss-probe PRIVATE
      "${TSB_DLSS_PROBE_SDK}/lib/Windows_x86_64/x64/nvsdk_ngx_d.lib"
      user32 advapi32 crypt32 shell32 ole32 shlwapi version wintrust)
    add_dependencies(moderngekko-run tsb-dlss-probe)
  endif()

  target_link_libraries(moderngekko-run PRIVATE
    "${TSB_FSR_PROBE_SDK}/ffx-api/bin/amd_fidelityfx_vk.lib")
  set_target_properties(moderngekko-run PROPERTIES OUTPUT_NAME "moderngekko-fsr-probe")
endfunction()

if(CMAKE_CURRENT_SOURCE_DIR STREQUAL CMAKE_SOURCE_DIR AND TSB_FSR_PROBE_ROOT)
  cmake_language(DEFER CALL tsb_configure_fsr_probe)
endif()
