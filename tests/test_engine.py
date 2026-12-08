"""Engine tests — expected values computed by RUNNING the JavaScript source.

Ground truth was produced by executing the functions from
``calculator.html`` in Node (see /tmp/js_truth.js, run 8 Dec 2026) and
comparing the Python port's output against them. Every expected value below
is a JS-computed value, not a hand calculation — the comment on each test
says where it came from.

Key cases required by the brief:
  - £1,200,000 / 6 dwellings (Section 59) -> LBTT £48,500
  - £600,000 / 6 dwellings (Section 59)   -> LBTT £18,500
  - two standard residential cases
  - one ADS case
Plus FTB, MDR, lease, non-residential and boundary cases.
"""

from __future__ import annotations

import pytest

from app.engine import (
    ads_amount,
    calculate_first_time_buyer_lbtt,
    calculate_lease_npv,
    calculate_lease_tax,
    calculate_mdr,
    calculate_non_residential_lbtt,
    calculate_residential_lbtt,
    calculate_transaction,
    js_round,
)


# ── Rounding fidelity ──────────────────────────────────────────────────────

def test_js_round_matches_javascript_math_round():
    # Python's round() is banker's rounding: round(8338.5) == 8338.
    # JavaScript's Math.round rounds halves UP: Math.round(8338.5) == 8339.
    assert js_round(8338.5) == 8339
    assert js_round(8337.5) == 8338
    assert js_round(2.5) == 3
    assert js_round(2.4) == 2
    assert js_round(0.5) == 1
    assert js_round(0) == 0


# ── Section 59 (the brief's required cases) ────────────────────────────────

def test_section59_1_2m_six_dwellings():
    # JS: calculateNonResidentialLBTT(1200000) -> 48500
    # Bands: 0% to £150k, 1% £150k–£250k (= £1,000), 5% above £250k
    # (£950,000 × 5% = £47,500). £1,000 + £47,500 = £48,500.
    result = calculate_transaction(
        property_type="residential", buyer_type="individual",
        price=1_200_000, units=6, owns_other="no",
    )
    assert result["lbtt"] == 48_500
    assert result["ads"] == 0
    assert result["total"] == 48_500
    assert result["rate_band"] == "Non-Residential (s.59)"
    assert result["section59_triggered"] is True
    # Residential equivalent (LBTT only, no ADS — buyer owns nothing else):
    # JS calculateResidentialLBTT(1200000) = 102,350; saving = 102,350 − 48,500.
    assert result["residential_equivalent"] == 102_350
    assert result["saving"] == 53_850


def test_section59_600k_six_dwellings():
    # JS: calculateNonResidentialLBTT(600000) -> 18500
    # £1,000 (1% band) + £350,000 × 5% (£17,500) = £18,500.
    result = calculate_transaction(
        property_type="residential", buyer_type="individual",
        price=600_000, units=6, owns_other="no",
    )
    assert result["lbtt"] == 18_500
    assert result["ads"] == 0
    assert result["total"] == 18_500
    assert result["rate_band"] == "Non-Residential (s.59)"
    # JS residential equivalent: calculateResidentialLBTT(600000) = 33,350.
    assert result["residential_equivalent"] == 33_350
    assert result["saving"] == 14_850


def test_section59_with_ads_owner_pays_more_in_residential_terms():
    # Same £600k/6 block, but the buyer owns another property: the JS adds
    # ADS to the residential equivalent, so the saving grows.
    # JS: 33,350 + 8% of £600,000 (48,000) = 81,350; saving = 81,350 − 18,500.
    result = calculate_transaction(
        property_type="residential", buyer_type="individual",
        price=600_000, units=6, owns_other="yes",
    )
    assert result["lbtt"] == 18_500
    assert result["ads"] == 0  # s.59: ADS does not apply
    assert result["residential_equivalent"] == 81_350
    assert result["saving"] == 62_850


# ── Standard residential ───────────────────────────────────────────────────

def test_residential_300k_no_other_property():
    # JS: calculateResidentialLBTT(300000) -> 4600
    # (105,000 × 2%) + (50,000 × 5%) = 2,100 + 2,500.
    result = calculate_transaction(
        property_type="residential", buyer_type="individual",
        price=300_000, units=1, owns_other="no",
    )
    assert result["lbtt"] == 4_600
    assert result["ads"] == 0
    assert result["total"] == 4_600
    assert result["rate_band"] == "Residential"


def test_residential_500k_no_other_property():
    # JS: calculateResidentialLBTT(500000) -> 23350
    # 2,100 + 3,750 + (175,000 × 10%) = 2,100 + 3,750 + 17,500.
    result = calculate_transaction(
        property_type="residential", buyer_type="individual",
        price=500_000, units=1, owns_other="no",
    )
    assert result["lbtt"] == 23_350
    assert result["total"] == 23_350


