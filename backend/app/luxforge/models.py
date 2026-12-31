"""Which Foundry account is which Securo user (LuxForge fork, sign-in hook 3).

Its own metadata, like the household module's, so Securo's schema checks never see it. The
table comes from the LuxForge chain (``luxforge_migrations``), run by
``python -m app.household.migrate upgrade`` with ``AUTH_MODE=luxforge``.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.models.user import User


class LuxForgeBase(DeclarativeBase):
    """Metadata for lf_ tables only."""


class AccountLink(LuxForgeBase):
    """One Foundry account (in Securo's realm) for one Securo user, both ways unique.

    A link is made when a new account first uses Securo (a new user is created for it) or by the
    account move for people who used Securo before. It is never made by matching an email address.
    """

    __tablename__ = "lf_account_links"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_lf_account_links_user_id"),
        CheckConstraint("origin IN ('first_use', 'moved')", name="ck_lf_account_links_origin"),
    )

    account_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(User.__table__.c.id, ondelete="CASCADE"),
        nullable=False,
    )
    linked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # How it was made: "first_use" (a new account) or "moved" (the account move).
    origin: Mapped[str] = mapped_column(String(16), nullable=False)
