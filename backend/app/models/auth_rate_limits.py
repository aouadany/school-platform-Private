"""Failed-password counters. Source: learnstick e820849e backend/app/models/auth_rate_limits.py.

One row per (bucket, hashed key, fixed window). key_hash is the SHA-256 of the identifier, never the raw e-mail or IP."""
from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class AuthRateLimit(Base):
    __tablename__ = "auth_rate_limits"
    __table_args__ = (Index("ix_auth_rate_limits_window_start", "window_start"),)

    bucket: Mapped[str] = mapped_column(Text, primary_key=True)  # 'pw:account' | 'pw:ip'
    key_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, nullable=False)
