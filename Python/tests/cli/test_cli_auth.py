import json

import pytest

from cli.auth import (
    clear_token,
    get_stored_api_key,
    get_stored_token,
    make_auth_header,
    store_api_key,
    store_token,
)


@pytest.fixture
def token_file(tmp_path, monkeypatch):
    path = tmp_path / "token"
    monkeypatch.setattr("cli.auth._token_path", lambda: path)
    return path


def test_jwt_token_header(token_file):
    store_token("jwt-value")
    assert get_stored_token() == "jwt-value"
    assert make_auth_header() == {"Cookie": "access_token_cookie=jwt-value"}


def test_api_key_replaces_jwt(token_file):
    store_token("jwt-value")
    store_api_key("key-value")
    assert get_stored_api_key() == "key-value"
    assert get_stored_token() is None
    assert make_auth_header() == {"X-API-Key": "key-value"}


def test_legacy_token_file_still_works(token_file):
    token_file.write_text(json.dumps({"access_token": "legacy"}))
    assert make_auth_header() == {"Cookie": "access_token_cookie=legacy"}


def test_clear_token_and_missing_credentials(token_file):
    with pytest.raises(RuntimeError):
        make_auth_header()

    store_api_key("key-value")
    clear_token()
    assert not token_file.exists()
    with pytest.raises(RuntimeError):
        make_auth_header()
