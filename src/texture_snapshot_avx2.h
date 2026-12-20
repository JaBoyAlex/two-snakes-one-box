#pragma once

#include <cstddef>
#include <cstdint>

// The caller must check OS and CPU AVX2 support before entering this unit.
bool EqualTextureAvx2(const std::uint8_t* captured, const std::uint8_t* live, std::size_t size);
