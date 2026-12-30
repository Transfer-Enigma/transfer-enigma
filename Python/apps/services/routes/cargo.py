import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Literal, TypeVar

from shared.database import get_database
from shared.models.route_entities import RouteResult
from shared.orm.cargo import CargoCodeMappingModel, CargoGuardModel, CargoSanctionModel
from shared.orm.service import ServiceModel
from sqlalchemy import select

logger = logging.getLogger(__name__)

SanctionsMode = Literal["by_code", "sanctioned", "not_sanctioned", "all"]
SanctionsStatus = Literal["sanctioned", "not_sanctioned", "needs_verification", "not_checked"]
GuardStatus = Literal["required", "not_required", "needs_clarification"]

GUARD_SERVICE_INTERNAL_NAME = "Охрана"

RuleT = TypeVar("RuleT")


@dataclass
class CargoCodeCheck:
    code: str
    name: str | None = None
    sanctioned: bool | None = None
    guard_required: bool | None = None


@dataclass
class CargoCheck:
    sanctions_status: SanctionsStatus
    guard_status: GuardStatus
    sanctions_manual: bool = False
    assumption_value: float | None = None
    assumption_currency: str | None = None
    codes: list[CargoCodeCheck] = field(default_factory=list)


def _longest_prefix_match(rules: Iterable[RuleT], code: str) -> RuleT | None:
    best: RuleT | None = None
    best_length = -1
    for rule in rules:
        rule_code = rule.code  # type: ignore[attr-defined]
        if code.startswith(rule_code) and len(rule_code) > best_length:
            best = rule
            best_length = len(rule_code)
    return best


def _resolve_guard_status(guard_values: list[bool]) -> GuardStatus:
    if True in guard_values and False in guard_values:
        return "needs_clarification"
    if True in guard_values:
        return "required"
    if guard_values:
        return "not_required"
    return "needs_clarification"


def _resolve_sanctions_status(
    sanction_rules: list[CargoSanctionModel],
    mode: SanctionsMode,
) -> tuple[SanctionsStatus, bool, float | None, str | None]:
    if mode == "sanctioned":
        return "sanctioned", True, None, None
    if mode == "not_sanctioned":
        return "not_sanctioned", True, None, None
    if mode == "all":
        return "not_checked", False, None, None

    plain_sanctioned = [rule for rule in sanction_rules if rule.sanctioned and rule.price_threshold is None]
    if plain_sanctioned:
        return "sanctioned", False, None, None

    threshold_sanctioned = [rule for rule in sanction_rules if rule.sanctioned and rule.price_threshold is not None]
    if threshold_sanctioned:
        first = threshold_sanctioned[0]
        return "needs_verification", False, first.price_threshold, first.threshold_currency

    if sanction_rules and all(not rule.sanctioned for rule in sanction_rules):
        return "not_sanctioned", False, None, None

    return "needs_verification", False, None, None


async def compute_cargo_check(codes: list[str], mode: SanctionsMode = "by_code") -> CargoCheck:
    async with get_database().session_context() as session:
        sanctions = (await session.execute(select(CargoSanctionModel))).scalars().all()
        guards = (await session.execute(select(CargoGuardModel))).scalars().all()
        mappings = (await session.execute(select(CargoCodeMappingModel))).scalars().all()

    code_checks: list[CargoCodeCheck] = []
    sanction_rules: list[CargoSanctionModel] = []
    guard_values: list[bool] = []

    for code in codes:
        sanction_rule = _longest_prefix_match(sanctions, code)
        guard_rule = _longest_prefix_match(guards, code)
        mapping = _longest_prefix_match(mappings, code)

        if sanction_rule is not None:
            sanction_rules.append(sanction_rule)
        if guard_rule is not None:
            guard_values.append(guard_rule.guard_required)

        code_checks.append(
            CargoCodeCheck(
                code=code,
                name=mapping.name if mapping is not None else None,
                sanctioned=sanction_rule.sanctioned if sanction_rule is not None else None,
                guard_required=guard_rule.guard_required if guard_rule is not None else None,
            )
        )

    guard_status = _resolve_guard_status(guard_values)
    sanctions_status, sanctions_manual, assumption_value, assumption_currency = _resolve_sanctions_status(
        sanction_rules, mode
    )

    return CargoCheck(
        sanctions_status=sanctions_status,
        guard_status=guard_status,
        sanctions_manual=sanctions_manual,
        assumption_value=assumption_value,
        assumption_currency=assumption_currency,
        codes=code_checks,
    )


async def find_guard_service_id() -> int | None:
    async with get_database().session_context() as session:
        return (
            await session.execute(
                select(ServiceModel.id).where(ServiceModel.internal_name == GUARD_SERVICE_INTERNAL_NAME)
            )
        ).scalar_one_or_none()


def apply_guard_to_routes(
    routes: Iterable[RouteResult],
    check: CargoCheck,
    guard_service_id: int | None,
) -> None:
    if check.guard_status != "required":
        return

    for route in routes:
        if not any((segment.type or "").lower() == "rail" for segment in route.segments):
            continue
        for service in route.services:
            if (guard_service_id is not None and service.service_id == guard_service_id) or (
                service.name.strip().lower() == GUARD_SERVICE_INTERNAL_NAME.lower()
            ):
                service.checked = True
