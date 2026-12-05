// This is a basic Flutter widget test.
//
// To perform an interaction with a widget in your test, use the WidgetTester
// utility in the flutter_test package. For example, you can send tap and scroll
// gestures. You can also use WidgetTester to find child widgets in the widget
// tree, read text, and verify that the values of widget properties are correct.

import 'package:flutter_test/flutter_test.dart';

import 'package:flutter_application_1/main.dart';

void main() {
  testWidgets('Smart City app offers role-specific sign in', (
    WidgetTester tester,
  ) async {
    await tester.pumpWidget(const GarbageApp());
    expect(find.text('Welcome to Smart City'), findsOneWidget);
    expect(find.text('Citizen'), findsOneWidget);
    expect(find.text('Driver'), findsOneWidget);
    expect(find.text('Manager'), findsOneWidget);

    await tester.tap(find.text('Manager'));
    await tester.pumpAndSettle();

    expect(find.text('Manager sign in'), findsOneWidget);
    expect(find.text('Email address'), findsOneWidget);
    expect(find.text('Password'), findsOneWidget);
  });
}
