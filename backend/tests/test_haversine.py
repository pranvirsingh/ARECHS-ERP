"""Tests for Haversine distance calculator.

Reference distances verified against external calculators:
  - New York to Los Angeles: ~3,944 km
  - London to Paris: ~344 km
  - Mumbai to Delhi: ~1,148 km
  - Same point to itself: 0 km
"""

import pytest

from app.modules.market.services.geo import (
    haversine_km,
    is_within_radius_km,
    find_nearest_facility,
    EARTH_RADIUS_KM,
    RADIUS_200MI_KM,
)


class TestHaversineKm:
    def test_same_point(self):
        dist = haversine_km(40.7128, -74.0060, 40.7128, -74.0060)
        assert dist == 0.0

    def test_new_york_to_los_angeles(self):
        # NYC (40.7128, -74.0060) -> LA (34.0522, -118.2437)
        dist = haversine_km(40.7128, -74.0060, 34.0522, -118.2437)
        assert 3900 < dist < 4000  # ~3,944 km

    def test_london_to_paris(self):
        # London (51.5074, -0.1278) -> Paris (48.8566, 2.3522)
        dist = haversine_km(51.5074, -0.1278, 48.8566, 2.3522)
        assert 330 < dist < 360  # ~344 km

    def test_mumbai_to_delhi(self):
        # Mumbai (19.0760, 72.8777) -> Delhi (28.6139, 77.2090)
        dist = haversine_km(19.0760, 72.8777, 28.6139, 77.2090)
        assert 1100 < dist < 1200  # ~1,148 km

    def test_antipodal_points(self):
        # North pole to south pole: ~20,015 km (half circumference)
        dist = haversine_km(90, 0, -90, 0)
        assert 20000 < dist < 20100

    def test_equator_quarter(self):
        # (0, 0) to (0, 90): quarter of equatorial circumference ~10,008 km
        dist = haversine_km(0, 0, 0, 90)
        assert 9900 < dist < 10100

    def test_symmetry(self):
        d1 = haversine_km(40.0, -74.0, 34.0, -118.0)
        d2 = haversine_km(34.0, -118.0, 40.0, -74.0)
        assert abs(d1 - d2) < 0.001


class TestIsWithinRadius:
    def test_london_paris_within_400km(self):
        assert is_within_radius_km(51.5074, -0.1278, 48.8566, 2.3522, 400) is True

    def test_london_paris_not_within_300km(self):
        assert is_within_radius_km(51.5074, -0.1278, 48.8566, 2.3522, 300) is False

    def test_default_200mi_radius(self):
        # Two points ~200 km apart (well within 322 km)
        # Frankfurt (50.1109, 8.6821) -> Stuttgart (48.7758, 9.1829) ~152 km
        assert is_within_radius_km(50.1109, 8.6821, 48.7758, 9.1829) is True

    def test_200mi_constant(self):
        assert 321 < RADIUS_200MI_KM < 322


class TestFindNearestFacility:
    def test_finds_nearby(self):
        facilities = [
            {"id": "f1", "company_id": "c1", "latitude": 40.75, "longitude": -73.99},  # ~4 km from ref
            {"id": "f2", "company_id": "c2", "latitude": 34.05, "longitude": -118.24},  # LA, far
        ]
        nearby = find_nearest_facility(40.7128, -74.0060, facilities, 50)  # 50 km radius
        assert len(nearby) == 1
        assert nearby[0]["id"] == "f1"
        assert nearby[0]["distance_km"] < 50

    def test_sorted_by_distance(self):
        facilities = [
            {"id": "f1", "company_id": "c1", "latitude": 41.0, "longitude": -74.0},   # ~32 km
            {"id": "f2", "company_id": "c2", "latitude": 40.72, "longitude": -74.01},  # ~1 km
            {"id": "f3", "company_id": "c3", "latitude": 40.8, "longitude": -73.95},   # ~10 km
        ]
        nearby = find_nearest_facility(40.7128, -74.0060, facilities, 50)
        assert len(nearby) == 3
        assert nearby[0]["id"] == "f2"  # closest
        assert nearby[0]["distance_km"] <= nearby[1]["distance_km"]
        assert nearby[1]["distance_km"] <= nearby[2]["distance_km"]

    def test_skips_missing_coords(self):
        facilities = [
            {"id": "f1", "company_id": "c1", "latitude": None, "longitude": None},
            {"id": "f2", "company_id": "c2", "latitude": 40.72, "longitude": -74.01},
        ]
        nearby = find_nearest_facility(40.7128, -74.0060, facilities, 50)
        assert len(nearby) == 1
        assert nearby[0]["id"] == "f2"

    def test_empty_when_none_in_radius(self):
        facilities = [
            {"id": "f1", "company_id": "c1", "latitude": 34.05, "longitude": -118.24},  # LA
        ]
        nearby = find_nearest_facility(40.7128, -74.0060, facilities, 50)
        assert len(nearby) == 0

    def test_distance_km_field_added(self):
        facilities = [
            {"id": "f1", "company_id": "c1", "latitude": 40.72, "longitude": -74.01, "extra": "data"},
        ]
        nearby = find_nearest_facility(40.7128, -74.0060, facilities, 50)
        assert "distance_km" in nearby[0]
        assert "extra" in nearby[0]  # passthrough preserved
