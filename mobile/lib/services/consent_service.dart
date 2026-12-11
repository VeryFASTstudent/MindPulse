import 'dart:convert';

import 'package:http/http.dart' as http;

import '../core/constants.dart';
import '../models/consent_model.dart';
import '../services/api_exception.dart';
import 'authenticated_client.dart';

class ConsentService {
  final AuthenticatedClient _authenticatedClient = AuthenticatedClient();

  Future<ConsentModel> getMine() async {
    final response =
        await _authenticatedClient.get(Uri.parse(ApiConstants.myConsent));
    return _parseResponse(response);
  }

  Future<ConsentModel> updateMine(ConsentModel consent) async {
    final response = await _authenticatedClient.put(
      Uri.parse(ApiConstants.myConsent),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode(consent.toJson()),
    );
    return _parseResponse(response);
  }

  ConsentModel _parseResponse(http.Response response) {
    if (response.statusCode != 200) {
      String message = 'Could not save your privacy settings.';
      try {
        message = jsonDecode(response.body)['detail']?.toString() ?? message;
      } catch (_) {}
      throw ApiException(response.statusCode, message);
    }
    return ConsentModel.fromJson(jsonDecode(response.body));
  }
}
