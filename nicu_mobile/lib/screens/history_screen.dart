import 'package:material_ui/material_ui.dart';
import '../models/monitoring_model.dart';
import '../services/history_service.dart';
import '../utils/constants.dart';
import '../utils/formatters.dart';
import '../utils/history_filter.dart';
import '../widgets/status_badge.dart';

/// HistoryScreen — Step 4: previously recorded monitoring snapshots.
///
/// Shows, newest first:
///   - a summary (entries, recorded alerts, most recent entry),
///   - the recorded alert events,
///   - a timeline of monitoring records,
/// for the date range chosen with the All / Today / Last 7 Days chips.
///
/// DATA: the records come from [HistoryService], which currently returns
/// clearly labelled DEMO data generated on the device. Nothing is read from
/// Firebase or a backend. Each record is an existing [MonitoringModel]
/// snapshot; recorded alerts are the snapshots whose `alert.is_active` is true.
///
/// Missing values are shown as "Unavailable", never as zero or normal.
///
/// Academic Proof-of-Concept — College PBL Project.
class HistoryScreen extends StatefulWidget {
  /// [service] and [clock] are optional so tests (and, later, a real data
  /// source) can be injected without changing this screen.
  const HistoryScreen({super.key, this.service, this.clock});

  final HistoryService? service;
  final DateTime Function()? clock;

  @override
  State<HistoryScreen> createState() => _HistoryScreenState();
}

class _HistoryScreenState extends State<HistoryScreen> {
  late final HistoryService _service;
  List<MonitoringModel> _records = const [];
  bool _isLoading = true;
  String? _errorMessage;
  HistoryFilter _filter = HistoryFilter.all;

  @override
  void initState() {
    super.initState();
    _service = widget.service ?? HistoryService();
    // _isLoading already starts as true, so no spinner toggle is needed here.
    _load(showSpinner: false);
  }

  DateTime _now() => (widget.clock ?? DateTime.now)();

  Future<void> _load({bool showSpinner = true}) async {
    if (showSpinner) {
      setState(() {
        _isLoading = true;
        _errorMessage = null;
      });
    }
    try {
      final records = await _service.loadHistory();
      if (!mounted) return;
      setState(() {
        _records = records;
        _errorMessage = null;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _errorMessage = 'Failed to load history: $e';
      });
    } finally {
      if (mounted) {
        setState(() {
          _isLoading = false;
        });
      }
    }
  }

  /// Records inside the selected date range, newest first. Records without a
  /// usable timestamp (only possible under "All") are listed last.
  List<MonitoringModel> get _filteredRecords {
    final now = _now();
    final list = _records
        .where((record) => _filter.includes(record.timestamp, now))
        .toList();
    list.sort(_newestFirst);
    return list;
  }

  static int _newestFirst(MonitoringModel a, MonitoringModel b) {
    final ta = _validTime(a.timestamp);
    final tb = _validTime(b.timestamp);
    if (ta == null && tb == null) return 0;
    if (ta == null) return 1;
    if (tb == null) return -1;
    return tb.compareTo(ta);
  }

  static int? _validTime(int? timestamp) =>
      (timestamp == null || timestamp <= 0) ? null : timestamp;

