from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase

from ms_distance.models import FuelStation
from ms_distance.services import RouteStation, plan_fuel_stops


class FuelPlannerTests(TestCase):
    def station(self, number, price):
        return FuelStation.objects.create(opis_truckstop_id=str(number), name=f"Station {number}", address="Highway", city="Example", state="TX", retail_price=Decimal(str(price)), latitude=30 + number, longitude=-90)

    @patch("ms_distance.services.stations_near_route")
    def test_short_trip_uses_only_origin_station(self, nearby):
        origin = self.station(1, "3.000")
        nearby.return_value = [RouteStation(origin, 0, 0)]
        result = plan_fuel_stops({"coordinates": [[0, 0], [0, 1]]})
        self.assertLess(result["distance_miles"], 100)
        self.assertEqual(result["estimated_gallons"], round(result["distance_miles"] / 10, 2))
        self.assertEqual(len(result["stops"]), 0)
        self.assertGreater(result["starting_fuel_cost_usd"], 0)

    @patch("ms_distance.services.stations_near_route")
    def test_short_trip_without_origin_station_still_returns_a_plan(self, nearby):
        self.station(1, "3.000")
        nearby.return_value = []
        result = plan_fuel_stops({"coordinates": [[0, 0], [0, 1]]})
        self.assertEqual(len(result["stops"]), 0)
        self.assertGreater(result["total_cost_usd"], 0)

    @patch("ms_distance.services.stations_near_route")
    def test_long_trip_never_has_uncovered_segment(self, nearby):
        origin, middle, cheap = self.station(1, "3.000"), self.station(2, "4.000"), self.station(3, "2.000")
        nearby.return_value = [RouteStation(origin, 0, 0), RouteStation(middle, 450, 0), RouteStation(cheap, 850, 0)]
        result = plan_fuel_stops({"coordinates": [[0, 0], [0, 13.1]]})
        positions = [0] + [stop["distance_from_start_miles"] for stop in result["stops"]] + [result["distance_miles"]]
        self.assertTrue(all(right - left <= 500.1 for left, right in zip(positions, positions[1:])))
        self.assertEqual(result["estimated_gallons"], round(result["distance_miles"] / 10, 2))
        self.assertGreater(result["total_cost_usd"], 0)
