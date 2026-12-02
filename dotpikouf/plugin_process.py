"""Run a trusted standalone Windows worker in its own time- and memory-bounded job."""

import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import subprocess


class PluginFailure(RuntimeError):
    pass


def native_call(lib, name, result, *params):
    fn = getattr(lib, name)
    fn.argtypes, fn.restype = params, result
    return fn


class Startup(c.Structure):
    _fields_ = [("cb", w.DWORD), ("reserved", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR),
                *[(name, w.DWORD) for name in ("x", "y", "width", "height", "xchars", "ychars", "fill", "flags")],
                ("show", w.WORD), ("reserved2", w.WORD), ("reserved_ptr", c.c_void_p),
                ("stdin", w.HANDLE), ("stdout", w.HANDLE), ("stderr", w.HANDLE)]


class ProcessInfo(c.Structure):
    _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("process_id", w.DWORD), ("thread_id", w.DWORD)]


class BasicLimits(c.Structure):
    _fields_ = [("process_time", c.c_longlong), ("job_time", c.c_longlong), ("flags", w.DWORD),
                ("min_working_set", c.c_size_t), ("max_working_set", c.c_size_t),
                ("active_processes", w.DWORD), ("affinity", c.c_size_t), ("priority", w.DWORD),
                ("scheduling", w.DWORD)]


class ExtendedLimits(c.Structure):
    _fields_ = [("basic", BasicLimits), ("io", c.c_ulonglong * 6), ("process_memory", c.c_size_t),
                ("job_memory", c.c_size_t), ("peak_process", c.c_size_t), ("peak_job", c.c_size_t)]


def run_worker(executable, request, cwd, timeout):
    """Create suspended, assign restrictions, then resume. Fail closed if assignment fails."""
    if os.name != "nt":
        raise PluginFailure("Native plug-in workers require Windows.")
    lib = c.WinDLL("kernel32", use_last_error=True)
    api = {
        "job": native_call(lib, "CreateJobObjectW", w.HANDLE, c.c_void_p, w.LPCWSTR),
        "limits": native_call(lib, "SetInformationJobObject", w.BOOL, w.HANDLE, c.c_int, c.c_void_p, w.DWORD),
        "create": native_call(lib, "CreateProcessW", w.BOOL, w.LPCWSTR, w.LPWSTR, c.c_void_p,
                              c.c_void_p, w.BOOL, w.DWORD, c.c_void_p, w.LPCWSTR,
                              c.POINTER(Startup), c.POINTER(ProcessInfo)),
        "assign": native_call(lib, "AssignProcessToJobObject", w.BOOL, w.HANDLE, w.HANDLE),
        "resume": native_call(lib, "ResumeThread", w.DWORD, w.HANDLE),
        "wait": native_call(lib, "WaitForSingleObject", w.DWORD, w.HANDLE, w.DWORD),
        "exit": native_call(lib, "GetExitCodeProcess", w.BOOL, w.HANDLE, c.POINTER(w.DWORD)),
        "kill": native_call(lib, "TerminateProcess", w.BOOL, w.HANDLE, w.UINT),
        "close": native_call(lib, "CloseHandle", w.BOOL, w.HANDLE),
    }
    job = api["job"](None, None)
    if not job:
        raise PluginFailure("Windows could not create an isolated plug-in job.")
    info = ProcessInfo()
    assigned = False
    try:
        limits = ExtendedLimits()
        # KILL_ON_JOB_CLOSE | JOB_MEMORY | ACTIVE_PROCESS; codecs may spawn a small worker tree.
        limits.basic.flags = 0x2000 | 0x0200 | 0x0008
        limits.job_memory = 768 * 1024**2
        limits.basic.active_processes = 8
        if not api["limits"](job, 9, c.byref(limits), c.sizeof(limits)):
            raise PluginFailure("Windows could not enforce plug-in job limits.")
        windows_dir = os.environ.get("SystemRoot", r"C:\Windows")
        env = {"SystemRoot": windows_dir, "WINDIR": windows_dir,
               "PATH": str(Path(windows_dir) / "System32"), "TEMP": str(cwd), "TMP": str(cwd)}
        environment = c.create_unicode_buffer("".join(f"{key}={value}\0" for key,value in sorted(env.items())) + "\0")
        command = c.create_unicode_buffer(subprocess.list2cmdline([str(executable), "--dotpikouf-plugin", str(request)]))
        start = Startup(cb=c.sizeof(Startup))
        # CREATE_NO_WINDOW | CREATE_UNICODE_ENVIRONMENT | CREATE_SUSPENDED. No handles are inherited.
        if not api["create"](str(executable), command, None, None, False, 0x08000404,
                             environment, str(cwd), c.byref(start), c.byref(info)):
            raise PluginFailure(f"Windows could not start the plug-in worker ({c.get_last_error()}).")
        assigned = bool(api["assign"](job, info.process))
        if not assigned:
            raise PluginFailure(f"Windows refused to isolate the plug-in worker ({c.get_last_error()}).")
        if api["resume"](info.thread) == 0xffffffff:
            raise PluginFailure("The plug-in worker could not be resumed.")
        result = api["wait"](info.process, int(timeout * 1000))
        if result == 0x102:
            raise PluginFailure(f"The plug-in worker exceeded its {timeout}-second deadline.")
        if result != 0:
            raise PluginFailure("The plug-in worker could not be monitored.")
        exit_code = w.DWORD()
        if not api["exit"](info.process, c.byref(exit_code)) or exit_code.value:
            raise PluginFailure(f"The plug-in worker did not complete (exit {exit_code.value:#x}).")
    finally:
        if info.process and not assigned:
            api["kill"](info.process, 1)
        api["close"](job)
        if info.process:
            api["wait"](info.process, 2000)
            api["close"](info.process)
        if info.thread:
            api["close"](info.thread)
