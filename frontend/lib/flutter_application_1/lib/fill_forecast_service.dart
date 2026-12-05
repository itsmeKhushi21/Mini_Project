import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

const String _apiBaseUrl = String.fromEnvironment(
  'API_BASE_URL',
  defaultValue: 'http://127.0.0.1:8000',
);

class FillForecastException implements Exception {
  const FillForecastException(this.message);

  final String message;

  @override
  String toString() => message;
}

class FillForecastResult {
  const FillForecastResult({
    required this.predictedFillLevel,
    required this.status,
  });

  final double predictedFillLevel;
  final String status;

  factory FillForecastResult.fromJson(Map<String, dynamic> json) {
    final fillLevel = json['predicted_fill_level'];
    final status = json['status'];
    if (fillLevel is! num || status is! String) {
      throw const FormatException(
        'The forecasting API returned an invalid response.',
      );
    }

    return FillForecastResult(
      predictedFillLevel: fillLevel.toDouble(),
      status: status,
    );
  }
}

class FillForecastService {
  Future<FillForecastResult> forecast({
    required List<int> days,
    required List<double> fillLevels,
    required int futureDay,
  }) async {
    final baseUrl = _apiBaseUrl.replaceFirst(RegExp(r'/+$'), '');
    late http.Response response;
    try {
      response = await http
          .post(
            Uri.parse('$baseUrl/algorithms/forecast'),
            headers: const {'Content-Type': 'application/json'},
            body: jsonEncode({
              'days': days,
              'fill_levels': fillLevels,
              'future_day': futureDay,
            }),
          )
          .timeout(const Duration(seconds: 60));
    } on TimeoutException {
      throw const FillForecastException(
        'Forecast request timed out. Check the backend and try again.',
      );
    } on http.ClientException {
      throw const FillForecastException(
        'Could not reach the forecasting API. Check the backend URL and connection.',
      );
    }

    dynamic decoded;
    try {
      decoded = jsonDecode(response.body);
    } on FormatException {
      throw const FillForecastException(
        'The forecasting API returned an invalid response.',
      );
    }

    if (response.statusCode < 200 || response.statusCode >= 300) {
      final detail =
          decoded is Map<String, dynamic> && decoded['detail'] is String
          ? decoded['detail'] as String
          : 'Forecast request failed with HTTP ${response.statusCode}.';
      throw FillForecastException(detail);
    }
    if (decoded is! Map<String, dynamic>) {
      throw const FillForecastException(
        'The forecasting API returned an invalid response.',
      );
    }

    try {
      return FillForecastResult.fromJson(decoded);
    } on FormatException catch (error) {
      throw FillForecastException(error.message);
    }
  }
}
