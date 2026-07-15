from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        migrations.CreateModel(
            name="FuelStation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("opis_truckstop_id", models.CharField(db_index=True, max_length=32)),
                ("name", models.CharField(max_length=255)),
                ("address", models.CharField(blank=True, max_length=255)),
                ("city", models.CharField(max_length=120)),
                ("state", models.CharField(db_index=True, max_length=8)),
                ("rack_id", models.CharField(blank=True, max_length=32)),
                ("retail_price", models.DecimalField(decimal_places=3, max_digits=6)),
                ("latitude", models.FloatField(blank=True, db_index=True, null=True)),
                ("longitude", models.FloatField(blank=True, db_index=True, null=True)),
            ],
            options={"indexes": [models.Index(fields=["latitude", "longitude"], name="ms_distance_lat_lon_idx")]},
        ),
        migrations.AddConstraint(model_name="fuelstation", constraint=models.UniqueConstraint(fields=("opis_truckstop_id", "name", "address", "retail_price"), name="unique_price_observation")),
    ]
