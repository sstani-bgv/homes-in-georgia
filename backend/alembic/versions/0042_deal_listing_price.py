"""deals.listing_price / price_reason: the actual deal price is kept apart from the ad's price (P0-3).

Revision ID: 0042
Revises: 0041
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0042'
down_revision: Union[str, Sequence[str], None] = '0041'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("deals", sa.Column("listing_price", sa.Numeric(14, 2)))
    op.add_column("deals", sa.Column("price_reason", sa.Text()))


def downgrade() -> None:
    op.drop_column("deals", "price_reason")
    op.drop_column("deals", "listing_price")
