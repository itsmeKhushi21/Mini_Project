import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

const String _apiBaseUrl = String.fromEnvironment(
  'API_BASE_URL',
  defaultValue: 'http://127.0.0.1:8000',
);

class AuthException implements Exception {
  const AuthException(this.message);

  final String message;

  @override
  String toString() => message;
}

class AuthenticatedUser {
  const AuthenticatedUser({
    required this.userId,
    required this.fullName,
    required this.email,
    required this.role,
    required this.isActive,
    this.phone,
  });

  final int userId;
  final String fullName;
  final String email;
  final String role;
  final bool isActive;
  final String? phone;

  factory AuthenticatedUser.fromJson(Map<String, dynamic> json) {
    final userId = json['user_id'];
    final fullName = json['full_name'];
    final email = json['email'];
    final role = json['role'];
    final isActive = json['is_active'];
    final phone = json['phone'];
    if (userId is! int ||
        fullName is! String ||
        email is! String ||
        role is! String ||
        isActive is! bool ||
        (phone != null && phone is! String)) {
      throw const FormatException(
        'The authentication API returned an invalid user.',
      );
    }

    return AuthenticatedUser(
      userId: userId,
      fullName: fullName,
      email: email,
      role: role.trim().toLowerCase(),
      isActive: isActive,
      phone: phone as String?,
    );
  }
}

class AuthenticatedSession {
  const AuthenticatedSession({required this.accessToken, required this.user});

  final String accessToken;
  final AuthenticatedUser user;

  factory AuthenticatedSession.fromJson(Map<String, dynamic> json) {
    final token = json['access_token'];
    final rawUser = json['user'];
    if (token is! String || token.isEmpty || rawUser is! Map) {
      throw const FormatException(
        'The authentication API returned an invalid session.',
      );
    }

    return AuthenticatedSession(
      accessToken: token,
      user: AuthenticatedUser.fromJson(Map<String, dynamic>.from(rawUser)),
    );
  }
}

class AuthService {
  AuthService({http.Client? client}) : _client = client ?? http.Client();

  final http.Client _client;
  String? _accessToken;

  String? get accessToken => _accessToken;

  Future<AuthenticatedSession> login({
    required String email,
    required String password,
    required String role,
  }) async {
    final response = await _post('/auth/login', {
      'email': email.trim(),
      'password': password,
      'role': role.trim().toLowerCase(),
    });
    final session = AuthenticatedSession.fromJson(response);
    if (!session.user.isActive) {
      throw const AuthException('This account is inactive.');
    }
    if (session.user.role != role.trim().toLowerCase()) {
      throw const AuthException(
        'This account is not registered for the selected role.',
      );
    }

    _accessToken = session.accessToken;
    return session;
  }

  Future<void> registerCitizen({
    required String fullName,
    required String email,
    required String password,
  }) async {
    await _post('/auth/register', {
      'full_name': fullName.trim(),
      'email': email.trim(),
      'password': password,
    }, expectedStatusCode: 201);
  }

  void clearSession() {
    _accessToken = null;
  }

  void close() {
    _client.close();
  }

  Future<Map<String, dynamic>> _post(
    String path,
    Map<String, Object?> body, {
    int expectedStatusCode = 200,
  }) async {
    final baseUrl = _apiBaseUrl.replaceFirst(RegExp(r'/+$'), '');
    late http.Response response;
    try {
      response = await _client
          .post(
            Uri.parse('$baseUrl$path'),
            headers: const {'Content-Type': 'application/json'},
            body: jsonEncode(body),
          )
          .timeout(const Duration(seconds: 20));
    } on TimeoutException {
      throw const AuthException(
        'Authentication timed out. Check the backend and try again.',
      );
    } on http.ClientException {
      throw const AuthException(
        'Could not reach the authentication API. Check the backend URL and connection.',
      );
    }

    dynamic decoded;
    try {
      decoded = jsonDecode(response.body);
    } on FormatException {
      throw const AuthException(
        'The authentication API returned an invalid response.',
      );
    }
    if (response.statusCode != expectedStatusCode) {
      final detail =
          decoded is Map<String, dynamic> && decoded['detail'] is String
          ? decoded['detail'] as String
          : 'Authentication failed. Check your details and try again.';
      throw AuthException(detail);
    }
    if (decoded is! Map<String, dynamic>) {
      throw const AuthException(
        'The authentication API returned an invalid response.',
      );
    }
    return decoded;
  }
}
