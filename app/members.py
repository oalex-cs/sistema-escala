from __future__ import annotations

import json
import re
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

from .supabase import SupabaseRestClient

MEMBER_SELECT = "id,nome,nome_key,whatsapp,whatsapp_key,ativo,created_at,updated_at"


class MemberError(Exception):
    def __init__(self, message: str, code: str = "member_error", status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class DuplicateMemberError(MemberError):
    def __init__(self):
        super().__init__(
            "Ja existe um membro cadastrado com este WhatsApp.",
            code="duplicate_whatsapp",
            status_code=409,
        )


class MemberNotFoundError(MemberError):
    def __init__(self):
        super().__init__(
            "Membro nao encontrado.",
            code="member_not_found",
            status_code=404,
        )


class PersistenceUnavailableError(MemberError):
    def __init__(self):
        super().__init__(
            "Supabase nao esta configurado para persistencia em producao.",
            code="persistence_unavailable",
            status_code=503,
        )


@dataclass(frozen=True)
class MemberRepositoryFactory:
    settings: Any

    def create(self):
        if self.settings.supabase_configured:
            return SupabaseMembersRepository(self.settings)

        if self.settings.is_production:
            raise PersistenceUnavailableError()

        return LocalMembersRepository(self.settings.local_data_dir / "membros.json")


def get_members_repository(settings):
    return MemberRepositoryFactory(settings).create()


def clean_name(value: str) -> str:
    name = " ".join(str(value or "").strip().split())
    if not name:
        raise MemberError("Nome completo e obrigatorio.", code="invalid_name")

    return name


def normalize_name(value: str) -> str:
    name = clean_name(value)
    ascii_name = (
        unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    )
    key = re.sub(r"[^a-z0-9]+", " ", ascii_name.lower()).strip()
    return re.sub(r"\s+", " ", key)


def normalize_whatsapp(value: str) -> str:
    digits = re.sub(r"\D+", "", str(value or ""))

    if digits.startswith("55") and len(digits) in {12, 13}:
        digits = digits[2:]

    if len(digits) not in {10, 11}:
        raise MemberError(
            "WhatsApp deve ter DDD e numero.",
            code="invalid_whatsapp",
        )

    return digits


def format_whatsapp(value: str) -> str:
    digits = normalize_whatsapp(value)

    if len(digits) == 11:
        return f"({digits[:2]}) {digits[2:7]}-{digits[7:]}"

    return f"({digits[:2]}) {digits[2:6]}-{digits[6:]}"


def build_member_payload(data: dict[str, Any], partial: bool = False) -> dict[str, Any]:
    payload: dict[str, Any] = {}

    if "nome" in data or not partial:
        nome = clean_name(str(data.get("nome", "")))
        payload["nome"] = nome
        payload["nome_key"] = normalize_name(nome)

    if "whatsapp" in data or not partial:
        whatsapp_key = normalize_whatsapp(str(data.get("whatsapp", "")))
        payload["whatsapp"] = format_whatsapp(whatsapp_key)
        payload["whatsapp_key"] = whatsapp_key

    if "ativo" in data:
        payload["ativo"] = _parse_bool(data.get("ativo"))

    if not payload:
        raise MemberError("Nenhum campo valido para atualizar.", code="empty_payload")

    return payload


def serialize_member(member: dict[str, Any]) -> dict[str, Any]:
    whatsapp_key = str(member.get("whatsapp_key") or member.get("whatsapp") or "")
    serialized = {
        "id": member.get("id"),
        "nome": member.get("nome"),
        "nome_key": member.get("nome_key"),
        "whatsapp": member.get("whatsapp"),
        "whatsapp_key": member.get("whatsapp_key"),
        "ativo": bool(member.get("ativo")),
        "created_at": member.get("created_at"),
        "updated_at": member.get("updated_at"),
        "whatsapp_formatado": format_whatsapp(whatsapp_key),
    }
    return serialized


def _parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value

    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "on", "sim", "yes"}

    return bool(value)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class LocalMembersRepository:
    def __init__(self, path: Path):
        self.path = path

    def list(self) -> list[dict[str, Any]]:
        members = self._read()
        members.sort(key=lambda member: (not member.get("ativo", True), member["nome_key"]))
        return [serialize_member(member) for member in members]

    def find_by_whatsapp_key(self, whatsapp_key: str) -> dict[str, Any] | None:
        members = self._read()
        for member in members:
            if member["whatsapp_key"] == whatsapp_key:
                return serialize_member(member)

        return None

    def get_or_create_by_whatsapp(self, data: dict[str, Any]) -> dict[str, Any]:
        whatsapp_key = normalize_whatsapp(str(data.get("whatsapp", "")))
        existing = self.find_by_whatsapp_key(whatsapp_key)
        if existing is not None:
            return existing

        return self.create(data)

    def create(self, data: dict[str, Any]) -> dict[str, Any]:
        payload = build_member_payload(data)
        members = self._read()

        if any(member["whatsapp_key"] == payload["whatsapp_key"] for member in members):
            raise DuplicateMemberError()

        now = _now_iso()
        member = {
            "id": str(uuid.uuid4()),
            "ativo": True,
            "created_at": now,
            "updated_at": now,
            **payload,
        }
        members.append(member)
        self._write(members)
        return serialize_member(member)

    def update(self, member_id: str, data: dict[str, Any]) -> dict[str, Any]:
        payload = build_member_payload(data, partial=True)
        members = self._read()

        index = self._find_index(members, member_id)
        if index is None:
            raise MemberNotFoundError()

        if "whatsapp_key" in payload:
            duplicate = any(
                member["id"] != member_id
                and member["whatsapp_key"] == payload["whatsapp_key"]
                for member in members
            )
            if duplicate:
                raise DuplicateMemberError()

        members[index].update(payload)
        members[index]["updated_at"] = _now_iso()
        self._write(members)
        return serialize_member(members[index])

    def delete(self, member_id: str) -> dict[str, Any]:
        members = self._read()
        index = self._find_index(members, member_id)
        if index is None:
            raise MemberNotFoundError()

        member = members.pop(index)
        self._write(members)
        return serialize_member(member)

    def _read(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []

        try:
            with self.path.open("r", encoding="utf-8") as file:
                data = json.load(file)
        except (OSError, json.JSONDecodeError) as exc:
            raise MemberError(
                "Falha ao ler o fallback local de membros.",
                code="local_storage_error",
                status_code=500,
            ) from exc

        if not isinstance(data, list):
            return []

        return data

    def _write(self, members: list[dict[str, Any]]) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("w", encoding="utf-8") as file:
                json.dump(members, file, ensure_ascii=True, indent=2)
        except OSError as exc:
            raise MemberError(
                "Falha ao gravar o fallback local de membros.",
                code="local_storage_error",
                status_code=500,
            ) from exc

    @staticmethod
    def _find_index(members: list[dict[str, Any]], member_id: str) -> int | None:
        for index, member in enumerate(members):
            if member["id"] == member_id:
                return index

        return None


class SupabaseMembersRepository:
    def __init__(self, settings):
        self.client = SupabaseRestClient(settings)

    def list(self) -> list[dict[str, Any]]:
        response = self._request(
            "GET",
            params={"select": MEMBER_SELECT, "order": "nome_key.asc"},
        )
        return [serialize_member(member) for member in self._json(response)]

    def find_by_whatsapp_key(self, whatsapp_key: str) -> dict[str, Any] | None:
        response = self._request(
            "GET",
            params={
                "select": MEMBER_SELECT,
                "whatsapp_key": f"eq.{whatsapp_key}",
                "limit": "1",
            },
        )
        rows = self._json(response)
        if not rows:
            return None

        return serialize_member(rows[0])

    def get_or_create_by_whatsapp(self, data: dict[str, Any]) -> dict[str, Any]:
        whatsapp_key = normalize_whatsapp(str(data.get("whatsapp", "")))
        existing = self.find_by_whatsapp_key(whatsapp_key)
        if existing is not None:
            return existing

        try:
            return self.create(data)
        except DuplicateMemberError:
            existing = self.find_by_whatsapp_key(whatsapp_key)
            if existing is not None:
                return existing
            raise

    def create(self, data: dict[str, Any]) -> dict[str, Any]:
        response = self._request(
            "POST",
            json=build_member_payload(data),
            extra_headers={"Prefer": "return=representation"},
        )
        created = self._json(response)
        return serialize_member(created[0])

    def update(self, member_id: str, data: dict[str, Any]) -> dict[str, Any]:
        response = self._request(
            "PATCH",
            params={"id": f"eq.{member_id}", "select": MEMBER_SELECT},
            json=build_member_payload(data, partial=True),
            extra_headers={"Prefer": "return=representation"},
        )
        updated = self._json(response)
        if not updated:
            raise MemberNotFoundError()

        return serialize_member(updated[0])

    def delete(self, member_id: str) -> dict[str, Any]:
        response = self._request(
            "DELETE",
            params={"id": f"eq.{member_id}", "select": MEMBER_SELECT},
            extra_headers={"Prefer": "return=representation"},
        )
        deleted = self._json(response)
        if not deleted:
            raise MemberNotFoundError()

        return serialize_member(deleted[0])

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
                "membros",
                params=params,
                json=json,
                extra_headers=extra_headers,
            )
        except requests.RequestException as exc:
            raise MemberError(
                "Falha ao conectar com o Supabase.",
                code="supabase_connection_error",
                status_code=502,
            ) from exc

        if response.status_code == 409:
            raise DuplicateMemberError()

        if not response.ok:
            raise MemberError(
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
