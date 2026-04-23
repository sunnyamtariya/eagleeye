"""
MarketEagle — Formula 3 Hybrid Analysis Engine v2
Horizons: 1d, 3d, 5d, 7d, 15d
Includes: directional prediction + % probability from historical matches
"""

import json
import os
import math
import datetime
from pathlib import Path

# ── CONFIG ──────────────────────────────────────────────
BUY_THRESHOLD   = 0.35
SELL_THRESHOLD  = -0.35
WATCH_THRESHOLD = 0.20
MIN_MATCHES     = 8   # reduced slightly to get matches for all horizons

HORIZONS = [1, 3, 5, 7, 15]

# ── JSON LOADERS ─────────────────────────────────────────

def load_crypto_json(filepath):
    with open(filepath) as f:
        raw = json.load(f)
    prices  = raw.get("prices", [])
    volumes = raw.get("volumes", [])
    rows = []
    prev_price = None
    for i, (ts, price) in enumerate(prices):
        vol = volumes[i][1] if i < len(volumes) else 0
        # Approximate OHLC from daily price + prev price
        open_p = prev_price if prev_price else price
        high_p = max(open_p, price) * 1.002   # small buffer for crypto
        low_p  = min(open_p, price) * 0.998
        rows.append({
            "date":   datetime.datetime.utcfromtimestamp(ts / 1000).strftime("%Y-%m-%d"),
            "open":   open_p,
            "high":   high_p,
            "low":    low_p,
            "close":  price,
            "volume": vol,
        })
        prev_price = price
    return rows

def load_stock_json(filepath):
    with open(filepath) as f:
        raw = json.load(f)
    return raw.get("data", [])

def load_asset(filepath):
    with open(filepath) as f:
        raw = json.load(f)
    if "prices" in raw:
        return load_crypto_json(filepath), "crypto"
    else:
        return load_stock_json(filepath), "stock"

# ── MATH HELPERS ──────────────────────────────────────────

def safe_div(a, b):
    return a / b if b != 0 else 0.0

def clip(v, lo=-1.0, hi=1.0):
    return max(lo, min(hi, v))

