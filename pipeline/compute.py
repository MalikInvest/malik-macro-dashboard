"""Turns raw fetched data into the dashboard's JSON blocks."""
from __future__ import annotations

import math
from datetime import datetime, timezone

import numpy as np
import pandas as pd

import config as C

# Index-type series whose meaningful reading is the y/y % change.
YOY_KEYS = ["cpi", "core_cpi", "pce", "core_pce", "services_cpi", "ppi", "ahe", "retail",
            "real_retail", "indpro", "m2", "core_capex", "payrolls", "exports", "imports"]
ANN3_KEYS = ["cpi", "core_cpi", "pce", "core_pce", "services_cpi"]


def r(x, n=2):
    if x is None:
        return None
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if (math.isnan(x) or math.isinf(x)) else round(x, n)


def freq_of(s: pd.Series) -> str:
    if len(s) < 3:
        return "unknown"
    d = pd.Series(s.index).diff().dt.days.median()
    if d <= 4:
        return "daily"
    if d <= 8:
        return "weekly"
    if d <= 40:
        return "monthly"
    return "quarterly"


def period_label(ts: pd.Timestamp, freq: str) -> str:
    if freq == "monthly":
        return ts.strftime("%b %Y")
    if freq == "quarterly":
        return f"Q{(ts.month - 1) // 3 + 1} {ts.year}"
    if freq == "weekly":
        return "w/e " + ts.strftime("%b %d")
    return ts.strftime("%b %d, %Y")


def hist(s: pd.Series, freq: str, years=10, nd=3):
    if s is None or s.empty:
        return []
    s = s.dropna()
    cutoff = s.index.max() - pd.DateOffset(years=years)
    s = s[s.index >= cutoff]
    if freq == "daily":
        s = s.resample("W-FRI").last().dropna()
    return [[d.strftime("%Y-%m-%d"), r(v, nd)] for d, v in s.items()]


def periods_per_year(freq):
    return {"daily": 252, "weekly": 52, "monthly": 12, "quarterly": 4}.get(freq, 12)


def yoy(s: pd.Series, freq: str) -> pd.Series:
    return (s / s.shift(periods_per_year(freq)) - 1) * 100


def ann3(s: pd.Series) -> pd.Series:
    return ((s / s.shift(3)) ** 4 - 1) * 100


def series_block(key, s, label, unit, group, src, freq=None, years=None):
    freq = freq or freq_of(s)
    years = years or (6 if freq in ("daily", "weekly") else 11)
    s = s.dropna()
    last, prev = s.iloc[-1], (s.iloc[-2] if len(s) > 1 else np.nan)
    return {
        "key": key, "label": label, "unit": unit, "group": group, "src": src, "freq": freq,
        "last_date": s.index[-1].strftime("%Y-%m-%d"), "period": period_label(s.index[-1], freq),
        "last": r(last, 3), "prev": r(prev, 3), "chg": r(last - prev, 3),
        "hist": hist(s, freq, years),
    }


