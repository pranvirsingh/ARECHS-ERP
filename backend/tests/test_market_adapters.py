"""Tests for Market Map Phase 1: source adapters, normalize service,
chemistry extraction service, and background tasks.

These are unit tests that mock external HTTP calls (FDA, EMA, Nominatim).
"""

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.models import (
    MarketCandidate,
    MarketChemistryEdge,
    MarketChemistryFamily,
    MarketChemistryMolecule,
    MarketCompany,
    MarketCoverageSnapshot,
    MarketEvidence,
    MarketFacility,
    MarketLicense,
    MarketSourceRun,
)
from app.modules.market.services.normalize import NormalizeService
from app.modules.market.services.chemistry import ChemistryExtractionService


# ---------------------------------------------------------------------------
# NormalizeService tests
# ---------------------------------------------------------------------------
class TestNormalizeService:
    def test_normalize_strips_ltd(self):
        assert NormalizeService.normalize_company_name("Pfizer Inc.") == "PFIZER"

    def test_normalize_strips_pvt_ltd(self):
        result = NormalizeService.normalize_company_name("Sun Pharmaceutical Industries Pvt. Ltd.")
        assert result == "SUN PHARMACEUTICAL INDUSTRIES"

    def test_normalize_strips_gmbh(self):
        result = NormalizeService.normalize_company_name("Boehringer Ingelheim GmbH")
        assert result == "BOEHRINGER INGELHEIM"

    def test_normalize_strips_plc(self):
        result = NormalizeService.normalize_company_name("GlaxoSmithKline PLC")
        assert result == "GLAXOSMITHKLINE"

    def test_normalize_strips_parenthesized(self):
        result = NormalizeService.normalize_company_name("Bayer (formerly Monsanto) Corp")
        assert "MONSANTO" not in result
        assert "BAYER" in result

    def test_normalize_collapses_whitespace(self):
        result = NormalizeService.normalize_company_name("  Sun   Pharma   Ltd  ")
        assert "  " not in result
        assert result == "SUN PHARMA"

    def test_normalize_empty(self):
        assert NormalizeService.normalize_company_name("") == ""
        assert NormalizeService.normalize_company_name(None) == ""

    def test_normalize_display_title_case(self):
        result = NormalizeService.normalize_company_name_display("PFIZER INC.")
        assert result == "Pfizer"

    def test_country_to_iso3_full_name(self):
        assert NormalizeService.country_to_iso3("United States") == "USA"
        assert NormalizeService.country_to_iso3("India") == "IND"
        assert NormalizeService.country_to_iso3("Germany") == "DEU"
        assert NormalizeService.country_to_iso3("China") == "CHN"
        assert NormalizeService.country_to_iso3("United Kingdom") == "GBR"

    def test_country_to_iso3_short_codes(self):
        assert NormalizeService.country_to_iso3("US") == "USA"
        assert NormalizeService.country_to_iso3("IN") == "IND"
        assert NormalizeService.country_to_iso3("DE") == "DEU"

    def test_country_to_iso3_already_iso3(self):
        assert NormalizeService.country_to_iso3("USA") == "USA"
        assert NormalizeService.country_to_iso3("IND") == "IND"

    def test_country_to_iso3_case_insensitive(self):
        assert NormalizeService.country_to_iso3("united states") == "USA"
        assert NormalizeService.country_to_iso3("INDIA") == "IND"

    def test_country_to_iso3_none(self):
        assert NormalizeService.country_to_iso3(None) is None
        assert NormalizeService.country_to_iso3("") is None

    def test_country_to_iso3_unknown(self):
        assert NormalizeService.country_to_iso3("Narnia") is None

    def test_classify_tier(self):
        assert NormalizeService.classify_tier("USA") == "tier_1"
        assert NormalizeService.classify_tier("IND") == "tier_1"
        assert NormalizeService.classify_tier("DEU") == "tier_1"
        assert NormalizeService.classify_tier("JPN") == "tier_2"
        assert NormalizeService.classify_tier("BRA") == "tier_2"
        assert NormalizeService.classify_tier("NGA") == "tier_3"
        assert NormalizeService.classify_tier(None) == "tier_3"

    @pytest.mark.asyncio
    async def test_geocode_caches_results(self):
        """Test that geocode results are cached in memory."""
        NormalizeService.clear_geocode_cache()

        # Mock httpx response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = [{"lat": "40.7128", "lon": "-74.0060"}]
        mock_response.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_response)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.modules.market.services.normalize.httpx.AsyncClient", return_value=mock_client):
            result1 = await NormalizeService.geocode(city="New York", country="USA")
            assert result1 is not None
            assert result1[0] == Decimal("40.7128")
            assert result1[1] == Decimal("-74.0060")

            # Second call should use cache, no new HTTP request
            result2 = await NormalizeService.geocode(city="New York", country="USA")
            assert result2 == result1
            # Only one HTTP call should have been made
            assert mock_client.get.call_count == 1

        NormalizeService.clear_geocode_cache()