def median(lst):
    if not lst:
        return 0.0
    s = sorted(lst)
    n = len(s)
    return (s[n // 2] + s[(n - 1) // 2]) / 2

def percentile(lst, p):
    if not lst:
        return 0.0
    s = sorted(lst)
    idx = int(len(s) * p / 100)
    return s[min(idx, len(s) - 1)]

def wilder_ema(values, period):
    if not values:
        return []
    alpha  = 1.0 / period
    result = [values[0]]
    for v in values[1:]:
        result.append(alpha * v + (1 - alpha) * result[-1])
    return result

def ema(values, period):
    if not values:
        return []
    k      = 2.0 / (period + 1)
    result = [values[0]]
    for v in values[1:]:
        result.append(v * k + result[-1] * (1 - k))
    return result

# ── INDICATORS ────────────────────────────────────────────

def calculate_indicators(rows):
    n = len(rows)
    if n < 60:
        return None

    closes  = [r["close"]  for r in rows]
    highs   = [r["high"]   for r in rows]
    lows    = [r["low"]    for r in rows]
    volumes = [r["volume"] for r in rows]

    # EMA 9, 21
    ema9_arr  = ema(closes, 9)
    ema21_arr = ema(closes, 21)

    # RSI 14
    deltas   = [closes[i] - closes[i-1] for i in range(1, n)]
    gains    = [max(d, 0) for d in deltas]
    losses   = [max(-d, 0) for d in deltas]
    avg_gain = wilder_ema(gains, 14)
    avg_loss = wilder_ema(losses, 14)
    rsi_arr  = [50.0]
    for g, l in zip(avg_gain, avg_loss):
        rs = safe_div(g, l)
        rsi_arr.append(100 - 100 / (1 + rs))

    # ATR 14
    tr_arr = [highs[0] - lows[0]]
    for i in range(1, n):
        tr = max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i-1]),
            abs(lows[i]  - closes[i-1])
        )
        tr_arr.append(tr)
    atr_arr = wilder_ema(tr_arr, 14)

    # MFI 14
    tp_arr  = [(highs[i] + lows[i] + closes[i]) / 3 for i in range(n)]
    rmf_arr = [tp_arr[i] * volumes[i] for i in range(n)]
    mfi_arr = [50.0] * n
    for i in range(14, n):
        pos = sum(rmf_arr[j] for j in range(i-14, i) if j > 0 and tp_arr[j] > tp_arr[j-1])
        neg = sum(rmf_arr[j] for j in range(i-14, i) if j > 0 and tp_arr[j] < tp_arr[j-1])
        mr  = safe_div(pos, neg)
        mfi_arr[i] = 100 - 100 / (1 + mr)

    # MACD
    ema12_arr = ema(closes, 12)
    ema26_arr = ema(closes, 26)
    macd_line = [ema12_arr[i] - ema26_arr[i] for i in range(n)]
    macd_sig  = ema(macd_line, 9)
    macd_hist = [macd_line[i] - macd_sig[i] for i in range(n)]

    # StochRSI
    stoch_k = [0.5] * n
    stoch_d = [0.5] * n
    for i in range(14, n):
        window = rsi_arr[i-14:i]
        lo, hi = min(window), max(window)
        stoch_k[i] = safe_div(rsi_arr[i] - lo, hi - lo)
    for i in range(3, n):
        stoch_d[i] = sum(stoch_k[i-j] for j in range(3)) / 3

    # Bollinger Bands 20
    bb_mid   = list(closes)
    bb_upper = list(closes)
    bb_lower = list(closes)
    for i in range(20, n):
        w   = closes[i-20:i]
        mid = sum(w) / 20
        std = math.sqrt(sum((x - mid) ** 2 for x in w) / 20)
        bb_mid[i]   = mid
        bb_upper[i] = mid + 2 * std
        bb_lower[i] = mid - 2 * std

    # Volume Oscillator
    vol_osc = [0.0] * n
    for i in range(20, n):
        ma5  = sum(volumes[i-j] for j in range(5))  / 5
        ma20 = sum(volumes[i-j] for j in range(20)) / 20
        vol_osc[i] = safe_div(ma5, ma20) - 1

    # ADX 14
    plus_dm  = [0.0] * n
    minus_dm = [0.0] * n
    for i in range(1, n):
        up   = highs[i]  - highs[i-1]
        down = lows[i-1] - lows[i]
        plus_dm[i]  = up   if up > down   and up > 0   else 0.0
        minus_dm[i] = down if down > up   and down > 0 else 0.0

    atr_w      = wilder_ema(tr_arr, 14)
    plus_di_w  = wilder_ema(plus_dm, 14)
    minus_di_w = wilder_ema(minus_dm, 14)
    plus_di    = [100 * safe_div(plus_di_w[i],  atr_w[i]) for i in range(n)]
    minus_di   = [100 * safe_div(minus_di_w[i], atr_w[i]) for i in range(n)]
    dx_arr     = [100 * safe_div(abs(plus_di[i] - minus_di[i]),
                                 plus_di[i] + minus_di[i]) for i in range(n)]
    adx_arr    = wilder_ema(dx_arr, 14)

    # Linear Regression 20
    lin_reg_val   = list(closes)
    lin_reg_slope = [0.0] * n
    for i in range(20, n):
        y    = closes[i-20:i]
        x_v  = list(range(20))
        mx   = 9.5
        my   = sum(y) / 20
        num  = sum((x_v[j] - mx) * (y[j] - my) for j in range(20))
        den  = sum((x_v[j] - mx) ** 2 for j in range(20))
        sl   = safe_div(num, den)
        val  = my + sl * (19 - mx)
        lin_reg_val[i]   = val
        lin_reg_slope[i] = sl

    # Assemble rows
    result = []
    for i in range(n):
        atr_pct = safe_div(atr_arr[i], closes[i])
        result.append({
            "idx":             i,
            "date":            rows[i]["date"],
            "open":            rows[i]["open"],
            "close":           closes[i],
            "high":            highs[i],
            "low":             lows[i],
            "volume":          volumes[i],
            "ema9":            ema9_arr[i],
            "ema21":           ema21_arr[i],
            "rsi":             rsi_arr[i],
            "atr":             atr_arr[i],
            "atr_pct":         atr_pct,
            "mfi":             mfi_arr[i],
            "macd":            macd_line[i],
            "macd_sig":        macd_sig[i],
            "macd_hist":       macd_hist[i],
            "stoch_k":         stoch_k[i],
            "stoch_d":         stoch_d[i],
            "bb_upper":        bb_upper[i],
            "bb_mid":          bb_mid[i],
            "bb_lower":        bb_lower[i],
            "vol_osc":         vol_osc[i],
            "adx":             adx_arr[i],
            "plus_di":         plus_di[i],
            "minus_di":        minus_di[i],
            "lin_reg_val":     lin_reg_val[i],
            "lin_reg_slope":   lin_reg_slope[i],
        })
    return result

