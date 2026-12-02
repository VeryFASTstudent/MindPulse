class ConsentModel {
  final bool shareSummaryWithParent;
  final bool shareWithUniversitySupport;
  final bool allowReferralDataShare;
  final bool allowWellbeingAnalysis;
  final bool allowHostedChat;

  const ConsentModel({
    required this.shareSummaryWithParent,
    required this.shareWithUniversitySupport,
    required this.allowReferralDataShare,
    this.allowWellbeingAnalysis = true,
    this.allowHostedChat = false,
  });

  factory ConsentModel.fromJson(Map<String, dynamic> json) {
    return ConsentModel(
      shareSummaryWithParent: json['share_summary_with_parent'] as bool,
      shareWithUniversitySupport: json['share_with_university_support'] as bool,
      allowReferralDataShare: json['allow_referral_data_share'] as bool,
      allowWellbeingAnalysis: json['allow_wellbeing_analysis'] as bool? ?? true,
      allowHostedChat: json['allow_hosted_chat'] as bool? ?? false,
    );
  }

  Map<String, dynamic> toJson() => {
        'share_summary_with_parent': shareSummaryWithParent,
        'share_with_university_support': shareWithUniversitySupport,
        'allow_referral_data_share': allowReferralDataShare,
        'allow_wellbeing_analysis': allowWellbeingAnalysis,
        'allow_hosted_chat': allowHostedChat,
      };

  ConsentModel copyWith({
    bool? shareSummaryWithParent,
    bool? shareWithUniversitySupport,
    bool? allowReferralDataShare,
    bool? allowWellbeingAnalysis,
    bool? allowHostedChat,
  }) {
    return ConsentModel(
      shareSummaryWithParent:
          shareSummaryWithParent ?? this.shareSummaryWithParent,
      shareWithUniversitySupport:
          shareWithUniversitySupport ?? this.shareWithUniversitySupport,
      allowReferralDataShare:
          allowReferralDataShare ?? this.allowReferralDataShare,
      allowWellbeingAnalysis:
          allowWellbeingAnalysis ?? this.allowWellbeingAnalysis,
      allowHostedChat: allowHostedChat ?? this.allowHostedChat,
    );
  }
}
