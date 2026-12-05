
import sys
from pathlib import Path
import pytest
import random
from fastapi import FastAPI
from fastapi.testclient import TestClient

# Add algorithms folder to Python path
sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1]
        / "app" / "algorithms")
)

from nearest_neighbour import nearest_neighbour
from nearest_neighbour import haversine_distance
from genetic_algorithm import genetic_algorithm
from genetic_algorithm import crossover
from forecasting import ForecastModelUnavailableError, forecast_fill_level
from classification import classify_waste
from app.routes.algorithms import router as algorithms_router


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


def test_ga_handles_single_member_population():
    result = genetic_algorithm(
        START,
        BINS,
        population_size=1,
        generations=5,
    )
    assert sorted(result["route"]) == sorted(
        bin_location["id"] for bin_location in BINS
    )
    assert result["total_distance_km"] <= nearest_neighbour(
        START, BINS
    )["total_distance_km"]


def test_ga_crossover_preserves_each_bin_once():
    child = crossover(BINS, list(reversed(BINS)))
    assert sorted(bin_location["id"] for bin_location in child) == sorted(
        bin_location["id"] for bin_location in BINS
    )


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"population_size": 0}, "population_size"),
        ({"generations": -1}, "generations"),
        ({"mutation_rate": 1.1}, "mutation_rate"),
    ],
)
def test_ga_rejects_invalid_parameters(kwargs, message):
    with pytest.raises(ValueError, match=message):
        genetic_algorithm(START, BINS, **kwargs)


def test_genetic_route_endpoint_returns_optimized_route():
    app = FastAPI()
    app.include_router(algorithms_router)
    client = TestClient(app)
    response = client.post(
        "/algorithms/genetic",
        json={
            "start": {"latitude": START[0], "longitude": START[1]},
            "bins": BINS,
        },
    )

    assert response.status_code == 200
    result = response.json()
    assert sorted(result["route"]) == sorted(
        bin_location["id"] for bin_location in BINS
    )
    assert result["total_distance_km"] > 0


def test_genetic_route_endpoint_rejects_duplicate_ids():
    app = FastAPI()
    app.include_router(algorithms_router)
    client = TestClient(app)
    response = client.post(
        "/algorithms/genetic",
        json={
            "start": {"latitude": START[0], "longitude": START[1]},
            "bins": [BINS[0], BINS[0]],
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Duplicate bin IDs are not allowed"


def test_genetic_route_endpoint_rejects_non_finite_coordinates():
    app = FastAPI()
    app.include_router(algorithms_router)
    client = TestClient(app)
    response = client.post(
        "/algorithms/genetic",
        content='{"start":{"latitude":"NaN","longitude":77.5655},"bins":[]}',
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422


# FORECASTING TESTS

def test_forecast_does_not_generate_prediction_without_trained_model():
    with pytest.raises(ForecastModelUnavailableError, match="No forecast"):
        forecast_fill_level([1, 2, 3], [20, 40, 60], 4)


def test_forecast_endpoint_reports_missing_model():
    app = FastAPI()
    app.include_router(algorithms_router)
    client = TestClient(app)
    response = client.post(
        "/algorithms/forecast",
        json={
            "days": [1, 2, 3, 4, 5],
            "fill_levels": [20, 35, 50, 65, 80],
            "future_day": 6,
        },
    )

    assert response.status_code == 503
    assert "No compatible trained LSTM model and scaler" in response.json()["detail"]
    assert "No forecast was generated" in response.json()["detail"]


def test_forecast_endpoint_rejects_non_finite_fill_level():
    app = FastAPI()
    app.include_router(algorithms_router)
    client = TestClient(app)
    response = client.post(
        "/algorithms/forecast",
        content='{"days":[1,2],"fill_levels":[20,"NaN"],"future_day":3}',
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Fill levels must be between 0 and 100"


@pytest.mark.parametrize(
    ("payload", "detail"),
    [
        (
            {"days": [1, 2], "fill_levels": [20], "future_day": 3},
            "Days and fill levels must have equal lengths",
        ),
        (
            {"days": [1, 1], "fill_levels": [20, 30], "future_day": 2},
            "At least two distinct days are required",
        ),
        (
            {"days": [1, 2], "fill_levels": [20, 101], "future_day": 3},
            "Fill levels must be between 0 and 100",
        ),
        (
            {"days": [2, 1], "fill_levels": [20, 30], "future_day": 3},
            "Days must be in strictly increasing order",
        ),
        (
            {"days": [1, 2], "fill_levels": [20, 30], "future_day": 2},
            "Future day must follow historical data",
        ),
    ],
)
def test_forecast_endpoint_rejects_invalid_input(payload, detail):
    app = FastAPI()
    app.include_router(algorithms_router)
    client = TestClient(app)
    response = client.post("/algorithms/forecast", json=payload)

    assert response.status_code == 400
    assert response.json()["detail"] == detail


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
