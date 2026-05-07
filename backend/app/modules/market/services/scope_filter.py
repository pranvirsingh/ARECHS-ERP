"""Helpers for applying RBAC vertical-scope filters to market queries.

The market RBAC level-2 dimension is `vertical` — values like "hpc", "pharma",
"ff". An admin user (or one with an unscoped market/view permission) can see
every row; a scoped user is restricted to rows whose vertical tag(s) intersect
their granted scope list.

These helpers centralise the JSONB ?| pattern so every market endpoint applies
the same SQL idiom. The Postgres `?|` operator requires `text[]` on the RHS;
asyncpg sends Python lists as JSONB by default, so we cast explicitly.

Two flavours are needed:

- `apply_company_vertical_scope` for queries on `MarketCompany.verticals`,
  which is always a JSONB array.
- `apply_rep_vertical_fit_scope` for `MarketRepCandidate.vertical_fit`, which
  may be a JSONB scalar in ~1,259 legacy rows (per CLAUDE.md). Scoped users
  do not see those legacy rows — acceptable trade-off.
"""
from __future__ import annotations

from sqlalchemy import String, and_, cast, func
from sqlalchemy.dialects.postgresql import ARRAY

from app.modules.market.models import MarketCompany, MarketRepCandidate


def apply_company_vertical_scope(query, visible_verticals: list[str] | None):
    """Restrict a query that selects/filters `MarketCompany` to rows whose
    `verticals` JSONB array contains at least one of `visible_verticals`.

    No-op when `visible_verticals` is None (admin / superadmin path).
    """
    if visible_verticals is None:
        return query
    return query.where(
        MarketCompany.verticals.op('?|')(cast(visible_verticals, ARRAY(String)))
    )


def apply_rep_vertical_fit_scope(query, visible_verticals: list[str] | None):
    """Restrict a query on `MarketRepCandidate` to rows whose `vertical_fit`
    JSONB array contains at least one of `visible_verticals`.

    Scalar legacy rows are excluded — `vertical_fit` must be a JSONB array.

    No-op when `visible_verticals` is None.
    """
    if visible_verticals is None:
        return query
    return query.where(
        and_(
            func.jsonb_typeof(MarketRepCandidate.vertical_fit) == 'array',
            MarketRepCandidate.vertical_fit.op('?|')(
                cast(visible_verticals, ARRAY(String))
            ),
        )
    )
