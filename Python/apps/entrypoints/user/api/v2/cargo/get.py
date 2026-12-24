from fastapi import APIRouter, HTTPException

from entrypoints.user.schemas.form_requests import SanctionsMode
from pydantic import BaseModel
from services.routes.cargo import compute_cargo_check

router = APIRouter(prefix="/v2/cargo", tags=["v2", "cargo"])


class CargoCodeCheckResponse(BaseModel):
    code: str
    name: str | None = None
    sanctioned: bool | None = None
    guard_required: bool | None = None


class CargoCheckResponse(BaseModel):
    sanctions_status: str
    sanctions_manual: bool = False
    guard_status: str
    assumption_value: float | None = None
    assumption_currency: str | None = None
    codes: list[CargoCodeCheckResponse] = []


@router.get("/check", response_model=CargoCheckResponse)
async def check_cargo(codes: str = "", mode: SanctionsMode = "by_code"):
    parsed: list[str] = []
    for part in codes.split(","):
        text = part.replace(" ", "").replace(".", "").strip()
        if not text:
            continue
        if not text.isdigit():
            raise HTTPException(status_code=422, detail="cargo code must contain only digits")
        parsed.append(text)

    check = await compute_cargo_check(parsed, mode)
    return CargoCheckResponse(
        sanctions_status=check.sanctions_status,
        sanctions_manual=check.sanctions_manual,
        guard_status=check.guard_status,
        assumption_value=check.assumption_value,
        assumption_currency=check.assumption_currency,
        codes=[
            CargoCodeCheckResponse(
                code=item.code,
                name=item.name,
                sanctioned=item.sanctioned,
                guard_required=item.guard_required,
            )
            for item in check.codes
        ],
    )
