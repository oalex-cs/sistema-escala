from typing import Any

import requests

REQUIRED_TABLES = ("membros", "campanhas", "disponibilidades", "escalas")


class SupabaseRestClient:
    def __init__(self, settings):
        self.url = settings.supabase_url.rstrip("/") if settings.supabase_url else None
        self.key = settings.supabase_key
        self.timeout = settings.request_timeout_seconds

    @property
    def configured(self) -> bool:
        return bool(self.url and self.key)

    @property
    def headers(self) -> dict[str, str]:
        return {
            "apikey": self.key or "",
            "Authorization": f"Bearer {self.key or ''}",
            "Content-Type": "application/json",
        }

    def table_request(
        self,
        method: str,
        table: str,
        params: dict[str, Any] | None = None,
        json: Any = None,
        extra_headers: dict[str, str] | None = None,
    ) -> requests.Response:
        headers = self.headers
        if extra_headers:
            headers.update(extra_headers)

        return requests.request(
            method,
            f"{self.url}/rest/v1/{table}",
            headers=headers,
            params=params,
            json=json,
            timeout=self.timeout,
        )

    def check_table(self, table: str) -> dict[str, Any]:
        if not self.configured:
            return {
                "ok": False,
                "status_code": None,
                "error": "Supabase is not configured.",
            }

        try:
            response = requests.get(
                f"{self.url}/rest/v1/{table}",
                headers=self.headers,
                params={"select": "id", "limit": "1"},
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            return {
                "ok": False,
                "status_code": None,
                "error": exc.__class__.__name__,
            }

        if response.ok:
            return {"ok": True, "status_code": response.status_code}

        return {
            "ok": False,
            "status_code": response.status_code,
            "error": self._extract_error(response),
        }

    @staticmethod
    def _extract_error(response: requests.Response) -> str:
        try:
            body = response.json()
        except ValueError:
            return response.text[:200]

        if isinstance(body, dict):
            return str(body.get("message") or body.get("hint") or body)

        return str(body)[:200]
