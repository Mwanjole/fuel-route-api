"""The whole pipeline in one function: locations -> route -> stations -> stops -> cost."""
import hashlib
import time

from django.conf import settings
from django.core.cache import cache

from . import locations, optimizer, ors, route_match


def _station_out(order, s):
    return {
        "order": order,
        "name": s["name"], "address": s["address"], "city": s["city"], "state": s["state"],
        "latitude": s["latitude"], "longitude": s["longitude"],
        "price_per_gallon": round(s["price"], 3),
        "mile_marker": round(s["mile"], 1),
        "miles_off_route": s["off_route"],
        "gallons_to_buy": s["gallons"],
        "cost": s["cost"],
    }


def _start_price(stations):
    """Price of the first tank: cheapest station in the first stretch of the route."""
    window = [s for s in stations if s["mile"] <= settings.INITIAL_FILL_WINDOW_MILES]
    pool = window or stations[:1]
    if not pool:
        return None, None
    best = min(pool, key=lambda s: s["price"])
    return best["price"], best


def plan_trip(start_text, finish_text, charge_initial_tank=True):
    t0 = time.perf_counter()
    raw = f"{start_text.strip().lower()}|{finish_text.strip().lower()}|{charge_initial_tank}"
    key = "trip:" + hashlib.md5(raw.encode()).hexdigest()
    cached = cache.get(key)
    if cached:
        ms = round((time.perf_counter() - t0) * 1000, 1)
        return {**cached, "meta": {**cached["meta"], "cached": True, "ors_api_calls": 0,
                                   "processing_ms": ms}}

    s_lat, s_lng, s_label, c1 = locations.resolve(start_text)
    f_lat, f_lng, f_label, c2 = locations.resolve(finish_text)
    route = ors.get_route((s_lat, s_lng), (f_lat, f_lng))
    total = route["distance_miles"]

    stations = route_match.stations_along_route(route["points"], total)
    start_price, start_basis = (None, None)
    if charge_initial_tank:
        start_price, start_basis = _start_price(stations)

    plan = optimizer.plan_stops(stations, total, settings.VEHICLE_RANGE_MILES,
                                settings.VEHICLE_MPG, start_price=start_price)

    initial = plan["initial_fill"]
    result = {
        "start": {"label": s_label, "latitude": s_lat, "longitude": s_lng},
        "finish": {"label": f_label, "latitude": f_lat, "longitude": f_lng},
        "route": {
            "distance_miles": round(total, 1),
            "duration_hours": round(route["duration_hours"], 1),
            "geometry": {
                "type": "Feature", "properties": {},
                "geometry": {"type": "LineString",
                             "coordinates": route_match.display_geometry(route["points"], total)},
            },
        },
        "fuel_stops": [_station_out(i, s) for i, s in enumerate(plan["stops"], 1)],
        "initial_fill": None if not initial else {
            "gallons": initial["gallons"], "price_per_gallon": round(initial["price"], 3),
            "cost": initial["cost"],
            "price_basis": f"cheapest station in the first {settings.INITIAL_FILL_WINDOW_MILES} "
                           f"miles ({start_basis['name']}, {start_basis['city']}, {start_basis['state']})",
        },
        "summary": {
            "total_fuel_cost": plan["total_cost"],
            "currency": "USD",
            "gallons_purchased": plan["gallons_purchased"],
            "fuel_stops": len(plan["stops"]),
            "vehicle_range_miles": settings.VEHICLE_RANGE_MILES,
            "vehicle_mpg": settings.VEHICLE_MPG,
            "start_tank": "bought at the start of the trip" if charge_initial_tank
                          else "assumed full and already paid for",
        },
    }
    meta = {"stations_near_route": len(stations), "cached": False,
            "ors_api_calls": c1 + c2 + route["api_calls"]}
    cache.set(key, {**result, "meta": meta}, settings.ROUTE_CACHE_SECONDS)
    meta["processing_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    return {**result, "meta": meta}
