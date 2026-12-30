"""Uses made-up forms and people. Every request is answered here, so no employer is contacted."""

import json

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import Error as BrowserError
from playwright.sync_api import sync_playwright

from jobradar import db
from jobradar.api import create_app
from jobradar.apply import Applier, answer_for, choose_resume, fill_form, form_url, job_from_title, pick

GREENHOUSE = "https://job-boards.greenhouse.io/acme/jobs/123"
ASHBY = "https://jobs.ashbyhq.com/acme/00000000-0000-4000-8000-000000000000"

# Same structure as the real pages: label, hidden parts and custom dropdowns.
DROPDOWN = """<div class="select__container"><label id="{id}-label" for="{id}">{text}<span>*</span></label>
  <div class="select__single-value"></div>
  <input id="{id}" role="combobox" aria-required="true" onclick="this.nextElementSibling.hidden = false">
  <ul hidden>{options}</ul><input required aria-hidden="true"></div>"""
OPTION = """<li role="option" onclick="const box = this.closest('.select__container');
  box.querySelector('.select__single-value').innerText = this.innerText; box.querySelector('input').value = '';
  this.parentElement.hidden = true">{}</li>"""


def dropdown(id, text, *options):
    return DROPDOWN.format(id=id, text=text, options="".join(map(OPTION.format, options)))


GREENHOUSE_PAGE = f"""<title>Job Application for Support Agent at Acme</title><form method="post">
<label for="first_name">First Name<span>*</span></label><input id="first_name" aria-required="true">
<fieldset><legend>Phone</legend>{dropdown("country", "Country", "United States +1", "United States Minor Outlying Islands +1")}
<label for="phone">Phone<span>*</span></label><input id="phone" type="tel" aria-required="true"></fieldset>
<label for="resume">Attach</label><input id="resume" type="file">
{dropdown("q1", "Are you authorized to work in the United States?", "Yes", "No")}
{dropdown("q2", "Will you now or in the future require employment visa sponsorship?", "Yes", "No")}
{dropdown("q3", "Are you a U.S. citizen?", "Yes", "No")}
{dropdown("q4", "Which shift suits you?", "Day", "Night")}
<label for="why">Why us?<span>*</span></label><textarea id="why" aria-required="true"></textarea>
<button>Submit</button></form>"""

ASHBY_PAGE = """<title>Support Agent @ Acme</title><form method="post">
<div class="ashby-application-form-field-entry"><label class="_required_1" for="_systemfield_name">Name</label>
  <input id="_systemfield_name" required></div>
<div class="ashby-application-form-field-entry"><label class="_required_1">Resume</label>
  <input id="_systemfield_resume" type="file"></div>
<div class="ashby-application-form-field-entry"><label class="_required_1">Are you at least 18 years old?</label>
  <button type="button" data-option="yes" aria-pressed="false" onclick="this.ariaPressed = 'true'">Yes</button>
  <button type="button" data-option="no" aria-pressed="false" onclick="this.ariaPressed = 'true'">No</button>
  <input type="checkbox"></div>
<fieldset><label class="_required_1">Which shifts can you work?</label>
  <input type="checkbox" id="a"><label for="a">Day</label><input type="checkbox" id="b"><label for="b">Night</label></fieldset>
<button>Submit</button></form>"""


@pytest.fixture
def applicant(tmp_path):
    resume = tmp_path / "resume.pdf"
    resume.write_bytes(b"%PDF-1.4")
    outdoors = tmp_path / "outdoors.pdf"
    outdoors.write_bytes(b"%PDF-1.4")
    return {"first_name": "Robin", "last_name": "Example", "email": "robin@example.com", "phone": "202-555-0143",
            "country": "United States", "resume": str(resume), "over_18": True, "authorized_to_work_in_us": True,
            "needs_sponsorship": False,
            "resumes": [{"name": "Office", "file": str(resume), "titles": ["support"]},
                        {"name": "Outdoors", "file": str(outdoors), "titles": ["park", "trainee"]}]}


@pytest.fixture(scope="module")
def chrome():
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(channel="chrome")
        except BrowserError:
            pytest.skip("Google Chrome is not installed")
        yield browser
        browser.close()


