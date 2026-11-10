"""Try the full pipeline in the terminal:
    python manage.py plan_route "Dallas, TX" "Los Angeles, CA"
"""
import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from routing.services import locations, optimizer, ors, route_match


class Command(BaseCommand):
    help = "Route + cheapest fuel stops + total fuel cost."

    def add_arguments(self, parser):
        parser.add_argument("start")
        parser.add_argument("finish")

    def handle(self, *args, **opts):
        t0 = time.time()
        try:
            s = locations.resolve(opts["start"])
            f = locations.resolve(opts["finish"])
            route = ors.get_route(s[:2], f[:2])
            t1 = time.time()
            stations = route_match.stations_along_route(route["points"], route["distance_miles"])
            t2 = time.time()
            plan = optimizer.plan_stops(stations, route["distance_miles"],
                                        settings.VEHICLE_RANGE_MILES, settings.VEHICLE_MPG)
        except (locations.LocationError, ors.ORSError, optimizer.NoFeasibleRoute) as exc:
            raise CommandError(str(exc))
        t3 = time.time()

        self.stdout.write(f"{s[2]} -> {f[2]}: {route['distance_miles']:.1f} miles")
        self.stdout.write(f"{len(stations)} stations within {settings.ROUTE_CORRIDOR_MILES} mi of the route\n")
        for i, stop in enumerate(plan["stops"], 1):
            self.stdout.write(f"  {i}. mile {stop['mile']:7.1f}  {stop['name'][:32]:32} "
                              f"{stop['city']}, {stop['state']}  ${stop['price']:.3f}/gal  "
                              f"{stop['gallons']:6.1f} gal = ${stop['cost']:.2f}")
        self.stdout.write(f"\nGallons purchased: {plan['gallons_purchased']}  "
                          f"(trip needs {plan['gallons_needed']} gal; first tank assumed full)")
        self.stdout.write(self.style.SUCCESS(f"Total fuel cost: ${plan['total_cost']:.2f}"))
        self.stdout.write(f"Timing: route {t1 - t0:.2f}s | matching {t2 - t1:.3f}s | optimizer {t3 - t2:.3f}s")
