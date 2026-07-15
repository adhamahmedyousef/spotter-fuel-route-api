import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from ms_distance.models import FuelStation


def normalize(value):
    return " ".join((value or "").strip().lower().split())


def load_centroids(path):
    locations = {}
    with Path(path).open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source, delimiter="\t"):
            locations[(normalize(row["city"]), row["state"].strip().upper())] = (float(row["latitude"]), float(row["longitude"]))
    return locations


class Command(BaseCommand):
    help = "Import the supplied OPIS fuel-price CSV into the local database."

    def add_arguments(self, parser):
        parser.add_argument("csv_path")
        parser.add_argument("--centroids", default="ms_distance/data/us_cities.tsv")

    def handle(self, *args, **options):
        csv_path, centroid_path = Path(options["csv_path"]), Path(options["centroids"])
        if not csv_path.exists():
            raise CommandError(f"CSV not found: {csv_path}")
        if not centroid_path.exists():
            raise CommandError("City centroids are missing. Run download_us_city_centroids first.")
        centroids = load_centroids(centroid_path)
        created = skipped = no_location = 0
        with csv_path.open(encoding="utf-8-sig", newline="") as source:
            for row in csv.DictReader(source):
                try:
                    price = Decimal(row["Retail Price"])
                except (InvalidOperation, KeyError):
                    skipped += 1
                    continue
                city, state = row.get("City", ""), row.get("State", "").upper()
                latitude, longitude = centroids.get((normalize(city), state), (None, None))
                if latitude is None:
                    no_location += 1
                _, was_created = FuelStation.objects.get_or_create(
                    opis_truckstop_id=row.get("OPIS Truckstop ID", ""), name=row.get("Truckstop Name", ""), address=row.get("Address", ""), retail_price=price,
                    defaults={"city": city, "state": state, "rack_id": row.get("Rack ID", ""), "latitude": latitude, "longitude": longitude},
                )
                created += was_created
        self.stdout.write(self.style.SUCCESS(f"Imported {created} stations; skipped {skipped}; {no_location} had no city centroid."))
