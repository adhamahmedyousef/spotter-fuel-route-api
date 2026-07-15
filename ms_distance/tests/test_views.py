from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient


class TripPlanViewTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_same_location_is_rejected(self):
        response = self.client.post("/api/v1/trips/plan/", {"start": "Chicago, IL", "finish": "Chicago, IL"}, format="json")
        self.assertEqual(response.status_code, 400)

    @patch("ms_distance.views.plan_fuel_stops")
    @patch("ms_distance.views.OpenRouteServiceClient")
    def test_successful_request_returns_route_and_fuel(self, client_class, fuel_plan):
        client = client_class.return_value
        client.geocode.side_effect = [{"label": "New York, NY", "latitude": 40.7, "longitude": -74}, {"label": "Chicago, IL", "latitude": 41.8, "longitude": -87.6}]
        client.route.return_value = {"geometry": {"type": "LineString", "coordinates": [[-74, 40.7], [-87.6, 41.8]]}, "summary": {"duration": 3600}}
        fuel_plan.return_value = {"distance_miles": 790, "estimated_gallons": 79, "starting_fuel_cost_usd": 150, "total_cost_usd": 250, "stops": []}
        response = self.client.post("/api/v1/trips/plan/", {"start": "New York, NY", "finish": "Chicago, IL"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["fuel"]["estimated_gallons"], 79)
        self.assertEqual(response.data["route"]["geometry"]["type"], "LineString")
