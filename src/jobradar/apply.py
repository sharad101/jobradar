"""Fills in an employer's application form in Chrome.

It never submits. The owner checks the form, answers what is left and clicks Submit.
Personal details only go to the job boards listed in FORM_LINKS.
"""

import json
import re
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path

from playwright.sync_api import Error as BrowserError
from playwright.sync_api import Page, sync_playwright

from jobradar import db
from jobradar.ranking import find_phrase
from jobradar.sources import Job

FORM_LINKS = [
    re.compile(r"https://(?:job-boards|boards)(?:\.eu)?\.greenhouse\.io/[\w-]+/jobs/\d+"),
    re.compile(r"https://jobs\.ashbyhq\.com/[\w.%-]+/[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"),
]
RESUME = "input[type=file]#resume, input[type=file]#_systemfield_resume"
CHOICES = ("buttons", "options", "dropdown")
# The owner answers these every time. They are never filled in or remembered.
OWNER_ONLY = re.compile(r"citizen|permanent resident|green card|clearance", re.I)

# Lists every question on the page, and marks each one so Python can find it again.
SCAN = """() => {
  const clean = (text) => (text || "").replace(/\\s+/g, " ").replace(/[\\s*✱]+$/, "").trim();
  const labelOf = (input) => clean(input.labels?.[0]?.innerText);
  const found = new Map();
  for (const input of document.querySelectorAll("input, textarea")) {
    if (["hidden", "file", "search", "submit", "button"].includes(input.type)) continue;
    if (input.ariaHidden === "true" || input.disabled || input.name === "g-recaptcha-response") continue;
    const group = input.closest(".ashby-application-form-field-entry, .select__container, fieldset");
    // A text box stands alone. Everything else is a group of parts under one question.
    const alone = !group || (input.role !== "combobox" && !group.querySelector("button[data-option], input[type=radio], input[type=checkbox]"));
    const block = alone ? input : group;
    if (found.has(block)) continue;
    const heading = block === input ? input.labels?.[0] : block.querySelector("legend, label");
    const question = clean(heading?.innerText || input.ariaLabel);
    if (!question) continue;
    const buttons = [...block.querySelectorAll("button[data-option]")];
    const options = [...block.querySelectorAll("input[type=radio], input[type=checkbox]")];
    let kind = "text", choices = [], value = input.value;
    if (buttons.length) {
      kind = "buttons";
      choices = buttons.map((b) => clean(b.innerText));
      value = buttons.filter((b) => b.ariaPressed === "true").map((b) => clean(b.innerText));
    } else if (options.length || ["radio", "checkbox"].includes(input.type)) {
      kind = "options";
      const all = options.length ? options : [input];
      choices = all.map(labelOf);
      value = all.filter((o) => o.checked).map(labelOf);
    } else if (input.role === "combobox") {
      kind = "dropdown";
      value = [clean(block.querySelector(".select__single-value")?.innerText) || input.value].filter(Boolean);
    }
    const required = input.required || input.ariaRequired === "true"
      || /_required/.test(heading?.className || "") || /[*✱]\\s*$/.test(heading?.innerText || "");
    const mark = String(found.size);
    block.dataset.jobradar = mark;
    found.set(block, { mark, question, kind, choices, value, required });
  }
  return [...found.values()];
}"""

HIGHLIGHT = """(marks) => {
  for (const block of document.querySelectorAll("[data-jobradar]")) {
    const needed = marks.includes(block.dataset.jobradar);
    block.style.outline = needed ? "3px solid #f59e0b" : "";
    block.style.outlineOffset = needed ? "4px" : "";
  }
}"""


def form_url(url: str) -> str | None:
    """The address of the application form, or None if JobRadar cannot fill that site."""
    for link in FORM_LINKS:
        if found := re.match(link.pattern + r"(?=[/?#]|$)", url):
            return found[0] + ("/application" if "ashbyhq" in found[0] else "")
    return None


def job_form_url(job: Job) -> str | None:
    # Some employers link to their own website, but Greenhouse hosts the same form.
    if job.source == "greenhouse":
        return form_url(f"https://job-boards.greenhouse.io/{job.board}/jobs/{job.external_id}")
    return form_url(job.url)


def choose_resume(resumes: list[dict], title: str, name: str | None = None) -> dict:
    """The resume the owner picked, else the first with a word from the job title, else the first."""
    picked = next((r for r in resumes if r["name"] == name), None)
    return picked or next((r for r in resumes if find_phrase(r.get("titles", []), title)), resumes[0])


