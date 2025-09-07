#!/usr/bin/env python3
# bot_main.py — final (balanced BUY/SELL, fixed-lot scalping 0.03)

import os
import time
from datetime import datetime
import requests
import MetaTrader5 as mt5

# local handlers
from mt5_handler import (
    init_mt5,
    shutdown_mt5,
    place_order,
    get_account_info,
    get_open_positions,
    is_mt5_connected,
    ensure_pairs_active,
)
import config

# =======================
# CORE CONFIG & CONSTANTS
# =======================
API_BASE_URL       = getattr(config, "API_BASE_URL", "http://localhost:3000")
INTERVAL_SECONDS   = int(getattr(config, "INTERVAL_SECONDS", 2))
REQUEST_TIMEOUT    = float(getattr(config, "REQUEST_TIMEOUT", 5))
RECONNECT_DELAY    = int(getattr(config, "RECONNECT_DELAY", 5))

AI_NAME            = str(getattr(config, "AI_NAME", "TREND_ATR_SCALP_V1"))
STOP_FILE          = str(getattr(config, "STOP_FILE", "bot.stop"))
CLOSE_POS_ON_STOP  = bool(getattr(config, "CLOSE_POSITIONS_ON_STOP", False))

# Order safety
# Naikkan batas spread agar tidak terlalu sering skip (sesuaikan broker)
MAX_SPREAD_POINTS  = int(getattr(config, "MAX_SPREAD_POINTS", 200))
MIN_EQUITY_GUARD   = float(getattr(config, "MIN_EQUITY_GUARD", 0))
RETCODE_OK_SET     = {mt5.TRADE_RETCODE_DONE, mt5.TRADE_RETCODE_PLACED, mt5.TRADE_RETCODE_DONE_PARTIAL}

LAST_AI_DECISIONS  = {}
LAST_EXECUTED_DIR  = {}
LAST_TRADE_TIME    = {}

# =======================
# STRATEGY PARAMETERS
# =======================
TIMEFRAME           = getattr(config, "TIMEFRAME", mt5.TIMEFRAME_M5)
EMA_FAST            = int(getattr(config, "EMA_FAST", 50))
EMA_SLOW            = int(getattr(config, "EMA_SLOW", 200))
RSI_PERIOD          = int(getattr(config, "RSI_PERIOD", 14))

# Ambang untuk "override momentum"
RSI_BUY_THR         = float(getattr(config, "RSI_BUY_THR", 55.0))
RSI_SELL_THR        = float(getattr(config, "RSI_SELL_THR", 45.0))

ATR_PERIOD          = int(getattr(config, "ATR_PERIOD", 14))
ATR_SL_MULT         = float(getattr(config, "ATR_SL_MULT", 1.0))
ATR_TP_MULT         = float(getattr(config, "ATR_TP_MULT", 1.6))

# Lot tetap untuk scalping
FORCE_FIXED_LOT     = bool(getattr(config, "FORCE_FIXED_LOT", True))
FIXED_LOT           = float(getattr(config, "FIXED_LOT", 0.03))
MAX_LOT_CAP         = float(getattr(config, "MAX_LOT_CAP", 2.0))
MIN_SL_PTS          = int(getattr(config, "MIN_SL_PTS", 30))
MIN_TP_PTS          = int(getattr(config, "MIN_TP_PTS", 10))

RISK_PERCENT        = float(getattr(config, "RISK_PERCENT", 1.0))
COOLDOWN_SEC        = int(getattr(config, "COOLDOWN_SEC", 0))

SINGLE_ENTRY_PER_SYMBOL = bool(getattr(config, "SINGLE_ENTRY_PER_SYMBOL", True))
MAX_ENTRIES_PER_SYMBOL  = int(getattr(config, "MAX_ENTRIES_PER_SYMBOL", 1))

