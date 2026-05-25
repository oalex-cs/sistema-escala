from flask import Blueprint, current_app

from .supabase import REQUIRED_TABLES, SupabaseRestClient

health_bp = Blueprint("health", __name__)


@health_bp.get("/api/health")
def health_check():
    settings = current_app.config["SETTINGS"]
    supabase = SupabaseRestClient(settings)

    tables = {}
    if supabase.configured:
        for table in REQUIRED_TABLES:
            tables[table] = supabase.check_table(table)
    else:
        for table in REQUIRED_TABLES:
            tables[table] = {
                "ok": False,
                "status_code": None,
                "error": "SUPABASE_URL and SUPABASE_KEY are required.",
            }

    tables_accessible = all(result["ok"] for result in tables.values())
    ok = bool(
        settings.admin_configured
        and settings.secret_key_configured
        and supabase.configured
        and tables_accessible
    )

    payload = {
        "ok": ok,
        "app": {
            "online": True,
            "environment": settings.environment,
        },
        "admin": {
            "configured": settings.admin_configured,
        },
        "secret_key": {
            "configured": settings.secret_key_configured,
        },
        "supabase": {
            "configured": supabase.configured,
            "url_configured": bool(settings.supabase_url),
            "key_configured": bool(settings.supabase_key),
            "tables_accessible": tables_accessible,
            "tables": tables,
        },
    }

    return payload, 200 if ok else 503
