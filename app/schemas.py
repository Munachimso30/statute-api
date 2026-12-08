"""Pydantic request/response schemas for the API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from .engine import VALID_BUYER_TYPES, VALID_PROPERTY_TYPES


class UserRegister(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, description="Minimum 8 characters.")
    full_name: str | None = None
    firm_name: str | None = None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str | None
    firm_id: int | None
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class CalculationRequest(BaseModel):
    """Mirrors the fields of the JS calculator form.

    Only the fields relevant to the chosen property_type are needed:
    - lease: annual_rent + lease_term_years (+ optional lease_premium,
      lease_review)
    - subsale: original_price + subsale_price (+ subsale_nature)
    - greenfreeport: price + freeport_pct
    - everything else: price (+ units for residential)
    Buyer types that need it must also send owns_other ('yes'/'no').
    """

    property_type: str = Field(default="residential")
    buyer_type: str = Field(default="individual")
    price: float | None = Field(default=None, gt=0)
    units: int = Field(default=1, ge=1)
    owns_other: str | None = Field(default=None, pattern="^(yes|no)$")
    annual_rent: float | None = Field(default=None, gt=0)
    lease_term_years: int | None = Field(default=None, gt=0)
    lease_premium: float | None = Field(default=None, ge=0)
    lease_review: bool = False
    freeport_pct: float | None = Field(default=None, ge=0, le=100)
    original_price: float | None = Field(default=None, gt=0)
    subsale_price: float | None = Field(default=None, gt=0)
    subsale_nature: str | None = Field(default=None, pattern="^(residential|non_residential)$")

    def validate_enums(self) -> None:
        if self.property_type not in VALID_PROPERTY_TYPES:
            raise ValueError(f"property_type must be one of {VALID_PROPERTY_TYPES}")
        if self.buyer_type not in VALID_BUYER_TYPES:
            raise ValueError(f"buyer_type must be one of {VALID_BUYER_TYPES}")


class CalculationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    reference: str
    property_type: str
    buyer_type: str
    price: int | None
    units: int
    lbtt: int | None
    ads: int
    total: int | None
    rate_band: str
    citations: list[str]
    section59_triggered: bool
    mdr_applied: bool
    saving: int
    residential_equivalent: int
    details: dict
    created_at: datetime