DEFAULT_ZONE_NAME = str(getattr(config, "RISK_ZONE", "Z70")).upper()
RISK_ZONES = {
    "Z50":  {"tp": 50,  "sl": 50},
    "Z70":  {"tp": 70,  "sl": 70},
    "Z100": {"tp": 100, "sl": 100},
}
DEFAULT_ZONE = RISK_ZONES.get(DEFAULT_ZONE_NAME, RISK_ZONES["Z70"])
DEFAULT_RISK = getattr(
    config,
    "DEFAULT_RISK",
    {"XAUUSD": {"tp": DEFAULT_ZONE["tp"], "sl": DEFAULT_ZONE["sl"]}},
)

TRAIL_ENABLE = bool(getattr(config, "TRAIL_ENABLE", True))

# Auto cooldown by timeframe
if COOLDOWN_SEC <= 0:
    TF_COOLDOWN_MAP = {
        mt5.TIMEFRAME_M1: 60,
        mt5.TIMEFRAME_M5: 300,
        mt5.TIMEFRAME_M15: 900,
        mt5.TIMEFRAME_H1: 3600,
    }
    COOLDOWN_SEC = TF_COOLDOWN_MAP.get(TIMEFRAME, 60)

# =======================
# HTTP helpers
# =======================
def http_get(path):
    try:
        r = requests.get(f"{API_BASE_URL}{path}", timeout=REQUEST_TIMEOUT)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        print(f"[WARN] GET {path} failed: {e}")
        return None

def http_post(path, payload):
    try:
        requests.post(f"{API_BASE_URL}{path}", json=payload, timeout=REQUEST_TIMEOUT)
    except Exception as e:
        print(f"[WARN] POST {path} failed: {e}")

def get_parameters():
    return http_get("/api/parameters") or {}

def _frontend_enabled_flag():
    status = http_get("/api/bot-status") or {}
    return bool(status.get("connected")) or bool(get_parameters().get("enabled"))

def get_enabled_flag():
    if os.path.exists(STOP_FILE):
        return False
    return _frontend_enabled_flag()

def send_log(payload: dict):
    http_post("/api/report", payload)

def sync_account_info():
    info = get_account_info()
    if info:
        http_post("/api/account", info)

def sync_open_positions():
    positions = get_open_positions() or []
    http_post("/api/positions", positions)

def compute_profit_snapshot():
    try:
        info = get_account_info() or {}
        equity = float(info.get("equity", 0) or 0)
        balance = float(info.get("balance", 0) or 0)
        return round(equity - balance, 2)
    except Exception:
        try:
            positions = get_open_positions() or []
            pnl = sum(float(p.get("profit", 0) or 0) for p in positions)
            return round(pnl, 2)
        except Exception:
            return 0.0

def send_ai_status():
    last_action = None
    if LAST_AI_DECISIONS:
        try:
            last_action = list(LAST_AI_DECISIONS.values())[-1].get("action")
        except Exception:
            pass
    payload = {
        "ai_status": AI_NAME,
        "ai_running": bool(get_enabled_flag()),
        "last_action": last_action,
        "profit": compute_profit_snapshot(),
        "details": LAST_AI_DECISIONS,
        "timestamp": datetime.utcnow().isoformat()
    }
    http_post("/api/bot-status", payload)

# =======================
# MT5 utils
# =======================
def ensure_mt5_connection():
    try:
        if not is_mt5_connected():
            print("[WARN] MT5 disconnected. Reconnecting...")
            shutdown_mt5()
            time.sleep(RECONNECT_DELAY)
            if init_mt5():
                print("[INFO] MT5 reconnected.")
                return True
            print("[ERROR] Reconnect failed.")
            return False
        return True
    except Exception as e:
        print(f"[ERROR] ensure_mt5_connection: {e}")
        return False

def list_open_positions(symbol):
    try:
        positions = get_open_positions() or []
        return [p for p in positions if str(p.get("symbol")) == str(symbol)]
    except Exception:
        return []

def open_position_counts(symbol):
    poss = list_open_positions(symbol)
    buy = sum(1 for p in poss if (p.get("type") in (0, "buy", mt5.POSITION_TYPE_BUY)))
    sell = sum(1 for p in poss if (p.get("type") in (1, "sell", mt5.POSITION_TYPE_SELL)))
    return buy, sell, buy + sell

