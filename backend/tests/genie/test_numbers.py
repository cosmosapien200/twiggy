import pytest

from app.genie.numbers import say_numbers


@pytest.mark.parametrize(
    ("written", "spoken"),
    [
        ("₹544", "Five hundred forty four rupees"),
        ("₹1,343.50", "One thousand three hundred forty three rupees fifty paise"),
        ("₹1", "One rupee"),
        ("₹1,234,567", "Twelve lakh thirty four thousand five hundred sixty seven rupees"),
        ("₹20000", "Twenty thousand rupees"),
        ("1 Dosa, 2 Idli, 14 Vada", "1 Dosa, two Idli, fourteen Vada"),
        ("As you wish! 2 Dosas", "As you wish! Two Dosas"),
        ("Sweet Corner 85", "Sweet Corner eighty five"),
        ("இது ₹300-ஐ விட", "இது three hundred rupees-ஐ விட"),
        ("rated 4.7.", "Rated four point seven."),
        ("Total ₹100. Order?", "Total one hundred rupees. Order?"),
        ("open 10:30 to 23:00, D0012, 7up", "Open 10:30 to 23:00, D0012, 7up"),
        ("99999999999", "99999999999"),
    ],
)
def test_numbers_become_english_words(written, spoken):
    assert say_numbers(written) == spoken
