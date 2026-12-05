import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

const String _apiBaseUrl = String.fromEnvironment(
  'API_BASE_URL',
  defaultValue: 'http://127.0.0.1:8000',
);

class RouteOptimizationException implements Exception {
  const RouteOptimizationException(this.message);

  final String message;

  @override
  String toString() => message;
}

class RouteOptimizationStop {
  const RouteOptimizationStop({
    required this.id,
    required this.latitude,
    required this.longitude,
  });

  final String id;
  final double latitude;
  final double longitude;

  Map<String, Object> toJson() => {
    'id': id,
    'latitude': latitude,
    'longitude': longitude,
  };
}

class RouteOptimizationResult {
  const RouteOptimizationResult({
    required this.route,
    required this.totalDistanceKm,
  });

  final List<String> route;
  final double totalDistanceKm;

  factory RouteOptimizationResult.fromJson(Map<String, dynamic> json) {
    final rawRoute = json['route'];
    final rawDistance = json['total_distance_km'];
    if (rawRoute is! List ||
        rawRoute.any((stop) => stop is! String) ||
        rawDistance is! num) {
      throw const FormatException(
        'The route optimization API returned an invalid response.',
      );
    }

    return RouteOptimizationResult(
      route: rawRoute.cast<String>(),
      totalDistanceKm: rawDistance.toDouble(),
    );
  }
}

class RouteOptimizationService {
  Future<RouteOptimizationResult> optimize({
    required double startLatitude,
    required double startLongitude,
    required List<RouteOptimizationStop> bins,
  }) async {
    final baseUrl = _apiBaseUrl.replaceFirst(RegExp(r'/+$'), '');
    late http.Response response;
    try {
      response = await http
          .post(
            Uri.parse('$baseUrl/algorithms/genetic'),
            headers: const {'Content-Type': 'application/json'},
            body: jsonEncode({
              'start': {'latitude': startLatitude, 'longitude': startLongitude},
              'bins': bins.map((bin) => bin.toJson()).toList(),
            }),
          )
          .timeout(const Duration(seconds: 60));
    } on TimeoutException {
      throw const RouteOptimizationException(
        'Route optimization timed out. Check the backend and try again.',
      );
    } on http.ClientException {
      throw const RouteOptimizationException(
        'Could not reach the route optimization API. Check the backend URL and connection.',
      );
    }

    dynamic decoded;
    try {
      decoded = jsonDecode(response.body);
    } on FormatException {
      throw const RouteOptimizationException(
        'The route optimization API returned an invalid response.',
      );
    }

    if (response.statusCode < 200 || response.statusCode >= 300) {
      final detail =
          decoded is Map<String, dynamic> && decoded['detail'] is String
          ? decoded['detail'] as String
          : 'Route optimization failed with HTTP ${response.statusCode}.';
      throw RouteOptimizationException(detail);
    }
    if (decoded is! Map<String, dynamic>) {
      throw const RouteOptimizationException(
        'The route optimization API returned an invalid response.',
      );
    }

    try {
      return RouteOptimizationResult.fromJson(decoded);
    } on FormatException catch (error) {
      throw RouteOptimizationException(error.message);
    }
  }
}
