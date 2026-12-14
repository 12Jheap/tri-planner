"""Invite-only WSGI entry point. No server-side watch or personal Garmin access."""

from __future__ import annotations

import hashlib
import os
from datetime import timedelta
from pathlib import Path

from flask import Flask, abort, g, redirect, render_template, request, session, url_for
from werkzeug.local import LocalProxy
from werkzeug.wrappers import Response

from planner.service import Workspace
from planner.web import create_app


def create_hosted() -> Flask:
    """Use one serial WSGI worker while the store is file-backed."""
    root = Path(os.environ["TRI_DATA"]).resolve()
    secret = os.environ["TRI_SECRET"]
    invites = os.environ["TRI_INVITES"].split()
    if (len(secret) < 32 or not invites or len(set(invites)) != len(invites)
            or any(len(code) < 32 or code == secret for code in invites)):
        raise ValueError("Use distinct random secrets and invite codes of 32+ characters.")
    accounts = {hashlib.sha256(code.encode()).hexdigest() for code in invites}
    app = Flask("planner")
    app.config.update(
        SECRET_KEY=secret, SESSION_COOKIE_SECURE=True, SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_NAME="__Host-tri", PERMANENT_SESSION_LIFETIME=timedelta(days=7),
        MAX_CONTENT_LENGTH=128 * 1024,
    )

    @app.before_request
    def authenticate() -> Response | None:
        if request.endpoint in {"static", "login"}:
            return None
        account = session.get("account")
        if account not in accounts:
            return redirect(url_for("login"))
        if request.endpoint in {"sync", "garmin_key", "garmin_hr", "garmin_hr_apply",
                                "import_files", "import_watch"}:
            abort(404)
        if request.endpoint == "setup_save" and (
            request.form.get("mode") != "form" or request.form.get("watch_folder")
            or request.form.get("experiment")
        ):
            abort(400)
        folder = root / account
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        g.workspace = Workspace(folder / "profile.yaml", folder / "out")
        return None

    @app.route("/login", methods=["GET", "POST"])
    def login() -> str | Response:
        if request.method == "POST":
            digest = hashlib.sha256(request.form.get("code", "").strip().encode()).hexdigest()
            if digest in accounts:
                session.clear()
                session.permanent = True
                session["account"] = digest
                return redirect(url_for("today"))
        return render_template("login.html", failed=request.method == "POST")

    @app.post("/logout")
    def logout() -> Response:
        session.clear()
        return redirect(url_for("login"))

    @app.after_request
    def protect(response: Response) -> Response:
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    return create_app(LocalProxy(lambda: g.workspace), hosted_app=app)