  // ── Build ────────────────────────────────────────────────────────────────

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppConstants.backgroundLight,
      appBar: AppBar(
        backgroundColor: AppConstants.primaryBlue,
        foregroundColor: Colors.white,
        elevation: 0,
        title: const Text(
          'Monitoring History',
          style: TextStyle(
            fontSize: 18,
            fontWeight: FontWeight.w700,
            letterSpacing: 0.3,
          ),
        ),
        actions: [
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
      ),
      body: _buildBody(),
    );
  }

  Widget _buildBody() {
    if (_isLoading) {
      return const Center(
        child: CircularProgressIndicator(color: AppConstants.primaryBlue),
      );
    }
    if (_errorMessage != null && _records.isEmpty) {
      return _buildErrorView(_errorMessage!);
    }

    final records = _filteredRecords;
    final alertRecords =
        records.where((record) => record.alert?.isActive == true).toList();

    return RefreshIndicator(
      color: AppConstants.primaryBlue,
      onRefresh: () => _load(showSpinner: false),
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
        children: [
          _buildHeaderCard(),
          const SizedBox(height: 16),
          _buildFilterChips(),
          const SizedBox(height: 16),
          _buildSummaryCard(records, alertRecords.length),
          const SizedBox(height: 20),
          if (records.isEmpty)
            _buildEmptyState()
          else ...[
            _buildSectionTitle(
              Icons.notifications_active_outlined,
              'Alert History',
              alertRecords.length,
            ),
            if (alertRecords.isEmpty)
              _buildNoAlertsNote()
            else
              for (var i = 0; i < alertRecords.length; i++)
                _buildAlertCard(alertRecords[i], i),
            const SizedBox(height: 14),
            _buildSectionTitle(
              Icons.timeline_rounded,
              'Monitoring Timeline',
              records.length,
            ),
            for (var i = 0; i < records.length; i++)
              _buildTimelineItem(
                records[i],
                i,
                isLast: i == records.length - 1,
              ),
          ],
          const SizedBox(height: 24),
          _buildDisclaimerFooter(),
        ],
      ),
    );
  }

  // ── Header, filters, summary ─────────────────────────────────────────────

  Widget _buildHeaderCard() {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: _cardDecoration(),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(
              color: AppConstants.primaryLight.withAlpha(26),
              shape: BoxShape.circle,
            ),
            child: const Icon(
              Icons.history_rounded,
              size: 24,
              color: AppConstants.primaryLight,
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Previously recorded monitoring snapshots and alert events, '
                  'newest first.',
                  style: TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w600,
                    color: Color(0xFF1A1A2E),
                    height: 1.3,
                  ),
                ),
                const SizedBox(height: 6),
                Text(
                  'Demo records generated on this device. Not live data, and '
                  'not read from Firebase or the backend.',
                  style: TextStyle(
                    fontSize: 12,
                    color: Colors.grey.shade600,
                    height: 1.3,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildFilterChips() {
    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      child: Row(
        children: HistoryFilter.values.map((filter) {
          final isSelected = _filter == filter;
          return Padding(
            padding: const EdgeInsets.only(right: 8),
            child: ChoiceChip(
              label: Text(filter.label),
              selected: isSelected,
              onSelected: (selected) {
                if (selected) {
                  setState(() {
                    _filter = filter;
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

  Widget _buildSummaryCard(List<MonitoringModel> records, int alertCount) {
    final latestTimestamp = records.isEmpty ? null : records.first.timestamp;
    final hasLatest = _validTime(latestTimestamp) != null;

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: _cardDecoration(),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text(
                'Summary',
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
                child: Text(
                  _filter.label,
                  style: const TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w700,
                    color: AppConstants.primaryBlue,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              _buildCountTile(
                tileKey: const Key('history_summary_entries'),
                label: 'Entries',
                value: records.length.toString(),
                color: AppConstants.primaryBlue,
              ),
              const SizedBox(width: 8),
              _buildCountTile(
                tileKey: const Key('history_summary_alerts'),
                label: 'Alerts',
                value: alertCount.toString(),
                color: alertCount > 0
                    ? AppConstants.statusWarning
                    : AppConstants.statusInactive,
              ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Icon(
                Icons.schedule_rounded,
                size: 16,
                color: Colors.grey.shade600,
              ),
              const SizedBox(width: 6),
              Text(
                'Most recent entry: ',
                style: TextStyle(fontSize: 12, color: Colors.grey.shade700),
              ),
              Expanded(
                child: Text(
                  hasLatest
                      ? AppFormatters.formatTimestamp(latestTimestamp)
                      : 'Unavailable',
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w700,
                    color: hasLatest
                        ? const Color(0xFF1A1A2E)
                        : AppConstants.statusInactive,
                  ),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildCountTile({
    required Key tileKey,
    required String label,
    required String value,
    required Color color,
  }) {
    return Expanded(
      child: Container(
        key: tileKey,
        padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 6),
        decoration: BoxDecoration(
          color: color.withAlpha(15),
          borderRadius: BorderRadius.circular(8),
          border: Border.all(color: color.withAlpha(40)),
        ),
        child: Column(
          children: [
            Text(
              value,
              style: TextStyle(
                fontSize: 18,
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
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildSectionTitle(IconData icon, String title, int count) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Row(
        children: [
          Icon(icon, size: 18, color: AppConstants.primaryBlue),
          const SizedBox(width: 8),
          Text(
            title,
            style: const TextStyle(
              fontSize: 15,
              fontWeight: FontWeight.bold,
              color: Color(0xFF1A1A2E),
            ),
          ),
          const Spacer(),
          Text(
            '$count',
            style: TextStyle(fontSize: 12, color: Colors.grey.shade600),
          ),
        ],
      ),
    );
  }

  // ── Alert history ────────────────────────────────────────────────────────

  Widget _buildNoAlertsNote() {
    return Container(
      margin: const EdgeInsets.only(bottom: 4),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: Colors.grey.shade200),
      ),
      child: Text(
        'No alert events recorded in the selected range.',
        style: TextStyle(fontSize: 12, color: Colors.grey.shade600),
      ),
    );
  }

  Widget _buildAlertCard(MonitoringModel record, int index) {
    final alert = record.alert;
    final severity = alert?.severity;
    final color = AppFormatters.getSeverityColor(severity);
    final rawMessage = alert?.message;
    final message = (rawMessage == null || rawMessage.trim().isEmpty)
        ? 'Alert message unavailable'
        : rawMessage;

    return Container(
      key: ValueKey('history_alert_$index'),
      margin: const EdgeInsets.only(bottom: 10),
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: Colors.grey.shade200),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withAlpha(6),
            blurRadius: 4,
            offset: const Offset(0, 1),
          ),
        ],
      ),
      child: IntrinsicHeight(
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // Severity colour bar
            Container(width: 4, color: color),
            Expanded(
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Container(
                      padding: const EdgeInsets.all(6),
                      decoration: BoxDecoration(
                        color: color.withAlpha(25),
                        shape: BoxShape.circle,
                      ),
                      child: Icon(
                        AppFormatters.getSeverityIcon(severity),
                        color: color,
                        size: 18,
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              StatusBadge.fromSeverity(severity),
                              const Spacer(),
                              Text(
                                AppFormatters.formatTimeOnly(record.timestamp),
                                style: TextStyle(
                                  fontSize: 11,
                                  fontWeight: FontWeight.w600,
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
                          const SizedBox(height: 6),
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Text(
                                _dateLabel(record.timestamp),
                                style: TextStyle(
                                  fontSize: 10,
                                  color: Colors.grey.shade500,
                                ),
                              ),
                              _buildDemoTag(),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildDemoTag() {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1),
      decoration: BoxDecoration(
        color: Colors.amber.shade50,
        borderRadius: BorderRadius.circular(4),
        border: Border.all(color: Colors.amber.shade200, width: 0.5),
      ),
      child: const Text(
        'DEMO EVENT',
        style: TextStyle(
          fontSize: 9,
          fontWeight: FontWeight.bold,
          color: Colors.amber,
        ),
      ),
    );
  }

  // ── Timeline ─────────────────────────────────────────────────────────────

  Widget _buildTimelineItem(
    MonitoringModel record,
    int index, {
    required bool isLast,
  }) {
    final hasAlert = record.alert?.isActive == true;
    final dotColor = hasAlert
        ? AppFormatters.getSeverityColor(record.alert?.severity)
        : AppConstants.primaryLight;

    return IntrinsicHeight(
      key: ValueKey('history_entry_$index'),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // Timeline rail: dot + connecting line
          SizedBox(
            width: 24,
            child: Column(
              children: [
                const SizedBox(height: 14),
                Container(
                  width: 12,
                  height: 12,
                  decoration: BoxDecoration(
                    color: dotColor,
                    shape: BoxShape.circle,
                    border: Border.all(color: Colors.white, width: 2),
                    boxShadow: [
                      BoxShadow(
                        color: dotColor.withAlpha(90),
                        blurRadius: 4,
                      ),
                    ],
                  ),
                ),
                Expanded(
                  child: Container(
                    width: 2,
                    color: isLast ? Colors.transparent : Colors.grey.shade300,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(width: 8),
          Expanded(child: _buildTimelineCard(record, hasAlert)),
        ],
      ),
    );
  }

  Widget _buildTimelineCard(MonitoringModel record, bool hasAlert) {
    final vitals = record.vitals;
    final alertColor = AppFormatters.getSeverityColor(record.alert?.severity);

    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: Colors.grey.shade200),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withAlpha(6),
            blurRadius: 4,
            offset: const Offset(0, 1),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Text(
                AppFormatters.formatTimeOnly(record.timestamp),
                style: const TextStyle(
                  fontSize: 15,
                  fontWeight: FontWeight.bold,
                  color: Color(0xFF1A1A2E),
                ),
              ),
              if (hasAlert) ...[
                const SizedBox(width: 8),
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 6,
                    vertical: 1,
                  ),
                  decoration: BoxDecoration(
                    color: alertColor.withAlpha(25),
                    borderRadius: BorderRadius.circular(4),
                  ),
                  child: Text(
                    'ALERT',
                    style: TextStyle(
                      fontSize: 9,
                      fontWeight: FontWeight.bold,
                      color: alertColor,
                      letterSpacing: 0.5,
                    ),
                  ),
                ),
              ],
              const Spacer(),
              Text(
                _dateLabel(record.timestamp),
                style: TextStyle(fontSize: 11, color: Colors.grey.shade600),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              _buildVitalCell(
                'Respiration Rate',
                AppFormatters.formatRespirationRate(vitals?.respirationRate),
                _respirationLevel(vitals?.respirationRate),
              ),
              const SizedBox(width: 8),
              _buildVitalCell(
                'Stress Score',
                AppFormatters.formatStressScore(vitals?.stressScore),
                _stressLevel(vitals?.stressScore),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              _buildVitalCell(
                'Posture',
                AppFormatters.capitalize(vitals?.posture),
                _textLevel(vitals?.posture),
              ),
              const SizedBox(width: 8),
              _buildVitalCell(
                'Movement Status',
                AppFormatters.capitalize(vitals?.movementStatus),
                _textLevel(vitals?.movementStatus),
              ),
            ],
          ),
        ],
      ),
    );
  }

  /// One labelled measurement with a coloured status line underneath:
  /// green Normal, amber Warning, red Critical or grey Unavailable.
  Widget _buildVitalCell(String label, String value, _Level level) {
    final isUnavailable = level == _Level.unavailable;
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
        decoration: BoxDecoration(
          color: level.color.withAlpha(15),
          borderRadius: BorderRadius.circular(8),
          border: Border.all(color: level.color.withAlpha(50)),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              label,
              style: TextStyle(
                fontSize: 10.5,
                fontWeight: FontWeight.w600,
                color: Colors.grey.shade700,
              ),
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
            const SizedBox(height: 2),
            Text(
              value,
              style: TextStyle(
                fontSize: 15,
                fontWeight: FontWeight.bold,
                color: isUnavailable
                    ? AppConstants.statusInactive
                    : const Color(0xFF1A1A2E),
              ),
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
            const SizedBox(height: 4),
            Row(
              children: [
                Container(
                  width: 6,
                  height: 6,
                  decoration: BoxDecoration(
                    color: level.color,
                    shape: BoxShape.circle,
                  ),
                ),
                const SizedBox(width: 4),
                Text(
                  level.label,
                  style: TextStyle(
                    fontSize: 10,
                    fontWeight: FontWeight.w700,
                    color: level.color,
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  // ── Empty / error / footer ───────────────────────────────────────────────

  Widget _buildEmptyState() {
    return Container(
      margin: const EdgeInsets.symmetric(vertical: 8),
      padding: const EdgeInsets.all(28),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: Colors.grey.shade200),
      ),
      child: Column(
        children: [
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: AppConstants.statusInactive.withAlpha(20),
              shape: BoxShape.circle,
            ),
            child: const Icon(
              Icons.history_toggle_off_rounded,
              size: 36,
              color: AppConstants.statusInactive,
            ),
          ),
          const SizedBox(height: 14),
          const Text(
            'No Records Found',
            style: TextStyle(
              fontSize: 16,
              fontWeight: FontWeight.bold,
              color: Color(0xFF1A1A2E),
            ),
          ),
          const SizedBox(height: 6),
          Text(
            _filter == HistoryFilter.all
                ? 'No monitoring records are available.'
                : 'No records match the "${_filter.label}" filter.',
            textAlign: TextAlign.center,
            style: TextStyle(fontSize: 12, color: Colors.grey.shade600),
          ),
        ],
      ),
    );
  }

  Widget _buildErrorView(String message) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(
              Icons.error_outline_rounded,
              size: 56,
              color: AppConstants.statusWarning,
            ),
            const SizedBox(height: 16),
            const Text(
              'Could not load monitoring history',
              textAlign: TextAlign.center,
              style: TextStyle(
                fontSize: 16,
                fontWeight: FontWeight.w600,
                color: Color(0xFF1A1A2E),
              ),
            ),
            const SizedBox(height: 8),
            Text(
              message,
              textAlign: TextAlign.center,
              style: const TextStyle(fontSize: 12, color: Colors.grey),
            ),
            const SizedBox(height: 24),
            ElevatedButton.icon(
              onPressed: _load,
              icon: const Icon(Icons.refresh_rounded),
              label: const Text('Retry'),
              style: ElevatedButton.styleFrom(
                backgroundColor: AppConstants.primaryBlue,
                foregroundColor: Colors.white,
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(10),
                ),
              ),
            ),
          ],
        ),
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
      child: const Column(
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(
                Icons.school_outlined,
                size: 14,
                color: AppConstants.primaryLight,
              ),
              SizedBox(width: 6),
              Text(
                AppConstants.demoDataLabel,
                style: TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.bold,
                  color: AppConstants.primaryLight,
                  letterSpacing: 0.5,
                ),
              ),
            ],
          ),
          SizedBox(height: 4),
          Text(
            AppConstants.academicDisclaimer,
            textAlign: TextAlign.center,
            style: TextStyle(fontSize: 10, color: Colors.grey, height: 1.3),
          ),
        ],
      ),
    );
  }

  // ── Small helpers ────────────────────────────────────────────────────────

  static String _dateLabel(int? timestamp) =>
      _validTime(timestamp) == null
          ? 'Date unavailable'
          : AppFormatters.formatDateOnly(timestamp);

  static BoxDecoration _cardDecoration() {
    return BoxDecoration(
      color: Colors.white,
      borderRadius: BorderRadius.circular(14),
      boxShadow: [
        BoxShadow(
          color: Colors.black.withAlpha(10),
          blurRadius: 8,
          offset: const Offset(0, 2),
        ),
      ],
    );
  }
}

// ════════════════════════════════════════════════════════════════════════════
// Status levels for the timeline cells
// ════════════════════════════════════════════════════════════════════════════

/// How a recorded value is presented. [unavailable] is used for any missing
/// value, so it can never be mistaken for a normal one.
enum _Level {
  normal('Normal', AppConstants.statusNormal),
  warning('Warning', AppConstants.statusWarning),
  critical('Critical', AppConstants.statusCritical),
  unavailable('Unavailable', AppConstants.statusInactive);

  const _Level(this.label, this.color);

  final String label;
  final Color color;
}

// The respiration and stress levels reuse the same academic reference values
// as the Dashboard (AppConstants). They are for visualization only; no new
// clinical rule is introduced here.

_Level _respirationLevel(num? rate) {
  if (rate == null) return _Level.unavailable;
  if (rate < AppConstants.normalMinRespirationRate ||
      rate > AppConstants.normalMaxRespirationRate) {
    return _Level.warning;
  }
  return _Level.normal;
}

_Level _stressLevel(num? score) {
  if (score == null) return _Level.unavailable;
  if (score > AppConstants.elevatedStressScore) return _Level.critical;
  if (score > AppConstants.normalMaxStressScore) return _Level.warning;
  return _Level.normal;
}

/// Posture / movement: null, empty or blank is unavailable; "normal" is
/// normal; any other reported value is shown as a warning (same convention as
/// the Dashboard cards).
_Level _textLevel(String? value) {
  if (value == null || value.trim().isEmpty) return _Level.unavailable;
  return value.trim().toLowerCase() == 'normal' ? _Level.normal : _Level.warning;
}
