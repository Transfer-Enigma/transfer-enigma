from decimal import Decimal

from shared.database import Base
from sqlalchemy import Index, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column


class DemoGuestModel(Base):
    __tablename__ = "demo_guests"
    __table_args__ = (Index("ix_demo_guests_uid", "uid", unique=True),)

    id: Mapped[int] = mapped_column(primary_key=True)  # noqa: A003
    uid: Mapped[str] = mapped_column(String(64))
    sea_profit: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))
    sea_profit_currency: Mapped[str] = mapped_column(String(3), default="USD")
    rail_profit: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))
    rail_profit_currency: Mapped[str] = mapped_column(String(3), default="USD")
