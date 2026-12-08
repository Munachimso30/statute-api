"""Statute LBTT/ADS calculation engine — Python port.

This module is a FAITHFUL port of the JavaScript calculation functions in
``calculator.html`` (the user's public repo Munachimso30/statute-site).

Authoritative source functions and their locations in calculator.html:
  - calculateResidentialLBTT      (~line 733)  LBTT(S)A 2013 s.24
  - calculateFirstTimeBuyerLBTT   (~line 744)  LBTT(S)A 2013 Sch.4A
  - calculateNonResidentialLBTT   (~line 755)  LBTT(S)A 2013 s.25
  - calculateMDR                  (~line 762)  LBTT(S)A 2013 Sch.5
  - calculateLeaseNPV             (~line 771)  LBTT(S)A 2013 Sch.19 Para 7
  - calculateLeaseTax             (~line 779)  LBTT(S)A 2013 Sch.19 Para 3
  - getBuyerADSCitation           (~line 872)  ADS rules, LBTT(S)A 2013 Sch.2A
  - calculate()                   (~line 980)  orchestration / branch logic

Do NOT change rates or bands here without checking the JS source and the
Revenue Scotland guidance first. ADS is 8%.

One deliberate difference from the JavaScript: rounding. JavaScript's
``Math.round`` rounds halves UP (2.5 -> 3, 8337.5 -> 8338), while Python's
built-in ``round()`` uses banker's rounding (round-half-to-even). Every place
the JS calls ``Math.round`` this module calls :func:`js_round` instead, so
the numbers match the live calculator exactly.
"""

from __future__ import annotations

import math
import random
import string

# ── Constants (from the JS source) ──────────────────────────────────────────

ADS_RATE = 0.08  # Additional Dwelling Supplement — 8% of full price.

# Residential bands — LBTT(S)A 2013 s.24 (JS: calculateResidentialLBTT)
#   £0–£145,000: 0% · £145,001–£250,000: 2% · £250,001–£325,000: 5%
#   £325,001–£750,000: 10% · above £750,000: 12%
# First-time buyer relief — LBTT(S)A 2013 Sch.4A (JS: calculateFirstTimeBuyerLBTT)
#   nil-rate band raised to £175,000; bands above are the same as residential.
# Non-residential bands — LBTT(S)A 2013 s.25 (JS: calculateNonResidentialLBTT)
#   £0–£150,000: 0% · £150,001–£250,000: 1% · above £250,000: 5%
# Lease NPV rates from 7 Feb 2020 — LBTT(S)A 2013 Sch.19 Para 3
#   NPV to £150,000: 0% · £150,001–£2,000,000: 1% · above £2,000,000: 2%
LEASE_TEMPORAL_DISCOUNT_RATE = 0.035  # 3.5% — set in legislation, Sch.19 Para 7.

# Buyer-type classification arrays, verified from Revenue Scotland (JS ~line 788).
ALWAYS_ADS = frozenset(
    ["company", "llp", "partnership_property", "sole_trader_property",
     "non_bare_trust", "pension"]
)
RELIEF_TYPES = frozenset(
    ["charity", "rsl", "local_authority", "group_relief", "reconstruction",
     "llp_incorporation", "crofting", "building_society", "oeic",
     "planning_obligation"]
)
NEEDS_OWNS_OTHER = frozenset(
    ["individual", "firsttime", "joint", "couple", "cohabitants",
     "partnership_general", "bare_trust", "alt_finance"]
)

VALID_BUYER_TYPES = sorted(
    ALWAYS_ADS | RELIEF_TYPES | NEEDS_OWNS_OTHER
)
VALID_PROPERTY_TYPES = [
    "residential", "mixeduse", "commercial", "lease",
    "greenfreeport", "sharedownership", "subsale",
]


def js_round(value: float) -> int:
    """JavaScript ``Math.round`` semantics: halves round UP.

    All amounts here are non-negative, so ``floor(x + 0.5)`` is exact.
    Python's built-in ``round()`` would round 8338.5 to 8338 (banker's
    rounding); the live calculator gives 8339. Using this everywhere the
    JS uses ``Math.round`` keeps the two in lockstep.
    """
    return math.floor(value + 0.5)