# ── REGIME ────────────────────────────────────────────────

def detect_regime(row, prev_row):
    ema21_slope_norm = 0.0
    if prev_row and row["atr"] > 0:
        ema21_slope_norm = (row["ema21"] - prev_row["ema21"]) / row["atr"]
    if row["adx"] >= 22 and abs(ema21_slope_norm) > 0.15:
        return "TREND"
    return "RANGE"

# ── SCORING ───────────────────────────────────────────────

def compute_tech_score(row, regime):
    atr   = row["atr"] if row["atr"] > 0 else 1.0
    close = row["close"]

    if regime == "TREND":
        trend_score = clip(safe_div(row["ema9"] - row["ema21"], atr))
        macd_score  = clip(safe_div(row["macd_hist"], atr))
        rsi_score   = clip((row["rsi"] - 50) / 20.0)
        vol_score   = clip(row["vol_osc"] / 0.20)
        mfi_score   = clip((row["mfi"] - 50) / 20.0)
        if close > row["bb_upper"] and row["vol_osc"] > 0:
            breakout = 1.0
        elif close < row["bb_lower"] and row["vol_osc"] > 0:
            breakout = -1.0
        else:
            breakout = 0.0
        score = (0.25 * trend_score + 0.20 * macd_score +
                 0.15 * rsi_score   + 0.10 * vol_score  +
                 0.10 * mfi_score   + 0.20 * breakout)
    else:
        bb_range    = row["bb_upper"] - row["bb_lower"]
        bb_pos      = safe_div(close - row["bb_lower"], bb_range)
        bb_rev      = clip(1 - 2 * bb_pos)
        rsi_rev     = 1.0 if row["rsi"] < 35 else (-1.0 if row["rsi"] > 65 else 0.0)
        if row["stoch_k"] > row["stoch_d"] and row["stoch_k"] < 0.30:
            stoch_cross = 1.0
        elif row["stoch_k"] < row["stoch_d"] and row["stoch_k"] > 0.70:
            stoch_cross = -1.0
        else:
            stoch_cross = 0.0
        macd_turn   = 1.0 if row["macd_hist"] > 0 else -1.0
        mfi_range   = clip((50 - row["mfi"]) / 20.0)
        vol_score   = clip(row["vol_osc"] / 0.20)
        score = (0.30 * bb_rev      + 0.20 * rsi_rev   +
                 0.15 * stoch_cross + 0.10 * macd_turn +
                 0.10 * vol_score   + 0.15 * mfi_range)

    return clip(score)

def compute_context_score(row, asset_type):
    whale_score   = clip(row["vol_osc"] * 2.0)
    news_score    = 0.0
    event_score   = 0.0
    breadth_score = 0.0

    if asset_type == "crypto":
        ctx    = 0.30 * news_score + 0.20 * event_score + 0.50 * whale_score
        tech_w = 0.50 if abs(whale_score) >= 0.70 else 0.65
    else:
        ctx    = 0.45 * news_score + 0.35 * event_score + 0.20 * breadth_score
        tech_w = 0.55 if abs(event_score) >= 0.70 else 0.65

    return ctx, tech_w

# ── SIGNAL LABEL ──────────────────────────────────────────

def signal_label(final_score):
    if   final_score >=  0.75: return "ULTRA BUY"
    elif final_score >=  0.55: return "STRONG BUY"
    elif final_score >=  BUY_THRESHOLD: return "BUY"
    elif final_score <= -0.75: return "ULTRA SELL"
    elif final_score <= -0.55: return "STRONG SELL"
    elif final_score <= SELL_THRESHOLD: return "SELL"
    else: return "WAIT"

