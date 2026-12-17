import enum

from shared.database import Base
from shared.models.lang import Lang
from sqlalchemy import Enum, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column


class PointSynonymApplyMode(enum.StrEnum):
    LOAD = "LOAD"
    SEARCH = "SEARCH"
    SEARCH_MERGE = "SEARCH_MERGE"


class PointSynonymModel(Base):
    __tablename__ = "point_synonyms"
    __table_args__ = (
        UniqueConstraint("lang", "origin", "apply_mode", name="uk__point_synonym_lang_origin_mode"),
        Index("ix_point_synonym_apply_mode", "apply_mode"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)  # noqa: A003
    lang: Mapped[Lang] = mapped_column(
        Enum(Lang, name="point_synonym_lang", validate_strings=True)
    )
    origin: Mapped[str] = mapped_column(String(100))
    synonyms: Mapped[str] = mapped_column(Text)
    apply_mode: Mapped[PointSynonymApplyMode] = mapped_column(
        Enum(
            PointSynonymApplyMode,
            validate_strings=True,
        )
    )
