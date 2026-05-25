from typing import Any

from flask import jsonify


def json_success(data: Any = None, status: int = 200, **meta: Any):
    payload: dict[str, Any] = {"ok": True}

    if data is not None:
        payload["data"] = data

    payload.update(meta)
    return jsonify(payload), status


def json_error(
    message: str,
    code: str = "error",
    status: int = 400,
    details: Any = None,
):
    payload: dict[str, Any] = {
        "ok": False,
        "error": {
            "code": code,
            "message": message,
        },
    }

    if details is not None:
        payload["error"]["details"] = details

    return jsonify(payload), status
