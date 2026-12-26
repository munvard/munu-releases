"""Does a clear, click-through window over the whole screen make Windows think a full-screen app runs, does NonRudeHWND
cure it, and what does a real full-screen page look like?"""
import ctypes, subprocess, sys, time, os
from ctypes import wintypes as w
from PySide6.QtCore import Qt, QTimer, QEventLoop
from PySide6.QtWidgets import QApplication, QWidget
class f:
    @staticmethod
    def _windows():
        h = u.GetForegroundWindow(); r = w.RECT(); u.GetWindowRect(w.HWND(h), ctypes.byref(r)); c = ctypes.create_unicode_buffer(64); u.GetClassNameW(w.HWND(h), c, 64)
        g = QApplication.primaryScreen().geometry(); return c.value, (r.left, r.top, r.right, r.bottom), 'screen', (g.width(), g.height())
u = ctypes.WinDLL('user32'); u.GetForegroundWindow.restype = w.HWND; u.SetPropW.argtypes = [w.HWND, w.LPCWSTR, w.HANDLE]
def state():
    s = ctypes.c_int(0); r = ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(s)); return s.value if r == 0 else 'error %x' % r
app = QApplication([])
def wait(s):
    l = QEventLoop(); QTimer.singleShot(int(s * 1000), l.quit); l.exec()
F = Qt.WindowType
FLAGS = F.FramelessWindowHint | F.WindowStaysOnTopHint | F.Tool | F.WindowTransparentForInput | F.WindowDoesNotAcceptFocus | F.NoDropShadowWindowHint
def layer(cure=False, less=0):
    x = QWidget(None, FLAGS); x.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); x.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    g = app.primaryScreen().geometry(); x.setGeometry(g.x(), g.y(), g.width(), g.height() - less)
    if cure: u.SetPropW(int(x.winId()), 'NonRudeHWND', 1)
    x.show(); return x
wait(3); print('nothing', state(), 'film', f._windows(), flush=True)
for name, kw in (('clear window', {}), ('clear window + NonRudeHWND', dict(cure=True)), ('one pixel short', dict(less=1)), ('clear window again', {})):
    x = layer(**kw); wait(4); print(name, state(), 'film', f._windows(), flush=True); x.close(); x.deleteLater(); wait(3); print('  closed', state(), flush=True)
edge = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
p = subprocess.Popen([edge, '--no-first-run', '--start-fullscreen', '--user-data-dir=' + os.environ['TEMP'] + r'\e1', 'https://example.com']); wait(12)
print('Edge full screen', state(), 'film', f._windows(), flush=True); subprocess.run(['taskkill', '/F', '/IM', 'msedge.exe'], capture_output=True); wait(4)
p = subprocess.Popen([edge, '--no-first-run', '--start-maximized', '--user-data-dir=' + os.environ['TEMP'] + r'\e2', 'https://example.com']); wait(12)
print('Edge maximized', state(), 'film', f._windows(), flush=True); subprocess.run(['taskkill', '/F', '/IM', 'msedge.exe'], capture_output=True)
