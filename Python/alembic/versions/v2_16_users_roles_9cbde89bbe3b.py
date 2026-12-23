"""v2_16_users_roles

Revision ID: 9cbde89bbe3b
Revises: 2f1e3d76d927
Create Date: 2026-12-23

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "9cbde89bbe3b"
down_revision: Union[str, Sequence[str], None] = "2f1e3d76d927"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

MANAGER_PERMISSIONS = [
    "calculator.access",
    "data.read",
    "data.write",
    "data.import",
    "db.dump",
    "db.load",
    "db.erase",
    "cache.read",
    "cache.invalidate",
]


def upgrade() -> None:
    op.create_table(
        "roles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("permissions", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )
    op.create_index("ix_roles_slug", "roles", ["slug"], unique=True)
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("login", sa.String(length=128), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=True),
        sa.Column("auth_method", sa.String(length=16), nullable=False, server_default="password"),
        sa.Column("api_key_hash", sa.String(length=128), nullable=True),
        sa.Column("api_key_hint", sa.String(length=16), nullable=True),
        sa.Column("api_key_created_at", sa.DateTime(), nullable=True),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], name="fk__user_role"),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )
    op.create_index("ix_users_login", "users", ["login"], unique=True)
    op.create_index("ix_users_api_key_hash", "users", ["api_key_hash"], unique=True)
    op.create_index("ix_users_role_id", "users", ["role_id"])

    roles = sa.table(
        "roles",
        sa.column("slug", sa.String),
        sa.column("name", sa.String),
        sa.column("is_system", sa.Boolean),
        sa.column("permissions", sa.JSON),
    )
    op.bulk_insert(
        roles,
        [
            {"slug": "admin", "name": "Administrator", "is_system": True, "permissions": ["*"]},
            {"slug": "manager", "name": "Manager", "is_system": True, "permissions": MANAGER_PERMISSIONS},
            {"slug": "user", "name": "User", "is_system": True, "permissions": ["calculator.access"]},
        ],
    )


def downgrade() -> None:
    op.drop_index("ix_users_role_id", table_name="users")
    op.drop_index("ix_users_api_key_hash", table_name="users")
    op.drop_index("ix_users_login", table_name="users")
    op.drop_table("users")
    op.drop_index("ix_roles_slug", table_name="roles")
    op.drop_table("roles")
