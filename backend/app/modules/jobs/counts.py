import uuid

from sqlalchemy.ext.asyncio import AsyncSession


async def application_counts(db: AsyncSession, job_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    """Applications per job. Applications arrive in Milestone 9."""
    return {}
