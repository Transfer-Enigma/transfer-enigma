from contextlib import asynccontextmanager
from typing import Annotated, Any, TypeGuard

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from starlette.status import HTTP_401_UNAUTHORIZED

import bcrypt
from fastapi_another_jwt_auth import AuthJWT
from fastapi_another_jwt_auth.exceptions import AuthJWTException
from pydantic import BaseModel
from shared.config import Settings, get_settings
from shared.database import Database, get_database
from shared.jwt_error_handler import authjwt_exception_handler
from shared.logger import setup_logging, setup_sqlalchemy_logging
from shared.orm.user import UserModel
from shared.repositories.user import (
    get_user_by_api_key_hash,
    get_user_by_id,
    get_user_by_login,
)
from shared.security import (
    AUTH_METHOD_API_KEY,
    AUTH_METHOD_PASSWORD,
    expand_permissions,
    hash_api_key,
)

shared_settings = get_settings()

AuthJWT.load_config(get_settings)
setup_logging("backend_auth", shared_settings.LOG_LEVEL)
setup_sqlalchemy_logging(shared_settings.DB_LOG_LEVEL, shared_settings.DB_LOG_OUTPUT)


@asynccontextmanager
async def lifespan(_: FastAPI):
    db = get_database()
    await db.init()
    try:
        yield
    finally:
        await db.close()


app = FastAPI(redirect_slashes=False, lifespan=lifespan)


class User(BaseModel):
    login: str
    password: str


app.add_exception_handler(AuthJWTException, authjwt_exception_handler)


def _claims_for_user(user: UserModel) -> dict[str, Any]:
    return {
        "uid": user.id,
        "role_id": user.role_id,
        "role_slug": user.role.slug if user.role else None,
        "token_version": user.token_version,
    }


def _profile_for_user(user: UserModel) -> dict[str, Any]:
    return {
        "username": user.login,
        "role": user.role.slug if user.role else None,
        "role_name": user.role.name if user.role else None,
        "auth_method": user.auth_method,
        "permissions": sorted(expand_permissions(user.role.permissions if user.role else [])),
    }


async def _load_user_by_claims(session: Any, authorize: AuthJWT) -> UserModel | None:
    claims = authorize.get_raw_jwt() or {}
    uid = claims.get("uid")
    if uid is not None:
        user = await get_user_by_id(session, int(uid))
        if user is not None:
            return user
    subject = authorize.get_jwt_subject()
    if subject is None:
        return None
    return await get_user_by_login(session, str(subject))


def _is_password_user(user: UserModel | None) -> TypeGuard[UserModel]:
    return user is not None and user.is_active and user.auth_method == AUTH_METHOD_PASSWORD


@app.post("/login")
async def login(
    user: User,
    Authorize: Annotated[AuthJWT, Depends()],
    db: Annotated[Database, Depends(get_database)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    """Login using username and password. Setting up JWT cookie if login was successful."""
    async with db.session_context() as session:
        db_user = await get_user_by_login(session, user.login)

    if not _is_password_user(db_user):
        raise HTTPException(status_code=HTTP_401_UNAUTHORIZED, detail="Incorrect login or password")
    password_hash = db_user.password_hash
    if not password_hash:
        raise HTTPException(status_code=HTTP_401_UNAUTHORIZED, detail="Incorrect login or password")
    try:
        password_ok = bcrypt.checkpw(user.password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        password_ok = False
    if not password_ok:
        raise HTTPException(status_code=HTTP_401_UNAUTHORIZED, detail="Incorrect login or password")

    claims = _claims_for_user(db_user)
    access_token = Authorize.create_access_token(subject=db_user.login, user_claims=claims)
    refresh_token = Authorize.create_refresh_token(subject=db_user.login, user_claims=claims)

    Authorize.set_access_cookies(access_token)
    Authorize.set_refresh_cookies(refresh_token)

    headers = {}
    if settings.access_token_expire_minutes:
        headers["X-Access-Token-Expires"] = str(settings.access_token_expire_minutes)
    if settings.refresh_token_expire_minutes:
        headers["X-Refresh-Token-Expires"] = str(settings.refresh_token_expire_minutes)

    return JSONResponse(headers=Authorize._response.headers | headers, content={"status": "OK"})


@app.post("/token/refresh")
async def refresh(
    Authorize: Annotated[AuthJWT, Depends()],
    db: Annotated[Database, Depends(get_database)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    """Token refreshing."""
    Authorize.jwt_refresh_token_required()

    async with db.session_context() as session:
        db_user = await _load_user_by_claims(session, Authorize)

    if not _is_password_user(db_user):
        raise HTTPException(status_code=HTTP_401_UNAUTHORIZED, detail="Incorrect login or password")
    claims = Authorize.get_raw_jwt() or {}
    if "token_version" in claims and claims["token_version"] != db_user.token_version:
        raise HTTPException(status_code=HTTP_401_UNAUTHORIZED, detail="Incorrect login or password")

    new_access_token = Authorize.create_access_token(subject=db_user.login, user_claims=_claims_for_user(db_user))
    Authorize.set_access_cookies(new_access_token)

    headers = {}
    if settings.access_token_expire_minutes:
        headers["X-Access-Token-Expires"] = str(settings.access_token_expire_minutes)

    return JSONResponse(headers=headers, content={"status": "OK"})


@app.delete("/logout")
def logout(Authorize: Annotated[AuthJWT, Depends()]):
    """
    Because the JWT are stored in an httponly cookie now, we cannot
    log the user out by simply deleting the cookie in the frontend.
    We need the backend to send us a response to delete the cookies.
    """
    Authorize.jwt_required()
    Authorize.unset_jwt_cookies()

    return {"status": "OK"}


@app.get("/me")
async def me(
    Authorize: Annotated[AuthJWT, Depends()],
    db: Annotated[Database, Depends(get_database)],
    settings: Annotated[Settings, Depends(get_settings)],
    api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
):
    """Get current user info by API key or JWT."""
    if api_key is not None:
        async with db.session_context() as session:
            db_user = await get_user_by_api_key_hash(session, hash_api_key(api_key, settings.authjwt_secret_key))
        if db_user is None or not db_user.is_active or db_user.auth_method != AUTH_METHOD_API_KEY:
            raise HTTPException(status_code=HTTP_401_UNAUTHORIZED, detail="Invalid API key")
        return _profile_for_user(db_user)

    Authorize.jwt_required()
    async with db.session_context() as session:
        db_user = await _load_user_by_claims(session, Authorize)

    claims = Authorize.get_raw_jwt() or {}
    if not _is_password_user(db_user):
        raise HTTPException(status_code=HTTP_401_UNAUTHORIZED, detail="Incorrect login or password")
    if claims.get("token_version") != db_user.token_version:
        raise HTTPException(status_code=HTTP_401_UNAUTHORIZED, detail="Incorrect login or password")
    return _profile_for_user(db_user)
