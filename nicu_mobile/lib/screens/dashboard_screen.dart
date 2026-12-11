import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import '../models/monitoring_model.dart';
import '../providers/monitoring_provider.dart';
import '../services/telemetry_service.dart';
import '../utils/constants.dart';
import '../utils/formatters.dart';
import '../widgets/alert_banner.dart';
import '../widgets/metric_card.dart';
import '../widgets/status_badge.dart';

/// DashboardScreen — the main screen of the NICU Infant Monitoring application.
///
/// This screen is a [StatefulWidget] because it needs to trigger the initial
/// data load inside [initState] exactly once when the screen first appears.
///
/// Architecture (for viva explanation):
///   main.dart  →  `ChangeNotifierProvider<MonitoringProvider>`
///                       ↓  (provides state to widget tree)
///              DashboardScreen  →  `Consumer<MonitoringProvider>`
///                                       ↓  (rebuilds on data change)
///                                   _buildBody()  →  MetricCard / AlertBanner
///
/// The screen itself never loads JSON or touches files directly.
/// All state changes go through [MonitoringProvider].
///
/// Academic Proof-of-Concept — College PBL Project.
/// NOT a clinically validated medical device.
class DashboardScreen extends StatefulWidget {
  const DashboardScreen({super.key});

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  @override
  void initState() {
    super.initState();
    // Schedule the initial data load for after the first frame so the widget
    // tree is fully built before we call notifyListeners().
    // Using 'listen: false' here because we do not need to rebuild on this call.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      context.read<MonitoringProvider>().loadInitialData();
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppConstants.backgroundLight,
      appBar: _buildAppBar(context),
      body: Consumer<MonitoringProvider>(
        builder: (context, provider, _) => _buildBody(context, provider),
      ),
      floatingActionButton: _SimulationFab(),
    );
  }

  // ── App Bar ──────────────────────────────────────────────────────────────

  AppBar _buildAppBar(BuildContext context) {
    return AppBar(
      backgroundColor: AppConstants.primaryBlue,
      foregroundColor: Colors.white,
      elevation: 0,
      title: const Text(
        AppConstants.dashboardTitle,
        style: TextStyle(
          fontSize: 18,
          fontWeight: FontWeight.w700,
          letterSpacing: 0.3,
        ),
      ),
      actions: [
        // Demo data badge in the app bar — always visible
        Container(
          margin: const EdgeInsets.symmetric(vertical: 10, horizontal: 8),
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
          decoration: BoxDecoration(
            color: Colors.white.withAlpha(38),
            borderRadius: BorderRadius.circular(8),
            border: Border.all(color: Colors.white.withAlpha(100), width: 1),
          ),
          child: const Text(
            'DEMO',
            style: TextStyle(
              fontSize: 10,
              fontWeight: FontWeight.bold,
              color: Colors.white,
              letterSpacing: 1.0,
            ),
          ),
        ),
      ],
    );
  }

  // ── Body: routes to correct state view ───────────────────────────────────

  Widget _buildBody(BuildContext context, MonitoringProvider provider) {
    if (provider.isLive && !provider.hasData) {
      return _LiveWaitingView(provider: provider);
    }
    if (provider.isLoading || (!provider.hasData && provider.errorMessage == null)) {
      return _LoadingView();
    }

    if (provider.errorMessage != null && !provider.hasData) {
      return _ErrorView(
        message: provider.errorMessage!,
        onRetry: provider.loadInitialData,
      );
    }

    if (!provider.hasData) {
      return _EmptyView(onLoad: provider.loadInitialData);
    }

    return _DataView(data: provider.data!, provider: provider);
  }
}

// ════════════════════════════════════════════════════════════════════════════
// State sub-views
// ════════════════════════════════════════════════════════════════════════════

