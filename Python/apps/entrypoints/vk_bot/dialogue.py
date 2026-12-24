import datetime
import re
from dataclasses import dataclass, field

CONTAINER_TYPES = ("20DC", "40DC", "40HC")

_CONFIRM_WORDS = {"да", "yes", "+", "ок", "ok", "подтверждаю"}
_CANCEL_WORDS = {"отмена", "cancel", "/cancel", "/start", "/reset"}


@dataclass
class BotDialog:
    origin_name: str | None = None
    origin_internal_ids: list[int] = field(default_factory=list)
    origin_external_ids: list[str] = field(default_factory=list)
    destination_name: str | None = None
    destination_internal_ids: list[int] = field(default_factory=list)
    destination_external_ids: list[str] = field(default_factory=list)
    container_type: str | None = None
    cargo_weight: float | None = None
    dispatch_date: str | None = None
    cargo_codes: list[str] = field(default_factory=list)
    door_delivery: bool = False
    via_alternative_ports: bool = False
    container_rental: bool = False
    rental_usage_days: int | None = None
    stage: str = "collecting"
    candidates: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "origin_name": self.origin_name,
            "origin_internal_ids": self.origin_internal_ids,
            "origin_external_ids": self.origin_external_ids,
            "destination_name": self.destination_name,
            "destination_internal_ids": self.destination_internal_ids,
            "destination_external_ids": self.destination_external_ids,
            "container_type": self.container_type,
            "cargo_weight": self.cargo_weight,
            "dispatch_date": self.dispatch_date,
            "cargo_codes": self.cargo_codes,
            "door_delivery": self.door_delivery,
            "via_alternative_ports": self.via_alternative_ports,
            "container_rental": self.container_rental,
            "rental_usage_days": self.rental_usage_days,
            "stage": self.stage,
            "candidates": self.candidates,
        }

    @classmethod
    def from_dict(cls, data: dict) -> BotDialog:
        return cls(
            origin_name=data.get("origin_name"),
            origin_internal_ids=list(data.get("origin_internal_ids") or []),
            origin_external_ids=list(data.get("origin_external_ids") or []),
            destination_name=data.get("destination_name"),
            destination_internal_ids=list(data.get("destination_internal_ids") or []),
            destination_external_ids=list(data.get("destination_external_ids") or []),
            container_type=data.get("container_type"),
            cargo_weight=data.get("cargo_weight"),
            dispatch_date=data.get("dispatch_date"),
            cargo_codes=list(data.get("cargo_codes") or []),
            door_delivery=bool(data.get("door_delivery")),
            via_alternative_ports=bool(data.get("via_alternative_ports")),
            container_rental=bool(data.get("container_rental")),
            rental_usage_days=data.get("rental_usage_days"),
            stage=data.get("stage") or "collecting",
            candidates=list(data.get("candidates") or []),
        )


@dataclass
class ParsedMessage:
    origin_query: str | None = None
    destination_query: str | None = None
    container_type: str | None = None
    cargo_weight: float | None = None
    dispatch_date: str | None = None
    cargo_codes: list[str] | None = None
    door_delivery: bool | None = None
    via_alternative_ports: bool | None = None
    container_rental: bool | None = None
    rental_usage_days: int | None = None
    skip_date: bool = False
    selection: list[int] | None = None
    confirmed: bool = False
    cancelled: bool = False


def _labelled_value(text: str, labels: tuple[str, ...], stop_labels: tuple[str, ...]) -> str | None:
    stop_pattern = "|".join(re.escape(label) for label in stop_labels)
    for label in labels:
        match = re.search(
            rf"(?<!\S)(?:{re.escape(label)})\s*[:\-]?\s*(.+?)(?=\s+(?:{stop_pattern})\b|$)",
            text,
            flags=re.IGNORECASE,
        )
        if match:
            value = match.group(1).strip().strip(",")
            if value:
                return value
    return None


def _parse_container(lowered: str) -> str | None:
    container_match = re.search(r"(20|40)\s*['’]?\s*(dc|hc)?", lowered)
    if not container_match:
        return None
    size, kind = container_match.group(1), container_match.group(2)
    if size == "20":
        return "20DC"
    return "40DC" if kind == "dc" else "40HC"


def _parse_weight(lowered: str) -> float | None:
    weight_match = re.search(r"(\d+(?:[.,]\d+)?)\s*(кг|kg|т(?:онн[ауы]?)?\b|t\b)", lowered)
    if not weight_match:
        return None
    value = float(weight_match.group(1).replace(",", "."))
    return value / 1000 if weight_match.group(2) in ("кг", "kg") else value


def _parse_date(text: str, lowered: str, today: datetime.date) -> tuple[str | None, bool]:
    date_match = re.search(r"(\d{4})-(\d{2})-(\d{2})", text) or re.search(r"(\d{2})\.(\d{2})\.(\d{4})", text)
    if date_match:
        parts = [int(part) for part in date_match.groups()]
        try:
            parsed_date = (
                datetime.date(parts[0], parts[1], parts[2])
                if len(date_match.group(1)) == 4
                else datetime.date(parts[2], parts[1], parts[0])
            )
            return parsed_date.isoformat(), False
        except ValueError:
            return None, False
    if "завтра" in lowered:
        return (today + datetime.timedelta(days=1)).isoformat(), False
    if "сегодня" in lowered:
        return today.isoformat(), False
    return None, "пропустить" in lowered or "skip" in lowered


