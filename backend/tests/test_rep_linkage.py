"""Tests for rep-company linkage service.

Tests compute_match_score (pure function) and the linkage logic.
The async link_rep_to_companies function requires a database session
and is covered by integration tests.
"""

import pytest

from app.modules.market.services.rep_linkage import compute_match_score
from app.modules.market.services.geo import RADIUS_200MI_KM


class TestComputeMatchScore:
    def test_perfect_match(self):
        """Close distance, matching vertical, director, large company."""
        score = compute_match_score(
            distance_km=0.0,
            rep_verticals=["pharma"],
            company_verticals=["pharma", "hpc"],
            seniority_level="director",
            employee_count_range="10001+",
        )
        # 40 (distance) + 25 (vertical) + 20 (seniority) + 15 (size) = 100
        assert score == 100.0

    def test_max_distance_zero_proximity(self):
        """At the edge of 200mi radius, distance component should be ~0."""
        score = compute_match_score(
            distance_km=RADIUS_200MI_KM,
            rep_verticals=["pharma"],
            company_verticals=["pharma"],
            seniority_level="director",
            employee_count_range="10001+",
        )
        # Distance pts = 0, vertical = 25, seniority = 20, size = 15
        assert abs(score - 60.0) < 0.1

    def test_half_distance(self):
        """Half of max radius: distance component should be ~20."""
        score = compute_match_score(
            distance_km=RADIUS_200MI_KM / 2,
            rep_verticals=None,
            company_verticals=None,
            seniority_level=None,
            employee_count_range=None,
        )
        # ~20 (distance) + 0 (vertical) + 10 (default seniority) + 0 (size) = 30
        assert 29 < score < 31

    def test_no_vertical_overlap(self):
        """Rep is pharma, company is ff -- no vertical points."""
        score = compute_match_score(
            distance_km=0.0,
            rep_verticals=["pharma"],
            company_verticals=["ff"],
            seniority_level="director",
            employee_count_range="10001+",
        )
        # 40 + 0 + 20 + 15 = 75
        assert score == 75.0

    def test_manager_seniority(self):
        score = compute_match_score(
            distance_km=0.0,
            rep_verticals=None,
            company_verticals=None,
            seniority_level="manager",
            employee_count_range=None,
        )
        # 40 + 0 + 15 + 0 = 55
        assert score == 55.0

    def test_owner_seniority(self):
        score = compute_match_score(
            distance_km=0.0,
            rep_verticals=None,
            company_verticals=None,
            seniority_level="owner",
            employee_count_range=None,
        )
        # 40 + 0 + 20 + 0 = 60
        assert score == 60.0

    def test_small_company(self):
        score = compute_match_score(
            distance_km=0.0,
            rep_verticals=None,
            company_verticals=None,
            seniority_level=None,
            employee_count_range="11-50",
        )
        # 40 + 0 + 10 + 5 = 55
        assert score == 55.0

    def test_null_inputs(self):
        """All None inputs should still return a valid score."""
        score = compute_match_score(
            distance_km=100.0,
            rep_verticals=None,
            company_verticals=None,
            seniority_level=None,
            employee_count_range=None,
        )
        assert score > 0
        assert isinstance(score, float)

    def test_empty_verticals(self):
        score = compute_match_score(
            distance_km=0.0,
            rep_verticals=[],
            company_verticals=["pharma"],
            seniority_level=None,
            employee_count_range=None,
        )
        # Empty rep verticals = no overlap
        # 40 + 0 + 10 + 0 = 50
        assert score == 50.0
