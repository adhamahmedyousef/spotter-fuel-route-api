import csv
import io
import urllib.request
import zipfile
from pathlib import Path

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Download and prepare a local US city/state centroid lookup from GeoNames."
    url = "https://download.geonames.org/export/dump/US.zip"

    def handle(self, *args, **options):
        self.stdout.write("Downloading US city data from GeoNames...")
        with urllib.request.urlopen(self.url, timeout=60) as response:
            archive = response.read()
        rows = {}
        with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
            with bundle.open("US.txt") as raw:
                for line in io.TextIOWrapper(raw, encoding="utf-8"):
                    fields = line.rstrip("\n").split("\t")
                    if len(fields) < 15 or fields[6] != "P" or not fields[10]:
                        continue
                    key = (fields[1].strip().lower(), fields[10].strip().upper())
                    population = int(fields[14] or 0)
                    if key not in rows or population > rows[key][0]:
                        rows[key] = (population, fields[4], fields[5])
        output = Path("ms_distance/data/us_cities.tsv")
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("w", newline="", encoding="utf-8") as target:
            writer = csv.writer(target, delimiter="\t")
            writer.writerow(["city", "state", "latitude", "longitude"])
            for (city, state), (_, latitude, longitude) in sorted(rows.items()):
                writer.writerow([city, state, latitude, longitude])
        self.stdout.write(self.style.SUCCESS(f"Wrote {len(rows)} city centroids to {output}."))
