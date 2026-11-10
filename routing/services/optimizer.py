"""Choose cost-optimal fuel stops along a route.

Classic "gas station" greedy, which is optimal for a single tank size:
  * at each stop, if a CHEAPER station is reachable on a full tank, buy only
    enough fuel to get there;
  * otherwise fill the tank (or just enough to finish) and drive to the
    CHEAPEST station within reach.
By default the vehicle starts with a full tank that is treated as already paid
for. If `start_price` is given, the trip instead begins with an empty tank that is
bought at the origin for that price (reported separately as `initial_fill`).
"""


class NoFeasibleRoute(Exception):
    """A stretch of road longer than the vehicle's range has no fuel station."""


def plan_stops(stations, total_miles, range_miles=500.0, mpg=10.0, initial_fuel_miles=None,
               start_price=None):
    """stations: dicts with 'mile' and 'price', sorted by mile.

    Returns dict(stops=[...], total_cost, gallons_purchased, gallons_needed).
    Each stop is the station dict plus gallons, cost, fuel_on_arrival_miles.
    """
    if start_price is None:
        fuel = range_miles if initial_fuel_miles is None else float(initial_fuel_miles)
        pos, price_here, here = 0.0, 0.0, None      # initial fuel is free
    else:
        fuel = 0.0 if initial_fuel_miles is None else float(initial_fuel_miles)
        pos, price_here = 0.0, float(start_price)
        here = {"name": "START", "mile": 0.0, "price": float(start_price), "virtual": True}
    purchases = {}                      # station index -> gallons bought there
    order = []
    eps = 1e-9

    ahead = [s for s in stations if 0 < s["mile"] < total_miles]

    def buy(station, miles_of_fuel, price):
        if miles_of_fuel > eps and station is not None:
            key = id(station)
            if key not in purchases:
                purchases[key] = {"station": station, "miles": 0.0}
                order.append(key)
            purchases[key]["miles"] += miles_of_fuel

    while total_miles - pos > fuel + eps:
        window = [s for s in ahead if pos + eps < s["mile"] <= pos + range_miles + eps
                  and s["mile"] - pos <= range_miles + eps]
        dest_in_range = total_miles - pos <= range_miles + eps

        cheaper = next((s for s in window if s["price"] < price_here - eps), None)
        if cheaper is not None:
            target = cheaper
            d = target["mile"] - pos
            need = max(0.0, d - fuel)
            buy(here, need, price_here)
            fuel = fuel + need - d
        elif dest_in_range:
            buy(here, max(0.0, total_miles - pos - fuel), price_here)
            fuel = total_miles - pos           # exactly enough, then done
            break
        else:
            if not window:
                nxt = min((s["mile"] for s in ahead if s["mile"] > pos), default=total_miles)
                last = "the start" if here is None or here.get("virtual") else \
                    f"{here.get('name', '?')} ({here.get('city', '?')}, {here.get('state', '?')})"
                raise NoFeasibleRoute(
                    f"The fuel price data has no station near the route for the {nxt - pos:.0f} miles "
                    f"after mile {pos:.0f} (last station: {last}), which is more than the "
                    f"{range_miles:.0f}-mile range, so this trip cannot be fuelled. "
                    f"Try a route that passes through more of the stations in the dataset.")
            low = min(s["price"] for s in window)
            target = max((s for s in window if s["price"] <= low + eps), key=lambda s: s["mile"])
            buy(here, range_miles - fuel, price_here)      # fill up
            fuel = range_miles - (target["mile"] - pos)

        pos, price_here, here = target["mile"], target["price"], target

    stops, initial_fill, total_cost, total_gal = [], None, 0.0, 0.0
    for key in order:
        s, miles = purchases[key]["station"], purchases[key]["miles"]
        gallons = miles / mpg
        cost = gallons * s["price"]
        total_cost += cost
        total_gal += gallons
        entry = {**s, "gallons": round(gallons, 2), "cost": round(cost, 2)}
        if s.get("virtual"):
            initial_fill = entry
        else:
            stops.append(entry)

    return {
        "stops": stops,
        "initial_fill": initial_fill,
        "total_cost": round(total_cost, 2),
        "gallons_purchased": round(total_gal, 2),
        "gallons_needed": round(total_miles / mpg, 2),
    }
