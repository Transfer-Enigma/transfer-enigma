from shared.database import Base
from sqlalchemy import Float, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column


class ContainerModel(Base):
    uid = ("size", "type", "weight_from", "weight_to")

    __tablename__ = "containers"
    __table_args__ = (UniqueConstraint(*uid, name="uk__containers_uid"),)

    id: Mapped[int] = mapped_column(primary_key=True)  # noqa: A003
    size: Mapped[int] = mapped_column()
    weight_from: Mapped[float] = mapped_column(Float)
    weight_to: Mapped[float] = mapped_column(Float)
    name: Mapped[str] = mapped_column(String(30))
    type: Mapped[str] = mapped_column(String(6))  # noqa: A003
