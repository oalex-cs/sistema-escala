import hmac
import secrets
from datetime import timedelta

from flask import redirect, render_template, request, session, url_for

from .responses import json_error

CSRF_SESSION_KEY = "_csrf_token"
CSRF_FORM_FIELD = "_csrf_token"
CSRF_HEADER = "X-CSRF-Token"
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def configure_security(app) -> None:
    app.config.update(
        MAX_CONTENT_LENGTH=1_000_000,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
        SESSION_COOKIE_NAME="escala_session",
    )

    @app.context_processor
    def inject_csrf_token():
        return {"csrf_token": get_csrf_token}

    @app.before_request
    def protect_admin_csrf():
        if request.method not in UNSAFE_METHODS:
            return None

        endpoint = request.endpoint or ""
        if not endpoint.startswith("admin."):
            return None

        if is_valid_csrf_request():
            return None

        if endpoint == "admin.login_submit":
            return (
                render_template(
                    "login.html",
                    error="Sessao expirada. Recarregue a pagina e tente novamente.",
                    next_url=request.form.get("next") or url_for("admin.dashboard"),
                ),
                400,
            )

        if endpoint == "admin.logout_submit":
            session.clear()
            return redirect(url_for("admin.login_page"))

        return json_error(
            "Sessao expirada. Recarregue a pagina e tente novamente.",
            code="csrf_invalid",
            status=400,
        )

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=()",
        )
        response.headers.setdefault(
            "Content-Security-Policy",
            (
                "default-src 'self'; "
                "script-src 'self'; "
                "style-src 'self'; "
                "img-src 'self' data:; "
                "font-src 'self'; "
                "connect-src 'self'; "
                "base-uri 'self'; "
                "form-action 'self'; "
                "frame-ancestors 'none'"
            ),
        )
        return response


def get_csrf_token() -> str:
    token = session.get(CSRF_SESSION_KEY)
    if not token:
        token = secrets.token_urlsafe(32)
        session[CSRF_SESSION_KEY] = token

    return token


def is_valid_csrf_request() -> bool:
    expected = session.get(CSRF_SESSION_KEY)
    submitted = request.headers.get(CSRF_HEADER) or request.form.get(CSRF_FORM_FIELD)

    if not expected or not submitted:
        return False

    return hmac.compare_digest(str(expected), str(submitted))
