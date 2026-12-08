"""SQLAlchemy models.

User / Firm / Calculation / AuditLog.

Every calculation is stored with its full inputs and outputs, and every
calculation also writes an AuditLog row — the glass-box audit trail: who ran
what, on which inputs, and what the engine returned. Nothing in this file
stores a password in plain text (see auth.py — bcrypt hashes only).
"""

from __future__ import annotations

from datetime import datetime, timezone


def _utcnow() -> datetime:
    """Timezone-aware UTC now (datetime.utcnow() is deprecated)."""
    return datetime.now(timezone.utc)

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from .database import Base


class Firm(Base):
    __tablename__ = "firms"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, unique=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)

    users = relationship("User", back_populates="firm")
    calculations = relationship("Calculation", back_populates="firm")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), nullable=False, unique=True, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=True)
    firm_id = Column(Integer, ForeignKey("firms.id"), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False)

    firm = relationship("Firm", back_populates="users")
    calculations = relationship("Calculation", back_populates="user")
    audit_logs = relationship("AuditLog", back_populates="user")


class Calculation(Base):
    __tablename__ = "calculations"

    id = Column(Integer, primary_key=True, index=True)
    reference = Column(String(32), nullable=False, unique=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    firm_id = Column(Integer, ForeignKey("firms.id"), nullable=True)

    # Inputs (as submitted)
    property_type = Column(String(64), nullable=False)
    buyer_type = Column(String(64), nullable=False)
    price = Column(Integer, nullable=True)
    units = Column(Integer, default=1, nullable=False)
    owns_other = Column(String(8), nullable=True)
    inputs_json = Column(Text, nullable=False, default="{}")

    # Outputs (from the engine)
    lbtt = Column(Integer, nullable=True)  # None only for lease 3-year review
    ads = Column(Integer, nullable=False, default=0)
    total = Column(Integer, nullable=True)
    rate_band = Column(String(128), nullable=False)
    citations_json = Column(Text, nullable=False, default="[]")
    outputs_json = Column(Text, nullable=False, default="{}")

    created_at = Column(DateTime, default=_utcnow, nullable=False)

    user = relationship("User", back_populates="calculations")
    firm = relationship("Firm", back_populates="calculations")
    audit_logs = relationship("AuditLog", back_populates="calculation")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    calculation_id = Column(Integer, ForeignKey("calculations.id"), nullable=True)
    action = Column(String(64), nullable=False)  # e.g. "calculation.created"
    details_json = Column(Text, nullable=False, default="{}")
    created_at = Column(DateTime, default=_utcnow, nullable=False)

    user = relationship("User", back_populates="audit_logs")
    calculation = relationship("Calculation", back_populates="audit_logs")
