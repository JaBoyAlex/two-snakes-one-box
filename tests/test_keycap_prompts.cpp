// Build against the patched Dolphin headers with C++20 and assertions enabled.
#include "VideoCommon/TwinSnakesButtonGlyphs.h"

#include <cassert>
#include <set>
#include <vector>

#ifdef NDEBUG
#error This test requires assertions
#endif

int main()
{
  using namespace TwinSnakes;
  assert(CompactKeyLabel("D PAD RIGHT") == "RIGHT");
  assert(CompactKeyLabel("LSHIFT") == "LSHFT");
  assert(CompactKeyLabel("OPTIONS") == "OPT");
  assert(CompactKeyLabel("TOUCHPAD").empty());

  for (const auto key : {"", "ABCDEF"})
  {
    const auto image = DrawKeycap(key);
    for (const auto pixel : image.pixels)
      assert(pixel.a == 0);
  }

  // A blank glyph or an unsupported character can make different bindings look identical.
  std::set<std::vector<bool>> patterns;
  for (const auto key : {"A", "B", "X", "Y", "Z", "J", "R", "E", "LMB", "RMB", "MMB", "M4", "M8",
                         "LEFT", "D PAD RIGHT", "LSHIFT", "LCTRL", "BACKSPACE", "CAPS LOCK",
                         "ENTER", "OPTIONS", "R1", "LB", "LT", "TAB", "SPACE", "F12"})
  {
    const auto label = CompactKeyLabel(key);
    assert(!label.empty());
    const auto image = DrawKeycap(label);
    assert(image.width == 96 && image.height == 96);
    std::vector<bool> ink;
    bool has_text = false;
    for (unsigned y = 0; y < 96; ++y)
    {
      for (unsigned x = 0; x < 96; ++x)
      {
        const auto pixel = image.pixels[y * 96 + x];
        const bool inside = x >= 2 && x < 94 && y >= 10 && y < 86;
        assert(pixel.a == (inside ? 255 : 0));
        ink.push_back(pixel.r == 255);
        if (ink.back())
        {
          assert(x >= 6 && x < 90 && y >= 14 && y < 82);
          has_text = true;
        }
      }
    }
    assert(has_text);
    assert(patterns.insert(ink).second);
  }
}
