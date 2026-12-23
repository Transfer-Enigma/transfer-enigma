from datetime import datetime

from shared.database import Base
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .role import RoleModel


class UserModel(Base):
    __tablename__ = "users"
    __table_args__ = (
        Index("ix_users_login", "login", unique=True),
        Index("ix_users_api_key_hash", "api_key_hash", unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True)  # noqa: A003
    login: Mapped[str] = mapped_column(String(128), nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    auth_method: Mapped[str] = mapped_column(String(16), default="password", nullable=False)
    api_key_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    api_key_hint: Mapped[str | None] = mapped_column(String(16), nullable=True)
    api_key_created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", name="fk__user_role"), nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    token_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    role: Mapped[RoleModel] = relationship()