def symbol_preflight(symbol):
    si = mt5.symbol_info(symbol)
    ti = mt5.symbol_info_tick(symbol)
    if si is None or ti is None:
        return False, "symbol/tick unavailable"

    if not si.visible:
        try: mt5.symbol_select(symbol, True)
        except Exception: pass

    if getattr(si, "trade_mode", None) in (mt5.SYMBOL_TRADE_MODE_DISABLED, mt5.SYMBOL_TRADE_MODE_CLOSEONLY):
        return False, f"trade_mode blocked ({getattr(si, 'trade_mode', None)})"

    spread_points = int((ti.ask - ti.bid) / si.point) if getattr(si, "point", None) else 999999
    if MAX_SPREAD_POINTS and spread_points > MAX_SPREAD_POINTS:
        return False, f"spread too wide: {spread_points} pts"

    ai = get_account_info() or {}
    equity = float(ai.get("equity", 0) or 0)
    if MIN_EQUITY_GUARD and equity < MIN_EQUITY_GUARD:
        return False, f"equity below guard: {equity}"

    return True, "ok"

# =======================
# Indicators (pure Python)
# =======================
def _get_rates(symbol, timeframe=TIMEFRAME, count=500):
    try:
        rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
        need = max(EMA_SLOW + 5, ATR_PERIOD + 5, RSI_PERIOD + 5)
        if rates is None or len(rates) < need:
            return None
        return list(rates)
    except Exception as e:
        print(f"[ERROR] _get_rates({symbol}): {e}")
        return None

def _ema_list(values, period):
    vals = list(values)
    if len(vals) < period: return None
    sma = sum(vals[:period]) / period
    ema = [sma]
    k = 2.0 / (period + 1.0)
    for v in vals[period:]:
        ema.append((v - ema[-1]) * k + ema[-1])
    return ema

def _rsi_wilder(closes, period=14):
    if len(closes) < period + 2: return None
    gains, losses = [], []
    for i in range(1, len(closes)):
        d = closes[i] - closes[i-1]
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    rs_values = []
    rs = avg_gain / avg_loss if avg_loss != 0 else 999999
    rs_values.append(100 - (100 / (1 + rs)))
    for i in range(period, len(gains)):
        g, l = gains[i], losses[i]
        avg_gain = (avg_gain * (period - 1) + g) / period
        avg_loss = (avg_loss * (period - 1) + l) / period
        rs = (avg_gain / avg_loss) if avg_loss != 0 else 999999
        rs_values.append(100 - (100 / (1 + rs)))
    return rs_values

def _atr_wilder(highs, lows, closes, period=14):
    if len(highs) < period + 2: return None
    trs = []
    for i in range(len(highs)):
        if i == 0:
            trs.append(highs[0] - lows[0])
        else:
            pc = closes[i-1]
            trs.append(max(highs[i] - lows[i], abs(highs[i] - pc), abs(lows[i] - pc)))
    atrs = []
    initial = sum(trs[1:period+1]) / period
    atrs.append(initial)
    for i in range(period+1, len(trs)):
        atrs.append((atrs[-1] * (period - 1) + trs[i]) / period)
    return atrs