# ---------------------------------------------------------------------------
# ChemistryExtractionService tests
# ---------------------------------------------------------------------------
class TestChemistryExtraction:
    @pytest_asyncio.fixture
    async def taxonomy(self, db: AsyncSession):
        """Seed a minimal chemistry taxonomy for testing."""
        family = MarketChemistryFamily(
            name="Salicylates",
            description="Salicylate family",
        )
        db.add(family)
        await db.flush()

        mol = MarketChemistryMolecule(
            family_id=family.id,
            cas_number="50-78-2",
            iupac_name="2-acetoxybenzoic acid",
            common_names=["aspirin", "acetylsalicylic acid"],
        )
        db.add(mol)

        mol2 = MarketChemistryMolecule(
            family_id=family.id,
            cas_number="119-36-8",
            iupac_name="methyl 2-hydroxybenzoate",
            common_names=["methyl salicylate", "oil of wintergreen"],
        )
        db.add(mol2)
        await db.commit()

        return {"family": family, "aspirin": mol, "methyl_salicylate": mol2}

    @pytest_asyncio.fixture
    async def test_facility(self, db: AsyncSession):
        """Create a test facility."""
        company = MarketCompany(
            name="TEST PHARMA",
            country="USA",
            verticals=["pharma"],
        )
        db.add(company)
        await db.flush()

        facility = MarketFacility(
            company_id=company.id,
            name="Test Plant",
            city="New York",
            country="USA",
        )
        db.add(facility)
        await db.commit()
        return facility

    async def test_extract_from_ndc_aspirin(
        self, db: AsyncSession, taxonomy, test_facility
    ):
        """NDC record with aspirin should create a confirmed edge."""
        svc = ChemistryExtractionService(db)

        ndc_record = {
            "product_ndc": "12345-678",
            "active_ingredients": [
                {"name": "ASPIRIN", "strength": "325 MG"}
            ],
            "route": ["ORAL"],
            "product_type": "HUMAN OTC DRUG",
        }

        edges = await svc.extract_from_ndc_record(test_facility.id, ndc_record)
        await db.commit()

        assert len(edges) == 1
        edge = edges[0]
        assert edge.confidence == "confirmed"
        assert edge.molecule_id == taxonomy["aspirin"].id
        assert edge.family_id == taxonomy["family"].id
        assert edge.usage_context == "active_ingredient"

    async def test_extract_creates_evidence(
        self, db: AsyncSession, taxonomy, test_facility
    ):
        """Extraction should create evidence records."""
        svc = ChemistryExtractionService(db)

        ndc_record = {
            "product_ndc": "99999-001",
            "active_ingredients": [
                {"name": "ASPIRIN", "strength": "500 MG"}
            ],
        }

        edges = await svc.extract_from_ndc_record(test_facility.id, ndc_record)
        await db.commit()

        assert len(edges) == 1
        result = await db.execute(
            select(MarketEvidence).where(
                MarketEvidence.chemistry_edge_id == edges[0].id
            )
        )
        evidence_list = list(result.scalars().all())
        assert len(evidence_list) >= 1
        assert evidence_list[0].source_type == "regulator_label"
        assert "99999-001" in (evidence_list[0].source_id or "")

    async def test_extract_no_match_returns_empty(
        self, db: AsyncSession, taxonomy, test_facility
    ):
        """NDC record with no matching chemistry should return empty list."""
        svc = ChemistryExtractionService(db)

        ndc_record = {
            "product_ndc": "00000-000",
            "active_ingredients": [
                {"name": "SOME UNKNOWN DRUG", "strength": "10 MG"}
            ],
        }

        edges = await svc.extract_from_ndc_record(test_facility.id, ndc_record)
        assert len(edges) == 0

    async def test_upsert_upgrades_confidence(
        self, db: AsyncSession, taxonomy, test_facility
    ):
        """Repeated extraction should upgrade confidence, not create duplicates."""
        svc = ChemistryExtractionService(db)

        # First: create a "possible" edge manually
        edge = MarketChemistryEdge(
            facility_id=test_facility.id,
            molecule_id=taxonomy["aspirin"].id,
            family_id=taxonomy["family"].id,
            confidence="possible",
            first_seen_at=datetime.now(timezone.utc),
        )
        db.add(edge)
        await db.commit()

        # Now extract with NDC data (should upgrade to confirmed)
        ndc_record = {
            "product_ndc": "11111-222",
            "active_ingredients": [{"name": "ASPIRIN", "strength": "100 MG"}],
        }

        edges = await svc.extract_from_ndc_record(test_facility.id, ndc_record)
        await db.commit()

        assert len(edges) == 1
        assert edges[0].confidence == "confirmed"

        # Check no duplicate edges
        all_edges = await db.execute(
            select(MarketChemistryEdge).where(
                MarketChemistryEdge.facility_id == test_facility.id,
                MarketChemistryEdge.molecule_id == taxonomy["aspirin"].id,
            )
        )
        assert len(list(all_edges.scalars().all())) == 1

    async def test_extract_from_ema_record(
        self, db: AsyncSession, taxonomy, test_facility
    ):
        """EMA record should also create confirmed edges."""
        svc = ChemistryExtractionService(db)

        ema_record = {
            "active_substance": "Acetylsalicylic acid",
            "product_name": "Aspirin 500mg",
            "mah_name": "Bayer AG",
        }

        edges = await svc.extract_from_ema_record(test_facility.id, ema_record)
        await db.commit()

        assert len(edges) == 1
        assert edges[0].confidence == "confirmed"


