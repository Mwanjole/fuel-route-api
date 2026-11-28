from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings

from routing.models import FuelStation
from routing.services import locations, ors


def fake_directions(status=200):
    resp = mock.Mock(status_code=status, text="err")
    resp.json.return_value = {"features": [{
        "geometry": {"coordinates": [[-96.8, 32.8], [-95.0, 35.0], [-87.6, 41.9]]},
        "properties": {"summary": {"distance": 1609344.0, "duration": 36000.0}},
    }]}
    return resp


@override_settings(ORS_API_KEY="test-key")
class RouteTests(TestCase):
    def setUp(self):
        cache.clear()

    @mock.patch("routing.services.ors.requests.post")
    def test_one_call_then_cached(self, post):
        post.return_value = fake_directions()
        a = ors.get_route((32.8, -96.8), (41.9, -87.6))
        b = ors.get_route((32.8, -96.8), (41.9, -87.6))
        self.assertEqual(post.call_count, 1)
        self.assertEqual((a["api_calls"], b["api_calls"]), (1, 0))
        self.assertAlmostEqual(a["distance_miles"], 1000.0, places=1)
        self.assertEqual(a["points"][0], (32.8, -96.8))      # (lat, lng) order
        self.assertIn("api.heigit.org/openrouteservice/v2/directions", post.call_args.args[0])
        sent = post.call_args.kwargs["json"]["coordinates"]
        self.assertEqual(sent[0], [-96.8, 32.8])             # ORS wants [lng, lat]

    @mock.patch("routing.services.ors.requests.post")
    def test_api_error_raises(self, post):
        post.return_value = fake_directions(status=403)
        with self.assertRaises(ors.ORSError):
            ors.get_route((32.8, -96.8), (41.9, -87.6))

    @override_settings(ORS_API_KEY="")
    def test_missing_key(self):
        with self.assertRaises(ors.ORSError):
            ors.get_route((32.8, -96.8), (41.9, -87.6))


class LocationTests(TestCase):
    def setUp(self):
        cache.clear()
        FuelStation.objects.create(opis_id=1, name="X", city="Dallas", state="TX",
                                   price="3.500", latitude=32.78, longitude=-96.8)

    @mock.patch("routing.services.ors.requests.get")
    def test_lat_lng_and_city_cost_no_api_calls(self, get):
        self.assertEqual(locations.resolve("32.5, -96.1")[3], 0)
        for text in ("Dallas, TX", "dallas, texas"):
            lat, lng, label, calls = locations.resolve(text)
            self.assertEqual((lat, lng, calls), (32.78, -96.8, 0))
        get.assert_not_called()

    def test_outside_us_rejected(self):
        with self.assertRaises(locations.LocationError):
            locations.resolve("51.5, -0.12")   # London
        with self.assertRaises(locations.LocationError):
            locations.resolve("")

    @override_settings(ORS_API_KEY="k")
    @mock.patch("routing.services.ors.requests.get")
    def test_address_falls_back_to_geocoder(self, get):
        resp = mock.Mock(status_code=200)
        resp.json.return_value = {"features": [{"geometry": {"coordinates": [-87.6, 41.9]},
                                                "properties": {"label": "Chicago, IL, USA"}}]}
        get.return_value = resp
        lat, lng, label, calls = locations.resolve("233 S Wacker Dr, Chicago")
        self.assertEqual((lat, lng, calls), (41.9, -87.6, 1))
        self.assertIn("api.heigit.org/pelias/v1/search", get.call_args.args[0])
