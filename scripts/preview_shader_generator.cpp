#include <cstdlib>
#include <iostream>
#include <string_view>
#include <filesystem>
#include "Common/StringUtil.h"

#include "Common/Config/Config.h"
#include "Common/FileUtil.h"
#include "Common/WindowSystemInfo.h"
#include "Core/Config/GraphicsSettings.h"
#include "Core/Config/MainSettings.h"
#include "UICommon/UICommon.h"
#include "VideoCommon/VideoBackendBase.h"
#include "VideoCommon/VideoConfig.h"

static int GenerateD3DShaderCache(const char* directory)
{
  std::error_code error;
  if (!std::filesystem::create_directory(StringToPath(directory), error))
  {
    std::cerr << "Pass a new directory for the shader cache profile.\n";
    return 2;
  }

  UICommon::SetUserDirectory(directory);
  if (!File::CreateFullPath(File::GetUserPath(D_SHADERCACHE_IDX)))
    return 2;
  UICommon::Init();
  Config::SetBase(Config::MAIN_GFX_BACKEND, std::string("D3D"));
  Config::SetBase(Config::GFX_SHADER_COMPILATION_MODE,
                  ShaderCompilationMode::AsynchronousUberShaders);
  Config::SetBase(Config::GFX_WAIT_FOR_SHADERS_BEFORE_STARTING, true);
  Config::SetBase(Config::GFX_SHADER_CACHE, true);
  Config::SetBase(Config::GFX_EFB_SCALE, 1);
  g_Config.Refresh();
  UpdateActiveConfig();
  VideoBackendBase::ActivateBackend("D3D");
  const bool initialized = g_video_backend &&
                           g_video_backend->GetConfigName() == "D3D" &&
                           g_video_backend->Initialize(WindowSystemInfo{});
  if (initialized)
    g_video_backend->Shutdown();
  UICommon::Shutdown();
  if (!initialized)
    std::cerr << "Could not initialize Direct3D 11 for shader cache generation.\n";
  return initialized ? 0 : 1;
}
// Build only. Link with the replay worker backend in place of its normal
// entry point. This backend selects FL10 through the worker environment.
int main(int argc, char** argv)
{
  if (argc != 4 || std::string_view(argv[1]) != "--generate-d3d-shader-cache" ||
      std::string_view(argv[3]) != "10.0")
    return 2;
  if (_putenv_s("TSOB_TEST_POSE_D3D_FL10", "1") != 0)
    return 1;
  return GenerateD3DShaderCache(argv[2]);
}
