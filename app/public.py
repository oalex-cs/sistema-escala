from collections import deque
from threading import Lock
from time import monotonic

from flask import Blueprint, render_template, request

from .campaigns import (
    NoActiveCampaignError,
    ScheduleError,
    get_availability_repository,
    get_campaign_repository,
    validate_availability_dates,
)
from .members import MemberError, get_members_repository
from .responses import json_error, json_success

public_bp = Blueprint("public", __name__)
PUBLIC_SUBMISSION_RATE_LIMIT = 30
PUBLIC_SUBMISSION_RATE_WINDOW_SECONDS = 60
PUBLIC_SUBMISSION_RATE_BUCKET_LIMIT = 512
_public_submission_attempts: dict[str, deque[float]] = {}
_public_submission_rate_lock = Lock()


@public_bp.get("/membro")
def member_form_page():
    return render_template("membro.html")


@public_bp.get("/api/public/campanha")
def public_active_campaign():
    try:
        campaign = get_campaign_repository(current_settings()).get_active()
        return json_success({"campanha": campaign})
    except ScheduleError as error:
        return json_error(error.message, code=error.code, status=error.status_code)


@public_bp.post("/api/public/disponibilidade")
def public_submit_availability():
    limited, retry_after = _public_submission_rate_limited()
    if limited:
        response, status = json_error(
            "Muitas tentativas em pouco tempo. Aguarde um instante e tente novamente.",
            code="rate_limited",
            status=429,
            details={"retry_after": retry_after},
        )
        response.headers["Retry-After"] = str(retry_after)
        return response, status

    data = request.get_json(silent=True) or {}

    try:
        settings = current_settings()
        campaign_repository = get_campaign_repository(settings)
        campaign = campaign_repository.get_active()
        if campaign is None:
            raise NoActiveCampaignError()

        dates = validate_availability_dates(campaign, data.get("datas") or [])
        member = get_members_repository(settings).get_or_create_by_whatsapp(data)
        get_availability_repository(settings).replace_for_member(
            campaign["id"],
            member["id"],
            dates,
        )

        return json_success(
            {
                "campanha": campaign,
                "membro": member,
                "datas": dates,
            },
            status=201,
        )
    except (MemberError, ScheduleError) as error:
        return json_error(error.message, code=error.code, status=error.status_code)


def current_settings():
    from flask import current_app

    return current_app.config["SETTINGS"]


def _public_submission_rate_limited() -> tuple[bool, int]:
    key = _public_submission_rate_key()
    now = monotonic()
    cutoff = now - PUBLIC_SUBMISSION_RATE_WINDOW_SECONDS

    with _public_submission_rate_lock:
        if len(_public_submission_attempts) > PUBLIC_SUBMISSION_RATE_BUCKET_LIMIT:
            _prune_public_submission_rate_buckets(cutoff)

        attempts = _public_submission_attempts.setdefault(key, deque())
        while attempts and attempts[0] <= cutoff:
            attempts.popleft()

        if len(attempts) >= PUBLIC_SUBMISSION_RATE_LIMIT:
            retry_after = int(PUBLIC_SUBMISSION_RATE_WINDOW_SECONDS - (now - attempts[0]))
            return True, max(1, retry_after)

        attempts.append(now)
        return False, 0


def _prune_public_submission_rate_buckets(cutoff: float) -> None:
    for key, attempts in list(_public_submission_attempts.items()):
        while attempts and attempts[0] <= cutoff:
            attempts.popleft()

        if not attempts:
            _public_submission_attempts.pop(key, None)


def _public_submission_rate_key() -> str:
    forwarded_for = request.headers.get("X-Forwarded-For", "")
    forwarded_ip = forwarded_for.split(",", 1)[0].strip()
    real_ip = request.headers.get("X-Real-IP", "").strip()
    remote_ip = request.remote_addr or "unknown"
    user_agent = request.headers.get("User-Agent", "").strip()[:80]
    return f"{forwarded_ip or real_ip or remote_ip}:{user_agent}"
