"""Records the walk-through video docs/demo/mvp_demo.mp4 from the running app.

    scripts/demo.sh --hub          # terminal 1
    scripts/demo.sh worker         # terminal 2
    ~/envs/main/bin/python docs/tools/record_demo.py

With the two-laptop failover cluster running instead (docs/HA.md), add --failover: the last
scene stops this laptop's node abruptly while it is master and shows the standby taking over.
That leaves the other laptop as master and this laptop's node stopped (restart it with ha.sh).

Model waits and the test run are fast-forwarded in the video; the true times are on screen and
printed here. Needs Google Chrome, Playwright and imageio-ffmpeg. Takes 20 to 40 minutes.
"""

import datetime
import json
import os
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "demo" / "mvp_demo.mp4"
APP = "http://127.0.0.1:8501"
SIZE = {"width": 1440, "height": 900}
SHOWN = 6.0  # seconds each model wait takes in the video

BAR = """([text, fast]) => {
  const box = (id, css) => document.getElementById(id) || (() => {
    const d = document.createElement('div'); d.id = id; d.style.cssText = css;
    document.body.append(d); return d; })();
  const cap = box('demo-cap', 'position:fixed;left:50%;bottom:22px;transform:translateX(-50%);' +
    'background:#1d2321;color:#fff;padding:10px 18px;border-radius:8px;z-index:99;' +
    'font:17px system-ui;max-width:1100px;text-align:center');
  cap.textContent = text;
  const ff = box('demo-ff', 'position:fixed;right:24px;top:18px;background:#9b3227;color:#fff;' +
    'padding:10px 16px;border-radius:8px;z-index:99;font:600 17px system-ui');
  ff.textContent = '▶▶  fast-forward: model working';
  ff.style.display = fast ? 'block' : 'none';
}"""


TERMINAL = """<body style="margin:0;background:#101614;color:#d8e6df;
font:19px/1.45 'DejaVu Sans Mono',monospace">
<div id="t-title" style="background:#1f6f5c;color:#fff;padding:12px 24px;font:600 21px system-ui">
</div><pre id="t" style="margin:0;padding:18px 24px;height:740px;overflow:hidden;
white-space:pre-wrap"></pre></body>"""
ETCD = "http://192.168.137.10:2379,http://192.168.137.1:2379,http://192.168.137.1:2479"
OTHER_LAPTOP = "http://192.168.137.1:8000"


def long_papers(folder: Path) -> Path:
    """A long appeal file: the text of a published judgment, used as the case papers."""
    con = sqlite3.connect(ROOT / "data" / "build" / "corpus.db")
    text, = con.execute("SELECT full_text FROM judgments WHERE full_text LIKE "
                        "'%Rashid Ali Mirza%' AND length(full_text) > 19000 "
                        "ORDER BY length(full_text) LIMIT 1").fetchone()
    con.close()
    path = folder / "case_papers_appeal.txt"
    path.write_text(text[:18_700])
    return path


