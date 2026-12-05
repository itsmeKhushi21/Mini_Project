import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_application_1/fill_forecast_service.dart';

void main() {
  test('parses a forecasting API response', () {
    final result = FillForecastResult.fromJson({
      'predicted_fill_level': 82.5,
      'status': 'Schedule Collection',
    });

    expect(result.predictedFillLevel, 82.5);
    expect(result.status, 'Schedule Collection');
  });

  test('rejects a response without a prediction', () {
    expect(
      () => FillForecastResult.fromJson({'status': 'Normal'}),
      throwsFormatException,
    );
  });
}
