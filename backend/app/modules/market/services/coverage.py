"""RA staffing optimization — minimum-cover hub placement.

Given a set of geocoded customer facilities and a max-service-radius (e.g. an
RA can effectively cover customers within 100 miles), compute the smallest
number of hub locations needed so that every facility falls within the radius
of at least one hub. Hubs are picked from the facility set itself (greedy
maximum-coverage set-cover).

The greedy algorithm is a 1 + ln(n) approximation to the optimal — the actual
NP-hard set-cover would need integer programming, which is overkill for a
staffing recommendation tool.
"""
from __future__ import annotations

from typing import Iterable

import numpy as np

EARTH_RADIUS_KM = 6371.0


def _pairwise_within(coords_deg: np.ndarray, radius_km: float) -> np.ndarray:
    """Return an (n, n) boolean matrix where [i, j] = (haversine(i, j) <= radius).

    Uses vectorized broadcasting. Memory is O(n²) bits — for 7,000 points this
    is 49 MB, well within budget.
    """
    lat = np.radians(coords_deg[:, 0])[:, None]   # (n, 1)
    lon = np.radians(coords_deg[:, 1])[:, None]
    lat_t = lat.T                                  # (1, n)
    lon_t = lon.T
    dlat = lat_t - lat
    dlon = lon_t - lon
    a = np.sin(dlat / 2) ** 2 + np.cos(lat) * np.cos(lat_t) * np.sin(dlon / 2) ** 2
    dist_km = 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(np.clip(a, 0, 1)))
    return dist_km <= radius_km


def plan_coverage(
    facilities: list[dict],
    radius_km: float,
) -> list[dict]:
    """Greedy set-cover: pick the facility location that covers the most
    currently-uncovered facilities; mark them covered; repeat.

    Each input dict needs at minimum ``lat`` and ``lng``. Optional metadata
    fields (``city``, ``state_province``, ``country``) are echoed back on the
    chosen hub so the UI can label "Princeton, NJ" instead of raw coords.

    Returns hubs ordered by descending coverage.
    """
    pts = [f for f in facilities if f.get("lat") is not None and f.get("lng") is not None]
    if not pts:
        return []
    coords_arr = np.array([[p["lat"], p["lng"]] for p in pts], dtype=float)

    within = _pairwise_within(coords_arr, radius_km)
    n = coords_arr.shape[0]
    uncovered = np.ones(n, dtype=bool)
    hubs: list[dict] = []

    max_iters = n
    for _ in range(max_iters):
        if not uncovered.any():
            break
        coverage_per_candidate = (within & uncovered[None, :]).sum(axis=1)
        coverage_per_candidate = np.where(uncovered, coverage_per_candidate, 0)
        best = int(coverage_per_candidate.argmax())
        best_count = int(coverage_per_candidate[best])
        if best_count == 0:
            break
        covered_mask = within[best] & uncovered
        src = pts[best]
        hubs.append({
            "lat": float(coords_arr[best, 0]),
            "lng": float(coords_arr[best, 1]),
            "covered_count": int(covered_mask.sum()),
            "city": src.get("city"),
            "state_province": src.get("state_province"),
            "country": src.get("country"),
        })
        uncovered = uncovered & ~covered_mask

    return hubs
