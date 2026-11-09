from django.db import models


class FuelStation(models.Model):
    """One truck stop, de-duplicated by OPIS id, with a single retail price.

    Coordinates are city-level (the source data has no lat/lng), geocoded once
    by the `geocode_cities` command so no geocoding happens at request time.
    """

    opis_id = models.PositiveIntegerField(unique=True)
    name = models.CharField(max_length=200)
    address = models.CharField(max_length=200, blank=True)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=2)
    rack_id = models.PositiveIntegerField(null=True, blank=True)
    price = models.DecimalField(
        max_digits=6, decimal_places=3, help_text="Retail price, USD per gallon"
    )
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)

    class Meta:
        ordering = ["state", "city", "name"]
        indexes = [
            # Bounding-box prefilter used when matching stations to a route.
            models.Index(fields=["latitude", "longitude"], name="station_latlng_idx"),
            models.Index(fields=["state", "city"], name="station_city_idx"),
        ]

    def __str__(self):
        return f"{self.name} ({self.city}, {self.state}) ${self.price}"
