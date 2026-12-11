import 'package:flutter_test/flutter_test.dart';
import 'package:nicu_mobile/utils/constants.dart';
import 'package:nicu_mobile/utils/formatters.dart';

void main() {
  group('AppFormatters Tests', () {
    test('formatTimestamp formats valid epoch seconds correctly', () {
      // 1794500000 corresponds to a date in 2026
      final formatted = AppFormatters.formatTimestamp(1794500000);
      expect(formatted, contains('2026'));
      expect(formatted, contains('•'));
    });

    test('formatTimestamp handles null and negative values safely', () {
      expect(AppFormatters.formatTimestamp(null), '--:--');
      expect(AppFormatters.formatTimestamp(-1), '--:--');
      expect(AppFormatters.formatTimestamp(0), '--:--');
    });

    test('formatRespirationRate formats values and nulls', () {
      expect(AppFormatters.formatRespirationRate(45), '45 bpm');
      expect(AppFormatters.formatRespirationRate(null), '-- bpm');
    });

    test('formatStressScore formats numeric scale and nulls', () {
      expect(AppFormatters.formatStressScore(25.5), '25.5 / 100');
      expect(AppFormatters.formatStressScore(null), '--');
    });

    test('formatDateOnly formats the date and handles null/invalid', () {
      final formatted = AppFormatters.formatDateOnly(1794500000);
      expect(formatted, contains('2026'));
      expect(formatted, isNot(contains(':')));
      expect(AppFormatters.formatDateOnly(null), '--');
      expect(AppFormatters.formatDateOnly(0), '--');
      expect(AppFormatters.formatDateOnly(-5), '--');
    });

    test('formatShortTime and formatDayMonth format and handle null/invalid', () {
      final ts = DateTime(2026, 12, 11, 9, 5).millisecondsSinceEpoch ~/ 1000;
      expect(AppFormatters.formatShortTime(ts), '09:05');
      expect(AppFormatters.formatDayMonth(ts), '11 Dec');
      expect(AppFormatters.formatShortTime(null), '--:--');
      expect(AppFormatters.formatShortTime(0), '--:--');
      expect(AppFormatters.formatDayMonth(null), '--');
      expect(AppFormatters.formatDayMonth(-1), '--');
    });

    test('capitalize transforms strings cleanly', () {
      expect(AppFormatters.capitalize('supine'), 'Supine');
      expect(AppFormatters.capitalize('NORMAL'), 'Normal');
      expect(AppFormatters.capitalize(null), '--');
      expect(AppFormatters.capitalize(''), '--');
    });

    test('getSeverityColor maps severity levels', () {
      expect(AppFormatters.getSeverityColor('normal'), AppConstants.statusNormal);
      expect(AppFormatters.getSeverityColor('warning'), AppConstants.statusWarning);
      expect(AppFormatters.getSeverityColor('critical'), AppConstants.statusCritical);
      expect(AppFormatters.getSeverityColor(null), AppConstants.statusInactive);
    });
  });
}
