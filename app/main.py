"""Statute API — FastAPI backend scaffold (MVP base).

Scottish LBTT / ADS compliance engine, ported from the live calculator at
calculator.html (see app/engine.py for the authoritative port notes).

Routes
------
GET  /health                  — liveness check, no auth.
POST /auth/register           — create a user (optionally with a firm).
POST /auth/login              — form login, returns a JWT bearer token.
POST /api/calculate           — run a calculation (auth required).
GET  /api/calculations        — list the caller's calculations (auth required).
GET  /api/calculations/{id}   — one calculation, caller-owned (auth required).

Every calculation is persisted with its full inputs/outputs, and an
AuditLog row is written for it — the glass-box audit trail.
"""

from __future__ import annotations

import json

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from .auth import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from .database import Base, engine, get_db
from .engine import CalculationError, calculate_transaction, generate_reference
from .models import AuditLog, Calculation, Firm, User
from .schemas import CalculationOut, CalculationRequest, TokenOut, UserOut, UserRegister

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Statute API",
    description=(
        "Deterministic Scottish LBTT / ADS compliance engine. "
        "Ported from the Statute calculator (calculator.html)."
    ),
    version="0.1.0",
)


# ── Helpers ────────────────────────────────────────────────────────────────

def _calculation_to_out(calc: Calculation) -> CalculationOut:
    outputs = json.loads(calc.outputs_json)
    return CalculationOut(
        id=calc.id,
        reference=calc.reference,
        property_type=calc.property_type,
        buyer_type=calc.buyer_type,
        price=calc.price,
        units=calc.units,
        lbtt=calc.lbtt,
        ads=calc.ads,
        total=calc.total,
        rate_band=calc.rate_band,
        citations=json.loads(calc.citations_json),
        section59_triggered=outputs.get("section59_triggered", False),
        mdr_applied=outputs.get("mdr_applied", False),
        saving=outputs.get("saving", 0),
        residential_equivalent=outputs.get("residential_equivalent", 0),
        details={
            k: v
            for k, v in outputs.items()
            if k
            not in (
                "lbtt", "ads", "total", "rate_band", "citations",
                "section59_triggered", "mdr_applied", "saving",
                "residential_equivalent",
            )
        },
        created_at=calc.created_at,
    )


# ── Health ─────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "ok", "service": "statute-api", "version": "0.1.0"}


# ── Auth ───────────────────────────────────────────────────────────────────

@app.post("/auth/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegister, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email already exists.",
        )
    firm = None
    if payload.firm_name:
        firm = db.query(Firm).filter(Firm.name == payload.firm_name).first()
        if firm is None:
            firm = Firm(name=payload.firm_name)
            db.add(firm)
            db.flush()
    user = User(
        email=payload.email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
        firm_id=firm.id if firm else None,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@app.post("/auth/login", response_model=TokenOut)
def login(
    form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.email == form.username).first()
    if user is None or not verify_password(form.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return TokenOut(access_token=create_access_token(str(user.id)))


# ── Calculations ───────────────────────────────────────────────────────────

@app.post("/api/calculate", response_model=CalculationOut, status_code=status.HTTP_201_CREATED)
def calculate(
    payload: CalculationRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        payload.validate_enums()
        result = calculate_transaction(
            property_type=payload.property_type,
            buyer_type=payload.buyer_type,
            price=payload.price,
            units=payload.units,
            owns_other=payload.owns_other,
            annual_rent=payload.annual_rent,
            lease_term_years=payload.lease_term_years,
            lease_premium=payload.lease_premium,
            lease_review=payload.lease_review,
            freeport_pct=payload.freeport_pct,
            original_price=payload.original_price,
            subsale_price=payload.subsale_price,
            subsale_nature=payload.subsale_nature,
        )
    except CalculationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except ValueError as exc:  # enum validation from the schema
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    calc = Calculation(
        reference=generate_reference(),
        user_id=user.id,
        firm_id=user.firm_id,
        property_type=payload.property_type,
        buyer_type=payload.buyer_type,
        price=int(payload.price) if payload.price is not None else None,
        units=payload.units,
        owns_other=payload.owns_other,
        inputs_json=json.dumps(payload.model_dump()),
        lbtt=result["lbtt"],
        ads=result["ads"],
        total=result["total"],
        rate_band=result["rate_band"],
        citations_json=json.dumps(result["citations"]),
        outputs_json=json.dumps(result),
    )
    db.add(calc)
    db.flush()
    db.add(
        AuditLog(
            user_id=user.id,
            calculation_id=calc.id,
            action="calculation.created",
            details_json=json.dumps(
                {
                    "reference": calc.reference,
                    "property_type": payload.property_type,
                    "buyer_type": payload.buyer_type,
                    "price": payload.price,
                    "units": payload.units,
                    "lbtt": result["lbtt"],
                    "ads": result["ads"],
                    "total": result["total"],
                    "rate_band": result["rate_band"],
                }
            ),
        )
    )
    db.commit()
    db.refresh(calc)
    return _calculation_to_out(calc)


@app.get("/api/calculations", response_model=list[CalculationOut])
def list_calculations(
    limit: int = 50,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows = (
        db.query(Calculation)
        .filter(Calculation.user_id == user.id)
        .order_by(Calculation.created_at.desc())
        .limit(max(1, min(limit, 200)))
        .all()
    )
    return [_calculation_to_out(row) for row in rows]


@app.get("/api/calculations/{calculation_id}", response_model=CalculationOut)
def get_calculation(
    calculation_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    calc = (
        db.query(Calculation)
        .filter(Calculation.id == calculation_id, Calculation.user_id == user.id)
        .first()
    )
    if calc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Calculation not found.",
        )
    return _calculation_to_out(calc)
