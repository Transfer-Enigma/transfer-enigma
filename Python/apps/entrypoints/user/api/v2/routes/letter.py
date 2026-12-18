import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from entrypoints.user.dependencies.auth_context import AuthContext, get_auth_context
from services.rates.get import get_rates
from services.routes.letter import build_letter
from shared.models.letter import LetterRequest

router = APIRouter(prefix="/v2/routes", tags=["v2", "routes"])


class LetterResponse(BaseModel):
    letter: str


@router.post("/letter", response_model=LetterResponse)
async def create_letter(
    request: LetterRequest,
    auth: Annotated[AuthContext, Depends(get_auth_context)],
):
    invoice_date = request.invoice_date or datetime.date.today()
    try:
        rates, rates_date = await get_rates(datetime.datetime.combine(invoice_date, datetime.time.min))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Currency rates are unavailable") from exc

    letter = build_letter(request, {key.upper(): value for key, value in rates.items()}, rates_date)
    return LetterResponse(letter=letter)
