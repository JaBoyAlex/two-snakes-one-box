#include <windows.h>
#include <shellapi.h>
#include <cstddef>
#include <filesystem>
#include <memory>
#include <string>
#include <vector>

static std::wstring Quote(const std::wstring& argument) {
    std::wstring result = L"\"";
    size_t slashes = 0;
    for (wchar_t character : argument) {
        if (character == L'\\') {
            ++slashes;
        } else {
            result.append(slashes * (character == L'"' ? 2 : 1), L'\\');
            slashes = 0;
            if (character == L'"') result += L'\\';
            result += character;
        }
    }
    result.append(slashes * 2, L'\\');
    return result + L'"';
}

static std::wstring ExecutablePath(const std::filesystem::path& path) {
    const auto& name = path.native();
    if (name.compare(0, 4, LR"(\\?\)") == 0 || name.compare(0, 4, LR"(\\.\)") == 0) return name;
    if (name.compare(0, 2, LR"(\\)") == 0) return LR"(\\?\UNC\)" + name.substr(2);
    return LR"(\\?\)" + name;
}

int WINAPI wWinMain(HINSTANCE, HINSTANCE, PWSTR, int) {
    wchar_t filename[32768];
    const DWORD length = GetModuleFileNameW(nullptr, filename, 32768);
    if (length == 0 || length >= 32768) return 21;
    const auto root = std::filesystem::path(filename).parent_path();
    const auto python = root / L"python" / L"python.exe";
    const auto script = root / L"app" / L"twin_snakes.py";
    if (!std::filesystem::is_regular_file(python) || !std::filesystem::is_regular_file(script)) {
        MessageBoxW(nullptr, L"Extract the complete Twin Snakes package before starting it.", L"Twin Snakes Recomp", MB_ICONERROR);
        return 21;
    }
    int count = 0;
    auto arguments = CommandLineToArgvW(GetCommandLineW(), &count);
    if (!arguments) return 21;
    // The loader also opens DLLs in Python's directory. Use the extended path explicitly.
    const auto application = ExecutablePath(python);
    // Windows rejects an overlong current directory even with an extended executable path.
    const wchar_t* working_directory = root.c_str();
    wchar_t windows_directory[MAX_PATH];
    if (root.native().size() >= MAX_PATH) {
        working_directory = nullptr;
        const DWORD current_length = GetCurrentDirectoryW(0, nullptr);
        if (current_length == 0 || current_length > MAX_PATH) {
            const UINT system_length = GetWindowsDirectoryW(windows_directory, MAX_PATH);
            if (system_length == 0 || system_length >= MAX_PATH) return 21;
            working_directory = windows_directory;
        }
    }
    std::wstring command = Quote(python.wstring()) + L" -B " + Quote(script.wstring());
    for (int index = 1; index < count; ++index) command += L" " + Quote(arguments[index]);
    if (count == 1) command += L" --gui";
    LocalFree(arguments);
    STARTUPINFOW startup{};
    startup.cb = sizeof(startup);
    // RecompLauncher captures progress from the inherited standard handles.
    if (GetStdHandle(STD_OUTPUT_HANDLE) != nullptr && GetStdHandle(STD_OUTPUT_HANDLE) != INVALID_HANDLE_VALUE) {
        startup.dwFlags = STARTF_USESTDHANDLES;
        startup.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
        startup.hStdOutput = GetStdHandle(STD_OUTPUT_HANDLE);
        startup.hStdError = GetStdHandle(STD_ERROR_HANDLE);
    }
    PROCESS_INFORMATION process{};
    const std::unique_ptr<void, decltype(&CloseHandle)> job(CreateJobObjectW(nullptr, nullptr),
                                                          CloseHandle);
    bool started = false;
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};
    limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    if (job && SetInformationJobObject(job.get(), JobObjectExtendedLimitInformation,
                                       &limits, sizeof(limits))) {
        SIZE_T attribute_size = 0;
        InitializeProcThreadAttributeList(nullptr, 1, 0, &attribute_size);
        std::vector<std::byte> attribute_storage(attribute_size);
        auto attributes = reinterpret_cast<LPPROC_THREAD_ATTRIBUTE_LIST>(attribute_storage.data());
        if (attribute_size && InitializeProcThreadAttributeList(attributes, 1, 0, &attribute_size)) {
            HANDLE child_jobs[] = {job.get()};
            if (UpdateProcThreadAttribute(attributes, 0, PROC_THREAD_ATTRIBUTE_JOB_LIST,
                                          child_jobs, sizeof(child_jobs), nullptr, nullptr)) {
                STARTUPINFOEXW extended{};
                extended.StartupInfo = startup;
                extended.StartupInfo.cb = sizeof(extended);
                extended.lpAttributeList = attributes;
                // Attach at creation so a cancelled launcher also stops work started by Python.
                auto job_command = command;
                started = CreateProcessW(application.c_str(), job_command.data(), nullptr, nullptr, TRUE,
                                         CREATE_NO_WINDOW | EXTENDED_STARTUPINFO_PRESENT, nullptr,
                                         working_directory, &extended.StartupInfo, &process) != 0;
            }
            DeleteProcThreadAttributeList(attributes);
        }
    }
    // Preserve startup in environments that refuse an additional job object.
    if (!started && !CreateProcessW(application.c_str(), command.data(), nullptr, nullptr, TRUE,
                                   CREATE_NO_WINDOW, nullptr, working_directory, &startup, &process)) return 21;
    WaitForSingleObject(process.hProcess, INFINITE);
    DWORD code = 21;
    GetExitCodeProcess(process.hProcess, &code);
    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
    return static_cast<int>(code);
}
