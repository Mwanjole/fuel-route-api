from io import StringIO
from unittest import mock

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase

from routing.models import FuelStation
from routing.test_api import straight_route


class RouteGapsTests(TestCase):
    def test_reports_longest_gap(self):
        cache.clear()
        FuelStation.objects.create(opis_id=1, name="A", city="Alpha", state="OK", price="3.0",
                                   latitude=35.0, longitude=-105.0)
        FuelStation.objects.create(opis_id=2, name="B", city="Beta", state="AR", price="3.0",
                                   latitude=35.0, longitude=-90.6)
        FuelStation.objects.create(opis_id=3, name="M", city="Mid", state="OK", price="3.0",
                                   latitude=35.0, longitude=-98.0)
        out = StringIO()
        with mock.patch("routing.management.commands.route_gaps.ors.get_route",
                        return_value=straight_route()):
            call_command("route_gaps", "Alpha, OK", "Beta, AR", stdout=out)
        text = out.getvalue()
        self.assertIn("3 stations", text)
        self.assertIn("Longest gaps", text)
