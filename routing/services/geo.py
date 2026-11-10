"""Small, dependency-free geometry helpers (miles)."""
import math

EARTH_RADIUS_MILES = 3958.8
MILES_PER_DEG_LAT = 69.172


def haversine(a, b):
    """Great-circle distance in miles between (lat, lng) points."""
    lat1, lng1, lat2, lng2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2)
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(h))


def approx_miles(lat1, lng1, lat2, lng2):
    """Fast flat-earth distance, accurate to well under 1% over a few dozen miles."""
    dy = (lat2 - lat1) * MILES_PER_DEG_LAT
    dx = (lng2 - lng1) * MILES_PER_DEG_LAT * math.cos(math.radians((lat1 + lat2) / 2))
    return math.hypot(dx, dy)
