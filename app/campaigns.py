from __future__ import annotations

import calendar
import json
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import requests

from .supabase import SupabaseRestClient

CAMPAIGN_SELECT = "id,ano,mes,nome,sabados,ativa,created_at,updated_at"
AVAILABILITY_SELECT = "id,membro_id,campanha_id,data,created_at"
MONTH_NAMES = {
    1: "Janeiro",
    2: "Fevereiro",
    3: "Marco",
    4: "Abril",
    5: "Maio",
    6: "Junho",
    7: "Julho",
    8: "Agosto",
    9: "Setembro",
    10: "Outubro",
    11: "Novembro",
    12: "Dezembro",
}


class ScheduleError(Exception):
    def __init__(self, message: str, code: str = "schedule_error", status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class CampaignNotFoundError(ScheduleError):
    def __init__(self):
        super().__init__(
            "Campanha nao encontrada.",
            code="campaign_not_found",
            status_code=404,
        )


class CampaignExistsError(ScheduleError):
    def __init__(self):
        super().__init__(
            "Ja existe uma campanha para este mes.",
            code="campaign_exists",
            status_code=409,
        )


class NoActiveCampaignError(ScheduleError):
    def __init__(self):
        super().__init__(
            "Nenhuma campanha ativa no momento.",
            code="no_active_campaign",
            status_code=404,
        )


class SchedulePersistenceUnavailableError(ScheduleError):
    def __init__(self):
        super().__init__(
            "Supabase nao esta configurado para persistencia em producao.",
            code="persistence_unavailable",
            status_code=503,
        )


@dataclass(frozen=True)
class CampaignRepositoryFactory:
    settings: Any

    def create(self):
        if self.settings.supabase_configured:
            return SupabaseCampaignRepository(self.settings)

        if self.settings.is_production:
            raise SchedulePersistenceUnavailableError()

        return LocalCampaignRepository(self.settings.local_data_dir / "campanhas.json")


@dataclass(frozen=True)
class AvailabilityRepositoryFactory:
    settings: Any

    def create(self):
        if self.settings.supabase_configured:
            return SupabaseAvailabilityRepository(self.settings)

        if self.settings.is_production:
            raise SchedulePersistenceUnavailableError()

        return LocalAvailabilityRepository(
            self.settings.local_data_dir / "disponibilidades.json"
        )


def get_campaign_repository(settings):
    return CampaignRepositoryFactory(settings).create()


def get_availability_repository(settings):
    return AvailabilityRepositoryFactory(settings).create()


def build_campaign_payload(data: dict[str, Any]) -> dict[str, Any]:
    raw_month = str(data.get("mes") or data.get("id") or "").strip()
    if not raw_month:
        raise ScheduleError("Mes da campanha e obrigatorio.", code="invalid_campaign")

    try:
        ano, mes = [int(part) for part in raw_month.split("-", 1)]
    except ValueError as exc:
        raise ScheduleError(
            "Mes da campanha deve estar no formato AAAA-MM.",
            code="invalid_campaign",
        ) from exc

    if ano < 2000 or ano > 2100 or mes < 1 or mes > 12:
        raise ScheduleError("Mes da campanha e invalido.", code="invalid_campaign")

    campaign_id = f"{ano:04d}-{mes:02d}"
    return {
        "id": campaign_id,
        "ano": ano,
        "mes": mes,
        "nome": campaign_name(ano, mes),
        "sabados": calculate_saturdays(ano, mes),
        "ativa": parse_bool(data.get("ativa", True)),
    }


def calculate_saturdays(ano: int, mes: int) -> list[str]:
    _, last_day = calendar.monthrange(ano, mes)
    return [
        date(ano, mes, day).isoformat()
        for day in range(1, last_day + 1)
        if date(ano, mes, day).weekday() == 5
    ]


def campaign_name(ano: int, mes: int) -> str:
    return f"{MONTH_NAMES[mes]} de {ano}"


def format_date_br(value: str) -> str:
    parsed = date.fromisoformat(value)
    return parsed.strftime("%d/%m/%Y")


def serialize_campaign(campaign: dict[str, Any]) -> dict[str, Any]:
    sabados = list(campaign.get("sabados") or [])
    todos_sabados = calculate_saturdays(
        int(campaign.get("ano")),
        int(campaign.get("mes")),
    )
    return {
        "id": campaign.get("id"),
        "ano": campaign.get("ano"),
        "mes": campaign.get("mes"),
        "nome": campaign.get("nome"),
        "sabados": sabados,
        "sabados_formatados": [
            {"data": saturday, "label": format_date_br(saturday)}
            for saturday in sabados
        ],
        "todos_sabados": todos_sabados,
        "todos_sabados_formatados": [
            {"data": saturday, "label": format_date_br(saturday)}
            for saturday in todos_sabados
        ],
        "ativa": bool(campaign.get("ativa")),
        "created_at": campaign.get("created_at"),
        "updated_at": campaign.get("updated_at"),
    }


def build_campaign_saturdays_update(
    campaign: dict[str, Any],
    dates: list[str],
) -> list[str]:
    if not isinstance(dates, list):
        raise ScheduleError(
            "Sabados da campanha devem ser enviados em lista.",
            code="invalid_campaign_saturdays",
        )

    all_saturdays = calculate_saturdays(int(campaign["ano"]), int(campaign["mes"]))
    allowed = set(all_saturdays)
    selected = set()

    for raw_date in dates:
        value = str(raw_date).strip()
        if not value:
            continue

        if value not in allowed:
            raise ScheduleError(
                "Data informada nao pertence aos sabados desta campanha.",
                code="invalid_campaign_saturday",
            )

        selected.add(value)

    return [
        saturday
        for saturday in all_saturdays
        if saturday in selected
    ]


def validate_availability_dates(campaign: dict[str, Any], dates: list[str]) -> list[str]:
    allowed = set(campaign.get("sabados") or [])
    unique_dates = []

    for raw_date in dates:
        value = str(raw_date).strip()
        if value in unique_dates:
            continue

        if value not in allowed:
            raise ScheduleError(
                "Data informada nao pertence a campanha ativa.",
                code="invalid_availability_date",
            )

        unique_dates.append(value)

    return unique_dates


def parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value

    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "on", "sim", "yes"}

    return bool(value)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class LocalCampaignRepository:
    def __init__(self, path: Path):
        self.path = path

    def list(self) -> list[dict[str, Any]]:
        campaigns = self._read()
        campaigns.sort(key=lambda campaign: campaign["id"], reverse=True)
        return [serialize_campaign(campaign) for campaign in campaigns]

    def get(self, campaign_id: str) -> dict[str, Any]:
        campaign = self._find(campaign_id)
        if campaign is None:
            raise CampaignNotFoundError()

        return serialize_campaign(campaign)

    def get_active(self) -> dict[str, Any] | None:
        for campaign in self._read():
            if campaign.get("ativa"):
                return serialize_campaign(campaign)

        return None

    def create(self, data: dict[str, Any]) -> dict[str, Any]:
        payload = build_campaign_payload(data)
        campaigns = self._read()
        if any(campaign["id"] == payload["id"] for campaign in campaigns):
            raise CampaignExistsError()

        now = now_iso()
        campaign = {
            "created_at": now,
            "updated_at": now,
            **payload,
        }

        if campaign["ativa"]:
            for existing in campaigns:
                existing["ativa"] = False
                existing["updated_at"] = now

        campaigns.append(campaign)
        self._write(campaigns)
        return serialize_campaign(campaign)

    def activate(self, campaign_id: str) -> dict[str, Any]:
        campaigns = self._read()
        target = None
        now = now_iso()

        for campaign in campaigns:
            campaign["ativa"] = campaign["id"] == campaign_id
            campaign["updated_at"] = now
            if campaign["id"] == campaign_id:
                target = campaign

        if target is None:
            raise CampaignNotFoundError()

        self._write(campaigns)
        return serialize_campaign(target)

    def update_saturdays(self, campaign_id: str, dates: list[str]) -> dict[str, Any]:
        campaigns = self._read()
        target = None
        now = now_iso()

        for campaign in campaigns:
            if campaign["id"] == campaign_id:
                target = campaign
                break

        if target is None:
            raise CampaignNotFoundError()

        target["sabados"] = build_campaign_saturdays_update(target, dates)
        target["updated_at"] = now
        self._write(campaigns)
        return serialize_campaign(target)

    def _find(self, campaign_id: str) -> dict[str, Any] | None:
        for campaign in self._read():
            if campaign["id"] == campaign_id:
                return campaign

        return None

    def _read(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []

        try:
            with self.path.open("r", encoding="utf-8") as file:
                data = json.load(file)
        except (OSError, json.JSONDecodeError) as exc:
            raise ScheduleError(
                "Falha ao ler o fallback local de campanhas.",
                code="local_storage_error",
                status_code=500,
            ) from exc

        return data if isinstance(data, list) else []

    def _write(self, campaigns: list[dict[str, Any]]) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("w", encoding="utf-8") as file:
                json.dump(campaigns, file, ensure_ascii=True, indent=2)
        except OSError as exc:
            raise ScheduleError(
                "Falha ao gravar o fallback local de campanhas.",
                code="local_storage_error",
                status_code=500,
            ) from exc


class LocalAvailabilityRepository:
    def __init__(self, path: Path):
        self.path = path

    def replace_for_member(
        self,
        campanha_id: str,
        membro_id: str,
        dates: list[str],
    ) -> list[dict[str, Any]]:
        rows = [
            row
            for row in self._read()
            if not (row["campanha_id"] == campanha_id and row["membro_id"] == membro_id)
        ]

        now = now_iso()
        created = [
            {
                "id": f"{membro_id}:{campanha_id}:{availability_date}",
                "membro_id": membro_id,
                "campanha_id": campanha_id,
                "data": availability_date,
                "created_at": now,
            }
            for availability_date in dates
        ]

        rows.extend(created)
        self._write(rows)
        return created

    def list_for_campaign(self, campanha_id: str) -> list[dict[str, Any]]:
        rows = [
            row
            for row in self._read()
            if row["campanha_id"] == campanha_id
        ]
        rows.sort(key=lambda row: (row["data"], row["membro_id"]))
        return rows

    def clear_campaign(self, campanha_id: str) -> int:
        rows = self._read()
        kept = [row for row in rows if row["campanha_id"] != campanha_id]
        removed_count = len(rows) - len(kept)
        self._write(kept)
        return removed_count

    def _read(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []

        try:
            with self.path.open("r", encoding="utf-8") as file:
                data = json.load(file)
        except (OSError, json.JSONDecodeError) as exc:
            raise ScheduleError(
                "Falha ao ler o fallback local de disponibilidades.",
                code="local_storage_error",
                status_code=500,
            ) from exc

        return data if isinstance(data, list) else []

    def _write(self, rows: list[dict[str, Any]]) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("w", encoding="utf-8") as file:
                json.dump(rows, file, ensure_ascii=True, indent=2)
        except OSError as exc:
            raise ScheduleError(
                "Falha ao gravar o fallback local de disponibilidades.",
                code="local_storage_error",
                status_code=500,
            ) from exc


class SupabaseCampaignRepository:
    def __init__(self, settings):
        self.client = SupabaseRestClient(settings)

    def list(self) -> list[dict[str, Any]]:
        response = self._request(
            "GET",
            params={"select": CAMPAIGN_SELECT, "order": "id.desc"},
        )
        return [serialize_campaign(campaign) for campaign in self._json(response)]

    def get(self, campaign_id: str) -> dict[str, Any]:
        response = self._request(
            "GET",
            params={"select": CAMPAIGN_SELECT, "id": f"eq.{campaign_id}", "limit": "1"},
        )
        rows = self._json(response)
        if not rows:
            raise CampaignNotFoundError()

        return serialize_campaign(rows[0])

    def get_active(self) -> dict[str, Any] | None:
        response = self._request(
            "GET",
            params={"select": CAMPAIGN_SELECT, "ativa": "eq.true", "limit": "1"},
        )
        rows = self._json(response)
        if not rows:
            return None

        return serialize_campaign(rows[0])

    def create(self, data: dict[str, Any]) -> dict[str, Any]:
        payload = build_campaign_payload(data)
        if payload["ativa"]:
            self._deactivate_all()

        response = self._request(
            "POST",
            json=payload,
            extra_headers={"Prefer": "return=representation"},
        )
        return serialize_campaign(self._json(response)[0])

    def activate(self, campaign_id: str) -> dict[str, Any]:
        self._deactivate_all()
        response = self._request(
            "PATCH",
            params={"id": f"eq.{campaign_id}", "select": CAMPAIGN_SELECT},
            json={"ativa": True},
            extra_headers={"Prefer": "return=representation"},
        )
        rows = self._json(response)
        if not rows:
            raise CampaignNotFoundError()

        return serialize_campaign(rows[0])

    def update_saturdays(self, campaign_id: str, dates: list[str]) -> dict[str, Any]:
        campaign = self.get(campaign_id)
        sabados = build_campaign_saturdays_update(campaign, dates)
        response = self._request(
            "PATCH",
            params={"id": f"eq.{campaign_id}", "select": CAMPAIGN_SELECT},
            json={"sabados": sabados},
            extra_headers={"Prefer": "return=representation"},
        )
        rows = self._json(response)
        if not rows:
            raise CampaignNotFoundError()

        return serialize_campaign(rows[0])

    def _deactivate_all(self) -> None:
        self._request("PATCH", params={"ativa": "eq.true"}, json={"ativa": False})

    def _request(
        self,
        method: str,
        params: dict[str, str] | None = None,
        json: Any = None,
        extra_headers: dict[str, str] | None = None,
    ):
        try:
            response = self.client.table_request(
                method,
                "campanhas",
                params=params,
                json=json,
                extra_headers=extra_headers,
            )
        except requests.RequestException as exc:
            raise ScheduleError(
                "Falha ao conectar com o Supabase.",
                code="supabase_connection_error",
                status_code=502,
            ) from exc

        if response.status_code == 409:
            raise CampaignExistsError()

        if not response.ok:
            raise ScheduleError(
                SupabaseRestClient._extract_error(response),
                code="supabase_error",
                status_code=response.status_code,
            )

        return response

    @staticmethod
    def _json(response) -> Any:
        if response.status_code == 204 or not response.text.strip():
            return []

        return response.json()


class SupabaseAvailabilityRepository:
    def __init__(self, settings):
        self.client = SupabaseRestClient(settings)

    def replace_for_member(
        self,
        campanha_id: str,
        membro_id: str,
        dates: list[str],
    ) -> list[dict[str, Any]]:
        self._request(
            "DELETE",
            params={"campanha_id": f"eq.{campanha_id}", "membro_id": f"eq.{membro_id}"},
        )

        if not dates:
            return []

        rows = [
            {"membro_id": membro_id, "campanha_id": campanha_id, "data": value}
            for value in dates
        ]
        response = self._request(
            "POST",
            json=rows,
            extra_headers={"Prefer": "return=representation"},
        )
        return self._json(response)

    def list_for_campaign(self, campanha_id: str) -> list[dict[str, Any]]:
        response = self._request(
            "GET",
            params={
                "select": AVAILABILITY_SELECT,
                "campanha_id": f"eq.{campanha_id}",
                "order": "data.asc",
            },
        )
        return self._json(response)

    def clear_campaign(self, campanha_id: str) -> int:
        response = self._request(
            "DELETE",
            params={
                "campanha_id": f"eq.{campanha_id}",
                "select": AVAILABILITY_SELECT,
            },
            extra_headers={"Prefer": "return=representation"},
        )
        return len(self._json(response))

    def _request(
        self,
        method: str,
        params: dict[str, str] | None = None,
        json: Any = None,
        extra_headers: dict[str, str] | None = None,
    ):
        try:
            response = self.client.table_request(
                method,
                "disponibilidades",
                params=params,
                json=json,
                extra_headers=extra_headers,
            )
        except requests.RequestException as exc:
            raise ScheduleError(
                "Falha ao conectar com o Supabase.",
                code="supabase_connection_error",
                status_code=502,
            ) from exc

        if not response.ok:
            raise ScheduleError(
                SupabaseRestClient._extract_error(response),
                code="supabase_error",
                status_code=response.status_code,
            )

        return response

    @staticmethod
    def _json(response) -> Any:
        if response.status_code == 204 or not response.text.strip():
            return []

        return response.json()
