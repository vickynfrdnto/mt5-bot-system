import os
import time
from datetime import datetime
import requests
import MetaTrader5 as mt5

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
# CONFIG & CONSTANTS
# =======================
API_BASE_URL     = "http://localhost:3000"
INTERVAL_SECONDS = getattr(config, "INTERVAL_SECONDS", 1)  # super agresif → cek cepat
REQUEST_TIMEOUT  = 5
RECONNECT_DELAY  = 5

AI_NAME   = "SuperAggressive v1"

# Anti-overtrade (untuk super agresif, kecilkan cooldown)
COOLDOWN_SEC    = getattr(config, "COOLDOWN_SEC", 2)  # jeda minimal antar eksekusi per simbol

# Manual stop (file-based kill switch)
STOP_FILE         = getattr(config, "STOP_FILE", "bot.stop")
CLOSE_POS_ON_STOP = bool(getattr(config, "CLOSE_POSITIONS_ON_STOP", False))

# Trailing stop (opsional – tetap aktif bila ingin)
TRAIL_ENABLE    = getattr(config, "TRAIL_ENABLE", True)
TRAIL_START     = getattr(config, "TRAIL_START", 200)
TRAIL_STEP      = getattr(config, "TRAIL_STEP", 100)

LAST_AI_DECISIONS = {}
LAST_EXECUTED_DIR = {}     # simbol -> "buy"/"sell"
LAST_TRADE_TIME   = {}     # simbol -> timestamp

# Default SL/TP kecil (points). EURUSD biasanya point=0.01 → 10 points = 0.10
DEFAULT_RISK = {
    "EURUSD": {"tp": 20,  "sl": 10},   # RR 1:2 (TP 20, SL 10)
    "AUDJPY": {"tp": 100, "sl": 50},   # jika dipakai
}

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

# =======================
# Backend sync
# =======================
def get_parameters():
    return http_get("/api/parameters") or {}

def _frontend_enabled_flag():
    status = http_get("/api/bot-status") or {}
    return bool(status.get("connected")) or bool(get_parameters().get("enabled"))

def get_enabled_flag():
    # Bot OFF kalau ada stop-file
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
            last_action = None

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
# Indicator / Price helpers (super agresif)
# =======================
def get_last_two_closes(symbol, timeframe=mt5.TIMEFRAME_M1):
    """Ambil 2 close terakhir untuk momentum super agresif."""
    try:
        rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, 2)
        if rates is None or len(rates) < 2:
            return None, None
        return float(rates[-2]["close"]), float(rates[-1]["close"])
    except Exception as e:
        print(f"[ERROR] get_last_two_closes({symbol}): {e}")
        return None, None

def decide_momentum_action(symbol):
    """
    Langsung BUY jika close_now > close_prev.
    Langsung SELL jika close_now < close_prev.
    Tidak ada threshold, agar benar-benar responsif.
    """
    prev_close, now_close = get_last_two_closes(symbol, mt5.TIMEFRAME_M1)
    action = None
    if prev_close is not None and now_close is not None:
        if now_close > prev_close:
            action = "buy"
        elif now_close < prev_close:
            action = "sell"
    LAST_AI_DECISIONS[symbol] = {
        "action": action,
        "prev_close": prev_close,
        "now_close": now_close
    }
    return action, prev_close, now_close

# =======================
# MT5 helpers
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

def has_open_position(symbol):
    return len(list_open_positions(symbol)) > 0

def get_open_direction(symbol):
    """
    Return "buy" jika ada posisi buy, "sell" jika ada posisi sell, kalau campur/none -> None.
    """
    poss = list_open_positions(symbol)
    dirs = set()
    for p in poss:
        # p.get("type") bisa 0=buy, 1=sell di MT5; mt5_handler mungkin sudah normalisasi.
        t = p.get("type")
        if t in (0, "buy", mt5.POSITION_TYPE_BUY):
            dirs.add("buy")
        elif t in (1, "sell", mt5.POSITION_TYPE_SELL):
            dirs.add("sell")
    if len(dirs) == 1:
        return list(dirs)[0]
    return None