# ---------------------------------------------------------------------------
# FDADecrsAdapter tests (with mocked HTTP)
# ---------------------------------------------------------------------------
class TestFDADecrsAdapter:
    @pytest.mark.asyncio
    async def test_parse_tsv(self):
        """Test TSV parsing with standard DECRS format."""
        from app.modules.market.adapters.fda_decrs import FDADecrsAdapter

        tsv_text = (
            "Firm Name\tFEI Number\tAddress\tCity\tState\tCountry\tZip Code\tBusiness Operations\n"
            "PFIZER INC\t3002807515\t235 EAST 42ND STREET\tNEW YORK\tNY\tUnited States\t10017\tManufacture/Processing\n"
            "BAYER US LLC\t3002806516\t100 BAYER BLVD\tWHIPPANY\tNJ\tUnited States\t07981\tManufacture/Processing\n"
        )

        rows = FDADecrsAdapter._parse_tsv(tsv_text)
        assert len(rows) == 2
        assert rows[0]["firm_name"] == "PFIZER INC"
        assert rows[0]["fei_number"] == "3002807515"
        assert rows[0]["city"] == "NEW YORK"
        assert rows[0]["country"] == "United States"

    @pytest.mark.asyncio
    async def test_adapter_execute_creates_run(self, db: AsyncSession):
        """Full adapter execute with mocked download should create a source_run."""
        from app.modules.market.adapters.fda_decrs import FDADecrsAdapter

        tsv_text = (
            "Firm Name\tFEI Number\tAddress\tCity\tState\tCountry\tZip Code\tBusiness Operations\n"
            "CIPLA LTD\t3005469856\tCIPLA HOUSE\tMUMBAI\tMAHARASHTRA\tIndia\t400013\tManufacture/Processing\n"
        )

        adapter = FDADecrsAdapter(db)

        # Mock the download
        with patch.object(adapter, "_download_decrs", return_value=tsv_text):
            run = await adapter.execute()

        assert run.source_type == "fda_decrs"
        assert run.status == "completed"
        assert run.rows_fetched == 1

        # Verify candidate was created
        candidates = await db.execute(
            select(MarketCandidate).where(
                MarketCandidate.source_run_id == run.id
            )
        )
        candidate_list = list(candidates.scalars().all())
        assert len(candidate_list) == 1
        assert candidate_list[0].raw_name == "CIPLA LTD"

        # Verify company was created
        company = await db.execute(
            select(MarketCompany).where(
                MarketCompany.name == "CIPLA"
            )
        )
        c = company.scalar_one_or_none()
        assert c is not None
        assert c.country == "IND"

    @pytest.mark.asyncio
    async def test_adapter_deduplicates_by_fei(self, db: AsyncSession):
        """Adapter should deduplicate rows with the same FEI number."""
        from app.modules.market.adapters.fda_decrs import FDADecrsAdapter

        tsv_text = (
            "Firm Name\tFEI Number\tAddress\tCity\tState\tCountry\tZip Code\tBusiness Operations\n"
            "COMPANY A\t111111\tADDR 1\tCITY1\tST\tUnited States\t12345\tManufacture/Processing\n"
            "COMPANY A DUPLICATE\t111111\tADDR 2\tCITY2\tST\tUnited States\t12345\tManufacture/Processing\n"
            "COMPANY B\t222222\tADDR 3\tCITY3\tST\tUnited States\t67890\tManufacture/Processing\n"
        )

        adapter = FDADecrsAdapter(db)
        with patch.object(adapter, "_download_decrs", return_value=tsv_text):
            run = await adapter.execute()

        # Should have 2 candidates (deduped by FEI), not 3
        candidates = await db.execute(
            select(MarketCandidate).where(
                MarketCandidate.source_run_id == run.id
            )
        )
        assert len(list(candidates.scalars().all())) == 2


