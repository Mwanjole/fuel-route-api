"""OpenRouteService client: ONE directions call per new route, cached afterwards."""
import hashlib

import requests
from django.conf import settings
from django.core.cache import cache

METERS_PER_MILE = 1609.344
DIRECTIONS_PROFILE = "driving-car"


class ORSError(Exception):
    """Raised for any problem talking to OpenRouteService."""


def _headers():
    if not settings.ORS_API_KEY:
        raise ORSError("ORS_API_KEY is not set. Add it to your .env file.")
    return {"Authorization": settings.ORS_API_KEY, "Content-Type": "application/json"}


def _cache_key(prefix, *parts):
    raw = "|".join(str(p) for p in parts)
    return f"{prefix}:{hashlib.md5(raw.encode()).hexdigest()}"


def get_route(start, end):
    """Route between two (lat, lng) points.

    Returns a dict:
        points          [(lat, lng), ...] full route geometry, in driving order
        distance_miles  float
        duration_hours  float
        api_calls       1 if ORS was called, 0 if served from cache
    """
    key = _cache_key("route", round(start[0], 3), round(start[1], 3),
                     round(end[0], 3), round(end[1], 3))
    cached = cache.get(key)
    if cached:
        return {**cached, "api_calls": 0}

    url = f"{settings.ORS_BASE_URL}/v2/directions/{DIRECTIONS_PROFILE}/geojson"
    body = {
        # ORS wants [lng, lat]
        "coordinates": [[start[1], start[0]], [end[1], end[0]]],
        "instructions": False,   # smaller response, we only need geometry
        "radiuses": [-1, -1],    # city-centre points may be far from a road: snap anywhere
    }
    try:
        resp = requests.post(url, json=body, headers=_headers(), timeout=30)
    except requests.RequestException as exc:
        raise ORSError(f"Could not reach OpenRouteService: {exc}") from exc

    if resp.status_code != 200:
        raise ORSError(f"OpenRouteService returned {resp.status_code}: {resp.text[:300]}")

    try:
        feature = resp.json()["features"][0]
        coords = feature["geometry"]["coordinates"]
        summary = feature["properties"]["summary"]
    except (KeyError, IndexError, ValueError) as exc:
        raise ORSError("Unexpected response from OpenRouteService.") from exc

    route = {
        "points": [(lat, lng) for lng, lat, *_ in coords],
        "distance_miles": summary["distance"] / METERS_PER_MILE,
        "duration_hours": summary["duration"] / 3600,
    }
    cache.set(key, route, settings.ROUTE_CACHE_SECONDS)
    return {**route, "api_calls": 1}


def geocode(text):
    """Free-text US address -> (lat, lng, label, api_calls) or None. Cached.
    api_calls is 1 on a real ORS call and 0 when served from cache."""
    key = _cache_key("geocode", text.strip().lower())
    cached = cache.get(key)
    if cached:
        return (*cached, 0)

    try:
        resp = requests.get(
            f"{settings.ORS_BASE_URL}/geocode/search",
            params={"text": text, "boundary.country": "USA", "size": 1},
            headers={"Authorization": settings.ORS_API_KEY} if settings.ORS_API_KEY else {},
            timeout=20,
        )
    except requests.RequestException as exc:
        raise ORSError(f"Could not reach OpenRouteService geocoder: {exc}") from exc
    if resp.status_code != 200:
        raise ORSError(f"Geocoder returned {resp.status_code}: {resp.text[:300]}")

    features = resp.json().get("features") or []
    if not features:
        return None
    lng, lat = features[0]["geometry"]["coordinates"][:2]
    result = (lat, lng, features[0]["properties"].get("label", text))
    cache.set(key, result, settings.ROUTE_CACHE_SECONDS)
    return (*result, 1)
