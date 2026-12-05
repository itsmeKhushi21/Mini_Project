# flutter_application_1

A new Flutter project.

## Source organization

The application code is split into Dart part files under `lib/` while keeping
one shared library for the existing in-memory demo state:

- `main.dart` - imports, part declarations, and app entry point
- `models.dart` - shared records, enums, and data helpers
- `core.dart` - application state, authentication, and role selection
- `admin.dart` - Admin dashboard and management screens
- `manager.dart` - Manager dashboard and management screens
- `citizen.dart` - Citizen screens and feedback flows
- `driver.dart` - Driver dashboard, tasks, issues, and profile screens
- `waste_detection_service.dart` - YOLO API client and typed detection responses
- `route_optimization_service.dart` - GA route API client and typed responses
- `fill_forecast_service.dart` - fill forecast API client and typed responses

## Getting Started

This project is a starting point for a Flutter application.

A few resources to get you started if this is your first Flutter project:

- [Learn Flutter](https://docs.flutter.dev/get-started/learn-flutter)
- [Write your first Flutter app](https://docs.flutter.dev/get-started/codelab)
- [Flutter learning resources](https://docs.flutter.dev/reference/learning-resources)

For help getting started with Flutter development, view the
[online documentation](https://docs.flutter.dev/), which offers tutorials,
samples, guidance on mobile development, and a full API reference.

## Waste image detection

The citizen "Upload Waste" screen posts selected or captured images to
`POST /algorithms/detect`. Set the backend origin with
`--dart-define=API_BASE_URL=...` when running the app. The default is
`http://127.0.0.1:8000` (suitable for Flutter Web/desktop on the backend
machine). For an Android emulator, use
`--dart-define=API_BASE_URL=http://10.0.2.2:8000`; physical devices need the
backend computer's LAN address. The Android debug build allows HTTP for local
development; release deployments should use HTTPS. Flutter Web must also be
allowed by the backend's `CORS_ALLOWED_ORIGINS`.

The backend requires a waste-trained YOLO checkpoint; see the backend README
for model setup. Without weights, the screen displays the API's explicit
configuration error rather than simulated results.

## Authentication

Citizen, Driver, and Manager sign-in use the shared `POST /auth/login` API and
the selected role. Set `--dart-define=API_BASE_URL=...` when running Flutter;
use `http://10.0.2.2:8000` for an Android emulator or the backend computer's
LAN address for a physical device. Citizen registration also uses the backend
registration endpoint. Admin demo sign-in remains local to the current app.

## Manager route optimization

The Manager menu includes **Route Optimization**. Enter the depot coordinates
and one or more bin IDs and coordinates, then choose **Optimize route**. The
screen calls the backend's `POST /algorithms/genetic` endpoint and displays the
returned bin order and travel distance; it does not use the in-memory demo bins.
Run the backend and configure `API_BASE_URL` as above. For Swagger testing and
the request/response format, see the backend README.

The Manager menu also includes **Fill-Level Forecast**, which submits entered
historical days and fill percentages to `POST /algorithms/forecast`. The backend
currently returns HTTP 503 because no trained LSTM model and scaler are
available; the screen displays that API error and does not show a fabricated
prediction. See the backend README for details.
