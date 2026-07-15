from django.db import models


class FuelStation(models.Model):
    opis_truckstop_id = models.CharField(max_length=32, db_index=True)
    name = models.CharField(max_length=255)
    address = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=120)
    state = models.CharField(max_length=8, db_index=True)
    rack_id = models.CharField(max_length=32, blank=True)
    retail_price = models.DecimalField(max_digits=6, decimal_places=3)
    latitude = models.FloatField(null=True, blank=True, db_index=True)
    longitude = models.FloatField(null=True, blank=True, db_index=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["opis_truckstop_id", "name", "address", "retail_price"], name="unique_price_observation")]
        indexes = [models.Index(fields=["latitude", "longitude"], name="ms_distance_lat_lon_idx")]

    def __str__(self):
        return f"{self.name} ({self.city}, {self.state})"
