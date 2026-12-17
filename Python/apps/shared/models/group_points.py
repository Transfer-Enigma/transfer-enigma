from dataclasses import dataclass, field

id_type = int | str


@dataclass(frozen=True, eq=False)
class Company:
    id: id_type  # noqa: A003
    name: str

    def __hash__(self) -> int:
        return hash(self.id)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Company):
            return NotImplemented
        return self.id == other.id


@dataclass
class Translation:
    """Translation for a point includes country"""
    name: str
    country: str


@dataclass
class PortTranslation:
    """Translation for a port (only name, no country)."""
    name: str


translations_map_type = dict[str, Translation]
port_translations_map_type = dict[str, PortTranslation | None]


@dataclass
class RawPoint:
    """Raw input point with a single company."""
    id: id_type  # noqa: A003
    company: Company
    translates: translations_map_type = field(default_factory=dict)


@dataclass
class GroupedPoint:
    """Point after company grouping – contains all companies and IDs for a given full name."""
    ids: set[int] = field(default_factory=set)
    external_ids: set[str] = field(default_factory=set)
    companies: set[Company] = field(default_factory=set)
    translates: translations_map_type = field(default_factory=dict)


@dataclass
class GroupedPort:
    ids: set[int] = field(default_factory=set)
    external_ids: set[str] = field(default_factory=set)
    companies: set[Company] = field(default_factory=set)
    translates: port_translations_map_type = field(default_factory=dict)


@dataclass
class GroupedPointWithPort:
    """Final point after port grouping. Contains all original IDs that map to this base point."""
    ids: set[int] = field(default_factory=set)
    external_ids: set[str] = field(default_factory=set)
    companies: set[Company] = field(default_factory=set)
    translates: translations_map_type = field(default_factory=dict)
    ports: list[GroupedPort] = field(default_factory=list)
    # Fold maps by rule language; empty when no rule touches the point.
    origin: dict[str, str] = field(default_factory=dict)
    synonyms: dict[str, list[str]] = field(default_factory=dict)
