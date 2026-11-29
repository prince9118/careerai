"""job embeddings per model

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-29 15:00:00

Jobs are public, so every job keeps a local embedding and, when a provider is configured,
an OpenAI one as well. Candidates without AI-processing consent only have local vectors;
with jobs in both spaces, every candidate stays comparable with every job.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("pk_job_embeddings", "job_embeddings", type_="primary")
    op.create_primary_key("pk_job_embeddings", "job_embeddings", ["job_id", "kind", "model"])


def downgrade() -> None:
    # Keep one vector per (job, kind): prefer the provider vector over the local one.
    op.execute(
        "DELETE FROM job_embeddings a USING job_embeddings b "
        "WHERE a.job_id = b.job_id AND a.kind = b.kind AND a.model = 'local-hash-v1' "
        "AND b.model <> 'local-hash-v1'"
    )
    op.drop_constraint("pk_job_embeddings", "job_embeddings", type_="primary")
    op.create_primary_key("pk_job_embeddings", "job_embeddings", ["job_id", "kind"])
