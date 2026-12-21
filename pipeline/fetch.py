"""Data fetchers. Each returns pandas objects and never raises: failures are
logged into the shared `errors` list so one bad source never blocks the page."""
from __future__ import annotations

import io
import os
import sys
import time
from typing import Dict, List

import pandas as pd
import requests

import config as C

UA = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0 Safari/537.36"
    )
}
SESSION = requests.Session()
SESSION.headers.update(UA)
T0 = time.time()


def log(msg):
    print(f"[{time.time() - T0:6.1f}s] {msg}", flush=True)


def _get(url, errors, label, tries=2, timeout=20, **kw):
    for attempt in range(tries):
        try:
            r = SESSION.get(url, timeout=timeout, **kw)
            r.raise_for_status()
            return r
        except Exception as e:  # noqa: BLE001
            if attempt == tries - 1:
                errors.append(f"{label}: {type(e).__name__}: {str(e)[:120]}")
            else:
                time.sleep(1.5)
    return None


# --------------------------------------------------------------------- FRED
FRED_KEY = os.environ.get("FRED_API_KEY", "").strip()


def fred_api_series(fred_id, errors, start=C.HISTORY_START):
    url = "https://api.stlouisfed.org/fred/series/observations"
    r = _get(url, errors, f"FRED API {fred_id}",
             params={"series_id": fred_id, "api_key": FRED_KEY, "file_type": "json", "observation_start": start})
    if r is None:
        return None
    obs = r.json().get("observations", [])
    s = pd.Series({pd.to_datetime(o["date"]): pd.to_numeric(o["value"], errors="coerce") for o in obs}).dropna()
    s.name = fred_id
    return s if len(s) else None


def fred_series(fred_id: str, errors: List[str], start=C.HISTORY_START) -> pd.Series | None:
    if FRED_KEY:
        return fred_api_series(fred_id, errors, start)
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={fred_id}&cosd={start}"
    r = _get(url, errors, f"FRED {fred_id}")
    if r is None:
        return None
    try:
        df = pd.read_csv(io.StringIO(r.text))
        date_col = df.columns[0]  # 'observation_date' (new) or 'DATE' (old)
        s = pd.to_numeric(df[df.columns[1]], errors="coerce")
        s.index = pd.to_datetime(df[date_col])
        s = s.dropna()
        s.name = fred_id
        return s if len(s) else None
    except Exception as e:  # noqa: BLE001
        errors.append(f"FRED {fred_id} parse: {e}")
        return None


def fetch_fred(errors, budget=300) -> Dict[str, pd.Series]:
    out, fails, t = {}, 0, time.time()
    log(f"FRED: {len(C.FRED_SERIES)} series via {'API key' if FRED_KEY else 'fredgraph.csv'}")
    for key, (fid, *_rest) in C.FRED_SERIES.items():
        if fails >= 4 and not out:
            errors.append("FRED unreachable from this runner — skipped remaining series (add a FRED_API_KEY secret)")
            break
        if time.time() - t > budget:
            errors.append(f"FRED time budget hit after {len(out)} series")
            break
        s = fred_series(fid, errors)
        if s is not None:
            out[key] = s
        else:
            fails += 1
        time.sleep(0.15)
    log(f"FRED: got {len(out)}/{len(C.FRED_SERIES)}")
    return out


# ------------------------------------------------------------------ Prices
def _yf_closes(tickers: List[str], period: str, errors) -> pd.DataFrame:
    import yfinance as yf

    frames = []
    for i in range(0, len(tickers), 100):
        chunk = tickers[i : i + 100]
        try:
            df = yf.download(
                chunk, period=period, auto_adjust=True, progress=False,
                threads=True, group_by="column", timeout=20,
            )
            if df is None or df.empty:
                continue
            closes = df["Close"] if isinstance(df.columns, pd.MultiIndex) else df[["Close"]].rename(columns={"Close": chunk[0]})
            frames.append(closes)
        except Exception as e:  # noqa: BLE001
            errors.append(f"yfinance chunk {i}: {e}")
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, axis=1)
    out.index = pd.to_datetime(out.index).tz_localize(None)
    return out.loc[:, ~out.columns.duplicated()]


def _stooq_close(ticker: str, errors) -> pd.Series | None:
    sym = ticker.lower().replace("^", "")
    if not ticker.startswith("^") and "." not in ticker and "=" not in ticker:
        sym = f"{sym}.us"
    r = _get(f"https://stooq.com/q/d/l/?s={sym}&i=d", errors, f"Stooq {ticker}", tries=1, timeout=10)
    if r is None or "Date" not in r.text[:20]:
        return None
    df = pd.read_csv(io.StringIO(r.text), parse_dates=["Date"]).set_index("Date")
    return df["Close"].dropna()


def fetch_prices(errors) -> pd.DataFrame:
    tickers = list(dict.fromkeys(
        list(C.INDICES) + list(C.MACRO_TICKERS) + list(C.SECTORS) + list(C.FACTORS)
        + list(C.HALAL_ETFS) + C.BENCHMARKS
    ))
    log(f"Prices: {len(tickers)} tickers from Yahoo")
    px = _yf_closes(tickers, "3y", errors)
    missing = [t for t in tickers if t not in px.columns or px[t].dropna().empty]
    log(f"Prices: Yahoo returned {len(tickers) - len(missing)}, missing {len(missing)}")
    t0 = time.time()
    for t in missing:  # fallback for anything Yahoo dropped (time-boxed)
        if time.time() - t0 > 90:
            errors.append(f"price unavailable: {t} (fallback time budget)")
            continue
        s = _stooq_close(t, [])
        if s is not None and len(s):
            px[t] = s[s.index >= px.index.min()] if len(px) else s
        else:
            errors.append(f"price unavailable: {t}")
    return px.sort_index()


