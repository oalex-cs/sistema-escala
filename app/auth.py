import hmac
from dataclasses import dataclass
from functools import wraps
from urllib.parse import urlparse

from flask import current_app, redirect, request, session, url_for

from .responses import json_error

ADMIN_SESSION_KEY = "admin_authenticated"


@dataclass(frozen=True)
class AuthResult:
    ok: bool
    message: str | None = None
    status_code: int = 200


def login_admin(password: str) -> AuthResult:
    settings = current_app.config["SETTINGS"]

    if not settings.admin_configured:
        session.pop(ADMIN_SESSION_KEY, None)
        return AuthResult(
            ok=False,
            message="ADMIN_PASSWORD nao esta configurada.",
            status_code=503,
        )

    if not hmac.compare_digest(password, settings.admin_password or ""):
        session.pop(ADMIN_SESSION_KEY, None)
        return AuthResult(
            ok=False,
            message="Senha invalida.",
            status_code=401,
        )

    session.clear()
    session[ADMIN_SESSION_KEY] = True
    session.permanent = True
    return AuthResult(ok=True)


def logout_admin() -> None:
    session.clear()


def is_admin_authenticated() -> bool:
    return bool(session.get(ADMIN_SESSION_KEY))


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if is_admin_authenticated():
            return view(*args, **kwargs)

        if _wants_json_response():
            return json_error(
                "Autenticacao administrativa obrigatoria.",
                code="admin_auth_required",
                status=401,
            )

        login_url = url_for("admin.login_page", next=_safe_next_path())
        return redirect(login_url)

    return wrapped


def safe_next_path(next_url: str | None) -> str:
    if not next_url:
        return url_for("admin.dashboard")

    next_url = str(next_url).strip()
    parsed = urlparse(next_url)

    if (
        not next_url
        or "\r" in next_url
        or "\n" in next_url
        or parsed.scheme
        or parsed.netloc
        or not next_url.startswith("/")
        or next_url.startswith(("//", "/\\"))
    ):
        return url_for("admin.dashboard")

    return next_url


def _wants_json_response() -> bool:
    if request.path.startswith("/api/"):
        return True

    best_match = request.accept_mimetypes.best_match(["application/json", "text/html"])
    return (
        best_match == "application/json"
        and request.accept_mimetypes[best_match]
        > request.accept_mimetypes["text/html"]
    )


def _safe_next_path() -> str:
    next_url = request.full_path if request.query_string else request.path
    return safe_next_path(next_url)
