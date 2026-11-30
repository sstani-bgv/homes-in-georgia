"""properties.deleted_at / deleted_by: «Удалить карточку» (admin / superadmin) is a soft delete.

Revision ID: 0040
Revises: 0039
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0040'
down_revision: Union[str, Sequence[str], None] = '0039'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("properties", sa.Column("deleted_at", sa.DateTime(timezone=True)))
    op.add_column("properties", sa.Column("deleted_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")))


def downgrade() -> None:
    op.drop_column("properties", "deleted_by")
    op.drop_column("properties", "deleted_at")