def format_currency(amount: int | float) -> str:
    """Mirror the JS ``formatCurrency``: £ with en-GB thousands separators."""
    return f"£{int(amount):,}"


# ── Core LBTT functions (direct ports) ──────────────────────────────────────

def calculate_residential_lbtt(price: float) -> int:
    """Standard residential rates — LBTT(S)A 2013 s.24."""
    tax = 0.0
    if price <= 145_000:
        return 0
    if price > 145_000:
        tax += (min(price, 250_000) - 145_000) * 0.02
    if price > 250_000:
        tax += (min(price, 325_000) - 250_000) * 0.05
    if price > 325_000:
        tax += (min(price, 750_000) - 325_000) * 0.10
    if price > 750_000:
        tax += (price - 750_000) * 0.12
    return js_round(tax)


def calculate_first_time_buyer_lbtt(price: float) -> int:
    """FTB relief — nil rate band raised to £175,000 — LBTT(S)A 2013 Sch.4A."""
    tax = 0.0
    if price <= 175_000:
        return 0
    if price > 175_000:
        tax += (min(price, 250_000) - 175_000) * 0.02
    if price > 250_000:
        tax += (min(price, 325_000) - 250_000) * 0.05
    if price > 325_000:
        tax += (min(price, 750_000) - 325_000) * 0.10
    if price > 750_000:
        tax += (price - 750_000) * 0.12
    return js_round(tax)


def calculate_non_residential_lbtt(price: float) -> int:
    """Non-residential rates — LBTT(S)A 2013 s.25."""
    tax = 0.0
    if price <= 150_000:
        return 0
    if price > 150_000:
        tax += (min(price, 250_000) - 150_000) * 0.01
    if price > 250_000:
        tax += (price - 250_000) * 0.05
    return js_round(tax)


def calculate_mdr(total_price: float, units: int) -> int:
    """Multiple Dwelling Relief — LBTT(S)A 2013 Schedule 5.

    Tax on the average price per dwelling, multiplied by the number of
    dwellings, subject to a floor of 25% of the standard residential tax.
    """
    avg_price = total_price / units
    tax_on_avg = calculate_residential_lbtt(avg_price)
    mdr_tax = js_round(tax_on_avg * units)
    standard_tax = calculate_residential_lbtt(total_price)
    minimum_tax = js_round(standard_tax * 0.25)
    return max(mdr_tax, minimum_tax)


def calculate_lease_npv(annual_rent: float, term_years: int) -> int:
    """NPV of rent — LBTT(S)A 2013 Schedule 19, Paragraph 7.

    annual_rent × ((1 − (1 / (1 + T)^n)) / T), with T = 3.5%.
    """
    if term_years <= 0 or annual_rent <= 0:
        return 0
    t = LEASE_TEMPORAL_DISCOUNT_RATE
    return js_round(annual_rent * ((1 - (1 / (1 + t)) ** term_years) / t))


def calculate_lease_tax(npv: float) -> int:
    """Lease NPV rates from 7 February 2020 — LBTT(S)A 2013 Sch.19 Para 3."""
    tax = 0.0
    if npv <= 150_000:
        return 0
    if npv > 150_000:
        tax += (min(npv, 2_000_000) - 150_000) * 0.01
    if npv > 2_000_000:
        tax += (npv - 2_000_000) * 0.02
    return js_round(tax)


def ads_amount(price: float) -> int:
    """ADS at 8% of the full purchase price, rounded as the JS does."""
    return js_round(price * ADS_RATE)


# ── ADS citation builder (plain-text port of JS getBuyerADSCitation) ─────────