# ---------------------------------------------------------------- Macro
def build_macro(fred: dict, boc: dict, statcan: dict):
    """Returns (blocks, derived) — blocks are display-ready series; derived holds
    pandas series used by the analysis engine."""
    blocks, D = {}, {}
    for key, s in fred.items():
        fid, label, unit, _t, group = C.FRED_SERIES[key]
        blocks[key] = series_block(key, s, label, unit, group, f"FRED:{fid}")
        D[key] = s

    for key in YOY_KEYS:
        if key in fred:
            f = freq_of(fred[key])
            y = yoy(fred[key], f).dropna()
            if len(y):
                lab = C.FRED_SERIES[key][1] + " y/y"
                blocks[key + "_yoy"] = series_block(key + "_yoy", y, lab, "%", C.FRED_SERIES[key][4],
                                                    f"FRED:{C.FRED_SERIES[key][0]} (calc)", f)
                D[key + "_yoy"] = y
    for key in ANN3_KEYS:
        if key in fred:
            a = ann3(fred[key]).dropna()
            if len(a):
                blocks[key + "_3m"] = series_block(key + "_3m", a, C.FRED_SERIES[key][1] + " 3m annualised",
                                                   "%", "inflation", f"FRED:{C.FRED_SERIES[key][0]} (calc)", "monthly")
                D[key + "_3m"] = a
    # Month-on-month changes
    for key, lab in [("cpi", "CPI m/m"), ("core_cpi", "Core CPI m/m"), ("core_pce", "Core PCE m/m"),
                     ("retail", "Retail sales m/m"), ("core_capex", "Core capex orders m/m")]:
        if key in fred:
            m = (fred[key].pct_change() * 100).dropna()
            blocks[key + "_mom"] = series_block(key + "_mom", m, lab, "%", C.FRED_SERIES[key][4],
                                                f"FRED:{C.FRED_SERIES[key][0]} (calc)", "monthly")
            D[key + "_mom"] = m
    # Payrolls: monthly change and 3m average
    if "payrolls" in fred:
        chg = fred["payrolls"].diff().dropna()
        blocks["nfp_chg"] = series_block("nfp_chg", chg, "Payrolls change", "k", "labour", "FRED:PAYEMS (calc)", "monthly")
        avg3 = chg.rolling(3).mean().dropna()
        blocks["nfp_3m"] = series_block("nfp_3m", avg3, "Payrolls 3m average", "k", "labour", "FRED:PAYEMS (calc)", "monthly")
        D["nfp_chg"], D["nfp_3m"] = chg, avg3
    # Claims 4-week average
    if "claims" in fred:
        c4 = fred["claims"].rolling(4).mean().dropna()
        blocks["claims_4w"] = series_block("claims_4w", c4, "Initial claims 4wk avg", "count", "labour", "FRED:ICSA (calc)", "weekly", 5)
        D["claims_4w"] = c4
    # Unemployment change vs 12m low (labour-market momentum)
    if "unrate" in fred:
        u = fred["unrate"]
        D["unrate_vs_low"] = u - u.rolling(12).min()
    # Net liquidity = Fed balance sheet − TGA − ON RRP (all in $bn, weekly Wednesday)
    if all(k in fred for k in ("fed_bs", "tga", "rrp")):
        w = lambda s: s.resample("W-WED").last().ffill()  # noqa: E731
        nl = (w(fred["fed_bs"]) / 1000 - w(fred["tga"]) / 1000 - w(fred["rrp"])).dropna()
        blocks["net_liq"] = series_block("net_liq", nl, "Net liquidity (Fed BS − TGA − RRP)", "$bn",
                                         "liquidity", "FRED:WALCL,WTREGEN,RRPONTSYD (calc)", "weekly", 6)
        D["net_liq"] = nl
    # Real policy rate (EFFR − core PCE y/y)
    if "effr" in fred and "core_pce_yoy" in D:
        m = fred["effr"].resample("MS").mean()
        rp = (m - D["core_pce_yoy"]).dropna()
        blocks["real_policy"] = series_block("real_policy", rp, "Real fed funds (EFFR − core PCE)", "%",
                                             "rates", "FRED:DFF,PCEPILFE (calc)", "monthly")
        D["real_policy"] = rp
    # SOFR − IORB (funding pressure)
    if "sofr" in fred and "iorb" in fred:
        sp = ((fred["sofr"] - fred["iorb"].reindex(fred["sofr"].index).ffill()) * 100).dropna()
        blocks["sofr_iorb"] = series_block("sofr_iorb", sp, "SOFR − IORB", "bp", "liquidity", "FRED:SOFR,IORB (calc)", "daily", 3)
        D["sofr_iorb"] = sp

    # ---- Fiscal & trade (FRED values in $m unless noted; derived blocks in $bn / % of GDP)
    gdp = fred.get("gdp_nom")
    def pct_gdp(x):  # x in $bn, aligned to the latest known quarterly nominal GDP
        g = gdp.reindex(x.index.union(gdp.index)).sort_index().ffill().reindex(x.index)
        return (x / g * 100).dropna()
    if "budget" in fred:
        bud = fred["budget"] / 1000
        b12 = bud.rolling(12).sum().dropna()
        blocks["budget_12m"] = series_block("budget_12m", b12, "Federal budget balance, rolling 12m", "$bn", "fiscal",
                                            "FRED:MTSDS133FMS (calc)", "monthly")
        D["budget_12m"] = b12
        fy = bud.index.year + (bud.index.month >= 10)
        fytd = bud.groupby(fy).cumsum()
        blocks["budget_fytd"] = series_block("budget_fytd", fytd, "Fiscal year-to-date balance", "$bn", "fiscal",
                                             "FRED:MTSDS133FMS (calc)", "monthly")
        blocks["budget_fytd"]["yr_ago"] = r(fytd.iloc[-13], 1) if len(fytd) > 13 else None
        blocks["budget_fytd"]["fy"] = int(fy[-1])
        blocks["budget_fytd"]["months"] = int(((bud.index[-1].month - 10) % 12) + 1)
        D["budget_fytd"] = fytd
        blocks["budget"]["yr_ago"] = r(bud.iloc[-13] * 1000, 0) if len(bud) > 13 else None
        if gdp is not None:
            bg = pct_gdp(b12)
            blocks["budget_gdp"] = series_block("budget_gdp", bg, "Budget balance, % of GDP (12m)", "%", "fiscal",
                                                "FRED:MTSDS133FMS,GDP (calc)", "monthly")
            D["budget_gdp"] = bg
    if "trade_bal" in fred:
        tb12 = (fred["trade_bal"] / 1000).rolling(12).sum().dropna()
        blocks["trade_12m"] = series_block("trade_12m", tb12, "Trade balance, rolling 12m", "$bn", "fiscal",
                                           "FRED:BOPGSTB (calc)", "monthly")
        D["trade_12m"] = tb12
        if gdp is not None:
            tg = pct_gdp(tb12)
            blocks["trade_gdp"] = series_block("trade_gdp", tg, "Trade balance, % of GDP (12m)", "%", "fiscal",
                                               "FRED:BOPGSTB,GDP (calc)", "monthly")
            D["trade_gdp"] = tg
    if "interest_out" in fred and gdp is not None:
        ig = (fred["interest_out"] / gdp.reindex(fred["interest_out"].index) * 100).dropna()
        blocks["interest_gdp"] = series_block("interest_gdp", ig, "Federal interest outlays, % of GDP", "%", "fiscal",
                                              "FRED:A091RC1Q027SBEA,GDP (calc)", "quarterly")
        D["interest_gdp"] = ig

    # ---- Canada
    for key, s in boc.items():
        sid, label, unit = C.BOC_SERIES[key]
        blocks[key] = series_block(key, s, label, unit, "canada", f"BoC Valet:{sid}")
        D[key] = s
    for key, s in statcan.items():
        vec, label, unit = C.STATCAN_VECTORS[key]
        blocks[key] = series_block(key, s, label, unit, "canada", f"StatCan:v{vec}")
        D[key] = s
    if "ca_cpi" in statcan:
        y = yoy(statcan["ca_cpi"], "monthly").dropna()
        blocks["ca_cpi_yoy"] = series_block("ca_cpi_yoy", y, "Canada CPI y/y", "%", "canada", "StatCan:v41690973 (calc)", "monthly")
        D["ca_cpi_yoy"] = y
    return blocks, D


