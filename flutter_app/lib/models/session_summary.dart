class ActionItem {
  final int index;
  final String text;

  const ActionItem({required this.index, required this.text});
}

class SessionSummary {
  final String sessionId;
  final List<ActionItem> actionItems;
  final String? recap;

  const SessionSummary({
    required this.sessionId,
    required this.actionItems,
    this.recap,
  });

  factory SessionSummary.fromJson(Map<String, dynamic> json) {
    final items = (json['action_items'] as List<dynamic>)
        .asMap()
        .entries
        .map((e) => ActionItem(index: e.key + 1, text: e.value as String))
        .toList();
    return SessionSummary(
      sessionId: json['session_id'] as String,
      actionItems: items,
      recap: json['recap'] as String?,
    );
  }

  Map<String, dynamic> toJson() => {
        'session_id': sessionId,
        'action_items': actionItems.map((item) => item.text).toList(),
        if (recap != null) 'recap': recap,
      };
}
