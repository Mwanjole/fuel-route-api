from django.test import TestCase

from routing.services import fuel_data


def sample_rows():
    def row(opis_id, name, city, state, price):
        return dict(opis_id=opis_id, name=name, address="I-75", city=city,
                    state=state, rack_id=1, price=price)
    return [
        # duplicate id, different prices -> keep lowest
        row(105, "TA SAGINAW", "Bridgeport", "MI", 3.429),
        row(105, "TA SAGINAW", "Bridgeport", "MI", 3.269),
        # Canadian row -> dropped
        row(1, "PETRO-CANADA", "Calgary", "AB", 4.1),
        row(2, "PILOT", "Gila Bend", "AZ", 3.899),
    ]


class CleanStationsTests(TestCase):
    def test_drops_non_us_and_keeps_lowest_price(self):
        stations, stats = fuel_data.clean_stations(sample_rows())
        self.assertEqual(stats["rows_read"], 4)
        self.assertEqual(stats["non_us_dropped"], 1)
        self.assertEqual(stats["duplicates_collapsed"], 1)
        self.assertEqual(stats["unique_stations"], 2)
        saginaw = next(s for s in stations if s["opis_id"] == 105)
        self.assertEqual(saginaw["price"], 3.269)

    def test_unique_cities(self):
        stations, _ = fuel_data.clean_stations(sample_rows())
        self.assertEqual(fuel_data.unique_cities(stations),
                         [("Bridgeport", "MI"), ("Gila Bend", "AZ")])
