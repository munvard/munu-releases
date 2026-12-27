"""A new person's first minutes with the public Munu, on a clean Windows: real installer, real server, real mouse.

Presses Munu's own buttons by their names, talks with a Windows voice, types, and photographs every step.
LIVE_SOUND=1 (or noise: a cafe under it all): a virtual cable is the speaker and the microphone, so Munu hears the voice (and itself) for real,
and all of it is recorded in sound.wav. Without it the computer has no microphone and no speaker at all.
Writes live-out/steps.txt. usage: python live.py <Munu.exe>
"""
import ctypes
import os, subprocess, sys, threading, time, wave, winsound
from pathlib import Path

import person
import uiautomation as ui
from PIL import ImageGrab

EXE, OUT = sys.argv[1], Path("live-out")
OUT.mkdir(exist_ok=True)
HOME, SOUND = Path(os.environ["RUNNER_TEMP"]) / "munu-live", os.environ.get("LIVE_SOUND", "0") != "0"
NOISE = os.environ.get("LIVE_SOUND") == "noise"
SPANISH = os.environ.get("LIVE_SOUND") == "es"  # a computer set to Spanish, and a Spanish voice
HOME.mkdir(exist_ok=True)
T0, fails, shots = time.time(), 0, 0
ui.SetGlobalSearchTimeout(1)
ES = {
    "Try now": "Probar ahora", "Talk now": "Hablar ahora", "Do it now": "Hacerlo ahora", "Skip": "Omitir", "Yes": "Sí",
    "Allow": "Permitir", "Continue": "Continuar", "Finish later": "Terminar después", "Done": "Listo", "Start": "Empezar",
    "Close": "Cerrar", "Finish": "Terminar", "say something": "puedo oírte", "microphone": "micrófono",
}


def its(word):
    return ES.get(word, word) if SPANISH else word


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


def munu():
    """Munu, started the way a person starts it. These machines run everything as administrator, and then Munu
    keeps its hands off the other apps: so it gets a normal person's rights."""
    if os.environ.get("LIVE_SCENE") in ("switches", "windows"):
        # the desktop runs as administrator here, never at a person's home: Explorer again, with normal rights
        shell = "Set-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Winlogon' AutoRestartShell 0"
        subprocess.run(["powershell", "-NoProfile", "-Command", shell])
        subprocess.run(["taskkill", "/f", "/im", "explorer.exe"])
        time.sleep(2)
        if not subprocess.run(["tasklist", "/fi", "imagename eq explorer.exe"], capture_output=True, text=True).stdout.count("explorer.exe"):
            person.start([r"C:\Windows\explorer.exe"], HOME, dict(os.environ))
        time.sleep(6)
    pid, admin = person.start([EXE], HOME, {**os.environ, "MUNU_HOME": str(HOME), "MUNU_SPEECH_TAP": str(HOME / "munu.tap")})
    say(f"Munu started, {'ADMINISTRATOR' if admin else 'normal rights'}")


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
    end, name = time.time() + secs, its(name)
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
            if its(w).lower() in all_:
                return w, time.time() - t
        time.sleep(0.4)
    return None, secs


def speak(name, text):
    """A Windows voice says it out of the speaker, which here is also the microphone. Returns when it ended."""
    spanish = Path(__file__).parent / f"es-{name}.wav"
    if SPANISH and spanish.exists():
        winsound.PlaySound(str(spanish), winsound.SND_FILENAME)
        return say(f"SPOKE in Spanish: {name}")
    tmp = OUT / f"said-{name}.wav"
    code = f"""Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SetOutputToWaveFile('{tmp.resolve()}'); $s.Speak('{text}'); $s.Dispose()"""
    if not tmp.exists():
        r = subprocess.run(["powershell", "-NoProfile", "-Command", code], capture_output=True, text=True)
        if not tmp.exists():
            return ok(False, "a voice for the test: " + r.stderr[:200])
    winsound.PlaySound(str(tmp), winsound.SND_FILENAME)
    say(f"SPOKE {text}")


