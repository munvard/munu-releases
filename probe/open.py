"""Which way opens an app fastest on a clean Windows: PowerShell's Start-Process or the shell call itself."""
import os, subprocess, sys, time, json, ctypes, threading, winreg
u = ctypes.windll.user32
def titles():
    out = []
    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(h, _):
        if u.IsWindowVisible(ctypes.c_void_p(h)):
            b = ctypes.create_unicode_buffer(200); u.GetWindowTextW(ctypes.c_void_p(h), b, 200)
            if b.value: out.append(b.value)
        return True
    u.EnumWindows(cb, None); return out
apps = {a["Name"]: a["AppID"] for a in json.loads(subprocess.run(["powershell", "-NoProfile", "-Command", "Get-StartApps | ConvertTo-Json"], capture_output=True, text=True).stdout)}
print(apps)
root = os.environ["SYSTEMROOT"]
def app_path(exe):
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try: return winreg.QueryValue(hive, rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{exe}.exe")
        except OSError: pass
def native(f, a=""):
    r = []
    def work():
        try: os.startfile(f, "open", a, root) if a else os.startfile(f, cwd=root); r.append("ok")
        except OSError as e: r.append(repr(e))
    t = threading.Thread(target=work); t.start(); t.join(); return r[0]
def ps(f, a=""):
    c = f"Start-Process -FilePath '{f}'" + (f" -ArgumentList '\"{a}\"'" if a else "")
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", c], cwd=root).returncode
print("paths", {e: app_path(e) for e in ("chrome", "msedge", "firefox")})
jobs = [(n, "shell:AppsFolder\\" + apps[n], "", n) for n in ("Calculator", "Notepad", "Paint", "Settings", "File Explorer", "Google Chrome", "Character Map", "Snipping Tool") if n in apps]
jobs += [("edge url", app_path("msedge"), '"https://example.com/?q=a b"', "Example"), ("chrome url", app_path("chrome"), '"https://example.com/?q=a b"', "Example")]
for name, f, a, want in jobs:
    for how, go in (("native", native), ("powershell", ps)):
        before = titles(); t = time.time(); r = go(f, a.strip('"') if how == "powershell" else a); called = time.time() - t; new = []
        while time.time() - t < 12 and not new:
            new = [x for x in titles() if x not in before]; time.sleep(.05)
        print(f"{name:16} {how:10} {r!s:8} call {called:5.2f} s  window {time.time()-t:5.2f} s {new}", flush=True)
        time.sleep(1.5)
        for img in ("CalculatorApp.exe", "Calculator.exe", "win32calc.exe", "notepad.exe", "mspaint.exe", "SystemSettings.exe", "msedge.exe", "chrome.exe", "charmap.exe", "SnippingTool.exe"):
            subprocess.run(["taskkill", "/f", "/im", img], capture_output=True)
        time.sleep(1.5)
print("missing id:", native("shell:AppsFolder\\No.Such_App!X")); time.sleep(2); print([t for t in titles()])
