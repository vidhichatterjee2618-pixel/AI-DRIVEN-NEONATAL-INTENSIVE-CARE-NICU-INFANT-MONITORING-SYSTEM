import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'providers/monitoring_provider.dart';
import 'screens/main_navigation_screen.dart';
import 'services/history_service.dart';
import 'services/telemetry_service.dart';
import 'utils/constants.dart';

/// Application entry point.
///
/// Sets up:
///   1. `ChangeNotifierProvider<MonitoringProvider>` at the root so every
///      descendant widget can access monitoring state.
///   2. `MaterialApp` with the NICU medical theme.
///   3. `MainNavigationScreen` as the initial root shell.
///
/// Academic Proof-of-Concept — College PBL Project.
void main() {
  runApp(const NicuApp());
}

class NicuApp extends StatelessWidget {
  const NicuApp({super.key});

  @override
  Widget build(BuildContext context) {
    return ChangeNotifierProvider<MonitoringProvider>(
      // 'create' is called once; the provider lives for the app lifetime.
      create: (_) {
        final provider = MonitoringProvider();
        // Live replay: flutter run --dart-define=NICU_WS_URL=ws://10.0.2.2:8765
        const url = TelemetryService.configuredUrl;
        if (url.isNotEmpty) {
          provider.attachTelemetry(TelemetryService(url));
          HistoryService.liveSource = provider.loadSessionHistory;
        }
        return provider;
      },
      child: MaterialApp(
        title: AppConstants.appTitle,
        debugShowCheckedModeBanner: false,
        theme: ThemeData(
          colorScheme: ColorScheme.fromSeed(
            seedColor: AppConstants.primaryBlue,
            brightness: Brightness.light,
          ),
          useMaterial3: true,
          fontFamily: 'Roboto',
          scaffoldBackgroundColor: AppConstants.backgroundLight,
          cardTheme: CardThemeData(
            elevation: 2,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(16),
            ),
          ),
        ),
        home: const MainNavigationScreen(),
      ),
    );
  }
}
