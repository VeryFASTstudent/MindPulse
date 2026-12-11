class LinkedParentModel {
  final String id;
  final String fullName;
  final String email;

  const LinkedParentModel({
    required this.id,
    required this.fullName,
    required this.email,
  });

  factory LinkedParentModel.fromJson(Map<String, dynamic> json) {
    return LinkedParentModel(
      id: json['parent_id'] as String,
      fullName: json['full_name'] as String,
      email: json['email'] as String,
    );
  }
}

class ParentInviteResult {
  final String message;
  final String? inviteCode;
  final DateTime expiresAt;

  const ParentInviteResult({
    required this.message,
    required this.inviteCode,
    required this.expiresAt,
  });

  factory ParentInviteResult.fromJson(Map<String, dynamic> json) {
    return ParentInviteResult(
      message: json['message'] as String,
      inviteCode: json['invite_code'] as String?,
      expiresAt: DateTime.parse(json['expires_at'] as String),
    );
  }
}
