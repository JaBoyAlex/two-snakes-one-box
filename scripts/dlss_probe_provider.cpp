// SPDX-License-Identifier: GPL-3.0-or-later
#include "dlss_probe_api.h"

#include <cstdio>
#include <memory>

#include "nvsdk_ngx_helpers_vk.h"

struct DlssProbeContext
{
  VkDevice device{};
  NVSDK_NGX_Parameter* parameters{};
  NVSDK_NGX_Handle* feature{};
  VkExtent2D source{}, target{};

  ~DlssProbeContext()
  {
    if (feature)
      NVSDK_NGX_VULKAN_ReleaseFeature(feature);
    if (parameters)
      NVSDK_NGX_VULKAN_DestroyParameters(parameters);
    NVSDK_NGX_VULKAN_Shutdown1(device);
  }
};

namespace
{
constexpr char project[] = "bdc1dd8c-b63e-4db2-acfa-07532fc98ba3";
constexpr char engine_version[] = "0.1";
constexpr VkImageSubresourceRange color_range{VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};

bool Check(NVSDK_NGX_Result result, const char* operation)
{
  if (NVSDK_NGX_SUCCEED(result))
    return true;
  std::fprintf(stderr, "[DLSS probe] %s failed with %#x\n", operation, static_cast<unsigned>(result));
  return false;
}

bool DeviceExtensions(VkInstance instance, VkPhysicalDevice adapter, const wchar_t* logs,
                      uint32_t* count, const VkExtensionProperties** extensions)
{
  NVSDK_NGX_FeatureDiscoveryInfo info{};
  info.SDKVersion = NVSDK_NGX_Version_API;
  info.FeatureID = NVSDK_NGX_Feature_SuperSampling;
  info.Identifier.IdentifierType = NVSDK_NGX_Application_Identifier_Type_Project_Id;
  info.Identifier.v.ProjectDesc = {project, NVSDK_NGX_ENGINE_TYPE_CUSTOM, engine_version};
  info.ApplicationDataPath = logs;
  NVSDK_NGX_FeatureRequirement support{};
  if (!Check(NVSDK_NGX_VULKAN_GetFeatureRequirements(instance, adapter, &info, &support),
             "query adapter support") || support.FeatureSupported != NVSDK_NGX_FeatureSupportResult_Supported)
    return false;

  VkExtensionProperties* available{};
  if (!Check(NVSDK_NGX_VULKAN_GetFeatureDeviceExtensionRequirements(
                 instance, adapter, &info, count, &available),
             "query device extensions"))
    return false;
  *extensions = available;
  return true;
}

DlssProbeContext* Create(VkInstance instance, VkPhysicalDevice adapter, VkDevice device,
                         PFN_vkGetInstanceProcAddr instance_proc, PFN_vkGetDeviceProcAddr device_proc,
                         const wchar_t* logs)
{
  if (!Check(NVSDK_NGX_VULKAN_Init_with_ProjectID(project, NVSDK_NGX_ENGINE_TYPE_CUSTOM, engine_version,
                                                logs, instance, adapter, device, instance_proc, device_proc),
             "initialize NGX"))
    return nullptr;
  auto context = std::make_unique<DlssProbeContext>();
  context->device = device;
  if (!Check(NVSDK_NGX_VULKAN_GetCapabilityParameters(&context->parameters), "get capability parameters"))
    return nullptr;
  int available{};
  if (!Check(context->parameters->Get(NVSDK_NGX_Parameter_SuperSampling_Available, &available),
             "query super resolution") || !available)
    return nullptr;
  return context.release();
}

bool CreateFeature(DlssProbeContext& context, const DlssProbeFrame& frame)
{
  const auto source = frame.color.size;
  const auto target = frame.output.size;
  const bool dlaa = source.width == target.width && source.height == target.height;
  NVSDK_NGX_DLSS_Create_Params options{};
  options.Feature.InWidth = source.width;
  options.Feature.InHeight = source.height;
  options.Feature.InTargetWidth = target.width;
  options.Feature.InTargetHeight = target.height;
  options.Feature.InPerfQualityValue = dlaa ? NVSDK_NGX_PerfQuality_Value_DLAA :
                                             NVSDK_NGX_PerfQuality_Value_MaxPerf;
  options.InFeatureCreateFlags = NVSDK_NGX_DLSS_Feature_Flags_MVLowRes;
  if (!dlaa)
  {
    // The default Performance preset emitted invalid image barriers on the tested Vulkan driver.
    context.parameters->Set(NVSDK_NGX_Parameter_DLSS_Hint_Render_Preset_Performance,
                            static_cast<unsigned>(NVSDK_NGX_DLSS_Hint_Render_Preset_K));
  }
  if (!Check(NGX_VULKAN_CREATE_DLSS_EXT1(context.device, frame.commands, 1, 1, &context.feature,
                                        context.parameters, &options),
             "create feature") || !context.feature)
    return false;
  context.source = source;
  context.target = target;
  std::fprintf(stderr, "[DLSS probe] provider=310.9.16 mode=%s render=%ux%u output=%ux%u\n",
               dlaa ? "DLAA" : "DLSS Performance K", source.width, source.height,
               target.width, target.height);
  return true;
}

NVSDK_NGX_Resource_VK Resource(const DlssProbeImage& image, bool write)
{
  return NVSDK_NGX_Create_ImageView_Resource_VK(image.view, image.image, color_range, image.format,
                                               image.size.width, image.size.height, write);
}

bool Evaluate(DlssProbeContext* context, const DlssProbeFrame* frame)
{
  const bool first_frame = !context->feature;
  if (first_frame && !CreateFeature(*context, *frame))
    return false;
  if (context->source.width != frame->color.size.width || context->source.height != frame->color.size.height ||
      context->target.width != frame->output.size.width || context->target.height != frame->output.size.height)
    return false;

  auto color = Resource(frame->color, false);
  auto depth = Resource(frame->depth, false);
  auto motion = Resource(frame->motion, false);
  auto output = Resource(frame->output, true);
  NVSDK_NGX_VK_DLSS_Eval_Params options{};
  options.Feature.pInColor = &color;
  options.Feature.pInOutput = &output;
  options.pInDepth = &depth;
  options.pInMotionVectors = &motion;
  options.InJitterOffsetX = frame->jitter_x;
  options.InJitterOffsetY = frame->jitter_y;
  options.InRenderSubrectDimensions = {context->source.width, context->source.height};
  options.InReset = first_frame || frame->reset;
  options.InMVScaleX = options.InMVScaleY = 1.0f;
  options.InPreExposure = options.InExposureScale = 1.0f;
  options.InFrameTimeDeltaInMsec = frame->elapsed_ms;
  return Check(NGX_VULKAN_EVALUATE_DLSS_EXT(frame->commands, context->feature, context->parameters,
                                            &options),
               "evaluate");
}

void Destroy(DlssProbeContext* context)
{
  delete context;
}
}  // namespace

extern "C" __declspec(dllexport) const DlssProbeApi* TsbGetDlssProbeApiV1()
{
  static constexpr DlssProbeApi api{DeviceExtensions, Create, Evaluate, Destroy};
  return &api;
}
