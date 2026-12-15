#include "../src/capture_page_group.h"

#include <array>
#include <cstdio>
#include <cstdlib>

namespace
{
constexpr unsigned page = 4096;
constexpr unsigned size = 4 * page;
struct View
{
  std::uintptr_t start;
  unsigned offset;
  unsigned size;
};

void Check(bool ok, const char* message)
{
  if (!ok)
  {
    std::fprintf(stderr, "Failed: %s\n", message);
    std::abort();
  }
}

DWORD Protection(const void* address)
{
  MEMORY_BASIC_INFORMATION info{};
  Check(VirtualQuery(address, &info, sizeof(info)) == sizeof(info), "query");
  return info.Protect;
}
}

int main()
{
  HANDLE mapping = CreateFileMappingW(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE, 0, size, nullptr);
  Check(mapping != nullptr, "anonymous mapping");
  const auto map = [&] {
    return static_cast<std::uint8_t*>(MapViewOfFile(mapping, FILE_MAP_WRITE, 0, 0, size));
  };
  auto* source = map();
  auto* other = map();
  Check(source && other, "map two aliases");
  std::array<std::uint8_t, size> shadow{};
  const View a{reinterpret_cast<std::uintptr_t>(source), 0, size};
  const View b{reinterpret_cast<std::uintptr_t>(other), 0, size};
  const std::array views{a, b};
  auto protect = [&](const auto& ranges, unsigned first, unsigned count) {
    return twin_snakes::ProtectCaptureGroup(ranges, source, shadow.data(), size, first, count);
  };
  Check(!protect(views, 1, 1) && !protect(views, 3, 2) && !protect(views, ~0u, 2),
        "invalid ranges");
  Check(!protect(std::array{b}, 1, 2), "missing source mapping");
  Check(!protect(std::array{a, View{b.start, 0, 2 * page}}, 1, 2), "partial alias");
  Check(!protect(std::array{a, View{b.start + 1, 0, size}}, 1, 2), "misaligned alias");
  other[3 * page - 1] = 1;
  Check(!protect(views, 1, 2), "changed final byte");
  for (auto* base : {source, other})
    for (unsigned i = 0; i < 4; ++i)
      Check(Protection(base + i * page) == PAGE_READWRITE, "rollback both aliases");
  source[3 * page - 1] = 0;
  DWORD prior{};
  Check(VirtualProtect(other + 2 * page, page, PAGE_READONLY, &prior), "split mapping");
  Check(!protect(views, 1, 2), "different protection within alias");
  Check(Protection(source + page) == PAGE_READWRITE &&
        Protection(other + 2 * page) == PAGE_READONLY, "preflight leaves protection intact");
  Check(VirtualProtect(other + 2 * page, page, PAGE_READWRITE, &prior), "restore split");
  Check(protect(views, 1, 2), "protect adjacent clean pages");
  for (auto* base : {source, other})
  {
    for (unsigned i = 0; i < 4; ++i)
      Check(Protection(base + i * page) == (i == 1 || i == 2 ? PAGE_READONLY : PAGE_READWRITE),
            "protect only requested pages");
    Check(VirtualProtect(base + page, 2 * page, PAGE_READWRITE, &prior), "release");
    UnmapViewOfFile(base);
  }
  CloseHandle(mapping);
}
