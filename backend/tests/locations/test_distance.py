import pytest

from app.locations.distance import Point, road_distance_km, travel_minutes


def test_distance_is_the_straight_line_plus_thirty_percent():
    # One degree of latitude is about 111.2 km.
    distance = road_distance_km(Point(12, 77), Point(13, 77))
    assert distance == pytest.approx(111.2 * 1.3, rel=0.001)


def test_travel_time_is_at_20_km_per_hour_rounded_up():
    assert travel_minutes(0) == 0
    assert travel_minutes(5) == 15
    assert travel_minutes(5.1) == 16
