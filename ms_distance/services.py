import hashlib
import math
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

import requests
from django.conf import settings
from django.core.cache import cache

from .models import FuelStation

MILES_PER_GALLON = 10.0
MAX_RANGE_MILES = 500.0
TANK_CAPACITY_GALLONS = 50.0
CORRIDOR_MILES = 25.0
EARTH_RADIUS_MILES = 3958.7613


class RouteProviderError(Exception):
    pass


def _cache_key(prefix, *parts):
    value = "|".join(str(item).strip().lower() for item in parts)
    return f"{prefix}:{hashlib.sha256(value.encode()).hexdigest()}"


def haversine_miles(a_lat, a_lon, b_lat, b_lon):
    lat1, lon1, lat2, lon2 = map(math.radians, [a_lat, a_lon, b_lat, b_lon])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return EARTH_RADIUS_MILES * 2 * math.asin(math.sqrt(h))


class OpenRouteServiceClient:
    base_url = "https://api.openrouteservice.org"

    def __init__(self, api_key=None, session=None):
        self.api_key = api_key if api_key is not None else settings.ORS_API_KEY
        self.session = session or requests.Session()

    def _headers(self):
        if not self.api_key:
            raise RouteProviderError("ORS_API_KEY is not configured.")
        return {"Authorization": self.api_key, "Accept": "application/json"}

    def geocode(self, text):
        key = _cache_key("geocode", text)
        if result := cache.get(key):
            return result
        try:
            response = self.session.get(f"{self.base_url}/geocode/search", params={"text": text, "boundary.country": "USA", "size": 1}, headers=self._headers(), timeout=10)
            response.raise_for_status()
            features = response.json().get("features", [])
        except requests.RequestException as exc:
            raise RouteProviderError("Unable to geocode the requested location.") from exc
        if not features:
            raise RouteProviderError("Location was not found in the United States.")
        feature = features[0]
        properties = feature.get("properties", {})
        country = properties.get("country_a") or properties.get("country")
        if country and country not in {"USA", "United States"}:
            raise RouteProviderError("Both locations must be within the United States.")
        longitude, latitude = feature["geometry"]["coordinates"]
        result = {"label": properties.get("label", text), "latitude": latitude, "longitude": longitude}
        cache.set(key, result, settings.ROUTE_CACHE_TIMEOUT_SECONDS)
        return result

    def route(self, start, finish):
        key = _cache_key("route", start["longitude"], start["latitude"], finish["longitude"], finish["latitude"])
        if result := cache.get(key):
            return result
        try:
            response = self.session.post(f"{self.base_url}/v2/directions/driving-car/geojson", json={"coordinates": [[start["longitude"], start["latitude"]], [finish["longitude"], finish["latitude"]]]}, headers={**self._headers(), "Accept": "application/geo+json", "Content-Type": "application/json"}, timeout=20)
            response.raise_for_status()
            feature = response.json()["features"][0]
            result = {"geometry": feature["geometry"], "summary": feature["properties"]["summary"]}
        except (requests.RequestException, KeyError, IndexError, TypeError) as exc:
            raise RouteProviderError("Unable to calculate a route at this time.") from exc
        cache.set(key, result, settings.ROUTE_CACHE_TIMEOUT_SECONDS)
        return result


@dataclass
class RouteStation:
    station: FuelStation
    route_mile: float
    distance_from_route: float


def _route_progress_points(coordinates):
    result, total, previous = [], 0.0, None
    for longitude, latitude in coordinates:
        if previous:
            total += haversine_miles(previous[1], previous[0], latitude, longitude)
        result.append((latitude, longitude, total))
        previous = (longitude, latitude)
    return result, total


