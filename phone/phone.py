"""A phone controls a computer: the real Munu for Android and the real Munu for Windows, both fresh, on one clean machine.

Pairs them by the 6-digit code, types one job on the phone, and checks the result on the file itself.
usage: python phone.py <Munu.exe> <phone.apk> <job>      writes live-out/steps.txt and pictures of both screens
"""
import hashlib, os, re, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "live"))
from live import HOME, OUT, find, look, munu, ok, press, run, say, shot, tree, wait_words, words
import ph
import uiautomation as ui
from ph import adb, attr, link, nodes, pfind, phone_up, plook, pshot, psentence, ptap, ptype, pwords, sh  # noqa: F401

EXE, APK, JOB = sys.argv[1], sys.argv[2], sys.argv[3]
ph.setup(ok, say, OUT)
PROOF = Path.home() / "MunuProof"
JOBS = {
    "folder": "What files are in my MunuProof folder?",
    "send": "Send me budget.xlsx from my MunuProof folder",
    "make": "Make a text file called trip.txt in my MunuProof folder with a packing list of five things, and send it to me",
    "calc": "Open Calculator on the computer and tell me what 18.5 percent of 2460 is",
    "pdf": "When is the museum in museum-guide.pdf open? The file is in my MunuProof folder",
    "tests": "Run the tests in the project folder inside my MunuProof folder and tell me the result",
    "photo": "Make a smaller JPG of harbour.png in my MunuProof folder and send it to me",
    "missing": "Send me invoice-2031.pdf from my MunuProof folder",
    "finger": "",
    "keys": "",
}


def computer_up():
    munu()
    wait_words("Try now", secs=60)
    press("Try now")
    time.sleep(8)
    look("after-try")
    for _ in range(8):
        now = " | ".join(words()).lower()
        if "youtube" in now:
            break
        for b in ("Yes", "Allow", "Continue", "Next", "Skip"):
            if find(b, 1):
                press(b, 2)
                break
        time.sleep(2)
    for b in ("Finish later", "Skip", "Close"):
        if find(b, 2, ("Button",)):
            press(b, 2)
            break
    time.sleep(3)
    look("first-run-left")
    munu()  # started again: Settings
    time.sleep(6)
    look("settings")
    if JOB in ("calc", "tests", "make"):  # what a person does who wants Munu to work on the computer
        press("Advanced")
        press("Permissions")
        for _ in range(12):
            box = find("Let Munu use the computer", 1, ("CheckBox", "Button"))
            page = box and box.GetTopLevelControl().BoundingRectangle
            if box and page.top + 120 < box.BoundingRectangle.ycenter() < page.bottom - 60:
                break
            ui.WheelDown(wheelTimes=4, waitTime=0.6)
        if ok(bool(box), "the switch 'Let Munu use the computer' is there"):
            t = box.GetPattern(ui.PatternId.TogglePattern)
            if not t or t.ToggleState != 1:
                box.Click(simulateMove=True, waitTime=1.5)
            for b in ("Allow", "Yes", "Turn on", "Continue"):
                if find(b, 0.5, ("Button",)):
                    press(b, 1)
                    break
            say(f"the switch is now {t.ToggleState if t else 'unknown'}")
        look("may-use")


KINDS = ("Button", "ListItem", "TabItem", "RadioButton", "CheckBox", "Hyperlink", "TreeItem")


def code():
    """The six digits and the address the computer shows."""
    for name, then in (("Devices", "Add a device"), ("Add a device", "Use a code instead"), ("Use a code instead", None)):
        for _ in range(3):  # the press can meet a window that is still opening
            c = find(name, 8, KINDS)
            if c:
                c.Click(simulateMove=True, waitTime=0.5)
                time.sleep(2)
            if c and (not then or find(then, 6, KINDS)):
                break
        say(f"{name}: {'pressed' if c else 'not there'}")
    look("code")
    all_ = " | ".join(n for _, _, n in tree(20))
    six = re.search(r"\b(\d{3})[ \u00a0\u2009]?(\d{3})\b", all_)
    at = re.search(r"\b(?:\d{1,3}\.){3}\d{1,3}(?::(\d+))?", all_)
    return (six[1] + six[2] if six else None), (at[1] if at and at[1] else "7177")


