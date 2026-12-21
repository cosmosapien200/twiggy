from datetime import datetime, time

import pytest

from app.catalog.service import is_open
from app.core.clock import IST
from tests.helpers import make_restaurant


@pytest.mark.parametrize(
    ("opens", "closes", "now", "expected"),
    [
        (9, 22, "08:59", False),
        (9, 22, "09:00", True),
        (9, 22, "22:00", False),
        (18, 2, "23:00", True),  # open past midnight
        (18, 2, "01:59", True),
        (18, 2, "12:00", False),
    ],
)
def test_opening_hours(opens, closes, now, expected):
    restaurant = make_restaurant(is_open=True, opens_at=time(opens), closes_at=time(closes))
    moment = datetime.combine(datetime(2026, 12, 21), time.fromisoformat(now), IST)
    assert is_open(restaurant, moment) is expected


def test_switched_off_restaurant_is_closed_whatever_its_hours():
    restaurant = make_restaurant(is_open=False)
    assert not is_open(restaurant, datetime(2026, 12, 21, 12, tzinfo=IST))
