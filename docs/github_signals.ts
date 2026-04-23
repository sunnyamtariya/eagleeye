// src/github_signals.ts
// Fetches Formula 3 Hybrid signals from GitHub Pages
// Replace SIGNALS_URL after GitHub Pages setup

import AsyncStorage from '@react-native-async-storage/async-storage';

// ── UPDATE THIS after GitHub Pages setup ──────────────────
const SIGNALS_URL = 'https://YOUR_USERNAME.github.io/YOUR_REPO/signals.json';
const CACHE_KEY   = '@me_gh_signals_v2';
const CACHE_TTL   = 4 * 60 * 60 * 1000; // 4 hours (matches cron)

// ── TYPES ─────────────────────────────────────────────────

export interface GHPrediction {
  target:      number;   // directional price target
  low:         number;   // conservative bound
  high:        number;   // optimistic bound
  pct:         number;   // % change from now (+ = up, - = down)
  prob_up:     number;   // 0-100, backtested % of matches where price went UP
  prob_down:   number;   // 0-100, backtested % of matches where price went DOWN
  sample_size: number;   // how many historical matches were found
  fallback:    boolean;  // true = ATR projection used (no matches)
}

// All 5 horizons
export interface GHPredictions {
  '1d':  GHPrediction;
  '3d':  GHPrediction;
  '5d':  GHPrediction;
  '7d':  GHPrediction;
  '15d': GHPrediction;
}

export interface GHIndicators {
  rsi:           number;
  adx:           number;
  atr:           number;
  macd_hist:     number;
  mfi:           number;
  vol_osc:       number;
  stoch_k:       number;
  stoch_d:       number;
  ema9:          number;
  ema21:         number;
  bb_upper:      number;
  bb_mid:        number;
  bb_lower:      number;
  lin_reg_slope: number;
}

export interface GHSignal {
  symbol:      string;
  name:        string;
  type:        'stock' | 'crypto';
  signal:      'ULTRA BUY' | 'STRONG BUY' | 'BUY' | 'WAIT' | 'SELL' | 'STRONG SELL' | 'ULTRA SELL';
  score:       number;       // -1 to +1
  confidence:  'HIGH' | 'MEDIUM' | 'LOW';
  regime:      'TREND' | 'RANGE';
  price_now:   number;
  predictions: GHPredictions;
  indicators:  GHIndicators;
  whale: {
    detected: boolean;
    reason:   string;
    severity?: 'high' | 'medium' | 'low';
  };
  data_points: number;
}

export interface GHSentiment {
  bullish: number;
  bearish: number;
  neutral: number;
  overall: 'bullish' | 'bearish' | 'neutral';
}

export interface GHPayload {
  generated_at: string;
  total_assets: number;
  horizons:     number[];
  sentiment:    GHSentiment;
  signals:      GHSignal[];
  top_buys:     GHSignal[];
  top_sells:    GHSignal[];
  whale_alerts: Array<{
    symbol: string; name: string;
    reason: string; severity: string;
  }>;
}

// ── FETCH WITH CACHE ───────────────────────────────────────

export async function fetchSignals(forceRefresh = false): Promise<GHPayload | null> {
  if (!forceRefresh) {
    try {
      const raw = await AsyncStorage.getItem(CACHE_KEY);
      if (raw) {
        const { data, ts } = JSON.parse(raw);
        if (Date.now() - ts < CACHE_TTL) return data as GHPayload;
      }
    } catch {}
  }

  try {
    const res = await fetch(SIGNALS_URL, {
      headers: { 'Cache-Control': 'no-cache' },
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data: GHPayload = await res.json();
    await AsyncStorage.setItem(CACHE_KEY, JSON.stringify({ data, ts: Date.now() }));
    return data;
  } catch (e) {
    console.warn('GitHub signals fetch failed:', e);
    try {
      const raw = await AsyncStorage.getItem(CACHE_KEY);
      if (raw) return JSON.parse(raw).data as GHPayload;
    } catch {}
    return null;
  }
}

// ── HELPERS ───────────────────────────────────────────────

export function getSignalForSymbol(payload: GHPayload, symbol: string): GHSignal | null {
  const clean = symbol
    .replace('.NS','').replace('.BO','').replace('-USD','')
    .toLowerCase();
  return (
    payload.signals.find(s => s.symbol.toLowerCase() === clean) ??
    payload.signals.find(s => s.symbol.toLowerCase().includes(clean)) ??
    null
  );
}

export function dataAge(payload: GHPayload): string {
  const ms   = Date.now() - new Date(payload.generated_at).getTime();
  const h    = Math.floor(ms / 3600000);
  const m    = Math.floor((ms % 3600000) / 60000);
  if (h === 0) return `${m}m ago`;
  return `${h}h ${m}m ago`;
}

export function isConfigured(): boolean {
  return !SIGNALS_URL.includes('YOUR_USERNAME');
}

// Probability label helper for UI
export function probLabel(prob_up: number, isBuy: boolean): {
  text: string; color: string;
} {
  const prob = isBuy ? prob_up : (100 - prob_up);
  if (prob >= 70) return { text: `${prob}% likely`, color: '#00E676' };
  if (prob >= 55) return { text: `${prob}% likely`, color: '#FFD600' };
  return { text: `${prob}% likely`, color: '#FF6D00' };
}
