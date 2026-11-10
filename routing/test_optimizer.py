from django.test import SimpleTestCase, TestCase

from routing.models import FuelStation
from routing.services import optimizer, route_match


def st(mile, price, name=None):
    return {"mile": float(mile), "price": float(price), "name": name or f"S{mile}"}


class OptimizerTests(SimpleTestCase):
    def test_short_trip_needs_no_stops(self):
        r = optimizer.plan_stops([st(100, 3.0)], total_miles=400)
        self.assertEqual(r["stops"], [])
        self.assertEqual(r["total_cost"], 0)

    def test_buys_just_enough_when_destination_in_range(self):
        # Start full (free). 700 mi trip: must refuel once; cheap station at mile 400.
        r = optimizer.plan_stops([st(200, 4.0), st(400, 3.0)], total_miles=700)
        self.assertEqual([s["name"] for s in r["stops"]], ["S400"])
        # at mile 400 fuel left = 100 mi; need 300 more -> 200 mi = 20 gal @ 3.00
        self.assertEqual(r["stops"][0]["gallons"], 20.0)
        self.assertEqual(r["total_cost"], 60.0)

    def test_chooses_cheapest_reachable_station(self):
        r = optimizer.plan_stops([st(100, 5.0), st(300, 3.2), st(450, 4.0)], total_miles=900)
        self.assertEqual(r["stops"][0]["name"], "S300")

    def test_multiple_stops_on_long_trip(self):
        stations = [st(m, 3.5) for m in range(300, 2000, 300)]
        r = optimizer.plan_stops(stations, total_miles=2000)
        self.assertGreaterEqual(len(r["stops"]), 3)
        # never more than 500 miles between fuel-ups (or start/finish)
        marks = [0] + [s["mile"] for s in r["stops"]] + [2000]
        self.assertTrue(all(b - a <= 500 + 1e-6 for a, b in zip(marks, marks[1:])))
        # every mile driven beyond the free initial tank is paid for
        self.assertAlmostEqual(r["gallons_purchased"], (2000 - 500) / 10, places=1)

    def test_cheaper_station_ahead_means_buy_only_what_is_needed(self):
        # Expensive station at 450, much cheaper at 600: only top up enough to reach 600.
        r = optimizer.plan_stops([st(450, 4.5), st(600, 3.0)], total_miles=1000)
        first = r["stops"][0]
        self.assertEqual(first["name"], "S450")
        self.assertAlmostEqual(first["gallons"], 10.0, places=1)   # 100 mi to reach mile 600

    def test_gap_longer_than_range_raises(self):
        with self.assertRaises(optimizer.NoFeasibleRoute):
            optimizer.plan_stops([st(100, 3.0), st(900, 3.0)], total_miles=1400)


class RouteMatchTests(TestCase):
    def setUp(self):
        # straight east-west route at lat 35 from -100 to -90 (~ 570 mi)
        self.points = [(35.0, -100.0 + i * 0.01) for i in range(1001)]
        mk = lambda i, lat, lng, price: FuelStation.objects.create(
            opis_id=i, name=f"S{i}", city="X", state="OK", price=price,
            latitude=lat, longitude=lng)
        mk(1, 35.02, -97.0, "3.100")     # ~1.4 mi from route -> match
        mk(2, 35.40, -95.0, "2.500")     # ~28 mi off -> excluded
        mk(3, 35.00, -92.0, "3.300")     # on route
        FuelStation.objects.create(opis_id=4, name="no coords", city="X", state="OK", price="1.0")

    def test_matches_only_nearby_stations_in_route_order(self):
        total = route_match.cumulative_miles(self.points)[-1]
        found = route_match.stations_along_route(self.points, total)
        self.assertEqual([s["opis_id"] for s in found], [1, 3])
        self.assertLess(found[0]["mile"], found[1]["mile"])
        self.assertAlmostEqual(found[0]["mile"], 3.0 / 10.0 * total, delta=3)
        self.assertLess(found[0]["off_route"], 2.0)
