#pragma once
#include "pose_segment_start.h"
#include "preview_trace.h"
#include "pose_copy_boundary.h"
#include "texture_snapshot_avx2.h"
#include <functional>
#include "PreviewCopySelection.h"
#include "preview_pose_plan_ready.h"
#include <utility>
#include "guest_speed_guard.h"

#define TSOB_TRIAL_FRAME_COUNT 6400
#include "TrialCaptureLimits.h"
static_assert(TrialCaptureLimits::FrameCount == 6400);
#include "TrialSplitCapture.h"
#include <atomic>
#include "ProducerSpans.h"

#include "Core/CoreTiming.h"
#include "Core/FifoPlayer/FifoRecorder.h"
#include "Core/System.h"
#include "Common/Thread.h"
#include "VideoCommon/OpcodeDecoding.h"
#include "VideoCommon/Present.h"

#include <array>
#include <bit>
#include <charconv>
#include <intrin.h>
#include <condition_variable>
#include <cstdlib>
#include <deque>
#include <mutex>
#include <optional>
#include <limits>
#include <string_view>
#include <thread>

#include "TrialBoundaryCompare.h"
#include "TextureSnapshotDispatch.h"
#include <Windows.h>
#include "TrialFifoStream.h"
#include "CaptureCommandWriter.h"
#include "TrialSnapshotDifferences.h"
#include "TrialDisplayBus.h"
#include "TrialFrameHistory.h"
#include "TrialFrameTiming.h"
#include "pose_capture_transition.h"
#include "TrialCameraPublisher.h"
#include "TrialPoseStream.h"
#include <unordered_map>
#include "TrialRefreshBudgetPublished.h"
#include "windows_monitor_refresh.h"
static ClearedTexturePair cleared_pair;
#include "CapturePageTracking.h"

constexpr u32 BoundaryRamSize = 24 * 1024 * 1024;
bool TrialUsesPresentedXfb();
bool TwinSnakesOriginalHasIndexedPose();

namespace
{
// VideoCommon_DoState and XFB publication both run on the video command thread.
bool s_mark_restored_video = false;
bool s_retire_restored_capture = false;
bool s_retire_stage_capture = false;
bool s_retire_slow_capture = false;
thread_local bool late_capture_started{};
thread_local twin_snakes::CaptureShadowWarmup s_shadow_warmup;
std::filesystem::path s_next_pose_stream;
bool s_queue_restart_pending = false;

enum class TextureRangeMode
{
  Off,
  Audit,
  Use
};

TextureRangeMode TextureRangePlans()
{
  static const auto mode = []
  {
    const char* option = std::getenv("TSOB_TEST_TEXTURE_RANGE_PLANS");
    if (option && std::strcmp(option, "audit") == 0)
      return TextureRangeMode::Audit;
    if (option && std::strcmp(option, "use") == 0)
      return TextureRangeMode::Use;
    return TextureRangeMode::Off;
  }();
  return mode;
}

struct TextureRangeStats
{
  u64 classified{};
  u64 unchanged{};
  u64 checked_bytes{};
  u64 mismatches{};

  void Report()
  {
    if (!classified)
      return;
    std::fprintf(stderr,
                 "[gx texture range plans] classified=%llu equal=%llu bytes=%llu mismatches=%llu\n",
                 classified, unchanged, checked_bytes, mismatches);
    *this = {};
  }
  ~TextureRangeStats() { Report(); }
};

thread_local TextureRangeStats s_texture_range_stats;

// Sample callbacks in isolated pursuit replay windows or around a recorder restart.
// Timings are elapsed TSC ticks, including interruptions to the video thread.
struct CaptureCallbackSamples
{
  enum class Kind : unsigned
  {
    Command,
    Primitive,
    Indexed,
    IndexedSnapshot,
    Vertex,
    Texture,
    XF,
    Other,
    PayloadCopy,
    FrameHandoff,
    Count
  };
  static constexpr const char* names[]{
      "command",        "primitive", "indexed",      "indexed-snapshot", "vertex-memory",
      "texture-memory", "xf-memory", "other-memory", "payload-copy",     "frame-handoff"};
  struct Sample
  {
    u64 calls{};
    u64 sampled{};
    u64 cycles{};
    u64 peak{};
    u64 slow{};
    u64 large_cycles{};
    u64 total_bytes{};
  };
  std::array<Sample, static_cast<unsigned>(Kind::Count)> buckets{};
  unsigned window{};
  unsigned restart_frames{};

  void SetWindow(u64 tick, bool restart = false)
  {
    static const bool enabled = std::getenv("TSOB_TEST_CAPTURE_CALLBACK_SAMPLES") != nullptr;
    static const bool profile_restart = std::getenv("TSOB_QA_RECORDER_RESTART_SAMPLES") != nullptr;
    if (!enabled && !profile_restart)
      return;
    if (profile_restart && restart)
      restart_frames = 3;
    constexpr u64 start = 150'085'888'524ull;
    constexpr u64 second = 486'000'000ull;
    unsigned next = 0;
    if (restart_frames)
    {
      next = 6u - restart_frames;
      --restart_frames;
    }
    else if (enabled && tick >= start + 3 * second && tick < start + 7 * second)
      next = 1;
    else if (enabled && tick >= start + 10 * second && tick < start + 14 * second)
      next = 2;
    if (window == next)
      return;
    if (window)
    {
      for (unsigned i = 0; i < buckets.size(); ++i)
      {
        const auto& b = buckets[i];
        std::fprintf(stderr,
                     "[recorder callback sample] window=%u path=%s calls=%llu samples=%llu"
                     " cycles=%llu peak=%llu slow=%llu slow_cycles=%llu bytes=%llu\n",
                     window, names[i], b.calls, b.sampled, b.cycles, b.peak, b.slow, b.large_cycles,
                     b.total_bytes);
      }
    }
    buckets = {};
    window = next;
  }
};

thread_local CaptureCallbackSamples s_callbacks;

struct SampleCaptureCallback
{
  using Kind = CaptureCallbackSamples::Kind;
  using Sample = CaptureCallbackSamples::Sample;

