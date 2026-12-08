from decimal import Decimal

import pytest

from app.main import parse_optional_price, parse_quantity, parse_url


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("", None), ("12,346", Decimal("12.35")), ("0", Decimal("0.00"))],
)
def test_parse_price(raw, expected):
    assert parse_optional_price(raw) == expected


@pytest.mark.parametrize("raw", ["-1", "abc"])
def test_reject_invalid_price(raw):
    with pytest.raises(ValueError):
        parse_optional_price(raw)


@pytest.mark.parametrize(("raw", "expected"), [("1", 1), ("3", 3)])
def test_parse_quantity(raw, expected):
    assert parse_quantity(raw) == expected


@pytest.mark.parametrize("raw", ["0", "-1", "1.5"])
def test_reject_invalid_quantity(raw):
    with pytest.raises(ValueError):
        parse_quantity(raw)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", None),
        (" https://example.org/item ", "https://example.org/item"),
        ("http://example.org", "http://example.org"),
    ],
)
def test_parse_url(raw, expected):
    assert parse_url(raw) == expected


@pytest.mark.parametrize("raw", ["ftp://example.org", "example.org", "https://"])
def test_reject_invalid_url(raw):
    with pytest.raises(ValueError):
        parse_url(raw)
