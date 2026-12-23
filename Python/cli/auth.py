import json
import logging
from pathlib import Path

import aiohttp

from .config import get_cli_settings

logger = logging.getLogger(__name__)


def _token_path() -> Path:
    return Path(get_cli_settings().TOKEN_FILE).expanduser()


def _read_stored() -> dict:
    path = _token_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, KeyError):
        return {}


def _write_stored(data: dict) -> None:
    path = _token_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def get_stored_token() -> str | None:
    return _read_stored().get("access_token")


def get_stored_api_key() -> str | None:
    return _read_stored().get("api_key")


def store_token(access_token: str) -> None:
    _write_stored({"access_token": access_token})


def store_api_key(api_key: str) -> None:
    _write_stored({"api_key": api_key})


def clear_token() -> None:
    path = _token_path()
    if path.exists():
        path.unlink()


def make_cookie_header(token: str) -> dict[str, str]:
    return {"Cookie": f"access_token_cookie={token}"}


def make_auth_header() -> dict[str, str]:
    api_key = get_stored_api_key()
    if api_key:
        return {"X-API-Key": api_key}
    token = get_stored_token()
    if token:
        return make_cookie_header(token)
    raise RuntimeError("Not authenticated. Run 'python -m cli login' first.")


async def login(api_url: str, username: str, password: str) -> str:
    async with aiohttp.ClientSession() as session:
        async with session.post(
            f"{api_url}/login",
            json={"login": username, "password": password},
        ) as resp:
            if resp.status != 200:
                body = await resp.text()
                raise RuntimeError(f"Login failed (HTTP {resp.status}): {body}")

            token = None
            for cookie in resp.cookies.values():
                if cookie.key == "access_token_cookie":
                    token = cookie.value
                    break

            if not token:
                raise RuntimeError("No access_token_cookie in login response")

            return token


async def validate_api_key(api_url: str, api_key: str) -> None:
    async with aiohttp.ClientSession(headers={"X-API-Key": api_key}) as session:
        async with session.get(f"{api_url}/me") as resp:
            if resp.status != 200:
                body = await resp.text()
                raise RuntimeError(f"API key validation failed (HTTP {resp.status}): {body}")
