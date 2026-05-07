"""Market Map services package.

Import directly from submodules to avoid circular imports:
    from app.modules.market.services.crud import CompanyService
    from app.modules.market.services.rep_scoring import score_rep
    from app.modules.market.services.geo import haversine_km

Do NOT add eager imports here -- they trigger circular import chains
via crud.py -> models.py -> core/models/__init__.py -> models.py.
"""
