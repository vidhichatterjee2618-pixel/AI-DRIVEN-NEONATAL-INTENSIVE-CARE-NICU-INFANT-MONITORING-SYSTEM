import 'package:material_ui/material_ui.dart';
import '../models/monitoring_model.dart';
import '../services/history_service.dart';
import '../utils/analytics_calculator.dart';
import '../utils/analytics_range.dart';
import '../utils/constants.dart';
import '../widgets/metric_card.dart';
import '../widgets/trend_chart.dart';

/// AnalyticsScreen — Step 5: trends and statistics over recorded snapshots.
///
/// For the date range chosen with the Today / Last 7 Days / Last 30 Days
/// chips it shows summary cards, a respiration-rate chart, a stress-score
/// chart and posture / movement distributions.
///
/// DATA: the records come from [HistoryService] (the same source as the
/// History screen), which currently returns clearly labelled DEMO data
/// generated on the device. Nothing is read from Firebase or a backend.
///
/// All calculations live in [AnalyticsCalculator]. Unavailable readings are
/// ignored in averages and charts and are never converted to zero.
///
/// Academic Proof-of-Concept — College PBL Project.
class AnalyticsScreen extends StatefulWidget {
  /// [service] and [clock] are optional so tests (and, later, a real data
  /// source) can be injected without changing this screen.
  const AnalyticsScreen({super.key, this.service, this.clock});

  final HistoryService? service;
  final DateTime Function()? clock;

  @override
  State<AnalyticsScreen> createState() => _AnalyticsScreenState();
}

class _AnalyticsScreenState extends State<AnalyticsScreen> {
  late final HistoryService _service;
  List<MonitoringModel> _records = const [];
  bool _isLoading = true;
  String? _errorMessage;
  AnalyticsRange _range = AnalyticsRange.last7Days;
  AnalyticsReport? _report;

  @override
  void initState() {
    super.initState();
    _service = widget.service ?? HistoryService();
    // _isLoading already starts as true, so no spinner toggle is needed here.
    _load(showSpinner: false);
  }

  DateTime _now() => (widget.clock ?? DateTime.now)();

