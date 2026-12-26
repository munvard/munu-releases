"""Starts a program with a normal person's rights on a machine where everything runs as administrator.

The same filtered token Windows itself gives a program that was not started with "Run as administrator".
usage: person.start([exe, args...], cwd, env) -> pid
"""
import ctypes, subprocess
from ctypes import wintypes as w

adv, k32 = ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
LUA_TOKEN, ALL, INTEGRITY, ELEVATION, UNICODE_ENV = 4, 0xF01FF, 25, 20, 0x400
k32.GetCurrentProcess.restype = w.HANDLE


class Startup(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("a", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR), ("n", w.DWORD * 8),
                ("show", w.WORD), ("cb2", w.WORD), ("b", ctypes.c_void_p), ("h", w.HANDLE * 3)]


class Info(ctypes.Structure):
    _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]


class Label(ctypes.Structure):
    _fields_ = [("sid", ctypes.c_void_p), ("attributes", w.DWORD)]


def must(good, what):
    if not good:
        raise OSError(ctypes.get_last_error(), what)


def token():
    mine, less, sid = w.HANDLE(), w.HANDLE(), ctypes.c_void_p()
    must(adv.OpenProcessToken(w.HANDLE(k32.GetCurrentProcess()), ALL, ctypes.byref(mine)), "OpenProcessToken")
    must(adv.CreateRestrictedToken(mine, LUA_TOKEN, 0, None, 0, None, 0, None, ctypes.byref(less)), "CreateRestrictedToken")
    must(adv.ConvertStringSidToSidW("S-1-16-8192", ctypes.byref(sid)), "sid")  # medium, like every normal program
    label = Label(sid, 0x20)
    must(adv.SetTokenInformation(less, INTEGRITY, ctypes.byref(label), ctypes.sizeof(label) + 12), "integrity")
    own(less)
    return less


def own(less):
    """What a filtered administrator token still needs: the person, not the administrators, owns what it makes and may
    open it. Without this a program cannot start another one (access denied to its own child)."""
    size, who = w.DWORD(), ctypes.c_void_p()
    adv.GetTokenInformation(less, 1, None, 0, ctypes.byref(size))  # TokenUser
    buf = ctypes.create_string_buffer(size.value)
    must(adv.GetTokenInformation(less, 1, buf, size, ctypes.byref(size)), "user")
    sid = ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p))[0]
    text = w.LPWSTR()
    must(adv.ConvertSidToStringSidW(ctypes.c_void_p(sid), ctypes.byref(text)), "sid text")
    must(adv.SetTokenInformation(less, 4, ctypes.byref(ctypes.c_void_p(sid)), 8), "owner")
    sd, has, dacl, default = ctypes.c_void_p(), w.BOOL(), ctypes.c_void_p(), w.BOOL()
    rule = f"D:(A;;GA;;;{text.value})(A;;GA;;;SY)(A;;GA;;;BA)"
    must(adv.ConvertStringSecurityDescriptorToSecurityDescriptorW(rule, 1, ctypes.byref(sd), None), "rule")
    must(adv.GetSecurityDescriptorDacl(sd, ctypes.byref(has), ctypes.byref(dacl), ctypes.byref(default)), "dacl")
    must(adv.SetTokenInformation(less, 6, ctypes.byref(dacl), 8), "default dacl")


def elevated(tok):
    n, size = w.DWORD(), w.DWORD()
    must(adv.GetTokenInformation(tok, ELEVATION, ctypes.byref(n), 4, ctypes.byref(size)), "elevation")
    return bool(n.value)


def start(args, cwd, env):
    tok, si, pi = token(), Startup(), Info()
    si.cb, si.desktop = ctypes.sizeof(si), "winsta0\\default"
    block = ctypes.create_unicode_buffer("".join(f"{k}={v}\0" for k, v in sorted(env.items(), key=lambda x: x[0].upper())) + "\0")
    line = ctypes.create_unicode_buffer(subprocess.list2cmdline(args))
    must(adv.CreateProcessAsUserW(tok, None, line, None, None, False, UNICODE_ENV, block, str(cwd), ctypes.byref(si), ctypes.byref(pi)),
         "CreateProcessAsUser")
    return pi.pid, elevated(tok)


if __name__ == "__main__":
    import os, sys

    print(start(sys.argv[1:], os.getcwd(), dict(os.environ)))
