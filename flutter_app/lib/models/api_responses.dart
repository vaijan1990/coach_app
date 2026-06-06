class StartSessionResponse {
  final String sessionId;
  final String message;

  const StartSessionResponse({
    required this.sessionId,
    required this.message,
  });

  factory StartSessionResponse.fromJson(Map<String, dynamic> json) =>
      StartSessionResponse(
        sessionId: json['session_id'] as String,
        message: json['message'] as String,
      );
}

class SummaryData {
  final List<String> actionItems;
  final String? recap;

  const SummaryData({required this.actionItems, this.recap});

  factory SummaryData.fromJson(Map<String, dynamic> json) => SummaryData(
        actionItems: (json['action_items'] as List<dynamic>).cast<String>(),
        recap: json['recap'] as String?,
      );
}

class ChatResponse {
  final String message;
  final bool summaryReady;
  final SummaryData? summary;

  const ChatResponse({
    required this.message,
    required this.summaryReady,
    this.summary,
  });

  factory ChatResponse.fromJson(Map<String, dynamic> json) => ChatResponse(
        message: json['message'] as String,
        summaryReady: json['summary_ready'] as bool,
        summary: json['summary'] != null
            ? SummaryData.fromJson(json['summary'] as Map<String, dynamic>)
            : null,
      );
}
