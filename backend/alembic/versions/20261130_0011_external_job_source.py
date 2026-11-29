"""external job source

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-30 10:00:00

Jobs imported once from companies' public careers pages carry where they came from and
the page where candidates apply.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("source", sa.String(length=40), nullable=True))
    op.add_column("jobs", sa.Column("source_url", sa.String(length=1000), nullable=True))


def downgrade() -> None:
    op.drop_column("jobs", "source_url")
    op.drop_column("jobs", "source")
