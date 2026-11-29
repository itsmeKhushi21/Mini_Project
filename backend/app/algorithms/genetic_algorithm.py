
import random
import time
if __package__:
    from .nearest_neighbour import haversine_distance, nearest_neighbour
else:
    from nearest_neighbour import haversine_distance, nearest_neighbour

def route_distance(route, start):
    distance = 0
    current = start

    for b in route:
        location = (b["latitude"], b["longitude"])
        distance += haversine_distance(current, location)
        current = location

    distance += haversine_distance(current, start)
    return distance


def crossover(parent1, parent2):
    if len(parent1) < 2:
        return parent1.copy()

    a, b = sorted(random.sample(range(len(parent1)), 2))

    child = parent1[a:b + 1]

    child += [
        gene for gene in parent2
        if gene not in child
    ]

    return child


def mutate(route, mutation_rate=0.1):
    if len(route) >= 2 and random.random() < mutation_rate:
        i, j = random.sample(range(len(route)), 2)
        route[i], route[j] = route[j], route[i]

    return route


def genetic_algorithm(start, bins, population_size=50,
                      generations=200):

    if not bins:
        return {
            "route": [],
            "total_distance_km": 0
        }

    population = [
        random.sample(bins, len(bins))
        for _ in range(population_size)
    ]

    # Include Nearest Neighbour route as initial solution
    nn_result = nearest_neighbour(start, bins)
    bin_map = {b["id"]: b for b in bins}

    population[0] = [
        bin_map[bin_id]
        for bin_id in nn_result["route"]
    ]

    for generation in range(generations):

        population.sort(
            key=lambda route: route_distance(route, start)
        )

        # Preserve the best solutions
        new_population = [
            route.copy() for route in population[:2]
        ]

        while len(new_population) < population_size:

            parent1 = random.choice(population[:10])
            parent2 = random.choice(population[:10])

            child = crossover(parent1, parent2)
            child = mutate(child)

            new_population.append(child)

        population = new_population

    best_route = min(
        population,
        key=lambda route: route_distance(route, start)
    )

    return {
        "route": [b["id"] for b in best_route],
        "total_distance_km": round(
            route_distance(best_route, start), 3
        )
    }


if __name__ == "__main__":

    random.seed(42)

    start = (12.9410, 77.5655)

    bins = [
        {"id": "BIN001", "latitude": 12.9450, "longitude": 77.5700},
        {"id": "BIN002", "latitude": 12.9420, "longitude": 77.5660},
        {"id": "BIN003", "latitude": 12.9500, "longitude": 77.5750},
        {"id": "BIN004", "latitude": 12.9470, "longitude": 77.5680},
        {"id": "BIN005", "latitude": 12.9430, "longitude": 77.5720}
    ]

    start_time = time.perf_counter()
    nn = nearest_neighbour(start, bins)
    nn_time = time.perf_counter() - start_time

    start_time = time.perf_counter()
    ga = genetic_algorithm(start, bins)
    ga_time = time.perf_counter() - start_time

    print("\n--- NEAREST NEIGHBOUR ---")
    print("Route:", nn["route"])
    print("Distance:", nn["total_distance_km"], "km")
    print("Execution Time:", nn_time, "seconds")

    print("\n--- GENETIC ALGORITHM ---")
    print("Route:", ga["route"])
    print("Distance:", ga["total_distance_km"], "km")
    print("Execution Time:", ga_time, "seconds")

    if nn["total_distance_km"] > 0:
        improvement = (
            (nn["total_distance_km"] -
             ga["total_distance_km"])
            / nn["total_distance_km"]
        ) * 100

        print("\nRoute Improvement:",
              round(improvement, 2), "%")
