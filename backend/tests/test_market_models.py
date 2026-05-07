"""Tests for Market Map models and basic services."""

import uuid

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.models import (
    MarketChemistryFamily,
    MarketChemistryMolecule,
    MarketCompany,
    MarketFacility,
    MarketChemistryEdge,
    MarketRepCandidate,
    MarketRepCompanyLink,
    MarketSourceRun,
)
from app.modules.market.services import ChemistryService, CompanyService, RepService


class TestChemistryModels:
    @pytest_asyncio.fixture
    async def salicylates(self, db: AsyncSession) -> MarketChemistryFamily:
        family = MarketChemistryFamily(name="Salicylates", description="Test family")
        db.add(family)
        await db.flush()
        mol = MarketChemistryMolecule(
            family_id=family.id,
            cas_number="119-36-8",
            iupac_name="methyl 2-hydroxybenzoate",
            common_names=["methyl salicylate"],
        )
        db.add(mol)
        await db.commit()
        return family

    async def test_family_has_molecules(self, db: AsyncSession, salicylates):
        families = await ChemistryService.list_families(db)
        assert len(families) >= 1
        fam = next(f for f in families if f.name == "Salicylates")
        assert len(fam.molecules) == 1
        assert fam.molecules[0].cas_number == "119-36-8"

    async def test_cas_number_unique(self, db: AsyncSession, salicylates):
        dup = MarketChemistryMolecule(
            family_id=salicylates.id,
            cas_number="119-36-8",
            common_names=["duplicate"],
        )
        db.add(dup)
        with pytest.raises(Exception):
            await db.flush()
        await db.rollback()


class TestCompanyModels:
    @pytest_asyncio.fixture
    async def test_company(self, db: AsyncSession) -> MarketCompany:
        company = MarketCompany(
            name="Test Pharma Ltd",
            country="IND",
            verticals=["pharma"],
            company_type="manufacturer",
            tier="tier_1",
        )
        db.add(company)
        await db.flush()

        facility = MarketFacility(
            company_id=company.id,
            name="Test Plant",
            city="Mumbai",
            country="IND",
            facility_type="manufacturing",
        )
        db.add(facility)
        await db.commit()
        return company

    async def test_list_companies(self, db: AsyncSession, test_company):
        companies, total = await CompanyService.list_companies(db)
        assert total >= 1
        assert any(c.name == "Test Pharma Ltd" for c in companies)

    async def test_filter_by_vertical(self, db: AsyncSession, test_company):
        companies, total = await CompanyService.list_companies(db, vertical="pharma")
        assert total >= 1
        companies_hpc, total_hpc = await CompanyService.list_companies(db, vertical="hpc")
        assert not any(c.name == "Test Pharma Ltd" for c in companies_hpc)

    async def test_get_company_detail(self, db: AsyncSession, test_company):
        company = await CompanyService.get_company(db, test_company.id)
        assert company is not None
        assert len(company.facilities) == 1
        assert company.facilities[0].name == "Test Plant"


class TestRepModels:
    @pytest_asyncio.fixture
    async def test_rep(self, db: AsyncSession) -> MarketRepCandidate:
        rep = MarketRepCandidate(
            full_name="John Martinez",
            first_name="John",
            last_name="Martinez",
            job_title="Territory Manager",
            company_name="ChemDistro Inc",
            email="john@chemdistro.com",
            linkedin_url="https://linkedin.com/in/johnm",
            country="USA",
            source_type="distributor",
            contact_score=15,
            title_score=10,
            source_score=10,
            geo_score=5,
            retirement_bonus=0,
            final_score=40,
            status="new",
        )
        db.add(rep)
        await db.commit()
        return rep

    async def test_list_reps(self, db: AsyncSession, test_rep):
        reps, total = await RepService.list_reps(db)
        assert total >= 1
        assert any(r.full_name == "John Martinez" for r in reps)

    async def test_filter_by_min_score(self, db: AsyncSession, test_rep):
        reps, total = await RepService.list_reps(db, min_score=40)
        assert total >= 1
        reps_high, total_high = await RepService.list_reps(db, min_score=75)
        assert not any(r.full_name == "John Martinez" for r in reps_high)

    async def test_log_outreach(self, db: AsyncSession, test_rep):
        log = await RepService.log_outreach(
            db, test_rep.id, "linkedin", "linkedin_profile_opened", "Viewed profile"
        )
        await db.commit()
        assert log.channel == "linkedin"
        assert log.action == "linkedin_profile_opened"

        rep = await RepService.get_rep(db, test_rep.id)
        assert len(rep.outreach_logs) == 1
