"""properties.post_missing_at: channel check grace period before archiving an object whose post vanished.

Revision ID: 0043
Revises: 0042
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0043'
down_revision: Union[str, Sequence[str], None] = '0042'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("properties", sa.Column("post_missing_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("properties", "post_missing_at")
