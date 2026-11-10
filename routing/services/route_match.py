"""Find fuel stations near a route and place each one at a mile marker.

Speed: one bounding-box DB query, then a grid index over the route points so each
station is compared with only a handful of nearby points (no PostGIS needed).
"""
import math

from django.conf import settings

from routing.models import FuelStation

from . import geo

GRID_DEG = 0.25          # cell size; 3x3 neighbours cover >= 11 miles in every direction
POINT_SPACING_MILES = 0.5  # thin out the dense route geometry for matching


def cumulative_miles(points, total_miles=None):
    """Mile marker for every route point, scaled so the last one equals total_miles
    (the road distance reported by the routing API)."""
    marks = [0.0]
    for prev, cur in zip(points, points[1:]):
        marks.append(marks[-1] + geo.haversine(prev, cur))
    if total_miles and marks[-1] > 0:
        scale = total_miles / marks[-1]
        marks = [m * scale for m in marks]
    return marks


def _thin(points, marks):
    keep_pts, keep_marks, last = [], [], -1e9
    for p, m in zip(points, marks):
        if m - last >= POINT_SPACING_MILES:
            keep_pts.append(p)
            keep_marks.append(m)
            last = m
    if keep_marks[-1] != marks[-1]:          # always keep the final point
        keep_pts.append(points[-1])
        keep_marks.append(marks[-1])
    return keep_pts, keep_marks


def _cell(lat, lng):
    return math.floor(lat / GRID_DEG), math.floor(lng / GRID_DEG)


def stations_along_route(points, total_miles, corridor_miles=None):
    """Stations within `corridor_miles` of the route, each with:
    mile (distance from start along the route) and off_route (miles from the road).
    Stations without coordinates are ignored."""
    corridor = corridor_miles or settings.ROUTE_CORRIDOR_MILES
    marks = cumulative_miles(points, total_miles)
    pts, pt_marks = _thin(points, marks)

    grid = {}
    for i, (lat, lng) in enumerate(pts):
        grid.setdefault(_cell(lat, lng), []).append(i)

    lats = [p[0] for p in pts]
    lngs = [p[1] for p in pts]
    pad_lat = corridor / geo.MILES_PER_DEG_LAT + 0.05
    pad_lng = pad_lat / math.cos(math.radians(max(abs(min(lats)), abs(max(lats))))) 
    candidates = FuelStation.objects.filter(
        latitude__isnull=False, longitude__isnull=False,
        latitude__range=(min(lats) - pad_lat, max(lats) + pad_lat),
        longitude__range=(min(lngs) - pad_lng, max(lngs) + pad_lng),
    ).values("id", "opis_id", "name", "address", "city", "state", "price",
             "latitude", "longitude")

    matched = []
    for s in candidates:
        ci, cj = _cell(s["latitude"], s["longitude"])
        best_d, best_i = None, None
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                for i in grid.get((ci + di, cj + dj), ()):
                    d = geo.approx_miles(s["latitude"], s["longitude"], pts[i][0], pts[i][1])
                    if best_d is None or d < best_d:
                        best_d, best_i = d, i
        if best_d is not None and best_d <= corridor:
            matched.append({
                "id": s["id"], "opis_id": s["opis_id"], "name": s["name"],
                "address": s["address"], "city": s["city"], "state": s["state"],
                "price": float(s["price"]),
                "latitude": s["latitude"], "longitude": s["longitude"],
                "mile": pt_marks[best_i], "off_route": round(best_d, 2),
            })
    matched.sort(key=lambda s: s["mile"])
    return matched


def display_geometry(points, total_miles, spacing_miles=0.5):
    """GeoJSON LineString coordinates ([lng, lat]) thinned for the API response."""
    marks = cumulative_miles(points, total_miles)
    keep, last = [], -1e9
    for p, m in zip(points, marks):
        if m - last >= spacing_miles:
            keep.append([round(p[1], 5), round(p[0], 5)])
            last = m
    end = [round(points[-1][1], 5), round(points[-1][0], 5)]
    if keep[-1] != end:
        keep.append(end)
    return keep
