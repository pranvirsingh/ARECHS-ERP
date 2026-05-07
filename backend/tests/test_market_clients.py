"""Tests for Market Map external API clients (Apollo + Apify).

All HTTP calls are mocked -- no real API calls are made.
"""

from decimal import Decimal
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.modules.market.clients.apollo import (
    search_companies,
    search_people,
    _parse_company,
    _parse_person,
    _employee_range,
)
from app.modules.market.clients.apify import (
    start_leads_finder_run,
    fetch_leads_finder_results,
    start_linkedin_scraper_run,
    estimate_leads_finder_cost,
    estimate_linkedin_scraper_cost,
    _is_junk_email,
    _extract_graduation_year,
    _build_full_name,
)


# ---------------------------------------------------------------------------
# Apollo: unit helpers
# ---------------------------------------------------------------------------
class TestApolloHelpers:
    def test_employee_range_small(self):
        assert _employee_range(5) == "1-10"
        assert _employee_range(10) == "1-10"

    def test_employee_range_medium(self):
        assert _employee_range(200) == "51-200"
        assert _employee_range(500) == "201-500"

    def test_employee_range_large(self):
        assert _employee_range(15000) == "10001+"

    def test_employee_range_none(self):
        assert _employee_range(None) is None

    def test_parse_company(self):
        raw = {
            "id": "org_123",
            "name": "BASF SE",
            "primary_domain": "basf.com",
            "website_url": "https://www.basf.com",
            "industry": "Chemicals",
            "estimated_num_employees": 110000,
            "annual_revenue_printed": "$78.6B",
            "short_description": "Largest chemical producer",
            "logo_url": "https://logo.com/basf.png",
            "linkedin_url": "https://linkedin.com/company/basf",
            "country": "Germany",
            "city": "Ludwigshafen",
            "tags": [{"tag": "chemicals"}, {"tag": "europe"}],
        }
        result = _parse_company(raw)
        assert result.apollo_org_id == "org_123"
        assert result.name == "BASF SE"
        assert result.primary_domain == "basf.com"
        assert result.employee_count == 110000
        assert result.employee_count_range == "10001+"
        assert result.tags == ["chemicals", "europe"]
        assert result.country == "Germany"

    def test_parse_person(self):
        raw = {
            "id": "person_456",
            "first_name": "John",
            "last_name": "Smith",
            "name": "John Smith",
            "title": "VP Sales",
            "headline": "VP Sales at ChemCorp",
            "seniority": "vp",
            "city": "Houston",
            "state": "Texas",
            "country": "United States",
            "organization": {
                "name": "ChemCorp Inc",
                "primary_domain": "chemcorp.com",
                "industry": "Chemicals",
                "estimated_num_employees": 500,
            },
        }
        result = _parse_person(raw)
        assert result.apollo_person_id == "person_456"
        assert result.name == "John Smith"
        assert result.title == "VP Sales"
        assert result.company_name == "ChemCorp Inc"
        assert result.company_domain == "chemcorp.com"
        assert result.company_employee_count == 500


# ---------------------------------------------------------------------------
# Apollo: search integration (mocked)
# ---------------------------------------------------------------------------
class TestApolloSearchMocked:
    @pytest.mark.asyncio
    async def test_search_companies_single_page(self):
        mock_response = httpx.Response(
            200,
            json={
                "organizations": [
                    {"id": "org_1", "name": "Company A", "primary_domain": "a.com"},
                    {"id": "org_2", "name": "Company B", "primary_domain": "b.com"},
                ],
                "pagination": {"total_pages": 1},
            },
        )

        with patch("app.modules.market.clients.apollo._get_key", return_value="fake_key"), \
             patch("app.modules.market.clients.apollo._rate_limiter") as mock_limiter, \
             patch("httpx.AsyncClient.post", return_value=mock_response):
            mock_limiter.wait = AsyncMock()
            results, pages = await search_companies(keyword="test", max_results=10, key_name="org")

        assert len(results) == 2
        assert results[0].name == "Company A"
        assert pages == 1

    @pytest.mark.asyncio
    async def test_search_people_returns_no_contact_details(self):
        mock_response = httpx.Response(
            200,
            json={
                "people": [
                    {
                        "id": "p_1",
                        "first_name": "Jane",
                        "last_name": "Doe",
                        "name": "Jane Doe",
                        "title": "Sales Director",
                        "seniority": "director",
                        "country": "United States",
                        "organization": {"name": "Acme", "primary_domain": "acme.com"},
                    }
                ],
                "pagination": {"total_pages": 1},
            },
        )

        with patch("app.modules.market.clients.apollo._get_key", return_value="fake_key"), \
             patch("app.modules.market.clients.apollo._rate_limiter") as mock_limiter, \
             patch("httpx.AsyncClient.post", return_value=mock_response):
            mock_limiter.wait = AsyncMock()
            results, pages = await search_people(titles=["Sales Director"], max_results=10)

        assert len(results) == 1
        assert results[0].name == "Jane Doe"
        assert results[0].title == "Sales Director"
        assert results[0].company_name == "Acme"
        # People search does NOT return contact details
        assert results[0].raw_payload.get("email") is None


