"""Tests for title classifier -- exclusion list and BU-specific classification."""

import pytest

from app.modules.market.services.title_classifier import (
    is_excluded_title,
    classify_title,
    get_bu_title_filters,
    EXCLUDE_TITLE_TERMS,
    TITLE_TIER_SCORES,
    BU_TITLE_FILTERS,
)


class TestExcludedTitles:
    def test_intern(self):
        assert is_excluded_title("Marketing Intern") is True

    def test_trainee(self):
        assert is_excluded_title("Graduate Trainee") is True

    def test_engineer(self):
        assert is_excluded_title("Process Engineer") is True

    def test_scientist(self):
        assert is_excluded_title("Research Scientist") is True

    def test_hr(self):
        assert is_excluded_title("HR Manager") is True

    def test_it_with_space(self):
        assert is_excluded_title("IT Director") is True

    def test_software_developer(self):
        assert is_excluded_title("Software Developer") is True

    def test_legal(self):
        assert is_excluded_title("Legal Counsel") is True

    def test_lab(self):
        assert is_excluded_title("Lab Technician") is True

    def test_r_and_d(self):
        assert is_excluded_title("R&D Manager") is True

    def test_quality(self):
        assert is_excluded_title("Quality Manager") is True

    def test_regulatory(self):
        assert is_excluded_title("Regulatory Affairs") is True

    def test_sales_director_not_excluded(self):
        assert is_excluded_title("Sales Director") is False

    def test_vp_sales_not_excluded(self):
        assert is_excluded_title("VP Sales") is False

    def test_buyer_not_excluded(self):
        assert is_excluded_title("Senior Buyer") is False

    def test_territory_manager_not_excluded(self):
        assert is_excluded_title("Territory Manager") is False

    def test_headline_checked(self):
        assert is_excluded_title("Manager", "Quality and Compliance Lead") is True


class TestClassifyTitle:
    def test_former_is_tier_1(self):
        tier, pts = classify_title("Former Sales Director")
        assert tier == "former_retired"
        assert pts == 15

    def test_retired_is_tier_1(self):
        tier, pts = classify_title("Retired VP of Sales")
        assert tier == "former_retired"
        assert pts == 15

    def test_consultant_is_tier_1(self):
        tier, pts = classify_title("Independent Consultant - Chemicals")
        assert tier == "former_retired"
        assert pts == 15

    def test_ex_prefix(self):
        tier, pts = classify_title("Ex-Regional Manager")
        assert tier == "former_retired"
        assert pts == 15

    def test_sales_director_is_tier_2(self):
        tier, pts = classify_title("Sales Director EMEA")
        assert tier == "director_vp"
        assert pts == 12

    def test_svp_sales(self):
        tier, pts = classify_title("SVP Sales & Marketing")
        assert tier == "director_vp"
        assert pts == 12

    def test_territory_manager_is_tier_3(self):
        tier, pts = classify_title("Territory Manager - Southeast")
        assert tier == "territory_regional"
        assert pts == 10

    def test_purchasing_director_is_tier_4(self):
        tier, pts = classify_title("Purchasing Director")
        assert tier == "purchasing"
        assert pts == 8

    def test_account_manager_is_tier_5(self):
        tier, pts = classify_title("Key Account Manager")
        assert tier == "manager"
        assert pts == 5

    def test_unrecognized_title(self):
        tier, pts = classify_title("Warehouse Supervisor")
        assert tier == "other"
        assert pts == 0

    def test_headline_fallback(self):
        tier, pts = classify_title("", "Former distributor at BASF")
        assert tier == "former_retired"
        assert pts == 15


class TestBUTitleFilters:
    def test_pharma_filters_exist(self):
        filters = get_bu_title_filters("pharma")
        assert len(filters) > 0
        assert "Sales Director" in filters
        assert "API Sales Manager" in filters

    def test_hpc_filters_exist(self):
        filters = get_bu_title_filters("hpc")
        assert len(filters) > 0
        assert "Cosmetic Sales Manager" in filters

    def test_ff_filters_exist(self):
        filters = get_bu_title_filters("ff")
        assert len(filters) > 0
        assert "Fragrance Sales Manager" in filters

    def test_unknown_vertical_empty(self):
        filters = get_bu_title_filters("unknown")
        assert filters == []

    def test_all_verticals_have_common_titles(self):
        for vertical in ["pharma", "hpc", "ff"]:
            filters = get_bu_title_filters(vertical)
            assert "Sales Director" in filters
            assert "VP Sales" in filters