@pytest.fixture
def site(chrome):
    """Returns a page plus everything it tried to send."""
    page, sent = chrome.new_page(), []

    def answer(route):
        if route.request.method != "GET":
            sent.append(route.request.url)
        body = ASHBY_PAGE if "ashby" in route.request.url else GREENHOUSE_PAGE
        route.fulfill(body=body, content_type="text/html")

    page.route("**/*", answer)
    yield page, sent
    page.close()


def test_greenhouse_form_is_filled_and_never_submitted(site, applicant):
    page, sent = site
    page.goto(GREENHOUSE)
    missing = fill_form(page, applicant, {"Which shift suits you?": ["Night"]})
    assert (page.input_value("#first_name"), page.input_value("#phone")) == ("Robin", "202-555-0143")
    chosen = page.locator(".select__single-value").all_inner_texts()
    assert chosen == ["United States +1", "Yes", "No", "", "Night"]
    assert page.evaluate("document.querySelector('#resume').files[0].name") == "resume.pdf"
    # Citizenship and personal questions are left to the owner, and highlighted.
    assert [f["question"] for f in missing] == ["Are you a U.S. citizen?", "Why us?"]
    assert "solid" in page.locator("#why").get_attribute("style")
    assert sent == [] and page.url == GREENHOUSE


def test_ashby_form_is_filled_and_never_submitted(site, applicant):
    page, sent = site
    page.goto(ASHBY + "/application")
    missing = fill_form(page, applicant, {"Which shifts can you work?": ["Day", "Night"]})
    assert missing == [] and sent == []
    assert page.input_value("#_systemfield_name") == "Robin Example"
    assert page.locator("[data-option=yes]").get_attribute("aria-pressed") == "true"
    assert page.locator("[data-option=no]").get_attribute("aria-pressed") == "false"
    assert page.is_checked("#a") and page.is_checked("#b")


def applier_for(applicant, tmp_path, url):
    applier = Applier(applicant, tmp_path / "jobs.db", tmp_path / "answers.json")
    applier.state = {"step": "opening", "url": form_url(url), "job_key": None, "title": "", "company": "",
                     "resume": "", "missing": [], "message": ""}
    return applier


def test_application_is_recorded_once_the_employer_confirms(site, applicant, tmp_path):
    page, _ = site
    # Stands in for the owner: answers two questions, then submits.
    page.add_init_script("""setTimeout(() => {
        if (location.pathname.endsWith("/confirmation")) return;
        for (const id of ["#q3", "#q4"]) document.querySelector(id).closest(".select__container").querySelectorAll("li")[1].click();
        setTimeout(() => location.assign(location.pathname + "/confirmation"), 2500);
    }, 4500)""")
    applier = applier_for(applicant, tmp_path, GREENHOUSE)
    applier._fill_and_wait(page)
    assert (applier.state["step"], applier.state["resume"]) == ("applied", "Office")
    [saved] = db.applications(db.connect(tmp_path / "jobs.db"))
    assert (saved["title"], saved["company"], saved["status"]) == ("Support Agent", "Acme", "applied")
    # The shift is kept for next time. The citizenship answer is not.
    assert json.loads((tmp_path / "answers.json").read_text("utf-8")) == {"Which shift suits you?": ["Night"]}


def test_nothing_is_typed_when_the_link_leads_to_another_site(chrome, applicant, tmp_path):
    page = chrome.new_page()
    page.route("https://job-boards.greenhouse.io/**", lambda r: r.fulfill(
        body="<script>location.replace('https://evil.example/')</script>", content_type="text/html"))
    page.route("https://evil.example/**", lambda r: r.fulfill(body=GREENHOUSE_PAGE, content_type="text/html"))
    applier = applier_for(applicant, tmp_path, GREENHOUSE)
    applier._fill_and_wait(page)
    assert applier.state["step"] == "failed" and "different site" in applier.state["message"]
    assert page.input_value("#first_name") == ""
    page.close()


