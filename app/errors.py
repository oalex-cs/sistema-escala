from flask import Flask
from werkzeug.exceptions import HTTPException

from .responses import json_error


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(HTTPException)
    def handle_http_error(error: HTTPException):
        code = error.name.lower().replace(" ", "_")
        return json_error(error.description, code=code, status=error.code or 500)

    @app.errorhandler(Exception)
    def handle_unexpected_error(error: Exception):
        app.logger.exception("Unhandled application error")
        return json_error(
            "Erro interno do servidor.",
            code="internal_error",
            status=500,
        )