def close_all_positions(symbols=None):
    try:
        positions = mt5.positions_get()
        if positions is None:
            return
        for p in positions:
            sym = p.symbol
            if symbols and sym not in symbols:
                continue
            vol = p.volume
            ticket = p.ticket
            if p.type == mt5.POSITION_TYPE_BUY:
                req_type = mt5.ORDER_TYPE_SELL
                price = mt5.symbol_info_tick(sym).bid
            else:
                req_type = mt5.ORDER_TYPE_BUY
                price = mt5.symbol_info_tick(sym).ask
            request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": sym,
                "volume": vol,
                "type": req_type,
                "position": ticket,
                "price": price,
                "deviation": 20,
                "magic": 234567,
                "comment": "Close on stop/switch",
            }
            mt5.order_send(request)
    except Exception as e:
        print(f"[ERROR] close_all_positions: {e}")

def close_positions_if_opposite(symbol, new_dir):
    """
    Jika ada posisi berlawanan dengan new_dir, tutup semuanya dulu (auto switch).
    """
    try:
        poss = mt5.positions_get(symbol=symbol)
        if not poss:
            return
        for p in poss:
            is_buy_pos = (p.type == mt5.POSITION_TYPE_BUY)
            opposite = (new_dir == "buy" and not is_buy_pos) or (new_dir == "sell" and is_buy_pos)
            if opposite:
                if is_buy_pos:
                    req_type = mt5.ORDER_TYPE_SELL
                    price = mt5.symbol_info_tick(symbol).bid
                else:
                    req_type = mt5.ORDER_TYPE_BUY
                    price = mt5.symbol_info_tick(symbol).ask
                request = {
                    "action": mt5.TRADE_ACTION_DEAL,
                    "symbol": symbol,
                    "volume": p.volume,
                    "type": req_type,
                    "position": p.ticket,
                    "price": price,
                    "deviation": 20,
                    "magic": 234567,
                    "comment": "Auto switch close",
                }
                mt5.order_send(request)
    except Exception as e:
        print(f"[ERROR] close_positions_if_opposite: {e}")

# =======================
# Risk helpers
# =======================
def coalesce_risk(symbol, tp_val, sl_val):
    dflt = DEFAULT_RISK.get(symbol, {"tp": 20, "sl": 10})
    # SL dasar kecil
    try:
        sl = float(sl_val) if sl_val and float(sl_val) > 0 else float(dflt["sl"])
    except Exception:
        sl = float(dflt["sl"])
    # TP = 2x SL bila tidak diset
    try:
        tp = float(tp_val) if tp_val and float(tp_val) > 0 else sl * 2
    except Exception:
        tp = sl * 2
    return tp, sl

# =======================
# Trailing Stop Manager
# =======================
def apply_trailing_stop(symbols):
    if not TRAIL_ENABLE:
        return
    try:
        for sym in symbols:
            positions = mt5.positions_get(symbol=sym)
            if not positions:
                continue
            ti = mt5.symbol_info_tick(sym)
            if ti is None:
                continue
            point = mt5.symbol_info(sym).point
            for p in positions:
                if p.type == mt5.POSITION_TYPE_BUY:
                    current_price = ti.bid
                    profit_points = (current_price - p.price_open) / point
                    new_sl = current_price - (TRAIL_STEP * point)
                else:
                    current_price = ti.ask
                    profit_points = (p.price_open - current_price) / point
                    new_sl = current_price + (TRAIL_STEP * point)

                if profit_points >= TRAIL_START:
                    # Geser hanya jika lebih ketat dari SL sekarang
                    if (p.type == mt5.POSITION_TYPE_BUY and (p.sl is None or new_sl > p.sl)) or \
                       (p.type == mt5.POSITION_TYPE_SELL and (p.sl is None or new_sl < p.sl)):
                        req = {
                            "action": mt5.TRADE_ACTION_SLTP,
                            "symbol": sym,
                            "position": p.ticket,
                            "sl": new_sl,
                            "tp": p.tp,  # jangan ubah TP
                            "deviation": 20,
                            "magic": 234567,
                            "comment": "Trailing SL",
                        }
                        mt5.order_send(req)
    except Exception as e:
        print(f"[ERROR] apply_trailing_stop: {e}")