/// Shown while [MonitoringProvider.loadInitialData] is in progress.
class _LoadingView extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    return const Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          CircularProgressIndicator(color: AppConstants.primaryBlue),
          SizedBox(height: 20),
          Text(
            'Loading monitoring data…',
            style: TextStyle(color: Colors.grey, fontSize: 14),
          ),
        ],
      ),
    );
  }
}

/// Shown when loading failed and no cached data is available.
class _ErrorView extends StatelessWidget {
  final String message;
  final VoidCallback onRetry;

  const _ErrorView({required this.message, required this.onRetry});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.wifi_off_rounded,
                size: 56, color: AppConstants.statusWarning),
            const SizedBox(height: 16),
            const Text(
              'Could not load monitoring data',
              style: TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w600,
                  color: Color(0xFF1A1A2E)),
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 8),
            Text(
              message,
              style:
                  const TextStyle(fontSize: 12, color: Colors.grey),
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 24),
            ElevatedButton.icon(
              onPressed: onRetry,
              icon: const Icon(Icons.refresh_rounded),
              label: const Text('Retry'),
              style: ElevatedButton.styleFrom(
                backgroundColor: AppConstants.primaryBlue,
                foregroundColor: Colors.white,
                shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(10)),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Shown when the provider has no data and no error (cold start).
class _EmptyView extends StatelessWidget {
  final VoidCallback onLoad;

  const _EmptyView({required this.onLoad});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.monitor_heart_outlined,
              size: 60, color: AppConstants.statusInactive),
          const SizedBox(height: 16),
          const Text('No monitoring data yet.',
              style: TextStyle(fontSize: 15, color: Colors.grey)),
          const SizedBox(height: 20),
          OutlinedButton.icon(
            onPressed: onLoad,
            icon: const Icon(Icons.download_rounded),
            label: const Text('Load Demo Data'),
          ),
        ],
      ),
    );
  }
}

// ════════════════════════════════════════════════════════════════════════════
// Main data view — rendered when provider.hasData == true
// ════════════════════════════════════════════════════════════════════════════

class _DataView extends StatelessWidget {
  final MonitoringModel data;
  final MonitoringProvider provider;

  const _DataView({required this.data, required this.provider});