def ads_citation(buyer_type: str, owns_other: str | None, price: float) -> str:
    """Plain-text version of the JS ``getBuyerADSCitation``.

    The JS returns HTML; the API returns the same words as plain text.
    ``owns_other`` is 'yes' / 'no' / None.
    """
    applies = (
        f"The Additional Dwelling Supplement (ADS) applies at 8% of the full "
        f"purchase price ({format_currency(ads_amount(price))}). "
    )
    not_applies = "The Additional Dwelling Supplement (ADS) does not apply. "

    if buyer_type in ("company", "llp"):
        return applies + (
            "As a non-individual buyer, ADS applies to every residential purchase "
            "regardless of other property ownership — LBTT(S)A 2013 Sch.2A, LBTT10017."
        )
    if buyer_type == "non_bare_trust":
        return applies + (
            "Trustee of non-bare trust where beneficiaries have no relevant interest. "
            "ADS applies irrespective of other property ownership — LBTT(S)A 2013 Sch.2A, LBTT10063."
        )
    if buyer_type == "bare_trust":
        return (applies if owns_other == "yes" else not_applies) + (
            "For a bare trust, the beneficiary is treated as the buyer for ADS purposes. "
            "ADS assessed on beneficiary's property ownership — LBTT(S)A 2013 Sch.2A, LBTT10063."
        )
    if buyer_type == "pension":
        return applies + (
            "Pension fund treated as non-individual for LBTT purposes. ADS applies to every "
            "residential purchase — LBTT(S)A 2013 Sch.2A, LBTT10017. Note: purchasing "
            "residential property may affect the pension scheme's HMRC tax relief status — "
            "verify with the scheme administrator."
        )
    if buyer_type == "charity":
        return (
            "LBTT relief applied under LBTT(S)A 2013 Schedule 13 (Charities Relief). Both "
            "qualifying conditions must be met: (1) the charity holds or intends to hold the "
            "property for qualifying charitable purposes; (2) the transaction is not entered "
            "into for LBTT avoidance. ADS reduced proportionately to £0 where full LBTT relief "
            "applies — LBTT(S)A 2013 Sch.13."
        )
    if buyer_type == "rsl":
        return (
            "LBTT relief applied under LBTT(S)A 2013 Schedule 6 (Relief for Registered Social "
            "Landlords). The RSL must be registered with the Scottish Housing Regulator (SHR) "
            "and meet one or more qualifying conditions. ADS follows LBTT relief proportionately. "
            "Verify all qualifying conditions before filing — LBTT(S)A 2013 Sch.6."
        )
    if buyer_type == "local_authority":
        return (
            "Full LBTT and ADS relief applied under LBTT(S)A 2013 Schedule 6A (Local Authority "
            "Relief) effective 1 April 2024. Transaction must be under Section 2 of the Housing "
            "(Scotland) Act 1987 or 1988 — LBTT(S)A 2013 Sch.6A."
        )
    if buyer_type == "group_relief":
        return (
            "LBTT group relief applied under LBTT(S)A 2013 Schedule 10 (LBTT3025). Transaction "
            "between companies in the same qualifying group. LBTT = £0, ADS = £0. Relief subject "
            "to clawback if companies cease to be in the same group within 3 years of the "
            "effective date. Verify group structure conditions before filing."
        )
    if buyer_type == "reconstruction":
        return (
            "LBTT reconstruction or acquisition relief applied under LBTT(S)A 2013 Schedule 11 "
            "(LBTT3027–3033). Property acquired in the course of a bona fide commercial "
            "reconstruction or acquisition. LBTT = £0. Subject to clawback conditions. Verify "
            "all conditions before filing."
        )
    if buyer_type == "llp_incorporation":
        return (
            "LBTT LLP incorporation relief applied under LBTT(S)A 2013 Schedule 16 (LBTT3034). "
            "Transfer made in connection with the incorporation of an LLP. Members of the LLP "
            "must be the same persons who had a right to the property before incorporation. "
            "LBTT = £0 — LBTT(S)A 2013 Sch.16."
        )
    if buyer_type == "crofting":
        return (
            "Crofting Community Right to Buy relief applied under LBTT(S)A 2013 Schedule 14 "
            "(LBTT3024). Buyer is a Crofting Community Body exercising the right to buy under "
            "the Land Reform (Scotland) Act 2003. LBTT = £0, ADS = £0 — LBTT(S)A 2013 Sch.14."
        )
    if buyer_type == "building_society":
        return (
            "Building Society relief applied under LBTT(S)A 2013 Schedule 7A (LBTT3037). "
            "LBTT = £0 for qualifying transactions. Verify all statutory conditions for building "
            "society relief are met before filing — LBTT(S)A 2013 Sch.7A."
        )
    if buyer_type == "oeic":
        return (
            "Open-Ended Investment Company (OEIC) relief applied under the Land and Buildings "
            "Transaction Tax (Open-ended Investment Companies) (Scotland) Regulations 2015 "
            "(LBTT3047). LBTT = £0 for qualifying conversion of an authorised unit trust to, or "
            "amalgamation with, an OEIC — LBTT(S)A 2013 s.46."
        )
    if buyer_type == "planning_obligation":
        return (
            "Planning obligations relief applied under LBTT(S)A 2013 Schedule 15 (LBTT3039). "
            "Public body acquiring chargeable interest from developer to comply with a planning "
            "obligation under section 75 of the Town and Country Planning (Scotland) Act 1997. "
            "LBTT = £0. All three qualifying conditions must be verified before filing."
        )
    if buyer_type == "alt_finance":
        return (applies if owns_other == "yes" else not_applies) + (
            "Alternative property finance relief under LBTT(S)A 2013 Schedule 9 (LBTT3020). "
            "Land sold to financial institution and re-sold to buyer. LBTT charged once — on "
            "the re-sale to buyer. The financial institution's purchase is exempt. ADS rules "
            "follow standard individual buyer rules — LBTT(S)A 2013 Sch.9."
        )
    if buyer_type == "joint":
        return (applies if owns_other == "yes" else not_applies) + (
            "For joint purchasers, ADS applies if any buyer owns more than one dwelling at the "
            "effective date and is not replacing their only or main residence — LBTT(S)A 2013 "
            "Sch.2A, LBTT10061. Note: if any joint buyer is a non-individual (e.g. a company), "
            "ADS applies automatically to the whole transaction — LBTT10017."
        )
    if buyer_type == "couple":
        return (applies if owns_other == "yes" else not_applies) + (
            "Married couples and civil partners are treated as one economic unit — property "
            "owned by either counts towards the dwelling total — LBTT(S)A 2013 Sch.2A, LBTT10062."
        )
    if buyer_type == "cohabitants":
        return (applies if owns_other == "yes" else not_applies) + (
            "Cohabitants (those living together as though married) are treated as one economic "
            "unit for ADS purposes — LBTT(S)A 2013 Sch.2A, LBTT10062."
        )
    if buyer_type == "partnership_property":
        return applies + (
            "Buyer is a partner in a property investment/dealing business. Excluded from main "
            "residence replacement rule — ADS applies always — LBTT(S)A 2013 Sch.2A, LBTT10017."
        )
    if buyer_type == "sole_trader_property":
        return applies + (
            "Buyer is a sole trader in property investment/dealing. Excluded from main residence "
            "replacement rule — ADS applies to every residential purchase — LBTT(S)A 2013 Sch.2A, "
            "LBTT10017."
        )
    if buyer_type == "partnership_general":
        return (applies if owns_other == "yes" else not_applies) + (
            "For a general partnership not engaged in property investment/dealing, legislation "
            "looks through to the individual partners. ADS assessed on individual partner "
            "property ownership — LBTT(S)A 2013 Sch.2A, LBTT7001."
        )
    if buyer_type == "firsttime":
        if owns_other == "yes":
            return applies + (
                "First-Time Buyer Relief is not available as the buyer has previously owned "
                "residential property anywhere in the world. Standard residential rates applied "
                "— LBTT(S)A 2013 Sch.4A."
            )
        return not_applies + (
            "First-Time Buyer Relief applied. Nil rate band extended to £175,000. The buyer has "
            "never previously owned residential property anywhere in the world. ADS does not "
            "apply — LBTT(S)A 2013 Sch.4A."
        )
    # default: individual
    return (applies if owns_other == "yes" else not_applies) + (
        "The buyer owns one or more residential properties anywhere in the world — "
        "LBTT(S)A 2013 Sch.2A, The Land and Buildings Transaction Tax (Additional Amount — "
        "Second Homes Main Residence Relief) (Scotland) Order 2017."
        if owns_other == "yes"
        else "The buyer does not own other residential properties anywhere in the world — "
        "LBTT(S)A 2013 Sch.2A."
    )


