// components/PredictionTable.tsx
// Drop-in component for detail.tsx
// Shows 1d/3d/5d/7d/15d predictions with probability bars

import React from 'react';
import { View, Text, StyleSheet } from 'react-native';
import { GHPredictions, GHSignal } from '../src/github_signals';
import { Colors, FontSize, FontWeight, Spacing, BorderRadius } from '../src/theme';

const USD_TO_INR = 83.5;

function fmtPrice(p: number, isInr: boolean, showInr: boolean): string {
  if (!p) return '—';
  if (isInr) return `₹${p.toLocaleString('en-IN', { maximumFractionDigits: 2 })}`;
  if (showInr) {
    const v = p * USD_TO_INR;
    if (v >= 1e7) return `₹${(v / 1e7).toFixed(2)}Cr`;
    if (v >= 1e5) return `₹${(v / 1e5).toFixed(2)}L`;
    return `₹${v.toLocaleString('en-IN', { maximumFractionDigits: 2 })}`;
  }
  if (p < 0.001) return `$${p.toFixed(6)}`;
  if (p < 1)     return `$${p.toFixed(4)}`;
  return `$${p.toLocaleString('en-US', { maximumFractionDigits: 2 })}`;
}

function probColor(prob: number): string {
  if (prob >= 70) return '#00E676';   // green
  if (prob >= 55) return '#FFD600';   // yellow
  return '#FF6D00';                    // orange
}

function pctColor(pct: number): string {
  if (pct > 0) return Colors.bullish ?? '#00E676';
  if (pct < 0) return Colors.bearish ?? '#FF1744';
  return Colors.textMuted;
}

interface Props {
  signal:  GHSignal;
  showInr: boolean;
  isNativeInr: boolean;
}

const HORIZON_LABELS: Record<string, string> = {
  '1d':  '1 Day',
  '3d':  '3 Days',
  '5d':  '5 Days',
  '7d':  '7 Days',
  '15d': '15 Days',
};

// Accuracy disclaimer per horizon
const HORIZON_NOTE: Record<string, string> = {
  '1d':  'Short-term noise high',
  '3d':  'Best accuracy',
  '5d':  'Best accuracy',
  '7d':  'Trend reliable, range wide',
  '15d': 'Direction only, wide range',
};

