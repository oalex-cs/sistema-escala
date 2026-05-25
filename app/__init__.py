from flask import Flask

from .admin import admin_bp
from .config import load_settings
from .errors import register_error_handlers
from .health import health_bp
from .public import public_bp
from .routes import pages_bp
from .security import configure_security


def create_app() -> Flask:
    settings = load_settings()

    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.secret_key = settings.secret_key
    app.config["SETTINGS"] = settings
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=settings.is_production,
    )

    configure_security(app)
    register_error_handlers(app)
    app.register_blueprint(pages_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(public_bp)
    app.register_blueprint(health_bp)

    return app
