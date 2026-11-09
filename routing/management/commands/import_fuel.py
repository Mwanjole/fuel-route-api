"""Clean the OPIS CSV and load it into the FuelStation table.

Safe to re-run: stations are upserted by OPIS id. Run it again after
`geocode_cities` finishes to attach coordinates.
"""
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from routing.models import FuelStation
from routing.services import fuel_data


class Command(BaseCommand):
    help = "Import cleaned fuel stations (US only, one row per station, lowest price)."

    def add_arguments(self, parser):
        parser.add_argument("--csv", default=str(settings.FUEL_DATA_CSV))
        parser.add_argument("--clear", action="store_true",
                            help="Delete all existing stations first.")

    @transaction.atomic
    def handle(self, *args, **opts):
        df = fuel_data.load_raw(opts["csv"])
        stations, stats = fuel_data.clean_stations(df)
        geo = fuel_data.read_geocode_cache(settings.GEOCODE_CACHE_CSV)

        if opts["clear"]:
            FuelStation.objects.all().delete()

        objs, with_coords = [], 0
        for r in stations:
            g = geo.get((r["city"], r["state"]))
            lat = lng = None
            if g and g["status"] == "ok":
                lat, lng = float(g["lat"]), float(g["lng"])
                with_coords += 1
            objs.append(FuelStation(
                opis_id=r["opis_id"], name=r["name"][:200], address=r["address"][:200],
                city=r["city"][:100], state=r["state"], rack_id=r["rack_id"],
                price=fuel_data.to_decimal(r["price"]), latitude=lat, longitude=lng,
            ))

        FuelStation.objects.bulk_create(
            objs, batch_size=500, update_conflicts=True, unique_fields=["opis_id"],
            update_fields=["name", "address", "city", "state", "rack_id", "price",
                           "latitude", "longitude"],
        )

        self.stdout.write(f"Rows read:            {stats['rows_read']}")
        self.stdout.write(f"Non-US rows dropped:  {stats['non_us_dropped']}")
        self.stdout.write(f"Duplicates collapsed: {stats['duplicates_collapsed']}")
        self.stdout.write(f"Stations imported:    {stats['unique_stations']}")
        self.stdout.write(f"  with coordinates:   {with_coords}")
        self.stdout.write(f"  without:            {stats['unique_stations'] - with_coords}")
        if with_coords == 0:
            self.stdout.write(self.style.WARNING(
                "No coordinates yet. Run `python manage.py geocode_cities`, then re-run this command."))
        else:
            self.stdout.write(self.style.SUCCESS("Import complete."))