export default function PredictionTable({ signal, showInr, isNativeInr }: Props) {
  const preds  = signal.predictions;
  const isBuy  = signal.score >= 0;
  const keys   = ['1d', '3d', '5d', '7d', '15d'] as const;

  return (
    <View style={s.container}>
      {/* Header */}
      <View style={s.header}>
        <Text style={s.title}>📅 Price Predictions</Text>
        <View style={s.regimeBadge}>
          <Text style={s.regimeTxt}>{signal.regime}</Text>
        </View>
      </View>

      <Text style={s.subtitle}>
        Based on {preds['3d'].sample_size} similar historical patterns
      </Text>

      {/* Table */}
      <View style={s.tableHeader}>
        <Text style={[s.col1, s.headerTxt]}>Period</Text>
        <Text style={[s.col2, s.headerTxt]}>Target</Text>
        <Text style={[s.col3, s.headerTxt]}>% Change</Text>
        <Text style={[s.col4, s.headerTxt]}>Probability</Text>
      </View>

      {keys.map((key, idx) => {
        const pred   = preds[key];
        const prob   = isBuy ? pred.prob_up : pred.prob_down;
        const pColor = probColor(prob);
        const isHighlight = key === '3d' || key === '5d';

        return (
          <View
            key={key}
            style={[
              s.row,
              isHighlight && s.rowHighlight,
              idx % 2 === 0 && s.rowAlt,
            ]}
          >
            {/* Period */}
            <View style={s.col1}>
              <Text style={[s.periodTxt, isHighlight && s.periodHighlight]}>
                {HORIZON_LABELS[key]}
              </Text>
              {isHighlight && (
                <Text style={s.bestTag}>★ Best</Text>
              )}
            </View>

            {/* Target price */}
            <View style={s.col2}>
              <Text style={[s.targetTxt, { color: pctColor(pred.pct) }]}>
                {fmtPrice(pred.target, isNativeInr, showInr)}
              </Text>
              {pred.fallback && (
                <Text style={s.fallbackTag}>est.</Text>
              )}
            </View>

            {/* % Change */}
            <View style={s.col3}>
              <Text style={[s.pctTxt, { color: pctColor(pred.pct) }]}>
                {pred.pct >= 0 ? '+' : ''}{pred.pct.toFixed(1)}%
              </Text>
            </View>

            {/* Probability bar */}
            <View style={s.col4}>
              <View style={s.probBarBg}>
                <View style={[s.probBarFill, {
                  width: `${prob}%` as any,
                  backgroundColor: pColor,
                }]} />
              </View>
              <Text style={[s.probTxt, { color: pColor }]}>
                {prob}%
              </Text>
            </View>
          </View>
        );
      })}

      {/* Range note for each */}
      <View style={s.rangeSection}>
        <Text style={s.rangeTitle}>Price Ranges</Text>
        {keys.map(key => {
          const pred = preds[key];
          return (
            <View key={key} style={s.rangeRow}>
              <Text style={s.rangeLabel}>{HORIZON_LABELS[key]}</Text>
              <Text style={s.rangeVal}>
                {fmtPrice(pred.low, isNativeInr, showInr)}
                {'  →  '}
                {fmtPrice(pred.high, isNativeInr, showInr)}
              </Text>
              <Text style={s.rangeNote}>{HORIZON_NOTE[key]}</Text>
            </View>
          );
        })}
      </View>

      {/* Samples info */}
      <View style={s.footer}>
        <Text style={s.footerTxt}>
          📊 Predictions from {preds['3d'].sample_size} similar past market conditions
          {preds['3d'].fallback ? ' (ATR projection — low data)' : ''}
        </Text>
        <Text style={s.disclaimer}>
          ⚠️ Predictions are probabilistic, not guaranteed. Use with other analysis.
        </Text>
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  container: {
    backgroundColor: Colors.bgCard,
    borderRadius: BorderRadius.xl,
    borderWidth: 1,
    borderColor: Colors.border,
    marginBottom: Spacing.md,
    overflow: 'hidden',
  },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: Spacing.lg,
    paddingBottom: 4,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  title: {
    color: Colors.textPrimary,
    fontSize: FontSize.md,
    fontWeight: FontWeight.bold,
  },
  regimeBadge: {
    backgroundColor: Colors.bgSecondary,
    borderRadius: BorderRadius.sm,
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  regimeTxt: {
    color: Colors.textMuted,
    fontSize: 9,
    fontWeight: FontWeight.bold,
    letterSpacing: 1,
  },
  subtitle: {
    color: Colors.textMuted,
    fontSize: FontSize.xs,
    paddingHorizontal: Spacing.lg,
    paddingBottom: Spacing.sm,
    paddingTop: 4,
  },

  // Table
  tableHeader: {
    flexDirection: 'row',
    backgroundColor: Colors.bgSecondary,
    paddingHorizontal: Spacing.md,
    paddingVertical: 6,
    borderTopWidth: 1,
    borderBottomWidth: 1,
    borderColor: Colors.border,
  },
  headerTxt: {
    color: Colors.textMuted,
    fontSize: 9,
    fontWeight: FontWeight.bold,
    textTransform: 'uppercase' as const,
    letterSpacing: 0.5,
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: Spacing.md,
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border + '44',
  },
  rowAlt: {
    backgroundColor: Colors.bgSecondary + '33',
  },
  rowHighlight: {
    backgroundColor: Colors.primary + '11',
    borderLeftWidth: 3,
    borderLeftColor: Colors.primary,
  },

  // Columns
  col1: { flex: 1.2 },
  col2: { flex: 1.5 },
  col3: { flex: 0.9, alignItems: 'center' as const },
  col4: { flex: 1.4 },

  periodTxt: {
    color: Colors.textSecondary,
    fontSize: FontSize.xs,
    fontWeight: FontWeight.semibold,
  },
  periodHighlight: {
    color: Colors.primary,
    fontWeight: FontWeight.bold,
  },
  bestTag: {
    color: Colors.primary,
    fontSize: 8,
    marginTop: 1,
  },
  targetTxt: {
    fontSize: FontSize.xs,
    fontWeight: FontWeight.bold,
  },
  fallbackTag: {
    color: Colors.textMuted,
    fontSize: 8,
    fontStyle: 'italic' as const,
  },
  pctTxt: {
    fontSize: FontSize.xs,
    fontWeight: FontWeight.bold,
  },

  // Probability bar
  probBarBg: {
    height: 4,
    backgroundColor: Colors.border,
    borderRadius: 2,
    overflow: 'hidden' as const,
    marginBottom: 3,
  },
  probBarFill: {
    height: 4,
    borderRadius: 2,
  },
  probTxt: {
    fontSize: 9,
    fontWeight: FontWeight.bold,
  },

  // Range section
  rangeSection: {
    margin: Spacing.md,
    backgroundColor: Colors.bgSecondary,
    borderRadius: BorderRadius.md,
    padding: Spacing.md,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  rangeTitle: {
    color: Colors.textMuted,
    fontSize: 9,
    fontWeight: FontWeight.bold,
    textTransform: 'uppercase' as const,
    letterSpacing: 1,
    marginBottom: 8,
  },
  rangeRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 6,
    flexWrap: 'wrap' as const,
  },
  rangeLabel: {
    color: Colors.textMuted,
    fontSize: FontSize.xs,
    width: 60,
  },
  rangeVal: {
    color: Colors.textPrimary,
    fontSize: FontSize.xs,
    fontWeight: FontWeight.semibold,
    flex: 1,
  },
  rangeNote: {
    color: Colors.textMuted,
    fontSize: 8,
    fontStyle: 'italic' as const,
    marginLeft: 4,
  },

  // Footer
  footer: {
    paddingHorizontal: Spacing.lg,
    paddingBottom: Spacing.md,
    paddingTop: 4,
    gap: 4,
  },
  footerTxt: {
    color: Colors.textMuted,
    fontSize: FontSize.xs,
    lineHeight: 16,
  },
  disclaimer: {
    color: Colors.textMuted,
    fontSize: 9,
    lineHeight: 14,
    fontStyle: 'italic' as const,
    opacity: 0.7,
  },
});
