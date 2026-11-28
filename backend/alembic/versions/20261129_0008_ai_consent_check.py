"""ai consent check for company-side AI features

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-29 10:00:00
"""

from collections.abc import Sequence

from alembic import op
from app.core.migration_helpers import app_login_role

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Company features (match explanations, application briefs, interview questions, outreach
# drafts) may send candidate data to the model provider only if that candidate has granted
# AI-processing consent. Companies cannot read consents under RLS, so this SECURITY DEFINER
# function answers with a boolean, and only for candidates the caller may already see:
# the candidate themself, a company that can view them, or a company they applied to.
UP_SQL = """
CREATE OR REPLACE FUNCTION cp_candidate_ai_ok(cand uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT COALESCE((
    SELECT c.granted
    FROM consents c
    JOIN candidate_profiles p ON p.user_id = c.user_id
    WHERE p.id = cand
      AND c.consent_type = 'ai_processing'
      AND (
        cand = app_candidate_id()
        OR cp_company_can_view(cand)
        OR (app_company_id() IS NOT NULL AND EXISTS (
          SELECT 1 FROM applications a
          WHERE a.candidate_id = cand AND a.company_id = app_company_id()
        ))
      )
    ORDER BY c.created_at DESC, c.id DESC
    LIMIT 1
  ), false)
$$;
REVOKE ALL ON FUNCTION cp_candidate_ai_ok(uuid) FROM PUBLIC;
"""


def upgrade() -> None:
    op.execute(UP_SQL)
    op.execute(f"GRANT EXECUTE ON FUNCTION cp_candidate_ai_ok(uuid) TO {app_login_role()}")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS cp_candidate_ai_ok(uuid)")
