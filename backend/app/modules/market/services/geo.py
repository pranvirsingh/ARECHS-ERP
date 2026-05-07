"""Haversine distance calculator for rep-company linkage.

Formula:
  d = 2 * R * asin(sqrt(
      sin^2((lat2-lat1)/2) +
      cos(lat1) * cos(lat2) * sin^2((lon2-lon1)/2)
  ))
  where R = 6371 km (Earth's mean radius)

200 miles = 321.869 km (the rep coverage radius from the spec).
"""

import math

EARTH_RADIUS_KM: float = 6371.0
RADIUS_200MI_KM: float = 321.869  # 200 miles in km


def haversine_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    """Calculate the great-circle distance between two points on Earth.

    Args:
        lat1: Latitude of point 1 in decimal degrees.
        lon1: Longitude of point 1 in decimal degrees.
        lat2: Latitude of point 2 in decimal degrees.
        lon2: Longitude of point 2 in decimal degrees.

    Returns:
        Distance in kilometers.
    """
    lat1_r = math.radians(lat1)
    lat2_r = math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1_r) * math.cos(lat2_r) * math.sin(dlon / 2) ** 2
    )
    c = 2 * math.asin(math.sqrt(a))

    return EARTH_RADIUS_KM * c


def is_within_radius_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    radius_km: float = RADIUS_200MI_KM,
) -> bool:
    """Check if two points are within a given radius.

    Args:
        lat1: Latitude of point 1 in decimal degrees.
        lon1: Longitude of point 1 in decimal degrees.
        lat2: Latitude of point 2 in decimal degrees.
        lon2: Longitude of point 2 in decimal degrees.
        radius_km: Maximum distance in km (default 321.869 = 200 miles).

    Returns:
        True if the distance is <= radius_km.
    """
    return haversine_km(lat1, lon1, lat2, lon2) <= radius_km


def find_nearest_facility(
    rep_lat: float,
    rep_lon: float,
    facilities: list[dict],
    radius_km: float = RADIUS_200MI_KM,
) -> list[dict]:
    """Find all facilities within radius of a rep, sorted by distance.

    Each facility dict must have keys: "id", "latitude", "longitude",
    "company_id". Additional keys are passed through.

    Args:
        rep_lat: Rep's latitude.
        rep_lon: Rep's longitude.
        facilities: List of facility dicts.
        radius_km: Search radius in km (default 200mi).

    Returns:
        List of facility dicts with added "distance_km" key, sorted by
        distance ascending. Only facilities within radius are returned.
    """
    results = []
    for fac in facilities:
        fac_lat = fac.get("latitude")
        fac_lon = fac.get("longitude")
        if fac_lat is None or fac_lon is None:
            continue

        dist = haversine_km(rep_lat, rep_lon, float(fac_lat), float(fac_lon))
        if dist <= radius_km:
            results.append({**fac, "distance_km": round(dist, 2)})

    results.sort(key=lambda x: x["distance_km"])
    return results
