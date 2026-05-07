"""Tests for the rep scoring engine.

Verifies the exact scoring formula ported from chemrep-finder.
"""

import pytest

from app.modules.market.services.rep_scoring import (
    score_contact,
    score_title,
    score_source,
    score_geography,
    score_retirement,
    score_rep,
    estimate_age,
    determine_retirement_tier,
    QUALIFIED_THRESHOLD,
    MAX_SCORE,
)


class TestScoreContact:
    def test_both_email_and_linkedin(self):
        pts, label = score_contact("john@acme.com", "https://linkedin.com/in/john")
        assert pts == 15
        assert "both" in label

    def test_email_only(self):
        pts, _ = score_contact("john@acme.com", None)
        assert pts == 10

    def test_email_only_no_linkedin_slug(self):
        pts, _ = score_contact("john@acme.com", "https://linkedin.com/company/acme")
        assert pts == 10  # no /in/ in URL

    def test_linkedin_only(self):
        pts, _ = score_contact(None, "https://linkedin.com/in/john")
        assert pts == 5

    def test_none(self):
        pts, _ = score_contact(None, None)
        assert pts == 0

    def test_empty_email(self):
        pts, _ = score_contact("", "https://linkedin.com/in/john")
        assert pts == 5  # empty email doesn't count

    def test_invalid_email_no_at(self):
        pts, _ = score_contact("not-an-email", None)
        assert pts == 0


class TestScoreTitle:
    def test_former_retired(self):
        pts, _ = score_title("Former Sales Director")
        assert pts == 15

    def test_retired(self):
        pts, _ = score_title("Retired VP of Sales")
        assert pts == 15

    def test_consultant(self):
        pts, _ = score_title("Independent Consultant")
        assert pts == 15

    def test_advisor(self):
        pts, _ = score_title("Senior Advisor", "Chemical industry advisor")
        assert pts == 15

    def test_independent(self):
        pts, _ = score_title("Independent Sales Agent")
        assert pts == 15

    def test_sales_director(self):
        pts, _ = score_title("Sales Director - EMEA")
        assert pts == 12

    def test_vp_sales(self):
        pts, _ = score_title("VP Sales")
        assert pts == 12

    def test_commercial_director(self):
        pts, _ = score_title("Commercial Director")
        assert pts == 12

    def test_territory_manager(self):
        pts, _ = score_title("Territory Manager - Northeast")
        assert pts == 10

    def test_regional_manager(self):
        pts, _ = score_title("Regional Manager")
        assert pts == 10

    def test_purchasing_director(self):
        pts, _ = score_title("Purchasing Director")
        assert pts == 8

    def test_procurement_director(self):
        pts, _ = score_title("Procurement Director")
        assert pts == 8

    def test_account_manager(self):
        pts, _ = score_title("Key Account Manager")
        assert pts == 5

    def test_sales_manager(self):
        pts, _ = score_title("Sales Manager")
        assert pts == 5

    def test_buyer(self):
        pts, _ = score_title("Senior Buyer")
        assert pts == 5

    def test_other_title(self):
        pts, _ = score_title("Warehouse Supervisor")
        assert pts == 0

    def test_headline_counts(self):
        # Title is blank but headline has the keyword
        pts, _ = score_title("", "Former Regional Sales Director")
        assert pts == 15

    def test_former_beats_director(self):
        # "Former" appears first, so it should get 15 not 12
        pts, _ = score_title("Former Sales Director")
        assert pts == 15


class TestScoreSource:
    def test_distributor(self):
        pts, _ = score_source("distributor")
        assert pts == 10

    def test_manufacturer(self):
        pts, _ = score_source("manufacturer")
        assert pts == 5

    def test_other(self):
        pts, _ = score_source("trader")
        assert pts == 0

    def test_empty(self):
        pts, _ = score_source("")
        assert pts == 0

    def test_case_insensitive(self):
        pts, _ = score_source("Distributor")
        assert pts == 10


class TestScoreGeography:
    def test_us(self):
        pts, _ = score_geography("United States")
        assert pts == 5

    def test_usa_iso3(self):
        pts, _ = score_geography("USA")
        assert pts == 5

    def test_germany(self):
        pts, _ = score_geography("Germany")
        assert pts == 5

    def test_deu_iso3(self):
        pts, _ = score_geography("DEU")
        assert pts == 5

    def test_uk(self):
        pts, _ = score_geography("United Kingdom")
        assert pts == 5

    def test_gbr_iso3(self):
        pts, _ = score_geography("GBR")
        assert pts == 5

    def test_france(self):
        pts, _ = score_geography("France")
        assert pts == 5

    def test_netherlands(self):
        pts, _ = score_geography("Netherlands")
        assert pts == 5

    def test_japan_priority2(self):
        pts, _ = score_geography("Japan")
        assert pts == 3

    def test_india_priority2(self):
        pts, _ = score_geography("India")
        assert pts == 3

    def test_ind_iso3(self):
        pts, _ = score_geography("IND")
        assert pts == 3

    def test_brazil_priority2(self):
        pts, _ = score_geography("Brazil")
        assert pts == 3

    def test_other_country(self):
        pts, _ = score_geography("Nigeria")
        assert pts == 0

    def test_empty_country(self):
        pts, _ = score_geography("")
        assert pts == 0


