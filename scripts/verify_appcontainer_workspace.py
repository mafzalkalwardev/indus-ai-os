"""Run a fixed acceptance project inside a disposable Windows AppContainer."""

import argparse
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from uuid import uuid4

CREATE_SUSPENDED = 0x00000004
EXTENDED_STARTUPINFO_PRESENT = 0x00080000
CREATE_UNICODE_ENVIRONMENT = 0x00000400
PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES = 0x00020009
WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 258
JOB_OBJECT_LIMIT_PROCESS_TIME = 0x00000002
JOB_OBJECT_LIMIT_ACTIVE_PROCESS = 0x00000008
JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9


class SecurityCapabilities(ctypes.Structure):
    _fields_ = [("AppContainerSid", ctypes.c_void_p), ("Capabilities", ctypes.c_void_p),
                ("CapabilityCount", wintypes.DWORD), ("Reserved", wintypes.DWORD)]


class StartupInfo(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR),
                ("lpDesktop", wintypes.LPWSTR), ("lpTitle", wintypes.LPWSTR),
                ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
                ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD),
                ("dwXCountChars", wintypes.DWORD), ("dwYCountChars", wintypes.DWORD),
                ("dwFillAttribute", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD),
                ("lpReserved2", ctypes.c_void_p), ("hStdInput", wintypes.HANDLE),
                ("hStdOutput", wintypes.HANDLE), ("hStdError", wintypes.HANDLE)]


class StartupInfoEx(ctypes.Structure):
    _fields_ = [("StartupInfo", StartupInfo), ("lpAttributeList", ctypes.c_void_p)]


class ProcessInformation(ctypes.Structure):
    _fields_ = [("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE),
                ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD)]


class BasicLimitInformation(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong),
                ("PerJobUserTimeLimit", ctypes.c_longlong), ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD), ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]


class IoCounters(ctypes.Structure):
    _fields_ = [(name, ctypes.c_ulonglong) for name in
                ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                 "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]


class ExtendedLimitInformation(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", BasicLimitInformation), ("IoInfo", IoCounters),
                ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


def win_error(operation):
    raise ctypes.WinError(ctypes.get_last_error(), operation)


def checked(ok, operation):
    if not ok:
        win_error(operation)


def appcontainer_folder(userenv, sid):
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    advapi.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
    advapi.ConvertSidToStringSidW.restype = wintypes.BOOL
    sid_text = wintypes.LPWSTR()
    checked(advapi.ConvertSidToStringSidW(sid, ctypes.byref(sid_text)), "ConvertSidToStringSidW")
    path = ctypes.c_wchar_p()
    userenv.GetAppContainerFolderPath.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_wchar_p)]
    userenv.GetAppContainerFolderPath.restype = ctypes.c_long
    try:
        result = userenv.GetAppContainerFolderPath(sid_text, ctypes.byref(path))
        if result < 0:
            raise OSError(f"GetAppContainerFolderPath failed with HRESULT 0x{result & 0xffffffff:08x}")
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(sid_text, ctypes.c_void_p))
    try:
        return Path(path.value)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(path)


