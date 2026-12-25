"""Build docs/data/dashboard.json for the Malik Invest Macro & Markets Dashboard.

    python pipeline/build_data.py            # live data (used by GitHub Actions)
    python pipeline/build_data.py --demo     # synthetic data, for layout testing only
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import config as C  # noqa: E402
from analysis import build_analysis, fmt  # noqa: E402
from compute import (build_breadth, build_macro, build_markets, build_positioning,  # noqa: E402
                     build_releases, r, utc_now_iso)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "docs", "data")


def canada_read(D, markets):
    b = []
    last = lambda k: float(D[k].dropna().iloc[-1]) if k in D and len(D[k].dropna()) else None  # noqa: E731
    br, cpi, tr, md, u, g2, g10 = (last(k) for k in ("boc_rate", "ca_cpi_yoy", "cpi_trim", "cpi_median", "ca_unrate", "goc2", "goc10"))
    if br is not None:
        b.append(f"Bank of Canada policy rate {fmt(br, 2, '%')}; GoC 2y {fmt(g2, 2, '%')} / 10y {fmt(g10, 2, '%')}.")
    if cpi is not None:
        b.append(f"Canada CPI {fmt(cpi, 1, '%')} y/y; BoC core measures CPI-trim {fmt(tr, 1, '%')}, CPI-median {fmt(md, 1, '%')}.")
    if u is not None:
        b.append(f"Canadian unemployment {fmt(u, 1, '%')} — {'slack is building, which keeps the BoC biased to ease' if u > 6.5 else 'labour market still reasonably firm'}.")
    t2 = last("t2")
    if g2 is not None and t2 is not None:
        sp = (g2 - t2) * 100
        b.append(f"Canada–US 2y spread {fmt(sp, 0, 'bp', True)}: a wider negative spread typically pressures CAD (higher USD/CAD), "
                 "which flatters CAD returns on US-listed halal ETFs for Canadian investors.")
    m = markets.get("macro", {}).get("CAD=X")
    if m:
        b.append(f"USD/CAD {fmt(m['last'], 4)} ({fmt(m.get('r1m'), 1, '%', True)} 1m).")
    return b


# ----------------------------------------------------------------- demo data
def demo_inputs(seed=7):
    rng = np.random.default_rng(seed)
    end = pd.Timestamp.today().normalize()
    m_idx = pd.date_range("2015-01-01", end - pd.offsets.MonthBegin(1), freq="MS")
    w_idx = pd.date_range("2015-01-02", end, freq="W-SAT")
    d_idx = pd.bdate_range(end - pd.DateOffset(years=3), end)

    def walk(idx, start, drift, vol, lo=None, hi=None):
        x = start + np.cumsum(rng.normal(drift, vol, len(idx)))
        if lo is not None or hi is not None:
            x = np.clip(x, lo, hi)
        return pd.Series(x, index=idx)

    def grow(idx, start, g, vol):
        return pd.Series(start * np.exp(np.cumsum(rng.normal(g, vol, len(idx)))), index=idx)

    fred = {
        "cpi": grow(m_idx, 234, 0.0026, 0.0012), "core_cpi": grow(m_idx, 240, 0.0026, 0.0008),
        "pce": grow(m_idx, 105, 0.0022, 0.001), "core_pce": grow(m_idx, 106, 0.0023, 0.0007),
        "services_cpi": grow(m_idx, 300, 0.003, 0.0008), "ppi": grow(m_idx, 108, 0.0022, 0.003),
        "sticky_cpi": walk(m_idx, 2.2, 0.01, 0.08, 1.5, 6.5), "be5": walk(d_idx, 2.4, 0, 0.02, 1.8, 3.0),
        "be5y5y": walk(d_idx, 2.25, 0, 0.015, 1.9, 2.8), "mich_infl": walk(m_idx, 3.0, 0, 0.15, 2.2, 5.5),
        "unrate": walk(m_idx, 4.0, 0.003, 0.08, 3.4, 5.0), "u6": walk(m_idx, 7.6, 0.005, 0.12, 6.5, 9.0),
        "payrolls": grow(m_idx, 140000, 0.0012, 0.0006), "claims": walk(w_idx, 225000, 0, 6000, 190000, 260000),
        "cont_claims": walk(w_idx, 1.85e6, 0, 20000, 1.6e6, 2.0e6), "jolts": walk(m_idx, 7200, -5, 180, 6500, 9000),
        "quits": walk(m_idx, 2.1, 0, 0.05, 1.8, 2.6), "ahe": grow(m_idx, 28, 0.0032, 0.001),
        "sahm": walk(m_idx, 0.2, 0, 0.04, 0, 0.6), "prime_epop": walk(m_idx, 80.5, 0, 0.15, 79, 81),
        "gdp": walk(pd.date_range("2015-01-01", end, freq="QS"), 2.2, 0, 0.9, -1.5, 4.5),
        "gdpnow": walk(d_idx[::5], 2.1, 0, 0.15, 0.5, 4), "retail": grow(m_idx, 700000, 0.0035, 0.006),
        "real_retail": grow(m_idx, 220000, 0.001, 0.006), "indpro": grow(m_idx, 102, 0.0004, 0.004),
        "cfnai": pd.Series(rng.normal(-0.05, 0.25, len(m_idx)), index=m_idx), "umcsent": walk(m_idx, 70, 0, 2.5, 50, 80),
        "houst": walk(m_idx, 1350, 0, 60, 1100, 1600), "permits": walk(m_idx, 1400, 0, 50, 1150, 1650),
        "core_capex": grow(m_idx, 72000, 0.002, 0.008),
        "ff_upper": pd.Series(3.75, index=d_idx), "effr": pd.Series(3.63, index=d_idx),
        "t3m": walk(d_idx, 3.65, 0, 0.01, 3.4, 3.9), "t2": walk(d_idx, 3.45, 0, 0.03, 3.0, 4.0),
        "t10": walk(d_idx, 4.15, 0, 0.035, 3.8, 4.6), "t30": walk(d_idx, 4.75, 0, 0.03, 4.4, 5.1),
        "real10": walk(d_idx, 1.85, 0, 0.03, 1.5, 2.3), "term_prem": walk(d_idx, 0.7, 0, 0.02, 0.3, 1.0),
        "mortgage": walk(w_idx, 6.2, 0, 0.05, 5.8, 7.2),
        "fed_bs": walk(w_idx, 6.6e6, -500, 9000, 6.4e6, 9e6), "tga": walk(w_idx, 850000, 0, 30000, 600000, 950000),
        "rrp": walk(d_idx, 20, 0, 3, 0, 400), "reserves": walk(w_idx, 2.9e6, 0, 30000, 2.6e6, 3.4e6),
        "m2": grow(m_idx, 15000, 0.0033, 0.002), "nfci": walk(w_idx, -0.5, 0, 0.02, -0.65, -0.2),
        "usd_broad": walk(d_idx, 121, 0, 0.35, 115, 130), "sofr": walk(d_idx, 3.66, 0, 0.01, 3.55, 3.8),
        "iorb": pd.Series(3.65, index=d_idx), "hy_oas": walk(d_idx, 3.0, 0, 0.04, 2.6, 4.2),
        "ig_oas": walk(d_idx, 0.82, 0, 0.01, 0.7, 1.1), "stlfsi": walk(w_idx, -0.6, 0, 0.08, -1.2, 0.5),
        "sloos": walk(pd.date_range("2015-01-01", end, freq="QS"), 5, 0, 5, -10, 30),
        "sp500_fred": grow(d_idx, 5800, 0.0005, 0.009), "vix_fred": walk(d_idx, 16, 0, 0.8, 11, 30),
        "wti": walk(d_idx, 65, 0, 1, 55, 80),
        "trade_bal": walk(m_idx, -60000, -150, 6000, -140000, -40000), "exports": grow(m_idx, 190000, 0.002, 0.01),
        "imports": grow(m_idx, 250000, 0.0025, 0.012),
        "budget": pd.Series(np.where(m_idx.month == 4, 200000, -160000) + rng.normal(0, 40000, len(m_idx)), index=m_idx),
        "gdp_nom": grow(pd.date_range("2015-01-01", end, freq="QS"), 18000, 0.012, 0.004),
        "interest_out": grow(pd.date_range("2015-01-01", end, freq="QS"), 450, 0.02, 0.01),
        "debt_gdp": walk(pd.date_range("2015-01-01", end, freq="QS"), 100, 0.5, 0.8, 95, 125),
    }
    # derived regime: make the demo deterministic-looking around current conditions
    fred["c2s10s"] = (fred["t10"] - fred["t2"]).rename("T10Y2Y")
    fred["c3m10"] = (fred["t10"] - fred["t3m"]).rename("T10Y3M")
    fred["dff"] = fred["effr"]
    fred.pop("dff")
    # prices
    tickers = list(dict.fromkeys(list(C.INDICES) + list(C.MACRO_TICKERS) + list(C.SECTORS) + list(C.FACTORS)
                                 + list(C.HALAL_ETFS) + C.BENCHMARKS))
    base = {"^GSPC": 6800, "^NDX": 25000, "^DJI": 47000, "^RUT": 2500, "^GSPTSE": 30500, "^VIX": 16, "^VIX9D": 15,
            "^VIX3M": 18.5, "^SKEW": 145, "^MOVE": 75, "DX-Y.NYB": 99, "CAD=X": 1.38, "GC=F": 4200, "CL=F": 60,
            "HG=F": 5.2, "^TNX": 4.15, "WSHR.NE": 40}
    mkt = rng.normal(0.0006, 0.009, len(d_idx))
    px = {}
    for t in tickers:
        if t in ("^VIX", "^VIX9D", "^VIX3M", "^SKEW", "^MOVE", "^TNX"):
            px[t] = walk(d_idx, base[t], 0, base[t] * 0.03, base[t] * 0.6, base[t] * 1.8).values
            continue
        beta = rng.uniform(0.6, 1.3)
        idio = rng.normal(rng.normal(0, 0.0003), 0.007, len(d_idx))
        px[t] = base.get(t, rng.uniform(30, 400)) * np.exp(np.cumsum(beta * mkt + idio))
    px = pd.DataFrame(px, index=d_idx)
    px["^VIX3M"] = px["^VIX"] * 1.12
    px["^VIX9D"] = px["^VIX"] * 0.95
    # breadth universe
    secs = ["Information Technology", "Health Care", "Financials", "Industrials", "Consumer Discretionary",
            "Communication Services", "Consumer Staples", "Energy", "Utilities", "Real Estate", "Materials"]
    cols, smap = {}, {}
    for i in range(480):
        t = f"S{i:03d}"
        smap[t] = secs[i % len(secs)]
        cols[t] = 50 * np.exp(np.cumsum(rng.uniform(0.6, 1.4) * mkt + rng.normal(0, 0.014, len(d_idx))))
    breadth = pd.DataFrame(cols, index=d_idx)
    cot = {}
    wk = pd.date_range(end - pd.DateOffset(years=3), end, freq="W-TUE")
    for k in C.COT_CONTRACTS:
        cot[k] = pd.DataFrame({
            "lev_net": walk(wk, -150000, 0, 15000).values, "am_net": walk(wk, 900000, 0, 12000).values,
            "dealer_net": walk(wk, -200000, 0, 8000).values, "oi": walk(wk, 2.1e6, 0, 20000).values,
        }, index=wk)
    fng = {"score": 48.0, "rating": "neutral", "prev_close": 51.0, "week_ago": 55.0, "month_ago": 40.0,
           "year_ago": 62.0, "hist": walk(d_idx[-260:], 50, 0, 3, 5, 95)}
    boc = {"boc_rate": pd.Series(2.25, index=d_idx), "goc2": walk(d_idx, 2.5, 0, 0.03, 2.1, 3.0),
           "goc10": walk(d_idx, 3.2, 0, 0.03, 2.9, 3.6), "usdcad": pd.Series(px["CAD=X"].values, index=d_idx),
           "cpi_trim": walk(m_idx, 2.8, 0, 0.08, 2.0, 3.6), "cpi_median": walk(m_idx, 2.9, 0, 0.08, 2.0, 3.6)}
    statcan = {"ca_cpi": grow(m_idx, 126, 0.0022, 0.002), "ca_unrate": walk(m_idx, 6.5, 0, 0.1, 5.5, 7.4)}
    return fred, px, breadth, smap, cot, fng, boc, statcan, {"forward_pe": 22.0, "trailing_pe": 27.5}


def demo_fed():
    from datetime import timedelta
    import fedwatch as FW
    now = datetime.now(timezone.utc)
    rows = [("Warsh", "Chair", "Board", "Economic outlook", 0.31), ("Jefferson", "Vice Chair", "Board", "Monetary policy and the labor market", -0.05),
            ("Williams", "President", "New York", "The path of policy", 0.18), ("Waller", "Governor", "Board", "Rate path", -0.42),
            ("Kashkari", "President", "Minneapolis", "Fireside chat", 0.4), ("Logan", "President", "Dallas", "Balance sheet", 0.22),
            ("Cook", "Governor", "Board", "Financial stability", -0.2)]
    sp = [{"speaker": a, "role": b, "bank": c, "voter": True, "title": t, "url": "https://www.federalreserve.gov/", "kind": "Speech",
           "dt": now - timedelta(days=3 * i + 1), "score": sc, "hawk": 6, "dove": 4, "tone": FW.tone_label(sc),
           "hawk_top": [("inflation remains elevated", 3)], "dove_top": [("downside risks", 2)], "scored": True}
          for i, (a, b, c, t, sc) in enumerate(rows)]
    fomc = {"date": (now - timedelta(days=12)).strftime("%Y-%m-%d"), "title": "Federal Reserve issues FOMC statement", "url": "https://www.federalreserve.gov/",
            "score": 0.2, "tone": "Leans hawkish", "hawk_top": [("inflation remains elevated", 2)], "dove_top": [], "decision": "decided to maintain the target range for the federal funds rate at 4 to 4-1/4 percent"}
    return sp, fomc, sorted(FW.voters(now.year))


# ----------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--skip-breadth", action="store_true")
    args = ap.parse_args()
    errors: list[str] = []
    now_iso = utc_now_iso()

    if args.demo:
        fred, px, bclose, smap, cot, fng, boc, statcan, val = demo_inputs()
        fedraw = demo_fed()
    else:
        import fetch as F

        def safe(label, fn, default):
            F.log(f"{label} …")
            try:
                out = fn()
            except Exception as e:  # noqa: BLE001 — one bad source never blocks the page
                errors.append(f"{label}: {type(e).__name__}: {str(e)[:150]}")
                out = default
            F.log(f"{label} done")
            return out

        fred = safe("FRED", lambda: F.fetch_fred(errors), {})
        px = safe("Prices", lambda: F.fetch_prices(errors), pd.DataFrame())
        bclose, smap = (None, {}) if args.skip_breadth else safe("Breadth", lambda: F.fetch_breadth_universe(errors), (None, {}))
        cot = safe("CFTC", lambda: F.fetch_cot(errors), {})
        fng = safe("Fear & Greed", lambda: F.fetch_fear_greed(errors), None)
        boc = safe("Bank of Canada", lambda: F.fetch_boc(errors), {})
        statcan = safe("StatCan", lambda: F.fetch_statcan(errors), {})
        val = safe("Valuation", lambda: F.fetch_valuation(errors), {})
        import fedwatch as FW
        fedraw = safe("Fed speeches", lambda: FW.collect(F._get, errors), None)

    blocks, D = build_macro(fred, boc, statcan)
    markets = build_markets(px)
    breadth = build_breadth(bclose, smap) if bclose is not None else None
    positioning = build_positioning(px, cot, fng)
    import fedwatch as FW
    fed = FW.build(*fedraw) if fedraw else None
    analysis = build_analysis(D, markets, breadth, positioning, val, fed)
    analysis["sections"]["canada"] = canada_read(D, markets)

    os.makedirs(OUT_DIR, exist_ok=True)
    log_path = os.path.join(OUT_DIR, "release_log.json")
    release_log, first_run = {}, True
    if os.path.exists(log_path) and not args.demo:
        with open(log_path) as f:
            release_log, first_run = json.load(f), False
    releases, release_log = build_releases(blocks, release_log, now_iso, first_run)

    et = datetime.now(timezone.utc).astimezone(ZoneInfo("America/Toronto"))
    out = {
        "meta": {
            "generated_utc": now_iso, "generated_et": et.strftime("%a %b %d, %Y %I:%M %p ET"),
            "demo": bool(args.demo), "errors": errors, "version": 1,
            "sources": ["FRED (St. Louis Fed) — BLS, BEA, Census, Federal Reserve, US Treasury, ICE BofA, Atlanta & Chicago Fed",
                        "Federal Reserve Board speech & FOMC feeds, BIS central bankers' speeches, Reserve Bank speech feeds",
                        "Yahoo Finance (prices)", "CFTC Traders in Financial Futures", "CNN Fear & Greed",
                        "Bank of Canada Valet", "Statistics Canada"],
        },
        "series": blocks, "fed": fed, "markets": markets, "breadth": breadth, "positioning": positioning,
        "valuation": {k: r(v) for k, v in (val or {}).items()}, "releases": releases, "analysis": analysis,
    }
    fname = "dashboard.demo.json" if args.demo else "dashboard.json"
    with open(os.path.join(OUT_DIR, fname), "w") as f:
        json.dump(out, f, separators=(",", ":"), allow_nan=False, default=lambda o: None)
    if not args.demo:
        with open(log_path, "w") as f:
            json.dump(release_log, f, indent=1)
    print(f"wrote {fname}: {len(blocks)} series, {len(releases)} releases, {len(errors)} errors")
    for e in errors:
        print("  !", e)


if __name__ == "__main__":
    main()
