from math import asin, ceil, cos, radians, sin, sqrt
from typing import NamedTuple

EARTH_RADIUS_KM = 6371
ROAD_FACTOR = 1.3  # roads are longer than a straight line
SPEED_KM_PER_HOUR = 20  # a scooter in city traffic


class Point(NamedTuple):
    latitude: float
    longitude: float


def road_distance_km(start: Point, end: Point) -> float:
    lat1, lon1, lat2, lon2 = map(radians, (*start, *end))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * asin(sqrt(h)) * ROAD_FACTOR


def travel_minutes(distance_km: float) -> int:
    return ceil(distance_km / SPEED_KM_PER_HOUR * 60)