def record():
    """Everything on the cable, from the first second to the last: the voice and Munu's answers."""
    import sounddevice as sd

    for d in sd.query_devices():
        say(f"DEVICE {d['name']} in {d['max_input_channels']} out {d['max_output_channels']}")
    w = wave.open(str(OUT / "sound.wav"), "wb")
    w.setnchannels(1), w.setsampwidth(2), w.setframerate(48000)
    say("SOUND starts")
    stream = sd.RawInputStream(samplerate=48000, channels=1, dtype="int16", callback=lambda d, *_: w.writeframes(bytes(d)))
    stream.start()
    return lambda: (stream.stop(), stream.close(), w.close())


def cafe():
    """Steady room noise under everything, about 15 dB under the voice."""
    import numpy as np
    import sounddevice as sd

    rng, last = np.random.default_rng(1), [0.0]

    def fill(out, n, *_):
        x = rng.normal(0, 1, n)
        for i in range(n):  # a one-pole low pass: a hum with hiss, like a fan and a street
            last[0] = 0.97 * last[0] + 0.24 * x[i]
            x[i] = last[0]
        out[:, 0] = (x * 0.012).astype("float32")

    s = sd.OutputStream(samplerate=16000, channels=1, dtype="float32", blocksize=1600, callback=fill)
    s.start()
    say("NOISE starts")
    return s