  AnalyticsReport _computeReport() => AnalyticsCalculator.build(
        records: _records,
        range: _range,
        now: _now(),
      );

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
        _report = _computeReport();
        _errorMessage = null;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _errorMessage = 'Failed to load analytics: $e';
      });
    } finally {
      if (mounted) {
        setState(() {
          _isLoading = false;
        });
      }
    }
  }

  void _selectRange(AnalyticsRange range) {
    setState(() {
      _range = range;
      _report = _computeReport();
    });
  }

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
          'Vitals Analytics',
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
    final report = _report;
    if (_errorMessage != null || report == null) {
      return _buildErrorView(_errorMessage ?? 'Failed to load analytics.');
    }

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
          if (report.isEmpty)
            _buildEmptyState()
          else ...[
            _buildSummaryGrid(report),
            const SizedBox(height: 8),
            Text(
              'Averages exclude readings that are unavailable.',
              style: TextStyle(fontSize: 11, color: Colors.grey.shade600),
            ),
            const SizedBox(height: 16),
            _buildChartCard(
              key: const ValueKey('analytics_chart_respiration'),
              title: 'Respiration Rate Trend',
              icon: Icons.air_rounded,
              color: AppConstants.primaryLight,
              unit: 'bpm',
              points: report.respirationSeries,
              total: report.totalRecords,
              emptyText: 'No valid respiration readings in this range.',
            ),
            const SizedBox(height: 16),
            _buildChartCard(
              key: const ValueKey('analytics_chart_stress'),
              title: 'Stress Score Trend',
              icon: Icons.psychology_alt_rounded,
              color: AppConstants.accentTeal,
              unit: 'score (0–100)',
              points: report.stressSeries,
              total: report.totalRecords,
              emptyText: 'No valid stress readings in this range.',
            ),
            const SizedBox(height: 16),
            _buildDistributionCard(
              key: const ValueKey('analytics_distribution_posture'),
              title: 'Posture Distribution',
              icon: Icons.airline_seat_flat_rounded,
              items: report.postureDistribution,
              total: report.totalRecords,
            ),
            const SizedBox(height: 16),
            _buildDistributionCard(
              key: const ValueKey('analytics_distribution_movement'),
              title: 'Movement Distribution',
              icon: Icons.directions_run_rounded,
              items: report.movementDistribution,
              total: report.totalRecords,
            ),
          ],
          const SizedBox(height: 24),
          _buildDisclaimerFooter(),
        ],
      ),
    );
  }

  // ── Header and filters ───────────────────────────────────────────────────

  BoxDecoration _cardDecoration() => BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: Colors.grey.shade200),
      );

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
              color: AppConstants.accentTeal.withAlpha(26),
              shape: BoxShape.circle,
            ),
            child: const Icon(
              Icons.analytics_rounded,
              size: 24,
              color: AppConstants.accentTeal,
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Trends and statistics calculated from the recorded '
                  'monitoring history.',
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
        children: AnalyticsRange.values.map((range) {
          final isSelected = _range == range;
          return Padding(
            padding: const EdgeInsets.only(right: 8),
            child: ChoiceChip(
              label: Text(range.label),
              selected: isSelected,
              onSelected: (selected) {
                if (selected) _selectRange(range);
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

  // ── Summary cards ────────────────────────────────────────────────────────

  Widget _buildSummaryGrid(AnalyticsReport report) {
    final avgResp = report.averageRespirationRate;
    final avgStress = report.averageStressScore;

    return GridView.count(
      crossAxisCount: 2,
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      mainAxisSpacing: 12,
      crossAxisSpacing: 12,
      childAspectRatio: 0.95,
      children: [
        if (avgResp == null)
          const KeyedSubtree(
            key: ValueKey('analytics_card_avg_respiration'),
            child: UnavailableMetricCard(
              title: 'Avg Respiration',
              icon: Icons.air_rounded,
            ),
          )
        else
          MetricCard(
            key: const ValueKey('analytics_card_avg_respiration'),
            title: 'Avg Respiration',
            value: '${avgResp.toStringAsFixed(1)} bpm',
            icon: Icons.air_rounded,
            accentColor: AppConstants.primaryLight,
            subtitle:
                '${report.respirationSeries.length} valid readings',
          ),
        if (avgStress == null)
          const KeyedSubtree(
            key: ValueKey('analytics_card_avg_stress'),
            child: UnavailableMetricCard(
              title: 'Avg Stress Score',
              icon: Icons.psychology_alt_rounded,
            ),
          )
        else
          MetricCard(
            key: const ValueKey('analytics_card_avg_stress'),
            title: 'Avg Stress Score',
            value: avgStress.toStringAsFixed(1),
            icon: Icons.psychology_alt_rounded,
            accentColor: AppConstants.accentTeal,
            subtitle:
                'Scale 0–100 · ${report.stressSeries.length} valid readings',
          ),
        MetricCard(
          key: const ValueKey('analytics_card_total_records'),
          title: 'Total Records',
          value: '${report.totalRecords}',
          icon: Icons.dataset_rounded,
          subtitle: _range.label,
        ),
        MetricCard(
          key: const ValueKey('analytics_card_alerts'),
          title: 'Recorded Alerts',
          value: '${report.alertCount}',
          icon: Icons.notifications_active_outlined,
          accentColor: report.alertCount > 0
              ? AppConstants.statusWarning
              : AppConstants.statusInactive,
          subtitle: 'Snapshots with an active alert',
        ),
      ],
    );
  }

  // ── Charts ───────────────────────────────────────────────────────────────

  Widget _buildCardTitle(IconData icon, String title, Color color) {
    return Row(
      children: [
        Icon(icon, size: 18, color: color),
        const SizedBox(width: 8),
        Expanded(
          child: Text(
            title,
            style: const TextStyle(
              fontSize: 14,
              fontWeight: FontWeight.bold,
              color: Color(0xFF1A1A2E),
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildChartCard({
    required Key key,
    required String title,
    required IconData icon,
    required Color color,
    required String unit,
    required List<ChartPoint> points,
    required int total,
    required String emptyText,
  }) {
    return Container(
      key: key,
      padding: const EdgeInsets.all(16),
      decoration: _cardDecoration(),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _buildCardTitle(icon, title, color),
          const SizedBox(height: 4),
          Text(
            '${points.length} of $total records have a valid reading',
            style: TextStyle(fontSize: 11, color: Colors.grey.shade600),
          ),
          const SizedBox(height: 12),
          if (points.isEmpty)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 24),
              child: Center(
                child: Text(
                  emptyText,
                  textAlign: TextAlign.center,
                  style: TextStyle(fontSize: 12, color: Colors.grey.shade600),
                ),
              ),
            )
          else
            TrendChart(points: points, color: color, unit: unit),
        ],
      ),
    );
  }

  // ── Distributions ────────────────────────────────────────────────────────

  Widget _buildDistributionCard({
    required Key key,
    required String title,
    required IconData icon,
    required List<CategoryCount> items,
    required int total,
  }) {
    return Container(
      key: key,
      padding: const EdgeInsets.all(16),
      decoration: _cardDecoration(),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _buildCardTitle(icon, title, AppConstants.primaryLight),
          const SizedBox(height: 12),
          for (final item in items) _buildDistributionRow(item, total),
        ],
      ),
    );
  }

  Widget _buildDistributionRow(CategoryCount item, int total) {
    final fraction = total == 0 ? 0.0 : item.count / total;
    final percent = (fraction * 100).round();
    final color = item.isUnavailable
        ? AppConstants.statusInactive
        : AppConstants.primaryLight;

    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  item.label,
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w600,
                    color: item.isUnavailable
                        ? Colors.grey.shade600
                        : const Color(0xFF1A1A2E),
                  ),
                ),
              ),
              Text(
                '${item.count} · $percent%',
                style: TextStyle(fontSize: 12, color: Colors.grey.shade700),
              ),
            ],
          ),
          const SizedBox(height: 4),
          ClipRRect(
            borderRadius: BorderRadius.circular(4),
            child: LinearProgressIndicator(
              value: fraction,
              minHeight: 8,
              color: color,
              backgroundColor: Colors.grey.shade200,
            ),
          ),
        ],
      ),
    );
  }

  // ── Empty / error / footer ───────────────────────────────────────────────

  Widget _buildEmptyState() {
    return Container(
      margin: const EdgeInsets.symmetric(vertical: 8),
      padding: const EdgeInsets.all(28),
      decoration: _cardDecoration(),
      child: Column(
        children: [
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: AppConstants.statusInactive.withAlpha(20),
              shape: BoxShape.circle,
            ),
            child: const Icon(
              Icons.query_stats_rounded,
              size: 36,
              color: AppConstants.statusInactive,
            ),
          ),
          const SizedBox(height: 14),
          const Text(
            'No Analytics Available',
            style: TextStyle(
              fontSize: 16,
              fontWeight: FontWeight.bold,
              color: Color(0xFF1A1A2E),
            ),
          ),
          const SizedBox(height: 6),
          Text(
            _records.isEmpty
                ? 'No monitoring records are available.'
                : 'No records match the "${_range.label}" filter.',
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
              'Could not load analytics',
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
}
