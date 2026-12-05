import random

if __package__:
    from .nearest_neighbour import haversine_distance, nearest_neighbour
else:
    from nearest_neighbour import haversine_distance, nearest_neighbour


def route_distance(route, start):
    distance = 0
    current = start

    for bin_location in route:
        location = (
            bin_location["latitude"],
            bin_location["longitude"],
        )
        distance += haversine_distance(current, location)
        current = location

    distance += haversine_distance(current, start)
    return distance


def crossover(parent1, parent2):
    """Create an order-preserving child from two permutations."""
    route_length = len(parent1)
    if route_length < 2:
        return parent1.copy()

    start, end = sorted(random.sample(range(route_length), 2))
    child = [None] * route_length
    child[start:end + 1] = parent1[start:end + 1]
    included_ids = {bin_location["id"] for bin_location in child if bin_location}
    remaining = [
        bin_location
        for bin_location in parent2
        if bin_location["id"] not in included_ids
    ]
    fill_positions = (
        list(range(end + 1, route_length))
        + list(range(0, start))
    )

    for position, bin_location in zip(fill_positions, remaining):
        child[position] = bin_location

    return child


def mutate(route, mutation_rate=0.1):
    if len(route) >= 2 and random.random() < mutation_rate:
        first, second = random.sample(range(len(route)), 2)
        route[first], route[second] = route[second], route[first]

    return route


def _select_parent(population, start):
    tournament_size = min(3, len(population))
    contestants = random.sample(population, tournament_size)
    return min(contestants, key=lambda route: route_distance(route, start))


def genetic_algorithm(
    start,
    bins,
    population_size=50,
    generations=200,
    mutation_rate=0.1,
):
    if not isinstance(population_size, int) or isinstance(population_size, bool):
        raise ValueError("population_size must be a positive integer")
    if population_size < 1:
        raise ValueError("population_size must be a positive integer")
    if not isinstance(generations, int) or isinstance(generations, bool):
        raise ValueError("generations must be a non-negative integer")
    if generations < 0:
        raise ValueError("generations must be a non-negative integer")
    if not 0 <= mutation_rate <= 1:
        raise ValueError("mutation_rate must be between 0 and 1")

    if not bins:
        return {
            "route": [],
            "total_distance_km": 0,
        }

    bin_ids = [bin_location["id"] for bin_location in bins]
    if len(set(bin_ids)) != len(bin_ids):
        raise ValueError("Bin IDs must be unique")

    population = [
        random.sample(bins, len(bins))
        for _ in range(population_size)
    ]

    nearest_route = nearest_neighbour(start, bins)["route"]
    bin_map = {bin_location["id"]: bin_location for bin_location in bins}
    population[0] = [bin_map[bin_id] for bin_id in nearest_route]
    elite_count = min(2, population_size)

    for _ in range(generations):
        population.sort(key=lambda route: route_distance(route, start))
        next_population = [
            route.copy() for route in population[:elite_count]
        ]

        while len(next_population) < population_size:
            parent1 = _select_parent(population, start)
            parent2 = _select_parent(population, start)
            child = crossover(parent1, parent2)
            next_population.append(mutate(child, mutation_rate))

        population = next_population

    best_route = min(population, key=lambda route: route_distance(route, start))
    return {
        "route": [bin_location["id"] for bin_location in best_route],
        "total_distance_km": round(route_distance(best_route, start), 3),
    }


if __name__ == "__main__":
    import time

    random.seed(42)
    start = (12.9410, 77.5655)
    bins = [
        {"id": "BIN001", "latitude": 12.9450, "longitude": 77.5700},
        {"id": "BIN002", "latitude": 12.9420, "longitude": 77.5660},
        {"id": "BIN003", "latitude": 12.9500, "longitude": 77.5750},
        {"id": "BIN004", "latitude": 12.9470, "longitude": 77.5680},
        {"id": "BIN005", "latitude": 12.9430, "longitude": 77.5720},
    ]

    start_time = time.perf_counter()
    nearest_result = nearest_neighbour(start, bins)
    nearest_time = time.perf_counter() - start_time

    start_time = time.perf_counter()
    genetic_result = genetic_algorithm(start, bins)
    genetic_time = time.perf_counter() - start_time

    print("\n--- NEAREST NEIGHBOUR ---")
    print("Route:", nearest_result["route"])
    print("Distance:", nearest_result["total_distance_km"], "km")
    print("Execution Time:", nearest_time, "seconds")
    print("\n--- GENETIC ALGORITHM ---")
    print("Route:", genetic_result["route"])
    print("Distance:", genetic_result["total_distance_km"], "km")
    print("Execution Time:", genetic_time, "seconds")

    if nearest_result["total_distance_km"] > 0:
        improvement = (
            (
                nearest_result["total_distance_km"]
                - genetic_result["total_distance_km"]
            )
            / nearest_result["total_distance_km"]
        ) * 100
        print("\nRoute Improvement:", round(improvement, 2), "%")
