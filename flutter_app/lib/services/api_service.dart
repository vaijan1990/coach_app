import 'dart:convert';

import 'package:http/http.dart' as http;

import '../models/api_responses.dart';
import '../models/session_summary.dart';

// Custom exception classes

class SessionCreationException implements Exception {
  final String message;
  const SessionCreationException(this.message);

  @override
  String toString() => 'SessionCreationException: $message';
}

class ChatException implements Exception {
  final String message;
  const ChatException(this.message);

  @override
  String toString() => 'ChatException: $message';
}

class NetworkException implements Exception {
  final String message;
  const NetworkException(this.message);

  @override
  String toString() => 'NetworkException: $message';
}

class SessionClosedException implements Exception {
  final String message;
  const SessionClosedException(this.message);

  @override
  String toString() => 'SessionClosedException: $message';
}

// ApiService

class ApiService {
  final String baseUrl;
  final http.Client _client;

  ApiService({
    this.baseUrl = 'http://localhost:8000',
    http.Client? client,
  }) : _client = client ?? http.Client();

  /// Starts a new coaching session.
  ///
  /// Returns a [StartSessionResponse] containing the session ID and the
  /// coach's opening message.
  ///
  /// Throws [SessionCreationException] on non-2xx responses.
  /// Throws [NetworkException] on network/IO errors.
  Future<StartSessionResponse> startSession() async {
    try {
      final response = await _client.post(
        Uri.parse('$baseUrl/session/start'),
        headers: {'Content-Type': 'application/json'},
      );

      if (response.statusCode >= 200 && response.statusCode < 300) {
        return StartSessionResponse.fromJson(
          jsonDecode(response.body) as Map<String, dynamic>,
        );
      } else {
        throw SessionCreationException(
          'Failed to start session: ${response.statusCode}',
        );
      }
    } on SessionCreationException {
      rethrow;
    } catch (e) {
      throw NetworkException('Network error: $e');
    }
  }

  /// Sends a user message to an active session and returns the coach's reply.
  ///
  /// Returns a [ChatResponse] with the coach's message and optional summary.
  ///
  /// Throws [SessionClosedException] on 409 Conflict (session already closed).
  /// Throws [ChatException] on other non-2xx responses.
  /// Throws [NetworkException] on network/IO errors.
  Future<ChatResponse> sendMessage(String sessionId, String message) async {
    try {
      final response = await _client.post(
        Uri.parse('$baseUrl/session/$sessionId/chat'),
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode({'message': message}),
      );

      if (response.statusCode >= 200 && response.statusCode < 300) {
        return ChatResponse.fromJson(
          jsonDecode(response.body) as Map<String, dynamic>,
        );
      } else if (response.statusCode == 409) {
        throw SessionClosedException('Session is closed');
      } else {
        throw ChatException('Chat failed: ${response.statusCode}');
      }
    } on SessionClosedException {
      rethrow;
    } on ChatException {
      rethrow;
    } catch (e) {
      throw NetworkException('Network error: $e');
    }
  }

  /// Retrieves the summary for a completed session.
  ///
  /// Returns a [SessionSummary] with action items and optional recap.
  ///
  /// Throws [ChatException] on non-2xx responses.
  /// Throws [NetworkException] on network/IO errors.
  Future<SessionSummary> getSummary(String sessionId) async {
    try {
      final response = await _client.get(
        Uri.parse('$baseUrl/session/$sessionId/summary'),
        headers: {'Content-Type': 'application/json'},
      );

      if (response.statusCode >= 200 && response.statusCode < 300) {
        return SessionSummary.fromJson(
          jsonDecode(response.body) as Map<String, dynamic>,
        );
      } else {
        throw ChatException('Failed to get summary: ${response.statusCode}');
      }
    } on ChatException {
      rethrow;
    } catch (e) {
      throw NetworkException('Network error: $e');
    }
  }
}
