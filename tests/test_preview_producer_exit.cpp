#include "../src/preview_producer_exit.h"
#include "../src/preview_pose_plan_ready.h"

#include <iostream>
#include <string>

int wmain(int argc, wchar_t** argv)
{
    if (argc == 2)
    {
        const HANDLE release = OpenEventW(SYNCHRONIZE, FALSE, argv[1]);
        if (!release)
            return 1;
        const DWORD result = WaitForSingleObject(release, 5000);
        CloseHandle(release);
        return result == WAIT_OBJECT_0 ? 0 : 1;
    }

    const auto id = GetCurrentProcessId();
    const auto display = "Local\\TwinSnakesExitFixture-" + std::to_string(id);
    const auto stopped_name = display + "-producer-stopped";
    const auto release_name = L"Local\\TwinSnakesExitFixture-release-" + std::to_wstring(id);
    const HANDLE stopped = CreateEventA(nullptr, TRUE, FALSE, stopped_name.c_str());
    const twin_snakes::PreviewPosePlanReady publisher(display.c_str());
    const twin_snakes::PreviewPosePlanReady worker(display.c_str());
    const twin_snakes::PreviewPosePlanReady disabled(nullptr);
    using Ready = twin_snakes::PreviewPosePlanReady;
    const Ready replacement(display.c_str(), Ready::Kind::ReplacementStream);
    const Ready first_reader(display.c_str(), Ready::Kind::ReplacementStream);
    const Ready second_reader(display.c_str(), Ready::Kind::ReplacementStream);
    const auto next_mapping = display + "-next";
    const Ready next_generation(next_mapping.c_str(), Ready::Kind::ReplacementStream);
    const HANDLE progress = worker.Handle();
    const HANDLE release = CreateEventW(nullptr, TRUE, FALSE, release_name.c_str());
    std::wstring command = L"\"" + std::wstring(argv[0]) + L"\" " + release_name;
    STARTUPINFOW startup{};
    startup.cb = sizeof(startup);
    PROCESS_INFORMATION process{};
    bool passed = false;
    if (stopped && progress && release && first_reader.Handle() && second_reader.Handle() &&
        next_generation.Handle() &&
        CreateProcessW(argv[0], command.data(), nullptr, nullptr, FALSE, CREATE_NO_WINDOW, nullptr,
                       nullptr, &startup, &process))
    {
        using ProgressWait = twin_snakes::PreviewProducerExit::ProgressWait;
        twin_snakes::PreviewProducerExit watched(display.c_str(), process.dwProcessId);
        twin_snakes::PreviewProducerExit event_only(display.c_str());
        passed = watched.HasSupervisor() && event_only.IsAvailable() && !event_only.HasSupervisor() &&
                 !disabled.Handle() && !disabled.Notify() &&
                 watched.WaitForProgress(progress, 0) == ProgressWait::Timeout && publisher.Notify() &&
                 watched.WaitForProgress(progress, 1000) == ProgressWait::Ready &&
                 watched.WaitForProgress(progress, 0) == ProgressWait::Timeout && !watched.IsSignaled() &&
                 watched.WaitForProgress(first_reader.Handle(), 0) == ProgressWait::Timeout &&
                 replacement.Notify() &&
                 watched.WaitForProgress(first_reader.Handle(), 1000) == ProgressWait::Ready &&
                 watched.WaitForProgress(second_reader.Handle(), 0) == ProgressWait::Ready &&
                 watched.WaitForProgress(next_generation.Handle(), 0) == ProgressWait::Timeout &&
                 publisher.Notify() && publisher.Notify() && SetEvent(stopped) && watched.WaitForSignal(1000) &&
                 watched.WaitForProgress(progress, 0) == ProgressWait::Stopped && event_only.IsSignaled() &&
                 watched.WaitForProgress(first_reader.Handle(), 0) == ProgressWait::Stopped &&
                 ResetEvent(stopped) && watched.WaitForProgress(progress, 0) == ProgressWait::Ready &&
                 watched.WaitForProgress(progress, 0) == ProgressWait::Timeout && !watched.IsSignaled();
        using namespace std::chrono;
        const auto deadline = steady_clock::now() + seconds(1);
        unsigned reads = 0;
        const auto after_stale_signal = [&] {
            ++reads;
            if (reads == 2)
                publisher.Notify();
            return reads == 3;
        };
        passed = passed && publisher.Notify() &&
                 watched.WaitForPlan(progress, deadline, after_stale_signal) == ProgressWait::Ready &&
                 reads == 3 &&
                 watched.WaitForPlan(progress, steady_clock::now(), [] { return true; }) ==
                     ProgressWait::Ready &&
                 watched.WaitForPlan(progress, steady_clock::now(), [] { return false; }) ==
                     ProgressWait::Timeout &&
                 watched.WaitForPlan(nullptr, deadline, [] { return false; }) == ProgressWait::Failed &&
                 publisher.Notify() && SetEvent(stopped) &&
                 watched.WaitForPlan(progress, deadline, [] { return false; }) == ProgressWait::Stopped &&
                 ResetEvent(stopped) && watched.WaitForProgress(progress, 0) == ProgressWait::Ready;
        const auto end = steady_clock::now() + milliseconds(10);
        passed = passed && watched.WaitForPlan(progress, end, [] { return false; }) ==
                               ProgressWait::Timeout &&
                 steady_clock::now() >= end;
        const BOOL released = SetEvent(release);
        passed = passed && released && watched.WaitForProgress(progress, 5000) == ProgressWait::Stopped &&
                 watched.WaitForSignal(0) && !event_only.IsSignaled();
        DWORD code = 1;
        passed = passed && GetExitCodeProcess(process.hProcess, &code) && code == 0;
        CloseHandle(process.hThread);
        CloseHandle(process.hProcess);
    }
    if (release)
        CloseHandle(release);
    if (stopped)
        CloseHandle(stopped);
    if (!passed)
        std::cerr << "Preview worker did not observe both completion paths.\n";
    return passed ? 0 : 1;
}
