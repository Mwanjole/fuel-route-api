from unittest import mock

from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from routing.models import FuelStation
from routing.services import optimizer, ors


def straight_route(distance_miles=1000.0):
    """West->east line at lat 35 (about 1000 road miles over ~14.5 degrees)."""
    pts = [(35.0, -105.0 + i * 0.01) for i in range(1451)]
    return {"points": pts, "distance_miles": distance_miles, "duration_hours": 15.0, "api_calls": 1}


class ApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        for i, (lng, price) in enumerate([(-100.0, "3.400"), (-96.0, "3.100"),
                                          (-92.0, "3.600"), (-90.5, "3.000")], start=1):
            FuelStation.objects.create(opis_id=i, name=f"STOP{i}", city="Town", state="OK",
                                       price=price, latitude=35.01, longitude=lng)
        patcher = mock.patch("routing.services.trip.ors.get_route", return_value=straight_route())
        self.get_route = patcher.start()
        self.addCleanup(patcher.stop)
        FuelStation.objects.create(opis_id=50, name="A", city="Alpha", state="OK", price="3.0",
                                   latitude=35.0, longitude=-105.0)
        FuelStation.objects.create(opis_id=51, name="B", city="Beta", state="AR", price="3.0",
                                   latitude=35.0, longitude=-90.6)

    def test_success_shape(self):
        r = self.client.post("/api/route/", {"start": "Alpha, OK", "finish": "Beta, AR"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        d = r.json()
        self.assertEqual(d["route"]["distance_miles"], 1000.0)
        self.assertEqual(d["route"]["geometry"]["geometry"]["type"], "LineString")
        self.assertGreater(len(d["fuel_stops"]), 0)
        self.assertEqual(d["meta"]["ors_api_calls"], 1)       # city names resolve locally
        total = d["summary"]["total_fuel_cost"]
        parts = sum(s["cost"] for s in d["fuel_stops"]) + d["initial_fill"]["cost"]
        self.assertAlmostEqual(total, parts, places=1)
        # every gallon of the 1000-mile trip is paid for: 100 gallons
        self.assertAlmostEqual(d["summary"]["gallons_purchased"], 100.0, places=0)

    def test_free_first_tank_option(self):
        r = self.client.get("/api/route/", {"start": "Alpha, OK", "finish": "Beta, AR",
                                            "charge_initial_tank": "false"})
        d = r.json()
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(d["initial_fill"])
        self.assertAlmostEqual(d["summary"]["gallons_purchased"], 50.0, places=0)

    def test_second_identical_request_is_cached(self):
        body = {"start": "Alpha, OK", "finish": "Beta, AR"}
        self.client.post("/api/route/", body, format="json")
        d = self.client.post("/api/route/", body, format="json").json()
        self.assertTrue(d["meta"]["cached"])
        self.assertEqual(d["meta"]["ors_api_calls"], 0)
        self.assertEqual(self.get_route.call_count, 1)

    def test_validation_and_errors(self):
        self.assertEqual(self.client.post("/api/route/", {"start": "x"}, format="json").status_code, 400)
        r = self.client.post("/api/route/", {"start": "51.5, -0.12", "finish": "Beta, AR"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("error", r.json())

    def test_no_stations_gap_returns_422(self):
        FuelStation.objects.filter(opis_id__in=[1, 2, 3, 4]).delete()
        r = self.client.post("/api/route/", {"start": "Alpha, OK", "finish": "Beta, AR"}, format="json")
        self.assertEqual(r.status_code, 422)

    def test_routing_service_failure_returns_502(self):
        self.get_route.side_effect = ors.ORSError("boom")
        r = self.client.post("/api/route/", {"start": "Alpha, OK", "finish": "Beta, AR"}, format="json")
        self.assertEqual(r.status_code, 502)

    def test_map_page_renders(self):
        r = self.client.get("/map/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "leaflet")
