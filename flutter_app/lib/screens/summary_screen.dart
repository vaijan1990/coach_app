import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:share_plus/share_plus.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../models/session_summary.dart';

/// Displays the session summary with action items, and provides options
/// to save the summary locally or share it via the platform share sheet.
class SummaryScreen extends StatelessWidget {
  final SessionSummary? summary;

  const SummaryScreen({super.key, this.summary});

  // ---------------------------------------------------------------------------
  // Actions
  // ---------------------------------------------------------------------------

  /// Persists the summary JSON to [SharedPreferences] and shows a confirmation
  /// [SnackBar].
  Future<void> _saveSummary(BuildContext context) async {
    final s = summary;
    if (s == null) return;

    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(
      'session_summary_${s.sessionId}',
      jsonEncode(s.toJson()),
    );

    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Summary saved')),
      );
    }
  }

  /// Invokes the platform native share sheet with the formatted summary text.
  void _shareSummary() {
    final s = summary;
    if (s == null) return;

    Share.share(_buildShareText(s));
  }

  // ---------------------------------------------------------------------------
  // Helpers
  // ---------------------------------------------------------------------------

  /// Formats the summary into a human-readable string suitable for sharing.
  String _buildShareText(SessionSummary s) {
    final buffer = StringBuffer();
    buffer.writeln('My Career Coaching Summary');
    buffer.writeln();
    buffer.writeln('Action Items:');
    for (final item in s.actionItems) {
      buffer.writeln('${item.index}. ${item.text}');
    }
    if (s.recap != null && s.recap!.isNotEmpty) {
      buffer.writeln();
      buffer.write(s.recap);
    }
    return buffer.toString();
  }

  // ---------------------------------------------------------------------------
  // Build helpers
  // ---------------------------------------------------------------------------

  Widget _buildNoSummary() {
    return const Center(
      child: Padding(
        padding: EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.summarize_outlined, size: 64, color: Colors.grey),
            SizedBox(height: 16),
            Text(
              'No summary available',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600),
              textAlign: TextAlign.center,
            ),
            SizedBox(height: 8),
            Text(
              'Complete a coaching session to see your action items here.',
              style: TextStyle(color: Colors.black54),
              textAlign: TextAlign.center,
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildSummaryBody(SessionSummary s) {
    return Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 720),
        child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Expanded(
          child: ListView(
            padding: const EdgeInsets.all(16),
            children: [
              // Optional recap section
              if (s.recap != null && s.recap!.isNotEmpty) ...[
                Text(
                  s.recap!,
                  style: const TextStyle(
                    fontSize: 15,
                    color: Colors.black87,
                    height: 1.5,
                  ),
                ),
                const SizedBox(height: 20),
                const Divider(),
                const SizedBox(height: 8),
              ],

              // Action items header
              const Text(
                'Action Items',
                style: TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.w700,
                ),
              ),
              const SizedBox(height: 12),

              // Numbered action item list
              ...s.actionItems.map(
                (item) => ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: CircleAvatar(
                    radius: 14,
                    backgroundColor: Colors.blue[600],
                    child: Text(
                      '${item.index}',
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 13,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                  title: Text(
                    item.text,
                    style: const TextStyle(fontSize: 15, height: 1.4),
                  ),
                ),
              ),
            ],
          ),
        ),

        // Bottom action bar
        const Divider(height: 1),
        SafeArea(
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
            child: Builder(
              builder: (context) => Row(
                children: [
                  Expanded(
                    child: ElevatedButton.icon(
                      onPressed: () => _saveSummary(context),
                      icon: const Icon(Icons.save_alt),
                      label: const Text('Save'),
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: OutlinedButton.icon(
                      onPressed: _shareSummary,
                      icon: const Icon(Icons.share),
                      label: const Text('Share'),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Session Summary'),
        centerTitle: false,
      ),
      body: summary == null ? _buildNoSummary() : _buildSummaryBody(summary!),
    );
  }
}
