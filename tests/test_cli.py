import sys

import pytest

from jobradar import cli
from jobradar.sources import SourceError

CONFIG = {"sources": {"lever": ["good", "bad"]}}


def test_only_the_board_that_failed_is_downloaded_again(tmp_path, monkeypatch):
    asked, broken = [], {"bad"}

    def download(client, source, board):
        asked.append(board)
        if board in broken:
            raise SourceError("HTTP 503")
        return []

    monkeypatch.setattr(cli, "fetch_board", download)
    path = str(tmp_path / "jobs.db")
    cli.fetch_due(CONFIG, path, hours=24)
    assert sorted(asked) == ["bad", "good"]

    asked.clear()
    broken.clear()
    cli.fetch_due(CONFIG, path, hours=24)
    assert asked == ["bad"]

    asked.clear()
    cli.fetch_due(CONFIG, path, hours=24)
    assert asked == []


def test_downloads_carry_on_after_the_database_cannot_be_opened(monkeypatch):
    class Stop(Exception):
        pass

    connects, waits = [], []

    def connect(path):
        connects.append(path)
        raise OSError("disk problem")

    def sleep(seconds):
        waits.append(seconds)
        if len(waits) == 2:
            raise Stop

    monkeypatch.setattr(cli.db, "connect", connect)
    monkeypatch.setattr(cli.time, "sleep", sleep)
    with pytest.raises(Stop):
        cli.keep_fresh(CONFIG, "jobs.db", 24)
    assert len(connects) == 2


def test_unknown_source_is_reported_before_anything_starts(tmp_path, monkeypatch, capsys):
    config = tmp_path / "config.toml"
    config.write_text('[sources]\nlevr = ["acme"]\n[preferences]\n')
    monkeypatch.setattr(sys, "argv", ["jobradar", "--config", str(config), "--about-me", str(tmp_path / "none"), "serve"])
    with pytest.raises(SystemExit):
        cli.main()
    assert "unknown source" in capsys.readouterr().err

def test_a_missing_resume_is_reported_at_the_start(tmp_path):
    settings = tmp_path / "applicant.toml"
    person = 'first_name = "Robin"\nlast_name = "Example"\nemail = "robin@example.com"\nphone = "202-555-0143"\n'
    for resumes, problem in [("", "needs resumes"), ("resumes = []", "at least one"),
                             ('[[resumes]]\nname = "Office"', "needs file"),
                             ('[[resumes]]\nname = "Office"\nfile = "gone.pdf"', "no resume at")]:
        settings.write_text(person + resumes)
        with pytest.raises(ValueError, match=problem):
            cli.read_applicant(settings)
