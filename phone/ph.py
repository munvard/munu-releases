"""The phone half: Munu for Android on an emulator, driven by the words on its screen."""
import html, os, re, subprocess, time
from pathlib import Path

ADB, PKG = str(Path(os.environ["ANDROID_HOME"]) / "platform-tools" / "adb.exe"), "com.munetic.munu"
ok = say = OUT = None
shots = 0


def setup(ok_, say_, out):
    global ok, say, OUT
    ok, say, OUT = ok_, say_, Path(out)


def adb(*a, raw=False):
    r = subprocess.run([ADB, *a], capture_output=True)
    return r.stdout if raw else r.stdout.decode("utf8", "replace")


def sh(c):
    return adb("shell", c)


def nodes():
    for _ in range(4):  # a slow phone is not idle at once, and then there is no picture of its words
        x = sh("rm -f /sdcard/u.xml; uiautomator dump /sdcard/u.xml >/dev/null; cat /sdcard/u.xml")
        if "<node" in x:
            break
        time.sleep(1)
    return re.findall(r"<node [^>]*?>", x)


def attr(n, k):
    m = re.search(rf""" {k}=(?:"([^"]*)"|'([^']*)')""", n)  # words with a " in them stand between single quotes
    return html.unescape(m[1] or m[2] or "") if m else ""


def pwords():
    out = []
    for n in nodes():
        for k in ("text", "content-desc"):
            v = attr(n, k)
            if v and v not in out:
                out.append(v)
    return out


def pshot(name):
    global shots
    shots += 1
    (OUT / f"p{shots:02}-{name}.png").write_bytes(adb("exec-out", "screencap", "-p", raw=True))


def plook(name):
    pshot(name)
    say(f"PHONE {name}: " + " | ".join(pwords())[:1500])


def pfind(*labels, secs=60):
    end = time.time() + secs
    while True:
        all_ = nodes()
        for label in labels:
            for exact in (True, False):
                for n in all_:
                    for k in ("text", "content-desc", "hint"):
                        v = attr(n, k)
                        if (v == label) if exact else (v and label.lower() in v.lower()):
                            a, b, c, d = map(int, re.findall(r"\d+", attr(n, "bounds")))
                            return label, (a + c) // 2, (b + d) // 2
        if time.time() > end:
            return None


def ptap(*labels, secs=60, must=True):
    p = pfind(*labels, secs=secs)
    if must:
        ok(bool(p), f"the phone shows {labels}")
    if not p:
        if must:
            plook("no-" + re.sub(r"\W+", "-", labels[0])[:20])
        return None
    sh(f"input tap {p[1]} {p[2]}")
    time.sleep(1.5)
    return p[0]


def ptype(text):
    sh("input text '" + text.replace("'", "").replace(" ", "%s") + "'")
    time.sleep(1)


def psentence(text, step=12):
    """A long text in small pieces: this phone is slow, and it drops the keys of one that comes too fast."""
    done = 0
    while done < len(text):
        ptype(text[done : done + step])
        for _ in range(20):
            shown = max((os.path.commonprefix([attr(n, "text"), text]) for n in nodes()), key=len, default="")
            if len(shown.rstrip()) >= len(text[: done + step].rstrip()):
                break
            time.sleep(1)
        if len(shown) <= max(done, 2):
            return ok(False, f"the phone types on after {shown!r}")
        done = len(shown)
    return ok(True, "the whole sentence is typed")


def link(route):
    sh(f"am start -a android.intent.action.VIEW -d 'munu://{route}' {PKG}")
    time.sleep(4)


def online():
    """The phone's network reaches the internet (Android checked it itself). Off and on again helps one that does not."""
    for turn in range(4):
        for _ in range(15):
            if "IS_VALIDATED" in sh("dumpsys connectivity | grep -E 'NetworkAgentInfo.*CONNECTED'"):
                return ok(True, f"the phone is online (try {turn + 1})")
            time.sleep(2)
        sh("svc wifi disable; svc data disable; sleep 3; svc wifi enable; svc data enable")
    return ok(False, "the phone is online")


def in_front():
    """Munu is the app on the screen; brought back when something else is (said in the log: why it left matters)."""
    top = sh("dumpsys activity activities | grep -m1 topResumedActivity").strip()
    if PKG in top:
        return
    say(f"PHONE Munu is not in front: {top[:160]}")
    say("PHONE last crash: " + sh("logcat -b crash -d -t 40")[-1500:])
    pshot("not-in-front")
    sh(f"am start -n {PKG}/.MainActivity")
    time.sleep(6)


def phone_up(APK):
    """The phone is started by the workflow; wait for it, install Munu, open it and pass the first pages."""
    t = time.time()
    while time.time() - t < 600 and sh("getprop sys.boot_completed").strip() != "1":
        time.sleep(4)
    say(f"PHONE up after {time.time() - t:.0f} s more")
    time.sleep(15)
    out = adb("install", "-r", "-g", APK)
    ok("Success" in out, "Munu for Android installs: " + out.strip()[-120:])
    sh(f"pm revoke {PKG} android.permission.CAMERA")  # no camera here: the code is typed
    for k in ("window_animation_scale", "transition_animation_scale", "animator_duration_scale"):
        sh(f"settings put global {k} 0")
    sh("settings put global hide_error_dialogs 1")  # "Messages isn't responding" lay over the app on a slow machine
    online()
    sh(f"am start -n {PKG}/.MainActivity")
    time.sleep(12)
    plook("first")
    for label in ("I already use Munu on my computer", "Scan the code on my computer", "I agree"):
        ptap(label, secs=90)
    ptap("Don’t allow", "Don't allow", secs=8, must=False)  # the camera question
    ptap("Connect my computer", "Type the code instead", secs=60, must=False)
    plook("ready-to-pair")


def boxes():
    return [n for n in nodes() if attr(n, "class").endswith("EditText")]


def edit_box():
    """Where the first text box stands: left, top, right, bottom."""
    b = boxes()
    return list(map(int, re.findall(r"\d+", attr(b[0], "bounds")))) if b else None


def type_code(six, address):
    """No camera and no account: the code and the address the computer shows."""
    ptap("Type the code instead", must=False, secs=20)
    ptap("Type the computer's address instead")
    for i, text in enumerate((six, address)):
        for _ in range(20):
            b = boxes()
            if len(b) == 2:
                break
            time.sleep(1.5)
        if ok(len(b) > i, f"field {i + 1} is there"):
            x = list(map(int, re.findall(r"\d+", attr(b[i], "bounds"))))
            for again in range(3):  # a slow phone can lose the first keys
                in_front()
                sh(f"input tap {(x[0] + x[2]) // 2} {(x[1] + x[3]) // 2}")
                time.sleep(1.5)
                if again:
                    sh("input keyevent KEYCODE_MOVE_END " + "KEYCODE_DEL " * 24)
                ptype(text)
                time.sleep(1.5)
                now = boxes()
                if len(now) > i and re.sub(r"\s", "", attr(now[i], "text")) == text:
                    break
    plook("pair-typed")
    ptap("Pair")
