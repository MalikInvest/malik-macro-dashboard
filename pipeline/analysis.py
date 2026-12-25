"""Rule-based equity-strategist engine.

Scores six pillars on a −2…+2 scale from the latest data, places the economy in a
growth/inflation quadrant, and writes the commentary that appears on the page.
Every sentence is generated from the numbers, so it rewrites itself after each
CPI, jobs, PCE or market update. Thresholds are deliberately transparent — tune
them in the SCORING tables below.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from compute import r


def interp(x, pts):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return None
    xs, ys = zip(*pts)
    if xs[0] > xs[-1]:
        xs, ys = xs[::-1], ys[::-1]
    return float(np.clip(np.interp(x, xs, ys), -2, 2))


class Ctx:
    def __init__(self, D, markets, breadth, positioning, valuation, fed=None):
        self.D, self.m, self.b, self.p, self.v = D, markets, breadth or {}, positioning or {}, valuation or {}
        self.fed = fed or {}
        self.sec = {s["ticker"]: s for s in markets.get("sectors", [])}
        self.idx = {s["ticker"]: s for s in markets.get("indices", [])}
        self.fac = {s["ticker"]: s for s in markets.get("factors", [])}
        self.mac = markets.get("macro", {})

    def last(self, k):
        s = self.D.get(k)
        return float(s.dropna().iloc[-1]) if s is not None and len(s.dropna()) else None

    def ago(self, k, n):
        s = self.D.get(k)
        if s is None:
            return None
        s = s.dropna()
        return float(s.iloc[-1 - n]) if len(s) > n else None

    def chg(self, k, n):
        a, b = self.last(k), self.ago(k, n)
        return None if a is None or b is None else a - b

    def days_chg(self, k, days):
        s = self.D.get(k)
        if s is None or not len(s.dropna()):
            return None
        s = s.dropna()
        past = s[s.index <= s.index[-1] - pd.Timedelta(days=days)]
        return None if past.empty else float(s.iloc[-1] - past.iloc[-1])

    def pct_days(self, k, days):
        s = self.D.get(k)
        if s is None or not len(s.dropna()):
            return None
        s = s.dropna()
        past = s[s.index <= s.index[-1] - pd.Timedelta(days=days)]
        return None if past.empty else float((s.iloc[-1] / past.iloc[-1] - 1) * 100)


def pillar(items):
    """items: list of (name, raw_value, score|None, display). Returns pillar dict."""
    used = [(n, v, s, d) for n, v, s, d in items if s is not None]
    score = float(np.mean([s for _, _, s, _ in used])) if used else None
    return {
        "score": r(score), "n": len(used),
        "inputs": [{"name": n, "value": d, "score": r(s)} for n, v, s, d in used],
    }


def fmt(x, nd=1, suf="", plus=False):
    if x is None:
        return "n/a"
    s = f"{x:+,.{nd}f}" if plus else f"{x:,.{nd}f}"
    return s + suf


def score_all(c: Ctx):
    P = {}
    # ---------------------------------------------------------- Growth
    claims_trend = None
    s = c.D.get("claims")
    if s is not None and len(s) > 30:
        claims_trend = (s.iloc[-4:].mean() / s.iloc[-26:].mean() - 1) * 100
    cfnai3 = c.D["cfnai"].iloc[-3:].mean() if "cfnai" in c.D and len(c.D["cfnai"]) >= 3 else None
    P["growth"] = pillar([
        ("Payrolls 3m avg", c.last("nfp_3m"), interp(c.last("nfp_3m"), [(-100, -2), (0, -1), (75, 0), (150, 1), (250, 2)]), fmt(c.last("nfp_3m"), 0, "k")),
        ("Unemployment vs 12m low", c.last("unrate_vs_low"), interp(c.last("unrate_vs_low"), [(0, 1.5), (0.2, 0.5), (0.35, -0.5), (0.5, -2)]), fmt(c.last("unrate_vs_low"), 2, "pp", True)),
        ("Claims 4wk vs 26wk", claims_trend, interp(claims_trend, [(-10, 1.5), (0, 0.5), (10, -1), (20, -2)]), fmt(claims_trend, 1, "%", True)),
        ("GDPNow", c.last("gdpnow"), interp(c.last("gdpnow"), [(-1, -2), (0.5, -1), (1.8, 0), (3, 1), (4, 2)]), fmt(c.last("gdpnow"), 1, "%")),
        ("CFNAI 3m avg", cfnai3, interp(cfnai3, [(-0.7, -2), (-0.35, -1), (0, 0), (0.2, 1), (0.4, 2)]), fmt(cfnai3, 2)),
        ("Real retail sales y/y", c.last("real_retail_yoy"), interp(c.last("real_retail_yoy"), [(-2, -2), (0, -1), (1.5, 0), (3, 1), (5, 2)]), fmt(c.last("real_retail_yoy"), 1, "%")),
        ("Industrial production y/y", c.last("indpro_yoy"), interp(c.last("indpro_yoy"), [(-3, -2), (0, -0.5), (2, 1), (4, 2)]), fmt(c.last("indpro_yoy"), 1, "%")),
    ])
    # ------------------------------------------------------- Inflation (+ = hotter)
    accel = None
    if c.last("core_cpi_3m") is not None and c.last("core_cpi_yoy") is not None:
        accel = c.last("core_cpi_3m") - c.last("core_cpi_yoy")
    P["inflation"] = pillar([
        ("Core PCE y/y", c.last("core_pce_yoy"), interp(c.last("core_pce_yoy"), [(1.5, -2), (2, -1), (2.5, 0), (3, 1), (4, 2)]), fmt(c.last("core_pce_yoy"), 2, "%")),
        ("Core CPI 3m annualised", c.last("core_cpi_3m"), interp(c.last("core_cpi_3m"), [(1.5, -2), (2.2, -1), (3, 0), (3.8, 1), (5, 2)]), fmt(c.last("core_cpi_3m"), 1, "%")),
        ("Core CPI momentum (3m − 12m)", accel, interp(accel, [(-1, -1.5), (0, 0), (1, 1.5)]), fmt(accel, 2, "pp", True)),
        ("Sticky CPI y/y", c.last("sticky_cpi"), interp(c.last("sticky_cpi"), [(2, -2), (2.7, -0.5), (3.2, 0.5), (4, 2)]), fmt(c.last("sticky_cpi"), 1, "%")),
        ("5y breakeven", c.last("be5"), interp(c.last("be5"), [(1.8, -1.5), (2.2, -0.5), (2.5, 0.5), (2.8, 1.5), (3.1, 2)]), fmt(c.last("be5"), 2, "%")),
        ("Wages y/y", c.last("ahe_yoy"), interp(c.last("ahe_yoy"), [(3, -1.5), (3.5, -0.5), (4, 0.5), (5, 2)]), fmt(c.last("ahe_yoy"), 1, "%")),
    ])
    # ------------------------------------------------------- Liquidity (+ = easier)
    nl13 = c.days_chg("net_liq", 91)
    usd3 = c.pct_days("usd_broad", 91)
    real3 = c.days_chg("real10", 91)
    real3 = real3 * 100 if real3 is not None else None
    P["liquidity"] = pillar([
        ("Net liquidity 13wk Δ", nl13, interp(nl13, [(-300, -2), (-100, -1), (0, 0), (100, 1), (300, 2)]), fmt(nl13, 0, "bn", True)),
        ("Chicago Fed NFCI", c.last("nfci"), interp(c.last("nfci"), [(-0.6, 2), (-0.4, 1), (-0.2, 0), (0, -1), (0.3, -2)]), fmt(c.last("nfci"), 2)),
        ("M2 y/y", c.last("m2_yoy"), interp(c.last("m2_yoy"), [(-2, -2), (0, -1), (4, 0), (6, 1), (9, 2)]), fmt(c.last("m2_yoy"), 1, "%")),
        ("Broad USD 3m", usd3, interp(usd3, [(-5, 2), (-2, 1), (0, 0), (2, -1), (5, -2)]), fmt(usd3, 1, "%", True)),
        ("10y real yield 3m Δ", real3, interp(real3, [(-50, 1.5), (0, 0), (50, -1.5)]), fmt(real3, 0, "bp", True)),
        ("Real fed funds", c.last("real_policy"), interp(c.last("real_policy"), [(0, 1.5), (1, 0.5), (2, -0.5), (3, -1.5)]), fmt(c.last("real_policy"), 2, "%")),
        ("Fed speakers' tone (30d)", c.fed.get("index"), interp(c.fed.get("index"), [(-0.6, 1.5), (0, 0), (0.6, -1.5)]),
         f"{fmt(c.fed.get('index'), 2, '', True)} ({c.fed.get('label', 'n/a')})"),
    ])
    # ------------------------------------------------------- Credit (+ = healthier)
    hy3 = c.days_chg("hy_oas", 91)
    hy3 = hy3 * 100 if hy3 is not None else None
    P["credit"] = pillar([
        ("HY OAS", c.last("hy_oas"), interp(c.last("hy_oas"), [(2.5, 1.5), (3.5, 0.5), (4.5, -0.5), (6, -1.5), (8, -2)]), fmt(c.last("hy_oas"), 2, "%")),
        ("HY OAS 3m Δ", hy3, interp(hy3, [(-75, 1.5), (0, 0.3), (75, -1), (200, -2)]), fmt(hy3, 0, "bp", True)),
        ("IG OAS", c.last("ig_oas"), interp(c.last("ig_oas"), [(0.8, 1), (1.2, 0), (1.6, -1), (2.2, -2)]), fmt(c.last("ig_oas"), 2, "%")),
        ("St. Louis Fed stress", c.last("stlfsi"), interp(c.last("stlfsi"), [(-1, 1), (0, 0), (1, -1), (2.5, -2)]), fmt(c.last("stlfsi"), 2)),
        ("Banks tightening C&I", c.last("sloos"), interp(c.last("sloos"), [(-10, 1), (5, 0), (20, -1), (40, -2)]), fmt(c.last("sloos"), 1, "%")),
    ])
    # ------------------------------------------------------- Breadth & trend
    spx = c.idx.get("^GSPC", {})
    rsp_rel = None
    rs = c.m.get("ratios", {}).get("rsp_spy", [])
    if len(rs) > 14:
        rsp_rel = (rs[-1][1] / rs[-14][1] - 1) * 100
    P["breadth"] = pillar([
        ("% above 200dma", c.b.get("above200"), interp(c.b.get("above200"), [(20, -2), (40, -1), (55, 0), (70, 1), (80, 2)]), fmt(c.b.get("above200"), 0, "%")),
        ("% above 50dma", c.b.get("above50"), interp(c.b.get("above50"), [(20, -2), (40, -1), (55, 0), (70, 1), (85, 2)]), fmt(c.b.get("above50"), 0, "%")),
        ("S&P 500 vs 200dma", spx.get("vs200"), interp(spx.get("vs200"), [(-8, -2), (-2, -1), (2, 0.5), (6, 1.5), (12, 1)]), fmt(spx.get("vs200"), 1, "%", True)),
        ("McClellan oscillator", c.b.get("mcclellan"), interp(c.b.get("mcclellan"), [(-100, -1.5), (0, 0), (100, 1.5)]), fmt(c.b.get("mcclellan"), 0)),
        ("Equal-weight vs cap-weight 3m", rsp_rel, interp(rsp_rel, [(-5, -1), (0, 0), (5, 1)]), fmt(rsp_rel, 1, "%", True)),
    ])
    # ------------------------------------------------------- Sentiment (contrarian: + = fearful = supportive)
    fg = (c.p.get("fear_greed") or {}).get("score")
    es = c.p.get("cot", {}).get("es", {})
    vol = c.p.get("vol", {})
    P["sentiment"] = pillar([
        ("CNN Fear & Greed", fg, interp(fg, [(10, 2), (25, 1), (50, 0), (75, -1), (90, -2)]), fmt(fg, 0)),
        ("Lev. funds ES net (z)", es.get("lev_z"), interp(es.get("lev_z"), [(-2, 1.5), (0, 0), (2, -1.5)]), fmt(es.get("lev_z"), 2)),
        ("Asset mgr ES net (z)", es.get("am_z"), interp(es.get("am_z"), [(-2, 1), (0, 0), (2, -1)]), fmt(es.get("am_z"), 2)),
        ("VIX level", vol.get("vix"), interp(vol.get("vix"), [(11, -1.5), (14, -0.5), (18, 0), (25, 1), (35, 1.5)]), fmt(vol.get("vix"), 1)),
    ])
    return P


WEIGHTS = {"growth": 0.25, "inflation": 0.15, "liquidity": 0.20, "credit": 0.15, "breadth": 0.15, "sentiment": 0.10}
PILLAR_NAMES = {"growth": "Growth", "inflation": "Inflation pressure", "liquidity": "Liquidity",
                "credit": "Credit", "breadth": "Breadth & trend", "sentiment": "Sentiment (contrarian)"}

QUADRANTS = {
    "goldilocks": {
        "label": "Goldilocks", "desc": "Growth holding up while inflation pressure eases — historically the best mix for equity multiples.",
        "fav": ["XLK", "XLC", "XLY", "XLI"], "avoid": ["XLU", "XLP", "XLE"],
        "factors": "Growth, momentum and quality lead; small caps benefit if yields fall.",
        "halal": "Tech-heavy halal core (SPUS, HLAL, SPTE) tends to lead in this mix; SPUS's lack of banks is not a drag when tech leads financials.",
    },
    "reflation": {
        "label": "Reflation / overheating", "desc": "Growth and inflation both running hot — earnings grow but yields and the Fed cap multiples.",
        "fav": ["XLE", "XLB", "XLI", "XLF"], "avoid": ["XLU", "XLRE", "XLP"],
        "factors": "Value, cyclicals and small caps over long-duration growth.",
        "halal": "Halal indices are structurally underweight banks (the main reflation winners) — broader screens (MNZL, HLAL) and ex-US (SPWO) help offset; SPSK duration is a headwind.",
    },
    "stagflation": {
        "label": "Stagflation risk", "desc": "Growth slowing while inflation stays sticky — the toughest backdrop for equities and bonds together.",
        "fav": ["XLP", "XLV", "XLE", "XLU"], "avoid": ["XLY", "XLK", "XLRE"],
        "factors": "Quality, low volatility and pricing-power names; real assets.",
        "halal": "Defensive halal tilt: healthcare and staples names that pass screens, physical gold (Shariah-permissible when held allocated), and shorter-duration sukuk over long-duration growth.",
    },
    "slowdown": {
        "label": "Disinflationary slowdown", "desc": "Growth and inflation both cooling — rate cuts come into view; defensives and duration usually lead until the cycle turns.",
        "fav": ["XLV", "XLP", "XLU", "XLK"], "avoid": ["XLE", "XLB", "XLF"],
        "factors": "Quality and defensive growth; small caps lag until cuts are delivered.",
        "halal": "Sukuk (SPSK) and Shariah REITs (SPRE) gain from falling yields; within equities favour high-quality halal large caps with net cash — a natural fit with AAOIFI debt screens.",
    },
}


def quadrant(g, i):
    if g is None or i is None:
        return "goldilocks" if (g or 0) >= 0 else "slowdown"
    if g >= 0 and i < 0:
        return "goldilocks"
    if g >= 0 and i >= 0:
        return "reflation"
    if g < 0 and i >= 0:
        return "stagflation"
    return "slowdown"


def stance(score100):
    if score100 is None:
        return "n/a"
    if score100 >= 65:
        return "Constructive"
    if score100 >= 55:
        return "Moderately constructive"
    if score100 >= 45:
        return "Neutral"
    if score100 >= 35:
        return "Cautious"
    return "Defensive"


# --------------------------------------------------------------- Narrative
def inflation_read(c):
    b = []
    cy, c3, cp = c.last("core_cpi_yoy"), c.last("core_cpi_3m"), c.last("core_pce_yoy")
    if cy is not None and c3 is not None:
        trend = "re-accelerating" if c3 > cy + 0.3 else ("cooling" if c3 < cy - 0.3 else "moving sideways")
        b.append(f"Core CPI is {fmt(cy, 1, '%')} y/y with a 3-month annualised pace of {fmt(c3, 1, '%')} — underlying inflation is {trend}.")
    if cp is not None:
        gap = cp - 2
        b.append(f"Core PCE, the Fed's target gauge, sits at {fmt(cp, 2, '%')}, {fmt(abs(gap), 2, 'pp')} {'above' if gap >= 0 else 'below'} the 2% goal.")
    sc = c.last("services_cpi_yoy")
    if sc is not None:
        b.append(f"Services ex-energy CPI at {fmt(sc, 1, '%')} y/y is the sticky core to watch (wage-sensitive).")
    be, m = c.last("be5"), c.last("mich_infl")
    if be is not None:
        anch = "well anchored" if be < 2.5 else ("drifting higher" if be < 2.8 else "de-anchoring")
        b.append(f"Market expectations: 5y breakeven {fmt(be, 2, '%')} ({anch}); consumers expect {fmt(m, 1, '%')} over the next year.")
    eq = ("Hotter prints push yields up and compress valuations for long-duration growth — the core of most halal equity portfolios."
          if (c3 or 0) > (cy or 0) else
          "Cooling prints support multiples for long-duration growth — the core of most halal equity portfolios.")
    b.append("Equity read: " + eq)
    return b


def labour_read(c):
    b = []
    u, n3, s = c.last("unrate"), c.last("nfp_3m"), c.last("sahm")
    if n3 is not None:
        b.append(f"Payroll growth is averaging {fmt(n3, 0, 'k')} over 3 months (last print {fmt(c.last('nfp_chg'), 0, 'k')}).")
    if u is not None:
        b.append(f"Unemployment is {fmt(u, 1, '%')}, {fmt(c.last('unrate_vs_low'), 1, 'pp')} above its 12-month low; the real-time Sahm rule reads {fmt(s, 2)} (0.50 = recession trigger).")
    cl = c.last("claims_4w")
    if cl is not None:
        b.append(f"Initial claims 4-week average: {fmt(cl / 1000, 0, 'k')}. Continuing claims: {fmt((c.last('cont_claims') or 0) / 1e6, 2, 'm')}.")
    j, q = c.last("jolts"), c.last("quits")
    if j is not None and u is not None:
        b.append(f"Job openings {fmt(j / 1000, 2, 'm')}, quits rate {fmt(q, 1, '%')} — {'a cooling but orderly market' if (q or 0) < 2.2 else 'still a tight market'}.")
    w = c.last("ahe_yoy")
    if w is not None:
        b.append(f"Wage growth {fmt(w, 1, '%')} y/y — {'consistent with ~2% inflation' if w < 3.6 else 'still above a 2%-inflation pace'}.")
    risk = (s or 0) >= 0.35
    b.append("Equity read: " + ("labour momentum is deteriorating — the single biggest earnings risk; favour quality balance sheets." if risk
                                else "the labour market is not yet a threat to consumer earnings."))
    return b


def growth_read(c):
    b = []
    g, gn = c.last("gdp"), c.last("gdpnow")
    if g is not None:
        b.append(f"Real GDP grew {fmt(g, 1, '%')} annualised last quarter; the Atlanta Fed GDPNow tracks {fmt(gn, 1, '%')} for the current quarter.")
    rr, ip = c.last("real_retail_yoy"), c.last("indpro_yoy")
    if rr is not None:
        b.append(f"Real retail sales {fmt(rr, 1, '%', True)} y/y; industrial production {fmt(ip, 1, '%', True)} y/y.")
    cf = c.last("cfnai")
    if cf is not None:
        b.append(f"CFNAI {fmt(cf, 2)} ({'above' if cf > 0 else 'below'}-trend activity). Consumer sentiment {fmt(c.last('umcsent'), 1)}.")
    cap = c.last("core_capex_yoy")
    if cap is not None:
        b.append(f"Core capex orders {fmt(cap, 1, '%', True)} y/y — a lead on business investment (AI/data-centre spend shows up here).")
    return b


def rates_read(c):
    b = []
    ff, t2, t10, curve, real, tp = (c.last(k) for k in ("ff_upper", "t2", "t10", "c2s10s", "real10", "term_prem"))
    if ff is not None and t2 is not None:
        cuts = (ff - 0.125 - t2) / 0.25
        b.append(f"Fed funds upper bound {fmt(ff, 2, '%')}; the 2y at {fmt(t2, 2, '%')} implies roughly {fmt(max(cuts, 0), 1)} "
                 f"{'cuts' if cuts >= 0 else 'hikes'} priced over the next two years." if cuts >= 0 else
                 f"Fed funds upper bound {fmt(ff, 2, '%')}; the 2y at {fmt(t2, 2, '%')} sits above policy — markets lean towards hikes.")
    if t10 is not None:
        b.append(f"10y Treasury {fmt(t10, 2, '%')} (real {fmt(real, 2, '%')}, term premium {fmt(tp, 2, '%')}); 2s10s curve {fmt(curve * 100 if curve is not None else None, 0, 'bp', True)}.")
    ch = c.days_chg("c2s10s", 91)
    if ch is not None and curve is not None:
        if ch > 0.2:
            t2c = c.days_chg("t2", 91) or 0
            kind = "bull steepening (front-end rallying on cut expectations — watch for growth scare)" if t2c < 0 else "bear steepening (long-end selling — term premium / fiscal pressure)"
            b.append(f"The curve steepened {fmt(ch * 100, 0, 'bp')} in 3 months: {kind}.")
    if real is not None:
        b.append("Equity read: " + ("real yields above 2% are a headwind for long-duration growth valuations." if real > 2
                                    else "real yields are not restrictive for equity valuations."))
    return b


def liquidity_read(c):
    b = []
    nl = c.last("net_liq")
    if nl is not None:
        b.append(f"Net liquidity (Fed balance sheet − TGA − reverse repo) is ${fmt(nl / 1000, 2, 'tn')}, "
                 f"{fmt(c.days_chg('net_liq', 91), 0, '', True)}bn over 13 weeks.")
    res, rrp, tga = c.last("reserves"), c.last("rrp"), c.last("tga")
    if res is not None:
        b.append(f"Bank reserves ${fmt(res / 1e6, 2, 'tn')}; ON RRP ${fmt(rrp, 0, 'bn')}; TGA ${fmt((tga or 0) / 1000, 0, 'bn')}.")
    sp = c.last("sofr_iorb")
    if sp is not None:
        b.append(f"SOFR − IORB {fmt(sp, 0, 'bp', True)} — {'funding markets show pressure (reserves getting scarce)' if sp > 3 else 'no sign of funding stress'}.")
    n, m2 = c.last("nfci"), c.last("m2_yoy")
    if n is not None:
        b.append(f"Financial conditions (NFCI {fmt(n, 2)}) are {'loose' if n < -0.3 else ('neutral' if n < 0 else 'tight')}; M2 {fmt(m2, 1, '%', True)} y/y; broad dollar {fmt(c.pct_days('usd_broad', 91), 1, '%', True)} over 3m.")
    return b


def credit_read(c):
    b = []
    hy, ig = c.last("hy_oas"), c.last("ig_oas")
    if hy is not None:
        h3 = c.days_chg("hy_oas", 91)
        b.append(f"High-yield spreads {fmt(hy * 100, 0, 'bp')} ({fmt(h3 * 100 if h3 is not None else None, 0, 'bp', True)} 3m); investment grade {fmt(ig * 100 if ig is not None else None, 0, 'bp')}.")
        widening = h3 is not None and h3 > 0.5
        if hy < 4 and not widening:
            read = "credit is calm — no confirmation of equity stress."
        elif hy < 4:
            read = (f"spreads are still low in absolute terms but have widened {fmt(h3 * 100, 0, 'bp')} in 3 months — "
                    "an early warning that credit is starting to price more risk; watch for confirmation in IG and equities.")
        else:
            read = "credit spreads are signalling stress; equity drawdowns tend to deepen when HY widens."
        b.append("Equity read: " + read)
    return b


def breadth_read(c):
    b = []
    bd = c.b
    if bd:
        b.append(f"{fmt(bd.get('above200'), 0, '%')} of S&P 500 members trade above their 200-day average and {fmt(bd.get('above50'), 0, '%')} above the 50-day "
                 f"(a month ago: {fmt(bd.get('above200_1m_ago'), 0, '%')} / {fmt(bd.get('above50_1m_ago'), 0, '%')}).")
        b.append(f"New 52-week highs {bd.get('new_highs')} vs lows {bd.get('new_lows')}; McClellan oscillator {fmt(bd.get('mcclellan'), 0)}.")
    spx = c.idx.get("^GSPC", {})
    if spx and bd.get("above200") is not None:
        if (spx.get("from_high") or -99) > -3 and bd["above200"] < 55:
            b.append("Divergence: the index is near its high but participation is narrow — leadership is concentrated in mega-caps.")
        elif bd["above200"] > 70:
            b.append("Participation is broad — a healthy tape that usually supports trend continuation.")
    return b


def positioning_read(c):
    b = []
    v = c.p.get("vol", {})
    if v.get("vix") is not None:
        tr = v.get("term_ratio")
        st = "backwardation — acute hedging demand" if (tr or 0) > 1 else "contango — normal, no acute stress"
        b.append(f"VIX {fmt(v['vix'], 1)} ({fmt(v.get('vix_pct_1y'), 0)}th pct of 1y); VIX/VIX3M {fmt(tr, 2)} = {st}.")
    if v.get("move") is not None:
        b.append(f"MOVE bond volatility {fmt(v['move'], 0)}; SKEW {fmt(v.get('skew'), 0)} (tail-hedge demand).")
    es = c.p.get("cot", {}).get("es")
    if es:
        crowd = "crowded long" if (es.get("lev_z") or 0) > 1.5 else ("washed-out short" if (es.get("lev_z") or 0) < -1.5 else "neutral")
        b.append(f"CFTC: leveraged funds net {es['lev_net']:+,} ES contracts (z {fmt(es.get('lev_z'), 2)}, {crowd}); asset managers net {es['am_net']:+,} (z {fmt(es.get('am_z'), 2)}).")
    fg = c.p.get("fear_greed")
    if fg:
        b.append(f"CNN Fear & Greed {fmt(fg.get('score'), 0)} ({fg.get('rating', '')}); one week ago {fmt(fg.get('week_ago'), 0)}.")
    return b


def money(x, nd=0):
    if x is None:
        return "n/a"
    return ("−" if x < 0 else "") + "$" + f"{abs(x):,.{nd}f}" + "bn"


def ph(tone):
    return {"Leans hawkish": "as leaning hawkish", "Leans dovish": "as leaning dovish"}.get(tone, (tone or "").lower())


def fed_read(c):
    f, b = c.fed, []
    if not f or f.get("index") is None:
        if f and f.get("n_speeches"):
            b.append(f"{f['n_speeches']} Fed speeches found in the last {f.get('window_days', 30)} days, but not enough text could be scored.")
        return b
    ch = f.get("change_2w")
    drift = "" if ch is None or abs(ch) < 0.08 else (f" — {'more hawkish' if ch > 0 else 'more dovish'} than two weeks ago ({fmt(ch, 2, '', True)})")
    b.append(f"Fed communication over the last 30 days reads {ph(f['label'])} (tone index {fmt(f['index'], 2, '', True)} on a −1 dovish … +1 hawkish scale, "
             f"{f['n_scored']} speeches scored){drift}.")
    sp = [s for s in f.get("speeches", []) if s.get("score") is not None]
    chair = next((s for s in sp if s["role"] == "Chair" and s.get("tone") not in ("No policy signal", "Not scored")), None)
    if chair:
        b.append(f"Chair {chair['speaker']} ({chair['date']}): {chair['tone'].lower()} — “{chair['title'][:80]}”.")
    if f.get("most_hawkish"):
        b.append("Most hawkish voices: " + ", ".join(f"{x['speaker']} ({x['bank'] if x['bank'] != 'Board' else x['role']})" for x in f["most_hawkish"]) + ".")
    if f.get("most_dovish"):
        b.append("Most dovish voices: " + ", ".join(f"{x['speaker']} ({x['bank'] if x['bank'] != 'Board' else x['role']})" for x in f["most_dovish"]) + ".")
    fo = f.get("fomc")
    if fo:
        dec = f" The Committee {fo['decision']}." if fo.get("decision") else ""
        b.append(f"Latest FOMC statement ({fo['date']}) reads {ph(fo['tone'])}.{dec}")
    t2 = c.last("t2")
    ff = c.last("ff_upper")
    if t2 is not None and ff is not None:
        mkt = "hikes" if t2 > ff else "cuts"
        if abs(f["index"]) < 0.12:
            stance_txt = "is balanced, so it neither confirms nor fights that pricing"
        else:
            agree = (mkt == "hikes") == (f["index"] > 0)
            stance_txt = "is consistent with that pricing" if agree else "pushes against that pricing"
        b.append(f"Markets (2y at {fmt(t2, 2, '%')}) lean towards {mkt}; Fed rhetoric {stance_txt}.")
    b.append("Equity read: " + ("hawkish Fed talk raises the discount rate on long-duration growth — the core of halal portfolios." if f["index"] > 0.12 else
                                "a dovish Fed lowers the bar for multiple expansion, especially for long-duration growth." if f["index"] < -0.12 else
                                "the Fed is not leaning hard either way; data releases will drive rate expectations."))
    return b


def fiscal_read(c):
    b = []
    b12, bg = c.last("budget_12m"), c.last("budget_gdp")
    if b12 is not None:
        word = "deficit" if b12 < 0 else "surplus"
        b.append(f"The federal government ran a {money(abs(b12))} {word} over the last 12 months"
                 + (f" ({fmt(abs(bg), 1, '%')} of GDP)." if bg is not None else "."))
    fy = c.last("budget_fytd")
    s = c.D.get("budget_fytd")
    if fy is not None and s is not None and len(s) > 13:
        ya = float(s.iloc[-13])
        b.append(f"Fiscal year-to-date: {money(abs(fy))} {'deficit' if fy < 0 else 'surplus'} vs {money(abs(ya))} at the same point last year "
                 f"({'wider' if fy < ya else 'narrower'} by {money(abs(fy - ya))}).")
    ig, dg = c.last("interest_gdp"), c.last("debt_gdp")
    if ig is not None:
        b.append(f"Interest outlays run at {fmt(ig, 1, '%')} of GDP; federal debt is {fmt(dg, 0, '%')} of GDP.")
    tb, tg = c.last("trade_bal"), c.last("trade_gdp")
    if tb is not None:
        b.append(f"Latest monthly trade balance {money(tb / 1000, 1)} (12-month total {money(c.last('trade_12m'))}, "
                 f"{fmt(tg, 1, '%')} of GDP); exports {fmt(c.last('exports_yoy'), 1, '%', True)} y/y, imports {fmt(c.last('imports_yoy'), 1, '%', True)} y/y.")
    if bg is not None:
        b.append("Equity read: " + ("deficits near or above 6% of GDP outside a recession mean heavy Treasury issuance — a structural source of term premium and higher long yields."
                                    if bg < -5.5 else "the deficit is not an acute pressure point for long yields right now."))
    return b


def sector_ranking(c, quad_key):
    q = QUADRANTS[quad_key]
    secs = c.m.get("sectors", [])
    bsec = {"Information Technology": "XLK", "Communication Services": "XLC", "Consumer Discretionary": "XLY",
            "Consumer Staples": "XLP", "Energy": "XLE", "Financials": "XLF", "Health Care": "XLV",
            "Industrials": "XLI", "Materials": "XLB", "Real Estate": "XLRE", "Utilities": "XLU"}
    br = {bsec.get(x["sector"]): x["above200"] for x in (c.b.get("by_sector") or [])}
    rows = []
    for s in secs:
        rs3 = s.get("rs3m") or 0
        spy1m = (c.idx.get("^GSPC") or {}).get("r1m") or 0
        rs1 = (s.get("r1m") or 0) - spy1m
        trend = {"Uptrend": 1, "Mixed": 0, "Downtrend": -1}[s["trend"]]
        breadth = ((br.get(s["ticker"]) or 50) - 50) / 25
        fit = 1 if s["ticker"] in q["fav"] else (-1 if s["ticker"] in q["avoid"] else 0)
        score = 0.35 * np.clip(rs3 / 5, -2, 2) + 0.2 * np.clip(rs1 / 3, -2, 2) + 0.15 * trend + 0.15 * np.clip(breadth, -2, 2) + 0.15 * fit * 2
        rows.append({"ticker": s["ticker"], "name": s["name"], "score": r(score), "rs3m": s.get("rs3m"),
                     "trend": s["trend"], "breadth200": br.get(s["ticker"]), "regime_fit": fit,
                     "halal_note": s.get("halal_note")})
    rows.sort(key=lambda x: -(x["score"] or 0))
    for i, x in enumerate(rows):
        x["rank"] = i + 1
        x["tilt"] = "Overweight" if i < 3 else ("Underweight" if i >= len(rows) - 3 else "Neutral")
    return rows


def risks(c, P):
    out = []
    if (c.last("sahm") or 0) >= 0.35:
        out.append(("high", f"Sahm rule at {fmt(c.last('sahm'), 2)} — approaching the 0.50 recession trigger."))
    h3 = c.days_chg("hy_oas", 91)
    if h3 is not None and h3 > 0.75:
        out.append(("high", f"High-yield spreads widened {fmt(h3 * 100, 0, 'bp')} in 3 months — credit leading equities lower is a classic warning."))
    tr = c.p.get("vol", {}).get("term_ratio")
    if tr and tr > 1:
        out.append(("high", f"VIX curve in backwardation ({fmt(tr, 2)}) — near-term stress regime; position sizes matter more than picks."))
    bd, spx = c.b, c.idx.get("^GSPC", {})
    if bd.get("above200") is not None and (spx.get("from_high") or -99) > -3 and bd["above200"] < 55:
        out.append(("med", f"Narrow leadership: only {fmt(bd['above200'], 0, '%')} of stocks above their 200dma with the index near highs."))
    es = c.p.get("cot", {}).get("es", {})
    if (es.get("lev_z") or 0) > 1.5:
        out.append(("med", "Leveraged-fund futures length is crowded — vulnerable to a positioning flush."))
    if (c.last("real10") or 0) > 2.2:
        out.append(("med", f"10y real yield {fmt(c.last('real10'), 2, '%')} — tight for long-duration growth valuations."))
    if (c.last("core_cpi_3m") or 0) > (c.last("core_cpi_yoy") or 99) + 0.5:
        out.append(("med", "Core inflation momentum is re-accelerating — risk that rate-cut expectations get pushed out."))
    usd3 = c.pct_days("usd_broad", 91)
    if usd3 is not None and usd3 > 4:
        out.append(("med", f"Dollar up {fmt(usd3, 1, '%')} in 3 months — tightens global liquidity and hits multinational earnings."))
    if (c.last("sofr_iorb") or 0) > 3:
        out.append(("med", "SOFR trading above IORB — reserve scarcity / funding pressure building."))
    f = c.fed
    if f.get("change_2w") is not None and f["change_2w"] > 0.2 and (f.get("index") or 0) > 0.12:
        out.append(("med", f"Fed rhetoric has turned more hawkish over two weeks (tone {fmt(f['index'], 2, '', True)})."))
    if (c.last("budget_gdp") or 0) < -6.5:
        out.append(("med", f"Federal deficit at {fmt(abs(c.last('budget_gdp')), 1, '%')} of GDP — supply pressure on long Treasuries."))
    erp = equity_risk_premium(c)
    if erp is not None and erp < 1.5:
        out.append(("med", f"Thin equity risk premium ({fmt(erp, 2, '%')}) — little valuation cushion if earnings disappoint."))
    if not out:
        out.append(("low", "No major macro or market-internal warning lights are flashing."))
    return [{"level": l, "text": t} for l, t in out]


def equity_risk_premium(c):
    pe = c.v.get("forward_pe") or c.v.get("trailing_pe")
    real = c.last("real10")
    if not pe or real is None:
        return None
    return 100 / pe - real


def halal_read(c):
    b = []
    h = {x["ticker"]: x for x in c.m.get("halal", [])}
    spus, xlk, xlf = h.get("SPUS"), c.sec.get("XLK"), c.sec.get("XLF")
    if spus and spus.get("vs_bench_3m") is not None:
        b.append(f"SPUS vs S&P 500: {fmt(spus['vs_bench_3m'], 1, 'pp', True)} over 3m, {fmt(spus.get('vs_bench_ytd'), 1, 'pp', True)} YTD.")
        if xlk and xlf and xlk.get("r3m") is not None and xlf.get("r3m") is not None:
            sp = xlk["r3m"] - xlf["r3m"]
            b.append(f"Driver: tech has {'out' if sp >= 0 else 'under'}performed financials by {fmt(abs(sp), 1, 'pp')} over 3m. "
                     "Halal indices hold almost no banks/insurers and overweight tech, so this spread explains most of the gap.")
    spsk = h.get("SPSK")
    if spsk:
        b.append(f"Sukuk (SPSK) {fmt(spsk.get('r3m'), 1, '%', True)} over 3m vs conventional bonds {fmt(spsk.get('vs_bench_3m'), 1, 'pp', True)} — the halal fixed-income sleeve.")
    up = [x["ticker"] for x in h.values() if x["trend"] == "Uptrend"]
    dn = [x["ticker"] for x in h.values() if x["trend"] == "Downtrend"]
    if up:
        b.append("In uptrends (price > 50dma > 200dma): " + ", ".join(up) + ".")
    if dn:
        b.append("In downtrends: " + ", ".join(dn) + ".")
    return b


def build_analysis(D, markets, breadth, positioning, valuation, fed=None):
    c = Ctx(D, markets, breadth, positioning, valuation, fed)
    P = score_all(c)
    comp = 0.0
    wsum = 0.0
    for k, w in WEIGHTS.items():
        s = P[k]["score"]
        if s is None:
            continue
        comp += w * (-s if k == "inflation" else s)
        wsum += w
    comp = comp / wsum if wsum else None
    score100 = r((comp + 2) / 4 * 100, 0) if comp is not None else None
    qk = quadrant(P["growth"]["score"], P["inflation"]["score"])
    q = QUADRANTS[qk]
    st = stance(score100)
    ranking = sector_ranking(c, qk)
    ow = [x["name"] for x in ranking if x["tilt"] == "Overweight"]
    uw = [x["name"] for x in ranking if x["tilt"] == "Underweight"]
    best = max(((k, P[k]["score"]) for k in P if P[k]["score"] is not None and k != "inflation"), key=lambda x: x[1], default=None)
    worst = min(((k, P[k]["score"]) for k in P if P[k]["score"] is not None and k != "inflation"), key=lambda x: x[1], default=None)
    headline = f"{q['label']} backdrop — equity stance: {st} ({fmt(score100, 0)}/100)"
    summary = [q["desc"]]
    if best and worst:
        summary.append(f"Strongest support: {PILLAR_NAMES[best[0]].lower()} ({fmt(best[1], 1, '', True)}). Weakest link: {PILLAR_NAMES[worst[0]].lower()} ({fmt(worst[1], 1, '', True)}).")
    summary.append(f"Model tilt: overweight {', '.join(ow)}; underweight {', '.join(uw)}. {q['factors']}")
    erp = equity_risk_premium(c)
    if erp is not None:
        summary.append(f"Valuation check: S&P 500 earnings yield minus 10y real yield ≈ {fmt(erp, 2, '%')} equity risk premium.")
    return {
        "pillars": {k: {**v, "name": PILLAR_NAMES[k], "weight": WEIGHTS[k]} for k, v in P.items()},
        "composite": r(comp), "score100": score100, "stance": st,
        "quadrant": {"key": qk, **{k: q[k] for k in ("label", "desc", "factors", "halal")},
                     "growth": P["growth"]["score"], "inflation": P["inflation"]["score"]},
        "headline": headline, "summary": summary, "erp": r(erp),
        "sector_ranking": ranking, "risks": risks(c, P),
        "sections": {
            "inflation": inflation_read(c), "labour": labour_read(c), "growth": growth_read(c),
            "rates": rates_read(c), "fed": fed_read(c), "fiscal": fiscal_read(c),
            "liquidity": liquidity_read(c), "credit": credit_read(c),
            "breadth": breadth_read(c), "positioning": positioning_read(c), "halal": halal_read(c) + [q["halal"]],
        },
    }
