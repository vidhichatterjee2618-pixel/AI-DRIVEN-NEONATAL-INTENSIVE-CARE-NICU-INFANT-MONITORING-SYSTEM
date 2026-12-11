import 'package:flutter/material.dart';

const kBg = Color(0xFF0B1220);
const kPanel = Color(0xFF131C2E);
const kPanel2 = Color(0xFF1A2438);
const kLine = Color(0xFF263149);
const kText = Color(0xFFE8EEF7);
const kMuted = Color(0xFF8FA0B8);
const kOk = Color(0xFF35D07F);
const kWarn = Color(0xFFFFB020);
const kCrit = Color(0xFFFF4D4D);
const kAccent = Color(0xFF4DA3FF);

ThemeData buildTheme() {
  final base = ThemeData.dark(useMaterial3: true);
  return base.copyWith(
    scaffoldBackgroundColor: kBg,
    colorScheme: base.colorScheme.copyWith(
      primary: kAccent,
      secondary: kOk,
      surface: kPanel,
      error: kCrit,
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: kBg,
      foregroundColor: kText,
      elevation: 0,
      centerTitle: false,
    ),
    cardTheme: CardTheme(
      color: kPanel,
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(14),
        side: const BorderSide(color: kLine),
      ),
      margin: EdgeInsets.zero,
    ),
    dividerTheme: const DividerThemeData(color: kLine, space: 1, thickness: 1),
    navigationBarTheme: const NavigationBarThemeData(
      backgroundColor: kPanel,
      indicatorColor: Color(0x223B82F6),
      labelTextStyle: WidgetStatePropertyAll(TextStyle(fontSize: 12)),
    ),
  );
}

Color colorForStress(double score) {
  if (score < 0.5) {
    final t = (score / 0.5).clamp(0.0, 1.0);
    return Color.lerp(kOk, kWarn, t)!;
  }
  final t = ((score - 0.5) / 0.5).clamp(0.0, 1.0);
  return Color.lerp(kWarn, kCrit, t)!;
}

Color colorForSeverity(String severity) {
  switch (severity) {
    case 'critical':
      return kCrit;
    case 'elevated':
      return kWarn;
    default:
      return kAccent;
  }
}