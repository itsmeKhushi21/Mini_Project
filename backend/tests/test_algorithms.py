
import sys
from pathlib import Path
import pytest
import random

# Add algorithms folder to Python path
sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1]
        / "app" / "algorithms")
)

from nearest_neighbour import nearest_neighbour
from nearest_neighbour import haversine_distance
from genetic_algorithm import genetic_algorithm
from forecasting import forecast_fill_level
from classification import classify_waste


START = (12.9410, 77.5655)

BINS = [
    {"id": "BIN001", "latitude": 12.9450,
     "longitude": 77.5700},
    {"id": "BIN002", "latitude": 12.9420,
     "longitude": 77.5660},
    {"id": "BIN003", "latitude": 12.9500,
     "longitude": 77.5750},
    {"id": "BIN004", "latitude": 12.9470,
     "longitude": 77.5680},
    {"id": "BIN005", "latitude": 12.9430,
     "longitude": 77.5720}
]


# NEAREST NEIGHBOUR TESTS

def test_nn_all_bins_covered():
    result = nearest_neighbour(START, BINS)
    assert sorted(result["route"]) == sorted(
        b["id"] for b in BINS
    )


def test_nn_nearest_bin_first():
    result = nearest_neighbour(START, BINS)
    assert result["route"][0] == "BIN002"


def test_nn_positive_distance():
    result = nearest_neighbour(START, BINS)
    assert result["total_distance_km"] > 0


def test_nn_empty_bins():
    result = nearest_neighbour(START, [])
    assert result["route"] == []
    assert result["total_distance_km"] == 0


def test_same_location_distance():
    assert haversine_distance(START, START) == 0


# GENETIC ALGORITHM TESTS

def test_ga_all_bins_covered():
    random.seed(42)
    result = genetic_algorithm(START, BINS)
    assert sorted(result["route"]) == sorted(
        b["id"] for b in BINS
    )


def test_ga_route_optimization():
    random.seed(42)
    nn = nearest_neighbour(START, BINS)
    ga = genetic_algorithm(START, BINS)

    assert (
        ga["total_distance_km"]
        <= nn["total_distance_km"]
    )


def test_ga_empty_bins():
    result = genetic_algorithm(START, [])
    assert result["route"] == []
    assert result["total_distance_km"] == 0


# FORECASTING TESTS

def test_forecast_prediction():
    result = forecast_fill_level(
        [1, 2, 3, 4, 5],
        [20, 35, 50, 65, 80],
        6
    )
    assert result["predicted_fill_level"] == 95


def test_forecast_maximum_capacity():
    result = forecast_fill_level(
        [1, 2, 3, 4, 5],
        [30, 45, 60, 75, 90],
        6
    )
    assert result["predicted_fill_level"] == 100


def test_forecast_urgent_status():
    result = forecast_fill_level(
        [1, 2, 3, 4, 5],
        [20, 35, 50, 65, 80],
        6
    )
    assert result["status"] == "Urgent Collection Required"


def test_forecast_normal_status():
    result = forecast_fill_level(
        [1, 2, 3],
        [10, 20, 30],
        4
    )
    assert result["status"] == "Normal"


# CLASSIFICATION TESTS

def test_wet_waste():
    result = classify_waste("banana peel")
    assert result["category"] == "Wet Waste"


def test_dry_waste():
    result = classify_waste("plastic bottle")
    assert result["category"] == "Dry Waste"


def test_hazardous_waste():
    result = classify_waste("used battery")
    assert result["category"] == "Hazardous Waste"


def test_unknown_waste():
    result = classify_waste("xyzabc")
    assert result["category"] == "Unknown - Manual Review"


def test_classification_confidence():
    result = classify_waste("banana peel")
    assert 0 <= result["confidence"] <= 100
