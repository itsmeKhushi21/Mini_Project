
import math


# Calculate distance between two locations in kilometres
def haversine_distance(point1, point2):
    R = 6371

    lat1, lon1 = map(math.radians, point1)
    lat2, lon2 = map(math.radians, point2)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(dlon / 2) ** 2
    )

    return 2 * R * math.asin(math.sqrt(min(1, a)))


# Nearest Neighbour Algorithm
def nearest_neighbour(start, bins):
    unvisited = bins.copy()
    route = []
    current = start
    total_distance = 0

    while unvisited:

        nearest_bin = min(
            unvisited,
            key=lambda b: haversine_distance(
                current,
                (b["latitude"], b["longitude"])
            )
        )

        next_location = (
            nearest_bin["latitude"],
            nearest_bin["longitude"]
        )

        total_distance += haversine_distance(
            current, next_location
        )

        route.append(nearest_bin["id"])
        current = next_location
        unvisited.remove(nearest_bin)

    # Return to starting location
    total_distance += haversine_distance(current, start)

    return {
        "route": route,
        "total_distance_km": round(total_distance, 3)
    }


# Sample data for independent testing
if __name__ == "__main__":

    start = (12.9410, 77.5655)

    bins = [
        {"id": "BIN001", "latitude": 12.9450, "longitude": 77.5700},
        {"id": "BIN002", "latitude": 12.9420, "longitude": 77.5660},
        {"id": "BIN003", "latitude": 12.9500, "longitude": 77.5750},
        {"id": "BIN004", "latitude": 12.9470, "longitude": 77.5680},
        {"id": "BIN005", "latitude": 12.9430, "longitude": 77.5720}
    ]

    result = nearest_neighbour(start, bins)

    print("\n--- GARBAGE COLLECTION ROUTE ---")
    print("Algorithm: Nearest Neighbour")
    print("Starting Point: Depot")

    print(
        "Route: Depot -> "
        + " -> ".join(result["route"])
        + " -> Depot"
    )

    print("Total Distance:", result["total_distance_km"], "km")
    print("Total Bins Covered:", len(result["route"]))
