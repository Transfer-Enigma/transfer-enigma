from dataclasses import dataclass
from typing import Literal

ErrorSource = Literal["internal", "external"]


@dataclass(frozen=True)
class RouteError:
    error_type: str
    error_text: str
    source: ErrorSource | None = None
