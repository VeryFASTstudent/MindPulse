import 'package:flutter/services.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/routes.dart';
import '../../core/theme.dart';
import '../../models/consent_model.dart';
import '../../models/parent_link_model.dart';
import '../../providers/auth_provider.dart';
import '../../services/account_service.dart';
import '../../services/api_exception.dart';
import '../../services/consent_service.dart';
import '../../utils/validators.dart';

class ProfileTab extends StatefulWidget {
  const ProfileTab({super.key});

  @override
  State<ProfileTab> createState() => _ProfileTabState();
}

class _ProfileTabState extends State<ProfileTab> {
  final ConsentService _consentService = ConsentService();
  final AccountService _accountService = AccountService();
  final TextEditingController _parentEmailController = TextEditingController();
  ConsentModel? _consent;
  bool _isLoadingConsent = true;
  bool _isSavingConsent = false;
  bool _isLoadingParents = true;
  bool _isInvitingParent = false;
  List<LinkedParentModel> _linkedParents = [];

  @override
  void initState() {
    super.initState();
    _loadConsent();
    _loadLinkedParents();
  }

  @override
  void dispose() {
    _parentEmailController.dispose();
    super.dispose();
  }

  Future<void> _loadLinkedParents() async {
    try {
      final parents = await _accountService.getLinkedParents();
      if (mounted) setState(() => _linkedParents = parents);
    } on ApiException catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
              content: Text('Could not load linked parents: ${error.message}')),
        );
      }
    } finally {
      if (mounted) setState(() => _isLoadingParents = false);
    }
  }

  Future<void> _inviteParent() async {
    final email = _parentEmailController.text.trim();
    if (Validators.email(email) != null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Enter a valid parent email address.')),
      );
      return;
    }

    setState(() => _isInvitingParent = true);
    try {
      final invite = await _accountService.inviteParent(email);
      _parentEmailController.clear();
      if (!mounted) return;
      if (invite.inviteCode == null) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(invite.message)),
        );
      } else {
        await showDialog<void>(
          context: context,
          builder: (dialogContext) => AlertDialog(
            title: const Text('Share the parent invitation'),
            content: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(invite.message),
                const SizedBox(height: 12),
                SelectableText(invite.inviteCode!),
                const SizedBox(height: 8),
                Text(
                  'Expires ${invite.expiresAt.toLocal().toString().split('.').first}',
                ),
              ],
            ),
            actions: [
              TextButton(
                onPressed: () async {
                  await Clipboard.setData(
                    ClipboardData(text: invite.inviteCode!),
                  );
                  if (dialogContext.mounted) Navigator.pop(dialogContext);
                  if (mounted) {
                    ScaffoldMessenger.of(context).showSnackBar(
                      const SnackBar(content: Text('Invitation code copied.')),
                    );
                  }
                },
                child: const Text('Copy code'),
              ),
              TextButton(
                onPressed: () => Navigator.pop(dialogContext),
                child: const Text('Done'),
              ),
            ],
          ),
        );
      }
    } on ApiException catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(error.message)),
        );
      }
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Could not send the invitation. Please try again.'),
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _isInvitingParent = false);
    }
  }

  Future<void> _loadConsent() async {
    try {
      final consent = await _consentService.getMine();
      if (mounted) setState(() => _consent = consent);
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Could not load privacy settings: $error')),
        );
      }
    } finally {
      if (mounted) setState(() => _isLoadingConsent = false);
    }
  }

  Future<void> _saveConsent(ConsentModel updated) async {
    setState(() => _isSavingConsent = true);
    try {
      final saved = await _consentService.updateMine(updated);
      if (mounted) setState(() => _consent = saved);
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Privacy settings were not saved: $error')),
        );
      }
    } finally {
      if (mounted) setState(() => _isSavingConsent = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final authProvider = context.watch<AuthProvider>();
    final user = authProvider.currentUser;

    return Scaffold(
      appBar: AppBar(title: const Text('Profile & Settings')),
      body: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          CircleAvatar(
            radius: 36,
            backgroundColor: AppTheme.primaryColor,
            child: Text(
              (user?.fullName.isNotEmpty ?? false)
                  ? user!.fullName[0].toUpperCase()
                  : '?',
              style: const TextStyle(
                  color: Colors.white,
                  fontSize: 28,
                  fontWeight: FontWeight.bold),
            ),
          ),
          const SizedBox(height: 16),
          Center(
            child: Text(user?.fullName ?? '',
                style: Theme.of(context).textTheme.titleMedium),
          ),
          Center(
            child: Text(user?.email ?? '',
                style: Theme.of(context).textTheme.bodyMedium),
          ),
          const SizedBox(height: 32),
          Card(
            child: ListTile(
              leading: const Icon(Icons.verified_user_outlined),
              title: const Text('Role'),
              trailing: Text(user?.role ?? ''),
            ),
          ),
          const SizedBox(height: 12),
          const SizedBox(height: 12),
          Card(
            child: Column(
              children: [
                const ListTile(
                  leading: Icon(Icons.privacy_tip_outlined),
                  title: Text('Privacy & sharing'),
                  subtitle: Text('Sharing is off unless you turn it on.'),
                ),
                if (_isLoadingConsent)
                  const Padding(
                    padding: EdgeInsets.all(20),
                    child: CircularProgressIndicator(),
                  )
                else if (_consent != null) ...[
                  SwitchListTile(
                    title: const Text('Analyze my well-being patterns'),
                    subtitle: const Text(
                      'Pause sentiment, risk scoring, and related sharing.',
                    ),
                    value: _consent!.allowWellbeingAnalysis,
                    onChanged: _isSavingConsent
                        ? null
                        : (value) => _saveConsent(
                              _consent!.copyWith(allowWellbeingAnalysis: value),
                            ),
                  ),
                  SwitchListTile(
                    title: const Text('Allow hosted AI replies'),
                    subtitle: const Text(
                      'Allows the configured AI provider to process recent chat messages.',
                    ),
                    value: _consent!.allowHostedChat,
                    onChanged: _isSavingConsent
                        ? null
                        : (value) => _saveConsent(
                              _consent!.copyWith(allowHostedChat: value),
                            ),
                  ),
                  SwitchListTile(
                    title: const Text('Share summary with parent'),
                    subtitle: const Text(
                      'A linked parent can view summaries and may receive an in-app alert after a sustained high pattern.',
                    ),
                    value: _consent!.shareSummaryWithParent,
                    onChanged: _isSavingConsent
                        ? null
                        : (value) => _saveConsent(
                              _consent!.copyWith(shareSummaryWithParent: value),
                            ),
                  ),
                  SwitchListTile(
                    title: const Text('Share with university support'),
                    subtitle: const Text(
                      'University counselors may receive a summary-only in-app alert after a sustained high pattern.',
                    ),
                    value: _consent!.shareWithUniversitySupport,
                    onChanged: _isSavingConsent
                        ? null
                        : (value) => _saveConsent(
                              _consent!
                                  .copyWith(shareWithUniversitySupport: value),
                            ),
                  ),
                  SwitchListTile(
                    title: const Text('Allow counselor referral requests'),
                    subtitle: const Text(
                      'Allows a counselor to receive your identity and request status when you ask for support. Chat messages are never shared.',
                    ),
                    value: _consent!.allowReferralDataShare,
                    onChanged: _isSavingConsent
                        ? null
                        : (value) => _saveConsent(
                              _consent!.copyWith(allowReferralDataShare: value),
                            ),
                  ),
                ] else
                  const ListTile(
                    title: Text('Privacy settings unavailable'),
                    subtitle: Text(
                        'Check your connection and reopen Profile to try again.'),
                  ),
              ],
            ),
          ),
          if (user?.role == 'student') ...[
            const SizedBox(height: 16),
            _parentAccessCard(),
          ],
          const SizedBox(height: 32),
          OutlinedButton.icon(
            onPressed: () async {
              await authProvider.logout();
              if (context.mounted) {
                Navigator.of(context).pushNamedAndRemoveUntil(
                  AppRoutes.login,
                  (route) => false,
                );
              }
            },
            icon: const Icon(Icons.logout, color: AppTheme.riskHigh),
            label: const Text('Log Out',
                style: TextStyle(color: AppTheme.riskHigh)),
            style: OutlinedButton.styleFrom(
              minimumSize: const Size.fromHeight(50),
              side: const BorderSide(color: AppTheme.riskHigh),
              shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(14)),
            ),
          ),
        ],
      ),
    );
  }

  Widget _parentAccessCard() {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Parent account access',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: 6),
            const Text(
              'Invite a parent by email. In development without email delivery, you can share a one-time code yourself. Linking does not share summaries unless you turn on the parent-sharing option above.',
            ),
            const SizedBox(height: 12),
            if (_isLoadingParents)
              const Center(child: CircularProgressIndicator())
            else if (_linkedParents.isEmpty)
              const Text('No parent account is linked yet.')
            else
              ..._linkedParents.map(
                (parent) => ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.family_restroom_outlined),
                  title: Text(parent.fullName),
                  subtitle: Text(parent.email),
                ),
              ),
            const SizedBox(height: 8),
            TextField(
              controller: _parentEmailController,
              keyboardType: TextInputType.emailAddress,
              decoration: const InputDecoration(
                labelText: 'Parent email',
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 10),
            FilledButton.icon(
              onPressed: _isInvitingParent ? null : _inviteParent,
              icon: const Icon(Icons.mail_outline),
              label: Text(
                _isInvitingParent ? 'Sending invite...' : 'Invite parent',
              ),
            ),
          ],
        ),
      ),
    );
  }
}