def launch_limited(runtime, work, sid, timeout_seconds):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    userenv = ctypes.WinDLL("userenv", use_last_error=True)
    attribute_size = ctypes.c_size_t()
    kernel.InitializeProcThreadAttributeList.argtypes = [ctypes.c_void_p, wintypes.DWORD,
                                                         wintypes.DWORD, ctypes.POINTER(ctypes.c_size_t)]
    kernel.InitializeProcThreadAttributeList.restype = wintypes.BOOL
    kernel.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(attribute_size))
    attribute_buffer = ctypes.create_string_buffer(attribute_size.value)
    attributes = ctypes.cast(attribute_buffer, ctypes.c_void_p)
    checked(kernel.InitializeProcThreadAttributeList(attributes, 1, 0, ctypes.byref(attribute_size)),
            "InitializeProcThreadAttributeList")
    process = ProcessInformation()
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        win_error("CreateJobObjectW")
    try:
        kernel.UpdateProcThreadAttribute.argtypes = [ctypes.c_void_p, wintypes.DWORD,
                                                     ctypes.c_size_t, ctypes.c_void_p,
                                                     ctypes.c_size_t, ctypes.c_void_p,
                                                     ctypes.POINTER(ctypes.c_size_t)]
        kernel.UpdateProcThreadAttribute.restype = wintypes.BOOL
        capabilities = SecurityCapabilities(sid, None, 0, 0)
        checked(kernel.UpdateProcThreadAttribute(
            attributes, 0, PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES,
            ctypes.byref(capabilities), ctypes.sizeof(capabilities), None, None),
            "UpdateProcThreadAttribute(SecurityCapabilities)")

        limits = ExtendedLimitInformation()
        limits.BasicLimitInformation.LimitFlags = (
            JOB_OBJECT_LIMIT_PROCESS_TIME | JOB_OBJECT_LIMIT_ACTIVE_PROCESS |
            JOB_OBJECT_LIMIT_PROCESS_MEMORY | JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        )
        limits.BasicLimitInformation.PerProcessUserTimeLimit = 3 * 10_000_000
        limits.BasicLimitInformation.ActiveProcessLimit = 1
        limits.ProcessMemoryLimit = 160 * 1024 * 1024
        kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, wintypes.INT,
                                                   ctypes.c_void_p, wintypes.DWORD]
        kernel.SetInformationJobObject.restype = wintypes.BOOL
        checked(kernel.SetInformationJobObject(job, JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                                               ctypes.byref(limits), ctypes.sizeof(limits)),
                "SetInformationJobObject")

        profile_data = work.parents[1]
        appdata = profile_data / "Roaming"
        appdata.mkdir(exist_ok=True)
        env = {"PATH": str(runtime), "SYSTEMROOT": os.environ["SYSTEMROOT"],
               "WINDIR": os.environ["WINDIR"], "TEMP": str(work / "temp"),
               "TMP": str(work / "temp"), "PYTHONHOME": str(runtime),
               "LOCALAPPDATA": str(profile_data), "APPDATA": str(appdata),
               "USERPROFILE": str(profile_data), "SYSTEMDRIVE": os.environ.get("SYSTEMDRIVE", "C:"),
               "COMSPEC": os.environ["COMSPEC"], "PATHEXT": ".COM;.EXE;.BAT;.CMD"}
        (work / "temp").mkdir(exist_ok=True)
        env_block = ctypes.create_unicode_buffer("\0".join(f"{k}={v}" for k, v in sorted(env.items())) + "\0\0")
        code = "import json,runpy,sys; sys.path.insert(0,sys.argv[1]); runpy.run_path('acceptance.py'); open('result.json','w').write(json.dumps({'passed':True}))"
        command = subprocess.list2cmdline([str(runtime / "python.exe"), "-I", "-S", "-B", "-c", code, str(work)])
        startup = StartupInfoEx()
        startup.StartupInfo.cb = ctypes.sizeof(startup)
        startup.lpAttributeList = attributes
        kernel.CreateProcessW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p,
                                          ctypes.c_void_p, wintypes.BOOL, wintypes.DWORD,
                                          ctypes.c_void_p, wintypes.LPCWSTR,
                                          ctypes.POINTER(StartupInfoEx),
                                          ctypes.POINTER(ProcessInformation)]
        kernel.CreateProcessW.restype = wintypes.BOOL
        checked(kernel.CreateProcessW(str(runtime / "python.exe"), ctypes.create_unicode_buffer(command),
                                      None, None, False,
                                      CREATE_SUSPENDED | EXTENDED_STARTUPINFO_PRESENT | CREATE_UNICODE_ENVIRONMENT,
                                      env_block, str(work), ctypes.byref(startup), ctypes.byref(process)),
                "CreateProcessW(AppContainer)")
        kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        kernel.AssignProcessToJobObject.restype = wintypes.BOOL
        if not kernel.AssignProcessToJobObject(job, process.hProcess):
            error = ctypes.get_last_error()
            kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
            kernel.TerminateProcess.restype = wintypes.BOOL
            kernel.TerminateProcess(process.hProcess, 1)
            raise ctypes.WinError(error, "AssignProcessToJobObject")
        kernel.ResumeThread.argtypes = [wintypes.HANDLE]
        kernel.ResumeThread.restype = wintypes.DWORD
        if kernel.ResumeThread(process.hThread) == 0xFFFFFFFF:
            error = ctypes.get_last_error()
            kernel.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
            kernel.TerminateJobObject.restype = wintypes.BOOL
            kernel.TerminateJobObject(job, 1)
            raise ctypes.WinError(error, "ResumeThread")
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        wait = kernel.WaitForSingleObject(process.hProcess, timeout_seconds * 1000)
        if wait == WAIT_TIMEOUT:
            kernel.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
            kernel.TerminateJobObject.restype = wintypes.BOOL
            kernel.TerminateJobObject(job, 1)
            kernel.WaitForSingleObject(process.hProcess, 0xFFFFFFFF)
            raise TimeoutError("AppContainer acceptance timed out")
        if wait != WAIT_OBJECT_0:
            win_error("WaitForSingleObject")
        exit_code = wintypes.DWORD()
        kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel.GetExitCodeProcess.restype = wintypes.BOOL
        checked(kernel.GetExitCodeProcess(process.hProcess, ctypes.byref(exit_code)), "GetExitCodeProcess")
        if exit_code.value != 0 or not (work / "result.json").is_file():
            raise RuntimeError(f"AppContainer acceptance failed with exit code {exit_code.value}")
        return json.loads((work / "result.json").read_text(encoding="utf-8"))
    finally:
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle.restype = wintypes.BOOL
        if process.hThread:
            kernel.CloseHandle(process.hThread)
        if process.hProcess:
            kernel.CloseHandle(process.hProcess)
        kernel.CloseHandle(job)
        kernel.DeleteProcThreadAttributeList(attributes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeout", type=int, default=10, choices=range(1, 21))
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.exit(2, "This verification requires Windows AppContainer APIs.\n")
    if sys.version_info[:2] != (3, 12):
        parser.exit(2, "This verification requires Python 3.12.\n")
    with tempfile.TemporaryDirectory(prefix="indus-appcontainer-"):
        profile = "Indus-Verify-" + uuid4().hex
        userenv = ctypes.WinDLL("userenv", use_last_error=True)
        create = userenv.CreateAppContainerProfile
        sid = ctypes.c_void_p()
        # Create once to obtain the package's private storage folder.
        create.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p,
                           wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p)]
        create.restype = ctypes.c_long
        result = create(profile, profile, "Disposable INDUS known-project verification", None, 0, ctypes.byref(sid))
        if result < 0:
            parser.exit(1, f"AppContainer profile creation failed (HRESULT 0x{result & 0xffffffff:08x})\n")
        work = None
        try:
            folder = appcontainer_folder(userenv, sid)
            work = folder / "verification-" / uuid4().hex
            work.mkdir(parents=True, exist_ok=False)
            runtime = work / "python-runtime"
            shutil.copytree(Path(sys.base_prefix), runtime,
                            ignore=shutil.ignore_patterns(
                                "__pycache__", "*.pyc", "site-packages", "test", "tests",
                                "idlelib", "tkinter", "turtledemo", "ensurepip", "venv",
                                "curses", "pydoc_data", "lib2to3", "Doc", "include", "libs",
                                "share", "tcl"))
            (work / "calculator.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
            blocked_readme = str(Path(__file__).resolve().parents[1] / "README.md")
            if not Path(blocked_readme).is_file():
                raise FileNotFoundError("Repository README fixture is missing")
            acceptance = (
                "import ctypes\nfrom ctypes import wintypes\n"
                "kernel = ctypes.WinDLL('kernel32', use_last_error=True)\n"
                "advapi = ctypes.WinDLL('advapi32', use_last_error=True)\n"
                "kernel.GetCurrentProcess.restype = wintypes.HANDLE\n"
                "token = wintypes.HANDLE()\n"
                "advapi.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]\n"
                "advapi.OpenProcessToken.restype = wintypes.BOOL\n"
                "assert advapi.OpenProcessToken(kernel.GetCurrentProcess(), 0x0008, ctypes.byref(token))\n"
                "try:\n"
                " value = wintypes.DWORD()\n size = wintypes.DWORD()\n"
                " advapi.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]\n"
                " advapi.GetTokenInformation.restype = wintypes.BOOL\n"
                " assert advapi.GetTokenInformation(token, 29, ctypes.byref(value), ctypes.sizeof(value), ctypes.byref(size))\n"
                " assert value.value == 1, 'child token is not an AppContainer token'\n"
                "finally:\n kernel.CloseHandle(token)\n"
                "from calculator import add\nassert add(2, 3) == 5\n"
                f"try:\n open({blocked_readme!r}, encoding='utf-8').read(1)\n"
                "except OSError:\n pass\n"
                "else:\n raise AssertionError('repository README was accessible')\n"
            )
            (work / "acceptance.py").write_text(acceptance, encoding="utf-8")
            result = launch_limited(runtime, work, sid, args.timeout)
        finally:
            try:
                if work is not None and work.exists():
                    shutil.rmtree(work)
            finally:
                try:
                    delete = userenv.DeleteAppContainerProfile
                    delete.argtypes = [wintypes.LPCWSTR]
                    delete.restype = ctypes.c_long
                    deleted = delete(profile)
                    if deleted < 0:
                        raise OSError(f"DeleteAppContainerProfile failed with HRESULT 0x{deleted & 0xffffffff:08x}")
                finally:
                    ctypes.WinDLL("advapi32", use_last_error=True).FreeSid(sid)
        print(json.dumps({"result": result, "limits": {"processes": 1, "memory_bytes": 160 * 1024**2,
                                                       "cpu_seconds": 3},
                          "workspace": "AppContainer private storage"}, indent=2))


if __name__ == "__main__":
    main()
