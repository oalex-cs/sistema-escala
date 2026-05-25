import os
import re
import tempfile
import unittest
from pathlib import Path

import app.public as public_module
from app import create_app


ENV_KEYS = (
    "ADMIN_PASSWORD",
    "SECRET_KEY",
    "SUPABASE_URL",
    "SUPABASE_KEY",
    "APP_ENV",
    "VERCEL_ENV",
    "LOCAL_DATA_DIR",
)
FORM_CSRF_RE = re.compile(r'name="_csrf_token" value="([^"]+)"')
META_CSRF_RE = re.compile(r'name="csrf-token" content="([^"]+)"')


class ProductionReadinessTest(unittest.TestCase):
    def setUp(self):
        self.original_env = {key: os.environ.get(key) for key in ENV_KEYS}

    def tearDown(self):
        for key, value in self.original_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def configure_env(self, local_data_dir: str, app_env: str = "development") -> None:
        os.environ["ADMIN_PASSWORD"] = "admin-secret"
        os.environ["SECRET_KEY"] = "test-secret-key-with-enough-entropy"
        os.environ["APP_ENV"] = app_env
        os.environ["LOCAL_DATA_DIR"] = local_data_dir
        os.environ.pop("VERCEL_ENV", None)
        os.environ.pop("SUPABASE_URL", None)
        os.environ.pop("SUPABASE_KEY", None)

    def login(self, client) -> str:
        login_page = client.get("/login")
        self.assertEqual(login_page.status_code, 200)
        login_token = self.extract_form_csrf(login_page.data)

        response = client.post(
            "/login",
            data={
                "password": "admin-secret",
                "next": "/admin",
                "_csrf_token": login_token,
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        return self.extract_meta_csrf(response.data)

    @staticmethod
    def extract_form_csrf(body: bytes) -> str:
        match = FORM_CSRF_RE.search(body.decode("utf-8"))
        if not match:
            raise AssertionError("CSRF token not found in form.")

        return match.group(1)

    @staticmethod
    def extract_meta_csrf(body: bytes) -> str:
        match = META_CSRF_RE.search(body.decode("utf-8"))
        if not match:
            raise AssertionError("CSRF token not found in admin meta tag.")

        return match.group(1)

    def test_health_reports_not_ready_without_supabase(self):
        with tempfile.TemporaryDirectory() as data_dir:
            self.configure_env(data_dir, app_env="production")
            app = create_app()

            response = app.test_client().get("/api/health")
            payload = response.get_json()

            self.assertEqual(response.status_code, 503)
            self.assertFalse(payload["ok"])
            self.assertTrue(payload["admin"]["configured"])
            self.assertTrue(payload["secret_key"]["configured"])
            self.assertFalse(payload["supabase"]["configured"])

    def test_production_does_not_write_local_fallback_when_supabase_is_missing(self):
        with tempfile.TemporaryDirectory() as data_dir:
            self.configure_env(data_dir, app_env="production")
            app = create_app()

            with app.test_client() as client:
                self.login(client)
                response = client.get("/api/membros")
                payload = response.get_json()

            self.assertEqual(response.status_code, 503)
            self.assertEqual(payload["error"]["code"], "persistence_unavailable")
            self.assertFalse((Path(data_dir) / "membros.json").exists())

    def test_admin_mutations_require_csrf_header(self):
        with tempfile.TemporaryDirectory() as data_dir:
            self.configure_env(data_dir)
            app = create_app()

            with app.test_client() as client:
                csrf_token = self.login(client)

                response = client.post(
                    "/api/membros",
                    json={"nome": "Maria Souza", "whatsapp": "11999999999"},
                )
                payload = response.get_json()
                self.assertEqual(response.status_code, 400)
                self.assertEqual(payload["error"]["code"], "csrf_invalid")

                response = client.post(
                    "/api/membros",
                    json={"nome": "Maria Souza", "whatsapp": "11999999999"},
                    headers={"X-CSRF-Token": csrf_token},
                )
                payload = response.get_json()

            self.assertEqual(response.status_code, 201)
            self.assertEqual(payload["data"]["membro"]["nome"], "Maria Souza")

    def test_admin_can_select_campaign_saturdays_with_service(self):
        with tempfile.TemporaryDirectory() as data_dir:
            self.configure_env(data_dir)
            app = create_app()

            with app.test_client() as client:
                csrf_token = self.login(client)
                headers = {"X-CSRF-Token": csrf_token}

                response = client.post(
                    "/api/campanhas",
                    json={"mes": "2026-05", "ativa": True},
                    headers=headers,
                )
                self.assertEqual(response.status_code, 201)

                response = client.post(
                    "/api/public/disponibilidade",
                    json={
                        "nome": "Ana Souza",
                        "whatsapp": "11988887777",
                        "datas": ["2026-05-02", "2026-05-09"],
                    },
                )
                self.assertEqual(response.status_code, 201)

                response = client.post(
                    "/api/campanhas/2026-05/gerar-escala",
                    headers=headers,
                )
                self.assertEqual(response.status_code, 201)

                response = client.put(
                    "/api/campanhas/2026-05/sabados",
                    json={"sabados": ["2026-05-09", "2026-05-23"]},
                    headers=headers,
                )
                payload = response.get_json()
                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    payload["data"]["campanha"]["sabados"],
                    ["2026-05-09", "2026-05-23"],
                )
                self.assertEqual(
                    [item["data"] for item in payload["data"]["escala"]["itens"]],
                    ["2026-05-09", "2026-05-23"],
                )

                response = client.get("/api/campanhas/2026-05/disponibilidades")
                disponibilidades = response.get_json()["data"]["disponibilidades"]
                self.assertEqual(disponibilidades["total_disponibilidades"], 1)
                self.assertEqual(
                    disponibilidades["por_membro"][0]["datas"],
                    [{"data": "2026-05-09", "label": "09/05/2026"}],
                )

                response = client.get("/api/public/campanha")
                campanha_publica = response.get_json()["data"]["campanha"]
                self.assertEqual(
                    campanha_publica["sabados"],
                    ["2026-05-09", "2026-05-23"],
                )

    def test_login_requires_csrf_token(self):
        with tempfile.TemporaryDirectory() as data_dir:
            self.configure_env(data_dir)
            app = create_app()

            with app.test_client() as client:
                response = client.post(
                    "/login",
                    data={"password": "admin-secret", "next": "/admin"},
                )
                self.assertEqual(response.status_code, 400)

                login_page = client.get("/login")
                csrf_token = self.extract_form_csrf(login_page.data)
                response = client.post(
                    "/login",
                    data={
                        "password": "admin-secret",
                        "next": "/admin",
                        "_csrf_token": csrf_token,
                    },
                )

            self.assertEqual(response.status_code, 302)
            self.assertEqual(response.headers["Location"], "/admin")

    def test_login_rejects_external_next_url(self):
        with tempfile.TemporaryDirectory() as data_dir:
            self.configure_env(data_dir)
            app = create_app()

            with app.test_client() as client:
                login_page = client.get("/login?next=https://example.com/admin")
                self.assertEqual(login_page.status_code, 200)
                self.assertIn(
                    'name="next" value="/admin"',
                    login_page.data.decode("utf-8"),
                )
                csrf_token = self.extract_form_csrf(login_page.data)

                response = client.post(
                    "/login",
                    data={
                        "password": "admin-secret",
                        "next": "https://example.com/admin",
                        "_csrf_token": csrf_token,
                    },
                )

            self.assertEqual(response.status_code, 302)
            self.assertEqual(response.headers["Location"], "/admin")

    def test_public_submission_rate_limit_returns_429(self):
        public_module._public_submission_attempts.clear()

        with tempfile.TemporaryDirectory() as data_dir:
            self.configure_env(data_dir)
            app = create_app()

            with app.test_client() as client:
                headers = {
                    "X-Forwarded-For": "203.0.113.10",
                    "User-Agent": "production-readiness-test",
                }
                for _ in range(public_module.PUBLIC_SUBMISSION_RATE_LIMIT):
                    response = client.post(
                        "/api/public/disponibilidade",
                        json={},
                        headers=headers,
                    )
                    self.assertNotEqual(response.status_code, 429)

                response = client.post(
                    "/api/public/disponibilidade",
                    json={},
                    headers=headers,
                )
                payload = response.get_json()

        public_module._public_submission_attempts.clear()
        self.assertEqual(response.status_code, 429)
        self.assertEqual(payload["error"]["code"], "rate_limited")
        self.assertIn("Retry-After", response.headers)


if __name__ == "__main__":
    unittest.main()