# =======================
# Signal logic (balanced)
# =======================
def decide_action(symbol):
    rates = _get_rates(symbol, TIMEFRAME, 500)
    if rates is None:
        LAST_AI_DECISIONS[symbol] = {"action": None}
        return None, {}

    closes = [r["close"] for r in rates]
    highs  = [r["high"]  for r in rates]
    lows   = [r["low"]   for r in rates]
    opens  = [r["open"]  for r in rates]

    ema_f = _ema_list(closes, EMA_FAST)
    ema_s = _ema_list(closes, EMA_SLOW)
    rsi_s = _rsi_wilder(closes, RSI_PERIOD)
    atr_s = _atr_wilder(highs, lows, closes, ATR_PERIOD)

    if not (ema_f and ema_s and rsi_s and atr_s):
        LAST_AI_DECISIONS[symbol] = {"action": None}
        return None, {}

    ema_fast_last = ema_f[-1]
    ema_slow_last = ema_s[-1]
    rsi_last      = rsi_s[-1]
    atr_last      = atr_s[-1]

    now_close = closes[-1]
    now_open  = opens[-1]

    trend = "up" if ema_fast_last > ema_slow_last else ("down" if ema_fast_last < ema_slow_last else "flat")

    action, reason = None, ""

    # 1) Trend-aligned entries (utama)
    if trend == "up" and rsi_last >= 50 and now_close > now_open and now_close > ema_fast_last:
        action, reason = "buy", "trend-up + RSI>=50 + green candle + above EMAf"
    elif trend == "down" and rsi_last <= 50 and now_close < now_open and now_close < ema_fast_last:
        action, reason = "sell", "trend-down + RSI<=50 + red candle + below EMAf"
    else:
        # 2) Momentum override (agar cepat ikut arus turun/naik walau EMA belum sempat cross)
        if now_close < ema_fast_last and rsi_last <= RSI_SELL_THR and now_close < now_open:
            action, reason = "sell", "momentum-down override"
        elif now_close > ema_fast_last and rsi_last >= RSI_BUY_THR and now_close > now_open:
            action, reason = "buy", "momentum-up override"

    info = {
        "open": now_open, "close": now_close,
        "ema_fast": float(ema_fast_last), "ema_slow": float(ema_slow_last),
        "rsi": float(rsi_last), "atr": float(atr_last),
        "trend": trend, "reason": reason
    }
    LAST_AI_DECISIONS[symbol] = {"action": action, **info}
    return action, info

def atr_points(symbol, atr_price):
    si = mt5.symbol_info(symbol)
    if not si or not getattr(si, "point", None): return None
    return max(1, int(round(atr_price / si.point)))

# =======================
# Lot sizing (optional risk%)
# =======================
def calc_lot_by_risk(symbol, sl_points, risk_percent=RISK_PERCENT):
    ai = get_account_info() or {}
    equity = float(ai.get("equity", 0) or 0.0)
    if equity <= 0 or sl_points <= 0:
        return float(getattr(config, "LOT_SIZE", 0.01))
    si = mt5.symbol_info(symbol)
    contract_size = getattr(si, "trade_contract_size", None) or getattr(si, "contract_size", None) or 100.0
    point = getattr(si, "point", 0.01)
    vpp = contract_size * point
    if vpp <= 0:
        return float(getattr(config, "LOT_SIZE", 0.01))
    risk_amount = equity * (risk_percent / 100.0)
    lot = risk_amount / (sl_points * vpp)
    vol_step = getattr(si, "volume_step", 0.01) or 0.01
    volume_min = getattr(si, "volume_min", 0.01) or 0.01
    steps = max(1, int(round(lot / vol_step)))
    return float(max(volume_min, round(steps * vol_step, 2)))

# =======================
# Order helpers
# =======================
def sl_tp_prices(symbol, side, sl_points, tp_points):
    si = mt5.symbol_info(symbol)
    ti = mt5.symbol_info_tick(symbol)
    if not si or not ti: return None, None
    point  = getattr(si, "point", None)
    digits = getattr(si, "digits", None)
    if not point or digits is None: return None, None

    price_open = ti.ask if side == "buy" else ti.bid
    sl_offset = float(sl_points) * point
    tp_offset = float(tp_points) * point

    stop_level_points = getattr(si, "trade_stops_level", 0) or 0
    stop_level = stop_level_points * point

    if side == "buy":
        sl_price = max(price_open - sl_offset, price_open - stop_level)
        tp_price = max(price_open + tp_offset, price_open + stop_level)
    else:
        sl_price = min(price_open + sl_offset, price_open + stop_level)
        tp_price = min(price_open - tp_offset, price_open - stop_level)

    return round(sl_price, digits), round(tp_price, digits)