def stations_near_route(geometry):
    coordinates = geometry["coordinates"]
    step = max(1, math.ceil(len(coordinates) / 220))
    sampled = coordinates[::step]
    if sampled[-1] != coordinates[-1]:
        sampled.append(coordinates[-1])
    points, _ = _route_progress_points(sampled)
    lats, lons = [item[1] for item in sampled], [item[0] for item in sampled]
    padding = CORRIDOR_MILES / 69
    queryset = FuelStation.objects.filter(latitude__isnull=False, longitude__isnull=False, latitude__gte=min(lats) - padding, latitude__lte=max(lats) + padding, longitude__gte=min(lons) - padding * 1.5, longitude__lte=max(lons) + padding * 1.5)
    candidates = []
    for station in queryset:
        distance, progress = min(((haversine_miles(station.latitude, station.longitude, lat, lon), mile) for lat, lon, mile in points), key=lambda item: item[0])
        if distance <= CORRIDOR_MILES:
            candidates.append(RouteStation(station, progress, distance))
    return sorted(candidates, key=lambda item: item.route_mile)


def _as_money(value):
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _stop(candidate, gallons, order):
    station = candidate.station
    cost = _as_money(gallons * float(station.retail_price))
    return {"order": order, "name": station.name, "address": station.address, "city": station.city, "state": station.state, "price_per_gallon": float(station.retail_price), "gallons_to_buy": round(gallons, 2), "estimated_cost": float(cost), "latitude": station.latitude, "longitude": station.longitude, "distance_from_start_miles": round(candidate.route_mile, 1)}


def _starting_price_reference(geometry, candidates):
    origin_options = [item for item in candidates if item.route_mile <= 50]
    if origin_options:
        return float(min(origin_options, key=lambda item: item.station.retail_price).station.retail_price)

    longitude, latitude = geometry["coordinates"][0]
    stations = FuelStation.objects.filter(latitude__isnull=False, longitude__isnull=False)
    nearest = min(stations, key=lambda station: haversine_miles(latitude, longitude, station.latitude, station.longitude))
    return float(nearest.retail_price)


def plan_fuel_stops(geometry):
    _, distance_miles = _route_progress_points(geometry["coordinates"])
    candidates = stations_near_route(geometry)

    buckets = {}
    for candidate in candidates:
        bucket = round(candidate.route_mile / 10)
        if bucket not in buckets or candidate.station.retail_price < buckets[bucket].station.retail_price:
            buckets[bucket] = candidate

    candidates = sorted(buckets.values(), key=lambda item: item.route_mile)
    starting_price = _starting_price_reference(geometry, candidates)
    nodes = [(0.0, None, starting_price)] + [(item.route_mile, item, float(item.station.retail_price)) for item in candidates if item.route_mile > 1] + [(distance_miles, None, 0.0)]
    current, fuel, stops, starting_fuel_cost = 0, 0.0, [], Decimal("0.00")
    while current < len(nodes) - 1:
        position, station, price = nodes[current]
        reachable = [(index, node) for index, node in enumerate(nodes[current + 1:], current + 1) if node[0] - position <= MAX_RANGE_MILES + 0.001]
        if not reachable:
            raise RouteProviderError("The available fuel-station data cannot cover a 500-mile segment of this route.")
        cheaper = [(index, node) for index, node in reachable if node[2] < price]
        target_index, target = cheaper[0] if cheaper else min(reachable, key=lambda item: item[1][2])
        gallons_needed = (target[0] - position) / MILES_PER_GALLON
        purchase = max(0.0, gallons_needed - fuel) if cheaper else TANK_CAPACITY_GALLONS - fuel
        if purchase > 0.005:
            if station:
                stops.append(_stop(station, purchase, len(stops) + 1))
            else:
                starting_fuel_cost += _as_money(purchase * price)
        fuel += purchase - gallons_needed
        current = target_index
    total_cost = starting_fuel_cost + sum(Decimal(str(stop["estimated_cost"])) for stop in stops)
    return {"distance_miles": round(distance_miles, 1), "estimated_gallons": round(distance_miles / MILES_PER_GALLON, 2), "starting_fuel_cost_usd": float(starting_fuel_cost), "total_cost_usd": float(_as_money(total_cost)), "stops": stops}
