from django.shortcuts import render
from drf_spectacular.utils import OpenApiExample, extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import TripPlanRequestSerializer
from .services import MILES_PER_GALLON, MAX_RANGE_MILES, OpenRouteServiceClient, RouteProviderError, plan_fuel_stops


class TripPlanView(APIView):
    @extend_schema(request=TripPlanRequestSerializer, responses={200: dict}, examples=[OpenApiExample("New York to Chicago", value={"start": "New York, NY", "finish": "Chicago, IL"}, request_only=True)])
    def post(self, request):
        serializer = TripPlanRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            client = OpenRouteServiceClient()
            start = client.geocode(serializer.validated_data["start"])
            finish = client.geocode(serializer.validated_data["finish"])
            route = client.route(start, finish)
            fuel = plan_fuel_stops(route["geometry"])
        except RouteProviderError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({"start": start, "finish": finish, "route": {"distance_miles": fuel["distance_miles"], "duration_minutes": round(route["summary"]["duration"] / 60, 1), "geometry": route["geometry"]}, "fuel": {"mpg": MILES_PER_GALLON, "tank_range_miles": MAX_RANGE_MILES, "estimated_gallons": fuel["estimated_gallons"], "starting_fuel_cost_usd": fuel["starting_fuel_cost_usd"], "total_cost_usd": fuel["total_cost_usd"]}, "stops": fuel["stops"]})


def demo_map(request):
    return render(request, "ms_distance/demo.html")
