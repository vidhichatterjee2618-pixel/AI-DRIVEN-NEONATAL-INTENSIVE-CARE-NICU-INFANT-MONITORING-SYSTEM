import 'package:flutter/material.dart';

import 'screens/alerts_screen.dart';
import 'screens/dashboard_screen.dart';
import 'screens/history_screen.dart';
import 'services/telemetry_service.dart';
import 'theme.dart';

void main() {
  runApp(const NicuMonitorApp());
}

class NicuMonitorApp extends StatefulWidget {
  const NicuMonitorApp({super.key});

  @override
  State<NicuMonitorApp> createState() => _NicuMonitorAppState();
}

class _NicuMonitorAppState extends State<NicuMonitorApp> {
  final TelemetryService _service = TelemetryService();
  int _tab = 0;

  static const _titles = ['Dashboard', 'History', 'Alerts'];

  @override
  void initState() {
    super.initState();
    _service.connect();
  }

  @override
  void dispose() {
    _service.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'NICU Monitor (Prototype)',
      debugShowCheckedModeBanner: false,
      theme: buildTheme(),
      home: Scaffold(
        appBar: AppBar(
          title: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                _titles[_tab],
                style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w600),
              ),
              const Text(
                'ACADEMIC PROTOTYPE — NOT A MEDICAL DEVICE',
                style: TextStyle(fontSize: 9.5, color: kWarn, letterSpacing: 0.4),
              ),
            ],
          ),
        ),
        body: IndexedStack(
          index: _tab,
          children: [
            DashboardScreen(service: _service),
            HistoryScreen(service: _service),
            AlertsScreen(service: _service),
          ],
        ),
        bottomNavigationBar: NavigationBar(
          selectedIndex: _tab,
          onDestinationSelected: (i) => setState(() => _tab = i),
          destinations: const [
            NavigationDestination(icon: Icon(Icons.monitor_heart), label: 'Dashboard'),
            NavigationDestination(icon: Icon(Icons.history), label: 'History'),
            NavigationDestination(icon: Icon(Icons.notifications_active), label: 'Alerts'),
          ],
        ),
      ),
    );
  }
}