  @override
  Widget build(BuildContext context) {
    final vitals = data.vitals;
    final pose = data.pose;
    final alert = data.alert;

    return RefreshIndicator(
      color: AppConstants.primaryBlue,
      onRefresh: provider.refresh,
      child: CustomScrollView(
        physics: const AlwaysScrollableScrollPhysics(),
        slivers: [
          // ── Patient / session header ──────────────────────────────────
          SliverToBoxAdapter(
            child: _PatientHeader(data: data, provider: provider),
          ),

          // ── Live replay link / signal status (live mode only) ──────────
          if (provider.isLive)
            SliverToBoxAdapter(child: LiveStatusStrip(provider: provider)),

          // ── Alert banner (only when active) ──────────────────────────
          SliverToBoxAdapter(
            child: AlertBanner(
              isActive: alert?.isActive ?? false,
              severity: alert?.severity,
              message: alert?.message,
              timestamp: data.timestamp,
            ),
          ),

          // ── Metric cards grid ─────────────────────────────────────────
          SliverPadding(
            padding:
                const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
            sliver: SliverGrid(
              gridDelegate:
                  const SliverGridDelegateWithFixedCrossAxisCount(
                crossAxisCount: 2,
                crossAxisSpacing: 12,
                mainAxisSpacing: 12,
                // childAspectRatio drives card height on every screen size.
                // 0.95 gives enough vertical room for title + value + badge
                // without overflowing on compact Android screens (360 dp wide).
                childAspectRatio: 0.95,
              ),
              delegate: SliverChildListDelegate([
                // 1. Respiration Rate
                vitals != null
                    ? MetricCard(
                        title: 'Respiration Rate',
                        value: AppFormatters.formatRespirationRate(
                            vitals.respirationRate),
                        icon: Icons.air_rounded,
                        accentColor: AppConstants.primaryLight,
                        subtitle: 'Ref: 30–60 bpm (academic)',
                        highlightValue: true,
                        badge: _respirationBadge(vitals.respirationRate),
                      )
                    : const UnavailableMetricCard(
                        title: 'Respiration Rate',
                        icon: Icons.air_rounded,
                      ),

                // 2. Stress Score
                vitals != null
                    ? MetricCard(
                        title: 'Stress Score',
                        value: AppFormatters.formatStressScore(
                            vitals.stressScore),
                        icon: Icons.monitor_heart_rounded,
                        accentColor: AppConstants.accentTeal,
                        subtitle: 'Scale 0–100 (backend defined)',
                        badge: StatusBadge.fromSeverity(
                          _stressSeverity(vitals.stressScore),
                        ),
                      )
                    : const UnavailableMetricCard(
                        title: 'Stress Score',
                        icon: Icons.monitor_heart_rounded,
                      ),

                // 3. Posture
                // null / empty / blank means "not reported": show it as
                // unavailable instead of a misleading Warning badge.
                vitals != null && _hasText(vitals.posture)
                    ? MetricCard(
                        title: 'Posture',
                        value: AppFormatters.capitalize(vitals.posture),
                        icon: Icons.accessibility_new_rounded,
                        accentColor: const Color(0xFF7B1FA2),
                        badge: StatusBadge.fromSeverity(
                          vitals.posture?.toLowerCase() == 'normal'
                              ? 'normal'
                              : 'warning',
                        ),
                      )
                    : const UnavailableMetricCard(
                        title: 'Posture',
                        icon: Icons.accessibility_new_rounded,
                      ),

                // 4. Movement Status
                // null / empty / blank means "not reported": show it as
                // unavailable instead of a misleading Warning badge.
                vitals != null && _hasText(vitals.movementStatus)
                    ? MetricCard(
                        title: 'Movement Status',
                        value: AppFormatters.capitalize(
                            vitals.movementStatus),
                        icon: Icons.directions_run_rounded,
                        accentColor: const Color(0xFF0288D1),
                        badge: StatusBadge.fromSeverity(
                          vitals.movementStatus?.toLowerCase() == 'normal'
                              ? 'normal'
                              : 'warning',
                        ),
                      )
                    : const UnavailableMetricCard(
                        title: 'Movement Status',
                        icon: Icons.directions_run_rounded,
                      ),

                // 5. Anomaly Detection
                // A null flag means "not reported": show it as unavailable,
                // never as "None" / Normal.
                vitals != null && vitals.anomalyDetected != null
                    ? MetricCard(
                        title: 'Anomaly Detection',
                        value: vitals.anomalyDetected == true
                            ? 'Detected'
                            : 'None',
                        icon: Icons.radar_rounded,
                        accentColor: vitals.anomalyDetected == true
                            ? AppConstants.statusCritical
                            : AppConstants.statusNormal,
                        badge: StatusBadge.fromAnomaly(
                            vitals.anomalyDetected),
                      )
                    : const UnavailableMetricCard(
                        title: 'Anomaly Detection',
                        icon: Icons.radar_rounded,
                      ),

                // 6. Orientation (from pose data)
                pose != null
                    ? MetricCard(
                        title: 'Orientation',
                        value: AppFormatters.capitalize(pose.orientation),
                        icon: AppFormatters.getOrientationIcon(
                            pose.orientation),
                        accentColor: const Color(0xFF455A64),
                        subtitle: 'Body position estimate',
                      )
                    : const UnavailableMetricCard(
                        title: 'Orientation',
                        icon: Icons.hotel_rounded,
                      ),
              ]),
            ),
          ),

          // ── Academic disclaimer footer ─────────────────────────────────
          const SliverToBoxAdapter(child: _DisclaimerFooter()),

          // Bottom padding so the FAB does not overlap last card
          const SliverToBoxAdapter(child: SizedBox(height: 80)),
        ],
      ),
    );
  }

  // ── Helpers (pure functions — no side-effects) ───────────────────────────

