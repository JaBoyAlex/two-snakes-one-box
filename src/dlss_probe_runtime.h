// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <array>
#include <string>
#include <vector>

#include "dlss_probe_api.h"

class AbstractTexture;

namespace DlssProbe
{
bool Requested();
unsigned OutputScale();
void SelectDevice(VkInstance instance, VkPhysicalDevice adapter,
                  const std::vector<VkExtensionProperties>& available,
                  std::vector<std::string>& enabled);
bool DeviceReady();
void Evaluate(VkCommandBuffer command, AbstractTexture& color, AbstractTexture& depth,
              AbstractTexture& motion, AbstractTexture& output, std::array<float, 2> jitter,
              float elapsed_ms, bool reset);
void Shutdown();
}
