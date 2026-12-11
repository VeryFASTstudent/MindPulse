import 'dart:convert';

import '../core/constants.dart';
import '../models/parent_link_model.dart';
import 'api_exception.dart';
import 'authenticated_client.dart';

class AccountService {
  final AuthenticatedClient _client = AuthenticatedClient();

  Future<List<LinkedParentModel>> getLinkedParents() async {
    final response = await _client.get(Uri.parse(ApiConstants.linkedParents));
    if (response.statusCode != 200) {
      throw ApiException(response.statusCode, _detail(response.body));
    }
    final data = jsonDecode(response.body) as List<dynamic>;
    return data
        .map((item) => LinkedParentModel.fromJson(item as Map<String, dynamic>))
        .toList();
  }

  Future<ParentInviteResult> inviteParent(String email) async {
    final response = await _client.post(
      Uri.parse(ApiConstants.parentInvite),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'parent_email': email}),
    );
    if (response.statusCode != 201) {
      throw ApiException(response.statusCode, _detail(response.body));
    }
    return ParentInviteResult.fromJson(
      jsonDecode(response.body) as Map<String, dynamic>,
    );
  }

  Future<void> acceptParentInvite(String code) async {
    final response = await _client.post(
      Uri.parse(ApiConstants.acceptParentInvite),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'code': code}),
    );
    if (response.statusCode != 204) {
      throw ApiException(response.statusCode, _detail(response.body));
    }
  }

  String _detail(String body) {
    try {
      return jsonDecode(body)['detail']?.toString() ??
          'Could not complete the parent account request.';
    } catch (_) {
      return 'Could not complete the parent account request.';
    }
  }
}
