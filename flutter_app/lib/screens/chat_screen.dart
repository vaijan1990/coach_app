import 'package:flutter/material.dart';

import '../models/api_responses.dart';
import '../models/message.dart';
import '../models/session_summary.dart';
import '../services/api_service.dart';
import 'summary_screen.dart';

/// The main chat screen where users interact with the AI career coach.
///
/// Manages the full session lifecycle: starting a session, exchanging
/// messages, and navigating to [SummaryScreen] when the session concludes.
class ChatScreen extends StatefulWidget {
  final ApiService apiService;

  const ChatScreen({super.key, required this.apiService});

  @override
  State<ChatScreen> createState() => _ChatScreenState();
}

class _ChatScreenState extends State<ChatScreen> {
  final List<Message> _messages = [];
  late final TextEditingController _controller;
  bool _isLoading = false;
  String? _sessionId;
  bool _sessionActive = false;
  bool _hasError = false;

  @override
  void initState() {
    super.initState();
    _controller = TextEditingController();
    _startSession();
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  /// Initialises the coaching session by calling the API and displaying
  /// the coach's opening message.
  Future<void> _startSession() async {
    setState(() {
      _hasError = false;
      _isLoading = true;
    });

    try {
      final response = await widget.apiService.startSession();
      setState(() {
        _sessionId = response.sessionId;
        _messages.insert(
          0,
          Message(
            text: response.message,
            sender: MessageSender.coach,
            timestamp: DateTime.now(),
          ),
        );
        _sessionActive = true;
        _isLoading = false;
      });
    } catch (_) {
      setState(() {
        _hasError = true;
        _isLoading = false;
      });
    }
  }

  /// Sends the user's message to the coach and handles the response.
  Future<void> _sendMessage() async {
    final text = _controller.text.trim();
    if (text.isEmpty || _sessionId == null || _isLoading) return;

    _controller.clear();

    setState(() {
      _isLoading = true;
      _messages.insert(
        0,
        Message(
          text: text,
          sender: MessageSender.user,
          timestamp: DateTime.now(),
        ),
      );
    });

    try {
      final response = await widget.apiService.sendMessage(_sessionId!, text);

      setState(() {
        _messages.insert(
          0,
          Message(
            text: response.message,
            sender: MessageSender.coach,
            timestamp: DateTime.now(),
          ),
        );
        _isLoading = false;
      });

      // Navigate to summary if the coach has concluded the session.
      if (response.summaryReady) {
        _navigateToSummary(response.summary);
      }
    } on SessionClosedException {
      // Session was closed server-side — navigate to summary.
      setState(() => _isLoading = false);
      _navigateToSummary(null);
    } catch (_) {
      setState(() => _isLoading = false);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: const Text('Failed to send message. Please try again.'),
            action: SnackBarAction(
              label: 'Retry',
              onPressed: () {
                // Re-insert the user text so they can resend.
                _controller.text = text;
              },
            ),
          ),
        );
      }
    }
  }

  /// Navigates to [SummaryScreen], passing along any available summary data.
  void _navigateToSummary(SummaryData? summary) {
    if (!mounted) return;

    SessionSummary? sessionSummary;
    if (summary != null && _sessionId != null) {
      // Convert SummaryData from ChatResponse into the SessionSummary model.
      sessionSummary = SessionSummary(
        sessionId: _sessionId!,
        actionItems: summary.actionItems
            .asMap()
            .entries
            .map((e) => ActionItem(index: e.key + 1, text: e.value))
            .toList(),
        recap: summary.recap,
      );
    }

    Navigator.of(context).pushReplacement(
      MaterialPageRoute(
        builder: (_) => SummaryScreen(summary: sessionSummary),
      ),
    );
  }

  // ---------------------------------------------------------------------------
  // Build helpers
  // ---------------------------------------------------------------------------

  Widget _buildMessageBubble(Message message) {
    final isUser = message.sender == MessageSender.user;
    return Align(
      alignment: isUser ? Alignment.centerRight : Alignment.centerLeft,
      child: Container(
        margin: const EdgeInsets.symmetric(vertical: 4, horizontal: 12),
        padding: const EdgeInsets.symmetric(vertical: 10, horizontal: 14),
        constraints: const BoxConstraints(maxWidth: 320),
        decoration: BoxDecoration(
          color: isUser ? Colors.blue[600] : Colors.grey[300],
          borderRadius: BorderRadius.only(
            topLeft: const Radius.circular(16),
            topRight: const Radius.circular(16),
            bottomLeft: Radius.circular(isUser ? 16 : 4),
            bottomRight: Radius.circular(isUser ? 4 : 16),
          ),
        ),
        child: Text(
          message.text,
          style: TextStyle(
            color: isUser ? Colors.white : Colors.black87,
            fontSize: 15,
          ),
        ),
      ),
    );
  }

  Widget _buildTypingBubble() {
    return Align(
      alignment: Alignment.centerLeft,
      child: Container(
        margin: const EdgeInsets.symmetric(vertical: 4, horizontal: 12),
        padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 16),
        decoration: BoxDecoration(
          color: Colors.grey[300],
          borderRadius: const BorderRadius.only(
            topLeft: Radius.circular(16),
            topRight: Radius.circular(16),
            bottomRight: Radius.circular(16),
            bottomLeft: Radius.circular(4),
          ),
        ),
        child: const Text(
          'Coach is typing…',
          style: TextStyle(
            color: Colors.black54,
            fontStyle: FontStyle.italic,
            fontSize: 14,
          ),
        ),
      ),
    );
  }

  Widget _buildErrorScreen() {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.error_outline, size: 64, color: Colors.red),
            const SizedBox(height: 16),
            const Text(
              'Could not start your coaching session.',
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600),
            ),
            const SizedBox(height: 8),
            const Text(
              'Please check your connection and try again.',
              textAlign: TextAlign.center,
              style: TextStyle(color: Colors.black54),
            ),
            const SizedBox(height: 24),
            ElevatedButton.icon(
              onPressed: _startSession,
              icon: const Icon(Icons.refresh),
              label: const Text('Try Again'),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildChatBody() {
    return Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 720),
        child: Column(
          children: [
            Expanded(
              child: ListView.builder(
                reverse: true,
                padding: const EdgeInsets.symmetric(vertical: 8),
                // When loading, prepend a typing bubble as item 0.
                itemCount: _isLoading ? _messages.length + 1 : _messages.length,
                itemBuilder: (context, index) {
                  if (_isLoading && index == 0) {
                    return _buildTypingBubble();
                  }
                  final messageIndex = _isLoading ? index - 1 : index;
                  return _buildMessageBubble(_messages[messageIndex]);
                },
              ),
            ),
            const Divider(height: 1),
            _buildInputRow(),
          ],
        ),
      ),
    );
  }

  Widget _buildInputRow() {
    final canSend = !_isLoading && _sessionId != null;
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
        child: Row(
          children: [
            Expanded(
              child: TextField(
                controller: _controller,
                enabled: canSend,
                textInputAction: TextInputAction.send,
                onSubmitted: canSend ? (_) => _sendMessage() : null,
                decoration: InputDecoration(
                  hintText: 'Type a message…',
                  border: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(24),
                    borderSide: BorderSide.none,
                  ),
                  filled: true,
                  fillColor: Colors.grey[100],
                  contentPadding: const EdgeInsets.symmetric(
                    horizontal: 16,
                    vertical: 10,
                  ),
                ),
              ),
            ),
            const SizedBox(width: 6),
            IconButton(
              onPressed: canSend ? _sendMessage : null,
              icon: const Icon(Icons.send),
              color: Colors.blue[600],
              tooltip: 'Send',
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
        title: const Text('AI Career Coach'),
        centerTitle: false,
        actions: [
          if (_sessionActive)
            Padding(
              padding: const EdgeInsets.only(right: 16),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Container(
                    width: 10,
                    height: 10,
                    decoration: const BoxDecoration(
                      color: Colors.green,
                      shape: BoxShape.circle,
                    ),
                  ),
                  const SizedBox(width: 6),
                  const Text(
                    'Session Active',
                    style: TextStyle(fontSize: 13, color: Colors.green),
                  ),
                ],
              ),
            ),
        ],
      ),
      body: _hasError ? _buildErrorScreen() : _buildChatBody(),
    );
  }
}