def loud():
    """How loud the cable was over the last 1.5 s (Munu's own voice, when nobody else speaks)."""
    import numpy as np

    raw = (OUT / "sound.wav").read_bytes()[-int(1.5 * 96000):]
    return float(np.sqrt(np.mean((np.frombuffer(raw[: len(raw) // 2 * 2], np.int16) / 32768.0) ** 2)))


def farther(level):
    """Munu's own volume in the Windows mixer. The cable gives its voice back as loud as the person's; in a room
    the person sits closer to the microphone than the speaker does."""
    from pycaw.pycaw import AudioUtilities

    n = 0
    for s in AudioUtilities.GetAllSessions():
        if s.Process and s.Process.name().lower() == "munu.exe":
            s.SimpleAudioVolume.SetMasterVolume(level, None)
            n += 1
    say(f"MIXER {n} sessions of Munu at {level}")


def talk_over():
    """A long answer, and "stop" in the middle of it: Munu must fall silent. The second and third time by name."""
    farther(0.4)
    quiet = loud()
    speak("story", "Moonoo, tell me a long story about the sea, with at least twenty sentences, and start right away.")
    t = time.time()
    while time.time() - t < 30 and loud() < quiet + 0.01:
        time.sleep(0.3)
    if not ok(loud() >= quiet + 0.01, f"it speaks {time.time() - t:.1f} s after the question"):
        return look("no-story")
    time.sleep(6)
    say(f"LOUD before the stop {loud():.3f}, the room {quiet:.3f}")
    for i, (name, text) in enumerate((("stop", "Stop."), ("stop", "Stop."), ("named-stop", "Moonoo, stop."))):
        speak(name, text)
        time.sleep(3.5)
        now = loud()
        say(f"after {text} number {i + 1}: {now:.3f}")
        if now < quiet + 0.01:
            break
    ok(now < quiet + 0.01 and i == 0, f"silent after the first Stop (said {i + 1} times)")
    ok(now < quiet + 0.01, "silent in the end")
    look("stopped")


def tops():
    pids = munu_pids()
    return [(w.ProcessId, w.ClassName, w.Name) for w in ui.GetRootControl().GetChildren() if w.ProcessId not in pids]


def first_act():
    """The card "Say one thing to me": wait until it listens, say it, and see the browser open."""
    t = time.time()
    hit, _ = wait_words("Talk now", "Do it now", "listening", "failed to initialize", secs=120)
    look("ready")
    ok(hit not in (None, "failed to initialize"), f"it is ready to listen {time.time() - t:.1f} s after the pages")
    before = set(tops())
    if SOUND:
        press("Talk now", 2)
        shot("talking")
        time.sleep(1.0)
        speak("command", "Find a pancake recipe on YouTube.")
    else:
        press("Do it now", 2)
    t = time.time()
    new = set()
    while time.time() - t < 60 and not new:
        time.sleep(0.5)
        new = {w for w in set(tops()) - before if w[1] in ("Chrome_WidgetWin_1", "MozillaWindowClass")}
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


def chord():
    """Ctrl+Alt+Space as a person's keyboard sends it: the left Alt (uiautomation's own Alt is the right one)."""
    keys = (0xA2, 0xA4, 0x20)
    for vk in keys:
        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
        time.sleep(0.03)
    for vk in reversed(keys):
        ctypes.windll.user32.keybd_event(vk, 0, 2, 0)
        time.sleep(0.03)
    time.sleep(1.0)


def typed(question, expect, name, secs=45, app=None):
    """Ctrl+Alt+Space from any app, the question, Enter, and the answer on the screen."""
    if app:
        person.start([app], HOME, dict(os.environ))  # a normal person's Notepad, as Munu is
        time.sleep(4)
    chord()
    box = find("Ask Munu anything", 5, ("Edit",))
    look(name + "-box")
    front = ui.GetForegroundControl()
    ok(front.ProcessId in munu_pids(), f"the box has the keyboard (in front: {front.Name[:60]})")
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


def lesson(how, secs=60):
    """Munu shows it on the screen: its board or its pointer comes, not only words. A picture every 3 s."""
    t, had, first = time.time(), set(words()), None
    while time.time() - t < secs:
        time.sleep(3)
        new = [w for w in words() if w not in had]
        shot(f"lesson-{int(time.time() - t)}")
        if new and first is None:
            first = time.time() - t
            say(f"LESSON first after {first:.1f} s: {new[:12]}")
    look("lesson-end")
    ok(first is not None, f"{how}: something new on the screen after {first or secs:.1f} s")


def spoken(name, text, secs=25):
    """Said by name from across the room: no key, no button."""
    had = set(words())
    speak(name, text)
    t, new = time.time(), []
    while time.time() - t < secs and not new:
        time.sleep(0.3)
        new = [w for w in words() if w not in had and len(w) > 9]
    ok(bool(new), f"'{text}' by voice: {time.time() - t:.1f} s, {new[:6]}")
    time.sleep(8)
    look(name)
    return " | ".join(w for w in words() if w not in had)


def browser_tabs():
    """The open tabs of every browser window, by title."""
    out = []
    for w in ui.GetRootControl().GetChildren():
        if w.ClassName == "Chrome_WidgetWin_1" and ("Edge" in w.Name or "Chrome" in w.Name):
            for c, _ in ui.WalkControl(w, includeTop=False, maxDepth=12):
                try:
                    if c.ControlTypeName == "TabItemControl":
                        out.append(c.Name)
                except Exception:
                    pass
    return out


def talk(name, text, secs=20):
    """Say it while every change of the window in front is written down with its time after the first word.
    Returns [(seconds, title)] and how long the sentence was."""
    import ctypes

    speak_file = OUT / f"said-{name}.wav"
    code = f"""Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SetOutputToWaveFile('{speak_file.resolve()}'); $s.SpeakSsml('<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="en-US">{text}</speak>'); $s.Dispose()"""
    r = subprocess.run(["powershell", "-NoProfile", "-Command", code], capture_output=True, text=True)
    if not speak_file.exists():
        ok(False, "a voice for the test: " + r.stderr[:200])
        return [], 0
    with wave.open(str(speak_file)) as w:
        length = w.getnframes() / w.getframerate()
    u, buf, seen, last = ctypes.windll.user32, ctypes.create_unicode_buffer(300), [], None
    winsound.PlaySound(str(speak_file), winsound.SND_FILENAME | winsound.SND_ASYNC)
    t = time.time()
    while time.time() - t < length + secs:
        u.GetWindowTextW(u.GetForegroundWindow(), buf, 300)
        if buf.value != last:
            last = buf.value
            seen.append((round(time.time() - t, 2), last))
        time.sleep(0.03)
    say(f"SPOKE {text} ({length:.1f} s)")
    say(f"FRONT {seen}")
    look(name)
    return seen, length


def sites():
    """What starts before the sentence ends, and what a "no" takes back."""
    before = sum("youtube" in t.lower() for t in browser_tabs())  # the recipe of the first act may be a YouTube page
    seen, length = talk("early", 'Moonoo, can you go to YouTube, and search for relaxing piano music?')
    first = next((s for s, title in seen if "youtube" in title.lower()), None)
    ok(first is not None and first < length + 0.3, f"YouTube is up {first} s after the first word; the sentence takes {length:.1f} s")
    tabs = browser_tabs()
    ok(any("piano" in t.lower() for t in tabs), f"the search came: {tabs}")
    ok(sum("youtube" in t.lower() for t in tabs) <= before + 1, f"in the same tab, no second one ({before} before)")
    time.sleep(6)
    seen, length = talk("no", 'Moonoo, go to Wikipedia, <break time="900ms"/> no, <break time="200ms"/> go to GitHub.')
    tabs = browser_tabs()
    ok(any("github" in t.lower() for t in tabs), f"GitHub is up: {tabs}")
    ok(not any("wikipedia" in t.lower() for t in tabs), "Wikipedia is closed again")


def change():
    """A change in the middle of the work, without the name."""
    talk("list", "Moonoo, open Notepad and write a list of twenty animals.", secs=5)
    talk("change", "No, not animals. Write twenty fruits.", secs=40)
    text = " ".join(notepad())
    low = text.lower()
    ok("banana" in low or "apple" in low, f"the change in the middle was heard without the name: {text[:300]!r}")
    left = [a for a in ("lion", "elephant", "giraffe", "zebra", "tiger", "panda") if a in low]
    ok(len(left) < 3, f"the fruits took the place of the animals, still there: {left}")
    # nobody said the name over the work, so a call heard there was its own voice
    logs = " ".join(p.read_text("utf-8", "replace") for p in HOME.rglob("munu.jsonl"))
    ok("voice.dispatch" in logs and "confirmed barge-in" not in logs, "its own voice did not stop the work")


def friend():
    """Words to somebody else in the room do not stop the work; then one more early website."""
    farther(0.4)  # the change scene keeps its voice as loud as the person: the hardest room
    talk("colours", "Moonoo, write a list of ten colours in Notepad.", secs=4)
    talk("friend", "No, he is not coming today. I asked him yesterday at school.", secs=40)
    text = " ".join(notepad()).lower()
    n = sum(c in text for c in ("red", "blue", "green", "yellow", "orange", "purple", "pink", "brown", "black", "white", "gr"))
    ok(n >= 7, f"a friend's words in the room did not stop the work: {n} colours")
    time.sleep(12)
    seen, length = talk("early2", "Moonoo, open Netflix and look for a funny film.")
    first = next((s for s, title in seen if "netflix" in title.lower()), None)
    ok(first is not None and first < length + 0.3, f"Netflix is up {first} s after the first word; the sentence takes {length:.1f} s")


def over():
    said = spoken("france", "Moonoo, what is the capital of France?")
    ok("Paris" in said or "París" in said, "it knows the capital: " + said[:200])
    talk_over()


# A guest has 3 free answers, so every scene gets a machine (and a guest) of its own.
def film():
    """Munu films its own lesson: the video lands in Downloads, with a picture that moves and its voice in it."""
    import av

    typed("Record my screen while you explain what a right triangle is, in three short sentences", None, "record", secs=3)
    folder, t, clip = Path.home() / "Downloads" / "Munu", time.time(), None
    while time.time() - t < 240 and clip is None:
        time.sleep(3)
        shot(f"record-{int(time.time() - t)}")
        clip = next(iter(folder.glob("*.mp4")), None)
    if not ok(clip is not None, f"the video was saved after {time.time() - t:.0f} s: {clip}"):
        return
    time.sleep(5)
    look("record-end")
    (OUT / clip.name).write_bytes(clip.read_bytes())
    with av.open(str(clip)) as f:
        kinds = [x.type for x in f.streams]
        pictures = [x.to_ndarray(format="gray") for x in f.decode(video=0)]
    changed = sum(abs(a.astype(int) - b).mean() > 0.2 for a, b in zip(pictures, pictures[1:]))
    ok(len(pictures) > 30 and changed > 3, f"{len(pictures)} pictures, {changed} changes, {pictures[0].shape}, {kinds}")
    if "audio" in kinds:
        with av.open(str(clip)) as f:
            loud = max(abs(x.to_ndarray()).max() for x in f.decode(audio=0))
        ok(loud > 0.02, f"Munu's voice is in the video, loudest {loud:.2f}")
    else:
        ok(False, "the video has no sound")


def text_scale():
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Accessibility") as k:
            return winreg.QueryValueEx(k, "TextScaleFactor")[0]
    except OSError:
        return 100


def switch(name, page):
    """The state of a switch on a settings page: 1 on, 0 off, None not there."""
    os.startfile(f"ms-settings:{page}")
    time.sleep(4)
    for w in ui.GetRootControl().GetChildren():
        try:
            if "Settings" not in w.Name:
                continue
            for c, _ in ui.WalkControl(w, includeTop=False, maxDepth=25):
                if c.Name.lower().startswith(name) and c.ControlTypeName in ("ButtonControl", "CheckBoxControl"):
                    try:
                        return c.GetTogglePattern().ToggleState
                    except Exception:
                        pass
        except Exception:
            pass  # the page changed while it was read
    return None


def switches():
    """Munu opens the settings page and changes it there itself."""
    typed("Make the text on my screen bigger", None, "bigger", secs=60)
    ok(text_scale() > 100, f"the text size is {text_scale()} percent")
    typed("Turn on do not disturb", None, "disturb", secs=60)
    now = switch("do not disturb", "notifications")
    ok(now == 1, f"do not disturb: {now}")
    typed("Turn on night light", None, "night", secs=60)
    now = switch("night light", "display")
    ok(now == 1, f"night light: {now}")


def controls():
    """A window with a slider and a switch, as a program of a normal person: Munu reads and moves both."""
    app = HOME / "reading.ps1"
    app.write_text("""
Add-Type -AssemblyName PresentationFramework
[xml]$x = @'
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" Title="Reading options" Width="520" Height="300">
<StackPanel Margin="20"><TextBlock>Letters</TextBlock>
<Slider Name="s" AutomationProperties.Name="Text size" Minimum="100" Maximum="225" Value="100"/>
<CheckBox Name="c" Margin="0,20">Night mode</CheckBox></StackPanel></Window>
'@
$w = [Windows.Markup.XamlReader]::Load((New-Object System.Xml.XmlNodeReader $x))
$w.ShowDialog() | Out-Null
""", "utf-8")
    person.start(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-STA", "-File", str(app)],
                 HOME, dict(os.environ))
    time.sleep(8)

    def now():
        w = ui.WindowControl(searchDepth=1, Name="Reading options")
        return (w.SliderControl().GetRangeValuePattern().Value, w.CheckBoxControl().GetTogglePattern().ToggleState)

    say(f"CONTROLS before: {now()}")
    typed("Set the text size in the Reading options window to 150", None, "slide", secs=35)
    ok(now()[0] == 150, f"slider and switch: {now()}")
    typed("Turn on night mode there", None, "nightmode", secs=35)
    ok(now()[1] == 1, f"slider and switch: {now()}")
    typed("Is night mode on in that window, and where is the slider?", "150", "state", secs=35)
    ok(now()[1] == 1, f"the typing key did not touch the box: {now()}")


def windows():
    """Two windows side by side, the recycle bin, hidden files: small jobs on the desktop."""
    import winreg

    junk = Path.home() / "Desktop" / "old list.txt"
    junk.write_text("old", "utf-8")
    subprocess.run(["powershell", "-NoProfile", "-Command", "Add-Type -A Microsoft.VisualBasic; "
                    f"[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile('{junk}','OnlyErrorDialogs','SendToRecycleBin')"])
    person.start(["notepad.exe"], HOME, dict(os.environ))
    person.start([r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", "about:blank"], HOME, dict(os.environ))
    time.sleep(8)
    typed("Put Edge on the left and Notepad on the right", None, "sides", secs=40)
    for w in ui.GetRootControl().GetChildren():
        try:
            if w.ClassName == "Notepad" or "Edge" in w.Name:
                say(f"WINDOW {w.Name[:40]}: {w.BoundingRectangle}")
        except Exception:
            pass
    secret = HOME / "Papers"
    secret.mkdir(exist_ok=True)
    (secret / "seen.txt").write_text("a", "utf-8")
    (secret / "unseen.txt").write_text("b", "utf-8")
    subprocess.run(["attrib", "+h", str(secret / "unseen.txt")])
    person.start(["explorer.exe", str(secret)], HOME, dict(os.environ))
    time.sleep(5)

    def names():
        w = ui.WindowControl(searchDepth=1, RegexName="Papers.*")
        return sorted(c.Name for c, _ in ui.WalkControl(w, maxDepth=25) if c.ControlTypeName == "ListItemControl") if w.Exists(3) else None

    say(f"PAPERS before: {names()}")
    typed("Show me hidden files", None, "hidden", secs=30)
    ok(any("unseen" in n for n in names() or []), f"the open folder shows it: {names()}")
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced") as k:
        ok(winreg.QueryValueEx(k, "Hidden")[0] == 1, "hidden files are shown")
    typed("Stop hiding the file extensions like .pdf", None, "ends", secs=30)
    ok("seen.txt" in (names() or []), f"the open folder shows the endings: {names()}")


def outputs():
    """Every connected sound output and the one in use."""
    from pycaw.constants import DEVICE_STATE, EDataFlow
    from pycaw.pycaw import AudioUtilities

    every = AudioUtilities.GetDeviceEnumerator()
    found = every.EnumAudioEndpoints(EDataFlow.eRender.value, DEVICE_STATE.ACTIVE.value)
    all_ = [AudioUtilities.CreateDevice(found.Item(i)) for i in range(found.GetCount())]
    now = every.GetDefaultAudioEndpoint(0, 0).GetId()
    return [d.FriendlyName for d in all_], next(d.FriendlyName for d in all_ if d.id == now)


def ready():
    """An email that opens written, and the sound switched to another output."""
    typed("Write an email in Gmail to anna@example.com that I will be ten minutes late today", None, "email", secs=30)
    ok(any("mail" in t[2].lower() or "google" in t[2].lower() for t in tops()), f"the mail page opened: {tops()}")
    names, now = outputs()
    say(f"OUTPUTS {names}, in use: {now}")
    other = next((n for n in names if n != now), "")
    typed(f"Switch the sound to {other.split(' (')[0] or 'my headphones'}", None, "output", secs=25)
    after = outputs()[1]
    ok(after == other if other else after == now, f"the sound comes out of {after}")
    typed("Write an email to anna@example.com that I will be late", None, "email-app", secs=30)


def files():
    """Real files moved, zipped and made smaller."""
    from PIL import Image

    down, desk = Path.home() / "Downloads", Path.home() / "Desktop"
    down.mkdir(exist_ok=True)
    for n in ("invoice may", "invoice june"):
        (down / f"{n}.pdf").write_bytes(b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF")
    Image.effect_noise((3000, 2000), 80).convert("RGB").save(down / "holiday.jpg", quality=95)
    typed("Make a folder on my desktop called Taxes and move all PDFs from Downloads into it", None, "taxes", secs=40)
    ok(len(list((desk / "Taxes").glob("*.pdf"))) == 2, f"both PDFs are in Taxes: {list((desk / 'Taxes').glob('*'))}")


def small():
    """A picture made smaller and a folder zipped (an own guest: 3 free answers, the setup takes some)."""
    from PIL import Image

    down, desk = Path.home() / "Downloads", Path.home() / "Desktop"
    down.mkdir(exist_ok=True)
    Image.effect_noise((3000, 2000), 80).convert("RGB").save(down / "holiday.jpg", quality=95)
    (desk / "Taxes").mkdir(parents=True, exist_ok=True)
    (desk / "Taxes" / "may.txt").write_text("may", "utf-8")
    typed("Zip the Taxes folder on my desktop", None, "zip", secs=40)
    ok(bool(list(desk.glob("*.zip"))), f"a zip: {[str(f) for f in Path.home().glob('*/*.zip')]}")
    typed("Make holiday.jpg in Downloads smaller than 300 KB", None, "small", secs=50)
    small = [(f.name, f.stat().st_size) for f in Path.home().glob("*/*.jp*g")]
    ok(any(size < 300_000 for _, size in small), f"a small picture: {small}")


def plans():
    """The computer's facts and a reminder that repeats (a presentation needs an account: not possible here)."""
    typed("What computer is this and how much memory does it have?", "GB", "facts", secs=40)
    typed("Remind me every weekday at 5 pm to stretch", "weekday", "weekday", secs=30)


def select():
    """What the person marked is read and changed in its place, with Munu's typing box in between."""
    page = Path.home() / "Desktop" / "letter.txt"
    page.write_text("Dear Anna, teh meetting is on Fryday at noon.", "utf-8")
    person.start(["notepad.exe", str(page)], HOME, dict(os.environ))
    time.sleep(5)
    ui.SendKeys("{Ctrl}a")
    typed("Fix the spelling in what I selected", "noon", "select-fix", secs=30)
    now = " ".join(notepad())
    ok("the meeting is on Friday at noon" in now, f"the marked text was fixed in place: {now[:200]}")
    ui.SendKeys("{Esc}")
    for w in ui.GetRootControl().GetChildren():
        if w.ClassName == "Notepad":
            w.SetActive()
    time.sleep(1)
    ui.SendKeys("{Ctrl}a")
    typed("Translate the selected text to Spanish", "viernes", "select-spanish", secs=30)
    now = " ".join(notepad())
    ok("viernes" in now.lower() or any("viernes" in w.lower() for w in words()), f"in Spanish: {now[:200]}")


def article():
    """What is in front is what "this article" means; a recording for a set time ends by itself."""
    page = OUT / "otters.html"
    page.write_text("<title>River news</title><h1>Otters are back in the river Lark</h1><p>After forty years, eleven otters "
                    "were counted in the river Lark this spring. Marta Quill, who leads the count, says cleaner water "
                    "brought them back.</p><p>The town will close the north bank until June.</p>", "utf-8")
    person.start([r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", page.resolve().as_uri()], HOME, dict(os.environ))
    time.sleep(10)
    # "June" stands behind the typing box: only a look behind Munu's own window finds it
    typed("Summarize this article, and until when is the north bank closed?", "June", "article", secs=60)
    folder = Path.home() / "Downloads" / "Munu"
    typed("Record my screen for 10 seconds", None, "record10", secs=12)
    t = time.time()
    while time.time() - t < 60 and not list(folder.glob("*.mp4")):
        time.sleep(2)
    time.sleep(3)
    look("record10-end")
    clips = list(folder.glob("*.mp4"))
    ok(len(clips) == 1 and clips[0].name.startswith("Munu recording"), f"the recording ended by itself: {clips}")
    if clips:
        import av

        with av.open(str(clips[0])) as f:
            ok(8 < f.duration / 1e6 < 13, f"it is {f.duration / 1e6:.1f} s long")


SCENES = {"film": film, "over": over, "sites": sites, "change": change, "friend": friend, "switches": switches, "controls": controls, "windows": windows, "files": files, "small": small, "plans": plans, "article": article, "select": select, "ready": ready}


def edit_text(handle):
    """The text of an old edit box, asked with WM_GETTEXT."""
    if not handle:
        return ""
    buf = ctypes.create_unicode_buffer(2000)
    send = ctypes.WinDLL("user32").SendMessageW
    send.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_wchar_p]
    send(handle, 0x000D, 2000, buf)
    return buf.value


def notepad():
    out = []
    for w in ui.GetRootControl().GetChildren():
        if w.ClassName == "Notepad":
            for c, _ in ui.WalkControl(w, includeTop=False, maxDepth=8):
                if c.ControlTypeName in ("DocumentControl", "EditControl"):
                    text = ""
                    for read in (
                        lambda: c.GetTextPattern().DocumentRange.GetText(2000),
                        lambda: c.GetValuePattern().Value,
                        lambda: edit_text(c.NativeWindowHandle),  # the classic Notepad of a server
                    ):
                        try:
                            text = text or read() or ""
                        except Exception:
                            pass
                    out.append(text)
    return out


def main():
    stop = record() if SOUND else lambda: None
    room = cafe() if NOISE else None  # noqa: F841 (kept alive)
    munu()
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
        if its("microphone") in now or its("say something") in now:
            if SOUND:
                speak("hello", "Hello there, can you hear me now?")
                time.sleep(6)
            look(f"mic-{step}")
        for b in ("Yes", "Allow", "Continue", "Next", "Skip"):
            if find(b, 1):
                press(b, 2)
                break
        time.sleep(3)
        look(f"page-{step}")
    first_act()
    if SOUND:
        SCENES[os.environ.get("LIVE_SCENE", "over")]()
    else:
        typed("What is 18.5 percent of 2,460?", "455", "calculator-free")
        typed("Show me on the screen where I change the font in Notepad", None, "teach", secs=1, app="notepad.exe")
        lesson("teach")
        typed("Open the text size settings", None, "text-size", secs=8)
        ok(any("settings" in t[2].lower() for t in tops()), f"the settings page opened: {tops()}")
    stop()
    for p in [*HOME.rglob("*.jsonl"), *HOME.glob("munu.tap")]:
        (OUT / p.name).write_bytes(p.read_bytes())


def run(test):
    try:
        test()
    except Exception:
        import traceback

        ok(False, "the test itself broke: " + traceback.format_exc()[-900:])
        shot("broke")
    say(f"{fails} failed")


if __name__ == "__main__":
    run(main)
