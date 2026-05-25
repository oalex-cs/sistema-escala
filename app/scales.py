from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from io import StringIO
from pathlib import Path
from typing import Any

import requests

from .campaigns import format_date_br, now_iso
from .members import serialize_member
from .supabase import SupabaseRestClient

SCALE_SELECT = "id,campanha_id,itens,created_at,updated_at"
SLOTS_PER_SATURDAY = 2


class ScaleError(Exception):
    def __init__(self, message: str, code: str = "scale_error", status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class ScalePersistenceUnavailableError(ScaleError):
    def __init__(self):
        super().__init__(
            "Supabase nao esta configurado para persistencia em producao.",
            code="persistence_unavailable",
            status_code=503,
        )


@dataclass(frozen=True)
class ScaleRepositoryFactory:
    settings: Any

    def create(self):
        if self.settings.supabase_configured:
            return SupabaseScaleRepository(self.settings)

        if self.settings.is_production:
            raise ScalePersistenceUnavailableError()

        return LocalScaleRepository(self.settings.local_data_dir / "escalas.json")


def get_scale_repository(settings):
    return ScaleRepositoryFactory(settings).create()


def generate_scale(
    campaign: dict[str, Any],
    members: list[dict[str, Any]],
    availability_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    active_members = {
        member["id"]: member
        for member in members
        if member.get("ativo")
    }
    availability_by_date: dict[str, set[str]] = {
        saturday: set()
        for saturday in campaign["sabados"]
    }
    opportunity_count = {member_id: 0 for member_id in active_members}

    for row in availability_rows:
        member_id = row["membro_id"]
        availability_date = row["data"]
        if member_id not in active_members or availability_date not in availability_by_date:
            continue

        if member_id not in availability_by_date[availability_date]:
            availability_by_date[availability_date].add(member_id)
            opportunity_count[member_id] += 1

    assignments_count = {member_id: 0 for member_id in active_members}
    last_assignment_index = {member_id: -999 for member_id in active_members}
    previous_served: set[str] = set()
    items = []

    for index, saturday in enumerate(campaign["sabados"]):
        available_ids = sorted(
            availability_by_date.get(saturday, set()),
            key=lambda member_id: active_members[member_id]["nome_key"],
        )
        selected_ids: list[str] = []
        alerts = []

        for _ in range(SLOTS_PER_SATURDAY):
            remaining_ids = [
                member_id
                for member_id in available_ids
                if member_id not in selected_ids
            ]
            if not remaining_ids:
                break

            non_consecutive = [
                member_id
                for member_id in remaining_ids
                if member_id not in previous_served
            ]
            pool = non_consecutive or remaining_ids
            chosen_id = min(
                pool,
                key=lambda member_id: (
                    assignments_count[member_id],
                    opportunity_count[member_id],
                    last_assignment_index[member_id],
                    active_members[member_id]["nome_key"],
                ),
            )
            selected_ids.append(chosen_id)

        if not available_ids:
            alerts.append("Nenhum membro disponivel para este sabado.")
        elif len(selected_ids) < SLOTS_PER_SATURDAY:
            alerts.append("Menos de 2 membros disponiveis para este sabado.")

        if any(member_id in previous_served for member_id in selected_ids):
            alerts.append(
                "Regra de sabados consecutivos relaxada por falta de opcoes."
            )

        for member_id in selected_ids:
            assignments_count[member_id] += 1
            last_assignment_index[member_id] = index

        selected_members = [
            serialize_member(active_members[member_id])
            for member_id in selected_ids
        ]
        items.append(
            {
                "data": saturday,
                "label": format_date_br(saturday),
                "membros": selected_members,
                "total": len(selected_members),
                "vagas": SLOTS_PER_SATURDAY,
                "alertas": alerts,
            }
        )
        previous_served = set(selected_ids)

    return serialize_scale(
        {
            "campanha_id": campaign["id"],
            "itens": items,
            "created_at": None,
            "updated_at": None,
        }
    )


def build_manual_scale(
    campaign: dict[str, Any],
    members: list[dict[str, Any]],
    payload_items: list[dict[str, Any]],
) -> dict[str, Any]:
    active_members = {
        member["id"]: member
        for member in members
        if member.get("ativo")
    }
    allowed_dates = set(campaign["sabados"])
    items_by_date: dict[str, list[str]] = {}

    for raw_item in payload_items:
        item_date = str(raw_item.get("data", "")).strip()
        if item_date not in allowed_dates:
            raise ScaleError(
                "Data informada nao pertence a campanha.",
                code="invalid_scale_date",
            )

        member_ids = [
            str(member_id).strip()
            for member_id in raw_item.get("membro_ids", [])
            if str(member_id).strip()
        ]
        if len(member_ids) > SLOTS_PER_SATURDAY:
            raise ScaleError(
                "Cada sabado pode ter no maximo 2 membros.",
                code="too_many_members",
            )

        if len(member_ids) != len(set(member_ids)):
            raise ScaleError(
                "O mesmo membro nao pode aparecer duas vezes no mesmo sabado.",
                code="duplicate_scale_member",
            )

        for member_id in member_ids:
            if member_id not in active_members:
                raise ScaleError(
                    "A escala contem um membro inexistente ou inativo.",
                    code="invalid_scale_member",
                )

        items_by_date[item_date] = member_ids

    items = []
    previous_served: set[str] = set()
    for saturday in campaign["sabados"]:
        selected_ids = items_by_date.get(saturday, [])
        alerts = []

        if len(selected_ids) < SLOTS_PER_SATURDAY:
            alerts.append("Menos de 2 membros escalados para este sabado.")

        if any(member_id in previous_served for member_id in selected_ids):
            alerts.append("Escala manual contem membro em sabados consecutivos.")

        selected_members = [
            serialize_member(active_members[member_id])
            for member_id in selected_ids
        ]
        items.append(
            {
                "data": saturday,
                "label": format_date_br(saturday),
                "membros": selected_members,
                "total": len(selected_members),
                "vagas": SLOTS_PER_SATURDAY,
                "alertas": alerts,
            }
        )
        previous_served = set(selected_ids)

    return serialize_scale(
        {
            "campanha_id": campaign["id"],
            "itens": items,
            "created_at": None,
            "updated_at": None,
        }
    )


def align_scale_items_to_campaign(
    campaign: dict[str, Any],
    scale: dict[str, Any],
) -> list[dict[str, Any]]:
    existing_items = {
        str(item.get("data")): item
        for item in scale.get("itens") or []
    }
    items = []

    for saturday in campaign["sabados"]:
        existing = existing_items.get(saturday)
        if existing:
            members = list(existing.get("membros") or [])[:SLOTS_PER_SATURDAY]
            alerts = list(existing.get("alertas") or [])
        else:
            members = []
            alerts = ["Menos de 2 membros escalados para este sabado."]

        items.append(
            {
                "data": saturday,
                "label": format_date_br(saturday),
                "membros": members,
                "total": len(members),
                "vagas": SLOTS_PER_SATURDAY,
                "alertas": alerts,
            }
        )

    return items


def serialize_scale(scale: dict[str, Any] | None) -> dict[str, Any] | None:
    if scale is None:
        return None

    items = list(scale.get("itens") or [])
    stats = build_scale_stats(items)
    alerts = [
        {
            "data": item["data"],
            "label": item["label"],
            "mensagem": alert,
        }
        for item in items
        for alert in item.get("alertas", [])
    ]
    return {
        "id": scale.get("id"),
        "campanha_id": scale.get("campanha_id"),
        "itens": items,
        "estatisticas": stats,
        "alertas": alerts,
        "created_at": scale.get("created_at"),
        "updated_at": scale.get("updated_at"),
    }


def build_scale_stats(items: list[dict[str, Any]]) -> dict[str, Any]:
    by_member: dict[str, dict[str, Any]] = {}
    total_assignments = 0

    for item in items:
        for member in item.get("membros", []):
            total_assignments += 1
            member_id = member["id"]
            if member_id not in by_member:
                by_member[member_id] = {
                    "membro": member,
                    "total": 0,
                    "datas": [],
                }

            by_member[member_id]["total"] += 1
            by_member[member_id]["datas"].append(
                {"data": item["data"], "label": item["label"]}
            )

    return {
        "total_escalados": total_assignments,
        "membros_escalados": len(by_member),
        "por_membro": sorted(
            by_member.values(),
            key=lambda item: (item["total"], item["membro"]["nome_key"]),
        ),
    }


def build_scale_csv(campaign: dict[str, Any], scale: dict[str, Any]) -> str:
    output = StringIO()
    writer = csv.writer(output, delimiter=";", lineterminator="\n")
    writer.writerow(
        [
            "Campanha",
            "Data",
            "Vaga",
            "Nome",
            "WhatsApp",
            "Alertas",
        ]
    )

    for item in scale.get("itens", []):
        members = item.get("membros", [])
        alerts = " | ".join(item.get("alertas", []))
        slots = int(item.get("vagas") or SLOTS_PER_SATURDAY)

        for slot_index in range(slots):
            member = members[slot_index] if slot_index < len(members) else {}
            writer.writerow(
                [
                    _csv_cell(campaign["nome"]),
                    _csv_cell(item.get("label") or format_date_br(item["data"])),
                    slot_index + 1,
                    _csv_cell(member.get("nome", "")),
                    _csv_cell(member.get("whatsapp_formatado", "")),
                    _csv_cell(alerts),
                ]
            )

    return "\ufeff" + output.getvalue()


def _csv_cell(value: Any) -> str:
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@", "\t", "\r", "\n")):
        return "'" + text

    return text


class LocalScaleRepository:
    def __init__(self, path: Path):
        self.path = path

    def get(self, campanha_id: str) -> dict[str, Any] | None:
        for scale in self._read():
            if scale["campanha_id"] == campanha_id:
                return serialize_scale(scale)

        return None

    def save(self, campanha_id: str, items: list[dict[str, Any]]) -> dict[str, Any]:
        scales = self._read()
        now = now_iso()
        for scale in scales:
            if scale["campanha_id"] == campanha_id:
                scale["itens"] = items
                scale["updated_at"] = now
                self._write(scales)
                return serialize_scale(scale)

        scale = {
            "id": campanha_id,
            "campanha_id": campanha_id,
            "itens": items,
            "created_at": now,
            "updated_at": now,
        }
        scales.append(scale)
        self._write(scales)
        return serialize_scale(scale)

    def _read(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []

        try:
            with self.path.open("r", encoding="utf-8") as file:
                data = json.load(file)
        except (OSError, json.JSONDecodeError) as exc:
            raise ScaleError(
                "Falha ao ler o fallback local de escalas.",
                code="local_storage_error",
                status_code=500,
            ) from exc

        return data if isinstance(data, list) else []

    def _write(self, scales: list[dict[str, Any]]) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("w", encoding="utf-8") as file:
                json.dump(scales, file, ensure_ascii=True, indent=2)
        except OSError as exc:
            raise ScaleError(
                "Falha ao gravar o fallback local de escalas.",
                code="local_storage_error",
                status_code=500,
            ) from exc


class SupabaseScaleRepository:
    def __init__(self, settings):
        self.client = SupabaseRestClient(settings)

    def get(self, campanha_id: str) -> dict[str, Any] | None:
        response = self._request(
            "GET",
            params={
                "select": SCALE_SELECT,
                "campanha_id": f"eq.{campanha_id}",
                "limit": "1",
            },
        )
        rows = self._json(response)
        if not rows:
            return None

        return serialize_scale(rows[0])

    def save(self, campanha_id: str, items: list[dict[str, Any]]) -> dict[str, Any]:
        response = self._request(
            "POST",
            params={"on_conflict": "campanha_id"},
            json={"campanha_id": campanha_id, "itens": items},
            extra_headers={"Prefer": "resolution=merge-duplicates,return=representation"},
        )
        return serialize_scale(self._json(response)[0])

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
                "escalas",
                params=params,
                json=json,
                extra_headers=extra_headers,
            )
        except requests.RequestException as exc:
            raise ScaleError(
                "Falha ao conectar com o Supabase.",
                code="supabase_connection_error",
                status_code=502,
            ) from exc

        if not response.ok:
            raise ScaleError(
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
