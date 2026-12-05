
from math import isfinite

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, field_validator
from typing import List
from fastapi import Depends
from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.database import get_db
from app.models.garbage_bin import GarbageBin
from app.models.user import User
from app.utils.dependencies import require_roles

from app.algorithms.nearest_neighbour import nearest_neighbour
from app.algorithms.genetic_algorithm import genetic_algorithm
from app.algorithms.forecasting import (
    ForecastModelUnavailableError,
    forecast_fill_level,
)
from app.algorithms.classification import classify_waste
from app.algorithms.yolo_detection import (
    DetectionInferenceError,
    InvalidImageError,
    ModelUnavailableError,
    UnsupportedImageFormatError,
    detect_waste,
)


router = APIRouter(
    prefix="/algorithms",
    tags=["Algorithms"]
)

MAX_DETECTION_IMAGE_SIZE = 5 * 1024 * 1024


# Request schemas

class Location(BaseModel):
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)


class Bin(Location):
    id: str = Field(min_length=1)

    @field_validator("id")
    @classmethod
    def id_must_not_be_blank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Bin ID cannot be blank")
        return normalized


class RouteRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "start": {
                        "latitude": 12.9410,
                        "longitude": 77.5655,
                    },
                    "bins": [
                        {
                            "id": "BIN001",
                            "latitude": 12.9450,
                            "longitude": 77.5700,
                        },
                        {
                            "id": "BIN002",
                            "latitude": 12.9420,
                            "longitude": 77.5660,
                        },
                        {
                            "id": "BIN003",
                            "latitude": 12.9500,
                            "longitude": 77.5750,
                        },
                    ],
                }
            ]
        }
    )

    start: Location
    bins: List[Bin] = Field(max_length=100)


class RouteOptimizationResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "route": ["BIN001", "BIN003", "BIN002"],
                    "total_distance_km": 2.88,
                }
            ]
        }
    )

    route: List[str]
    total_distance_km: float


class ForecastRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "days": [1, 2, 3, 4, 5],
                    "fill_levels": [20, 35, 50, 65, 80],
                    "future_day": 6,
                }
            ]
        }
    )

    days: List[int]
    fill_levels: List[float]
    future_day: int


class ClassificationRequest(BaseModel):
    description: str = Field(min_length=1)


# Nearest Neighbour API

@router.post("/nearest-neighbour")
def generate_route(data: RouteRequest):

    start = (
        data.start.latitude,
        data.start.longitude
    )

    bins = [b.model_dump() for b in data.bins]

    if len({b["id"] for b in bins}) != len(bins):
        raise HTTPException(
            status_code=400,
            detail="Duplicate bin IDs are not allowed"
        )

    return nearest_neighbour(start, bins)


# Genetic Algorithm API

@router.post("/genetic", response_model=RouteOptimizationResponse)
def optimize_route(data: RouteRequest):

    start = (
        data.start.latitude,
        data.start.longitude
    )

    bins = [b.model_dump() for b in data.bins]

    if len({b["id"] for b in bins}) != len(bins):
        raise HTTPException(
            status_code=400,
            detail="Duplicate bin IDs are not allowed"
        )

    try:
        return genetic_algorithm(start, bins)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# Forecasting API

@router.post(
    "/forecast",
    responses={
        503: {
            "description": (
                "Forecasting is unavailable until a compatible trained "
                "LSTM model and scaler are provided."
            )
        }
    },
)
def predict_fill_level(data: ForecastRequest):

    if len(data.days) != len(data.fill_levels):
        raise HTTPException(
            status_code=400,
            detail="Days and fill levels must have equal lengths"
        )

    if len(set(data.days)) < 2:
        raise HTTPException(
            status_code=400,
            detail="At least two distinct days are required"
        )

    if any(
        not isfinite(fill_level) or not 0 <= fill_level <= 100
        for fill_level in data.fill_levels
    ):
        raise HTTPException(
            status_code=400,
            detail="Fill levels must be between 0 and 100"
        )

    if any(current >= following for current, following in zip(
        data.days, data.days[1:]
    )):
        raise HTTPException(
            status_code=400,
            detail="Days must be in strictly increasing order"
        )

    if data.future_day <= max(data.days):
        raise HTTPException(
            status_code=400,
            detail="Future day must follow historical data"
        )

    try:
        return forecast_fill_level(
            data.days,
            data.fill_levels,
            data.future_day
        )
    except ForecastModelUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


# Classification API

@router.post("/classify")
def classify(data: ClassificationRequest):

    if not data.description.strip():
        raise HTTPException(
            status_code=400,
            detail="Description cannot be empty"
        )

    return classify_waste(data.description)


@router.post("/detect")
async def detect_waste_image(file: UploadFile = File(...)):
    image_data = await file.read(MAX_DETECTION_IMAGE_SIZE + 1)
    await file.close()

    if not image_data:
        raise HTTPException(status_code=400, detail="Uploaded image is empty")
    if len(image_data) > MAX_DETECTION_IMAGE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="Image exceeds the 5 MB limit",
        )

    try:
        return await run_in_threadpool(detect_waste, image_data)
    except UnsupportedImageFormatError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except InvalidImageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ModelUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except DetectionInferenceError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# Database-based route request
class DatabaseRouteRequest(BaseModel):
    start: Location
    minimum_fill_level: int = Field(
        default=75, ge=0, le=100
    )


# Generate routes using actual database bins
@router.post("/optimize-from-db")
def optimize_from_database(
    data: DatabaseRouteRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("manager", "admin")
    )
):

    garbage_bins = db.query(GarbageBin).filter(
        GarbageBin.latitude.isnot(None),
        GarbageBin.longitude.isnot(None),
        GarbageBin.latitude.between(-90, 90),
        GarbageBin.longitude.between(-180, 180),
        or_(
            GarbageBin.fill_level >= data.minimum_fill_level,
            GarbageBin.requires_collection.is_(True)
        )
    ).all()

    if not garbage_bins:
        return {
            "message": "No bins require collection",
            "total_bins": 0
        }

    if len(garbage_bins) > 100:
        raise HTTPException(
            status_code=400,
            detail="Select a smaller collection area"
        )

    bins = [
        {
            "id": str(b.bin_id),
            "latitude": b.latitude,
            "longitude": b.longitude
        }
        for b in garbage_bins
    ]

    start = (
        data.start.latitude,
        data.start.longitude
    )

    nn_result = nearest_neighbour(start, bins)
    ga_result = genetic_algorithm(start, bins)

    nn_distance = nn_result["total_distance_km"]
    ga_distance = ga_result["total_distance_km"]

    improvement = 0

    if nn_distance > 0:
        improvement = (
            (nn_distance - ga_distance)
            / nn_distance
        ) * 100

    bin_map = {
        str(b.bin_id): b for b in garbage_bins
    }

    optimized_route = []

    for position, bin_id in enumerate(
        ga_result["route"], start=1
    ):
        b = bin_map[bin_id]

        optimized_route.append({
            "stop_number": position,
            "bin_id": b.bin_id,
            "bin_code": b.bin_code,
            "location": b.location,
            "latitude": b.latitude,
            "longitude": b.longitude,
            "fill_level": b.fill_level,
            "waste_type": b.waste_type
        })

    return {
        "total_bins": len(bins),
        "nearest_neighbour": nn_result,
        "genetic_algorithm": ga_result,
        "improvement_percentage": round(improvement, 2),
        "optimized_route": optimized_route
    }