  /// True when [value] holds displayable text (not null, empty or blank).
  static bool _hasText(String? value) =>
      value != null && value.trim().isNotEmpty;

  /// Returns a [StatusBadge] colour-coded for respiration rate.
  /// Uses academic reference ranges declared in [AppConstants].
  Widget? _respirationBadge(num? rate) {
    if (rate == null) return null;
    if (rate < AppConstants.normalMinRespirationRate ||
        rate > AppConstants.normalMaxRespirationRate) {
      return StatusBadge.fromSeverity('warning');
    }
    return StatusBadge.fromSeverity('normal');
  }

  /// Maps stress score to a severity string.
  /// Thresholds are defined in [AppConstants] and are for visualization only.
  String _stressSeverity(num? score) {
    if (score == null) return 'unknown';
    if (score > AppConstants.elevatedStressScore) return 'critical';
    if (score > AppConstants.normalMaxStressScore) return 'warning';
    return 'normal';
  }
}

// ════════════════════════════════════════════════════════════════════════════
// Reusable sub-widgets (private to this file)
// ════════════════════════════════════════════════════════════════════════════

/// Header card showing infant ID, data-source label, and last update time.
class _PatientHeader extends StatelessWidget {
  final MonitoringModel data;
  final MonitoringProvider provider;

  const _PatientHeader({required this.data, required this.provider});

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.fromLTRB(16, 16, 16, 4),
      padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 14),
      decoration: BoxDecoration(
        color: AppConstants.primaryBlue,
        borderRadius: BorderRadius.circular(16),
        boxShadow: [
          BoxShadow(
            color: AppConstants.primaryBlue.withAlpha(80),
            blurRadius: 10,
            offset: const Offset(0, 4),
          ),
        ],
      ),
      child: Row(
        children: [
          // Infant icon avatar
          Container(
            width: 48,
            height: 48,
            decoration: BoxDecoration(
              color: Colors.white.withAlpha(38),
              shape: BoxShape.circle,
            ),
            child: const Icon(Icons.child_care_rounded,
                color: Colors.white, size: 26),
          ),
          const SizedBox(width: 14),

          // Infant ID + source label
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  data.infantId ?? 'Unknown ID',
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 18,
                    fontWeight: FontWeight.bold,
                    letterSpacing: 0.5,
                  ),
                ),
                const SizedBox(height: 2),
                // Data source: clearly states MOCK/DEMO — never claims live
                Text(
                  provider.isLive
                      ? '● ${provider.dataSourceLabel}  •  ${provider.clipId ?? 'clip ?'}'
                      : provider.isSimulatedStreamActive
                          ? '● Simulation Active  •  ${AppConstants.demoDataLabel}'
                          : '◎ Static Mock  •  ${AppConstants.demoDataLabel}',
                  style: TextStyle(
                    color: Colors.white.withAlpha(200),
                    fontSize: 11,
                    letterSpacing: 0.2,
                  ),
                ),
              ],
            ),
          ),

          // Last updated timestamp column
          Column(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              const Text(
                'Last update',
                style: TextStyle(color: Colors.white60, fontSize: 10),
              ),
              const SizedBox(height: 2),
              Text(
                AppFormatters.formatTimeOnly(data.timestamp),
                style: const TextStyle(
                  color: Colors.white,
                  fontSize: 13,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

/// Human text for the backend signal status (never shows a missing rate as 0).
String liveStatusText(String? status) {
  switch (status) {
    case 'ok':
      return 'Estimate available';
    case 'warming_up':
      return 'Warming up: no estimate yet';
    case 'no_estimate':
      return 'No respiration estimate';
    case 'tracking_lost':
      return 'Tracking lost: no estimate';
    case 'invalid_input':
      return 'Invalid input frame';
    case 'ended':
      return 'Replay ended';
    default:
      return 'Waiting for telemetry';
  }
}

String liveConnectionText(BridgeConnection c) {
  switch (c) {
    case BridgeConnection.connected:
      return 'Connected';
    case BridgeConnection.connecting:
      return 'Connecting…';
    case BridgeConnection.disconnected:
      return 'Disconnected, retrying';
    case BridgeConnection.idle:
      return 'Not connected';
  }
}

/// Live link + session + signal status strip shown above the metric cards.
class LiveStatusStrip extends StatelessWidget {
  final MonitoringProvider provider;

  const LiveStatusStrip({super.key, required this.provider});

  @override
  Widget build(BuildContext context) {
    final connected = provider.connection == BridgeConnection.connected;
    final status = provider.signalStatus;
    final degraded = !connected ||
        status == 'tracking_lost' ||
        status == 'invalid_input' ||
        provider.sessionError != null;
    final color = degraded ? AppConstants.statusWarning : AppConstants.statusNormal;
    final ts = provider.sourceTimestamp;
    final parts = <String>[
      liveConnectionText(provider.connection),
      'Session ${provider.sessionId ?? '—'}',
      if (ts != null) 't=${ts.toStringAsFixed(1)} s',
      provider.sessionError != null
          ? 'Replay failed: ${provider.sessionError}'
          : liveStatusText(status),
    ];
    return Container(
      key: const Key('live-status-strip'),
      margin: const EdgeInsets.fromLTRB(16, 8, 16, 0),
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      decoration: BoxDecoration(
        color: color.withAlpha(30),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: color.withAlpha(120)),
      ),
      child: Row(
        children: [
          Icon(connected ? Icons.wifi_tethering : Icons.portable_wifi_off,
              size: 16, color: color),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              parts.join('  •  '),
              style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600),
            ),
          ),
        ],
      ),
    );
  }
}

