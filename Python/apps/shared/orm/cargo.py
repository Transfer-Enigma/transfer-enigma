from shared.database import Base
from sqlalchemy import Boolean, Float, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column


class CargoSanctionModel(Base):
    uid = ("code",)

    __tablename__ = "cargo_sanctions"
    __table_args__ = (UniqueConstraint(*uid, name="uk__cargo_sanction_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)  # noqa: A003
    code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    sanctioned: Mapped[bool] = mapped_column(Boolean, nullable=False)
    price_threshold: Mapped[float | None] = mapped_column(Float, nullable=True)
    threshold_currency: Mapped[str | None] = mapped_column(String(10), nullable=True)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)


class CargoGuardModel(Base):
    uid = ("code",)

    __tablename__ = "cargo_guards"
    __table_args__ = (UniqueConstraint(*uid, name="uk__cargo_guard_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)  # noqa: A003
    code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    guard_required: Mapped[bool] = mapped_column(Boolean, nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)


class CargoCodeMappingModel(Base):
    uid = ("code",)

    __tablename__ = "cargo_code_mappings"
    __table_args__ = (UniqueConstraint(*uid, name="uk__cargo_code_mapping_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)  # noqa: A003
    code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
