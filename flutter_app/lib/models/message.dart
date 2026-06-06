enum MessageSender { user, coach }

class Message {
  final String text;
  final MessageSender sender;
  final DateTime timestamp;

  const Message({
    required this.text,
    required this.sender,
    required this.timestamp,
  });
}