def submit_order(symbol, side, lot, tp_points, sl_points, comment):
    sl_price, tp_price = sl_tp_prices(symbol, side, sl_points, tp_points)
    tick = mt5.symbol_info_tick(symbol)
    entry_price = (tick.ask if side == "buy" else tick.bid) if tick else None

    if sl_price is not None and tp_price is not None and entry_price is not None:
        print(f"[ORDER][prepare] {symbol} {side.upper()} lot={lot} entry={entry_price:.5f} -> SL={sl_price} TP={tp_price}")
    else:
        print(f"[ORDER][prepare] {symbol} {side.upper()} lot={lot} -> price calc failed")

    # try custom handler first
    try:
        result = place_order(
            symbol=symbol, action=side, lot=lot,
            tp=tp_points, sl=sl_points, deviation=20,
            magic=234567, comment=comment
        )
        if isinstance(result, dict) and not result.get("error"):
            print(f"[ORDER][handler] OK -> {result}")
            return result
        else:
            print(f"[ORDER][handler] NG -> {result}")
    except Exception as e:
        print(f"[ORDER][handler] Exception: {e}")

    # fallback direct order_send
    try:
        si = mt5.symbol_info(symbol); ti = mt5.symbol_info_tick(symbol)
        if not si or not ti or sl_price is None or tp_price is None:
            return {"error": "symbol/tick unavailable or price calc failed"}

        req_type = mt5.ORDER_TYPE_BUY if side == "buy" else mt5.ORDER_TYPE_SELL
        price = ti.ask if side == "buy" else ti.bid

        vol_step = getattr(si, "volume_step", None) or 0.01
        volume_min = getattr(si, "volume_min", None) or 0.01
        lot_adj = max(volume_min, round(int(round(lot / vol_step)) * vol_step, 2))

        filling_candidates = [getattr(si, "filling_mode", None), mt5.ORDER_FILLING_FOK, mt5.ORDER_FILLING_IOC, mt5.ORDER_FILLING_RETURN]
        tried, last_err = set(), None
        for fm in filling_candidates:
            if fm is None or fm in tried: continue
            tried.add(fm)
            request = {
                "action": mt5.TRADE_ACTION_DEAL, "symbol": symbol,
                "volume": lot_adj, "type": req_type, "price": price,
                "sl": float(sl_price), "tp": float(tp_price),
                "deviation": 20, "magic": 234567, "comment": comment,
                "type_filling": fm,
            }
            res = mt5.order_send(request)
            last_err = mt5.last_error()
            ok = (res is not None) and (getattr(res, "retcode", None) in RETCODE_OK_SET)
            print(f"[ORDER][direct] try filling={fm} -> retcode={getattr(res,'retcode',None)} order={getattr(res,'order',None)} last_error={last_err}")
            if ok:
                return {"retcode": res.retcode, "order": res.order, "deal": getattr(res, "deal", None)}
        return {"error": f"all filling modes failed, last_error={last_err}"}
    except Exception as e:
        return {"error": f"exception fallback order_send: {e}"}