# ── Orchestration (port of JS calculate()) ───────────────────────────────────

class CalculationError(ValueError):
    """Raised when the request is missing a field the JS would flag with errorMsg."""


def generate_reference() -> str:
    """Mirror the JS certificate reference: STA-YYYYMMDD-XXXXXX (random A–Z0–9)."""
    from datetime import datetime

    now = datetime.now()
    rand = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
    return f"STA-{now.year}-{now.month:02d}{now.day:02d}-{rand}"


def calculate_transaction(
    *,
    property_type: str,
    buyer_type: str,
    price: float | None = None,
    units: int = 1,
    owns_other: str | None = None,
    annual_rent: float | None = None,
    lease_term_years: int | None = None,
    lease_premium: float | None = None,
    lease_review: bool = False,
    freeport_pct: float | None = None,
    original_price: float | None = None,
    subsale_price: float | None = None,
    subsale_nature: str | None = None,
) -> dict:
    """Run a full LBTT/ADS calculation, mirroring JS ``calculate()`` exactly.

    Returns a dict with: lbtt, ads, total, rate_band, citations (list of
    plain-text strings), section59_triggered, mdr_applied, saving, plus
    branch-specific detail keys (npv, rent_tax, premium_tax, buyer_a_lbtt,
    buyer_c_lbtt, buyer_c_ads, residential_equivalent, requires_review).
    ``lbtt``/``total`` are None only for the lease 3-year-review outcome,
    where the JS shows no figures and instructs a review return instead.
    """
    if property_type not in VALID_PROPERTY_TYPES:
        raise CalculationError(f"Unknown property_type: {property_type!r}")
    if buyer_type not in VALID_BUYER_TYPES:
        raise CalculationError(f"Unknown buyer_type: {buyer_type!r}")

    is_non_individual = buyer_type in ALWAYS_ADS
    is_relief = buyer_type in RELIEF_TYPES
    is_first_time = buyer_type == "firsttime"
    needs_owns_other = buyer_type in NEEDS_OWNS_OTHER

    # ── NON-RESIDENTIAL LEASE ──────────────────────────────────────────────
    if property_type == "lease":
        if not buyer_type or not annual_rent or not lease_term_years:
            raise CalculationError(
                "Lease calculations need buyer_type, annual_rent and lease_term_years."
            )
        if lease_review:
            return {
                "lbtt": None,
                "ads": 0,
                "total": None,
                "rate_band": "Non-Residential Lease — 3-Year Review",
                "citations": [
                    "3-Year Review: Submit via Revenue Scotland SETS portal at "
                    "portal.revenue.scot within 30 days of the third anniversary. "
                    "Recalculate NPV using actual rent paid — LBTT(S)A 2013 Sch.19, Para 7."
                ],
                "section59_triggered": False,
                "mdr_applied": False,
                "saving": 0,
                "residential_equivalent": 0,
                "requires_review": True,
            }
        npv = calculate_lease_npv(annual_rent, lease_term_years)
        rent_tax = calculate_lease_tax(npv)
        premium_tax = (
            calculate_non_residential_lbtt(lease_premium) if lease_premium else 0
        )
        total_lbtt = rent_tax + premium_tax
        citation = (
            "Land and Buildings Transaction Tax (Scotland) Act 2013 — Schedule 19 "
            "(Lease Transactions). "
            f"NPV calculation: {format_currency(annual_rent)} annual rent × "
            f"((1 − (1/1.035^{lease_term_years})) / 0.035) = {format_currency(npv)}. "
            "Temporal discount rate: 3.5% (set in legislation — LBTT(S)A 2013 Sch.19, Para 7). "
            "Lease LBTT rates (from 7 February 2020): 0% on NPV up to £150,000 | 1% on "
            "£150,001–£2,000,000 | 2% above £2,000,000. "
            + (
                f"Premium of {format_currency(lease_premium)} taxed at non-residential "
                "purchase rates — Sch.19, Para 3. If average annual rent ≥ £1,000, nil rate "
                "band does not apply to the premium. "
                if lease_premium
                else ""
            )
            + "ADS does not apply to lease transactions. "
            "Note: A 3-year review return must be submitted within 30 days of each 3rd "
            "anniversary of the effective date — LBTT(S)A 2013 Sch.19, Para 7. "
            "Revenue Scotland Reference: LBTT(S)A 2013 Sch.19"
        )
        return {
            "lbtt": total_lbtt,
            "ads": 0,
            "total": total_lbtt,
            "rate_band": "Non-Residential Lease",
            "citations": [citation],
            "section59_triggered": False,
            "mdr_applied": False,
            "saving": 0,
            "residential_equivalent": 0,
            "npv": npv,
            "rent_tax": rent_tax,
            "premium_tax": premium_tax,
            "requires_review": False,
        }

    # ── SUB-SALE / CONTRACT ASSIGNMENT (LBTT3013) ───────────────────────────
    if property_type == "subsale":
        if not buyer_type or not original_price or not subsale_price:
            raise CalculationError(
                "Sub-sale calculations need buyer_type, original_price and subsale_price."
            )
        is_residential_subsale = subsale_nature == "residential"
        calc_fn = (
            calculate_residential_lbtt
            if is_residential_subsale
            else calculate_non_residential_lbtt
        )
        a_differential = max(original_price - subsale_price, 0)
        a_lbtt = calc_fn(a_differential)
        c_lbtt = calc_fn(subsale_price)
        # ADS applies to C's residential purchase if buyer owns other properties.
        c_ads = 0
        if is_residential_subsale:
            if is_non_individual or owns_other == "yes":
                c_ads = ads_amount(subsale_price)
        # The JS shows a single combined figure as LBTT and £0 as ADS.
        total = a_lbtt + c_lbtt + c_ads
        rate_type = "Residential (s.24)" if is_residential_subsale else "Non-Residential (s.25)"
        ads_note = ""
        if c_ads > 0:
            ads_note = (
                f" ADS on C's purchase: {format_currency(c_ads)} (8% of "
                f"{format_currency(subsale_price)}) — buyer owns other residential "
                "properties. ADS is assessed on C's sub-sale price — LBTT(S)A 2013 Sch.2A."
            )
        elif is_residential_subsale:
            ads_note = (
                " ADS does not apply to C's purchase — buyer does not own other "
                "residential properties."
            )
        citation = (
            "Land and Buildings Transaction Tax (Scotland) Act 2013 — s.49 / LBTT3013 "
            f"(Sub-sale Relief). {rate_type} rates applied. "
            f"Buyer A (original contractor): LBTT on differential "
            f"({format_currency(original_price)} − {format_currency(subsale_price)} = "
            f"{format_currency(a_differential)}) = {format_currency(a_lbtt)}. "
            f"Buyer C (sub-purchaser): LBTT on sub-sale price "
            f"({format_currency(subsale_price)}) = {format_currency(c_lbtt)}.{ads_note} "
            "Each party must submit a separate LBTT return to Revenue Scotland. The sub-sale "
            "must complete simultaneously with the original transaction for relief to apply. "
            "Revenue Scotland Reference: LBTT(S)A 2013 s.49, LBTT3013"
        )
        return {
            "lbtt": total,
            "ads": 0,
            "total": total,
            "rate_band": "Sub-sale (LBTT3013)",
            "citations": [citation],
            "section59_triggered": False,
            "mdr_applied": False,
            "saving": 0,
            "residential_equivalent": 0,
            "buyer_a_lbtt": a_lbtt,
            "buyer_c_lbtt": c_lbtt,
            "buyer_c_ads": c_ads,
            "requires_review": False,
        }

    # ── GREEN FREEPORT ─────────────────────────────────────────────────────
    if property_type == "greenfreeport":
        if not buyer_type or not price:
            raise CalculationError(
                "Green Freeport calculations need buyer_type and price."
            )
        pct = freeport_pct or 0
        if pct >= 90:
            return {
                "lbtt": 0,
                "ads": 0,
                "total": 0,
                "rate_band": "Green Freeport — Full Relief",
                "citations": [
                    "LBTT(S)A 2013 Schedule 3A (LBTT3049) — Green Freeport Relief. "
                    f"{pct}% of the chargeable consideration is on qualifying designated "
                    "Green Freeport tax site land. Full relief applies (≥90% threshold met). "
                    "LBTT = £0. Note: Relief is subject to a control period. If qualifying use "
                    "ceases within the control period, a further LBTT return must be submitted "
                    "within 30 days — LBTT(S)A 2013 Sch.3A, LBTT3049."
                ],
                "section59_triggered": False,
                "mdr_applied": False,
                "saving": 0,
                "residential_equivalent": 0,
                "requires_review": False,
            }
        if pct >= 10:
            qualifying = js_round(price * pct / 100)
            non_qualifying = price - qualifying
            lbtt = calculate_non_residential_lbtt(non_qualifying)
            return {
                "lbtt": lbtt,
                "ads": 0,
                "total": lbtt,
                "rate_band": "Green Freeport — Partial Relief",
                "citations": [
                    "LBTT(S)A 2013 Schedule 3A (LBTT3049) — Green Freeport Partial Relief. "
                    f"{pct}% ({format_currency(qualifying)}) is qualifying Green Freeport land. "
                    "Partial relief applied — LBTT calculated only on non-qualifying portion "
                    f"({format_currency(non_qualifying)}) at commercial rates. "
                    "Revenue Scotland Reference: LBTT(S)A 2013 Sch.3A, LBTT3049"
                ],
                "section59_triggered": False,
                "mdr_applied": False,
                "saving": 0,
                "residential_equivalent": 0,
                "requires_review": False,
            }
        lbtt = calculate_non_residential_lbtt(price)
        return {
            "lbtt": lbtt,
            "ads": 0,
            "total": lbtt,
            "rate_band": "Commercial (No Freeport Relief)",
            "citations": [
                "LBTT(S)A 2013 s.25 — Non-residential rates applied. Green Freeport relief "
                f"requires at least 10% of consideration on qualifying land. {pct}% does not "
                "meet minimum threshold — LBTT(S)A 2013 Sch.3A, LBTT3049. "
                "Revenue Scotland Reference: LBTT(S)A 2013 s.25"
            ],
            "section59_triggered": False,
            "mdr_applied": False,
            "saving": 0,
            "residential_equivalent": 0,
            "requires_review": False,
        }

    # ── SHARED OWNERSHIP ───────────────────────────────────────────────────
    if property_type == "sharedownership":
        if not price or not buyer_type or (needs_owns_other and not owns_other):
            raise CalculationError(
                "Shared ownership calculations need price, buyer_type and owns_other "
                "(where the buyer type requires it)."
            )
        lbtt = 0 if is_relief else calculate_residential_lbtt(price)
        ads = (
            ads_amount(price)
            if (is_non_individual or owns_other == "yes")
            else 0
        )
        citation = (
            "Land and Buildings Transaction Tax (Scotland) Act 2013 — Section 24. "
            "Shared ownership initial purchase. LBTT calculated on actual consideration paid "
            f"for the initial share ({format_currency(price)}), not the market value of the "
            "whole property — LBTT(S)A 2013 s.24. "
            f"{ads_citation(buyer_type, owns_other, price)} "
            "Note: Each subsequent staircasing acquisition is a separate LBTT event. A further "
            "LBTT return must be submitted for each additional share purchased. "
            "Revenue Scotland Reference: LBTT(S)A 2013 s.24"
        )
        return {
            "lbtt": lbtt,
            "ads": ads,
            "total": lbtt + ads,
            "rate_band": "Shared Ownership",
            "citations": [citation],
            "section59_triggered": False,
            "mdr_applied": False,
            "saving": 0,
            "residential_equivalent": 0,
            "requires_review": False,
        }

    # ── STANDARD TRANSACTIONS ──────────────────────────────────────────────
    if not price or not buyer_type or (needs_owns_other and not owns_other):
        raise CalculationError(
            "Standard calculations need price, buyer_type and owns_other "
            "(where the buyer type requires it)."
        )
    if property_type == "residential" and not units:
        raise CalculationError("Residential calculations need a unit count.")

    is_mixed_or_commercial = property_type in ("mixeduse", "commercial")
    section59_triggered = property_type == "residential" and units >= 6
    mdr_applicable = property_type == "residential" and 2 <= units <= 5

    lbtt = 0
    ads = 0
    rate_band = ""
    citation_text = ""
    residential_equivalent = 0
    mdr_applied = False
    mdr_considered = False

    if is_mixed_or_commercial:
        lbtt = calculate_non_residential_lbtt(price)
        rate_band = "Mixed Use" if property_type == "mixeduse" else "Commercial"
        citation_text = (
            "Land and Buildings Transaction Tax (Scotland) Act 2013. "
            + (
                "Section 25 — Mixed use transactions. Non-residential LBTT rates apply to "
                "the whole transaction. ADS does not apply."
                if property_type == "mixeduse"
                else "Non-residential rates apply. ADS does not apply to commercial property "
                "transactions."
            )
            + " Revenue Scotland Reference: LBTT(S)A 2013 s.25"
        )

    elif section59_triggered:
        lbtt = calculate_non_residential_lbtt(price)
        rate_band = "Non-Residential (s.59)"
        citation_text = (
            "Land and Buildings Transaction Tax (Scotland) Act 2013. "
            "Section 59 — Transactions involving 6 or more dwellings. "
            f"This transaction involves {units} dwellings in a single transaction. Treated "
            "as non-residential by virtue of LBTT(S)A 2013 s.59. Non-residential rates apply "
            "and ADS does not apply. "
            "Revenue Scotland Reference: LBTT(S)A 2013 s.59"
        )
        residential_equivalent = calculate_residential_lbtt(price)
        # Mirror the JS exactly: ADS is added to the residential equivalent
        # when it would have applied to the residential treatment.
        if not is_relief and not is_non_individual:
            if owns_other == "yes":
                residential_equivalent += ads_amount(price)
        elif is_non_individual:
            residential_equivalent += ads_amount(price)

    elif is_relief:
        lbtt = 0
        ads = 0
        relief_bands = {
            "charity": "Charity Relief (Sch.13)",
            "rsl": "RSL Relief (Sch.6)",
            "local_authority": "Local Authority Relief (Sch.6A)",
            "group_relief": "Group Relief (Sch.10)",
            "reconstruction": "Reconstruction Relief (Sch.11)",
            "llp_incorporation": "LLP Incorporation Relief (Sch.16)",
            "crofting": "Crofting Community Relief (Sch.14)",
            "building_society": "Building Society Relief (Sch.7A)",
            "oeic": "OEIC Relief",
            "planning_obligation": "Planning Obligations Relief (Sch.15)",
        }
        rate_band = relief_bands.get(buyer_type, "Relief Applied")
        citation_text = (
            "Land and Buildings Transaction Tax (Scotland) Act 2013. "
            "Section 24 — Residential property rates and bands. "
            f"{ads_citation(buyer_type, owns_other, price)} "
            "Revenue Scotland Reference: LBTT(S)A 2013 s.24"
        )

    else:
        if mdr_applicable and not is_first_time:
            mdr_tax = calculate_mdr(price, units)
            standard_tax = calculate_residential_lbtt(price)
            if mdr_tax < standard_tax:
                lbtt = mdr_tax
                mdr_applied = True
            else:
                lbtt = standard_tax
                mdr_considered = True
        elif is_first_time:
            lbtt = (
                calculate_residential_lbtt(price)
                if owns_other == "yes"
                else calculate_first_time_buyer_lbtt(price)
            )
        else:
            lbtt = calculate_residential_lbtt(price)

        ads = (
            ads_amount(price)
            if (is_non_individual or owns_other == "yes")
            else 0
        )
        rate_band = "Residential (MDR)" if mdr_applied else "Residential"

        mdr_note = ""
        if mdr_applied:
            mdr_note = (
                f" Multiple Dwelling Relief Applied: {units} dwellings. MDR applied under "
                "LBTT(S)A 2013 Sch.5. Tax on average price per dwelling "
                f"({format_currency(js_round(price / units))}) × {units} dwellings, subject "
                "to 25% minimum floor. Rev. Scotland Ref: LBTT(S)A 2013 Sch.5"
            )
        elif mdr_considered:
            mdr_note = (
                f" MDR Evaluated — Not Applied: MDR assessed for this {units}-unit transaction "
                "under LBTT(S)A 2013 Sch.5. Standard residential rates produce a lower "
                "liability. MDR not claimed."
            )
        citation_text = (
            "Land and Buildings Transaction Tax (Scotland) Act 2013. "
            "Section 24 — Residential property rates and bands. "
            f"{ads_citation(buyer_type, owns_other, price)}{mdr_note} "
            "Revenue Scotland Reference: LBTT(S)A 2013 s.24"
        )

    saving = residential_equivalent - (lbtt + ads)
    return {
        "lbtt": lbtt,
        "ads": ads,
        "total": lbtt + ads,
        "rate_band": rate_band,
        "citations": [citation_text],
        "section59_triggered": section59_triggered,
        "mdr_applied": mdr_applied,
        "saving": saving,
        "residential_equivalent": residential_equivalent,
        "requires_review": False,
    }