class TestRetirement:
    def test_estimate_age_bachelors(self):
        # graduated in 1988, current year = test year, base age 22
        age = estimate_age(1988, "bachelors")
        # age = CURRENT_YEAR - 1988 + 22
        assert age > 50  # anyone who graduated in 1988 is well over 50

    def test_estimate_age_phd(self):
        age = estimate_age(2000, "phd")
        # age = CURRENT_YEAR - 2000 + 28
        assert age > 40

    def test_determine_tier_60_plus(self):
        assert determine_retirement_tier(62) == "tier_1"

    def test_determine_tier_60_exact(self):
        assert determine_retirement_tier(60) == "tier_1"

    def test_determine_tier_55_59(self):
        assert determine_retirement_tier(57) == "tier_2"

    def test_determine_tier_55_exact(self):
        assert determine_retirement_tier(55) == "tier_2"

    def test_determine_tier_50_54(self):
        assert determine_retirement_tier(52) == "tier_3"

    def test_determine_tier_50_exact(self):
        assert determine_retirement_tier(50) == "tier_3"

    def test_determine_tier_under_50(self):
        assert determine_retirement_tier(45) == "active"

    def test_determine_tier_none(self):
        assert determine_retirement_tier(None) == "active"

    def test_score_tier1(self):
        pts, _ = score_retirement("tier_1")
        assert pts == 30

    def test_score_tier2(self):
        pts, _ = score_retirement("tier_2")
        assert pts == 20

    def test_score_tier3(self):
        pts, _ = score_retirement("tier_3")
        assert pts == 10

    def test_score_active(self):
        pts, _ = score_retirement("active")
        assert pts == 0


class TestScoreRep:
    def test_max_score(self):
        """Perfect rep: email+LinkedIn, former/retired, distributor, priority1, tier1."""
        result = score_rep(
            email="john@acme.com",
            linkedin_url="https://linkedin.com/in/john",
            title="Former Sales Director",
            source_type="distributor",
            country="USA",
            retirement_tier="tier_1",
        )
        assert result["contact_score"] == 15
        assert result["title_score"] == 15
        assert result["source_score"] == 10
        assert result["geo_score"] == 5
        assert result["retirement_bonus"] == 30
        assert result["final_score"] == 75
        assert result["final_score"] == MAX_SCORE
        assert result["qualified"] is True

    def test_minimum_qualified(self):
        """Barely qualified: email+LinkedIn(15) + director(12) + distributor(10) + priority2(3) = 40."""
        result = score_rep(
            email="jane@dist.co",
            linkedin_url="https://linkedin.com/in/jane",
            title="Sales Director",
            source_type="distributor",
            country="Japan",
        )
        assert result["final_score"] == 40
        assert result["qualified"] is True

    def test_just_below_threshold(self):
        """One point below: email+LinkedIn(15) + director(12) + manufacturer(5) + priority2(3) = 35."""
        result = score_rep(
            email="bob@mfg.com",
            linkedin_url="https://linkedin.com/in/bob",
            title="Sales Director",
            source_type="manufacturer",
            country="Japan",
        )
        assert result["final_score"] == 35
        assert result["qualified"] is False

    def test_retirement_from_graduation_year(self):
        """Retirement tier computed from graduation_year when tier not provided."""
        result = score_rep(
            email="vet@dist.com",
            linkedin_url="https://linkedin.com/in/vet",
            title="Sales Manager",
            source_type="distributor",
            country="USA",
            graduation_year=1965,  # very old, definitely tier_1
        )
        assert result["retirement_tier"] == "tier_1"
        assert result["retirement_bonus"] == 30
        assert result["estimated_age"] is not None
        assert result["estimated_age"] >= 60

    def test_no_contact_zero_score(self):
        """No email, no LinkedIn."""
        result = score_rep(
            title="Sales Director",
            source_type="distributor",
            country="USA",
        )
        assert result["contact_score"] == 0
        assert result["qualified"] is False

    def test_score_breakdown_string(self):
        result = score_rep(
            email="a@b.com",
            title="Sales Manager",
            source_type="manufacturer",
            country="France",
        )
        assert "|" in result["score_breakdown"]
        parts = result["score_breakdown"].split("|")
        assert len(parts) == 5  # contact|title|source|geo|retirement

    def test_qualified_threshold_constant(self):
        assert QUALIFIED_THRESHOLD == 40
