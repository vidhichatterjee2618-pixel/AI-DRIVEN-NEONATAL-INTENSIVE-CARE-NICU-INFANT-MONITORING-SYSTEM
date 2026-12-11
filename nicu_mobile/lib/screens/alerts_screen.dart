import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import '../models/alert_model.dart';
import '../providers/monitoring_provider.dart';
import '../utils/constants.dart';
import '../utils/formatters.dart';
import '../widgets/status_badge.dart';

/// Representation of a caregiver alert entry in the history log.
class AlertRecord {
  final String id;
  final String severity;
  final String category;
  final String message;
  final int timestamp;
  final bool isRead;

  const AlertRecord({
    required this.id,
    required this.severity,
    required this.category,
    required this.message,
    required this.timestamp,
    this.isRead = false,
  });

  AlertRecord copyWith({
    String? id,
    String? severity,
    String? category,
    String? message,
    int? timestamp,
    bool? isRead,
  }) {
    return AlertRecord(
      id: id ?? this.id,
      severity: severity ?? this.severity,
      category: category ?? this.category,
      message: message ?? this.message,
      timestamp: timestamp ?? this.timestamp,
      isRead: isRead ?? this.isRead,
    );
  }
}

/// AlertsScreen — Step 5B implementation for Caregiver Alerts.
///
/// Displays:
///   - Active alert status banner (connected to [MonitoringProvider])
///   - Summary counts (Active, Unread, Total)
///   - Filter chips (All, Unread, Critical, Warning)
///   - Alert history list with severity chips, timestamps, categories, and read/unread status
///   - Empty state when no alerts match the filter
///   - Academic & simulated data labels throughout
///
/// Academic Proof-of-Concept — College PBL Project.
class AlertsScreen extends StatefulWidget {
  const AlertsScreen({super.key});

  @override
  State<AlertsScreen> createState() => _AlertsScreenState();
}

class _AlertsScreenState extends State<AlertsScreen> {
  String _selectedFilter = 'All'; // 'All', 'Unread', 'Critical', 'Warning'

  // Simulated alert history records for academic demonstration
  late List<AlertRecord> _alertHistory;

  // Read state of live bridge events (keyed by unique event_id).
  final Set<String> _readLiveIds = {};
  List<String> _liveIds = const [];

  /// Live bridge events when connected to a replay; the demo list otherwise.
  List<AlertRecord> _effectiveAlerts(MonitoringProvider provider) {
    if (!provider.isLive) return _alertHistory;
    final live = provider.liveEvents;
    _liveIds = [for (final e in live) e.eventId];
    return [
      for (final e in live)
        AlertRecord(
          id: e.eventId,
          severity: e.severity,
          category: e.category,
          message: e.isTest && !e.message.startsWith('TEST')
              ? 'TEST: ${e.message}'
              : e.message,
          timestamp: e.wallTs ?? 0,
          isRead: _readLiveIds.contains(e.eventId),
        ),
    ];
  }

  @override
  void initState() {
    super.initState();
    _alertHistory = _buildInitialDemoAlerts();
  }

  List<AlertRecord> _buildInitialDemoAlerts() {
    // Current demo reference time (e.g. aligned with mock timestamp 1794500000)
    const baseTime = 1794500000;
    return [
      const AlertRecord(
        id: 'alt-001',
        severity: 'critical',
        category: 'Respiration',
        message: 'Respiration rate dropped to 26 bpm (simulated apnea indicator)',
        timestamp: baseTime - 120, // 2 mins ago
        isRead: false,
      ),
      const AlertRecord(
        id: 'alt-002',
        severity: 'warning',
        category: 'Movement',
        message: 'Elevated motion and tremor detected in upper limb ROI',
        timestamp: baseTime - 600, // 10 mins ago
        isRead: false,
      ),
      const AlertRecord(
        id: 'alt-003',
        severity: 'warning',
        category: 'Posture',
        message: 'Prolonged prone posture observed for > 20 minutes',
        timestamp: baseTime - 1800, // 30 mins ago
        isRead: true,
      ),
      const AlertRecord(
        id: 'alt-004',
        severity: 'normal',
        category: 'System',
        message: 'Camera stream and pose tracking synchronized with edge node',
        timestamp: baseTime - 3600, // 1 hour ago
        isRead: true,
      ),
    ];
  }