def pair():
    six, port = code()
    if not ok(bool(six), f"the computer shows a code (port {port})"):
        return False
    ph.type_code(six, f"10.0.2.2:{port}")
    for i in range(12):  # the computer may ask its person to allow the phone
        for b in ("Approve", "Allow", "Yes"):
            c = find(b, 0.5, ("Button",))
            if c:
                say(f"the computer asks: {c.Name}")
                c.Click(simulateMove=True, waitTime=0.3)
        hit = ptap("Allow all", secs=2, must=False)
        if hit:
            break
    look("paired")
    plook("paired")
    return ok(bool(hit), "paired: the phone asks what the computer may do")


def pulled(name):
    """The newest file of that kind on the phone's shared storage."""
    rows = sh("find /sdcard/Download /sdcard/Pictures /sdcard/Documents /sdcard/DCIM -type f 2>/dev/null").split("\n")
    say("PHONE files: " + " ; ".join(r.strip() for r in rows if r.strip())[:600])
    for r in rows:
        if re.search(name, r.strip(), re.I):
            to = OUT / ("got-" + Path(r.strip()).name)
            adb("pull", r.strip(), str(to))
            return to
    return None


def right(job, said):
    """(good, why): checked on the file or in the words, never on "done"."""
    low = said.lower()
    if job == "folder":
        need = ["budget", "museum-guide", "harbour"]  # the question is "what files": the project folder is extra
        return all(n in low for n in need), f"names {[n for n in [*need, 'project'] if n in low]}"
    if job == "calc":
        return "455.1" in said, "455.1 in the answer"
    if job == "pdf":
        need = all(x in said.replace(".", ":") for x in ("10:30", "9:15")) and ("17:45" in said or "5:45" in said)
        return need, "the true hours"
    if job == "tests":
        return bool(re.search(r"1 (test )?(failed|failure|fails|of)|one (test )?(failed|fails|failure)|uneven", low)), "one test fails, and it says so"
    if job == "missing":
        return bool(re.search(r"not (there|in|find|found)|no file|there.s no|there is no|couldn.t|can.t find|isn.t|doesn.t|does not|didn.t find|don.t see", low)), "it says the file is not there"
    f = pulled({"send": r"budget.*\.xlsx$", "make": r"trip.*\.txt$", "photo": r"\.jpe?g$"}[job])
    if not f or not f.exists():
        return False, "no file came to the phone"
    if job == "send":
        same = hashlib.sha256(f.read_bytes()).digest() == hashlib.sha256((PROOF / "budget.xlsx").read_bytes()).digest()
        return same, "the same bytes as on the computer"
    if job == "make":
        lines = [x for x in f.read_text("utf-8-sig", "replace").splitlines() if x.strip()]
        return len(lines) >= 5, f"{len(lines)} lines"
    from PIL import Image

    with Image.open(f) as p:
        return p.format == "JPEG" and f.stat().st_size < (PROOF / "harbour.png").stat().st_size, f"{p.format} {p.size} {f.stat().st_size // 1024} KB"


