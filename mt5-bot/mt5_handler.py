import time
import MetaTrader5 as mt5
import config

# ===== Default risk config (bisa override di config.py) =====
DEFAULT_RISK = getattr(config, "DEFAULT_RISK", {
    "XAUUSD": {"tp": 20, "sl": 30},
})

# ===== Utilities / logging simple =====
def _log(level, *args):
    print(f"[{level}] {' '.join(str(a) for a in args)}")


# ==============================
# Inisialisasi / koneksi MT5
# ==============================
def init_mt5():
    try:
        ok = mt5.initialize(
            path=config.MT5_PATH,
            login=config.MT5_LOGIN,
            password=config.MT5_PASSWORD,
            server=config.MT5_SERVER
        )
        if not ok:
            _log("ERROR", "MT5 initialize() failed:", mt5.last_error())
            return False
        _log("INFO", "MT5 initialized successfully")
        return True
    except Exception as e:
        _log("ERROR", "Exception during init_mt5():", e)
        return False


def shutdown_mt5():
    try:
        mt5.shutdown()
        _log("INFO", "MT5 connection closed")
    except Exception as e:
        _log("ERROR", "Exception during shutdown_mt5():", e)


def is_mt5_connected():
    try:
        info = mt5.terminal_info()
        return info is not None
    except Exception:
        return False


def safe_init(retries: int = 2, delay: float = 2.0):
    if is_mt5_connected():
        _log("INFO", "MT5 already connected.")
        return True

    for attempt in range(1, retries + 1):
        _log("INFO", f"Attempting MT5 init (attempt {attempt}/{retries})...")
        if init_mt5():
            return True
        _log("WARN", f"Init failed. Waiting {delay}s before next try...")
        time.sleep(delay)

    _log("ERROR", "All MT5 init attempts failed.")
    return False


# ==============================
# Fungsi cek & aktifkan pair
# ==============================
def ensure_symbols_active(pairs):
    if not is_mt5_connected():
        _log("ERROR", "ensure_symbols_active: MT5 not connected.")
        return {}

    activated = {}
    for pair in pairs:
        try:
            s_info = mt5.symbol_info(pair)
            if s_info is None:
                _log("ERROR", f"Symbol {pair} not found on broker.")
                activated[pair] = None
                continue

            if not s_info.visible:
                ok = mt5.symbol_select(pair, True)
                if ok:
                    _log("INFO", f"Symbol {pair} activated in Market Watch.")
                else:
                    _log("WARN", f"Failed to activate symbol {pair}.")
            else:
                _log("INFO", f"Symbol {pair} already visible.")
            activated[pair] = s_info.name
        except Exception as e:
            _log("ERROR", f"ensure_symbols_active exception for {pair}:", e)
            activated[pair] = None

    return activated


def ensure_pairs_active(pairs):
    if not is_mt5_connected():
        _log("ERROR", "ensure_pairs_active: MT5 not connected.")
        return {}

    try:
        all_symbols = mt5.symbols_get()
    except Exception as e:
        _log("ERROR", "Failed to get all symbols:", e)
        return {p: None for p in pairs}

    names = [s.name for s in all_symbols]
    matched = {}

    for pair in pairs:
        found = None
        for name in names:
            if name.upper().startswith(pair.upper()):
                found = name
                break

        if not found:
            _log("NOT FOUND", f"{pair} not found among available symbols.")
            matched[pair] = None
            continue

        try:
            info = mt5.symbol_info(found)
            if info and not info.visible:
                ok = mt5.symbol_select(found, True)
                if ok:
                    _log("ACTIVATED", f"{pair} -> {found} activated.")
                else:
                    _log("WARNING", f"{pair} -> {found} activation failed.")
            else:
                _log("OK", f"{pair} -> {found} already active.")
            matched[pair] = found
        except Exception as e:
            _log("ERROR", f"Error handling symbol {found}:", e)
            matched[pair] = None

    return matched


# ==============================
# Ambil data harga
# ==============================
def get_recent_closes(symbol, timeframe=mt5.TIMEFRAME_M1, bars=50):
    try:
        rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, bars)
        if rates is None or len(rates) == 0:
            return []
        return [float(r['close']) for r in rates]
    except Exception as e:
        _log("ERROR", f"get_recent_closes({symbol}): {e}")
        return []


# ==============================
# Ambil info akun & posisi
# ==============================
def get_account_info():
    if not is_mt5_connected():
        _log("ERROR", "get_account_info: MT5 not connected.")
        return None

    try:
        info = mt5.account_info()
        if info is None:
            _log("ERROR", "Failed to get account info:", mt5.last_error())
            return None
        return info._asdict()
    except Exception as e:
        _log("ERROR", "Exception in get_account_info():", e)
        return None


def get_open_positions():
    if not is_mt5_connected():
        _log("ERROR", "get_open_positions: MT5 not connected.")
        return []

    try:
        positions = mt5.positions_get()
        if positions is None:
            _log("INFO", "No open positions.")
            return []
        return [p._asdict() for p in positions]
    except Exception as e:
        _log("ERROR", "Exception in get_open_positions():", e)
        return []


# ==============================
# Helpers
# ==============================
def _round_to_step(value, step, digits):
    """Bulatkan volume ke kelipatan step dan ke batas digit aman."""
    if step <= 0:
        return round(value, digits)
    # hindari floating noise
    k = round(value / step)
    return round(k * step, digits)


def _choose_filling_mode(symbol_info):
    """
    Default RETURN (paling kompatibel).
    Nanti kalau ditolak, kita fallback IOC → FOK.
    """
    return mt5.ORDER_FILLING_RETURN


