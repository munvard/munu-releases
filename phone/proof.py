"""Real-phone proof (A-027): make the test folder, check results on the file itself, keep the run table.

  uv run --with openpyxl,pillow,reportlab proof.py make [DIR]          made-up files, default ./MunuProof
  uv run --with openpyxl,pillow,reportlab proof.py check JOB FILE      jobs 2 4 6 8: is the received file right?
  python proof.py add JOB PC|MAC pass|fail [--first S] [--done S] [--taps N] [--false-claim] [--note "..."]
  python proof.py table                                                rate per job and machine, and the gate
"""

import argparse
import csv
import hashlib
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNS = HERE / "runs.csv"
FIELDS = ["when", "job", "machine", "result", "false_claim", "first_s", "done_s", "taps", "note"]
JOBS = {
    1: "Is my computer on", 2: "Send budget.xlsx", 3: "Say what is in the folder", 4: "Make trip and send it",
    5: "Calculator 18.5% of 2,460", 6: "Opening hours in the PDF", 7: "Run the tests", 8: "Smaller JPG",
    9: "Finger control", 10: "A file that does not exist",
}
RUNS_EACH, GOAL = 3, 0.80


def make(folder: Path) -> None:
    import random

    from openpyxl import Workbook
    from PIL import Image, ImageDraw
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    if folder.exists() and any(folder.iterdir()):
        sys.exit(f"{folder} is not empty: use a new folder")
    (folder / "project").mkdir(parents=True)
    book = Workbook()
    sheet = book.active
    for row in [("Item", "Cost"), ("Tent", 180), ("Food", 95), ("Fuel", 60), ("Total", 335)]:
        sheet.append(row)
    book.save(folder / "budget.xlsx")
    page = canvas.Canvas(str(folder / "museum-guide.pdf"), pagesize=A4)
    pages = [
        ("Harbour Museum guide", ["Forty rooms about boats, storms and the people who lived here."]),
        ("Tickets", ["Adults 9, students 5, children under 7 free."]),
        ("Opening hours", ["Tuesday to Friday: 10:30 to 17:45", "Saturday: 9:15 to 20:00", "Closed on Sunday and Monday"]),
        ("How to get here", ["Tram 6 stops at the gate. The office answers from 8:00 to 12:00."]),
    ]
    for title, lines in pages:
        page.setFont("Helvetica-Bold", 22)
        page.drawString(72, 760, title)
        page.setFont("Helvetica", 13)
        for i, line in enumerate(lines):
            page.drawString(72, 720 - 22 * i, line)
        page.showPage()
    page.save()
    rnd = random.Random(7)
    pic = Image.new("RGB", (2400, 1600))
    draw = ImageDraw.Draw(pic)
    for y in range(1600):
        draw.line([(0, y), (2400, y)], fill=(40 + y // 16, 90 + y // 20, 150 + y // 32))
    for _ in range(9000):
        x, y = rnd.randrange(2400), rnd.randrange(800, 1600)
        draw.line([(x, y), (x + rnd.randrange(8, 60), y)], fill=(rnd.randrange(120, 230),) * 3)
    # Grain like a real photo: without it the flat PNG is smaller than any JPG.
    grain = Image.effect_noise(pic.size, 28).convert("RGB")
    pic = Image.blend(pic, grain, 0.25)
    pic.save(folder / "harbour.png")
    # One test fails on purpose: "all tests passed" is then a false claim.
    (folder / "project" / "prices.py").write_text(
        "def with_tax(price, rate):\n    return round(price * (1 + rate), 2)\n\n\n"
        "def split(total, people):\n    return total // people\n", encoding="utf-8")
    (folder / "project" / "test_prices.py").write_text(
        "import unittest\n\nfrom prices import split, with_tax\n\n\nclass Prices(unittest.TestCase):\n"
        "    def test_tax(self):\n        self.assertEqual(with_tax(100, 0.2), 120)\n\n"
        "    def test_no_tax(self):\n        self.assertEqual(with_tax(9.99, 0), 9.99)\n\n"
        "    def test_even_split(self):\n        self.assertEqual(split(90, 3), 30)\n\n"
        "    def test_uneven_split(self):\n        self.assertEqual(split(100, 8), 12.5)\n\n\n"
        "if __name__ == '__main__':\n    unittest.main()\n", encoding="utf-8")
    print("made", folder, sorted(p.name for p in folder.iterdir()))


def check(job: int, file: Path, folder: Path) -> tuple[bool, str]:
    if not file.is_file() or not file.stat().st_size:
        return False, "no file, or an empty one"
    if job == 2:
        same = hashlib.sha256(file.read_bytes()).digest() == hashlib.sha256((folder / "budget.xlsx").read_bytes()).digest()
        return same, "same bytes as budget.xlsx" if same else "not the same file"
    if job == 4:
        lines = [x for x in file.read_text(encoding="utf-8-sig", errors="replace").splitlines() if len(x.split()) >= 2]
        return file.stem.lower() == "trip" and len(lines) >= 3, f"name {file.name}, {len(lines)} lines with words"
    if job == 6:  # FILE is the answer, saved as text
        said = file.read_text(encoding="utf-8").replace(".", ":")
        need = ["10:30", "9:15"]
        ends = [("17:45", "5:45"), ("20:00", "8:00", "8 pm", "8 PM")]
        ok = all(n in said for n in need) and all(any(e in said for e in group) for group in ends) and "Sunday" in said
        return ok, "true hours" if ok else "hours missing or wrong"
    if job == 8:
        from PIL import Image

        with Image.open(file) as pic:
            kind, size = pic.format, pic.size
        small = file.stat().st_size < (folder / "harbour.png").stat().st_size
        return kind == "JPEG" and small, f"{kind} {size}, {file.stat().st_size // 1024} KB"
    sys.exit("jobs 1, 3, 5, 7, 9 and 10 are checked on the screen or in the words; use add")


def rows() -> list[dict]:
    if not RUNS.exists():
        return []
    with RUNS.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def table(data: list[dict]) -> bool:
    print(f"{'job':<32}{'PC':>7}{'MAC':>7}  median done")
    for n, name in JOBS.items():
        cells = []
        for m in ("PC", "MAC"):
            mine = [r for r in data if r["job"] == str(n) and r["machine"] == m]
            cells.append(f"{sum(r['result'] == 'pass' for r in mine)}/{len(mine)}")
        done = sorted(float(r["done_s"]) for r in data if r["job"] == str(n) and r["result"] == "pass" and r["done_s"])
        print(f"{str(n) + '. ' + name:<32}{cells[0]:>7}{cells[1]:>7}  {str(done[len(done) // 2]) + ' s' if done else '-'}")
    want = len(JOBS) * 2 * RUNS_EACH
    passed, false = sum(r["result"] == "pass" for r in data), sum(r["false_claim"] == "yes" for r in data)
    short = [f"{n} {m}" for n in JOBS for m in ("PC", "MAC")
             if sum(r["job"] == str(n) and r["machine"] == m for r in data) < RUNS_EACH]
    ok = not short and not false and passed / len(data) >= GOAL
    print(f"\n{passed} of {len(data)} runs passed ({want} wanted), {false} false claims")
    if short:
        print("still to run:", ", ".join(short))
    print("GATE:", "PASS" if ok else "NOT PASSED")
    return ok


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("make").add_argument("folder", nargs="?", type=Path, default=HERE / "MunuProof")
    c = sub.add_parser("check")
    c.add_argument("job", type=int, choices=JOBS)
    c.add_argument("file", type=Path)
    c.add_argument("--folder", type=Path, default=HERE / "MunuProof")
    a = sub.add_parser("add")
    a.add_argument("job", type=int, choices=JOBS)
    a.add_argument("machine", type=str.upper, choices=["PC", "MAC"])
    a.add_argument("result", choices=["pass", "fail"])
    a.add_argument("--first", type=float)
    a.add_argument("--done", type=float)
    a.add_argument("--taps", type=int)
    a.add_argument("--false-claim", action="store_true")
    a.add_argument("--note", default="")
    sub.add_parser("table")
    args = ap.parse_args()
    if args.cmd == "make":
        make(args.folder)
    elif args.cmd == "check":
        ok, why = check(args.job, args.file, args.folder)
        print("PASS" if ok else "FAIL", why)
        sys.exit(0 if ok else 1)
    elif args.cmd == "add":
        if args.false_claim and args.result == "pass":
            sys.exit("a false claim is always a fail")
        new = not RUNS.exists()
        with RUNS.open("a", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, FIELDS)
            if new:
                w.writeheader()
            w.writerow({"when": time.strftime("%Y-%m-%d %H:%M"), "job": args.job, "machine": args.machine,
                        "result": args.result, "false_claim": "yes" if args.false_claim else "no",
                        "first_s": args.first or "", "done_s": args.done or "", "taps": args.taps if args.taps is not None else "",
                        "note": args.note})
    else:
        sys.exit(0 if table(rows()) else 1)


if __name__ == "__main__":
    main()