def confidence_label(score_abs, sample_size, fallback):
    if fallback:
        return "MEDIUM" if score_abs >= 0.55 else "LOW"
    if score_abs >= 0.55 and sample_size >= 20:
        return "HIGH"
    if score_abs >= 0.35 and sample_size >= MIN_MATCHES:
        return "MEDIUM"
    return "LOW"

# ── HISTORICAL PATTERN MATCHING ───────────────────────────

def find_similar(hist_rows, current, horizon):
    ret_key = f"ret_{horizon}d"
    valid   = [r for r in hist_rows
               if ret_key in r and r[ret_key] is not None]

    levels = [
        {"tech": 0.10, "rsi": 6,  "atrpct": 0.012},
        {"tech": 0.15, "rsi": 10, "atrpct": 0.020},
        {"tech": 0.22, "rsi": 14, "atrpct": 0.035},
        {"tech": 0.30, "rsi": 18, "atrpct": 0.050},
    ]
    for lvl in levels:
        matches = [
            r for r in valid
            if (r.get("regime") == current.get("regime") and
                abs(r.get("tech_score", 0)  - current.get("tech_score", 0))  <= lvl["tech"] and
                abs(r.get("rsi", 50)        - current.get("rsi", 50))        <= lvl["rsi"] and
                abs(r.get("atr_pct", 0)     - current.get("atr_pct", 0))     <= lvl["atrpct"])
        ]
        if len(matches) >= MIN_MATCHES:
            return matches, False

    # Fallback: same regime + close final score
    fallback = [
        r for r in valid
        if (r.get("regime") == current.get("regime") and
            abs(r.get("final_score", 0) - current.get("final_score", 0)) <= 0.30)
    ]
    if len(fallback) >= max(5, MIN_MATCHES // 2):
        return fallback, False

    # Last resort: any valid rows
    return valid[:20] if len(valid) >= 5 else [], True

def predict_horizon(enriched, current_idx, horizon):
    ret_key   = f"ret_{horizon}d"
    ratio_key = f"ratio_{horizon}d"

    # Build history pool — only rows where future is known
    hist = []
    for r in enriched[:max(0, current_idx - horizon)]:
        i = r["idx"]
        future_idx = i + horizon
        if future_idx < len(enriched):
            future_close = enriched[future_idx]["close"]
            ret          = safe_div(future_close - r["close"], r["close"])
            r[ret_key]   = ret
            r[ratio_key] = safe_div(abs(ret), r["atr_pct"]) if r["atr_pct"] > 0 else 0
            hist.append(r)

    current      = enriched[current_idx]
    close_now    = current["close"]
    final_score  = current.get("final_score", 0)
    is_buy       = final_score >= 0

    matches, fallback_used = find_similar(hist, current, horizon)

    if not matches:
        # Absolute fallback — ATR projection
        atr     = current["atr"]
        slope   = current["lin_reg_slope"]
        reg_val = current["lin_reg_val"]
        proj    = reg_val + slope * horizon
        move    = atr * math.sqrt(horizon) * 1.5

        if is_buy:
            target   = proj + move * 0.6
            low_p    = max(close_now * 0.99, proj)
            high_p   = proj + move
        else:
            target   = proj - move * 0.6
            low_p    = proj - move
            high_p   = min(close_now * 1.01, proj)

        return {
            "target":       round(target, 4),
            "low":          round(low_p, 4),
            "high":         round(high_p, 4),
            "pct":          round(safe_div(target - close_now, close_now) * 100, 2),
            "prob_up":      60 if is_buy else 40,
            "prob_down":    40 if is_buy else 60,
            "sample_size":  0,
            "fallback":     True,
        }

    # Extract returns from matches
    rets     = [r[ret_key] for r in matches]
    pos_rets = [r for r in rets if r > 0]
    neg_rets = [r for r in rets if r < 0]

    # ── CORE PROBABILITY ──────────────────────────────────
    # Real backtested probability from historical matches
    prob_up   = round(len(pos_rets) / len(rets) * 100)
    prob_down = 100 - prob_up

    # Median return (directional centre)
    med_ret = median(rets)

    # Directional prediction — one-sided
    if is_buy:
        # BUY: show upside target
        # Use 70th percentile of positive returns as target
        if pos_rets:
            target_ret = percentile(pos_rets, 70)
        else:
            target_ret = percentile(rets, 70)
        # Low = median (conservative), High = 80th pct
        low_ret    = max(0, med_ret)
        high_ret   = percentile(rets, 80)
        target     = close_now * (1 + target_ret)
        low_p      = max(close_now * 0.99, close_now * (1 + low_ret))
        high_p     = close_now * (1 + high_ret)
    else:
        # SELL: show downside target
        if neg_rets:
            target_ret = percentile(neg_rets, 30)   # 30th pct of negatives = deeper drop
        else:
            target_ret = percentile(rets, 20)
        low_ret    = percentile(rets, 20)
        high_ret   = min(0, med_ret)
        target     = close_now * (1 + target_ret)
        low_p      = close_now * (1 + low_ret)
        high_p     = min(close_now * 1.01, close_now * (1 + high_ret))

    pct_change = safe_div(target - close_now, close_now) * 100

    return {
        "target":      round(target, 4),
        "low":         round(low_p, 4),
        "high":        round(high_p, 4),
        "pct":         round(pct_change, 2),
        "prob_up":     prob_up,
        "prob_down":   prob_down,
        "sample_size": len(matches),
        "fallback":    fallback_used,
    }

# ── WHALE DETECTION ───────────────────────────────────────

def detect_whale(rows):
    if len(rows) < 20:
        return {"detected": False, "reason": ""}
    vols    = [r["volume"] for r in rows[-20:]]
    avg_vol = sum(vols[:-1]) / 19 if len(vols) > 1 else 1
    last_v  = vols[-1]
    last_r  = rows[-1]
    pct_chg = abs(safe_div(last_r["close"] - last_r["open"], last_r["open"]) * 100)
    ratio   = safe_div(last_v, avg_vol)

    if avg_vol > 0 and ratio > 3 and pct_chg > 2:
        direction = "📈 Buying" if last_r["close"] > last_r["open"] else "📉 Selling"
        return {
            "detected": True,
            "reason":   f"{direction} whale — Vol {ratio:.1f}x avg, Price {pct_chg:.1f}%",
            "severity": "high" if ratio > 5 else "medium",
        }
    return {"detected": False, "reason": ""}

# ── FULL ANALYSIS ──────────────────────────────────────────

def analyze_asset(symbol, name, asset_type, rows):
    if len(rows) < 60:
        return None

    ind_rows = calculate_indicators(rows)
    if not ind_rows:
        return None

    # Enrich with regime + scores
    enriched = []
    for i, row in enumerate(ind_rows):
        prev       = ind_rows[i-1] if i > 0 else None
        regime     = detect_regime(row, prev)
        tech_score = compute_tech_score(row, regime)
        ctx_score, tech_w = compute_context_score(row, asset_type)
        ctx_w      = 1 - tech_w
        final      = tech_w * tech_score + ctx_w * ctx_score

        row["regime"]      = regime
        row["tech_score"]  = tech_score
        row["ctx_score"]   = ctx_score
        row["final_score"] = final
        enriched.append(row)

    if len(enriched) < 60:
        return None

    last_idx  = len(enriched) - 1
    current   = enriched[last_idx]
    final     = current["final_score"]
    sig       = signal_label(final)
    close_now = current["close"]

    # ── Predictions for all horizons ──────────────────────
    predictions = {}
    for h in HORIZONS:
        predictions[f"{h}d"] = predict_horizon(enriched, last_idx, h)

    # Overall confidence from 3d (most reliable)
    pred3     = predictions["3d"]
    conf      = confidence_label(abs(final), pred3["sample_size"], pred3["fallback"])

    # Whale
    whale = detect_whale(rows)

    return {
        "symbol":      symbol,
        "name":        name,
        "type":        asset_type,
        "signal":      sig,
        "score":       round(final, 4),
        "confidence":  conf,
        "regime":      current["regime"],
        "price_now":   round(close_now, 4),
        "predictions": predictions,   # 1d, 3d, 5d, 7d, 15d
        "indicators": {
            "rsi":        round(current["rsi"], 2),
            "adx":        round(current["adx"], 2),
            "atr":        round(current["atr"], 4),
            "macd_hist":  round(current["macd_hist"], 6),
            "mfi":        round(current["mfi"], 2),
            "vol_osc":    round(current["vol_osc"], 4),
            "stoch_k":    round(current["stoch_k"], 4),
            "stoch_d":    round(current["stoch_d"], 4),
            "ema9":       round(current["ema9"], 4),
            "ema21":      round(current["ema21"], 4),
            "bb_upper":   round(current["bb_upper"], 4),
            "bb_mid":     round(current["bb_mid"], 4),
            "bb_lower":   round(current["bb_lower"], 4),
            "lin_reg_slope": round(current["lin_reg_slope"], 6),
        },
        "whale":       whale,
        "data_points": len(rows),
    }

# ── MAIN ──────────────────────────────────────────────────

def main():
    script_dir  = Path(__file__).parent
    data_dir    = script_dir / "assets" / "data"
    output_path = script_dir / "docs" / "signals.json"
    output_path.parent.mkdir(exist_ok=True)

    all_signals  = []
    whale_alerts = []
    errors       = []

    # Discover all JSON files
    asset_files = []
    for category in ["stocks", "crypto"]:
        folder = data_dir / category
        if not folder.exists():
            print(f"  WARN: {folder} not found, skipping")
            continue
        for fp in sorted(folder.glob("*.json")):
            asset_files.append((str(fp), category))

    print(f"Found {len(asset_files)} asset files\n")

    for filepath, category in asset_files:
        key = Path(filepath).stem
        name = key.replace("_", " ").replace("-", " ").title()
        try:
            rows, asset_type = load_asset(filepath)
            if len(rows) < 60:
                print(f"  SKIP {key:30s} — only {len(rows)} rows")
                continue

            result = analyze_asset(key, name, asset_type, rows)
            if result is None:
                print(f"  SKIP {key:30s} — analysis failed")
                continue

            all_signals.append(result)
            p3 = result["predictions"]["3d"]
            print(f"  OK   {key:30s} → {result['signal']:12s} "
                  f"score={result['score']:+.3f}  "
                  f"3d_target={p3['target']:.2f} ({p3['pct']:+.1f}%)  "
                  f"↑{p3['prob_up']}%")

            if result["whale"]["detected"]:
                whale_alerts.append({
                    "symbol":   result["symbol"],
                    "name":     result["name"],
                    "reason":   result["whale"]["reason"],
                    "severity": result["whale"].get("severity", "low"),
                })

        except Exception as e:
            print(f"  ERR  {filepath}: {e}")
            errors.append({"file": str(filepath), "error": str(e)})

    # Sort by abs(score) desc
    all_signals.sort(key=lambda x: abs(x["score"]), reverse=True)

    buys  = [s for s in all_signals if s["score"] >= BUY_THRESHOLD]
    sells = [s for s in all_signals if s["score"] <= SELL_THRESHOLD]
    waits = [s for s in all_signals if SELL_THRESHOLD < s["score"] < BUY_THRESHOLD]

    total     = len(all_signals) or 1
    sentiment = {
        "bullish": round(len(buys)  / total * 100, 1),
        "bearish": round(len(sells) / total * 100, 1),
        "neutral": round(len(waits) / total * 100, 1),
        "overall": ("bullish" if len(buys) > len(sells)
                    else "bearish" if len(sells) > len(buys)
                    else "neutral"),
    }

    output = {
        "generated_at": datetime.datetime.utcnow().isoformat() + "Z",
        "total_assets": len(all_signals),
        "horizons":     HORIZONS,
        "sentiment":    sentiment,
        "signals":      all_signals,
        "top_buys":     buys[:10],
        "top_sells":    sells[:10],
        "whale_alerts": whale_alerts[:10],
        "errors":       errors,
    }

    with open(output_path, "w") as f:
        json.dump(output, f, indent=2)

    print(f"\n✅ Done!")
    print(f"   Assets  : {len(all_signals)}")
    print(f"   Buys    : {len(buys)}")
    print(f"   Sells   : {len(sells)}")
    print(f"   Wait    : {len(waits)}")
    print(f"   Whales  : {len(whale_alerts)}")
    print(f"   Errors  : {len(errors)}")
    print(f"   Output  : {output_path}")

if __name__ == "__main__":
    main()