# =======================
# Bot cycle
# =======================
def _fallback_pairs_from_config():
    pairs = []
    for sym in getattr(config, "PAIRS", ["EURUSD"]):  # fokus 1 pair default
        risk = DEFAULT_RISK.get(sym, {"tp": 20, "sl": 10})
        pairs.append({
            "symbol": sym,
            "lot": 0.01,
            "take_profit": risk["tp"],
            "stop_loss": risk["sl"],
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

    symbols = getattr(config, "PAIRS", ["EURUSD"])
    ensure_pairs_active(symbols)

    # Manual stop / Frontend toggle
    enabled = get_enabled_flag()
    if not enabled:
        print("[INFO] Trading disabled (manual stop file or frontend toggle OFF).")
        if os.path.exists(STOP_FILE) and CLOSE_POS_ON_STOP:
            close_all_positions(symbols)
        sync_account_info()
        sync_open_positions()
        send_ai_status()
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] === Bot Cycle End ===")
        return

    params = get_parameters() or {}
    ai_enabled = bool(params.get("ai_enabled", True))
    raw_pairs = params.get("pairs") or _fallback_pairs_from_config()
    pairs = [p for p in raw_pairs if str(p.get("symbol")) in set(symbols)]

    if not pairs:
        print("[INFO] No trading pairs provided.")
    else:
        for pair in pairs:
            try:
                symbol = str(pair.get("symbol"))
                lot = float(pair.get("lot", 0.01))
                tp, sl = coalesce_risk(symbol, pair.get("take_profit"), pair.get("stop_loss"))
                param_action = str(pair.get("action", "ai")).lower()

                # === SUPER AGGRESSIVE DECISION ===
                # Abaikan indikator lama, pakai momentum candle M1 (last close vs prev close)
                decided_action, prev_close, now_close = decide_momentum_action(symbol)
                print(f"[AI] {symbol}: prev_close={prev_close} now_close={now_close} -> {decided_action}")

                if ai_enabled and param_action in ("ai", "auto"):
                    action_to_use = decided_action
                else:
                    action_to_use = param_action if param_action in ("buy", "sell") else None

                # Validasi & anti-overtrade
                if action_to_use not in ("buy", "sell"):
                    print(f"[SKIP] {symbol}: no actionable signal")
                    continue
                if not _cooldown_ok(symbol):
                    print(f"[SKIP] {symbol}: cooldown not passed")
                    continue

                # Auto switch: kalau ada posisi berlawanan, tutup dulu
                open_dir = get_open_direction(symbol)
                if open_dir and open_dir != action_to_use:
                    print(f"[SWITCH] {symbol}: {open_dir} -> {action_to_use} (closing opposite first)")
                    close_positions_if_opposite(symbol, action_to_use)
                    # tidak perlu menunggu lama; lanjut order arah baru

                # Kalau sudah ada posisi searah & tercatat, skip biar tidak spam
                if open_dir == action_to_use and LAST_EXECUTED_DIR.get(symbol) == action_to_use:
                    print(f"[SKIP] {symbol}: position open & same direction ({action_to_use})")
                    continue

                print(f"[EXEC] {symbol} {action_to_use} lot={lot} tp={tp} sl={sl}")
                result = place_order(
                    symbol=symbol,
                    action=action_to_use,
                    lot=lot,
                    tp=tp,
                    sl=sl,
                    deviation=20,
                    magic=234567,
                    comment="SuperAggressive Entry (M1 momentum)"
                )

                if isinstance(result, dict) and not result.get("error"):
                    LAST_EXECUTED_DIR[symbol] = action_to_use
                    LAST_TRADE_TIME[symbol] = time.time()

                send_log({
                    "timestamp": datetime.now().isoformat(),
                    "symbol": symbol,
                    "action": action_to_use,
                    "lot": lot,
                    "tp": tp,
                    "sl": sl,
                    "result": result
                })

            except Exception as e:
                send_log({
                    "timestamp": datetime.now().isoformat(),
                    "symbol": str(pair.get("symbol")),
                    "action": "error",
                    "result": {"error": f"exception in loop: {e}"}
                })

    # Trailing stop management (opsional)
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