# =======================
# Trailing stop (ATR)
# =======================
def apply_trailing_stop(symbols):
    if not TRAIL_ENABLE: return
    try:
        for sym in symbols:
            positions = mt5.positions_get(symbol=sym)
            if not positions: continue
            si = mt5.symbol_info(sym); ti = mt5.symbol_info_tick(sym)
            if not si or not ti: continue
            rates = _get_rates(sym, TIMEFRAME, 300)
            if not rates: continue
            atr_series = _atr_wilder([r['high'] for r in rates], [r['low'] for r in rates], [r['close'] for r in rates], ATR_PERIOD)
            if not atr_series: continue
            atr_p = atr_series[-1]
            point = si.point
            atr_pts = max(1, int(round(atr_p / point)))
            trail_step_pts = max(int(0.8 * atr_pts), MIN_SL_PTS)

            for p in positions:
                price_open = getattr(p, "price_open", None) if not isinstance(p, dict) else float(p.get("price_open", 0))
                sl_current = getattr(p, "sl", None) if not isinstance(p, dict) else p.get("sl")
                tp_current = getattr(p, "tp", None) if not isinstance(p, dict) else p.get("tp")
                ticket = getattr(p, "ticket", None) if not isinstance(p, dict) else p.get("ticket")
                ptype = getattr(p, "type", None) if not isinstance(p, dict) else p.get("type")

                if ptype in (mt5.POSITION_TYPE_BUY, 0, "buy"):
                    curr = ti.bid
                    new_sl = curr - trail_step_pts * point
                    if not sl_current or new_sl > sl_current:
                        mt5.order_send({
                            "action": mt5.TRADE_ACTION_SLTP, "symbol": sym,
                            "position": ticket, "sl": float(new_sl), "tp": tp_current,
                            "deviation": 20, "magic": 234567, "comment": "ATR Trail",
                        })
                else:
                    curr = ti.ask
                    new_sl = curr + trail_step_pts * point
                    if not sl_current or new_sl < sl_current:
                        mt5.order_send({
                            "action": mt5.TRADE_ACTION_SLTP, "symbol": sym,
                            "position": ticket, "sl": float(new_sl), "tp": tp_current,
                            "deviation": 20, "magic": 234567, "comment": "ATR Trail",
                        })
    except Exception as e:
        print(f"[ERROR] apply_trailing_stop: {e}")

# =======================
# Bot main cycle
# =======================
def _fallback_pairs_from_config():
    pairs = []
    for sym in getattr(config, "PAIRS", ["XAUUSD"]):
        risk = DEFAULT_RISK.get(sym, {"tp": DEFAULT_ZONE["tp"], "sl": DEFAULT_ZONE["sl"]})
        pairs.append({
            "symbol": sym,
            "lot": float(getattr(config, "LOT_SIZE", FIXED_LOT)),
            "take_profit": risk["tp"],
            "stop_loss":  risk["sl"],
            "action": "ai",
        })
    return pairs

def _cooldown_ok(symbol):
    t_prev = LAST_TRADE_TIME.get(symbol, 0)
    return (time.time() - t_prev) >= COOLDOWN_SEC

