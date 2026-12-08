# Statute API — FastAPI backend scaffold (MVP base)

Deterministic Scottish LBTT / ADS compliance engine, ported faithfully from
the live Statute calculator (`calculator.html` in the `Munachimso30/statute-site`
repo). This is a scaffold for the user to build on — API only, no frontend,
not a production deployment.

## What it does

- **Engine** (`app/engine.py`) — Python port of the JS functions:
  `calculateResidentialLBTT`, `calculateFirstTimeBuyerLBTT`,
  `calculateNonResidentialLBTT`, `calculateMDR`, `calculateLeaseNPV`,
  `calculateLeaseTax`, plus the `calculate()` orchestration (Section 59,
  MDR, ADS at 8%, FTB relief, leases, Green Freeport, shared ownership,
  sub-sale, relief buyer types) and the ADS citation builder. One deliberate
  difference from the JS: Python's `round()` is banker's rounding, so the
  port uses `js_round()` (halves round up) everywhere the JS calls
  `Math.round`, keeping the numbers identical to the live calculator.
- **Auth** (`app/auth.py`) — bcrypt password hashing, JWT bearer tokens.
  No hardcoded passwords or secrets; `SECRET_KEY` comes from the environment.
- **Models** (`app/models.py`) — User, Firm, Calculation, AuditLog. Every
  calculation is stored with its inputs/outputs, and an AuditLog row is
  written for it (the glass-box audit trail).
- **API** (`app/main.py`) — `GET /health`, `POST /auth/register`,
  `POST /auth/login`, `POST /api/calculate`, `GET /api/calculations`,
  `GET /api/calculations/{id}`.

## Setup

```bash
cd statute-backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then set a real SECRET_KEY in .env
```

Generate a secret key with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## Run

```bash
uvicorn app.main:app --reload
```

Then open http://127.0.0.1:8000/docs for the interactive API docs.

## Tests

```bash
pytest -v
```

The engine tests (`tests/test_engine.py`) check the port against values
computed by running the original JavaScript in Node — including the two
headline cases: £1,200,000 / 6 dwellings → LBTT £48,500, and £600,000 /
6 dwellings → LBTT £18,500 (both Section 59, non-residential rates).

## Example

```bash
# Register
curl -X POST localhost:8000/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"you@firm.example","password":"a-strong-password","firm_name":"Barnetts"}'

# Log in (returns a JWT)
TOKEN=$(curl -s -X POST localhost:8000/auth/login \
  -d 'username=you@firm.example&password=a-strong-password' | python -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')

# Calculate — six-flat block, £600,000, Section 59
curl -X POST localhost:8000/api/calculate \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"property_type":"residential","buyer_type":"individual","price":600000,"units":6,"owns_other":"no"}'
# -> {"lbtt": 18500, "ads": 0, "total": 18500, "rate_band": "Non-Residential (s.59)", ...}
```

## Switching to Postgres

Set `DATABASE_URL` in `.env`, e.g.
`DATABASE_URL=postgresql+psycopg2://user:password@localhost:5432/statute`,
install the driver (`pip install psycopg2-binary`), and restart. Tables are
created automatically on startup.

## What is NOT in this scaffold (next steps)

- PDF certificates and emailed certificates (currently client-side only)
- Stripe billing / trials / subscription enforcement
- The de-grouping charge module and linked-transactions detection
- Rate-limiting, CORS lockdown, and production hardening (HTTPS, real
  secret management, Alembic migrations instead of `create_all`)
