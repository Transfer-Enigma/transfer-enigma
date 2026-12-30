import datetime

from shared.database import Base
from shared.orm.container import ContainerModel
from shared.orm.point import PointModel
from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship


class RentalRateModel(Base):
    uid = ("pickup_point_id", "return_point_id", "container_id", "effective_from", "effective_to")

    __tablename__ = "rental_rates"
    __table_args__ = (UniqueConstraint(*uid, name="uk__rental_rate_match"),)

    id: Mapped[int] = mapped_column(primary_key=True)  # noqa: A003
    pickup_point_id: Mapped[int] = mapped_column(
        ForeignKey("points.id", name="fk__rental_rate_pickup", ondelete="CASCADE"),
        nullable=False,
    )
    return_point_id: Mapped[int] = mapped_column(
        ForeignKey("points.id", name="fk__rental_rate_return", ondelete="CASCADE"),
        nullable=False,
    )
    container_id: Mapped[int] = mapped_column(
        ForeignKey("containers.id", name="fk__rental_rate_container"),
        nullable=False,
    )
    price: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str | None] = mapped_column(String(10), nullable=True)
    conversation_percents: Mapped[float | None] = mapped_column(Float, nullable=True)
    deposit_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    deposit_currency: Mapped[str | None] = mapped_column(String(10), nullable=True)
    free_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    daily_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    daily_currency: Mapped[str | None] = mapped_column(String(10), nullable=True)
    effective_from: Mapped[datetime.date] = mapped_column(DateTime(timezone=False), nullable=False)
    effective_to: Mapped[datetime.date] = mapped_column(DateTime(timezone=False), nullable=False)

    pickup_point: Mapped[PointModel] = relationship(foreign_keys=[pickup_point_id])
    return_point: Mapped[PointModel] = relationship(foreign_keys=[return_point_id])
    container: Mapped[ContainerModel] = relationship()