# ---------------------------------------------------------------------------
# Apify: unit helpers
# ---------------------------------------------------------------------------
class TestApifyHelpers:
    def test_junk_email_detection(self):
        assert _is_junk_email(None) is True
        assert _is_junk_email("") is True
        assert _is_junk_email("email_not_unlocked@domain.com") is True
        assert _is_junk_email("noemail@example.com") is True
        assert _is_junk_email("john@basf.com") is False
        assert _is_junk_email("jane.doe@company.com") is False

    def test_cost_estimates(self):
        cost_100 = estimate_leads_finder_cost(100)
        assert cost_100 == Decimal("0.02") + Decimal("100") * Decimal("0.0015")
        assert cost_100 == Decimal("0.17")

        cost_1000 = estimate_leads_finder_cost(1000)
        assert cost_1000 == Decimal("0.02") + Decimal("1.5")
        assert cost_1000 == Decimal("1.52")

        li_cost = estimate_linkedin_scraper_cost(50)
        assert li_cost == Decimal("0.02") + Decimal("50") * Decimal("0.004")
        assert li_cost == Decimal("0.22")

    def test_build_full_name(self):
        assert _build_full_name("John", "Smith") == "John Smith"
        assert _build_full_name("John", None) == "John"
        assert _build_full_name(None, None) == ""

    def test_extract_graduation_year_dict(self):
        education = [
            {"school": "MIT", "endDate": {"year": 2005}},
            {"school": "HS", "endDate": {"year": 2001}},
        ]
        assert _extract_graduation_year(education) == 2005

    def test_extract_graduation_year_string(self):
        education = [
            {"school": "Stanford", "endDate": "2010"},
        ]
        assert _extract_graduation_year(education) == 2010

    def test_extract_graduation_year_date_range(self):
        education = [
            {"school": "Oxford", "dateRange": "2001 - 2005"},
        ]
        assert _extract_graduation_year(education) == 2005

    def test_extract_graduation_year_empty(self):
        assert _extract_graduation_year([]) is None
        assert _extract_graduation_year([{"school": "Unknown"}]) is None


# ---------------------------------------------------------------------------
# Apify: run lifecycle (mocked)
# ---------------------------------------------------------------------------
class TestApifyRunMocked:
    @pytest.mark.asyncio
    async def test_start_leads_finder_run(self):
        mock_response = httpx.Response(
            201,
            json={
                "data": {
                    "id": "run_abc123",
                    "defaultDatasetId": "ds_xyz",
                    "status": "RUNNING",
                    "usageTotalUsd": 0,
                }
            },
        )

        with patch("app.modules.market.clients.apify._get_apify_key", return_value="fake_key"), \
             patch("httpx.AsyncClient.post", return_value=mock_response):
            status = await start_leads_finder_run(
                company_domains=["basf.com"],
                contact_job_titles=["VP Sales"],
                fetch_count=50,
            )

        assert status.run_id == "run_abc123"
        assert status.dataset_id == "ds_xyz"
        assert status.status == "RUNNING"

    @pytest.mark.asyncio
    async def test_fetch_leads_filters_junk_emails(self):
        mock_response = httpx.Response(
            200,
            json=[
                {
                    "first_name": "John",
                    "last_name": "Doe",
                    "full_name": "John Doe",
                    "email": "john@company.com",
                    "linkedin": "https://linkedin.com/in/johndoe",
                    "company_name": "Test Corp",
                },
                {
                    "first_name": "Junk",
                    "last_name": "Lead",
                    "full_name": "Junk Lead",
                    "email": "email_not_unlocked@domain.com",
                    "linkedin": None,
                    "company_name": "Bad Corp",
                },
            ],
        )

        with patch("app.modules.market.clients.apify._get_apify_key", return_value="fake_key"), \
             patch("httpx.AsyncClient.get", return_value=mock_response):
            results = await fetch_leads_finder_results("ds_xyz")

        assert len(results) == 2
        assert results[0].email == "john@company.com"  # good email kept
        assert results[1].email is None  # junk email filtered to None

    @pytest.mark.asyncio
    async def test_start_linkedin_scraper_run(self):
        mock_response = httpx.Response(
            201,
            json={
                "data": {
                    "id": "run_li_456",
                    "defaultDatasetId": "ds_li_xyz",
                    "status": "RUNNING",
                    "usageTotalUsd": 0,
                }
            },
        )

        with patch("app.modules.market.clients.apify._get_apify_key", return_value="fake_key"), \
             patch("httpx.AsyncClient.post", return_value=mock_response):
            status = await start_linkedin_scraper_run(
                ["https://linkedin.com/in/johndoe"]
            )

        assert status.run_id == "run_li_456"
        assert status.dataset_id == "ds_li_xyz"
