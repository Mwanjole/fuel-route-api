# Fuel Route API

A Django REST API that takes a start and finish location in the USA and returns:

* the driving route (GeoJSON) plus a Leaflet map page,
* the cost-optimal places to fuel up along the route (vehicle range 500 miles), and
* the total money spent on fuel (10 miles per gallon).

Built with Django 6.1, Django REST Framework, SQLite and OpenRouteService (free tier, via the
`api.heigit.org` endpoints; the old `api.openrouteservice.org` URL has been shut down).

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env                 # add your free OpenRouteService key (ORS_API_KEY)
python manage.py migrate
python manage.py import_fuel         # loads data/fuel-prices-for-be-assessment.csv
python manage.py runserver
```

Open http://127.0.0.1:8000/ for the map page, or call the API directly.
`data/geocoded_cities.csv` is committed, so no geocoding is needed to run the project
(see "Data pipeline" if you want to regenerate it).

## API

`GET` or `POST /api/route/`

| field | description |
|---|---|
| `start`, `finish` | `"City, ST"` (e.g. `"Dallas, TX"`), `"lat,lng"`, or a US address |
| `charge_initial_tank` | optional, default `true`. `false` assumes the first tank is full and already paid for |

```bash
curl -X POST http://127.0.0.1:8000/api/route/ \
  -H "Content-Type: application/json" \
  -d '{"start": "Dallas, TX", "finish": "Los Angeles, CA"}'
```

Response (abridged):

```json
{
  "start": {"label": "Dallas, TX", "latitude": 32.7763, "longitude": -96.7969},
  "finish": {"label": "Los Angeles, CA, USA", "latitude": 34.0551, "longitude": -118.257},
  "route": {"distance_miles": 1437.0, "duration_hours": 21.9,
            "geometry": {"type": "Feature", "geometry": {"type": "LineString", "coordinates": ["..."]}}},
  "fuel_stops": [{"order": 1, "name": "...", "city": "...", "state": "TX",
                  "price_per_gallon": 2.759, "mile_marker": 231.4,
                  "gallons_to_buy": 13.4, "cost": 37.03, "latitude": 0, "longitude": 0}],
  "initial_fill": {"gallons": 50.0, "price_per_gallon": 2.7, "cost": 135.0, "price_basis": "..."},
  "summary": {"total_fuel_cost": 0.0, "gallons_purchased": 0.0, "fuel_stops": 4,
              "vehicle_range_miles": 500, "vehicle_mpg": 10},
  "meta": {"stations_near_route": 233, "cached": false, "ors_api_calls": 2, "processing_ms": 0}
}
```

Errors: `400` unknown or non-US location, `422` a stretch of road has no fuel station within
range, `502` the routing service failed.

`GET /map/` is a Leaflet page that calls the API and draws the route, numbered fuel stops and cost.
A Postman collection is in `postman/`.

## How it works

1. **Locations.** `"lat,lng"` and `"City, ST"` are resolved from the local database (no API call).
   Anything else uses one OpenRouteService geocode call (cached).
2. **Route.** One OpenRouteService directions call per new route, cached on disk, so repeats cost zero calls.
3. **Stations near the route.** One bounding-box query, then a grid index over the route geometry places
   each station within 10 miles of the road at a mile marker (about 40 ms for a cross-country route).
4. **Optimizer.** Classic gas-station greedy: if a cheaper station is reachable on a full tank, buy only
   enough to get there; otherwise fill up and drive to the cheapest station in range. A trip longer
   than 500 miles therefore gets multiple stops. Total cost = gallons bought at each stop x that stop's price.

Typical request: 1 routing call (2 with an address that needs geocoding), then milliseconds of local work.

## Assumptions (please read)

* **First tank.** By default the trip starts with an empty tank bought at the origin, priced at the cheapest
  station in the first 100 miles, so every trip has a real cost. `charge_initial_tank=false` treats the
  first tank as full and already paid for.
* **One price per station.** The CSV has several prices for some station IDs; the lowest is used.
  Canadian provinces are excluded (USA only), and the data covers the lower 48 states.
* **City-level coordinates.** The CSV has no coordinates, so each unique city/state was geocoded once
  (Nominatim). Stations therefore sit at the city centre, and a 10-mile corridor allows for truck stops
  on the highway outside town. `miles_off_route` is relative to that point.
* **Data coverage.** The dataset has very few stations in California (7 cities, all in the south-east),
  so routes that need fuel in California, such as Seattle to San Diego, return a `422` explaining the gap.
  Routes that only reach California at the end of a leg (Dallas to Los Angeles) work.
* Vehicle: 500-mile range, 10 mpg. Both are settings in `config/settings.py`.

## Data pipeline

```bash
python manage.py import_fuel         # clean + load stations (idempotent)
python manage.py geocode_cities      # optional: regenerate coordinates (~70 min, resumable)
python manage.py import_fuel         # re-run to attach new coordinates
```

## Developer commands

```bash
python manage.py test                                     # 23 tests
python manage.py try_route "Dallas, TX" "Chicago, IL"     # check the ORS key and timings
python manage.py plan_route "Dallas, TX" "Chicago, IL"    # full pipeline in the terminal
python manage.py route_gaps "Seattle, WA" "San Diego, CA" # find station gaps on a route
```

## Layout

```
config/                       settings and URLs
routing/models.py             FuelStation
routing/services/ors.py       OpenRouteService client + caching
routing/services/locations.py input -> coordinates
routing/services/route_match.py stations near the route (grid index)
routing/services/optimizer.py  fuel stop selection and cost
routing/services/trip.py      the whole pipeline
routing/views.py              API + map page
```
