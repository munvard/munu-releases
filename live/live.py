"""A new person's first minutes with the public Munu, on a clean Windows: real installer, real server, real mouse.

Presses Munu's own buttons by their names, speaks through the test microphone (MUNU_FAKE_MIC_DIR) with a
Windows voice, types, and photographs every step. Writes live-out/steps.txt. usage: python live.py <Munu.exe>
"""
import ctypes, json, os, subprocess, sys, time
from pathlib import Path

import uiautomation as ui
from PIL import ImageGrab

EXE, OUT = sys.argv[1], Path("live-out")
OUT.mkdir(exist_ok=True)
HOME, MIC = Path(os.environ["RUNNER_TEMP"]) / "munu-live", Path(os.environ["RUNNER_TEMP"]) / "mic"
HOME.mkdir(exist_ok=True), MIC.mkdir(exist_ok=True)
T0, fails, shots = time.time(), 0, 0
ui.SetGlobalSearchTimeout(1)


def say(line):
    line = f"{time.time() - T0:6.1f}  {line}"
    print(line, flush=True)
    with open(OUT / "steps.txt", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def ok(good, what):
    global fails
    fails += not good
    say(("PASS " if good else "FAIL ") + what)
    return good


def shot(name):
    global shots
    shots += 1
    ImageGrab.grab(all_screens=True).convert("RGB").save(OUT / f"{shots:02}-{name}.jpg", quality=80)


def munu_pids():
    out = subprocess.run(["tasklist", "/fi", "imagename eq Munu.exe", "/fo", "csv", "/nh"], capture_output=True, text=True).stdout
    return {int(r.split('","')[1]) for r in out.splitlines() if r.startswith('"Munu')}


def tree(depth=14):
    """Every named thing Munu shows now: (control, type, name, value)."""
    pids, found = munu_pids(), []
    for top in ui.GetRootControl().GetChildren():
        if top.ProcessId in pids:
            for c, _ in ui.WalkControl(top, includeTop=True, maxDepth=depth):
                try:
                    if c.Name and not c.IsOffscreen:
                        found.append((c, c.ControlTypeName.replace("Control", ""), c.Name))
                except Exception:
                    pass
    return found


def words():
    seen, out = set(), []
    for _, kind, name in tree():
        if (kind, name) not in seen:
            seen.add((kind, name)), out.append(f"{kind}:{name}")
    return out


def look(name):
    shot(name)
    say(f"SEE {name}: " + " | ".join(words())[:1800])


def find(name, secs=20, kinds=("Button", "CheckBox", "RadioButton", "Edit", "ListItem", "TabItem", "Hyperlink")):
    end = time.time() + secs
    while time.time() < end:
        hits = [c for c, k, n in tree() if k in kinds and n.lower().startswith(name.lower())]
        if hits:
            return hits[0]
        time.sleep(0.4)


def press(name, secs=20):
    c = find(name, secs)
    if not ok(bool(c), f"the button '{name}' is there"):
        look("no-" + name.replace(" ", "-"))
        return False
    c.Click(simulateMove=True, waitTime=0.2)
    return True


def wait_words(*any_of, secs=60):
    t, end = time.time(), time.time() + secs
    while time.time() < end:
        all_ = " | ".join(words()).lower()
        for w in any_of:
            if w.lower() in all_:
                return w, time.time() - t
        time.sleep(0.4)
    return None, secs


def speak(name, text):
    """One wav, 16 kHz mono, dropped whole into the microphone's folder."""
    tmp = MIC.parent / f"{name}.wav"
    code = f"""Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer
$f=New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000,[System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,[System.Speech.AudioFormat.AudioChannel]::Mono)
$s.SetOutputToWaveFile('{tmp}',$f); $s.Speak('{text}'); $s.Dispose()"""
    r = subprocess.run(["powershell", "-NoProfile", "-Command", code], capture_output=True, text=True)
    if not tmp.exists():
        return ok(False, "a voice for the test: " + r.stderr[:200])
    os.replace(tmp, MIC / tmp.name)
    say(f"SPOKE {text}")


def tops():
    pids = munu_pids()
    return [(w.ProcessId, w.ClassName, w.Name) for w in ui.GetRootControl().GetChildren() if w.Name and w.ProcessId not in pids]


def first_act():
    """The card "Say one thing to me": wait until it listens, say it, and see the browser open."""
    t = time.time()
    hit, _ = wait_words("Talk now", "listening", "failed to initialize", secs=120)
    look("ready")
    ok(hit not in (None, "failed to initialize"), f"it is ready to listen {time.time() - t:.1f} s after the pages")
    before, t = set(tops()), time.time()
    if find("Talk now", 1):
        press("Talk now", 1)
        time.sleep(0.8)
    speak("command", "Find a pancake recipe on YouTube.")
    new = set()
    while time.time() - t < 60 and not new:
        time.sleep(0.5)
        new = {w for w in set(tops()) - before if any(x in w[2].lower() for x in ("youtube", "edge", "chrome", "firefox"))}
    ok(bool(new), f"the browser opened {time.time() - t:.1f} s after the words: {new}")
    for i in range(3):
        time.sleep(4)
        look(f"act-{i}")
    for b in ("Done", "Continue", "Start", "Finish", "Close", "Finish later", "Skip"):
        if find(b, 1, ("Button",)):
            press(b, 1)
            time.sleep(2)
            look("after-" + b.replace(" ", "-"))
            if not find("Finish", 1, ("Button",)):
                break


def typed(question, expect, name, secs=45, app=None):
    """Ctrl+Alt+Space from any app, the question, Enter, and the answer on the screen."""
    if app:
        subprocess.Popen([app])
        time.sleep(4)
    ui.SendKeys("{Ctrl}{Alt}{Space}", waitTime=1.0)
    box = find("", 5, ("Edit",))
    look(name + "-box")
    if not ok(bool(box), "the typing box opens with Ctrl+Alt+Space"):
        return
    had = set(words())
    ui.SendKeys(question, interval=0.02)
    ui.SendKeys("{Enter}")
    t = time.time()
    while time.time() - t < secs:
        time.sleep(0.5)
        new = [w for w in words() if w not in had and question[:12] not in w and len(w) > 9]
        if (expect and any(expect in w for w in new)) or (not expect and time.time() - t > secs - 1 and new):
            break
    ok(not expect or any(expect in w for w in new), f"'{question}': {time.time() - t:.1f} s, new on the screen: {new}")
    look(name)


def main():
    env = {**os.environ, "MUNU_HOME": str(HOME), "MUNU_FAKE_MIC_DIR": str(MIC)}
    subprocess.Popen([EXE], env=env, cwd=str(HOME))
    hit, s = wait_words("Try now", secs=60)
    ok(bool(hit), f"the first card is up after {s:.1f} s")
    look("first")
    if not press("Try now"):
        return
    for i in range(4):
        time.sleep(4)
        look(f"after-try-{i}")
    for step in range(9):  # through the pages, the way a person would: the big button of each
        now = " | ".join(words()).lower()
        if "youtube" in now:
            break
        if "microphone" in now or "say something" in now:
            speak(f"hello{step}", "Hello there, can you hear me now?")
            time.sleep(9)
            look(f"mic-{step}")
        for b in ("Yes", "Allow", "Continue", "Next", "Skip"):
            if find(b, 1):
                press(b, 2)
                break
        time.sleep(3)
        look(f"page-{step}")
    first_act()
    typed("What is 18.5 percent of 2,460?", "455", "calculator-free")
    typed("Show me how to make the text bigger in Notepad", None, "teach", secs=60, app="notepad.exe")
    for p in HOME.rglob("*.jsonl"):
        (OUT / p.name).write_bytes(p.read_bytes())


try:
    main()
except Exception as exc:
    import traceback

    ok(False, "the test itself broke: " + traceback.format_exc()[-900:])
    shot("broke")
say(f"{fails} failed")
