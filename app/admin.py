from flask import Blueprint, Response, redirect, render_template, request, session, url_for

from .auth import admin_required, login_admin, logout_admin, safe_next_path
from .campaigns import (
    ScheduleError,
    format_date_br,
    get_availability_repository,
    get_campaign_repository,
)
from .members import MemberError, get_members_repository
from .responses import json_error, json_success
from .scales import (
    ScaleError,
    align_scale_items_to_campaign,
    build_manual_scale,
    build_scale_csv,
    generate_scale,
    get_scale_repository,
)

admin_bp = Blueprint("admin", __name__)


@admin_bp.get("/login")
def login_page():
    if session.get("admin_authenticated"):
        return redirect(url_for("admin.dashboard"))

    return render_template(
        "login.html",
        error=None,
        next_url=safe_next_path(request.args.get("next")),
    )


@admin_bp.post("/login")
def login_submit():
    next_url = safe_next_path(request.form.get("next"))
    password = request.form.get("password", "")

    result = login_admin(password)
    if result.ok:
        return redirect(next_url)

    return (
        render_template(
            "login.html",
            error=result.message,
            next_url=next_url,
        ),
        result.status_code,
    )


@admin_bp.post("/logout")
def logout_submit():
    logout_admin()
    return redirect(url_for("admin.login_page"))


@admin_bp.get("/admin")
@admin_required
def dashboard():
    return render_template("admin.html")


@admin_bp.get("/api/admin/session")
@admin_required
def admin_session():
    return json_success({"authenticated": True})


@admin_bp.get("/api/membros")
@admin_required
def list_members():
    try:
        repository = get_members_repository(current_settings())
        return json_success({"membros": repository.list()})
    except MemberError as error:
        return json_error(error.message, code=error.code, status=error.status_code)


@admin_bp.post("/api/membros")
@admin_required
def create_member():
    try:
        repository = get_members_repository(current_settings())
        member = repository.create(request.get_json(silent=True) or {})
        return json_success({"membro": member}, status=201)
    except MemberError as error:
        return json_error(error.message, code=error.code, status=error.status_code)


@admin_bp.put("/api/membros/<member_id>")
@admin_required
def update_member(member_id):
    try:
        repository = get_members_repository(current_settings())
        member = repository.update(member_id, request.get_json(silent=True) or {})
        return json_success({"membro": member})
    except MemberError as error:
        return json_error(error.message, code=error.code, status=error.status_code)


@admin_bp.delete("/api/membros/<member_id>")
@admin_required
def delete_member(member_id):
    try:
        repository = get_members_repository(current_settings())
        member = repository.delete(member_id)
        return json_success({"membro": member})
    except MemberError as error:
        return json_error(error.message, code=error.code, status=error.status_code)


@admin_bp.get("/api/campanhas")
@admin_required
def list_campaigns():
    try:
        repository = get_campaign_repository(current_settings())
        return json_success({"campanhas": repository.list()})
    except ScheduleError as error:
        return json_error(error.message, code=error.code, status=error.status_code)


@admin_bp.post("/api/campanhas")
@admin_required
def create_campaign():
    try:
        repository = get_campaign_repository(current_settings())
        campaign = repository.create(request.get_json(silent=True) or {})
        return json_success({"campanha": campaign}, status=201)
    except ScheduleError as error:
        return json_error(error.message, code=error.code, status=error.status_code)


@admin_bp.post("/api/campanhas/<campaign_id>/ativar")
@admin_required
def activate_campaign(campaign_id):
    try:
        repository = get_campaign_repository(current_settings())
        campaign = repository.activate(campaign_id)
        return json_success({"campanha": campaign})
    except ScheduleError as error:
        return json_error(error.message, code=error.code, status=error.status_code)


@admin_bp.put("/api/campanhas/<campaign_id>/sabados")
@admin_required
def update_campaign_saturdays(campaign_id):
    try:
        settings = current_settings()
        payload = request.get_json(silent=True) or {}
        campaign = get_campaign_repository(settings).update_saturdays(
            campaign_id,
            payload.get("sabados"),
        )
        scale_repository = get_scale_repository(settings)
        scale = scale_repository.get(campaign_id)
        if scale is not None:
            items = align_scale_items_to_campaign(campaign, scale)
            scale = scale_repository.save(campaign_id, items)

        return json_success({"campanha": campaign, "escala": scale})
    except (ScheduleError, ScaleError) as error:
        return json_error(error.message, code=error.code, status=error.status_code)


@admin_bp.get("/api/campanhas/<campaign_id>/disponibilidades")
@admin_required
def list_campaign_availabilities(campaign_id):
    try:
        settings = current_settings()
        campaign = get_campaign_repository(settings).get(campaign_id)
        members = get_members_repository(settings).list()
        rows = get_availability_repository(settings).list_for_campaign(campaign_id)
        return json_success(
            {
                "campanha": campaign,
                "disponibilidades": build_availability_summary(
                    campaign,
                    members,
                    rows,
                ),
            }
        )
    except (MemberError, ScheduleError) as error:
        return json_error(error.message, code=error.code, status=error.status_code)