# ==============================
# Eksekusi order (FIXED TP/SL + spread buffer + lot default 0.01)
# ==============================
def place_order(
    symbol,
    action,
    lot=0.01,   # default lot kecil
    tp=None,
    sl=None,
    deviation=10,
    magic=123456,
    comment="bot-trade"
):
    if not is_mt5_connected():
        return {"error": "MT5 not connected"}

    try:
        s_info = mt5.symbol_info(symbol)
        if s_info is None:
            return {"error": f"Symbol {symbol} not found"}

        if not s_info.visible:
            mt5.symbol_select(symbol, True)

        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            return {"error": f"Failed to get tick for {symbol}"}

        action_l = str(action).lower()
        if action_l not in ("buy", "sell"):
            return {"error": f"Invalid action '{action}'"}

        # ===== Volume guard: default 0.01, snap ke step & batas broker =====
        vol_min   = float(getattr(s_info, "volume_min", 0.0) or 0.0)
        vol_max   = float(getattr(s_info, "volume_max", 100.0) or 100.0)
        vol_step  = float(getattr(s_info, "volume_step", 0.01) or 0.01)
        digits_vol = 2 if vol_step < 0.1 else 1

        lot = float(lot) if lot is not None else 0.01
        lot = max(lot, vol_min if vol_min > 0 else 0.01)
        lot = min(lot, vol_max)
        lot = _round_to_step(lot, vol_step, digits_vol)

        # ===== Harga & point =====
        price = tick.ask if action_l == "buy" else tick.bid
        order_type = mt5.ORDER_TYPE_BUY if action_l == "buy" else mt5.ORDER_TYPE_SELL
        point = s_info.point

        # ===== Minimal stop + spread buffer =====
        min_dist_points = (s_info.trade_stops_level or 0) * point
        spread = max(tick.ask - tick.bid, 0.0)
        buffer = spread * 2.0
        min_sl_tp = max(min_dist_points, buffer)

        # ===== Default risk (points) jika tp/sl None =====
        dflt = DEFAULT_RISK.get(symbol, {"tp": 50, "sl": 30})
        tp_pts = float(tp) if tp else float(dflt["tp"])
        sl_pts = float(sl) if sl else float(dflt["sl"])

        # ===== Hitung SL/TP =====
        if action_l == "buy":
            sl_price = price - max(sl_pts * point, min_sl_tp)
            tp_price = price + max(tp_pts * point, min_sl_tp)
        else:
            sl_price = price + max(sl_pts * point, min_sl_tp)
            tp_price = price - max(tp_pts * point, min_sl_tp)

        # ===== Bulatkan =====
        price    = round(price,    s_info.digits)
        sl_price = round(sl_price, s_info.digits)
        tp_price = round(tp_price, s_info.digits)

        # ===== Compose request =====
        filling_mode = _choose_filling_mode(s_info)
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": float(lot),
            "type": order_type,
            "price": price,
            "sl": sl_price,
            "tp": tp_price,
            "deviation": int(deviation),
            "magic": int(magic),
            "comment": str(comment),
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": filling_mode,
        }

        # ===== Kirim order, fallback kalau filling mode unsupported =====
        result = mt5.order_send(request)
        if result is None:
            return {"error": "order_send returned None"}

        if getattr(result, "retcode", None) != mt5.TRADE_RETCODE_DONE:
            # Jika unsupported filling mode, coba fallback berurutan
            err_comment = f"{getattr(result,'comment', '')}".lower()
            ret = int(getattr(result, "retcode", 0) or 0)

            unsupported = ("unsupported filling mode" in err_comment) or (ret in (mt5.TRADE_RETCODE_INVALID_FILL, 10030))
            if unsupported:
                # coba IOC lalu FOK
                for fm in (mt5.ORDER_FILLING_IOC, mt5.ORDER_FILLING_FOK):
                    request["type_filling"] = fm
                    res2 = mt5.order_send(request)
                    if res2 and getattr(res2, "retcode", None) == mt5.TRADE_RETCODE_DONE:
                        return {"request": request, "result": _safe_serialize_result(res2)}
                # gagal semua
                return {
                    "error": f"Order failed (filling mode variants tried). retcode={result.retcode}, comment={result.comment}",
                    "request": request,
                    "raw": _safe_serialize_result(result),
                }

            return {
                "error": f"Order failed, retcode={result.retcode}, comment={result.comment}",
                "request": request,
                "raw": _safe_serialize_result(result),
            }

        return {"request": request, "result": _safe_serialize_result(result)}

    except Exception as e:
        _log("ERROR", f"Exception in place_order(): {e}")
        return {"error": f"Exception in place_order: {e}"}


def _safe_serialize_result(result):
    try:
        if hasattr(result, "_asdict"):
            return result._asdict()
        if hasattr(result, "__dict__") and result.__dict__:
            return dict(result.__dict__)
        return {"result": str(result)}
    except Exception:
        return {"result": str(result)}


# ==============================
# Modul test / debug
# ==============================
if __name__ == "__main__":
    if safe_init(retries=2, delay=1.0):
        _log("INFO", "MT5 connected. Running symbol activation test.")
        pairs = getattr(config, "PAIRS", ["XAUUSD"])
        map_activated = ensure_symbols_active(pairs)
        _log("INFO", "Activation result:", map_activated)

        acct = get_account_info()
        _log("INFO", "Account info (partial):", acct and {k: acct.get(k) for k in ("login", "balance", "leverage")})

        closes = get_recent_closes("XAUUSD", mt5.TIMEFRAME_M1, 10)
        _log("INFO", "Recent closes:", closes)

        shutdown_mt5()
    else:
        _log("ERROR", "Could not initialize MT5 in __main__ test.")