
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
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
from app.algorithms.forecasting import forecast_fill_level
from app.algorithms.classification import classify_waste


router = APIRouter(
    prefix="/algorithms",
    tags=["Algorithms"]
)


# Request schemas

class Location(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class Bin(Location):
    id: str


class RouteRequest(BaseModel):
    start: Location
    bins: List[Bin]


class ForecastRequest(BaseModel):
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

@router.post("/genetic")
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

    return genetic_algorithm(start, bins)


# Forecasting API

@router.post("/forecast")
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

    if any(not 0 <= x <= 100 for x in data.fill_levels):
        raise HTTPException(
            status_code=400,
            detail="Fill levels must be between 0 and 100"
        )

    if data.future_day <= max(data.days):
        raise HTTPException(
            status_code=400,
            detail="Future day must follow historical data"
        )

    return forecast_fill_level(
        data.days,
        data.fill_levels,
        data.future_day
    )


# Classification API

@router.post("/classify")
def classify(data: ClassificationRequest):

    if not data.description.strip():
        raise HTTPException(
            status_code=400,
            detail="Description cannot be empty"
        )

    return classify_waste(data.description)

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
