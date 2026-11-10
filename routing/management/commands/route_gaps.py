"""Diagnose "No fuel station within 500 miles" errors:
    python manage.py route_gaps "Start, ST" "Finish, ST"
Lists the longest stretches of the route with no fuel station nearby.
"""
import bisect

from django.core.management.base import BaseCommand, CommandError

from routing.services import locations, ors, route_match


class Command(BaseCommand):
    help = "Show the biggest gaps between fuel stations along a route."

    def add_arguments(self, parser):
        parser.add_argument("start")
        parser.add_argument("finish")
        parser.add_argument("--top", type=int, default=5)

    def handle(self, *args, **opts):
        try:
            s = locations.resolve(opts["start"])
            f = locations.resolve(opts["finish"])
            route = ors.get_route(s[:2], f[:2])
        except (locations.LocationError, ors.ORSError) as exc:
            raise CommandError(str(exc))

        total, points = route["distance_miles"], route["points"]
        marks = route_match.cumulative_miles(points, total)
        stations = route_match.stations_along_route(points, total)

        def where(mile):
            i = min(bisect.bisect_left(marks, mile), len(points) - 1)
            return f"({points[i][0]:.2f}, {points[i][1]:.2f})"

        miles = [0.0] + [st["mile"] for st in stations] + [total]
        gaps = sorted(((b - a, a, b) for a, b in zip(miles, miles[1:])), reverse=True)

        self.stdout.write(f"{s[2]} -> {f[2]}: {total:.0f} miles, {len(stations)} stations near the route")
        self.stdout.write(f"Longest gaps without a station (limit is 500):")
        for gap, a, b in gaps[: opts["top"]]:
            flag = "  <-- too long" if gap > 500 else ""
            self.stdout.write(f"  {gap:6.0f} mi   mile {a:6.0f} {where(a)}  ->  mile {b:6.0f} {where(b)}{flag}")
