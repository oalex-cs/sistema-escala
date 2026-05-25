from flask import Blueprint, current_app, render_template

pages_bp = Blueprint("pages", __name__)


@pages_bp.get("/")
def index():
    settings = current_app.config["SETTINGS"]
    return render_template("index.html", environment=settings.environment)
