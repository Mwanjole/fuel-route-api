"""Turn user input into coordinates, using as few API calls as possible.

Accepted formats, tried in this order (the first two cost ZERO API calls):
  1. "lat,lng"            e.g. "32.7767,-96.7970"
  2. "City, ST"           e.g. "Dallas, TX" or "Dallas, Texas" (our own geocoded data)
  3. any other US address e.g. "1600 Main St, Dallas TX" (one OpenRouteService geocode call)
"""
import re

from routing.models import FuelStation

from . import fuel_data, ors

LAT_LNG = re.compile(r"^\s*(-?\d{1,3}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)\s*$")
STATE_NAME_TO_ABBR = {name.lower(): abbr for abbr, name in fuel_data.US_STATES.items()}
# Contiguous US bounding box: stations only exist in the lower 48.
LAT_RANGE, LNG_RANGE = (24.0, 50.0), (-125.5, -66.0)


class LocationError(ValueError):
    """The input could not be turned into a usable US location."""


def _in_us(lat, lng):
    return LAT_RANGE[0] <= lat <= LAT_RANGE[1] and LNG_RANGE[0] <= lng <= LNG_RANGE[1]


def _city_state(text):
    """Parse 'City, ST' / 'City, State Name'. Returns (city, abbr) or None."""
    if "," not in text:
        return None
    city, _, state = text.rpartition(",")
    city, state = city.strip(), state.strip()
    abbr = state.upper() if state.upper() in fuel_data.US_STATES \
        else STATE_NAME_TO_ABBR.get(state.lower())
    return (city, abbr) if city and abbr else None


def resolve(text):
    """Return (lat, lng, label, api_calls)."""
    text = (text or "").strip()
    if not text:
        raise LocationError("Location is empty.")

    m = LAT_LNG.match(text)
    if m:
        lat, lng = float(m.group(1)), float(m.group(2))
        if not _in_us(lat, lng):
            raise LocationError(f"'{text}' is outside the contiguous USA.")
        return lat, lng, f"{lat:.4f},{lng:.4f}", 0

    parsed = _city_state(text)
    if parsed:
        city, abbr = parsed
        hit = (FuelStation.objects
               .filter(city__iexact=city, state=abbr, latitude__isnull=False)
               .values("latitude", "longitude").first())
        if hit:
            return hit["latitude"], hit["longitude"], f"{city.title()}, {abbr}", 0

    try:
        found = ors.geocode(text)
    except ors.ORSError as exc:
        raise LocationError(str(exc)) from exc
    if not found:
        raise LocationError(f"Could not find '{text}'. Try 'City, ST' or 'lat,lng'.")
    lat, lng, label, calls = found
    if not _in_us(lat, lng):
        raise LocationError(f"'{text}' is outside the contiguous USA.")
    return lat, lng, label, calls