/// Live mode before the first record of a session (or after a failed replay).
class _LiveWaitingView extends StatelessWidget {
  final MonitoringProvider provider;

  const _LiveWaitingView({required this.provider});

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        LiveStatusStrip(provider: provider),
        const SizedBox(height: 32),
        if (provider.sessionError == null)
          const Center(child: CircularProgressIndicator())
        else
          const Icon(Icons.error_outline, size: 40, color: AppConstants.statusCritical),
        const SizedBox(height: 16),
        Center(
          child: Text(
            provider.sessionError != null
                ? 'The replay could not be read. Check the video path on the bridge.'
                : 'Waiting for live replay telemetry from ${provider.connectionDetail ?? TelemetryService.configuredUrl}',
            textAlign: TextAlign.center,
          ),
        ),
      ],
    );
  }
}

/// Academic disclaimer footer — always visible at the bottom of the screen.
class _DisclaimerFooter extends StatelessWidget {
  const _DisclaimerFooter();

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(24, 8, 24, 4),
      child: Text(
        AppConstants.academicDisclaimer,
        textAlign: TextAlign.center,
        style: TextStyle(
          fontSize: 10,
          color: Colors.grey.shade500,
          height: 1.6,
        ),
      ),
    );
  }
}

/// Floating Action Button that toggles the demo simulation.
/// Extracted as its own widget so it can read the provider independently,
/// meaning only the FAB rebuilds when simulation state changes — not the whole
/// scaffold.
class _SimulationFab extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    return Consumer<MonitoringProvider>(
      builder: (context, provider, _) {
        final isActive = provider.isSimulatedStreamActive;
        return FloatingActionButton.extended(
          onPressed: provider.hasData ? provider.toggleSimulation : null,
          backgroundColor:
              isActive ? AppConstants.statusWarning : AppConstants.primaryBlue,
          foregroundColor: Colors.white,
          icon: Icon(
            isActive ? Icons.pause_circle_outline_rounded : Icons.play_circle_outline_rounded,
          ),
          label: Text(
            isActive ? 'Stop Simulation' : 'Start Simulation',
            style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
          ),
          tooltip: 'Toggle demo data simulation',
        );
      },
    );
  }
}
