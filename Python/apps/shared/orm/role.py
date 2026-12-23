from shared.database import Base
from sqlalchemy import JSON, Boolean, Index, String
from sqlalchemy.orm import Mapped, mapped_column


class RoleModel(Base):
    __tablename__ = "roles"
    __table_args__ = (Index("ix_roles_slug", "slug", unique=True),)

    id: Mapped[int] = mapped_column(primary_key=True)  # noqa: A003
    slug: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    permissions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
