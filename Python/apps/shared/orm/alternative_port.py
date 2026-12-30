from shared.database import Base
from shared.orm.point import PointModel
from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship


class AlternativePortModel(Base):
    uid = ("point_id", "alternative_point_id")

    __tablename__ = "alternative_ports"
    __table_args__ = (UniqueConstraint(*uid, name="uk__alternative_port_pair"),)

    id: Mapped[int] = mapped_column(primary_key=True)  # noqa: A003
    point_id: Mapped[int] = mapped_column(
        ForeignKey("points.id", name="fk__alternative_port_point", ondelete="CASCADE"),
        nullable=False,
    )
    alternative_point_id: Mapped[int] = mapped_column(
        ForeignKey("points.id", name="fk__alternative_port_alternative", ondelete="CASCADE"),
        nullable=False,
    )

    point: Mapped[PointModel] = relationship(foreign_keys=[point_id])
    alternative_point: Mapped[PointModel] = relationship(foreign_keys=[alternative_point_id])
