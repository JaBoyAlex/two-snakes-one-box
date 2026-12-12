#include "../src/preview_producer_exit.h"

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
    const HANDLE release = CreateEventW(nullptr, TRUE, FALSE, release_name.c_str());
    std::wstring command = L"\"" + std::wstring(argv[0]) + L"\" " + release_name;
    STARTUPINFOW startup{};
    startup.cb = sizeof(startup);
    PROCESS_INFORMATION process{};
    bool passed = false;
    if (stopped && release && CreateProcessW(argv[0], command.data(), nullptr, nullptr, FALSE,
                                            CREATE_NO_WINDOW, nullptr, nullptr, &startup, &process))
    {
        twin_snakes::PreviewProducerExit watched(display.c_str(), process.dwProcessId);
        twin_snakes::PreviewProducerExit event_only(display.c_str());
        passed = watched.HasSupervisor() && event_only.IsAvailable() && !event_only.HasSupervisor() &&
                 !watched.IsSignaled() && SetEvent(stopped) && watched.WaitForSignal(1000) &&
                 event_only.IsSignaled() && ResetEvent(stopped) && !watched.IsSignaled();
        const BOOL released = SetEvent(release);
        passed = passed && released && watched.WaitForSignal(5000) && !event_only.IsSignaled();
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
