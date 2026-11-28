import uuid

from sqlalchemy.ext.asyncio import AsyncSession


async def application_counts(db: AsyncSession, job_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    from app.modules.applications.service import application_counts as counts

    return await counts(db, job_ids)