def fetch_breadth_universe(errors):
    r = _get(C.SP500_CONSTITUENTS_URL, errors, "S&P 500 constituents")
    if r is None:
        return pd.DataFrame(), {}
    cons = pd.read_csv(io.StringIO(r.text))
    cons["yf"] = cons["Symbol"].str.replace(".", "-", regex=False)
    sector_map = dict(zip(cons["yf"], cons["GICS Sector"]))
    log(f"Breadth: downloading {len(cons)} S&P 500 members")
    closes = _yf_closes(list(cons["yf"]), "15mo", errors)
    log(f"Breadth: got {closes.shape[1] if len(closes) else 0} members")
    return closes, sector_map


# --------------------------------------------------------------- CFTC COT
def fetch_cot(errors) -> Dict[str, pd.DataFrame]:
    out = {}
    base = "https://publicreporting.cftc.gov/resource/gpe5-46if.json"
    for key, (code, _name) in C.COT_CONTRACTS.items():
        params = {
            "$where": f"cftc_contract_market_code='{code}'",
            "$order": "report_date_as_yyyy_mm_dd DESC",
            "$limit": 260,
        }
        r = _get(base, errors, f"CFTC {code}", params=params)
        if r is None:
            continue
        try:
            df = pd.DataFrame(r.json())
            num = lambda c: pd.to_numeric(df[c], errors="coerce")  # noqa: E731
            out[key] = pd.DataFrame({
                "date": pd.to_datetime(df["report_date_as_yyyy_mm_dd"]),
                "lev_net": num("lev_money_positions_long") - num("lev_money_positions_short"),
                "am_net": num("asset_mgr_positions_long") - num("asset_mgr_positions_short"),
                "dealer_net": num("dealer_positions_long_all") - num("dealer_positions_short_all"),
                "oi": num("open_interest_all"),
            }).sort_values("date").set_index("date")
        except Exception as e:  # noqa: BLE001
            errors.append(f"CFTC {code} parse: {e}")
    return out


# ------------------------------------------------------- CNN Fear & Greed
def fetch_fear_greed(errors):
    r = _get("https://production.dataviz.cnn.io/index/fearandgreed/graphdata", errors, "CNN Fear & Greed",
             headers={**UA, "Referer": "https://www.cnn.com/", "Origin": "https://www.cnn.com"})
    if r is None:
        return None
    try:
        j = r.json()
        fg = j["fear_and_greed"]
        hist = j.get("fear_and_greed_historical", {}).get("data", [])
        s = pd.Series({pd.to_datetime(p["x"], unit="ms"): p["y"] for p in hist}).sort_index()
        return {
            "score": round(float(fg["score"]), 1), "rating": fg.get("rating", ""),
            "prev_close": fg.get("previous_close"), "week_ago": fg.get("previous_1_week"),
            "month_ago": fg.get("previous_1_month"), "year_ago": fg.get("previous_1_year"),
            "hist": s,
        }
    except Exception as e:  # noqa: BLE001
        errors.append(f"CNN Fear & Greed parse: {e}")
        return None


# ------------------------------------------------------------------ Canada
def fetch_boc(errors) -> Dict[str, pd.Series]:
    out = {}
    for key, (sid, *_r) in C.BOC_SERIES.items():
        r = _get(f"https://www.bankofcanada.ca/valet/observations/{sid}/json?start_date=2018-01-01",
                 errors, f"BoC {sid}")
        if r is None:
            continue
        try:
            obs = r.json()["observations"]
            s = pd.Series({pd.to_datetime(o["d"]): float(o[sid]["v"]) for o in obs if o.get(sid, {}).get("v") not in (None, "")})
            if len(s):
                out[key] = s.sort_index()
        except Exception as e:  # noqa: BLE001
            errors.append(f"BoC {sid} parse: {e}")
    return out


def fetch_statcan(errors) -> Dict[str, pd.Series]:
    out = {}
    url = "https://www150.statcan.gc.ca/t1/wds/rest/getDataFromVectorsAndLatestNPeriods"
    for key, (vec, *_r) in C.STATCAN_VECTORS.items():
        try:
            r = SESSION.post(url, json=[{"vectorId": vec, "latestN": 120}], timeout=30)
            r.raise_for_status()
            pts = r.json()[0]["object"]["vectorDataPoint"]
            s = pd.Series({pd.to_datetime(p["refPer"]): float(p["value"]) for p in pts if p.get("value") is not None})
            if len(s):
                out[key] = s.sort_index()
        except Exception as e:  # noqa: BLE001
            errors.append(f"StatCan v{vec}: {type(e).__name__}: {str(e)[:100]}")
    return out


def fetch_valuation(errors):
    """Trailing/forward P/E of SPY from Yahoo — best effort only."""
    try:
        import yfinance as yf

        info = yf.Ticker("SPY").info or {}
        return {"trailing_pe": info.get("trailingPE"), "forward_pe": info.get("forwardPE")}
    except Exception as e:  # noqa: BLE001
        errors.append(f"valuation: {e}")
        return {}
