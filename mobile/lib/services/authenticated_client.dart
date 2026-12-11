import 'dart:convert';

import 'package:http/http.dart' as http;

import '../core/constants.dart';
import 'api_exception.dart';
import 'token_storage_service.dart';

/// Authenticated requests for dashboard and trend data.
class AuthenticatedClient {
  final TokenStorageService _tokenStorage;
  final http.Client _client;

  AuthenticatedClient({
    TokenStorageService? tokenStorage,
    http.Client? client,
  })  : _tokenStorage = tokenStorage ?? TokenStorageService(),
        _client = client ?? http.Client();

  Future<http.Response> get(Uri uri) => _request('GET', uri);

  Future<http.Response> post(
    Uri uri, {
    Map<String, String> headers = const {},
    Object? body,
  }) =>
      _request('POST', uri, headers: headers, body: body);

  Future<http.Response> put(
    Uri uri, {
    Map<String, String> headers = const {},
    Object? body,
  }) =>
      _request('PUT', uri, headers: headers, body: body);

  Future<http.Response> patch(
    Uri uri, {
    Map<String, String> headers = const {},
    Object? body,
  }) =>
      _request('PATCH', uri, headers: headers, body: body);

  Future<http.Response> delete(
    Uri uri, {
    Map<String, String> headers = const {},
  }) =>
      _request('DELETE', uri, headers: headers);

  Future<http.Response> _request(
    String method,
    Uri uri, {
    Map<String, String> headers = const {},
    Object? body,
  }) async {
    Future<http.Response> send() => _send(
          method,
          uri,
          headers: headers,
          body: body,
        );

    var response = await send();
    if (response.statusCode == 401) {
      if (await _refresh()) {
        response = await send();
      } else {
        throw ApiException(401, 'Your session expired. Please log in again.');
      }
    }
    if (response.statusCode == 401) {
      await _tokenStorage.clear();
      throw ApiException(401, 'Your session expired. Please log in again.');
    }
    return response;
  }

  Future<http.Response> _send(
    String method,
    Uri uri, {
    Map<String, String> headers = const {},
    Object? body,
  }) async {
    final token = await _tokenStorage.getAccessToken();
    final request = http.Request(method, uri);
    request.headers.addAll({
      if (body != null) 'Content-Type': 'application/json',
      ...headers,
      if (token != null) 'Authorization': 'Bearer $token',
    });
    if (body != null) {
      request.body = body.toString();
    }
    return http.Response.fromStream(
      await _client.send(request),
    );
  }

  Future<bool> _refresh() async {
    final refreshToken = await _tokenStorage.getRefreshToken();
    if (refreshToken == null) return false;
    final response = await _send(
      'POST',
      Uri.parse(ApiConstants.refresh),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'refresh_token': refreshToken}),
    );
    if (response.statusCode != 200) {
      await _tokenStorage.clear();
      return false;
    }
    dynamic decoded;
    try {
      decoded = jsonDecode(response.body);
    } on FormatException {
      await _tokenStorage.clear();
      return false;
    }
    if (decoded is! Map<String, dynamic> ||
        decoded['access_token'] is! String ||
        decoded['refresh_token'] is! String) {
      await _tokenStorage.clear();
      return false;
    }
    await _tokenStorage.saveTokens(
      accessToken: decoded['access_token'] as String,
      refreshToken: decoded['refresh_token'] as String,
    );
    return true;
  }
}
