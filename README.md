# Spotter Fuel Route Planner

A Django REST API that returns a US driving route, cost-aware fuel stops, and total fuel cost. It uses OpenRouteService for two location lookups plus one driving-route call; fuel station selection is entirely local.

## Setup

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `ORS_API_KEY` in `.env`, then prepare the local station data:

```powershell
py manage.py migrate
py manage.py download_us_city_centroids
py manage.py import_fuel_prices data/fuel-prices-for-be-assessment.csv
py manage.py runserver
```

`download_us_city_centroids` is a one-time bootstrap step that stores US city/state centroids locally. The supplied CSV is included under `data/`; it has no coordinates, so markers use the corresponding city centroid while retaining the original truck-stop address in the response.

## API

`POST /api/v1/trips/plan/`

```json
{"start": "New York, NY", "finish": "Chicago, IL"}
```

The response contains route GeoJSON, mileage and duration, `estimated_gallons`, `total_cost_usd`, and ordered fuel stops. Explore the OpenAPI docs at `/api/docs/` or the visual demo at `/demo/`.

## Assumptions and performance

- The vehicle has a 50-gallon tank and consumes 10 MPG. The initial fuel cost is estimated from the nearest available fuel-price record; only refuels required during the route appear in `stops`.
- A station must be within 25 miles of the returned route and no planned leg exceeds 500 miles.
- Routes and location searches are cached for 24 hours. A cold request makes at most three OpenRouteService calls: origin geocode, destination geocode, and route.
- The fuel algorithm uses a price-aware greedy strategy: it buys only enough to reach a cheaper reachable station; if none exists, it fills the tank and proceeds to the cheapest reachable stop.

## Tests

```powershell
py manage.py test
```

The collection in `postman/` demonstrates the endpoint for the Loom recording.