  explicit SampleCaptureCallback(Kind kind, u32 bytes = 0)
  {
    if (s_callbacks.window)
      Begin(kind, bytes);
  }

  SampleCaptureCallback(MemoryUpdate::Type type, u32 bytes)
  {
    if (s_callbacks.window)
    {
      const Kind kind = type == MemoryUpdate::Type::VertexStream ? Kind::Vertex
                        : type == MemoryUpdate::Type::TextureMap ? Kind::Texture
                        : type == MemoryUpdate::Type::XFData     ? Kind::XF
                                                                 : Kind::Other;
      Begin(kind, bytes);
    }
  }

  ~SampleCaptureCallback()
  {
    if (!m_sample)
      return;
    _mm_lfence();
    const u64 elapsed = __rdtsc() - m_begin;
    m_sample->cycles += elapsed;
    m_sample->peak = std::max(m_sample->peak, elapsed);
    if (elapsed > 100'000)
    {
      ++m_sample->slow;
      m_sample->large_cycles += elapsed;
    }
  }

private:
  void Begin(Kind kind, u32 bytes)
  {
    auto& bucket = s_callbacks.buckets[static_cast<unsigned>(kind)];
    bucket.total_bytes += bytes;
    const u32 ticket = static_cast<u32>(++bucket.calls);
    // Measure every restart callback. Steady gameplay keeps its lower sampling overhead.
    if (s_callbacks.window < 3 && kind != Kind::FrameHandoff &&
        ((ticket * 0x9e3779b1u) >> 8 & 0xffu) != 0)
      return;
    m_sample = &bucket;
    ++bucket.sampled;
    _mm_lfence();
    m_begin = __rdtsc();
  }

  Sample* m_sample{};
  u64 m_begin{};
};
bool CanReuseVertexPageGenerations(u32 offset, u32 size, const u8* shadow)
{
  using namespace TrialVertexWriteTracking;
  const auto reference = [&] { return CanSkip(offset, size, shadow); };
  const auto mode = PageProofOption();
  constexpr u32 window = ProofPageCount * PageSize;
  if (mode == PageProofMode::Off || size < 128 || size > window || offset > window - size)
    return reference();

  const u64 epoch = g_range_epoch.load(std::memory_order_acquire);
  if (g_classified_epoch.load(std::memory_order_acquire) != epoch)
    return reference();

  struct Proof
  {
    std::array<u64, ProofPageCount> checked{};
    const u8* shadow{};
    u64 hits{};
    u64 retained_hits{};
  };
  thread_local Proof proof;
  if (proof.shadow != shadow)
  {
    proof.checked.fill(0);
    proof.shadow = shadow;
  }

  const u64 floor = g_proof_floor.load(std::memory_order_relaxed);
  const u32 first = offset / PageSize;
  const u32 last = (offset + size - 1) / PageSize;
  bool reusable = true;
  for (u32 page = first; page <= last; ++page)
  {
    const u64 checked = proof.checked[page];
    if (checked < floor || checked < g_page_epoch[page].load(std::memory_order_relaxed))
    {
      reusable = false;
      break;
    }
  }

  if (reusable && epoch == g_range_epoch.load(std::memory_order_acquire))
  {
    if (mode == PageProofMode::Audit)
    {
      const bool verified = reference();
      if (epoch != g_range_epoch.load(std::memory_order_acquire))
        return verified;
      if (!verified)
      {
        std::fprintf(stderr, "[gx page generations] stale proof offset=%u size=%u\n", offset, size);
        std::abort();
      }
      proof.retained_hits += proof.checked[first] != epoch;
      if ((++proof.hits & ((1u << 20) - 1)) == 0)
        std::fprintf(stderr, "[gx page generations] hits=%llu retained=%llu\n", proof.hits,
                     proof.retained_hits);
    }
    return true;
  }

  const bool verified = reference();
  if (verified && epoch == g_range_epoch.load(std::memory_order_acquire))
  {
    for (u32 page = first; page <= last; ++page)
      proof.checked[page] = epoch;
  }
  return verified;
}

void ReleaseFinishedCaptures();
} // namespace

void NotifyTrialVideoRestore()
{
  if (!TrialSplitCapture::Enabled() || !TrialSplitCapture::last_original_tick)
    return;

  TrialCameraHistory().Invalidate();
  s_mark_restored_video = true;
  if (TrialSplitCapture::capture_started)
  {
    // Stop copying commands before the state loader changes GPU registers or memory.
    s_retire_restored_capture = true;
    OpcodeDecoder::g_record_fifo_data = false;
    TrialSplitCapture::capture_started = false;
  }
}

static std::optional<u64> s_repeated_original_field;

void ObserveTrialRepeatedXfb(u64 tick)
{
  s_repeated_original_field = tick;
}

namespace
{
void AcquireRestartStorage();
}

void PublishTrialOriginal(u32 sequence, const u8* ram)
{
  s_callbacks.SetWindow(TrialSplitCapture::last_original_tick);
  const auto repeated = std::exchange(s_repeated_original_field, std::nullopt);
  if (TrialLongDisplayBus::Active())
  {
    static const bool capture_camera = std::getenv("TSOB_HOLD_CAMERA_CUT") != nullptr;
    static const bool extra_reserve = std::getenv("TSOB_EXTRA_REFRESH_RESERVE") != nullptr;
    static const auto refresh_millihertz = []
    {
      const char* text = std::getenv("TSOB_TEST_POSE_BUDGET_CLOCK");
      return text ? std::strtoull(text, nullptr, 10) : 0ull;
    }();
    bool slow_guest = false;
    bool severe_entry = false;
    bool camera_ok = false;
    bool double_field = false;
    {
      static u64 previous_tick{};
      const auto& image = TrialLongDisplayBus::last_xfb;
      const auto tick = image.pixels ? image.guest_ticks : 0;
      const auto cut = capture_camera && !s_mark_restored_video && previous_tick && tick
                           ? TrialCameraHistory().FirstBetween(previous_tick, tick)
                           : std::nullopt;
      if (refresh_millihertz && !extra_reserve)
      {
        const auto& xfb = TrialLongDisplayBus::last_xfb;
        TrialRefreshBudget::Plan plan{};
        static const bool single_pose = std::getenv("TSB_TEST_FIFO_SINGLE_POSE") != nullptr;
        static const bool protect_speed = std::getenv("TSOB_TEST_PROTECT_GUEST_SPEED") != nullptr;
        static const bool prefer_doubled =
            std::getenv("TSOB_TEST_PREFER_DOUBLE_CADENCE") != nullptr;
        static TrialRefreshBudget budget(std::getenv("TSB_TEST_DISPLAY_BUS"),
                                         {refresh_millihertz, 40'000, single_pose, prefer_doubled,
                                          protect_speed, false,
                                          std::getenv("TSOB_QA_TRIM_STEADY") != nullptr});
        static unsigned prior_segment = 0, arm = 0;
        const unsigned segment = TrialSplitCapture::capture_segment;
        if (segment != prior_segment || s_mark_restored_video)
        {
          prior_segment = segment;
          arm = sequence;
        }
        const unsigned restart = twin_snakes::RestartAdvanceSlots(
            segment, sequence - arm, TrialSplitCapture::capture_started && cut == 0, true);
        const auto excluded = twin_snakes::FixedDisplayExclusions(
            refresh_millihertz, TrialLongDisplayBus::OutputMapping().FixedDisplayRate(),
            s_mark_restored_video ? 0 : previous_tick, tick, single_pose);
        const bool published =
            xfb.pixels &&
            budget.Publish(sequence, xfb.source_us, xfb.guest_ticks, s_mark_restored_video, plan,
                           repeated, cut.value_or(0) != 0, restart, excluded);
        if (published && plan.HoldsRepeatedOriginal())
          std::fprintf(stderr, "[repeated original] original=%u repeat_tick=%llu next_tick=%llu\n",
                       sequence, static_cast<unsigned long long>(*repeated),
                       static_cast<unsigned long long>(xfb.guest_ticks));
        if (published && plan.HoldsLateInterval())
          std::fprintf(stderr, "[late interval plan] original=%u tick=%llu\n", sequence,
                       static_cast<unsigned long long>(xfb.guest_ticks));
        if (published && protect_speed)
        {
          static bool was_holding = false;
          slow_guest = plan.UnderPressure();
          // Never charge a fresh recording for pressure before it was armed.
          severe_entry = sequence - arm >= 8 && budget.EnteredSevereHold();
          const bool holding = slow_guest;
          if (holding != was_holding)
            std::fprintf(stderr, "[guest speed guard] original=%u hold=%u\n", sequence,
                         holding ? 1 : 0);
          was_holding = holding;
        }
        if (published && TrialCaptureLimits::TraceFrames())
          std::fprintf(stderr, "[refresh plan] original=%u slot=%llu exclude=%u\n", sequence,
                       static_cast<unsigned long long>(plan.slot),
                       static_cast<unsigned>(plan.flags));
      }
      static const bool record_source_ticks = capture_camera ||
                                              std::getenv("TSOB_RECORD_ORIGINAL_TICKS") ||
                                              std::getenv("TSOB_SKIP_HELD_POSE_READBACK");
      if (record_source_ticks)
      {
        static TrialFrameTiming originals(std::getenv("TSB_TEST_DISPLAY_BUS"));
        camera_ok =
            twin_snakes::StableCutsceneField(previous_tick, tick, cut, repeated.has_value());
        double_field = twin_snakes::DoubleFieldInterval(previous_tick, tick, cut, repeated);
        if (TrialCaptureLimits::TraceFrames() && sequence >= 462 && sequence <= 1485)
          std::fprintf(stderr, "[entry] i=%u gap=%llu repeat=%llu camera=%llu ok=%d\n", sequence,
                       (unsigned long long)(tick - previous_tick),
                       (unsigned long long)repeated.value_or(0),
                       (unsigned long long)cut.value_or(~0ull), camera_ok);
        if (!originals.Publish(sequence, tick, cut))
          std::fprintf(stderr, "[camera audit] cannot publish original timing for frame %u\n",
                       sequence);
        previous_tick = tick;
      }
    }
    static const bool record_rooms = std::getenv("TSOB_HOLD_ROOM_CHANGE") != nullptr;
    if (record_rooms)
    {
      static TrialLongFrameRooms rooms(std::getenv("TSB_TEST_DISPLAY_BUS"));
      constexpr size_t room_address = 0x005a1928;
      u64 room{};
      static_assert(room_address + sizeof(room) <= BoundaryRamSize);
      if (ram)
        std::memcpy(&room, ram + room_address, sizeof(room));
      const auto* stage = reinterpret_cast<const char*>(&room);
      const auto name = stage[7] == '\0' ? std::string_view(stage, 7) : std::string_view{};
      const auto matches_room = [name](std::string_view expected) { return name == expected; };
      using CapturePhase = twin_snakes::PoseCaptureTransition::Phase;
      using Event = twin_snakes::PoseCaptureTransition::Event;
      static thread_local twin_snakes::PoseCaptureTransition transition;
      static thread_local twin_snakes::CutsceneCapturePressure cut_pressure;
      static thread_local u64 cut_started_at{};
      static thread_local twin_snakes::CutsceneCaptureWindow cut_window;
      static thread_local bool rearmed_cutscene{};
      static const bool arm_first_ready = std::getenv("TSOB_TEST_CAPTURE_FIRST_READY") != nullptr;
      static const bool defer_late = std::getenv("TSOB_TEST_DEFER_CAPTURE_TO_READY") != nullptr;
      bool eligible_route_room = false;
      bool eligible_cutscene = false;
      static const bool full_cutscene = std::getenv("TSOB_TEST_PURSUIT_CUTSCENE_FULL") != nullptr;
      static const bool play_session = std::getenv("TSOB_MANUAL_PLAY") != nullptr;
      static const bool start_in_cutscene =
          std::getenv("TSOB_QA_START_CAPTURE_IN_CUTSCENE") != nullptr;
      if (TrialSplitCapture::RoomTriggered())
      {
        const auto& route = TrialSplitCapture::TransitionRoute();
        const bool supported_scene = matches_room(route.cutscene) || matches_room("demo27b") ||
                                     (full_cutscene && matches_room("demo06b"));
        static const bool capture_cutscene = std::getenv("TSOB_TEST_PURSUIT_CUTSCENE") != nullptr;
        if (s_mark_restored_video)
        {
          transition.Restore();
          cut_started_at = 0;
          cut_window = {};
          rearmed_cutscene = false;
        }
        const auto previous_phase = transition.CurrentPhase();
        const bool restoring_stage = transition.AwaitingRestoredStage();
        const auto event = transition.ObserveStage(name, sequence, supported_scene);
        if ((start_in_cutscene || TrialCaptureLimits::TraceFrames()) && event != Event::None)
          std::fprintf(stderr, "[preview stage] original=%u tick=%llu name=%.7s\n", sequence,
                       static_cast<unsigned long long>(TrialSplitCapture::last_original_tick),
                       stage);
        if (s_mark_restored_video || event != Event::None)
        {
          cut_pressure.BeginScene();
          s_texture_range_stats.Report();
        }
        const bool departure = event == Event::EnteredCutscene || event == Event::ChangedRoom;
        const bool disc_swap = transition.LeavingForDiscSwap(std::string_view(stage, sizeof(room)));
        if (TrialSplitCapture::capture_started &&
            (disc_swap || (previous_phase == CapturePhase::GameplayAfterTransition && departure)))
        {
          s_retire_stage_capture = true;
          // A scene may install new GPU state before the next original is published.
          OpcodeDecoder::g_record_fifo_data = false;
          TrialSplitCapture::capture_started = false;
        }
        // A restored checkpoint can begin inside a supported scene. Require
        // fresh camera and geometry observations before its first recording.
        const bool initial_scene =
            full_cutscene && supported_scene &&
            (previous_phase == CapturePhase::Waiting || restoring_stage) &&
            cut_window.CanStartDirect(name, play_session, start_in_cutscene, late_capture_started,
                                      restoring_stage);
        // An intervening scene can return directly to the victory sequence.
        const bool returning_scene = full_cutscene && previous_phase == CapturePhase::Cutscene &&
                                     !cut_window.Active() && matches_room("demo06b");
        const bool from_gameplay = previous_phase != CapturePhase::Waiting &&
                                   previous_phase != CapturePhase::Cutscene;
        if ((initial_scene || returning_scene || from_gameplay) && event == Event::EnteredCutscene)
        {
          cut_started_at = TrialSplitCapture::last_original_tick;
          cut_window.Enter(capture_cutscene && supported_scene, full_cutscene, initial_scene);
          if (TrialSplitCapture::capture_started &&
              (!cut_window.Active() || matches_room("demo27b")))
            Core::System::GetInstance().GetFifoRecorder().StopRecording();
          std::fprintf(stderr, "[capture room] cut sequence=%u tick=%llu room=%.7s\n", sequence,
                       static_cast<unsigned long long>(TrialSplitCapture::last_original_tick),
                       stage);
        }
        else if (event == Event::ReturnedToGameplay || event == Event::ChangedRoom)
        {
          const bool direct = previous_phase == CapturePhase::InitialGameplay;
          if (direct && TrialSplitCapture::capture_started)
            Core::System::GetInstance().GetFifoRecorder().StopRecording();
          std::fprintf(stderr, "[capture room] return sequence=%u tick=%llu room=%.7s\n", sequence,
                       static_cast<unsigned long long>(TrialSplitCapture::last_original_tick),
                       stage);
        }
        if (cut_window.Active() && cut_started_at)
        {
          constexpr u64 trial_duration = 4 * 486'000'000ull;
          static const u64 delay =
              !full_cutscene && std::getenv("TSOB_TEST_PURSUIT_CUTSCENE_LATE") ? trial_duration : 0;
          const u64 tick = TrialSplitCapture::last_original_tick;
          const bool capturing_cutscene =
              transition.CurrentPhase() == CapturePhase::Cutscene &&
              (initial_scene || returning_scene || event != Event::EnteredCutscene ||
               previous_phase != CapturePhase::Cutscene) &&
              supported_scene && tick >= cut_started_at &&
              (full_cutscene || tick - cut_started_at < delay + trial_duration);
          eligible_cutscene = capturing_cutscene && tick - cut_started_at >= delay;
          if (eligible_cutscene && cut_window.BeginOutput())
          {
            std::fprintf(stderr, "[cutscene pose trial start] sequence=%u tick=%llu\n", sequence,
                         static_cast<unsigned long long>(tick));
          }
          if (!capturing_cutscene)
          {
            cut_window.Close();
            if (TrialSplitCapture::capture_started)
            {
              if (rearmed_cutscene)
              {
                s_retire_stage_capture = true;
                OpcodeDecoder::g_record_fifo_data = false;
                TrialSplitCapture::capture_started = false;
              }
              else
              {
                Core::System::GetInstance().GetFifoRecorder().StopRecording();
              }
            }
            rearmed_cutscene = false;
            std::fprintf(stderr, "[cutscene pose trial end] sequence=%u tick=%llu\n", sequence,
                         static_cast<unsigned long long>(tick));
          }
        }
        eligible_route_room = transition.IsGameplay(name);
      }
      static const bool pause_when_slow = std::getenv("TSOB_TEST_PAUSE_POSES_WHEN_SLOW") != nullptr;
      static const bool pause_cutscene_under_pressure =
          std::getenv("TSOB_TEST_PAUSE_CUTSCENE_CAPTURE_WHEN_SLOW") != nullptr;
      const bool pause_cutscene = eligible_cutscene && pause_cutscene_under_pressure;
      static const bool gameplay_retry_delay =
          std::getenv("TSOB_TEST_GAMEPLAY_PRESSURE_BACKOFF") != nullptr;
      const bool delay_gameplay_retry =
          gameplay_retry_delay && eligible_route_room &&
          (cut_started_at || transition.HasGameplayCaptureHistory(name, sequence));
      const u64 pressure_tick = TrialSplitCapture::last_original_tick;
      static const bool pause_only_after_cut =
          std::getenv("TSOB_TEST_PAUSE_GAMEPLAY_AFTER_CUT") != nullptr;
      const bool pause_gameplay =
          pause_when_slow && (!pause_only_after_cut || (eligible_route_room && cut_started_at));
      using PressureDecision = twin_snakes::RecordingPressureProbe::Decision;
      static const bool probe_enabled = std::getenv("TSOB_QA_GAMEPLAY_PRESSURE_PROBE") != nullptr;
      static thread_local twin_snakes::RecordingPressureProbe pressure_probe;
      const auto& source_frame = TrialLongDisplayBus::last_xfb;
      const bool can_probe = pause_gameplay && delay_gameplay_retry && !s_mark_restored_video &&
                             TrialSplitCapture::capture_started &&
                             TrialSplitCapture::capture_segment >= 1 && source_frame.source_us;

      static thread_local twin_snakes::RecordingStartupGuard startup;
      const bool startup_slow = startup.Observe(probe_enabled && can_probe && eligible_route_room,
                                                source_frame.source_us, pressure_tick);
      if (startup_slow)
        std::fprintf(stderr, "[capture slow start] original=%u%c", sequence, 10);
      const auto pressure = probe_enabled
                                ? pressure_probe.Observe(can_probe && slow_guest,
                                                         source_frame.source_us, pressure_tick,
                                                         severe_entry && eligible_route_room)
                                : PressureDecision::Inactive;
      if (pressure == PressureDecision::KeepRecording || pressure == PressureDecision::Retire)
        std::fprintf(stderr, "[capture pressure probe] original=%u result=%s\n", sequence,
                     pressure == PressureDecision::KeepRecording ? "keep" : "retire");
      const bool probing =
          pressure == PressureDecision::KeepRecording || pressure == PressureDecision::Measuring;
      const bool recording_cut = pause_cutscene && !s_mark_restored_video &&
                                 TrialSplitCapture::capture_started &&
                                 TrialSplitCapture::capture_segment >= 1 && source_frame.pixels;
      const bool slow_cut = cut_pressure.Observe(recording_cut, source_frame.source_us, pressure_tick,
                                                 start_in_cutscene || cut_window.Direct());
      if (slow_cut)
        std::fprintf(stderr, "[cut capture pressure] original=%u\n", sequence);
      static const auto control_start = []() -> std::optional<u64> {
        if (const char* value = std::getenv("TSOB_QA_NO_CAPTURE_FROM_TICK"))
        {
          const std::string_view digits(value);
          const auto end = digits.data() + digits.size();
          u64 tick = 0;
          const auto result = std::from_chars(digits.data(), end, tick);
          if (result.ec == std::errc{} && result.ptr == end)
            return tick;
          std::fprintf(stderr, "[control window] invalid guest tick; ignoring override\n");
        }
        if (std::getenv("TSOB_CONTROL_NO_CAPTURE"))
          return 143000000000ull;
        return std::nullopt;
      }();
      const bool baseline = control_start && pressure_tick >= *control_start;
      static thread_local bool reported_control = false;
      if (baseline && !reported_control)
      {
        std::fprintf(stderr, "[control window] original=%u tick=%llu recording=%u%c", sequence,
                     pressure_tick, unsigned(TrialSplitCapture::capture_started), 10);
        reported_control = true;
      }
      const bool pause_capture = startup_slow || baseline || slow_cut ||
                                 (slow_guest && (pause_gameplay || pause_cutscene));
      if (pause_capture &&
          (startup_slow || baseline ||
           (!probing && ((eligible_route_room && pause_gameplay) || pause_cutscene))) &&
          !s_mark_restored_video && TrialSplitCapture::capture_started &&
          TrialSplitCapture::capture_segment >= 1)
      {
        if (pause_cutscene)
        {
          cut_pressure.HoldRestart();
          const bool cold_stream = slow_cut && TrialSplitCapture::capture_segment == 1;
          transition.HoldCutsceneAfterPressure(pressure_tick, cold_stream ? source_frame.source_us : 0);
        }
        else if (delay_gameplay_retry)
        {
          transition.HoldGameplayAfterPressure(pressure_tick, source_frame.source_us, startup_slow);
          std::fprintf(stderr, "[gameplay retry] original=%u delay_ms=%u%c", sequence,
                       transition.CanResumeGameplayAt(pressure_tick + 777600000ull)    ? 1600u
                       : transition.CanResumeGameplayAt(pressure_tick + 1555200000ull) ? 3200u
                                                                                       : 6400u,
                       10);
        }
        s_retire_slow_capture = true;
        OpcodeDecoder::g_record_fifo_data = false;
        TrialSplitCapture::capture_started = false;
      }
      static const bool guard_combat = std::getenv("TSOB_HOLD_OCELOT_COMBAT") != nullptr;
      static const char* const combat_room = std::getenv("TSOB_COMBAT_ROOM");
      static const std::string_view target_room = combat_room ? combat_room : "area06b";
      static const bool trace_combat = std::getenv("TSOB_TRACE_COMBAT_ROOM") != nullptr;
      bool allow_pose = !guard_combat;
      u32 health_actor{};
      u32 ready_player{};
      if (guard_combat && ram &&
          (TrialSplitCapture::RoomTriggered() ? eligible_route_room : matches_room(target_room)))
      {
        constexpr u32 camera_scale = 0x0059915c + 0x7c;
        constexpr u32 current_player = 0x0055780c;
        constexpr u32 player_health = 0x5b2;
        const auto read_u32 = [ram](u32 address) -> u32
        {
          return (u32(ram[address]) << 24) | (u32(ram[address + 1]) << 16) |
                 (u32(ram[address + 2]) << 8) | ram[address + 3];
        };
        const u32 player = read_u32(current_player);
        static const bool state_trace =
            twin_snakes::PreviewStateTrace(std::getenv("TSOB_QUIET_PLAY_TRACE") != nullptr,
                                           std::getenv("TSOB_QA_STATE_CHECKSUMS") != nullptr);
        if (state_trace && player >= 0x80004000 && player < 0x817fe000)
        {
          const auto hash = [&](u32 addr, u32 size)
          {
            u64 h = 14695981039346656037ull;
            for (u32 j = 0; j < size; ++j)
              h = (h ^ ram[addr + j]) * 1099511628211ull;
            return h;
          };
          const u32 base = player - 0x80000000;
          std::fprintf(stderr, "[state408] %u %08x %04x %016llx %016llx%c", sequence, player,
                       read_u32(base + player_health) >> 16, hash(base, 0x5b4),
                       hash(camera_scale - 0x7c, 0x80), 10);
        }
        if (trace_combat)
          std::fprintf(stderr, "[combat camera] frame=%u scale=%08x player=%08x\n", sequence,
                       read_u32(camera_scale), player);
        if (player >= 0x80004000 && player < 0x817fe000 && read_u32(camera_scale) == 0x3f800000)
        {
          health_actor = player;
          const u32 health = (player - 0x80000000) + player_health;
          allow_pose = twin_snakes::PositivePlayerHealth(ram[health], ram[health + 1]);
          if (allow_pose)
            ready_player = player;
        }
      }

      const bool tracking_health = eligible_route_room && !s_mark_restored_video &&
                                   TrialSplitCapture::capture_started &&
                                   TrialSplitCapture::capture_segment >= 1;
      if (transition.RetireInactiveGameplay(tracking_health ? health_actor : 0, allow_pose,
                                            pressure_tick))
      {
        std::fprintf(stderr, "[inactive gameplay] retiring at original=%u%c", sequence, 10);
        s_retire_stage_capture = true;
        OpcodeDecoder::g_record_fifo_data = false;
        TrialSplitCapture::capture_started = false;
      }
      // The room ID can change before the playable actor exists.
      const bool after_room_return = transition.AfterTransition(name, sequence);
      static const bool guard_world_pose =
          std::getenv("TSOB_TEST_GUARD_HELIPORT_WORLD_POSE") != nullptr;
      static const bool all_room_readiness = std::getenv("TSOB_TEST_ALL_ROOM_READINESS") != nullptr;
      const bool require_world_pose =
          all_room_readiness || (guard_world_pose && TrialSplitCapture::DockToHeliport());
      // A late worker can miss the short gameplay opening before the pursuit.
      // Start from this scene's own camera and indexed geometry once eligible.
      const bool first_cutscene = !late_capture_started && full_cutscene &&
                                  (start_in_cutscene || cut_window.Direct() ||
                                   (play_session && matches_room("demo27b")));
      const bool stable_double = cut_window.ObserveDoubleField(
          play_session && name == "demo02a" && eligible_cutscene && double_field &&
          !slow_guest && !s_mark_restored_video && !TrialSplitCapture::capture_started);
      const bool can_rearm_cutscene = transition.CanSampleCutscene(
          eligible_cutscene, camera_ok || stable_double, first_cutscene, !s_next_pose_stream.empty());
      const bool monitor_scene = eligible_cutscene && play_session && name == "demo02a" &&
                                 cut_window.Direct() && TrialSplitCapture::capture_started;
      const bool indexed_pose =
          ((require_world_pose && after_room_return) || can_rearm_cutscene || monitor_scene) &&
          TwinSnakesOriginalHasIndexedPose();
      const bool idle_scene = cut_window.RetireIdleStream(monitor_scene, indexed_pose);
      const auto readiness =
          transition.ObserveReadiness(name, sequence, ready_player, require_world_pose,
                                      indexed_pose, arm_first_ready, can_rearm_cutscene,
                                      tracking_health && all_room_readiness);
      if (readiness.retire_idle || idle_scene)
      {
        std::fprintf(stderr, "[idle %s] retiring at original=%u%c",
                     idle_scene ? "cutscene" : "gameplay", sequence, 10);
        s_retire_stage_capture = true;
        OpcodeDecoder::g_record_fifo_data = false;
        TrialSplitCapture::capture_started = false;
      }
      if (TrialCaptureLimits::TraceFrames() && sequence >= 462 && sequence <= 1485)
        std::fprintf(stderr, "[geometry] i=%u indexed=%d ready=%d slow=%d\n", sequence,
                     indexed_pose, readiness.cutscene, slow_guest);
      const bool restart_in_cutscene =
          readiness.cutscene && !slow_guest && !cut_pressure.WaitingForRecovery() &&
          cut_pressure.RestartReady();
      static thread_local twin_snakes::GuestSpeedGuard queue_recovery_speed{true};
      if (!s_queue_restart_pending || s_mark_restored_video)
        queue_recovery_speed = twin_snakes::GuestSpeedGuard{true};
      const auto& source = TrialLongDisplayBus::last_xfb;
      const bool queue_recovery_held =
          s_queue_restart_pending &&
          (!source.pixels || queue_recovery_speed.Observe(source.source_us, source.guest_ticks,
                                                          s_mark_restored_video));
      const bool playable = readiness.actor;
      const bool world_ready = readiness.geometry;
      if (playable && world_ready)
      {

        if (all_room_readiness)
        {
          static thread_local std::array<char, 7> last_ready{};
          if (name != std::string_view(last_ready.data(), last_ready.size()))
          {
            name.copy(last_ready.data(), last_ready.size());
            std::fprintf(stderr, "[capture room ready] frame=%u room=%.7s\n", sequence, stage);
          }
        }
      }
      const bool recovered =
          transition.ObserveGameplayRecovery(pressure_tick, source_frame.source_us);
      if (recovered && !transition.CanResumeGameplayAt(pressure_tick) &&
          !s_next_pose_stream.empty() && sequence % 4 == 0)
        std::fprintf(stderr, "[steady retry] seq=%u tick=%llu%c", sequence, pressure_tick, 10);
      const bool restart_in_gameplay =
          playable && world_ready && (!delay_gameplay_retry || recovered);
      static thread_local u64 prev_tick_for_restart = 0;
      const bool defer = twin_snakes::DeferCutsceneRestart(eligible_cutscene, prev_tick_for_restart,
                                                           pressure_tick);
      const bool cut_poll = transition.PollCutsceneRestart(
          sequence,
          restart_in_cutscene && !s_next_pose_stream.empty() && !s_mark_restored_video &&
              !pause_capture && !queue_recovery_held,
          prev_tick_for_restart, pressure_tick, source_frame.source_us);
      prev_tick_for_restart = pressure_tick;
      if (defer && restart_in_cutscene && !s_next_pose_stream.empty() && sequence % 4 == 0)
        std::fprintf(stderr, "[defer trial] seq=%u tick=%llu\n", sequence,
                     (unsigned long long)pressure_tick);
      if (!defer && (restart_in_gameplay || restart_in_cutscene) && !s_mark_restored_video &&
          !s_retire_restored_capture && !s_retire_stage_capture && !s_retire_slow_capture &&
          !pause_capture && !queue_recovery_held && !s_next_pose_stream.empty() &&
          (restart_in_cutscene ? cut_poll : transition.PollGameplayRestart(sequence)))
      {
        const auto ready = s_next_pose_stream / "capture-ready";
        std::error_code error;
        if (std::filesystem::exists(ready, error))
        {
          auto& recorder = Core::System::GetInstance().GetFifoRecorder();
          if (!recorder.IsRecording())
          {
            ReleaseFinishedCaptures();
            s_next_pose_stream.clear();
            s_queue_restart_pending = false;
            // Both restart paths publish a fresh initial frame. Only the
            // opt-in pool can supply buffers from a completed publication.
            AcquireRestartStorage();
            s_callbacks.SetWindow(pressure_tick, true);
            recorder.StartRecording(60, {});
            rearmed_cutscene = restart_in_cutscene;
            if (restart_in_cutscene && recorder.IsRecording())
              transition.CutsceneCaptureStarted(pressure_tick);
            if (!restart_in_cutscene && std::getenv("TSOB_MEASURE_REPEATED_RECOVERY"))
              transition.GameplayCaptureStarted(pressure_tick);
            std::fprintf(stderr, "[gx pose restart] capture armed at original=%u%s\n", sequence,
                         restart_in_cutscene ? " in cutscene" : "");
          }
        }
      }
      static const bool starting_from_menu = std::getenv("TSOB_TEST_BOOT_TO_POSES") != nullptr;
      // The integrated supervisor prewarms workers at frame five. Only legacy
      // supervisors need a file request when gameplay geometry becomes available.
      static const bool request_worker_file =
          starting_from_menu && !std::getenv("TSOB_PREVIEW_RESTART_EVENT");
      static const bool wait_for_normal_speed =
          std::getenv("TSOB_TEST_PREWARM_SPEED_GATE") != nullptr;
      static thread_local twin_snakes::GuestSpeedGuard startup_speed{true};
      bool startup_holding = false;
      if (starting_from_menu && wait_for_normal_speed && !late_capture_started)
      {
        // Direct cutscene starts have indexed geometry but no playable actor.
        // Warm the same recorder shadow while either path waits for steady speed.
        const bool startup_ready =
            (playable && world_ready) || (first_cutscene && readiness.cutscene);
        if (!startup_ready || s_mark_restored_video)
          startup_speed = twin_snakes::GuestSpeedGuard{true};
        const auto& image = TrialLongDisplayBus::last_xfb;
        startup_holding =
            !image.pixels || startup_speed.Observe(image.source_us, image.guest_ticks, false);
        if (startup_holding && startup_ready && !s_mark_restored_video)
          s_shadow_warmup.Advance();
      }
      if (request_worker_file && playable && world_ready && !late_capture_started)
      {
        static const char* path = std::getenv("TSB_TEST_FIFO_STREAM_WRITE");
        if (path && sequence % 8 == 0)
        {
          const auto request = std::filesystem::path(path) / "prepare-first-worker";
          std::error_code ignored;
          if (!std::filesystem::exists(request, ignored))
            std::ofstream(request).put('\n');
        }
      }
      // Once the first worker is warm, a missed gameplay opening can start from a
      // fresh indexed cutscene snapshot. No packet from the prior room is reused.
      static const bool delay_test_first_capture =
          std::getenv("TSOB_QA_DELAY_FIRST_CAPTURE_TO_CUTSCENE") != nullptr;
      const bool start_in_gameplay =
          transition.CurrentPhase() == CapturePhase::GameplayAfterTransition &&
          eligible_route_room && world_ready && (!delay_test_first_capture || cut_started_at) &&
          ((!all_room_readiness && !defer_late && !full_cutscene) || playable);
      const bool start_in_ready_cutscene =
          first_cutscene && restart_in_cutscene && transition.CanResumeCutsceneAt(pressure_tick);
      if ((start_in_gameplay || start_in_ready_cutscene) && !late_capture_started &&
          !startup_holding && !s_mark_restored_video && !s_retire_restored_capture &&
          !s_retire_stage_capture && !s_retire_slow_capture && !pause_capture &&
          sequence + 2 < TrialCaptureLimits::SessionLimit())
      {
        const char* record_path = std::getenv("TSB_TEST_FIFO_RECORD");
        auto& recorder = Core::System::GetInstance().GetFifoRecorder();
        const auto workers_ready = [sequence]
        {
          if (!full_cutscene && !starting_from_menu)
            return true;
          static const char* stream_root = std::getenv("TSB_TEST_FIFO_STREAM_WRITE");
          static const bool single_worker = std::getenv("TSB_TEST_FIFO_SINGLE_POSE") != nullptr;
          if (!stream_root || sequence % 4 != 0)
            return false;
          const auto late = std::filesystem::path(stream_root) / "late";
          std::error_code error;
          static const PoseReaderExit initial(std::getenv("TSOB_COMPOSITOR_COMMAND_MAPPING"));
          const unsigned expected = single_worker ? 1u : 3u;
          unsigned ready = 0, detached = 0;
          for (unsigned lane = 1; lane <= (single_worker ? 1u : 2u); ++lane)
          {
            if (initial.Detached(lane))
              detached |= 1u << (lane - 1);
            else if (std::filesystem::is_regular_file(
                         late / ("consumer-ready-" + std::to_string(lane)), error))
              ready |= 1u << (lane - 1);
          }
          return twin_snakes::CanStartPoseCapture(expected, ready, detached);
        };

        const auto* output = std::getenv("TSB_TEST_FIFO_STREAM_WRITE");
        const bool direct_preview = twin_snakes::CanTransferFirstCapture(
            record_path, output, TrialSplitCapture::Enabled() && std::getenv("TSOB_MANUAL_PLAY"),
            std::getenv("TSB_TEST_FIFO_STREAM_TRANSFER") != nullptr,
            std::getenv("TSOB_TEST_MOVE_CAPTURE_BOOTSTRAP") != nullptr);
        if ((record_path || direct_preview) && !recorder.IsRecording() && workers_ready())
        {

          late_capture_started = true;
          if (start_in_ready_cutscene)
          {
            rearmed_cutscene = true;
            std::fprintf(stderr, "[first cutscene capture] original=%u\n", sequence);
          }
          if (defer_late || all_room_readiness)
            std::fprintf(stderr, "[capture readiness] sequence=%u tick=%llu armed=1\n", sequence,
                         static_cast<unsigned long long>(TrialSplitCapture::last_original_tick));
          if (direct_preview)
            recorder.StartRecording(60, {});
          else
            recorder.StartRecording(
                60,
                [&recorder, path = std::string(record_path) + "-late", done = false]() mutable
                {
                  if (done)
                    return;
                  done = true;
                  auto* recording = recorder.GetRecordedFile();
                  const auto frames = recording->GetFrameCount();
                  const bool saved = frames && recording->Save(path);
                  std::fprintf(stderr, "[gx fixture] frames=%u saved=%u\n", frames,
                               static_cast<unsigned>(saved));
                });
          if (start_in_gameplay && recorder.IsRecording() &&
              std::getenv("TSOB_MEASURE_REPEATED_RECOVERY"))
            transition.GameplayCaptureStarted(pressure_tick);
        }
      }
      const bool world_required = require_world_pose && after_room_return;
      if (world_required)
        allow_pose = allow_pose && world_ready;
      if (eligible_cutscene)
        allow_pose = true;
      const bool capture_active =
          !TrialSplitCapture::Enabled() || TrialSplitCapture::capture_started;
      if (!capture_active)
        allow_pose = false;
      if (guard_combat && TrialCaptureLimits::TraceFrames())
      {
        std::fprintf(stderr,
                     "[combat pose gate] frame=%u eligible=%d player_ready=%d world_required=%d "
                     "indexed=%d world_ready=%d cutscene=%d capture_active=%d\n",
                     sequence, allow_pose, ready_player != 0, world_required, indexed_pose,
                     world_ready, eligible_cutscene, capture_active);
      }
      if (!rooms.Publish(sequence, room, allow_pose, s_mark_restored_video,
                         TrialSplitCapture::capture_segment))
        std::fprintf(stderr, "[room guard] cannot publish original room for frame %u\n", sequence);
    }
    const float aspect = g_presenter ? g_presenter->CalculateDrawAspectRatio(false) : 0.f;
    TrialLongDisplayBus::Publish(sequence, aspect);
    static const twin_snakes::PreviewPosePlanReady signal(std::getenv("TSB_TEST_DISPLAY_BUS"));
    signal.Notify();
    s_mark_restored_video = false;
  }
}