# ---------------------------------------------------------------------------
# OpenFDAAdapter tests (with mocked HTTP)
# ---------------------------------------------------------------------------
class TestOpenFDAAdapter:
    @pytest.mark.asyncio
    async def test_adapter_stages_ndc_results(self, db: AsyncSession):
        """OpenFDA adapter should stage NDC results as candidates."""
        from app.modules.market.adapters.openfda import OpenFDAAdapter

        adapter = OpenFDAAdapter(db, molecules=["aspirin"])

        # Mock the HTTP calls
        mock_ndc_response = {
            "meta": {"results": {"total": 1}},
            "results": [
                {
                    "product_ndc": "12345-678",
                    "labeler_name": "BAYER US LLC",
                    "brand_name": "BAYER ASPIRIN",
                    "active_ingredients": [
                        {"name": "ASPIRIN", "strength": "325 MG"}
                    ],
                    "route": ["ORAL"],
                }
            ],
        }

        mock_drugsfda_response = {
            "meta": {"results": {"total": 0}},
            "results": [],
        }

        async def mock_paginate(client, url, search, max_results):
            if "ndc" in url:
                return mock_ndc_response["results"]
            return mock_drugsfda_response["results"]

        with patch.object(adapter, "_paginate", side_effect=mock_paginate):
            run = await adapter.execute()

        assert run.source_type == "openfda"
        assert run.status == "completed"
        assert run.rows_fetched >= 1

        # Verify candidate
        candidates = await db.execute(
            select(MarketCandidate).where(
                MarketCandidate.source_run_id == run.id
            )
        )
        candidate_list = list(candidates.scalars().all())
        assert len(candidate_list) >= 1
        assert any(c.raw_name == "BAYER US LLC" for c in candidate_list)