def test_residential_nil_rate_boundary():
    # JS: calculateResidentialLBTT(145000) -> 0 (at the nil-rate threshold).
    assert calculate_residential_lbtt(145_000) == 0
    # JS: calculateResidentialLBTT(750000) -> 48350; (1000000) -> 78350.
    assert calculate_residential_lbtt(750_000) == 48_350
    assert calculate_residential_lbtt(1_000_000) == 78_350


# ── ADS ────────────────────────────────────────────────────────────────────

def test_ads_individual_owns_other_property():
    # JS: LBTT 4,600 + Math.round(300,000 × 0.08) = 4,600 + 24,000.
    result = calculate_transaction(
        property_type="residential", buyer_type="individual",
        price=300_000, units=1, owns_other="yes",
    )
    assert result["lbtt"] == 4_600
    assert result["ads"] == 24_000
    assert result["total"] == 28_600
    assert ads_amount(300_000) == 24_000
    assert ads_amount(600_000) == 48_000


def test_ads_company_always_applies():
    # JS: ALWAYS_ADS buyer types pay ADS on every residential purchase,
    # regardless of other ownership.
    result = calculate_transaction(
        property_type="residential", buyer_type="company",
        price=400_000, units=1,
    )
    # JS: calculateResidentialLBTT(400000) = 13,350; ADS = 8% × 400,000.
    assert result["lbtt"] == 13_350
    assert result["ads"] == 32_000
    assert result["total"] == 45_350


def test_ads_does_not_apply_to_commercial():
    result = calculate_transaction(
        property_type="commercial", buyer_type="company", price=400_000, units=1,
    )
    # JS: non-residential rates, ADS = 0. calculateNonResidentialLBTT(400000)
    # = 1,000 + 150,000 × 5% = 8,500.
    assert result["lbtt"] == 8_500
    assert result["ads"] == 0
    assert result["rate_band"] == "Commercial"


# ── First-time buyer relief ────────────────────────────────────────────────

def test_first_time_buyer_200k():
    # JS: calculateFirstTimeBuyerLBTT(200000) -> 500 (25,000 × 2%).
    result = calculate_transaction(
        property_type="residential", buyer_type="firsttime",
        price=200_000, units=1, owns_other="no",
    )
    assert result["lbtt"] == 500
    assert result["ads"] == 0
    assert result["rate_band"] == "Residential"


def test_first_time_buyer_boundaries():
    # JS: calculateFirstTimeBuyerLBTT(175000) -> 0; (300000) -> 4000.
    assert calculate_first_time_buyer_lbtt(175_000) == 0
    assert calculate_first_time_buyer_lbtt(300_000) == 4_000


def test_first_time_buyer_who_owns_property_loses_relief():
    # JS: firsttime + ownsOther 'yes' -> standard residential rates + ADS.
    result = calculate_transaction(
        property_type="residential", buyer_type="firsttime",
        price=200_000, units=1, owns_other="yes",
    )
    # JS: calculateResidentialLBTT(200000) = 1,100; ADS = 16,000.
    assert result["lbtt"] == 1_100
    assert result["ads"] == 16_000


# ── Multiple Dwelling Relief ───────────────────────────────────────────────

def test_mdr_600k_four_units():
    # JS: calculateMDR(600000, 4) -> 8338.
    # Avg £150,000 -> residential tax £100 × 4 = £400; standard £33,350;
    # 25% floor = £8,338 (JS Math.round(33,350 × 0.25)); max(400, 8,338).
    result = calculate_transaction(
        property_type="residential", buyer_type="individual",
        price=600_000, units=4, owns_other="no",
    )
    assert result["lbtt"] == 8_338
    assert result["mdr_applied"] is True
    assert result["rate_band"] == "Residential (MDR)"
    assert calculate_mdr(600_000, 4) == 8_338


def test_mdr_300k_two_units():
    # JS: calculateMDR(300000, 2) -> 1150.
    # Avg £150,000 -> £100 × 2 = £200; standard £4,600; floor £1,150.
    result = calculate_transaction(
        property_type="residential", buyer_type="individual",
        price=300_000, units=2, owns_other="no",
    )
    assert result["lbtt"] == 1_150
    assert result["mdr_applied"] is True


# ── Non-residential bands ──────────────────────────────────────────────────

def test_non_residential_boundaries():
    # JS: calculateNonResidentialLBTT(150000) -> 0; (250000) -> 1000.
    assert calculate_non_residential_lbtt(150_000) == 0
    assert calculate_non_residential_lbtt(250_000) == 1_000
    assert calculate_non_residential_lbtt(600_000) == 18_500
    assert calculate_non_residential_lbtt(1_200_000) == 48_500


# ── Leases ─────────────────────────────────────────────────────────────────

def test_lease_npv_and_tax():
    # JS: calculateLeaseNPV(50000, 10) -> 415830;
    # calculateLeaseTax(415830) -> 2658 (1% of £265,830).
    assert calculate_lease_npv(50_000, 10) == 415_830
    assert calculate_lease_tax(415_830) == 2_658
    result = calculate_transaction(
        property_type="lease", buyer_type="individual",
        annual_rent=50_000, lease_term_years=10,
    )
    assert result["lbtt"] == 2_658
    assert result["ads"] == 0
    assert result["rate_band"] == "Non-Residential Lease"
    assert result["npv"] == 415_830