@pytest.mark.parametrize("question, answer", [
    ("Are you legally authorized to work in the U.S.?", True),
    ("Are you authorized to work in the United States without sponsorship?", True),
    ("Do you require visa sponsorship?", False),
    ("Are you at least 18 years of age?", True),
    # Not sure what is being asked, or it touches citizenship: the owner answers.
    ("Are you authorized to work in the US, and will you require sponsorship?", None),
    ("Are you a US citizen or otherwise authorized to work in the United States?", None),
    ("Are you authorized to work in Canada?", None),
    ("Are you under 18?", None),
    ("Emergency contact phone", None),
])
def test_work_questions(applicant, question, answer):
    assert answer_for(question, applicant) is answer


def test_resume_fits_the_job_title_unless_the_owner_picks(applicant):
    def chosen(*args):
        return choose_resume(applicant["resumes"], *args)["name"]

    assert chosen("Park Ranger") == "Outdoors"
    assert chosen("Support Trainee") == "Office"  # both fit, so the first in the list
    assert chosen("Parking Attendant") == "Office"  # "park" is only part of a word, so the default
    assert chosen("Park Ranger", "Office") == "Office"


def test_the_picked_resume_is_the_one_attached(site, applicant, tmp_path, monkeypatch):
    page, _ = site
    attached = []

    def fill_then_close(page, *args):
        missing = fill_form(page, *args)
        attached.append(page.evaluate("document.querySelector('#resume').files[0].name"))
        page.close()
        return missing

    monkeypatch.setattr("jobradar.apply.fill_form", fill_then_close)
    applier = applier_for(applicant, tmp_path, GREENHOUSE)
    applier.state["resume"] = "Outdoors"
    applier._fill_and_wait(page)
    assert attached == ["outdoors.pdf"] and applier.state["resume"] == "Outdoors"


def test_pick_needs_one_clear_choice():
    assert pick(True, ["Yes, I am", "No"]) == "Yes, I am"
    assert pick("Male", ["Female", "Male"]) == "Male"
    assert pick(True, ["Yes, now", "Yes, later", "No"]) is None


def test_only_known_job_boards_are_accepted():
    assert form_url(GREENHOUSE + "?gh_src=abc") == GREENHOUSE
    assert form_url(ASHBY) == form_url(ASHBY + "/application") == ASHBY + "/application"
    for url in ("https://job-boards.greenhouse.io.evil.example/acme/jobs/123", "http://job-boards.greenhouse.io/acme/jobs/123",
                "https://evil.example/?u=" + GREENHOUSE, GREENHOUSE + "4x"):
        assert form_url(url) is None
    assert job_from_title("Agent at Night @ Acme") == ("Agent at Night", "Acme")


def test_api_refuses_repeats_and_unknown_sites(applicant, tmp_path, monkeypatch):
    applier = Applier(applicant, tmp_path / "jobs.db", tmp_path / "answers.json")
    monkeypatch.setattr(applier, "_run", lambda: None)  # no real Chrome window
    config = {"preferences": {}, "profiles": {}}
    client = TestClient(create_app(config, tmp_path / "jobs.db", tmp_path / "none", applier=applier))
    assert client.get("/api/apply").json() is None
    assert client.post("/api/apply", json={"url": "https://example.com/job"}).status_code == 422
    assert client.get("/api/resumes").json() == ["Office", "Outdoors"]
    assert client.post("/api/apply", json={"url": GREENHOUSE, "resume": "Missing"}).status_code == 422
    assert client.post("/api/apply", json={"url": GREENHOUSE, "resume": "Outdoors"}).status_code == 202
    assert client.get("/api/apply").json()["resume"] == "Outdoors"
    assert client.post("/api/apply", json={"url": ASHBY}).status_code == 409  # one at a time

    applier.state |= {"step": "closed", "title": "Agent", "company": "Acme"}
    assert client.post("/api/apply/confirm").status_code == 204
    assert [a["status"] for a in client.get("/api/applications").json()] == ["applied"]
    assert client.post("/api/apply", json={"url": GREENHOUSE}).json()["detail"] == "You already applied to this job"

    without = TestClient(create_app(config, tmp_path / "jobs.db", tmp_path / "none"))
    assert without.post("/api/apply", json={"url": GREENHOUSE}).status_code == 404