# --------------------------------------------------------------- Markets
def _ret(s, n):
    s = s.dropna()
    if len(s) <= n:
        return None
    return r((s.iloc[-1] / s.iloc[-1 - n] - 1) * 100)


def perf_row(px: pd.DataFrame, t: str, spy: pd.Series | None):
    if t not in px.columns:
        return None
    s = px[t].dropna()
    if len(s) < 30:
        return None
    last = s.iloc[-1]
    prior_year = s[s.index.year < s.index[-1].year]
    ytd = r((last / prior_year.iloc[-1] - 1) * 100) if len(prior_year) else None
    ma50 = s.rolling(50).mean().iloc[-1] if len(s) >= 50 else np.nan
    ma200 = s.rolling(200).mean().iloc[-1] if len(s) >= 200 else np.nan
    hi52 = s.iloc[-252:].max()
    trend = "Mixed"
    if not np.isnan(ma200):
        if last > ma50 > ma200:
            trend = "Uptrend"
        elif last < ma50 < ma200:
            trend = "Downtrend"
    rs3 = None
    if spy is not None and len(spy.dropna()) > 63:
        r3 = _ret(s, 63)
        rs3 = r(r3 - _ret(spy, 63)) if r3 is not None else None
    spark = s.iloc[-126:]
    spark = spark.iloc[:: max(1, len(spark) // 60)]
    return {
        "ticker": t, "last": r(last), "date": s.index[-1].strftime("%Y-%m-%d"),
        "r1d": _ret(s, 1), "r1w": _ret(s, 5), "r1m": _ret(s, 21), "r3m": _ret(s, 63),
        "r6m": _ret(s, 126), "ytd": ytd, "r12m": _ret(s, 252),
        "vs50": r((last / ma50 - 1) * 100) if not np.isnan(ma50) else None,
        "vs200": r((last / ma200 - 1) * 100) if not np.isnan(ma200) else None,
        "from_high": r((last / hi52 - 1) * 100), "trend": trend, "rs3m": rs3,
        "spark": [r(v) for v in spark.values],
    }


def ratio_hist(px, a, b, years=3):
    if a not in px.columns or b not in px.columns:
        return []
    s = (px[a] / px[b]).dropna()
    s = s[s.index >= s.index.max() - pd.DateOffset(years=years)]
    s = s / s.iloc[0] * 100
    return hist(s, "daily", years)


def build_markets(px: pd.DataFrame):
    spy = px["SPY"] if "SPY" in px.columns else (px["^GSPC"] if "^GSPC" in px.columns else None)
    out = {"indices": [], "sectors": [], "factors": [], "halal": [], "macro": {}, "ratios": {}}
    for t, name in C.INDICES.items():
        row = perf_row(px, t, spy)
        if row:
            out["indices"].append({**row, "name": name})
    for t, name in C.SECTORS.items():
        row = perf_row(px, t, spy)
        if row:
            out["sectors"].append({**row, "name": name, "halal_note": C.SECTOR_HALAL_NOTE[t]})
    for t, name in C.FACTORS.items():
        row = perf_row(px, t, spy)
        if row:
            out["factors"].append({**row, "name": name})
    for t, (name, bench, er, board, cls) in C.HALAL_ETFS.items():
        row = perf_row(px, t, spy)
        if not row:
            continue
        b = perf_row(px, bench, spy)
        row.update({"name": name, "bench": bench, "er": er, "board": board, "cls": cls,
                    "ticker": t.replace(".NE", ""),
                    "vs_bench_3m": r(row["r3m"] - b["r3m"]) if b and row["r3m"] is not None and b["r3m"] is not None else None,
                    "vs_bench_ytd": r(row["ytd"] - b["ytd"]) if b and row["ytd"] is not None and b["ytd"] is not None else None,
                    "vs_bench_12m": r(row["r12m"] - b["r12m"]) if b and row["r12m"] is not None and b["r12m"] is not None else None})
        out["halal"].append(row)
    for t, name in C.MACRO_TICKERS.items():
        row = perf_row(px, t, spy)
        if row:
            s = px[t].dropna()
            row["hist"] = hist(s[s.index >= s.index.max() - pd.DateOffset(years=2)], "daily", 2)
            out["macro"][t] = {**row, "name": name}
    out["ratios"] = {
        "spus_spy": ratio_hist(px, "SPUS", "SPY"), "rsp_spy": ratio_hist(px, "RSP", "SPY"),
        "xlk_xlf": ratio_hist(px, "XLK", "XLF"), "iwm_spy": ratio_hist(px, "IWM", "SPY"),
        "xly_xlp": ratio_hist(px, "XLY", "XLP"),
    }
    if "^GSPC" in px.columns:
        s = px["^GSPC"].dropna()
        s = s[s.index >= s.index.max() - pd.DateOffset(years=3)]
        out["spx_hist"] = hist(s, "daily", 3)
        out["spx_ma200"] = hist(px["^GSPC"].dropna().rolling(200).mean().dropna().loc[s.index.min():], "daily", 3)
    return out


# --------------------------------------------------------------- Breadth
def build_breadth(closes: pd.DataFrame, sector_map: dict):
    if closes is None or closes.empty or closes.shape[1] < 100:
        return None
    closes = closes.dropna(axis=1, thresh=int(len(closes) * 0.6)).ffill()
    ma50, ma200 = closes.rolling(50).mean(), closes.rolling(200).mean()
    valid200 = ma200.notna().sum(axis=1)
    above50 = (closes > ma50).sum(axis=1) / ma50.notna().sum(axis=1) * 100
    above200 = ((closes > ma200).sum(axis=1) / valid200.replace(0, np.nan) * 100)
    hi = closes.rolling(252, min_periods=200).max()
    lo = closes.rolling(252, min_periods=200).min()
    nh = (closes >= hi).sum(axis=1)
    nl = (closes <= lo).sum(axis=1)
    rets = closes.pct_change()
    adv, dec = (rets > 0).sum(axis=1), (rets < 0).sum(axis=1)
    net = (adv - dec).iloc[1:]
    ad_line = net.cumsum()
    mcc = net.ewm(span=19, adjust=False).mean() - net.ewm(span=39, adjust=False).mean()
    keep = valid200 > closes.shape[1] * 0.5
    a200 = above200[keep].dropna()
    by_sector = []
    last = closes.iloc[-1]
    for sec in sorted(set(sector_map.values())):
        cols = [c for c in closes.columns if sector_map.get(c) == sec]
        if not cols:
            continue
        m200, m50 = ma200[cols].iloc[-1], ma50[cols].iloc[-1]
        by_sector.append({
            "sector": sec, "n": len(cols),
            "above200": r((last[cols] > m200).sum() / max(1, m200.notna().sum()) * 100, 1),
            "above50": r((last[cols] > m50).sum() / max(1, m50.notna().sum()) * 100, 1),
        })
    to_h = lambda s: [[d.strftime("%Y-%m-%d"), r(v, 1)] for d, v in s.dropna().items()]  # noqa: E731
    recent = lambda s: s[s.index >= s.index.max() - pd.DateOffset(months=12)]  # noqa: E731
    return {
        "n": int(closes.shape[1]), "date": closes.index[-1].strftime("%Y-%m-%d"),
        "above50": r(above50.iloc[-1], 1), "above200": r(a200.iloc[-1], 1) if len(a200) else None,
        "above50_1m_ago": r(above50.iloc[-22], 1) if len(above50) > 22 else None,
        "above200_1m_ago": r(a200.iloc[-22], 1) if len(a200) > 22 else None,
        "new_highs": int(nh.iloc[-1]), "new_lows": int(nl.iloc[-1]),
        "nh_nl_10d": int((nh - nl).iloc[-10:].sum()),
        "adv": int(adv.iloc[-1]), "dec": int(dec.iloc[-1]),
        "mcclellan": r(mcc.iloc[-1], 1),
        "hist_above50": to_h(recent(above50)), "hist_above200": to_h(recent(a200)),
        "hist_ad": to_h(recent(ad_line)), "hist_mcc": to_h(recent(mcc)),
        "hist_nhnl": to_h(recent((nh - nl).rolling(10).sum())),
        "by_sector": sorted(by_sector, key=lambda x: -(x["above200"] or 0)),
        "note": "Current S&P 500 members (survivorship-biased history).",
    }


# ------------------------------------------------------------ Positioning
def zscore_last(s: pd.Series, window=156):
    s = s.dropna().iloc[-window:]
    if len(s) < 20 or s.std() == 0:
        return None
    return r((s.iloc[-1] - s.mean()) / s.std())


def pct_rank_last(s: pd.Series, window=156):
    s = s.dropna().iloc[-window:]
    if len(s) < 20:
        return None
    return r((s < s.iloc[-1]).mean() * 100, 0)


def build_positioning(px, cot, fng):
    out = {"vol": {}, "cot": {}, "fear_greed": None}
    def last(t):
        return px[t].dropna().iloc[-1] if t in px.columns and len(px[t].dropna()) else None
    vix, vix3m, vix9d = last("^VIX"), last("^VIX3M"), last("^VIX9D")
    out["vol"] = {
        "vix": r(vix), "vix3m": r(vix3m), "vix9d": r(vix9d), "skew": r(last("^SKEW")),
        "move": r(last("^MOVE")),
        "term_ratio": r(vix / vix3m, 3) if vix and vix3m else None,
        "vix_pct_1y": pct_rank_last(px["^VIX"], 252) if "^VIX" in px.columns else None,
    }
    if "^VIX" in px.columns and "^VIX3M" in px.columns:
        tr = (px["^VIX"] / px["^VIX3M"]).dropna()
        out["vol"]["hist_term"] = hist(tr[tr.index >= tr.index.max() - pd.DateOffset(years=2)], "daily", 2)
    for key, df in (cot or {}).items():
        if df is None or df.empty:
            continue
        code, name = C.COT_CONTRACTS[key]
        out["cot"][key] = {
            "name": name, "date": df.index[-1].strftime("%Y-%m-%d"),
            "lev_net": int(df["lev_net"].iloc[-1]), "lev_chg": int(df["lev_net"].diff().iloc[-1]),
            "lev_z": zscore_last(df["lev_net"]), "lev_pct": pct_rank_last(df["lev_net"]),
            "am_net": int(df["am_net"].iloc[-1]), "am_chg": int(df["am_net"].diff().iloc[-1]),
            "am_z": zscore_last(df["am_net"]), "am_pct": pct_rank_last(df["am_net"]),
            "dealer_net": int(df["dealer_net"].iloc[-1]), "oi": int(df["oi"].iloc[-1]),
            "hist_lev": [[d.strftime("%Y-%m-%d"), int(v)] for d, v in df["lev_net"].iloc[-156:].items()],
            "hist_am": [[d.strftime("%Y-%m-%d"), int(v)] for d, v in df["am_net"].iloc[-156:].items()],
        }
    if fng:
        h = fng.pop("hist", None)
        out["fear_greed"] = {**{k: r(v, 1) if isinstance(v, (int, float)) else v for k, v in fng.items()},
                             "hist": hist(h, "daily", 1, 1) if h is not None and len(h) else []}
    return out


# -------------------------------------------------------- Release tracker
# (key in blocks, display name, decimals, unit, "lower_is_better_for_equities" | None, category)
RELEASES = [
    ("cpi_yoy", "CPI y/y", 1, "%", True, "Inflation"),
    ("core_cpi_yoy", "Core CPI y/y", 1, "%", True, "Inflation"),
    ("core_cpi_mom", "Core CPI m/m", 2, "%", True, "Inflation"),
    ("core_cpi_3m", "Core CPI 3m annualised", 1, "%", True, "Inflation"),
    ("pce_yoy", "PCE y/y", 1, "%", True, "Inflation"),
    ("core_pce_yoy", "Core PCE y/y", 1, "%", True, "Inflation"),
    ("ppi_yoy", "PPI final demand y/y", 1, "%", True, "Inflation"),
    ("mich_infl", "UMich 1y inflation expectations", 1, "%", True, "Inflation"),
    ("nfp_chg", "Nonfarm payrolls", 0, "k", False, "Labour"),
    ("unrate", "Unemployment rate", 1, "%", True, "Labour"),
    ("ahe_yoy", "Avg hourly earnings y/y", 1, "%", None, "Labour"),
    ("claims", "Initial jobless claims", 0, "k", True, "Labour"),
    ("jolts", "JOLTS job openings", 2, "m", False, "Labour"),
    ("gdp", "Real GDP q/q SAAR", 1, "%", False, "Growth"),
    ("gdpnow", "Atlanta Fed GDPNow", 1, "%", False, "Growth"),
    ("retail_mom", "Retail sales m/m", 1, "%", False, "Growth"),
    ("indpro_yoy", "Industrial production y/y", 1, "%", False, "Growth"),
    ("umcsent", "UMich consumer sentiment", 1, "", False, "Growth"),
    ("houst", "Housing starts", 0, "k", False, "Growth"),
    ("core_capex_mom", "Core capex orders m/m", 1, "%", False, "Growth"),
    ("trade_bal", "Trade balance (goods & services)", 1, "$bn", None, "Fiscal & trade"),
    ("budget", "Federal budget balance (month, vs yr ago)", 0, "$bn", None, "Fiscal & trade"),
    ("ca_cpi_yoy", "Canada CPI y/y", 1, "%", True, "Canada"),
    ("ca_unrate", "Canada unemployment rate", 1, "%", True, "Canada"),
    ("boc_rate", "Bank of Canada policy rate", 2, "%", None, "Canada"),
]


SCALE = {"claims": 0.001, "jolts": 0.001, "trade_bal": 0.001, "budget": 0.001}
YR_AGO = {"budget"}  # monthly budget is not seasonally adjusted: compare with the same month last year


def build_releases(blocks, release_log, now_iso, first_run):
    rows = []
    now = datetime.fromisoformat(now_iso)
    for key, name, nd, unit, lower_better, cat in RELEASES:
        b = blocks.get(key)
        if not b:
            continue
        # A release counts as new when its reference period changes (monthly/weekly/quarterly data)
        # or, for daily series such as the BoC rate or GDPNow, when the value itself changes.
        mark = f"{b['last']}" if b["freq"] == "daily" else b["last_date"]
        log = release_log.get(key)
        if not log or "mark" not in log:
            release_log[key] = {"mark": mark, "last_date": b["last_date"], "seen_at": now_iso}  # first sighting: not "new"
        elif log["mark"] != mark:
            release_log[key] = {"mark": mark, "last_date": b["last_date"], "seen_at": now_iso, "prev_mark": log["mark"]}
        ent = release_log[key]
        seen = datetime.fromisoformat(ent["seen_at"])
        is_new = bool(ent.get("prev_mark")) and (now - seen).total_seconds() < 72 * 3600
        sc = SCALE.get(key, 1)
        prev_raw = b["prev"]
        if key in YR_AGO and len(b["hist"]) > 12:
            prev_raw = b["hist"][-13][1]
        chg = (b["last"] - prev_raw) * sc if prev_raw is not None and b["last"] is not None else None
        signal = "—"
        if chg is not None and abs(chg) < 0.5 * 10 ** -(nd + 1):
            chg = 0.0
        if chg is not None and cat == "Fiscal & trade" and abs(chg) >= 0.5 * 10 ** -nd:
            # descriptive only: wider deficits support near-term demand but add Treasury supply
            signal = ("Narrower deficit" if chg > 0 else "Wider deficit") if b["last"] < 0 else ("Larger surplus" if chg > 0 else "Smaller surplus")
            tone = "flat"
        elif chg is not None and lower_better is not None and abs(chg) >= 0.5 * 10 ** -nd:
            better = (chg < 0) if lower_better else (chg > 0)
            if cat == "Inflation" or key == "ca_cpi_yoy":
                signal = "Cooler" if chg < 0 else "Hotter"
            elif key in ("unrate", "claims", "ca_unrate"):
                signal = "Softer labour" if chg > 0 else "Firmer labour"
            else:
                signal = "Stronger" if chg > 0 else "Weaker"
            tone = "pos" if better else "neg"
        else:
            tone = "flat"
        rows.append({
            "key": key, "name": name, "cat": cat, "period": b["period"], "last": r(b["last"] * sc, nd),
            "prev": r(prev_raw * sc, nd) if prev_raw is not None else None, "prev_label": "yr ago" if key in YR_AGO else "prior", "chg": r(chg, nd + 1), "unit": unit, "nd": nd, "signal": signal, "tone": tone,
            "is_new": is_new, "seen_at": release_log[key]["seen_at"], "src": b["src"],
            "spark": [p[1] for p in b["hist"][-104:]] if b["freq"] == "weekly" else [p[1] for p in b["hist"][-24:]],
        })
    return rows, release_log


def utc_now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
