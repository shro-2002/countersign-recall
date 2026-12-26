"""Try the console in a real browser: every workspace, the guided tour, the approval rules, layouts, accessibility, and one
whole investigation from the report form to the recovery report (scripts/demo_server.py: recorded answers, real application).

Needs Google Chrome. Playwright and axe-core come with the command and are not project dependencies. The live checks start
the real server on the synthetic human-trial incident (scripts/human_approval_trial.py): no Meko, no model calls, no keys.
Usage: uv run --with playwright --with axe-playwright-python python scripts/check_console.py [page.html] [--shots DIR] [--only layouts,links,...]
The parts do not depend on each other, so several commands with different --only values can run at the same time.
"""

import asyncio
import functools
import http.server
import json
import re
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from itertools import pairwise
from pathlib import Path
from urllib.parse import quote

from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_judge_app  # noqa: E402
import demo_server  # noqa: E402
import human_approval_trial as trial  # noqa: E402

from countersign import app  # noqa: E402

SIZES = {"small-mobile": (320, 640), "mobile": (375, 812), "tablet": (768, 1024), "small-laptop": (1024, 768), "laptop": (1280, 800), "desktop": (1440, 900), "wide": (1920, 1080)}
WORKSPACES = ("overview", "incidents", "investigation", "recovery", "monitoring", "audit")
DEEP = (*WORKSPACES, "investigation/RC-31", "recovery/RC-31?show=notes", "audit/integrity", "audit/approvals", "audit/benchmarks",
        "audit/advisory", "audit/second", "audit/architecture", "audit/restatement", "audit/reproduce")
STORY_STEPS = {"decision": 6, "vendors": 3, "rebuild": 4, "ledger": 3}
REVIEWER, TOKEN = "R0", "check-console-token-0001"
failures: list[str] = []


class QuietFiles(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_: object) -> None:
        pass


def check(name: str, holds: object) -> None:
    print("ok  " if holds else "FAIL", name)
    if not holds:
        failures.append(name)