def test_lease_below_npv_threshold():
    # JS: calculateLeaseNPV(20000, 5) -> 90301 -> tax 0 (under £150k).
    result = calculate_transaction(
        property_type="lease", buyer_type="individual",
        annual_rent=20_000, lease_term_years=5,
    )
    assert result["npv"] == 90_301
    assert result["lbtt"] == 0


def test_lease_with_premium():
    # Premium taxed at non-residential purchase rates on top of rent tax.
    result = calculate_transaction(
        property_type="lease", buyer_type="individual",
        annual_rent=50_000, lease_term_years=10, lease_premium=200_000,
    )
    # JS: rent tax 2,658 + calculateNonResidentialLBTT(200000) = 500.
    assert result["rent_tax"] == 2_658
    assert result["premium_tax"] == 500
    assert result["lbtt"] == 3_158


def test_lease_three_year_review_returns_no_figures():
    # JS: leaseReview 'yes' shows the review message, not figures.
    result = calculate_transaction(
        property_type="lease", buyer_type="individual",
        annual_rent=50_000, lease_term_years=10, lease_review=True,
    )
    assert result["requires_review"] is True
    assert result["lbtt"] is None
    assert result["total"] is None


# ── Relief buyer types ─────────────────────────────────────────────────────

def test_charity_relief_zero():
    result = calculate_transaction(
        property_type="residential", buyer_type="charity", price=500_000, units=1,
    )
    assert result["lbtt"] == 0
    assert result["ads"] == 0
    assert result["rate_band"] == "Charity Relief (Sch.13)"


# ── Green Freeport ─────────────────────────────────────────────────────────

def test_green_freeport_full_relief():
    result = calculate_transaction(
        property_type="greenfreeport", buyer_type="company",
        price=1_000_000, freeport_pct=95,
    )
    assert result["lbtt"] == 0
    assert result["rate_band"] == "Green Freeport — Full Relief"


def test_green_freeport_partial_relief():
    # 50% qualifying on £1,000,000 -> non-qualifying £500,000 at
    # non-residential rates: JS calculateNonResidentialLBTT(500000) = 13,500.
    result = calculate_transaction(
        property_type="greenfreeport", buyer_type="company",
        price=1_000_000, freeport_pct=50,
    )
    assert result["lbtt"] == 13_500
    assert result["rate_band"] == "Green Freeport — Partial Relief"


def test_green_freeport_below_threshold():
    # Under 10% qualifying -> no relief, full non-residential rates.
    # JS: calculateNonResidentialLBTT(1000000) = 1,000 + 750,000 × 5% = 38,500.
    result = calculate_transaction(
        property_type="greenfreeport", buyer_type="company",
        price=1_000_000, freeport_pct=5,
    )
    assert result["lbtt"] == 38_500
    assert result["rate_band"] == "Commercial (No Freeport Relief)"


# ── Sub-sale ───────────────────────────────────────────────────────────────

def test_subsale_residential():
    # JS: A pays on (original − subsale), C pays on subsale price.
    # A: calculateResidentialLBTT(500,000 − 450,000 = 50,000) = 0.
    # C: calculateResidentialLBTT(450,000) = 18,350. No ADS (owns nothing).
    result = calculate_transaction(
        property_type="subsale", buyer_type="individual",
        original_price=500_000, subsale_price=450_000,
        subsale_nature="residential", owns_other="no",
    )
    assert result["buyer_a_lbtt"] == 0
    assert result["buyer_c_lbtt"] == 18_350
    assert result["buyer_c_ads"] == 0
    assert result["lbtt"] == 18_350
    assert result["rate_band"] == "Sub-sale (LBTT3013)"


# ── Shared ownership ───────────────────────────────────────────────────────

def test_shared_ownership_initial_share():
    # LBTT on the share price only: JS calculateResidentialLBTT(100,000) = 0.
    result = calculate_transaction(
        property_type="sharedownership", buyer_type="individual",
        price=100_000, owns_other="no",
    )
    assert result["lbtt"] == 0
    assert result["rate_band"] == "Shared Ownership"


# ── Validation ─────────────────────────────────────────────────────────────

def test_invalid_buyer_type_rejected():
    with pytest.raises(ValueError, match="buyer_type"):
        calculate_transaction(
            property_type="residential", buyer_type="wizard",
            price=100_000, owns_other="no",
        )


def test_missing_price_rejected():
    with pytest.raises(ValueError):
        calculate_transaction(
            property_type="residential", buyer_type="individual", owns_other="no",
        )


def test_missing_owns_other_rejected_for_individual():
    # JS shows the error when a NEEDS_OWNS_OTHER buyer type has no answer.
    with pytest.raises(ValueError):
        calculate_transaction(
            property_type="residential", buyer_type="individual", price=200_000,
        )
