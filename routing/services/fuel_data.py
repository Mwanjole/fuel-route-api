"""Shared helpers for reading and cleaning the OPIS fuel price CSV."""
import csv
import re
from decimal import Decimal

# Lower-48 states: the only US states present in the source data.
US_STATES = {
    "AL": "Alabama", "AR": "Arkansas", "AZ": "Arizona", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida",
    "GA": "Georgia", "IA": "Iowa", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "MA": "Massachusetts", "MD": "Maryland", "ME": "Maine", "MI": "Michigan",
    "MN": "Minnesota", "MO": "Missouri", "MS": "Mississippi", "MT": "Montana",
    "NC": "North Carolina", "ND": "North Dakota", "NE": "Nebraska",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NV": "Nevada", "NY": "New York", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island",
    "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee",
    "TX": "Texas", "UT": "Utah", "VA": "Virginia", "VT": "Vermont",
    "WA": "Washington", "WI": "Wisconsin", "WV": "West Virginia",
    "WY": "Wyoming",
}

COLUMNS = {
    "OPIS Truckstop ID": "opis_id",
    "Truckstop Name": "name",
    "Address": "address",
    "City": "city",
    "State": "state",
    "Rack ID": "rack_id",
    "Retail Price": "price",
}


def _clean_text(value):
    return re.sub(r"\s+", " ", (value or "").strip())


def load_raw(path):
    """Read the CSV into a list of dicts with friendly keys and trimmed text."""
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for raw in csv.DictReader(fh):
            row = {new: raw[old] for old, new in COLUMNS.items()}
            for key in ("name", "address", "city", "state"):
                row[key] = _clean_text(row[key])
            row["state"] = row["state"].upper()
            row["opis_id"] = int(row["opis_id"])
            row["rack_id"] = int(row["rack_id"])
            row["price"] = float(row["price"])
            rows.append(row)
    return rows


def clean_stations(rows):
    """Return (stations, stats).

    - drops non-US rows (Canadian provinces etc.)
    - collapses duplicate OPIS ids, keeping the LOWEST price for each station
    """
    stats = {"rows_read": len(rows)}
    us = [r for r in rows if r["state"] in US_STATES]
    stats["non_us_dropped"] = len(rows) - len(us)

    best = {}
    for r in us:
        current = best.get(r["opis_id"])
        if current is None or r["price"] < current["price"]:
            best[r["opis_id"]] = r
    stations = sorted(best.values(), key=lambda r: r["opis_id"])
    stats["duplicates_collapsed"] = len(us) - len(stations)
    stats["unique_stations"] = len(stations)
    return stations, stats


def unique_cities(stations):
    """Sorted list of unique (city, state) pairs that need geocoding."""
    return sorted({(r["city"], r["state"]) for r in stations})


def read_geocode_cache(path):
    """Load the geocode CSV into {(city, state): row dict}. Missing file -> {}."""
    cache = {}
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                cache[(row["city"], row["state"])] = row
    except FileNotFoundError:
        pass
    return cache


def to_decimal(value):
    return Decimal(str(round(float(value), 3)))