def run_bot_cycle():
    print(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] === Bot Cycle Start ===")

    if not ensure_mt5_connection():
        print("[FATAL] MT5 not connected. Skipping cycle.")
        return

    symbols = getattr(config, "PAIRS", ["XAUUSD"])
    ensure_pairs_active(symbols)

    if not get_enabled_flag():
        print("[INFO] Trading disabled (manual stop file / frontend OFF).")
        if os.path.exists(STOP_FILE) and CLOSE_POS_ON_STOP:
            pass
        sync_account_info(); sync_open_positions(); send_ai_status()
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] === Bot Cycle End ===")
        return

    params = get_parameters() or {}
    ai_enabled = bool(params.get("ai_enabled", True))
    raw_pairs = _fallback_pairs_from_config()
    pairs = [p for p in raw_pairs if str(p.get("symbol")) in set(symbols)]

    if not pairs:
        print("[INFO] No trading pairs provided.")
    else:
        for pair in pairs:
            try:
                symbol = str(pair.get("symbol"))
                ok, reason = symbol_preflight(symbol)
                if not ok:
                    print(f"[SKIP] {symbol}: {reason}")
                    continue

                buy_count, sell_count, total_count = open_position_counts(symbol)
                if SINGLE_ENTRY_PER_SYMBOL and total_count >= 1:
                    print(f"[SKIP] {symbol}: already has {total_count} open position(s) — single entry enforced")
                    continue

                decided_action, info = decide_action(symbol)
                print(f"[AI] {symbol}: trend={info.get('trend')} rsi={info.get('rsi'):.2f} ema_f={info.get('ema_fast'):.4f} -> {decided_action} ({info.get('reason')})")

                param_action = str(pair.get("action", "ai")).lower()
                if ai_enabled and param_action in ("ai", "auto"):
                    action_to_use = decided_action
                else:
                    action_to_use = param_action if param_action in ("buy", "sell") else None

                if action_to_use not in ("buy", "sell"):
                    print(f"[SKIP] {symbol}: no actionable signal")
                    continue
                if not _cooldown_ok(symbol):
                    print(f"[SKIP] {symbol}: cooldown")
                    continue

                # Hindari arah campur & patuhi limit
                if action_to_use == "buy" and sell_count > 0:
                    print(f"[SKIP] {symbol}: existing SELL ({sell_count}) — cannot open BUY")
                    continue
                if action_to_use == "sell" and buy_count > 0:
                    print(f"[SKIP] {symbol}: existing BUY ({buy_count}) — cannot open SELL")
                    continue
                if action_to_use == "buy" and buy_count >= MAX_ENTRIES_PER_SYMBOL:
                    print(f"[SKIP] {symbol}: BUY limit reached ({buy_count}/{MAX_ENTRIES_PER_SYMBOL})")
                    continue
                if action_to_use == "sell" and sell_count >= MAX_ENTRIES_PER_SYMBOL:
                    print(f"[SKIP] {symbol}: SELL limit reached ({sell_count}/{MAX_ENTRIES_PER_SYMBOL})")
                    continue

                # ATR-based SL/TP
                atr_price = float(info.get("atr", 0) or 0)
                atr_pts = atr_points(symbol, atr_price) or 0
                if atr_pts <= 0:
                    print(f"[SKIP] {symbol}: ATR unavailable")
                    continue

                sl_pts = max(int(ATR_SL_MULT * atr_pts), MIN_SL_PTS)
                tp_pts = max(int(ATR_TP_MULT * atr_pts), max(sl_pts, MIN_TP_PTS))

                # Lot
                if FORCE_FIXED_LOT:
                    lot = min(float(FIXED_LOT), float(MAX_LOT_CAP))
                    print(f"[LOT] Using FORCE_FIXED_LOT {lot}")
                else:
                    lot = calc_lot_by_risk(symbol, sl_pts, RISK_PERCENT)
                    if lot > MAX_LOT_CAP:
                        print(f"[WARN] calc_lot_by_risk {lot} > MAX_LOT_CAP {MAX_LOT_CAP}, capping.")
                        lot = float(MAX_LOT_CAP)

                print(f"[EXEC] {symbol} {action_to_use} lot={lot} tpPts={tp_pts} slPts={sl_pts}")
                result = submit_order(
                    symbol=symbol, side=action_to_use, lot=lot,
                    tp_points=tp_pts, sl_points=sl_pts, comment=AI_NAME
                )

                if isinstance(result, dict) and not result.get("error"):
                    LAST_EXECUTED_DIR[symbol] = action_to_use
                    LAST_TRADE_TIME[symbol] = time.time()
                else:
                    print(f"[ERR] submit_order -> {result}")

                send_log({
                    "timestamp": datetime.now().isoformat(),
                    "symbol": symbol,
                    "action": action_to_use,
                    "lot": lot,
                    "tp_points": tp_pts,
                    "sl_points": sl_pts,
                    "ai_info": info,
                    "result": result
                })

            except Exception as e:
                print(f"[ERROR] exception in loop for {pair}: {e}")
                send_log({
                    "timestamp": datetime.now().isoformat(),
                    "symbol": str(pair.get("symbol")),
                    "action": "error",
                    "result": {"error": f"exception in loop: {e}"}
                })

    try:
        apply_trailing_stop(symbols)
    except Exception as e:
        print(f"[WARN] trailing manager error: {e}")

    sync_account_info()
    sync_open_positions()
    send_ai_status()
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] === Bot Cycle End ===")

# =======================
# Entrypoint
# =======================
def main():
    if not init_mt5():
        print("[FATAL] Could not initialize MT5. Exiting...")
        return
    try:
        print("[INFO] Starting trading bot loop...")
        while True:
            run_bot_cycle()
            time.sleep(INTERVAL_SECONDS)
    except KeyboardInterrupt:
        print("\n[INFO] Bot stopped by user.")
    except Exception as e:
        print(f"[FATAL] Unexpected error in main loop: {e}")
    finally:
        shutdown_mt5()

if __name__ == "__main__":
    main()