"""Exercise the hosted boundary with independent browser sessions."""

import re
from datetime import date, datetime, timedelta

import pytest

from planner.adherence import LogRow, write_log
from planner.hosted import create_hosted
from planner.service import Workspace
from planner.web import create_app


def token(response):
    assert response.status_code == 200
    return re.search(r'name="token" value="([^"]+)"', response.text)[1]


def test_fresh_install_without_mock_clock(tmp_path):
    ws = Workspace(tmp_path / "profile.yaml", tmp_path / "out")
    client = create_app(ws).test_client()
    first = client.get("/", follow_redirects=True)
    assert "Set up your week" in first.text
    assert "Sports centre" in client.get("/setup?sample=1").text
    result = client.post("/setup", data={"mode": "form", "token": token(first)},
                         headers={"Accept": "application/json"})
    assert "Not saved" in result.json["error"]
    assert not ws.config_path.exists()


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("TRI_DATA", str(tmp_path))
    monkeypatch.setenv("TRI_SECRET", "s" * 48)
    monkeypatch.setenv("TRI_INVITES", "a" * 48 + " " + "b" * 48)
    app = create_hosted()
    app.testing = True
    return app


def signed_in(app, key):
    client = app.test_client()
    assert client.get("/").location == "/login"
    csrf = token(client.get("/login"))
    assert client.post("/login", data={"token": csrf, "code": "wrong"}).status_code == 200
    assert client.get("/week").location == "/login"
    page = client.post("/login", data={"token": csrf, "code": key * 48}, follow_redirects=True)
    assert "Settings file" not in page.text
    assert "Garmin Connect" not in page.text
    return client, token(page)


def test_private_workspaces_and_logout(app):
    alice, a = signed_in(app, "a")
    bob, b = signed_in(app, "b")
    form = {"mode": "form", "token": a, "athlete": "Alice", "loc-0-name": "Home",
            "loc-0-kit": ["road_bike", "outdoor_run"], "slot-mon-start": "07:00",
            "slot-mon-end": "09:00", "slot-mon-loc": "Home", "timezone": "Asia/Tokyo"}
    assert bob.post("/setup", data=form).status_code == 400
    assert alice.post("/setup", data=form).location == "/week"
    assert 'selected>Asia/Tokyo' in alice.get("/setup").text
    week = "2026-12-14"
    assert alice.post("/week/plan", data={"token": a, "week": week}).status_code == 302
    path = f"/files/{week}/plan.ics"
    assert b"BEGIN:VCALENDAR" in alice.get(path).data
    assert "Alice" not in bob.get("/setup").text
    assert bob.post("/setup", data={**form, "token": b, "athlete": "Bob"}).location == "/week"
    assert bob.get(path).status_code == 404
    assert "Alice" in alice.get("/setup").text
    assert alice.post("/logout", data={"token": a}).location == "/login"
    assert alice.get(path).location == "/login"


def test_local_integrations_cannot_be_used_online(app):
    client, csrf = signed_in(app, "a")
    for path in ["/garmin/key", "/sync", "/garmin/heart-rates", "/import", "/import/watch"]:
        assert client.post(path, data={"token": csrf}).status_code == 404
    for extra in [{"mode": "raw"}, {"watch_folder": "/tmp"}, {"experiment": "1"}]:
        assert client.post("/setup", data={"token": csrf, "mode": "form", **extra}).status_code == 400


def test_streak_ignores_future_plans_and_stops_at_missing_week(tmp_path):
    from pathlib import Path

    ws = Workspace(Path(__file__).parents[1] / "examples/joe.yaml", tmp_path)
    monday = date(2026, 12, 14)
    rows = []
    for offset in [-4, -2, -1, 0, 1]:
        day = monday + timedelta(weeks=offset)
        rows.append(LogRow(on=day, week=day, session_id="run", discipline="run",
                           slot_key="am", planned_min=60, actual_min=30 if offset < 0 else 0,
                           status="done" if offset < 0 else "no_response"))
    write_log(ws.log_path, rows)
    page = create_app(ws, now=lambda: datetime(2026, 12, 15)).test_client().get("/progress")
    assert "2 / 6" in page.text
    assert "21 Dec" not in page.text
