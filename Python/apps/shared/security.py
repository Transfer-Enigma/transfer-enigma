import hashlib
import hmac
import secrets
from dataclasses import dataclass
from typing import Any

AUTH_METHOD_PASSWORD = "password"
AUTH_METHOD_API_KEY = "api_key"

ALL_PERMISSIONS = "*"

# Codes are the stable contract checked by endpoints; labels are for UIs.


def _permission(code: str, group: str, group_label: str, label: str) -> dict[str, str]:
    return {"code": code, "group": group, "group_label": group_label, "label": label}


PERMISSION_CATALOG: tuple[dict[str, str], ...] = (
    _permission("calculator.access", "calculator", "Калькулятор", "Доступ к калькулятору"),
    _permission("data.read", "data", "Справочники", "Чтение справочников"),
    _permission("data.write", "data", "Справочники", "Создание и изменение справочников"),
    _permission("data.import", "data", "Справочники", "Импорт данных (Google Sheets, XLSX)"),
    _permission("db.dump", "database", "База данных", "Скачивание дампа БД"),
    _permission("db.load", "database", "База данных", "Восстановление БД из дампа"),
    _permission("db.erase", "database", "База данных", "Полная очистка БД"),
    _permission("cache.read", "cache", "Кэш", "Просмотр политик кэша"),
    _permission("cache.invalidate", "cache", "Кэш", "Сброс кэша"),
    _permission("cache.write", "cache", "Кэш", "Изменение политик кэша"),
    _permission("settings.read", "settings", "Настройки", "Просмотр настроек"),
    _permission("settings.write", "settings", "Настройки", "Изменение настроек"),
    _permission("demo.read", "demo", "Демо-ссылки", "Просмотр демо-гостей"),
    _permission("demo.write", "demo", "Демо-ссылки", "Управление демо-гостями"),
    _permission("users.read", "users", "Пользователи", "Просмотр пользователей"),
    _permission("users.write", "users", "Пользователи", "Управление пользователями и ключами"),
    _permission("roles.read", "roles", "Роли", "Просмотр ролей"),
    _permission("roles.write", "roles", "Роли", "Управление ролями"),
)

ALL_PERMISSION_CODES: frozenset[str] = frozenset(item["code"] for item in PERMISSION_CATALOG)

SYSTEM_ROLE_DEFAULTS: tuple[dict[str, Any], ...] = (
    {"slug": "admin", "name": "Administrator", "permissions": [ALL_PERMISSIONS]},
    {
        "slug": "manager",
        "name": "Manager",
        "permissions": [
            "calculator.access",
            "data.read",
            "data.write",
            "data.import",
            "db.dump",
            "db.load",
            "db.erase",
            "cache.read",
            "cache.invalidate",
        ],
    },
    {"slug": "user", "name": "User", "permissions": ["calculator.access"]},
)


def expand_permissions(granted: Any) -> frozenset[str]:
    codes = set(granted or [])
    if ALL_PERMISSIONS in codes:
        return ALL_PERMISSION_CODES
    return frozenset(codes & ALL_PERMISSION_CODES)


def hash_api_key(api_key: str, secret: str) -> str:
    message = f"api-key-v1:{api_key}".encode()
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def generate_api_key() -> tuple[str, str]:
    api_key = secrets.token_urlsafe(32)
    return api_key, api_key[-4:]


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    user_id: int | None
    login: str | None
    role_id: int | None
    role_slug: str | None
    role_name: str | None
    permissions: frozenset[str]
    auth_method: str | None


def principal_from_user(user: Any) -> AuthenticatedPrincipal:
    role = user.role
    return AuthenticatedPrincipal(
        user_id=user.id,
        login=user.login,
        role_id=user.role_id,
        role_slug=role.slug if role else None,
        role_name=role.name if role else None,
        permissions=expand_permissions(role.permissions if role else []),
        auth_method=user.auth_method,
    )
