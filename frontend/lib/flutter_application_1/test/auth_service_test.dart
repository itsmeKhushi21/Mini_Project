import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_application_1/auth_service.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

Map<String, Object?> _loginResponse(String role) => {
  'access_token': 'test-token',
  'token_type': 'bearer',
  'user': {
    'user_id': 42,
    'full_name': 'Test User',
    'email': 'test@example.test',
    'role': role,
    'phone': null,
    'is_active': true,
  },
};

void main() {
  test('sends login to the shared API with selected role', () async {
    final client = MockClient((request) async {
      expect(request.method, 'POST');
      expect(request.url.path, '/auth/login');
      final body = jsonDecode(request.body) as Map<String, dynamic>;
      expect(body['email'], 'driver@example.test');
      expect(body['password'], 'provided-password');
      expect(body['role'], 'driver');
      return http.Response(jsonEncode(_loginResponse('driver')), 200);
    });
    final service = AuthService(client: client);
    addTearDown(service.close);

    final session = await service.login(
      email: ' driver@example.test ',
      password: 'provided-password',
      role: 'driver',
    );

    expect(session.user.role, 'driver');
    expect(session.user.userId, 42);
    expect(service.accessToken, 'test-token');
  });

  test(
    'rejects a response with a role other than the selected module',
    () async {
      final service = AuthService(
        client: MockClient(
          (_) async =>
              http.Response(jsonEncode(_loginResponse('citizen')), 200),
        ),
      );
      addTearDown(service.close);

      await expectLater(
        service.login(
          email: 'test@example.test',
          password: 'provided-password',
          role: 'manager',
        ),
        throwsA(isA<AuthException>()),
      );
      expect(service.accessToken, isNull);
    },
  );

  test('surfaces backend credential errors without changing them', () async {
    final service = AuthService(
      client: MockClient(
        (_) async => http.Response(
          jsonEncode({'detail': 'Incorrect email or password'}),
          401,
        ),
      ),
    );
    addTearDown(service.close);

    await expectLater(
      service.login(
        email: 'test@example.test',
        password: 'wrong-password',
        role: 'driver',
      ),
      throwsA(
        isA<AuthException>().having(
          (error) => error.message,
          'message',
          'Incorrect email or password',
        ),
      ),
    );
  });
}