def main(with_failover: bool = False) -> None:
    work = Path(tempfile.mkdtemp())
    waits: list[tuple[float, float]] = []
    timings: dict[str, float] = {}
    errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        context = browser.new_context(viewport=SIZE, record_video_dir=str(work),
                                      record_video_size=SIZE)
        page = context.new_page()
        start = time.monotonic()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: m.type == "error" and errors.append(m.text))
        caption = [""]

        def say(text: str, pause: float = 4.0) -> None:
            caption[0] = text
            page.evaluate(BAR, [text, False])
            page.wait_for_timeout(pause * 1000)

        def wait_model(name: str, selector: str) -> None:
            page.wait_for_timeout(1500)
            page.evaluate(BAR, [caption[0], True])
            begin = time.monotonic()
            page.wait_for_selector(selector, timeout=600_000)
            end = time.monotonic()
            waits.append((begin - start, end - start))
            timings[name] = round(end - begin + 1.5, 1)
            page.evaluate(BAR, [caption[0], False])
            print(name, timings[name], "s", flush=True)

        def scroll(steps: int = 5, by: int = 350, pause: float = 1.3, over: str = "body") -> None:
            page.hover(over, position={"x": 200, "y": 200})
            for _ in range(steps):
                page.mouse.wheel(0, by)
                page.wait_for_timeout(pause * 1000)

        def view(name: str) -> None:
            page.click(f'[data-nav="{name}"]')
            page.wait_for_timeout(1200)

        def ask(question: str) -> None:
            page.fill("#q", "")
            page.type("#q", question, delay=18)

        def term_open(title: str) -> None:
            page.goto("about:blank")
            page.set_content(TERMINAL)
            page.evaluate("t => { document.getElementById('t-title').textContent = t }", title)

        def term(text: str) -> None:
            page.evaluate("s => { const t = document.getElementById('t'); t.textContent += s + "
                          "'\\n'; t.scrollTop = t.scrollHeight }", text)

        def run_in_term(command: list[str], shown: str, fast: bool = False) -> str:
            """Run a command, printing its output as it comes; `fast` fast-forwards the wait."""
            term(f"$ {shown}")
            if fast:
                page.evaluate(BAR, [caption[0], True])
            begin = time.monotonic()
            proc = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True)
            lines = []
            for line in proc.stdout:
                lines.append(line.rstrip())
                term(lines[-1][:110])
            proc.wait()
            end = time.monotonic()
            if fast:
                waits.append((begin - start, end - start))
                page.evaluate(BAR, [caption[0], False])
            term(f"[{end - begin:.0f} s, exit {proc.returncode}]")
            timings[shown[:40]] = round(end - begin, 1)
            return "\n".join(lines)

        def master() -> str:
            out = subprocess.run([sys.executable, "scripts/ha_status.py", "--etcd", ETCD],
                                 cwd=ROOT, capture_output=True, text=True, timeout=30)
            return (out.stdout + out.stderr).strip().splitlines()[-1]

        def failover() -> None:
            pids = subprocess.run(["pgrep", "-f", "[h]a_node.py --node hub"], capture_output=True,
                                  text=True).stdout.split()
            say("Failover: stop the master's supervisor with kill -9 (a crash, no goodbye)", 3)
            term(f"$ python scripts/ha_status.py --etcd <three etcd URLs>\n{master()}")
            page.wait_for_timeout(2500)
            term(f"$ kill -9 {pids[0]}      # this laptop's node, while it is master")
            t0 = time.monotonic()
            os.kill(int(pids[0]), signal.SIGKILL)
            seen = ""
            while time.monotonic() - t0 < 70:
                now = master()
                took = time.monotonic() - t0
                if now != seen:
                    term(f"+{took:5.1f} s   {now}")
                    seen = now
                if "master: win" in now:
                    break
                page.wait_for_timeout(1000)
            timings["takeover after a crash"] = round(took, 1)
            term(f"\nThe standby on the other laptop took over {took:.0f} s after the crash.")
            try:
                with socket.create_connection(("127.0.0.1", 8501), timeout=1):
                    term("This laptop: the app is still listening on :8501")
            except OSError:
                term("This laptop: the app stopped by itself, so only one master is serving")
            code = subprocess.run(["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}",
                                   OTHER_LAPTOP + "/"], capture_output=True, text=True).stdout
            term(f"$ curl {OTHER_LAPTOP}/   -> HTTP {code} (the standby now serves the hub; "
                 "403 = it wants a token)")
            say("The other laptop is master now; workers follow it without a restart", 6)

        page.goto(f"{APP}/#/research")
        page.wait_for_selector("#q")
        page.wait_for_timeout(1500)
        say("Everything runs on this laptop: the model, 24,113 judgments and the case files")

        ask("Can a civil servant be dismissed without a regular inquiry when he denies them?")
        page.check("#check-claims")
        say("1 · Ask a question. Each claim in the answer is checked against its sources", 2)
        page.click("#ask-btn")
        wait_model("question, one call, claims checked", "#answer .src")
        say("The brief cites a source for every claim; unsupported claims are removed", 5)
        scroll(5)
        page.mouse.wheel(0, -5000)

        page.evaluate("document.querySelectorAll('.src-body').forEach(b => b.hidden = true)")
        page.locator(".src-act button").first.evaluate("b => b.click()")
        page.wait_for_selector(".ents", timeout=60_000)
        say("2 · Open a cited judgment: summary, provisions, points and principles", 5)
        page.locator(".ents").first.evaluate("e => e.scrollIntoView({block: 'center'})")
        say("Named entities: found in the judgment's text by a model we trained (F1 0.80)", 7)
        scroll(4, over="#drawer-body")
        page.click("#drawer-close")

        page.goto(f"{APP}/#/research")
        page.reload()
        page.wait_for_selector("#q")
        ask("What is the time limit for filing an appeal before the Service Tribunal, and can "
            "a delay be condoned?")
        say("3 · Another question, without the claim check: quicker, with the same sources", 3)
        page.click("#ask-btn")
        wait_model("second question, one call", "#answer .src")
        say("Relevant law, similar cases and both sides' arguments, each with its source", 5)
        scroll(5)

        page.goto(f"{APP}/#/research")
        page.reload()
        page.wait_for_selector("#q")
        ask("1. Is it mandatory to give a copy of the inquiry report along with the show-cause "
            "notice?\n2. Can a major penalty be imposed without a regular inquiry when the "
            "charges are denied?")
        say("4 · A two-part question: each part is a job; any trusted laptop can take one", 3)
        page.click("#ask-btn")
        wait_model("two-part question, two workers", "#answer .src")
        say("The header shows which workers ran the jobs", 6)
        scroll(3)

        page.goto(f"{APP}/#/research")
        page.reload()
        page.wait_for_selector("#q")
        page.click("#toggle-papers")
        page.set_input_files("#papers-file", str(long_papers(work)))
        while len(page.input_value("#papers")) < 10_000:  # the CSP forbids wait_for_function
            page.wait_for_timeout(200)
        ask("Was the penalty imposed on the appellant lawful?")
        page.check('input[value="rlm"]', force=True)
        say("5 · Upload a long appeal file (PDF, Word or text) and choose Read whole file", 4)
        page.click("#ask-btn")
        wait_model("long file, read whole", "#answer .src")
        say("The file is read in parts, its issues are searched, then the brief is written", 5)
        scroll(4)

        view("cases")
        page.wait_for_selector("tr.click")
        say("6 · Cases and hearings: the week ahead, and a reminder before each hearing", 6)
        page.click("#new-case-btn")
        page.type("#nc-title", "SAMPLE: R. Hussain v. Secretary Establishment (Seniority)",
                  delay=18)
        page.type("#nc-number", "Appeal No. 202(R)CS/2026", delay=18)
        page.type("#nc-client", "R. Hussain (invented)", delay=18)
        page.fill("#nc-date", (datetime.date.today() + datetime.timedelta(days=2)).isoformat())
        say("7 · Open a new case, then upload its papers as a PDF; the text is read and saved", 4)
        page.click("#nc-save")
        page.wait_for_selector("#c-file", state="attached")
        page.set_input_files("#c-file", str(ROOT / "docs" / "demo" / "sample_papers.pdf"))
        while len(page.input_value("#c-papers")) < 50:
            page.wait_for_timeout(200)
        page.click("#c-papers-save")
        say("The PDF's text is now the case papers; the hearing is in two days", 5)
        view("cases")
        page.wait_for_selector("#due .note")
        say("Back on the list: the reminder appears because the hearing is inside the lead time", 5)
        page.locator("tr.click", has_text="S. Bibi").click()
        page.wait_for_selector("#c-hearings textarea")
        remarks = page.locator("#c-hearings textarea").first
        remarks.fill("")
        remarks.type("1. Can a deferment of promotion stand when the performance evaluation "
                     "reports were left incomplete through the department's own fault?\n"
                     "2. Is promotion a vested right of a civil servant?", delay=14)
        say("8 · After a hearing, enter the bench's remarks and generate the analysis", 3)
        before = page.locator("#c-docs .doc").count()
        page.get_by_role("button", name="Generate analysis").first.click()
        wait_model("hearing analysis", f"#c-docs .doc >> nth={before}")
        page.locator("#c-docs .doc").first.scroll_into_view_if_needed()
        say("The document: the remarks as entered, the law, similar cases and both sides", 5)
        scroll(6, over="#c-docs")

        view("cluster")
        say("9 · Cluster: trusted devices, the job queue and which worker ran each job", 7)
        scroll(3, over="#view")
        view("results")
        say("10 · Results: the measured tables", 4)
        scroll(6, pause=2.0)

        term_open("Automated checks on this laptop")
        say("11 · Lint, then the automated tests (no model needed); the wait is fast-forwarded", 2)
        run_in_term([sys.executable, "-m", "ruff", "check", "."], "ruff check .")
        run_in_term([sys.executable, "-m", "pytest", "-v", "--no-header", "-p", "no:cacheprovider",
                     "-m", "not model"], 'pytest -v -m "not model"', fast=True)
        say("Every test passes: parsing, search, queue, hub, web security, entities, failover", 5)
        if with_failover:
            term_open("Failover on two laptops: this laptop is master, the other is standby")
            failover()
        say("A research aid built only from cited sources. Not legal advice.", 4)

        video = page.video.path()
        context.close()
        browser.close()

    cut(Path(video), waits)
    print(json.dumps(timings))
    if errors:
        raise SystemExit("errors in the page:\n" + "\n".join(errors))


def cut(raw: Path, waits: list[tuple[float, float]]) -> None:
    """Write the mp4, playing each model wait fast enough to last about SHOWN seconds."""
    pieces, at = [], 0.0
    for begin, end in waits:
        pieces += [(at, begin, 1.0), (begin, end, max(1.0, (end - begin) / SHOWN))]
        at = end
    pieces.append((at, None, 1.0))
    graph = [f"[0:v]split={len(pieces)}" + "".join(f"[i{n}]" for n in range(len(pieces)))]
    for n, (begin, end, speed) in enumerate(pieces):
        span = f"trim={begin:.2f}" + (f":{end:.2f}" if end else "")
        graph.append(f"[i{n}]{span},setpts=(PTS-STARTPTS)/{speed:.3f}[o{n}]")
    graph.append("".join(f"[o{n}]" for n in range(len(pieces)))
                 + f"concat=n={len(pieces)},fps=25[out]")
    OUT.parent.mkdir(exist_ok=True)
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y", "-i", str(raw),
                    "-filter_complex", ";".join(graph), "-map", "[out]", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-crf", "26", "-movflags", "+faststart", str(OUT)],
                   check=True)


if __name__ == "__main__":
    main("--failover" in sys.argv)
