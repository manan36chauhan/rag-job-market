"""Tests for recognizing cities. They don't need a database."""

import pytest

from app.db import city_names, find_locations

STORED_LOCATIONS = [
    "Berlin",
    "Berlin, Berlin, Germany",
    "Munich",
    "München",
    "Frankfurt am Main, Hessen, Deutschland",
    "Schweiz | Zürich",
    "Baden, Aargau, Schweiz",
    "Homeoffice",
]


class FakeConnection:
    """Stands in for the database and returns the locations above."""

    def execute(self, query):
        return self

    def fetchall(self):
        return [(location,) for location in STORED_LOCATIONS]


@pytest.mark.parametrize(
    ("location", "expected"),
    [
        ("Munich", {"Munich", "München"}),
        ("München", {"Munich", "München"}),
        ("Frankfurt am Main, Hessen, Deutschland", {"Frankfurt"}),
        ("Garching bei München", {"Garching"}),
        ("Schweiz | Zürich", {"Zürich", "Zurich"}),
        ("Deutschland", set()),
        # Several places in one ad
        ("Berlin, Berlin; Hamburg, Hamburg; München, Bavaria",
         {"Berlin", "Hamburg", "München", "Munich"}),
        ("Gräfelfing/Munich", {"Gräfelfing", "Munich", "München"}),
        ("Berlin/Remote", {"Berlin"}),
        ("Homeoffice", set()),
    ],
)
def test_city_names(location, expected):
    assert city_names(location) == expected


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Gibt es Jobs in Berlin?", {"Berlin", "Berlin, Berlin, Germany"}),
        ("jobs in münchen", {"Munich", "München"}),
        ("jobs in Munich", {"Munich", "München"}),
        ("Stellen in Zürich oder Frankfurt",
         {"Schweiz | Zürich", "Frankfurt am Main, Hessen, Deutschland"}),
        # The town of Baden must not match the state.
        ("Stellen in Baden-Württemberg", set()),
        # Remote ads are always searched, so this is not a city.
        ("Gibt es Stellen im Homeoffice?", set()),
        ("Stellen in Leipzig", set()),
    ],
)
def test_find_locations(question, expected):
    assert set(find_locations(FakeConnection(), question)) == expected