def serve(page: Path) -> str:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(QuietFiles, directory=str(page.parent)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://localhost:{server.server_address[1]}/{page.name}"


def open_page(browser, url: str, size: str = "laptop", scheme: str = "light", motion: str = "reduce") -> tuple[Page, list[str]]:
    width, height = SIZES[size]
    context = browser.new_context(viewport={"width": width, "height": height}, color_scheme=scheme, reduced_motion=motion)
    context.add_init_script(f"localStorage.setItem('countersign.theme', localStorage.getItem('countersign.theme') || '{scheme}')")  # the page starts dark for a new visitor
    page, errors = context.new_page(), []
    page.set_default_timeout(10_000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    page.wait_for_selector("#main h1")
    return page, errors


def visit(page: Page, path: str) -> None:
    page.evaluate("path => { location.hash = '#/' + path; }", path)
    page.wait_for_timeout(120)


def check_layouts(browser, url: str, shots: Path | None) -> None:
    for size in SIZES:
        page, errors = open_page(browser, url, size)
        wide, broken = [], []
        for path in DEEP:
            visit(page, path)
            if page.evaluate("document.documentElement.scrollWidth > innerWidth"):
                wide.append(path)
            if re.search(r"undefined|NaN|\[object|could not be shown", page.inner_text("#main")):
                broken.append(path)
            if shots and path in WORKSPACES and size in ("mobile", "laptop"):
                page.screenshot(path=shots / f"{size}-{WORKSPACES.index(path) + 1}-{path}.png", full_page=True)
        check(f"{size}: nothing scrolls sideways {wide}", not wide)
        check(f"{size}: every page has complete text {broken}", not broken)
        check(f"{size}: no script errors {errors[:2]}", not errors)
        page.context.close()


def check_links(page: Page) -> None:
    dead = []
    for path in DEEP:
        visit(page, path)
        for href in set(page.eval_on_selector_all("#main a[href^='#/']", "all => all.map(a => a.getAttribute('href'))")):
            workspace = re.split(r"[/?]", href[2:])[0]
            if workspace not in WORKSPACES:
                dead.append(href)
    check(f"every link leads to a workspace {dead}", not dead)
    visit(page, "recovery/RC-31")
    page.reload()
    page.wait_for_selector("#main h1")
    check("a deep link survives a reload", "Recovery" in page.inner_text("h1") and page.locator("select").first.input_value() == "RC-31")


def check_counts(page: Page) -> None:
    visit(page, "overview")
    repeats = page.evaluate("""queueOf().filter(({o}) => openText(o)[0] === "note" && new Set(o.items).size < o.items.length).map(({o}) => o.kind)""")
    check(f"the queue counts a note once, even when both incidents point at it {repeats or ''}", not repeats)
    visit(page, "monitoring")
    listed = page.locator("details", has_text="It also flagged").locator("li").all_text_contents()
    check("the second search lists each other note once", len(set(listed)) == len(listed))


def check_tour(browser, url: str) -> None:
    page, errors = open_page(browser, url)
    check("nothing covers the first page, and it answers six questions", not page.locator("#dialog").is_visible() and page.locator("#six-answers summary").count() == 6)
    page.locator("#first-incidents summary", has_text="Lobby kiosk").click()
    check("the first page explains one blocked customer", "That points to the false notes as the cause" in page.inner_text("#main"))
    page.click("#evidence")
    steps = 0
    while page.locator("#tour").is_visible() and steps < 12:
        page.wait_for_timeout(200)
        check(f"tour stop {steps + 1} points at something on the page: {page.inner_text('#tour-title')}", page.locator(".spot:visible").count() == 1)
        if page.locator("#tour-next").is_disabled():
            check(f"tour step {steps + 1} can be skipped", page.locator("#tour button", has_text="Skip").count() == 1)
            page.locator("#integrity button", has_text="Change one record").click()
            page.wait_for_function("!document.querySelector('#tour-next').disabled")
        page.click("#tour-next")
        steps += 1
    check("the tour has 4 stops and ends", steps == 4 and not errors)


def lit(page: Page) -> set[str]:
    return set(page.eval_on_selector_all("#map .is-on[data-node]", "all => all.map(e => e.dataset.node)"))


def check_walkthrough(browser, url: str) -> None:
    """The first screen says what went wrong; the six steps explain it with the keyboard alone and light up the parts involved."""
    page, errors = open_page(browser, url)
    first = page.inner_text("#decision")
    check("the first screen names the wrong and the right answer", "PENDING" in first and "WITHDRAWN" in first)
    fits = "id => { const r = document.querySelector(id).getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; }"
    check("the walkthrough, its map and its Next button are above the fold", all(page.evaluate(fits, target) for target in ("#start-walkthrough", "#map", "#story-next")))
    check("four numbers, each with its experiment", page.locator("#metrics .metric").count() == 4 == page.locator("#metrics .origin").count())
    page.evaluate("scrollTo(0, 900)")
    page.click("#start-walkthrough")
    page.wait_for_function("document.activeElement.id === 'story-next'")
    told, parts = page.inner_text("#decision .story-body"), [lit(page)]
    for step in range(2, 7):
        page.keyboard.press("Enter")
        page.wait_for_function("n => document.querySelector('#story-count').textContent.startsWith(`Step ${n} of`)", arg=step)
        told += page.inner_text("#decision .story-body")
        parts.append(lit(page))
    check("the walkthrough tells the decision, its cause, the approval, the result and the limits",
          all(words in told for words in ("PENDING", "check the live advisory before acting", "122", "06:16:21", "4 of 4", "0 of 4", "No person approved", "with AI help", "not proof of cause", "public files are not yet")))
    check("each step lights up other parts of the system", all(parts) and all(a != b for a, b in pairwise(parts)) and {"traces"} <= parts[1] and {"person", "ledger"} <= parts[3])
    page.reload()
    page.wait_for_selector("#main h1")
    check("the address keeps the step", "Step 6 of 6" in page.inner_text("#story-count"))
    page.evaluate("go('overview?story=decision&step=2')")
    page.wait_for_timeout(100)
    page.focus("#story-back")
    page.keyboard.press("Enter")
    check("going back to the first step keeps the keyboard focus", page.evaluate("document.activeElement.id") == "story-next")
    page.locator("#map .unit").first.click()
    page.locator("#decision button", has_text="Back to the story").focus()
    page.keyboard.press("Enter")
    check("closing a part keeps the keyboard focus", page.evaluate("document.activeElement.id") == "story-next")
    page.evaluate("go('overview?story=decision&step=6')")
    page.click("#start-tour")
    page.wait_for_selector("#trace.spot")
    check("the last step leads to the evidence", page.locator("#tour").is_visible() and page.locator("#trace").count() == 1)
    page.keyboard.press("Escape")
    check("ending the tour leaves the focus on something visible", page.evaluate("document.activeElement.checkVisibility() && document.activeElement !== document.body"))
    broken = []
    for story, steps in STORY_STEPS.items():
        for step in range(1, steps + 1):
            page.evaluate("path => go(path)", f"overview?story={story}&step={step}")
            page.wait_for_timeout(60)
            text = page.inner_text("#decision")
            if f"Step {step} of {steps}" not in text or not lit(page) or page.locator(".story-body .limit").inner_text() == "":
                broken.append(f"{story} {step}")
    check(f"every story step has text, a limit and lit parts {broken}", not broken)
    parts_told = []
    for part in page.locator("#map .unit").all():
        part.click()
        parts_told.append("In the recording" in page.inner_text("#decision .story-body"))
        page.locator("#decision button", has_text="Back to the story").click()
    check("each of the 11 parts says what it did", len(parts_told) == 11 and all(parts_told))
    check(f"no script errors in the walkthrough {errors[:2]}", not errors)


def check_guidance(browser, url: str) -> None:
    """A new visitor sees that the walkthrough is clicked through: where to click, how far it goes, what comes next and how it ends."""
    record = "() => { window.seen = []; const note = () => { seen.push(Math.round(scrollY)); requestAnimationFrame(note); }; note(); }"
    in_view = "id => { const r = document.querySelector(id).getBoundingClientRect(); return r.top >= document.querySelector('.top').offsetHeight && r.bottom <= innerHeight; }"
    for size, motion in (("laptop", "no-preference"), ("laptop", "reduce"), ("mobile", "no-preference"), ("small-mobile", "reduce")):
        page, errors = open_page(browser, url, size, "dark", motion)
        name = f"{size}, motion {motion}"
        page.evaluate(record)
        page.click("#start-walkthrough")
        page.wait_for_selector("#story-nav.is-cued")
        moving = page.evaluate("getComputedStyle(document.querySelector('#story-nav')).transitionDuration") != "0s"
        page.wait_for_timeout(900)
        check(f"{name}: starting shows the panel with its instruction and Next step", all(page.evaluate(in_view, i) for i in ("#story-nav", "#story-hint", "#story-steps")) and page.evaluate("document.activeElement.id") == "story-next")
        ways = len(page.evaluate("[...new Set(seen)]"))
        check(f"{name}: the page {'glides to it' if motion == 'no-preference' else 'moves there at once, without motion'}", (ways > 4 and moving) if motion == "no-preference" else (ways <= 3 and not moving))
        check(f"{name}: the instruction and the button say what to do", page.inner_text("#story-hint") == "Follow 6 steps. Click Next to continue." and page.inner_text("#story-next") == "Next step →")
        page.wait_for_selector("#story-nav:not(.is-cued)", timeout=4000)
        page.wait_for_timeout(300)
        check(f"{name}: nothing moves on by itself", "Step 1 of 6" in page.inner_text("#story-count"))
        titles, previews, wrong = [], [], []
        for step in range(1, 7):
            titles.append(page.inner_text(".story-body h3"))
            previews.append(page.inner_text("#story-preview") if page.locator("#story-preview").is_visible() else "")
            done, now = page.locator("#story-steps .is-past").count(), page.locator("#story-steps [aria-current=step]").get_attribute("data-step")
            if (done, now, page.locator("#story-steps button").count()) != (step - 1, str(step - 1), 6) or not page.evaluate(in_view, "#story-next"):
                wrong.append(step)
            if step < 6:
                page.click("#story-next")
        check(f"{name}: the six segments follow every step, with the button in view {wrong}", not wrong)
        expected = [f"Up next: {t}" for t in titles[1:]] + [""]
        check(f"{name}: the preview names the step that follows", previews == expected or (size == "small-mobile" and not any(previews)))
        ending = page.inner_text("#decision")
        check(f"{name}: step six says that it is complete and sums up the decision", page.inner_text("#story-hint") == "Walkthrough complete" and all(w in page.inner_text("#story-done") for w in ("PENDING", "approved", "4 of 4", "public files")) and "Next step" not in ending)
        for segment in (2, 5):
            page.locator("#story-steps button").nth(segment).click()
            check(f"{name}: segment {segment + 1} opens its step", f"Step {segment + 1} of 6" in page.inner_text("#story-count"))
        page.click("#story-back")
        check(f"{name}: Back returns from the end", "Step 5 of 6" in page.inner_text("#story-count") and page.inner_text("#story-next") == "Next step →" and page.inner_text("#story-hint").startswith("Follow 6"))
        page.click("#story-next")
        page.click("#open-evidence")
        page.wait_for_selector("#trace")
        check(f"{name}: the evidence link opens the record of this decision", page.evaluate("location.hash") == "#/audit/advisory" and all(page.locator(i).count() == 1 for i in ("#trace", "#change", "#second-run")) and page.evaluate("scrollY") == 0)
        page.go_back()
        check(f"{name}: going back returns to the end of the walkthrough", "Step 6 of 6" in page.inner_text("#story-count"))
        page.click("#story-next")
        check(f"{name}: after the end the next story starts with its own instruction", page.inner_text("#story-hint") == "Follow 3 steps. Click Next to continue." and page.locator("#story-steps button").count() == 3)
        visit(page, "audit/advisory")
        if size != "laptop":
            page.click("#menu")
        page.click("#guide")
        page.wait_for_selector("#story-nav.is-cued")
        page.wait_for_timeout(900)
        check(f"{name}: the walkthrough also starts from another page", "Step 1 of 6" in page.inner_text("#story-count") and page.evaluate(in_view, "#story-next"))
        check(f"{name}: no script errors {errors[:2]}", not errors)
        page.context.close()


def check_origins(page: Page) -> None:
    """Real and synthetic are told apart on every page that shows results."""
    unmarked = []
    for path in DEEP:
        visit(page, path)
        if path not in ("audit/benchmarks", "audit/reproduce") and not page.locator("#main .origin:visible").count():
            unmarked.append(path)
    check(f"every page says whether it is real or synthetic {unmarked}", not unmarked)
    visit(page, "incidents")
    page.locator("select").nth(0).select_option("Real")
    check("the incidents can be filtered by origin", page.locator("#main .box").count() == 2)
    page.locator("select").nth(0).select_option("All")
    missed = []
    for words in ("fraud ring", "front for stolen", "GHSA-gcqx", "GO-2026-4923"):
        page.fill("#find", words)
        if page.locator("#main .box").count() != 1 or "No incident matches" in page.inner_text("#main"):
            missed.append(words)
    check(f"the search finds words of the claim and identifiers {missed}", not missed)
    page.fill("#find", "")


def check_practice_rules(page: Page) -> None:
    visit(page, "recovery/P-22?show=cases")
    choose = lambda text: page.locator("#controls button", has_text=text).click()  # noqa: E731
    choose("Reject")
    page.locator("#dialog button", has_text="Cancel").click()
    check("cancelling records nothing", "Waiting for you" in page.inner_text("#fix"))
    page.locator(".pick").nth(1).focus()
    page.keyboard.press("Enter")
    page.wait_for_timeout(120)
    check("the keyboard focus stays where it was after a choice", page.evaluate("document.activeElement.className") == "pick")
    page.locator(".pick").first.click()
    choose("Reject")
    page.click("#dialog button.primary")
    check("a rejection is shown as not done", "original decision stands" in page.inner_text("#fix"))
    choose("Approve")
    check("a rejection is final", "final" in page.inner_text("#dialog"))
    page.click("#dialog button.primary")
    visit(page, "recovery/P-22?show=person")
    page.locator(".pick", has_text="Not done").first.click()
    choose("Remove note")
    check("removing a note warns that it cannot be undone", "cannot bring it back" in page.inner_text("#dialog"))
    page.click("#dialog button.danger")
    check("an approved practice item is not called done", "Not carried out" in page.inner_text("#fix"))


def with_data(source: Path, folder: Path, name: str, change) -> str:
    """The same page built from changed data: what it would say if the run had gone differently."""
    before, rest = source.read_text().split("const D = ", 1)
    data, end = json.JSONDecoder().raw_decode(rest)
    change(data)
    page = folder / f"{name}.html"
    page.write_text(f"{before}const D = {json.dumps(data).replace('</', '<' + chr(92) + '/')}{rest[end:]}")
    return page.as_uri()


def check_other_outcomes(browser, source: Path, folder: Path) -> None:
    def goes_worse(data: dict) -> None:
        first, second = [r for r in data["v3"]["remediation"] if r["claim"] == "P-22" and r["done"] == "RELEASED"][:2]
        first["done"], second["done"] = "HELD: the note is back", "RELEASE"  # stopped by the safety check; rejected
        data["v3"]["arms"]["posted"]["exact"]["wrong"], data["v3"]["arms"]["after"]["exact"]["wrong"] = 0, 5
        data["v3"]["status"] = dict.fromkeys(data["v3"]["status"], "CLOSED")

    def reads_nothing(data: dict) -> None:
        data["v3"]["remediation"] = []
    page, errors = open_page(browser, with_data(source, folder, "worse", goes_worse))
    total = page.evaluate("RECALLS[0].changed.length")
    check("a held or rejected release does not count as put right", f"{total - 2} of {total} wrong customer decisions put right" in page.inner_text("#main"))
    check("a closed incident with open items is not fully recovered", "Fully recovered" not in page.inner_text("#main"))
    visit(page, "recovery/P-22?show=cases")
    shown = page.inner_text("#main")
    check("a held and a rejected release are shown as not done", "Held by the safety check" in shown and "Not done. The original decision stands" in shown)
    listed = page.evaluate("""signOffs({recovery: {open: [{kind: 'kept notes naming the entity, not read by a person', items: ['a']}]},
        results: {hunt: {notes: {a: {text: 'The note itself'}}}}})""")
    check("a live reading list shows the notes to read", [(x["id"], x["notes"]) for x in listed] == [("mentions", ["The note itself"])])
    visit(page, "monitoring")
    check("a correction that beats the recall is said to be better", "did better than the full recall" in page.inner_text("#main"))
    page, more = open_page(browser, with_data(source, folder, "nothing", reads_nothing))
    check("without an affected customer the page works and still explains the real decision", page.locator("#decision").count() == 1)
    for path in WORKSPACES:
        visit(page, path)
        check(f"{path} works without an affected decision", "could not be shown" not in page.inner_text("#main"))
    check(f"no script errors with other data {(errors + more)[:2]}", not errors + more)


def check_accessibility(browser, url: str) -> None:
    for scheme in ("light", "dark"):
        page, _ = open_page(browser, url, scheme=scheme)
        found = {}
        for path in DEEP:
            visit(page, path)
            for v in Axe().run(page).response["violations"]:
                if v["impact"] in ("serious", "critical"):
                    found.setdefault(v["id"], []).append(f"{path}: {v['nodes'][0]['target']}")
        check(f"{scheme}: no serious accessibility problem {({k: v[:2] for k, v in found.items()})}", not found)
    page, _ = open_page(browser, url)
    page.keyboard.press("Tab")
    check("the first Tab stop skips to the content", page.evaluate("document.activeElement.className") == "skip")


def check_public_is_offline(browser, source: Path, folder: Path) -> None:
    public = folder / "public.html"
    public.write_text(build_judge_app.public_version(source.read_text()))
    page, _ = open_page(browser, public.as_uri())
    asked: list[str] = []
    page.on("request", lambda r: asked.append(r.url) if not r.url.startswith("file:") else None)
    page.reload()
    for path in DEEP:
        visit(page, path)
    check(f"the public page makes no network request {asked[:2]}", not asked)
    check("the public page never offers a live approval", page.locator("#token").count() == 0)


def check_live(browser, source: Path, folder: Path) -> None:
    (folder / "dashboard").mkdir()
    (folder / "dashboard" / "app.html").write_bytes(source.read_bytes())
    app.ROOT = trial.STATE_DIR = folder
    trial.os.environ["COUNTERSIGN_APPROVERS"] = f"{REVIEWER}:{TOKEN}"
    orch = trial.orchestrator(trial.state_file(REVIEWER), frozenset({REVIEWER}))
    orch.open_incident(trial.INCIDENT, {"demo": True})
    with ThreadPoolExecutor() as pool:  # Playwright already has an event loop in this thread
        pool.submit(lambda: asyncio.run(orch.run(trial.INCIDENT))).result()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(app.App(orch)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    page, errors = open_page(browser, f"http://127.0.0.1:{server.server_address[1]}/")
    page.wait_for_selector("#mode.live")
    visit(page, "incidents")
    check("live incidents are marked live and awaiting approval", "Live incident" in page.inner_text("#main") and "Awaiting approval" in page.inner_text("#main"))
    visit(page, f"recovery/live:{trial.INCIDENT}")

    def answer(item: int, text: str, token: str) -> str:
        page.fill("#approver", REVIEWER)
        page.fill("#token", token)
        page.locator("#main .box").nth(1 + item).locator("button", has_text=text).click()
        with page.expect_response("**/approve") as reply:
            page.locator("#dialog button").first.click()
        if reply.value.ok:
            page.locator("#main .box").nth(1 + item).get_by_text("token checked").wait_for()
            return page.inner_text("#main")
        page.locator("#dialog", has_text="Nothing was recorded").wait_for()
        message = page.inner_text("#dialog")
        with page.expect_response(f"**/api/incidents/{trial.INCIDENT}"):
            page.locator("#dialog button").first.click()
        page.wait_for_timeout(100)
        return message
    check("a wrong token is refused", "refused" in answer(0, "Approve", "wrong-token-wrong-token"))
    check("the approver need not type the token again", page.input_value("#token") == "wrong-token-wrong-token")
    check("the server stored nothing for it", not orch.decisions(trial.INCIDENT))
    check("a rejection is stored by the server", "Rejected" in answer(0, "Reject", TOKEN))
    check("approving after a rejection is refused", "earlier decision stands" in answer(0, "Approve", TOKEN))
    stored = orch.decisions(trial.INCIDENT)
    check("the server holds one authenticated rejection", [(d["decision"], d["mode"]) for d in stored.values()] == [("REJECT", "authenticated")])
    check("live decisions leave no trace in the browser", page.evaluate("localStorage.getItem('countersign.decisions.v1')") is None and not errors)
    server.shutdown()


def start_demo(incident: str, source: Path, page_folder: Path) -> tuple[app.App, http.server.ThreadingHTTPServer]:
    """The real application on the stand-in answers of one incident."""
    (page_folder / "dashboard").mkdir(parents=True)
    (page_folder / "dashboard" / "app.html").write_bytes(source.read_bytes())
    app.ROOT = page_folder
    trial.os.environ.update(COUNTERSIGN_APPROVERS=f"{demo_server.REVIEWER}:{TOKEN}", COUNTERSIGN_OPERATOR_TOKEN=TOKEN)
    live = demo_server.build(incident, page_folder / "demo.db", pause_s=0.15)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(live))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return live, server


def page_problems(page: Page) -> list[str]:
    wide = ["wider than the page"] if page.evaluate("document.documentElement.scrollWidth > innerWidth") else []
    text = re.findall(r"undefined|NaN|\[object|could not be shown", page.inner_text("#main"))
    return wide + text + [v["id"] for v in Axe().run(page).response["violations"] if v["impact"] in ("serious", "critical")]


def check_reliance(browser, source: Path, folder: Path, shots: Path | None) -> None:
    """The reconstructed incident: customers acted on wrong advice, and the page keeps that apart from exposure and from doubt."""
    live, server = start_demo("BF-90", source, folder / "reliance")
    url, found = f"http://127.0.0.1:{server.server_address[1]}/", []
    page, errors = open_page(browser, url + "#/report")
    page.wait_for_selector("#start")
    check("the reconstructed case says that no model was asked", "no model was asked" in page.inner_text("#main"))
    found += page_problems(page)
    page.fill("#f-token", TOKEN)
    page.click("#start")
    page.wait_for_selector("#send")
    notes = page.locator(".choice")
    for i in range(notes.count()):
        notes.nth(i).get_by_text("Remove it").click()
    page.check("#read-all")
    page.click("#send")
    page.locator("#dialog button", has_text="Record").click()
    page.wait_for_selector("text=Customer cases (")
    plan = live.detail(live.incidents()[0]["id"])["plan"]
    text = page.inner_text("#main")
    check("the page shows a number for each class that occurs",
          all(f"{plan['impact']['classes'][kind]}\n{name}" in text for kind, name in (
              ("relied on wrong advice", "Acted on wrong advice"), ("exposed, no harm shown", "Exposed, no harm shown"),
              ("decision changed", "Decision changed"), ("not enough evidence", "The record cannot settle it"))))
    check("only harm and doubt ask for a decision", page.locator(".choice").count() == len(plan["cases"]) == 6)
    relied = [c["proposal"] for c in plan["cases"] if c["proposal"]]
    check("the customer's words and the later refusal are quoted", relied and all(p["told"] in text and p["acted"] in text for p in relied))
    for size in ("laptop", "mobile"):
        for scheme in ("light", "dark"):
            shot, problems = open_page(browser, page.url, size, scheme)
            shot.wait_for_selector("text=Acted on wrong advice")
            found += page_problems(shot) + problems
            if shots:
                shot.screenshot(path=shots / f"reliance-{size}-{scheme}.png", full_page=True)
    check(f"the reliance pages have no layout, accessibility or script problem {found[:3]}", not found and not errors)
    server.shutdown()


def check_reported_date(browser, source: Path, folder: Path, shots: Path | None) -> None:
    """A date later than every answer clears them all: the customers are listed until a person confirms the date."""
    live, server = start_demo("BF-90", source, folder / "date")
    who = {"approver": demo_server.REVIEWER, "token": TOKEN}
    incident = live.investigate({**live.settings()["report"], "wrong_since": "2026-12-20"})["id"]
    while not (detail := live.detail(incident))["status"].startswith("CLOSED"):
        if detail["plan"]["needed"] and not detail["running"]:
            live.decide(incident, {**who, "decisions": dict.fromkeys(detail["plan"]["needed"], "APPROVE")})
        time.sleep(0.2)
    page, errors = open_page(browser, f"http://127.0.0.1:{server.server_address[1]}/#/recovery/{quote(f'live:{incident}')}")
    page.wait_for_selector("#read-reported-date")
    check("the customers cleared by the date alone are listed", "Customers who were told this before the reported date" in page.inner_text("#main"))
    check("the page does not say that the traces hold no advice", "do not record what customers were told" not in page.inner_text("#main"))
    found = page_problems(page)
    if shots:
        page.screenshot(path=shots / "reported-date.png", full_page=True)
    page.fill("#approver", demo_server.REVIEWER)
    page.fill("#token", TOKEN)
    page.check("#read-reported-date")
    page.click("#send")
    check("the summary names the date", "reported date is right" in page.inner_text("#dialog"))
    page.locator("#dialog button", has_text="Record").click()
    page.wait_for_selector("#read-reported-date", state="detached")
    check("a confirmed date is no longer open", not any("reported date" in o["kind"] for o in live.detail(incident)["recovery"]["open"]))
    check(f"the date page has no layout, accessibility or script problem {found[:3]}", not found and not errors)
    server.shutdown()


def check_investigation(browser, source: Path, folder: Path, shots: Path | None) -> None:
    """One report, two submissions, one report file. The clicks and typed fields are counted: they are the operator's work."""
    live, server = start_demo("RC-31", source, folder / "investigation")
    page, errors = open_page(browser, f"http://127.0.0.1:{server.server_address[1]}/#/report")
    page.wait_for_selector("#start")

    def shoot(name: str) -> None:
        if shots:
            page.screenshot(path=shots / f"investigation-{name}.png", full_page=True)

    def send() -> str:
        page.click("#send")
        summary = page.inner_text("#dialog")
        page.locator("#dialog button", has_text="Record").click()
        return summary
    check("the demonstration says that its answers are recorded", "Demonstration" in page.inner_text("#main"))
    shoot("1-report")
    found = page_problems(page)
    page.fill("#f-token", "wrong-token-wrong-token")
    page.click("#start")
    page.locator("[role=alert]", has_text="operator token").wait_for()
    check("a wrong operator token starts nothing", not live.incidents())
    page.fill("#f-token", TOKEN)
    page.click("#start")
    page.wait_for_selector("#progress")
    page.wait_for_selector("#send")
    shoot("2-notes")
    found += page_problems(page)
    check("nothing is chosen in advance", page.locator("#main input:checked").count() == 0 and page.locator("#send").is_disabled())
    notes = page.locator(".choice")
    asked = notes.count()
    for i in range(asked):
        suggests_removal = "suggests: remove" in notes.nth(i).locator("xpath=..").inner_text()
        notes.nth(i).get_by_text("Remove it" if suggests_removal else "Keep it").click()
    page.check("#read-all")
    check("the summary says that a removal cannot be undone", "cannot bring it back" in send())
    page.wait_for_selector("text=Release the customer")
    shoot("3-customers")
    found += page_problems(page)
    cases = page.locator(".choice")
    for i in range(cases.count()):
        cases.nth(i).get_by_text("Release the customer").click()
    send()
    page.wait_for_selector("text=Still open")
    page.wait_for_function("!document.querySelector('#state').innerText.includes('Investigating')")
    shoot("4-closed")
    found += page_problems(page)
    incident = live.incidents()[0]["id"]
    stored = live.detail(incident)["decisions"]
    check(f"each of the {asked} notes, the reading list and {cases.count() or 3} customers has its own stored decision",
          len(stored) == asked + 1 + 3 and {d["mode"] for d in stored.values()} == {"authenticated"})
    check("a partly recovered incident is not called recovered", "Partially recovered" in page.inner_text("#state"))
    with page.expect_download() as download:
        page.click("#report")
    check("the report downloads", "# Recovery report" in Path(download.value.path()).read_text())
    check(f"the investigation pages have no layout or accessibility problem {found[:3]}", not found)
    check(f"no script errors during the investigation {errors[:2]}", not errors)
    server.shutdown()


def main() -> int:
    args = sys.argv[1:]
    shots = Path(args.pop(args.index("--shots") + 1)) if "--shots" in args else None
    args = [a for a in args if a != "--shots"]
    only = args.pop(args.index("--only") + 1).split(",") if "--only" in args else []
    args = [a for a in args if a != "--only"]
    source = Path(args[0]) if args else ROOT / "dashboard" / "app.html"
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    url = serve(source.resolve())
    with sync_playwright() as p, tempfile.TemporaryDirectory() as folder:
        browser, scratch = p.chromium.launch(channel="chrome"), Path(folder)

        def on_one_page(*checks) -> None:
            page, _ = open_page(browser, url)
            for run in checks:
                run(page)
        parts = {
            "layouts": lambda: check_layouts(browser, url, shots),
            "links": lambda: on_one_page(check_links, check_counts, check_origins, check_practice_rules),
            "walkthrough": lambda: (check_walkthrough(browser, url), check_tour(browser, url)),
            "guidance": lambda: check_guidance(browser, url),
            "accessibility": lambda: check_accessibility(browser, url),
            "outcomes": lambda: (check_other_outcomes(browser, source, scratch), check_public_is_offline(browser, source, scratch)),
            "live": lambda: (check_live(browser, source, scratch), check_reported_date(browser, source, scratch, shots)),
            "investigation": lambda: check_investigation(browser, source, scratch, shots),
            "reliance": lambda: check_reliance(browser, source, scratch, shots)}
        for name in only or parts:
            parts[name]()
        browser.close()
    print(f"{len(failures)} problem(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
