/// Base URL for the FastAPI backend.
///
/// Override at build time using:
///   flutter run --dart-define=API_BASE_URL=http://your-server:8000
const String kApiBaseUrl = String.fromEnvironment(
  'API_BASE_URL',
  defaultValue: 'http://localhost:8000',
);
