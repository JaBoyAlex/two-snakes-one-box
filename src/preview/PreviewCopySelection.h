#pragma once

#include "pose_copy_boundary.h"

// The recorder matches each displayed image to copies made on the same GPU thread.
namespace Chosen
{
inline thread_local twin_snakes::PresentedPoseCopies copies;
inline thread_local twin_snakes::PoseCopyBoundary::Target target{};
inline thread_local std::uint64_t tick{};
}  // namespace Chosen
