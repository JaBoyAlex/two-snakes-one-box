// Exercise the same ImGui draw list as the presenter without opening a window.
#include "VideoCommon/TwinSnakesMenu.h"

#include <cassert>

#ifdef NDEBUG
#error This test requires assertions
#endif

static Pad::PromptBindings bindings;

const Pad::PromptBindings& TwinSnakes::GetMenuBindings()
{
  return bindings;
}

static void CheckLegend(MathUtil::Rectangle<int> rect, bool visible, ImU32 first = 0,
                        ImU32 second = 0)
{
  ImGui::NewFrame();
  auto* draw = ImGui::GetBackgroundDrawList();
  TwinSnakes::DrawTitleControls(rect);
  assert(draw->VtxBuffer.empty() == !visible);
  float left = rect.right;
  float right = rect.left;
  float first_x = rect.right;
  float second_x = rect.right;
  for (const auto& vertex : draw->VtxBuffer)
  {
    assert(vertex.pos.x >= rect.left && vertex.pos.x <= rect.right);
    assert(vertex.pos.y >= rect.top + 0.88f * rect.GetHeight() && vertex.pos.y <= rect.bottom);
    left = std::min(left, vertex.pos.x);
    right = std::max(right, vertex.pos.x);
    if (vertex.col == first)
      first_x = std::min(first_x, vertex.pos.x);
    if (vertex.col == second)
      second_x = std::min(second_x, vertex.pos.x);
  }
  if (visible)
    assert(std::abs(left + right - rect.left - rect.right) < rect.GetWidth() * 0.03f);
  if (first)
    assert(first_x < second_x && second_x < rect.right);
  ImGui::EndFrame();
}

int main()
{
  ImGui::CreateContext();
  auto& io = ImGui::GetIO();
  io.IniFilename = nullptr;
  io.DisplaySize = {5120, 1440};
  io.BackendFlags |= ImGuiBackendFlags_RendererHasTextures;

  const MathUtil::Rectangle<int> title{1600, 0, 3520, 1440};
  bindings.family = "keyboard";
  bindings.faces.fill(-1);
  CheckLegend(title, false);
  bindings.card_controls = {"Q", ""};
  CheckLegend(title, false);
  bindings.card_controls = {"Q", "Q"};
  CheckLegend(title, false);
  bindings.card_controls = {"Q", "R"};
  CheckLegend({}, false);
  CheckLegend(title, true);
  bindings.card_controls = {"BACKSPACE", "M4"};
  CheckLegend({40, 20, 680, 500}, true);

  bindings.family = "xbox";
  bindings.card_controls = {"A", "B"};
  bindings.faces = {0, 1, -1, -1};
  constexpr auto green = IM_COL32(120, 240, 120, 255);
  constexpr auto red = IM_COL32(255, 132, 132, 255);
  CheckLegend(title, true, green, red);
  bindings.card_controls = {"B", "A"};
  bindings.faces = {1, 0, -1, -1};
  CheckLegend(title, true, red, green);

  bindings.family = "playstation";
  bindings.card_controls = {"CROSS", "CIRCLE"};
  bindings.faces = {0, 1, -1, -1};
  CheckLegend({560, 0, 2000, 1080}, true, IM_COL32(140, 197, 255, 255),
              IM_COL32(255, 124, 138, 255));
  bindings.family = "nintendo";
  bindings.card_controls = {};
  bindings.faces = {0, 1, 2, 3};
  CheckLegend(title, true, red, green);
  bindings.faces = {1, 0, 2, 3};
  CheckLegend(title, true, green, red);
  bindings.faces = {2, 3, 0, 1};
  CheckLegend(title, true, IM_COL32(255, 224, 112, 255), IM_COL32(128, 202, 255, 255));
  for (int invalid : {-1, 0, 4})
  {
    bindings.faces = {0, invalid, 2, 3};
    CheckLegend(title, false);
  }
  ImGui::DestroyContext();
}