def answer_for(question: str, applicant: dict) -> str | bool | None:
    """The owner's answer, or None to leave the question to them. When unsure, leave it."""
    q = question.lower()
    facts = [
        (r"(legal )?first name", "first_name"),
        (r"(legal )?last name|surname", "last_name"),
        (r"e-?mail( address)?", "email"),
        (r"((mobile|cell) )?phone( number)?", "phone"),
        (r"country", "country"),
        (r"(current )?location( \(city\))?", "city"),
        (r".*\blinkedin\b.*", "linkedin"),
        (r"gender|sex", "sex"),
        (r"race|ethnicity|race ?(/|and|&) ?ethnicity", "ethnicity"),
    ]
    if re.fullmatch(r"(full |legal |full legal )?name", q):
        return f"{applicant['first_name']} {applicant['last_name']}"
    for pattern, key in facts:
        if re.fullmatch(pattern, q):
            return applicant.get(key)
    if OWNER_ONLY.search(q):
        return None
    if re.search(r"\b(at least|over|above) (the age of )?18\b|\b18 (years )?(of age )?(or|and) (older|over|above)", q):
        return applicant.get("over_18")
    asks_right = re.search(r"\b(authori[sz]ed|eligible|right|able) to (legally )?work\b", q)
    if asks_right and not re.search(r"\bunited states\b|\bu\.?s\.?a?\b", q):
        return None
    authorized, sponsor = applicant.get("authorized_to_work_in_us"), applicant.get("needs_sponsorship")
    if "sponsor" in q:
        if not asks_right:
            return None if "without" in q else sponsor
        # "Authorized without sponsorship?" is one question. "Authorized, and will you need it?" is two.
        if "without" in q and "will you" not in q and None not in (authorized, sponsor):
            return authorized and not sponsor
        return None
    return authorized if asks_right else None


def pick(answer: str | bool, choices: list[str]) -> str | None:
    """The one choice that means this answer. None if there is no match, or more than one."""
    if isinstance(answer, bool):
        answer = "Yes" if answer else "No"
    wanted = answer.casefold()
    plain = {choice: re.sub(r"\s*\+\d+$", "", choice).casefold() for choice in choices}
    exact = [choice for choice, text in plain.items() if text == wanted]
    starts = [choice for choice, text in plain.items() if re.match(re.escape(wanted) + r"\b", text)]
    return next((group[0] for group in (exact, starts) if len(group) == 1), None)


def _choose(page: Page, field: dict, answer: str | bool) -> None:
    block = page.locator(f"[data-jobradar='{field['mark']}']")
    if field["kind"] == "dropdown":
        box = block.locator("[role=combobox]")
        box.click()
        if isinstance(answer, str):
            box.fill(answer)
        options = page.locator("[role=option]:visible")
        try:
            options.first.wait_for(timeout=4000)
            choices = options.all_inner_texts()
            chosen = pick(answer, [" ".join(c.split()) for c in choices])
            if chosen:
                options.nth([" ".join(c.split()) for c in choices].index(chosen)).click()
                return
        except BrowserError:
            pass  # no suggestions, so the owner answers it
        if isinstance(answer, str):
            box.fill("")
        box.press("Escape")
    elif chosen := pick(answer, field["choices"]):
        nth = field["choices"].index(chosen)
        if field["kind"] == "buttons":
            block.locator("button[data-option]").nth(nth).click()
        else:
            block.locator("input[type=radio], input[type=checkbox]").nth(nth).check(force=True)


def fill_form(page: Page, applicant: dict, remembered: dict[str, list[str]]) -> list[dict]:
    """Fill what we know and highlight the rest. Returns the required questions left."""
    resume = page.locator(RESUME)
    if resume.count():
        resume.first.set_input_files(applicant["resume"])
    # Twice, because a page that is still starting up can clear the first answers.
    for _ in range(2):
        for field in page.evaluate(SCAN):
            if field["value"]:
                continue
            answer = answer_for(field["question"], applicant)
            if field["kind"] == "text":
                # A yes or no typed into a text box would not make sense.
                if isinstance(answer, str) and answer:
                    page.locator(f"[data-jobradar='{field['mark']}']").fill(answer)
                continue
            for value in remembered.get(field["question"], []) if answer in (None, "") else [answer]:
                _choose(page, field, value)
        page.wait_for_timeout(500)
    return mark_missing(page)[1]


def mark_missing(page: Page) -> tuple[list[dict], list[dict]]:
    fields = page.evaluate(SCAN)
    missing = [f for f in fields if f["required"] and not f["value"]]
    page.evaluate(HIGHLIGHT, [f["mark"] for f in missing])
    return fields, missing


def submitted(page: Page) -> bool:
    """True once the employer's site says it received the application."""
    if "greenhouse.io" in page.url:
        return page.url.split("?")[0].endswith("/confirmation")
    return page.locator(".ashby-application-form-success-container").count() > 0


