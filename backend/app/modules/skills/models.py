from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Skill(Base):
    """Canonical skills taxonomy, public and shared by candidates and jobs."""

    __tablename__ = "skills"
    __table_args__ = (Index("ix_skills_aliases", "aliases", postgresql_using="gin"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    category: Mapped[str] = mapped_column(String(50), default="other")
    # Lower-cased alternative spellings, matched during normalisation.
    aliases: Mapped[list[str]] = mapped_column(ARRAY(String(100)), default=list)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("skills.id", ondelete="SET NULL"))
    is_verified: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
