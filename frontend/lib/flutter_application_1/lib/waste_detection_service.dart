import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

const String _apiBaseUrl = String.fromEnvironment(
  'API_BASE_URL',
  defaultValue: 'http://127.0.0.1:8000',
);

class WasteDetectionException implements Exception {
  const WasteDetectionException(this.message);

  final String message;

  @override
  String toString() => message;
}

class WasteDetectionResult {
  const WasteDetectionResult({
    required this.status,
    required this.imageWidth,
    required this.imageHeight,
    required this.detections,
  });

  final String status;
  final int imageWidth;
  final int imageHeight;
  final List<WasteDetection> detections;

  factory WasteDetectionResult.fromJson(Map<String, dynamic> json) {
    final rawDetections = json['detections'];
    if (rawDetections is! List) {
      throw const FormatException('Detection response has no detections list.');
    }
    final detections = <WasteDetection>[];
    for (final dynamic value in rawDetections) {
      if (value is! Map) {
        throw const FormatException(
          'Detection response contains an invalid item.',
        );
      }
      detections.add(WasteDetection.fromJson(Map<String, dynamic>.from(value)));
    }

    return WasteDetectionResult(
      status: _requiredString(json, 'status'),
      imageWidth: _requiredInt(json, 'image_width'),
      imageHeight: _requiredInt(json, 'image_height'),
      detections: detections,
    );
  }
}

class WasteDetection {
  const WasteDetection({
    required this.label,
    required this.category,
    required this.confidence,
    required this.x1,
    required this.y1,
    required this.x2,
    required this.y2,
  });

  final String label;
  final String category;
  final double confidence;
  final double x1;
  final double y1;
  final double x2;
  final double y2;

  factory WasteDetection.fromJson(Map<String, dynamic> json) {
    final box = json['bounding_box'];
    if (box is! Map) {
      throw const FormatException('Detection is missing its bounding box.');
    }
    final boundingBox = Map<String, dynamic>.from(box);

    return WasteDetection(
      label: _requiredString(json, 'label'),
      category: _requiredString(json, 'category'),
      confidence: _requiredDouble(json, 'confidence'),
      x1: _requiredDouble(boundingBox, 'x1'),
      y1: _requiredDouble(boundingBox, 'y1'),
      x2: _requiredDouble(boundingBox, 'x2'),
      y2: _requiredDouble(boundingBox, 'y2'),
    );
  }
}

class WasteDetectionService {
  static const _timeout = Duration(seconds: 120);

  Future<WasteDetectionResult> detect(Uint8List image, String fileName) async {
    if (image.isEmpty) {
      throw const WasteDetectionException('Select a non-empty image first.');
    }

    final baseUrl = _apiBaseUrl.replaceFirst(RegExp(r'/+$'), '');
    final request =
        http.MultipartRequest('POST', Uri.parse('$baseUrl/algorithms/detect'))
          ..files.add(
            http.MultipartFile.fromBytes('file', image, filename: fileName),
          );

    late http.Response response;
    try {
      final streamedResponse = await request.send().timeout(_timeout);
      response = await http.Response.fromStream(
        streamedResponse,
      ).timeout(_timeout);
    } on TimeoutException {
      throw const WasteDetectionException(
        'Detection timed out. Check the backend and try again.',
      );
    } on http.ClientException {
      throw const WasteDetectionException(
        'Could not reach the detection API. Check the backend URL and connection.',
      );
    }

    dynamic decoded;
    try {
      decoded = jsonDecode(response.body);
    } on FormatException {
      throw const WasteDetectionException(
        'The detection API returned an invalid response.',
      );
    }

    if (response.statusCode < 200 || response.statusCode >= 300) {
      final detail =
          decoded is Map<String, dynamic> && decoded['detail'] is String
          ? decoded['detail'] as String
          : 'Detection failed with HTTP ${response.statusCode}.';
      throw WasteDetectionException(detail);
    }
    if (decoded is! Map<String, dynamic>) {
      throw const WasteDetectionException(
        'The detection API returned an invalid response.',
      );
    }

    try {
      return WasteDetectionResult.fromJson(decoded);
    } on FormatException {
      throw const WasteDetectionException(
        'The detection API response was missing required result fields.',
      );
    }
  }
}

String _requiredString(Map<String, dynamic> json, String key) {
  final value = json[key];
  if (value is! String) {
    throw FormatException('Detection response field "$key" is invalid.');
  }
  return value;
}

int _requiredInt(Map<String, dynamic> json, String key) {
  final value = json[key];
  if (value is! num) {
    throw FormatException('Detection response field "$key" is invalid.');
  }
  return value.toInt();
}

double _requiredDouble(Map<String, dynamic> json, String key) {
  final value = json[key];
  if (value is! num) {
    throw FormatException('Detection response field "$key" is invalid.');
  }
  return value.toDouble();
}
