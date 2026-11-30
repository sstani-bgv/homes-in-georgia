"""listings.seller_type: owner | agency. The site fetchers now also collect the ads of agencies / developers (myhome, livo,
ss.ge, korter); the CRM feed shows owners by default, «Агентства» / «Все» on request.

Revision ID: 0041
Revises: 0040
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0041'
down_revision: Union[str, Sequence[str], None] = '0040'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("listings", sa.Column("seller_type", sa.Text(), nullable=False, server_default="owner"))
    op.create_check_constraint("listings_seller_type_check", "listings", "seller_type IN ('owner', 'agency')")


def downgrade() -> None:
    op.drop_constraint("listings_seller_type_check", "listings", type_="check")
    op.drop_column("listings", "seller_type")
