import datetime

from shared.database import Base
from sqlalchemy import BigInteger, DateTime, Float, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column


class VkBotUserModel(Base):
    uid = ("vk_user_id",)

    __tablename__ = "vk_bot_users"
    __table_args__ = (UniqueConstraint(*uid, name="uk__vk_bot_user"),)

    id: Mapped[int] = mapped_column(primary_key=True)  # noqa: A003
    vk_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    sea_profit: Mapped[float | None] = mapped_column(Float, nullable=True)
    sea_profit_currency: Mapped[str | None] = mapped_column(String(10), nullable=True)
    rail_profit: Mapped[float | None] = mapped_column(Float, nullable=True)
    rail_profit_currency: Mapped[str | None] = mapped_column(String(10), nullable=True)
    drop_profit: Mapped[float | None] = mapped_column(Float, nullable=True)
    drop_profit_currency: Mapped[str | None] = mapped_column(String(10), nullable=True)
    truck_profit: Mapped[float | None] = mapped_column(Float, nullable=True)
    truck_profit_currency: Mapped[str | None] = mapped_column(String(10), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, default=datetime.datetime.now
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, default=datetime.datetime.now, onupdate=datetime.datetime.now
    )