# ---------------------------------------------------------------------------
# EMAArticle57Adapter tests (with mocked HTTP)
# ---------------------------------------------------------------------------
class TestEMAArticle57Adapter:
    @pytest.mark.asyncio
    async def test_detect_columns(self):
        """Column detection should map EMA header names correctly."""
        from app.modules.market.adapters.ema_article57 import EMAArticle57Adapter

        headers = [
            "Category", "Medicine name", "Active substance",
            "Marketing authorisation holder", "Member State",
            "Authorisation status", "Route of administration",
        ]
        col_map = EMAArticle57Adapter._detect_columns(headers)
        assert col_map["product_name"] == 1
        assert col_map["active_substance"] == 2
        assert col_map["mah_name"] == 3
        assert col_map["country"] == 4

    @pytest.mark.asyncio
    async def test_map_status(self):
        """Status mapping should handle EMA status strings."""
        from app.modules.market.adapters.ema_article57 import EMAArticle57Adapter

        assert EMAArticle57Adapter._map_status("Authorised") == "active"
        assert EMAArticle57Adapter._map_status("Withdrawn") == "expired"
        assert EMAArticle57Adapter._map_status("Suspended") == "suspended"
        assert EMAArticle57Adapter._map_status(None) == "active"

    @pytest.mark.asyncio
    async def test_adapter_execute_with_mocked_xlsx(self, db: AsyncSession):
        """EMA adapter should stage results from parsed XLSX data."""
        from app.modules.market.adapters.ema_article57 import EMAArticle57Adapter

        adapter = EMAArticle57Adapter(db, ingredients=["aspirin"])

        # Mock to return pre-parsed rows instead of downloading XLSX
        mock_rows = [
            {
                "active_substance": "Acetylsalicylic acid / aspirin",
                "product_name": "Aspirin Protect",
                "mah_name": "Bayer AG",
                "country": "Germany",
                "authorisation_status": "Authorised",
            },
            {
                "active_substance": "Aspirin",
                "product_name": "Aspirin 500",
                "mah_name": "Bayer Vital GmbH",
                "country": "Germany",
                "authorisation_status": "Authorised",
            },
        ]

        with patch.object(adapter, "fetch", return_value=mock_rows):
            run = await adapter.execute()

        assert run.source_type == "ema_article57"
        assert run.status == "completed"

        # Verify candidates
        candidates = await db.execute(
            select(MarketCandidate).where(
                MarketCandidate.source_run_id == run.id
            )
        )
        candidate_list = list(candidates.scalars().all())
        assert len(candidate_list) == 2

        # Verify companies were created
        companies = await db.execute(select(MarketCompany))
        company_list = list(companies.scalars().all())
        assert len(company_list) >= 2


# ---------------------------------------------------------------------------
# BaseAdapter tests
# ---------------------------------------------------------------------------
class TestBaseAdapter:
    @pytest.mark.asyncio
    async def test_run_tracking_on_failure(self, db: AsyncSession):
        """Adapter should mark run as failed on exception."""
        from app.modules.market.adapters.base import BaseAdapter

        class FailingAdapter(BaseAdapter):
            source_type = "test_failing"

            async def fetch(self):
                raise ValueError("Test error")

        adapter = FailingAdapter(db)
        with pytest.raises(ValueError, match="Test error"):
            await adapter.execute()

        # Run should be marked as failed
        result = await db.execute(
            select(MarketSourceRun).where(
                MarketSourceRun.source_type == "test_failing"
            )
        )
        run = result.scalar_one_or_none()
        assert run is not None
        assert run.status == "failed"
        assert "Test error" in (run.error_message or "")

    @pytest.mark.asyncio
    async def test_run_tracking_on_success(self, db: AsyncSession):
        """Adapter should mark run as completed on success."""
        from app.modules.market.adapters.base import BaseAdapter

        class EmptyAdapter(BaseAdapter):
            source_type = "test_empty"

            async def fetch(self):
                return []

        adapter = EmptyAdapter(db)
        run = await adapter.execute()

        assert run.status == "completed"
        assert run.rows_fetched == 0
        assert run.rows_new == 0