def job_from_title(title: str) -> tuple[str, str]:
    """Greenhouse: "Job Application for Agent at Acme". Ashby: "Agent @ Acme"."""
    found = re.fullmatch(r"Job Application for (.+) at (.+)", title) or re.fullmatch(r"(.+) @ (.+)", title)
    return (found[1].strip(), found[2].strip()) if found else (title.strip() or "Job", "Unknown company")


def tracked(conn: sqlite3.Connection, url: str, job_key: str | None) -> dict | None:
    return next((a for a in db.applications(conn)
                 if (job_key and a["job_key"] == job_key) or form_url(a["url"]) == url), None)


def record_applied(conn: sqlite3.Connection, state: dict) -> None:
    now = datetime.now(UTC).isoformat()
    if existing := tracked(conn, state["url"], state["job_key"]):
        db.update_application(conn, existing["id"], "applied", None, now)
        return
    job = db.find_job(conn, state["job_key"]) if state["job_key"] else None
    db.add_application(conn, {
        "job_key": job.key if job else None,
        "title": job.title if job else state["title"],
        "company": (job.company or job.board) if job else state["company"],
        "location": job.location if job else "",
        "url": job.url if job else state["url"],
    }, "applied", now)


class Applier:
    """Runs one application at a time. `state` is what the dashboard shows."""

    def __init__(self, applicant: dict, db_path: str | Path, answers_path: Path):
        self.applicant, self.db_path, self.answers_path = applicant, db_path, answers_path
        self.state: dict | None = None
        self._lock = threading.Lock()

    def start(self, url: str, job_key: str | None, resume: str | None = None) -> bool:
        """Returns False if another form is still open."""
        with self._lock:
            if self.state and self.state["step"] in ("opening", "ready"):
                return False
            self.state = {"step": "opening", "url": url, "job_key": job_key, "title": "", "company": "",
                          "resume": resume or "", "missing": [], "message": ""}
        threading.Thread(target=self._run, daemon=True).start()
        return True

    def _run(self) -> None:
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="chrome", headless=False)
                page = browser.new_page(no_viewport=True)
                self._fill_and_wait(page)
                if self.state["step"] == "applied":
                    page.wait_for_timeout(5000)  # time to read the confirmation
        except Exception as exc:  # shown on the dashboard instead of a stuck "opening"
            if self.state["step"] == "opening":
                missing_chrome = "is not found" in str(exc)
                self.state |= {"step": "failed", "message": "Google Chrome is not installed." if missing_chrome
                               else "The form could not be filled in. Open the job and apply by hand."}
            elif self.state["step"] == "ready":
                self.state["step"] = "closed"
            if not isinstance(exc, BrowserError):
                raise

    def _fill_and_wait(self, page: Page) -> None:
        page.goto(self.state["url"], wait_until="load")
        try:
            page.locator(RESUME).first.wait_for(state="attached", timeout=15000)
        except BrowserError:
            self.state |= {"step": "failed", "message": "No form found. The job may be closed."}
            return
        # A closed or moved job can send us to another site. Never type details there.
        if form_url(page.url) != self.state["url"]:
            self.state |= {"step": "failed", "message": "That link leads to a different site, so nothing was filled in."}
            return
        page.wait_for_timeout(1500)  # lets the page finish starting up
        title, company = job_from_title(page.title())
        remembered = json.loads(self.answers_path.read_text("utf-8")) if self.answers_path.is_file() else {}
        resume = choose_resume(self.applicant["resumes"], title, self.state["resume"])
        missing = fill_form(page, self.applicant | {"resume": resume["file"]}, remembered)
        self.state |= {"step": "ready", "title": title, "company": company, "resume": resume["name"],
                       "missing": [f["question"] for f in missing]}
        fields = []
        while not page.is_closed():
            try:
                if submitted(page):
                    self._remember(fields, remembered)
                    conn = db.connect(self.db_path)
                    try:
                        record_applied(conn, self.state)
                    finally:
                        conn.close()
                    self.state |= {"step": "applied", "missing": []}
                    return
                if form_url(page.url) == self.state["url"]:
                    fields, missing = mark_missing(page)
                    self.state["missing"] = [f["question"] for f in missing]
                page.wait_for_timeout(1000)
            except BrowserError:
                if page.is_closed() or not page.context.browser.is_connected():
                    break
                page.wait_for_timeout(500)  # the page was changing while we looked
        self.state["step"] = "closed"

    def _remember(self, fields: list[dict], remembered: dict) -> None:
        """Keep choices the owner made, for the next form that asks the same question."""
        for field in fields:
            if OWNER_ONLY.search(field["question"]):
                continue
            if field["kind"] in CHOICES and field["value"] and answer_for(field["question"], self.applicant) is None:
                remembered[field["question"]] = field["value"]
        self.answers_path.write_text(json.dumps(remembered, indent=2, ensure_ascii=False), "utf-8")