@admin_bp.post("/api/campanhas/<campaign_id>/zerar-respostas")
@admin_required
def clear_campaign_availabilities(campaign_id):
    try:
        settings = current_settings()
        get_campaign_repository(settings).get(campaign_id)
        removed_count = get_availability_repository(settings).clear_campaign(campaign_id)
        return json_success({"removidas": removed_count})
    except ScheduleError as error:
        return json_error(error.message, code=error.code, status=error.status_code)


@admin_bp.post("/api/campanhas/<campaign_id>/gerar-escala")
@admin_required
def generate_campaign_scale(campaign_id):
    try:
        settings = current_settings()
        campaign = get_campaign_repository(settings).get(campaign_id)
        members = get_members_repository(settings).list()
        availability_rows = get_availability_repository(settings).list_for_campaign(campaign_id)
        generated = generate_scale(campaign, members, availability_rows)
        scale = get_scale_repository(settings).save(campaign_id, generated["itens"])
        return json_success({"campanha": campaign, "escala": scale}, status=201)
    except (MemberError, ScheduleError, ScaleError) as error:
        return json_error(error.message, code=error.code, status=error.status_code)


@admin_bp.get("/api/campanhas/<campaign_id>/escala")
@admin_required
def get_campaign_scale(campaign_id):
    try:
        settings = current_settings()
        campaign = get_campaign_repository(settings).get(campaign_id)
        scale = get_scale_repository(settings).get(campaign_id)
        return json_success({"campanha": campaign, "escala": scale})
    except (ScheduleError, ScaleError) as error:
        return json_error(error.message, code=error.code, status=error.status_code)


@admin_bp.put("/api/campanhas/<campaign_id>/escala")
@admin_required
def update_campaign_scale(campaign_id):
    try:
        settings = current_settings()
        campaign = get_campaign_repository(settings).get(campaign_id)
        members = get_members_repository(settings).list()
        payload = request.get_json(silent=True) or {}
        manual_scale = build_manual_scale(campaign, members, payload.get("itens") or [])
        scale = get_scale_repository(settings).save(campaign_id, manual_scale["itens"])
        return json_success({"campanha": campaign, "escala": scale})
    except (MemberError, ScheduleError, ScaleError) as error:
        return json_error(error.message, code=error.code, status=error.status_code)


@admin_bp.get("/api/campanhas/<campaign_id>/exportar-csv")
@admin_required
def export_campaign_scale_csv(campaign_id):
    try:
        settings = current_settings()
        campaign = get_campaign_repository(settings).get(campaign_id)
        scale = get_scale_repository(settings).get(campaign_id)
        if scale is None:
            raise ScaleError(
                "Nenhuma escala salva para exportar.",
                code="scale_not_found",
                status_code=404,
            )

        csv_body = build_scale_csv(campaign, scale)
        filename = f"escala-{campaign['id']}.csv"
        return Response(
            csv_body,
            content_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except (ScheduleError, ScaleError) as error:
        return json_error(error.message, code=error.code, status=error.status_code)


def current_settings():
    from flask import current_app

    return current_app.config["SETTINGS"]


def build_availability_summary(campaign, members, rows):
    members_by_id = {member["id"]: member for member in members}
    allowed_dates = set(campaign["sabados"])
    filtered_rows = [
        row
        for row in rows
        if row["data"] in allowed_dates
    ]
    by_date = [
        {
            "data": saturday,
            "label": format_date_br(saturday),
            "membros": [],
            "total": 0,
        }
        for saturday in campaign["sabados"]
    ]
    by_date_map = {item["data"]: item for item in by_date}
    by_member_map = {}

    for row in filtered_rows:
        member = members_by_id.get(row["membro_id"])
        if member is None:
            member = {
                "id": row["membro_id"],
                "nome": "Membro removido",
                "whatsapp_formatado": "",
                "ativo": False,
            }

        date_item = {
            "data": row["data"],
            "label": format_date_br(row["data"]),
        }

        if row["data"] in by_date_map:
            by_date_map[row["data"]]["membros"].append(member)

        if member["id"] not in by_member_map:
            by_member_map[member["id"]] = {
                "membro": member,
                "datas": [],
                "total": 0,
            }

        by_member_map[member["id"]]["datas"].append(date_item)

    for item in by_date:
        item["membros"].sort(key=lambda member: member["nome"])
        item["total"] = len(item["membros"])

    by_member = sorted(
        by_member_map.values(),
        key=lambda item: item["membro"]["nome"],
    )
    for item in by_member:
        item["datas"].sort(key=lambda availability_date: availability_date["data"])
        item["total"] = len(item["datas"])

    return {
        "total_respostas": len(by_member),
        "total_disponibilidades": len(filtered_rows),
        "por_data": by_date,
        "por_membro": by_member,
    }