def _parse_options(lowered: str, parsed: ParsedMessage) -> None:
    if "без двери" in lowered:
        parsed.door_delivery = False
    elif "до двери" in lowered or "door" in lowered:
        parsed.door_delivery = True

    if "без альтернатив" in lowered:
        parsed.via_alternative_ports = False
    elif "альтернативн" in lowered:
        parsed.via_alternative_ports = True

    if "без аренды" in lowered:
        parsed.container_rental = False
    elif "аренда" in lowered or "soc" in lowered:
        parsed.container_rental = True

    rental_days_match = re.search(r"аренд\w*[^0-9]{0,24}(\d+)\s*(?:дн|days?)", lowered) or re.search(
        r"(\d+)\s*(?:дн|days?)[^0-9]{0,24}аренд", lowered
    )
    if rental_days_match:
        parsed.rental_usage_days = int(rental_days_match.group(1))


def _parse_codes(text: str) -> list[str] | None:
    codes_match = re.search(r"(?:коды|tn ved|hs)\s*[:\-]?\s*(.+)$", text, flags=re.IGNORECASE)
    if not codes_match:
        return None
    return [
        token.replace(".", "").strip()
        for token in re.split(r"[,\s;]+", codes_match.group(1))
        if token.replace(".", "").strip().isdigit()
    ]


def parse_message(text: str, today: datetime.date) -> ParsedMessage:
    lowered = text.lower().strip()
    parsed = ParsedMessage()

    if lowered in _CANCEL_WORDS or lowered.startswith(("/start", "/reset", "/cancel")):
        parsed.cancelled = True
        return parsed

    if lowered in _CONFIRM_WORDS:
        parsed.confirmed = True
        return parsed

    if re.fullmatch(r"\d+(?:[,\s]+\d+)*", lowered):
        parsed.selection = [int(part) for part in re.split(r"[,\s]+", lowered) if part.isdigit()]
        return parsed

    stop_labels = ("откуда", "куда", "from", "to", "вес", "контейнер", "контейнерa", "дата", "коды", "weight", "date")
    parsed.origin_query = _labelled_value(text, ("откуда", "from"), ("куда", "to") + stop_labels[2:])
    parsed.destination_query = _labelled_value(text, ("куда", "to"), stop_labels)
    parsed.container_type = _parse_container(lowered)
    parsed.cargo_weight = _parse_weight(lowered)
    parsed.dispatch_date, parsed.skip_date = _parse_date(text, lowered, today)
    _parse_options(lowered, parsed)
    parsed.cargo_codes = _parse_codes(text)
    return parsed


def parse_profit_command(text: str) -> dict[str, tuple[float, str]] | None:
    if not text.lower().startswith("/profit"):
        return None

    updates: dict[str, tuple[float, str]] = {}
    pattern = re.compile(r"(sea|rail|drop|truck)\s*=\s*(\d+(?:[.,]\d+)?)\s*([a-zа-я]{3})?", re.IGNORECASE)
    for article, amount, currency in pattern.findall(text):
        updates[article.lower()] = (float(amount.replace(",", ".")), (currency or "USD").upper())
    return updates or None


def missing_fields(dialog: BotDialog) -> list[str]:
    missing: list[str] = []
    if not dialog.origin_name:
        missing.append("откуда (пункт отправления)")
    if not dialog.destination_name:
        missing.append("куда (пункт назначения)")
    if not dialog.container_type:
        missing.append("контейнер: 20DC, 40DC или 40HC")
    if dialog.cargo_weight is None:
        missing.append("вес груза в тоннах")
    if not dialog.dispatch_date:
        missing.append("дата отправки (или напишите «пропустить» — будет завтра)")
    return missing


def summary(dialog: BotDialog) -> str:
    lines = ["Проверьте запрос:"]
    lines.append(f"Откуда: {dialog.origin_name or '—'}")
    lines.append(f"Куда: {dialog.destination_name or '—'}")
    lines.append(f"Контейнер: {dialog.container_type or '—'}")
    lines.append(f"Вес: {dialog.cargo_weight} т" if dialog.cargo_weight is not None else "Вес: —")
    lines.append(f"Дата: {dialog.dispatch_date or '—'}")
    lines.append(f"Коды груза: {', '.join(dialog.cargo_codes) if dialog.cargo_codes else 'нет'}")
    if dialog.door_delivery:
        lines.append("До двери: да")
    if dialog.via_alternative_ports:
        lines.append("Через альтернативные порты: да")
    if dialog.container_rental:
        days = f", {dialog.rental_usage_days} дн." if dialog.rental_usage_days is not None else ""
        lines.append(f"Аренда SOC: да{days}")
    return "\n".join(lines)
