"""Quick check that your ORS key works:  python manage.py try_route "Dallas, TX" "Chicago, IL" """
import time

from django.core.management.base import BaseCommand, CommandError

from routing.services import locations, ors


class Command(BaseCommand):
    help = "Resolve two locations and fetch the route (prints distance and API-call count)."

    def add_arguments(self, parser):
        parser.add_argument("start")
        parser.add_argument("finish")

    def handle(self, *args, **opts):
        try:
            tg = time.time()
            s_lat, s_lng, s_label, c1 = locations.resolve(opts["start"])
            f_lat, f_lng, f_label, c2 = locations.resolve(opts["finish"])
            geocode_secs = time.time() - tg
            t0 = time.time()
            route = ors.get_route((s_lat, s_lng), (f_lat, f_lng))
            elapsed = time.time() - t0
            again = ors.get_route((s_lat, s_lng), (f_lat, f_lng))
        except (locations.LocationError, ors.ORSError) as exc:
            raise CommandError(str(exc))

        self.stdout.write(f"Start:    {s_label} ({s_lat:.4f}, {s_lng:.4f})")
        self.stdout.write(f"Finish:   {f_label} ({f_lat:.4f}, {f_lng:.4f})")
        self.stdout.write(f"Distance: {route['distance_miles']:.1f} miles "
                          f"(~{route['duration_hours']:.1f} h driving)")
        self.stdout.write(f"Geometry: {len(route['points'])} points")
        self.stdout.write(f"Geocoding:  {geocode_secs:.2f}s ({c1 + c2} API call(s))")
        self.stdout.write(f"Route call: {elapsed:.2f}s, ORS calls={route['api_calls']} "
                          f"(+{c1 + c2} for geocoding)")
        self.stdout.write(f"Same route again: ORS calls={again['api_calls']} (cached)")
        self.stdout.write(self.style.SUCCESS("ORS is working."))