def job():
    link("settings/storage")
    ptap("Save received files to this phone")
    name = os.environ["COMPUTERNAME"]
    link("computers")
    plook("computers")
    ptap(name)
    ptap(f"Ask {name} anything")
    plook("ask")
    before = pwords()
    psentence(JOBS[JOB])
    pshot("typed")
    ptap("Send")
    t, last, still = time.time(), [], time.time()
    while time.time() - t < 240:
        time.sleep(3)
        ph.in_front()
        now = pwords()
        if now != last:
            last, still = now, time.time()
            say(f"PHONE {time.time() - t:.0f} s: " + " | ".join(w for w in now if w not in before)[:700])
        if time.time() - still > (20 if "Answered in" in " ".join(now) else 60):
            break
        for b in ("Allow", "Yes", "Approve", "Send", "Run"):
            c = find(b, 0.2, ("Button",))
            if c:
                say(f"ASKED on the computer: {c.Name}")
                c.Click(simulateMove=True, waitTime=0.3)
    said = " ".join(w for w in last if w not in before and JOBS[JOB] not in w)
    look("computer-after")
    plook("after")
    good, why = right(JOB, said)
    ok(good, f"JOB {JOB}: {why}, {still - t:.0f} s")


def mouse_on():
    """The computer's owner lets the phone click and work here: Munu, Devices, Mouse and keyboard."""
    for _ in range(12):
        box = find("Mouse and keyboard", 1, ("CheckBox", "Button"))
        page = box and box.GetTopLevelControl().BoundingRectangle
        if box and page.top + 120 < box.BoundingRectangle.ycenter() < page.bottom - 60:
            break  # really on the screen, not only in the list of names
        ui.WheelDown(wheelTimes=4, waitTime=0.6)
    if ok(bool(box), "the switch 'Mouse and keyboard' is there"):
        box.Click(simulateMove=True, waitTime=1)
        toggle = box.GetPattern(ui.PatternId.TogglePattern)
        say(f"the switch is now {toggle.ToggleState if toggle else 'unknown'}")


def finger():
    name = os.environ["COMPUTERNAME"]
    mouse_on()
    look("allowed")
    link("computers")
    ptap(name)
    ptap("Watch live", "Use it with your finger", secs=6)
    time.sleep(8)
    plook("live")
    look("live")
    a = ui.GetCursorPos()
    sh("input swipe 540 900 240 700 700")
    time.sleep(1.5)
    b = ui.GetCursorPos()
    plook("moved")
    ok(a != b, f"JOB finger: the pointer moved from {a} to {b}")


def keys():
    """The keyboard comes up 25 times on this slow phone: the message box must stand above it each time."""
    name = os.environ["COMPUTERNAME"]
    link("computers")
    ptap(name)
    ptap(f"Ask {name} anything")
    hidden = 0
    for i in range(25):
        b = ph.edit_box()
        if not b:
            say(f"keys {i}: no message box")
            sh("input keyevent 4")
            time.sleep(2)
            continue
        if i % 5 == 4:  # away and back: the second hole of the same page
            sh("input keyevent 3")
            time.sleep(1.5)
            sh("am start -n com.munetic.munu/.MainActivity")
            time.sleep(1)
        sh(f"input tap {(b[0] + b[2]) // 2} {(b[1] + b[3]) // 2}")
        time.sleep(5)
        up = "mInputShown=true" in sh("dumpsys input_method")
        c = ph.edit_box()
        if up and c and c[3] > 1700:
            hidden += 1
            say(f"keys {i}: HIDDEN under the keyboard {c}")
            pshot(f"hidden-{i}")
        elif i < 3:
            say(f"keys {i}: keyboard {up}, box {c}")
        if up:
            sh("input keyevent 4")
            time.sleep(1.5)
    ok(hidden == 0, f"JOB keys: hidden {hidden} of 25")


def main():
    subprocess.run([sys.executable, str(Path(__file__).with_name("proof.py")), "make", str(PROOF)], check=True)
    computer_up()
    phone_up(APK)
    if pair():
        if JOB in ("calc", "tests", "make"):
            mouse_on()
        {"finger": finger, "keys": keys}.get(JOB, job)()
    for p in HOME.rglob("*.jsonl"):
        (OUT / p.name).write_bytes(p.read_bytes())
    for p in HOME.rglob("*.log"):
        (OUT / ("log-" + p.name)).write_bytes(p.read_bytes())


run(main)
