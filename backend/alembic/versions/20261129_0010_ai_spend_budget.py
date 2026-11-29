"""ai spend budget

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-29 18:00:00

Running spend on the model provider, per period ('YYYY-MM' or 'total'). The app role cannot
touch the table directly; it reads and adds through two SECURITY DEFINER functions, so spend
can only grow and is the same for the API, the worker and the eval.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.core.migration_helpers import app_login_role

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FUNCTIONS = """
CREATE OR REPLACE FUNCTION cp_ai_spend(p text) RETURNS numeric
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT COALESCE((SELECT usd FROM ai_spend WHERE period = p), 0)
$$;

CREATE OR REPLACE FUNCTION cp_ai_add_spend(p text, amount numeric) RETURNS numeric
LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = public AS $$
  INSERT INTO ai_spend (period, usd, updated_at) VALUES (p, GREATEST(amount, 0), now())
  ON CONFLICT (period) DO UPDATE
    SET usd = ai_spend.usd + GREATEST(EXCLUDED.usd, 0), updated_at = now()
  RETURNING usd
$$;
"""


def upgrade() -> None:
    op.create_table(
        "ai_spend",
        sa.Column("period", sa.String(length=16), nullable=False),
        sa.Column("usd", sa.Numeric(12, 6), server_default="0", nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("period", name=op.f("pk_ai_spend")),
    )
    op.execute("ALTER TABLE ai_spend ENABLE ROW LEVEL SECURITY")  # no policies: no direct access
    op.execute(FUNCTIONS)
    login = app_login_role()
    for fn in ("cp_ai_spend(text)", "cp_ai_add_spend(text, numeric)"):
        op.execute(f"REVOKE ALL ON FUNCTION {fn} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {fn} TO {login}")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS cp_ai_add_spend(text, numeric)")
    op.execute("DROP FUNCTION IF EXISTS cp_ai_spend(text)")
    op.drop_table("ai_spend")
