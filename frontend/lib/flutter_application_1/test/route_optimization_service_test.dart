import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_application_1/route_optimization_service.dart';

void main() {
  test('parses the optimized route and total distance', () {
    final result = RouteOptimizationResult.fromJson({
      'route': ['BIN-2', 'BIN-1'],
      'total_distance_km': 3.125,
    });

    expect(result.route, ['BIN-2', 'BIN-1']);
    expect(result.totalDistanceKm, 3.125);
  });

  test('rejects responses with invalid route data', () {
    expect(
      () => RouteOptimizationResult.fromJson({
        'route': ['BIN-1', 2],
        'total_distance_km': 3.125,
      }),
      throwsFormatException,
    );
  });
}
