"""Geocode each unique US city/state in the fuel data ONCE, offline.

Results are appended to data/geocoded_cities.csv after every lookup, so the
command is resumable: stop it any time (Ctrl+C) and run it again to continue.
Commit the finished CSV to the repo so nobody has to re-run this.

Uses OpenStreetMap Nominatim (free). Its usage policy allows at most 1 request
per second and requires an identifying User-Agent.
"""
import csv
import os
import time

import requests
from django.conf import settings
from django.core.management.base import BaseCommand

from routing.services import fuel_data

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
FIELDS = ["city", "state", "lat", "lng", "status"]
# Sanity box for the contiguous US, to reject geocoder results in other countries.
LAT_RANGE, LNG_RANGE = (24.0, 50.0), (-125.5, -66.0)


def in_us_box(lat, lng):
    return LAT_RANGE[0] <= lat <= LAT_RANGE[1] and LNG_RANGE[0] <= lng <= LNG_RANGE[1]


class Command(BaseCommand):
    help = "Geocode unique city/state pairs from the fuel CSV (resumable)."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=0,
                            help="Only geocode this many NEW cities (handy for a quick test).")
        parser.add_argument("--retry-failed", action="store_true",
                            help="Retry cities previously recorded as not_found.")
        parser.add_argument("--delay", type=float, default=1.1,
                            help="Seconds between requests (Nominatim requires >= 1).")
        parser.add_argument("--user-agent",
                            default=os.environ.get("NOMINATIM_USER_AGENT",
                                                   "fuelroute-assessment/1.0 (django backend assessment)"))

    # -- lookup ---------------------------------------------------------
    def lookup(self, session, city, state_abbr):
        """Return (lat, lng) or None. Raises requests.RequestException on network errors."""
        state_name = fuel_data.US_STATES[state_abbr]
        attempts = [
            {"city": city, "state": state_name, "country": "United States"},  # structured
            {"q": f"{city}, {state_name}, USA"},                              # free text
        ]
        for params in attempts:
            resp = session.get(NOMINATIM_URL, params={**params, "format": "jsonv2",
                               "limit": 1, "countrycodes": "us"}, timeout=20)
            resp.raise_for_status()
            data = resp.json()
            time.sleep(self.delay)
            if data:
                lat, lng = float(data[0]["lat"]), float(data[0]["lon"])
                if in_us_box(lat, lng):
                    return lat, lng
        return None

    # -- main -----------------------------------------------------------
    def handle(self, *args, **opts):
        self.delay = max(opts["delay"], 1.0)
        path = settings.GEOCODE_CACHE_CSV
        df = fuel_data.load_raw(settings.FUEL_DATA_CSV)
        stations, _ = fuel_data.clean_stations(df)
        wanted = fuel_data.unique_cities(stations)

        cache = fuel_data.read_geocode_cache(path)
        done = {k for k, r in cache.items()
                if r["status"] == "ok" or (r["status"] == "not_found" and not opts["retry_failed"])}
        todo = [c for c in wanted if c not in done]
        if opts["limit"]:
            todo = todo[: opts["limit"]]

        self.stdout.write(f"{len(wanted)} unique cities | {len(done)} already done | "
                          f"{len(todo)} to geocode now")
        if not todo:
            self.stdout.write(self.style.SUCCESS("Nothing to do."))
            return

        session = requests.Session()
        session.headers["User-Agent"] = opts["user_agent"]

        # Rewrite file without any not_found rows we're about to retry, then append.
        keep = [r for k, r in cache.items() if k in done or k not in todo]
        new_file = not path.exists()
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, FIELDS)
            w.writeheader()
            w.writerows(keep)

        found = missing = errors = 0
        start = time.time()
        try:
            with open(path, "a", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, FIELDS)
                for i, (city, state) in enumerate(todo, 1):
                    try:
                        result = self.lookup(session, city, state)
                    except requests.RequestException as exc:
                        errors += 1  # not written, so a re-run will try it again
                        self.stderr.write(f"  network error for {city}, {state}: {exc}")
                        time.sleep(5)
                        continue
                    if result:
                        w.writerow({"city": city, "state": state, "lat": result[0],
                                    "lng": result[1], "status": "ok"})
                        found += 1
                    else:
                        w.writerow({"city": city, "state": state, "lat": "", "lng": "",
                                    "status": "not_found"})
                        missing += 1
                    fh.flush()
                    if i % 25 == 0 or i == len(todo):
                        eta = (time.time() - start) / i * (len(todo) - i) / 60
                        self.stdout.write(f"  {i}/{len(todo)}  ok={found} not_found={missing} "
                                          f"errors={errors}  ETA ~{eta:.0f} min")
        except KeyboardInterrupt:
            self.stdout.write(self.style.WARNING("\nStopped. Progress saved; re-run to resume."))
            return

        self.stdout.write(self.style.SUCCESS(
            f"Done. ok={found} not_found={missing} errors={errors}. Saved to {path}"))
        if errors:
            self.stdout.write("Some lookups hit network errors; re-run the command to retry them.")