  void _toggleReadStatus(String id) {
    if (_liveIds.contains(id)) {
      setState(() {
        if (!_readLiveIds.remove(id)) _readLiveIds.add(id);
      });
      return;
    }
    setState(() {
      _alertHistory = _alertHistory.map((item) {
        if (item.id == id) {
          return item.copyWith(isRead: !item.isRead);
        }
        return item;
      }).toList();
    });
  }

  void _markAllAsRead() {
    setState(() {
      _readLiveIds.addAll(_liveIds);
      _alertHistory = _alertHistory.map((item) => item.copyWith(isRead: true)).toList();
    });
  }

  List<AlertRecord> _getFilteredAlerts(List<AlertRecord> all) {
    switch (_selectedFilter) {
      case 'Unread':
        return all.where((a) => !a.isRead).toList();
      case 'Critical':
        return all
            .where((a) => a.severity.toLowerCase() == 'critical')
            .toList();
      case 'Warning':
        return all
            .where((a) => a.severity.toLowerCase() == 'warning')
            .toList();
      case 'All':
      default:
        return all;
    }
  }

  @override
  Widget build(BuildContext context) {
    return Consumer<MonitoringProvider>(
      builder: (context, provider, _) {
        final activeAlert = provider.data?.alert;
        final hasActiveLiveAlert = activeAlert?.isActive == true;
        // Monitoring data counts as available only when a snapshot exists,
        // vitals were reported and the alert status is known. Anything less
        // must never be presented as "normal".
        final hasMonitoringData = provider.data != null &&
            provider.data!.vitals != null &&
            activeAlert?.isActive != null;
        final allAlerts = _effectiveAlerts(provider);
        final unreadCount = allAlerts.where((a) => !a.isRead).length;
        final filteredAlerts = _getFilteredAlerts(allAlerts);

        return Scaffold(
          backgroundColor: AppConstants.backgroundLight,
          appBar: AppBar(
            backgroundColor: AppConstants.primaryBlue,
            foregroundColor: Colors.white,
            elevation: 0,
            title: const Text(
              'Caregiver Alerts',
              style: TextStyle(
                fontSize: 18,
                fontWeight: FontWeight.w700,
                letterSpacing: 0.3,
              ),
            ),
            actions: [
              if (unreadCount > 0)
                IconButton(
                  icon: const Icon(Icons.done_all_rounded, size: 20),
                  tooltip: 'Mark all as read',
                  onPressed: _markAllAsRead,
                ),
              Container(
                margin: const EdgeInsets.symmetric(vertical: 10, horizontal: 8),
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                decoration: BoxDecoration(
                  color: Colors.white.withAlpha(38),
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(
                    color: Colors.white.withAlpha(100),
                    width: 1,
                  ),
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
          ),
          body: RefreshIndicator(
            onRefresh: () async {
              await provider.refresh();
            },
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
              children: [
                // 1. Live telemetry alert banner (if active in provider)
                _buildActiveAlertSection(
                  activeAlert,
                  provider.data?.timestamp,
                  hasMonitoringData,
                ),

                const SizedBox(height: 16),

                // 2. Summary & section header card
                _buildSummaryHeaderCard(
                  totalAlerts: allAlerts.length,
                  unreadCount: unreadCount,
                  hasActiveLiveAlert: hasActiveLiveAlert,
                  hasMonitoringData: hasMonitoringData,
                ),

                const SizedBox(height: 16),

                // 3. Filter chips
                _buildFilterChips(unreadCount),

                const SizedBox(height: 12),

                // 4. Alert history list or empty state
                if (filteredAlerts.isEmpty)
                  _buildEmptyState()
                else
                  ...filteredAlerts.map(
                    (alert) => _buildAlertItemCard(alert),
                  ),

                const SizedBox(height: 24),

                // 5. Academic & simulated disclaimer footer
                _buildDisclaimerFooter(),
              ],
            ),
          ),
        );
      },
    );
  }

  Widget _buildActiveAlertSection(
    AlertModel? alert,
    int? timestamp,
    bool hasMonitoringData,
  ) {
    final isActive = alert?.isActive == true;

    if (isActive) {
      final severity = alert?.severity ?? 'warning';
      final message = alert?.message ?? 'Active condition requires attention';
      final alertColor = AppFormatters.getSeverityColor(severity);

      return Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: alertColor.withAlpha(20),
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: alertColor.withAlpha(120), width: 1.5),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              padding: const EdgeInsets.all(8),
              decoration: BoxDecoration(
                color: alertColor,
                shape: BoxShape.circle,
              ),
              child: const Icon(
                Icons.warning_amber_rounded,
                color: Colors.white,
                size: 20,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Text(
                        'LIVE ALARM',
                        style: TextStyle(
                          fontSize: 11,
                          fontWeight: FontWeight.w800,
                          color: alertColor,
                          letterSpacing: 0.8,
                        ),
                      ),
                      const SizedBox(width: 8),
                      StatusBadge.fromSeverity(severity),
                      const Spacer(),
                      Text(
                        AppFormatters.formatTimeOnly(timestamp),
                        style: TextStyle(
                          fontSize: 11,
                          color: Colors.grey.shade700,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 6),
                  Text(
                    message,
                    style: const TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w600,
                      color: Color(0xFF1A1A2E),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      );
    }

    // No usable monitoring data: never present this as "normal".
    if (!hasMonitoringData) {
      return _buildDataUnavailableSection();
    }

    // Data is available and no alert is active: show normal status bar
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
      decoration: BoxDecoration(
        color: AppConstants.statusNormal.withAlpha(15),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(
          color: AppConstants.statusNormal.withAlpha(60),
          width: 1,
        ),
      ),
      child: const Row(
        children: [
          Icon(
            Icons.check_circle_rounded,
            color: AppConstants.statusNormal,
            size: 18,
          ),
          SizedBox(width: 10),
          Text(
            'All monitored vitals within simulated normal range',
            style: TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w600,
              color: AppConstants.statusNormal,
            ),
          ),
        ],
      ),
    );
  }

  /// Neutral grey status bar shown when there is no valid monitoring data.
  Widget _buildDataUnavailableSection() {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
      decoration: BoxDecoration(
        color: AppConstants.statusInactive.withAlpha(15),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(
          color: AppConstants.statusInactive.withAlpha(60),
          width: 1,
        ),
      ),
      child: const Row(
        children: [
          Icon(
            Icons.help_outline_rounded,
            color: AppConstants.statusInactive,
            size: 18,
          ),
          SizedBox(width: 10),
          Text(
            'Monitoring data unavailable',
            style: TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w600,
              color: AppConstants.statusInactive,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildSummaryHeaderCard({
    required int totalAlerts,
    required int unreadCount,
    required bool hasActiveLiveAlert,
    required bool hasMonitoringData,
  }) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withAlpha(10),
            blurRadius: 8,
            offset: const Offset(0, 2),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text(
                'Alerts Log & Management',
                style: TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.bold,
                  color: Color(0xFF1A1A2E),
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: AppConstants.primaryBlue.withAlpha(20),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: const Text(
                  'Patient: NICU_001',
                  style: TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w700,
                    color: AppConstants.primaryBlue,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            'Review active anomalies, posture warnings, and vital event logs.',
            style: TextStyle(
              fontSize: 12,
              color: Colors.grey.shade600,
              height: 1.3,
            ),
          ),
          const SizedBox(height: 14),
          Row(
            children: [
              _buildCountBadge(
                label: 'Active Alarms',
                count: hasActiveLiveAlert
                    ? '1'
                    : (hasMonitoringData ? '0' : '--'),
                color: hasActiveLiveAlert
                    ? AppConstants.statusCritical
                    : (hasMonitoringData
                        ? AppConstants.statusNormal
                        : AppConstants.statusInactive),
              ),
              const SizedBox(width: 8),
              _buildCountBadge(
                label: 'Unread',
                count: unreadCount.toString(),
                color: unreadCount > 0
                    ? AppConstants.primaryBlue
                    : AppConstants.statusInactive,
              ),
              const SizedBox(width: 8),
              _buildCountBadge(
                label: 'Total Logged',
                count: totalAlerts.toString(),
                color: AppConstants.statusInactive,
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildCountBadge({
    required String label,
    required String count,
    required Color color,
  }) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 6),
        decoration: BoxDecoration(
          color: color.withAlpha(15),
          borderRadius: BorderRadius.circular(8),
          border: Border.all(color: color.withAlpha(40)),
        ),
        child: Column(
          children: [
            Text(
              count,
              style: TextStyle(
                fontSize: 16,
                fontWeight: FontWeight.bold,
                color: color,
              ),
            ),
            const SizedBox(height: 2),
            Text(
              label,
              style: TextStyle(
                fontSize: 10,
                fontWeight: FontWeight.w500,
                color: Colors.grey.shade700,
              ),
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildFilterChips(int unreadCount) {
    final filters = [
      'All',
      'Unread',
      'Critical',
      'Warning',
    ];

    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      child: Row(
        children: filters.map((filter) {
          final isSelected = _selectedFilter == filter;
          String label = filter;
          if (filter == 'Unread' && unreadCount > 0) {
            label = 'Unread ($unreadCount)';
          }

          return Padding(
            padding: const EdgeInsets.only(right: 8),
            child: ChoiceChip(
              label: Text(label),
              selected: isSelected,
              onSelected: (selected) {
                if (selected) {
                  setState(() {
                    _selectedFilter = filter;
                  });
                }
              },
              selectedColor: AppConstants.primaryBlue,
              backgroundColor: Colors.white,
              labelStyle: TextStyle(
                fontSize: 12,
                fontWeight: isSelected ? FontWeight.w700 : FontWeight.w500,
                color: isSelected ? Colors.white : Colors.grey.shade800,
              ),
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(20),
                side: BorderSide(
                  color: isSelected
                      ? AppConstants.primaryBlue
                      : Colors.grey.shade300,
                ),
              ),
            ),
          );
        }).toList(),
      ),
    );
  }

  Widget _buildAlertItemCard(AlertRecord alert) {
    final severityColor = AppFormatters.getSeverityColor(alert.severity);

    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      decoration: BoxDecoration(
        color: alert.isRead ? Colors.white : Colors.blue.shade50.withAlpha(90),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(
          color: alert.isRead
              ? Colors.grey.shade200
              : AppConstants.primaryBlue.withAlpha(80),
          width: alert.isRead ? 1 : 1.5,
        ),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withAlpha(6),
            blurRadius: 4,
            offset: const Offset(0, 1),
          ),
        ],
      ),
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: () => _toggleReadStatus(alert.id),
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // Read / Unread bullet indicator
              Container(
                margin: const EdgeInsets.only(top: 4, right: 10),
                width: 8,
                height: 8,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: alert.isRead
                      ? Colors.transparent
                      : AppConstants.primaryBlue,
                ),
              ),

              // Severity Icon
              Container(
                padding: const EdgeInsets.all(6),
                decoration: BoxDecoration(
                  color: severityColor.withAlpha(25),
                  shape: BoxShape.circle,
                ),
                child: Icon(
                  AppFormatters.getSeverityIcon(alert.severity),
                  color: severityColor,
                  size: 18,
                ),
              ),

              const SizedBox(width: 10),

              // Content
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        StatusBadge.fromSeverity(alert.severity),
                        const SizedBox(width: 8),
                        Container(
                          padding: const EdgeInsets.symmetric(
                            horizontal: 6,
                            vertical: 1,
                          ),
                          decoration: BoxDecoration(
                            color: Colors.grey.shade200,
                            borderRadius: BorderRadius.circular(4),
                          ),
                          child: Text(
                            alert.category,
                            style: TextStyle(
                              fontSize: 10,
                              fontWeight: FontWeight.w600,
                              color: Colors.grey.shade700,
                            ),
                          ),
                        ),
                        const Spacer(),
                        Text(
                          AppFormatters.formatTimeOnly(alert.timestamp),
                          style: TextStyle(
                            fontSize: 11,
                            color: Colors.grey.shade600,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 6),
                    Text(
                      alert.message,
                      style: TextStyle(
                        fontSize: 13,
                        fontWeight: alert.isRead
                            ? FontWeight.normal
                            : FontWeight.w600,
                        color: const Color(0xFF1A1A2E),
                      ),
                    ),
                    const SizedBox(height: 6),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(
                          alert.isRead
                              ? 'Tap to mark unread'
                              : 'Tap to mark read',
                          style: TextStyle(
                            fontSize: 10,
                            color: Colors.grey.shade500,
                            fontStyle: FontStyle.italic,
                          ),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(
                            horizontal: 5,
                            vertical: 1,
                          ),
                          decoration: BoxDecoration(
                            color: Colors.amber.shade50,
                            borderRadius: BorderRadius.circular(4),
                            border: Border.all(
                              color: Colors.amber.shade200,
                              width: 0.5,
                            ),
                          ),
                          child: const Text(
                            'DEMO EVENT',
                            style: TextStyle(
                              fontSize: 9,
                              fontWeight: FontWeight.bold,
                              color: Colors.amber,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildEmptyState() {
    return Container(
      margin: const EdgeInsets.symmetric(vertical: 24),
      padding: const EdgeInsets.all(28),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: Colors.grey.shade200),
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: AppConstants.statusNormal.withAlpha(20),
              shape: BoxShape.circle,
            ),
            child: const Icon(
              Icons.notifications_off_outlined,
              size: 36,
              color: AppConstants.statusNormal,
            ),
          ),
          const SizedBox(height: 14),
          const Text(
            'No Alerts Found',
            style: TextStyle(
              fontSize: 16,
              fontWeight: FontWeight.bold,
              color: Color(0xFF1A1A2E),
            ),
          ),
          const SizedBox(height: 6),
          Text(
            _selectedFilter == 'All'
                ? 'No alerts recorded in the current session.'
                : 'No alerts match the "$_selectedFilter" filter.',
            textAlign: TextAlign.center,
            style: TextStyle(
              fontSize: 12,
              color: Colors.grey.shade600,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildDisclaimerFooter() {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: Colors.grey.shade200),
      ),
      child: Column(
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              const Icon(
                Icons.school_outlined,
                size: 14,
                color: AppConstants.primaryLight,
              ),
              const SizedBox(width: 6),
              Text(
                AppConstants.demoDataLabel,
                style: const TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.bold,
                  color: AppConstants.primaryLight,
                  letterSpacing: 0.5,
                ),
              ),
            ],
          ),
          const SizedBox(height: 4),
          const Text(
            AppConstants.academicDisclaimer,
            textAlign: TextAlign.center,
            style: TextStyle(
              fontSize: 10,
              color: Colors.grey,
              height: 1.3,
            ),
          ),
        ],
      ),
    );
  }
}
