import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_application_1/waste_detection_service.dart';

void main() {
  test('parses detection labels, confidence, dimensions, and pixel boxes', () {
    final result = WasteDetectionResult.fromJson({
      'status': 'detected',
      'image_width': 640,
      'image_height': 480,
      'detections': [
        {
          'label': 'plastic bottle',
          'category': 'plastic',
          'confidence': 0.92,
          'bounding_box': {'x1': 10, 'y1': 20, 'x2': 200, 'y2': 300},
        },
      ],
    });

    expect(result.status, 'detected');
    expect(result.imageWidth, 640);
    expect(result.imageHeight, 480);
    expect(result.detections.single.category, 'plastic');
    expect(result.detections.single.confidence, 0.92);
    expect(result.detections.single.x2, 200);
  });

  test('parses a valid response with no detections', () {
    final result = WasteDetectionResult.fromJson({
      'status': 'no_detections',
      'image_width': 100,
      'image_height': 100,
      'detections': [],
    });

    expect(result.status, 'no_detections');
    expect(result.detections, isEmpty);
  });

  test('rejects detections without bounding boxes', () {
    expect(
      () => WasteDetectionResult.fromJson({
        'status': 'detected',
        'image_width': 10,
        'image_height': 10,
        'detections': [
          {'label': 'glass bottle', 'category': 'glass', 'confidence': 0.8},
        ],
      }),
      throwsFormatException,
    );
  });
}
