import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:mindpulse/services/api_exception.dart';
import 'package:mindpulse/services/authenticated_client.dart';
import 'package:mindpulse/services/token_storage_service.dart';

void main() {
  test('refreshes an expired access token and retries the original POST',
      () async {
    final storage = _MemoryTokenStorage();
    final requests = <http.Request>[];
    final client = MockClient((request) async {
      requests.add(request);
      if (request.url.path == '/auth/refresh') {
        return http.Response(
          jsonEncode({
            'access_token': 'fresh-access',
            'refresh_token': 'fresh-refresh',
          }),
          200,
        );
      }
      if (request.headers['authorization'] == 'Bearer fresh-access') {
        return http.Response('{"ok":true}', 200);
      }
      return http.Response('{"detail":"Invalid token"}', 401);
    });
    final authenticatedClient =
        AuthenticatedClient(tokenStorage: storage, client: client);

    final response = await authenticatedClient.post(
      Uri.https('mindpulse.test', '/chat/message'),
      headers: {'Content-Type': 'application/json'},
      body: '{"text":"hello"}',
    );

    expect(response.statusCode, 200);
    expect(requests.where((request) => request.url.path == '/chat/message'),
        hasLength(2));
    expect(requests.last.body, '{"text":"hello"}');
    expect(requests.last.headers['authorization'], 'Bearer fresh-access');
    expect(storage.accessToken, 'fresh-access');
    expect(storage.refreshToken, 'fresh-refresh');
    client.close();
  });

  test('expired refresh token produces a friendly sign-in message', () async {
    final storage = _MemoryTokenStorage();
    final client = MockClient((request) async {
      if (request.url.path == '/auth/refresh') {
        return http.Response(
            '{"detail":"Invalid or expired refresh token"}', 401);
      }
      return http.Response('{"detail":"Invalid token"}', 401);
    });
    final authenticatedClient =
        AuthenticatedClient(tokenStorage: storage, client: client);

    await expectLater(
      authenticatedClient.get(Uri.https('mindpulse.test', '/chat/sessions')),
      throwsA(
        isA<ApiException>().having(
          (error) => error.message,
          'message',
          'Your session expired. Please log in again.',
        ),
      ),
    );

    expect(storage.accessToken, isNull);
    expect(storage.refreshToken, isNull);
    client.close();
  });
}

class _MemoryTokenStorage implements TokenStorageService {
  String? accessToken = 'expired-access';
  String? refreshToken = 'valid-refresh';

  @override
  Future<String?> getAccessToken() async => accessToken;

  @override
  Future<String?> getRefreshToken() async => refreshToken;

  @override
  Future<void> saveTokens({
    required String accessToken,
    required String refreshToken,
  }) async {
    this.accessToken = accessToken;
    this.refreshToken = refreshToken;
  }

  @override
  Future<void> clear() async {
    accessToken = null;
    refreshToken = null;
  }
}
