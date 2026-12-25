"""
Malik Invest Macro & Markets Dashboard — series configuration.

Every series here is free and needs no API key:
  * FRED series are pulled from fredgraph.csv (St. Louis Fed). BLS (CPI, jobs),
    BEA (PCE, GDP), Treasury, Fed H.4.1 and ICE BofA data all land on FRED
    within minutes of each official release.
  * Market prices come from Yahoo Finance via yfinance (Stooq fallback).
  * Canada comes from the Bank of Canada Valet API and Statistics Canada WDS.
  * Positioning comes from the CFTC Traders in Financial Futures report.

Add or remove series here; the pipeline and the page both skip anything missing.
"""

HISTORY_START = "2015-01-01"

# key: (fred_id, label, unit, transform, group)
#   transform: level | yoy | mom_ann3 (3m annualised) | diff (m/m change) | qoq_saar
FRED_SERIES = {
    # ---------------- Inflation ----------------
    "cpi":            ("CPIAUCSL", "CPI (headline)", "index", "level", "inflation"),
    "core_cpi":       ("CPILFESL", "Core CPI", "index", "level", "inflation"),
    "pce":            ("PCEPI", "PCE price index", "index", "level", "inflation"),
    "core_pce":       ("PCEPILFE", "Core PCE (Fed target)", "index", "level", "inflation"),
    "services_cpi":   ("CUSR0000SASLE", "CPI services ex-energy", "index", "level", "inflation"),
    "sticky_cpi":     ("CORESTICKM159SFRBATL", "Sticky core CPI y/y (Atlanta Fed)", "%", "level", "inflation"),
    "ppi":            ("PPIFIS", "PPI final demand", "index", "level", "inflation"),
    "be5":            ("T5YIE", "5y breakeven inflation", "%", "level", "inflation"),
    "be5y5y":         ("T5YIFR", "5y5y forward inflation", "%", "level", "inflation"),
    "mich_infl":      ("MICH", "UMich 1y inflation expectations", "%", "level", "inflation"),
    # ---------------- Labour ----------------
    "unrate":         ("UNRATE", "Unemployment rate", "%", "level", "labour"),
    "u6":             ("U6RATE", "U-6 underemployment", "%", "level", "labour"),
    "payrolls":       ("PAYEMS", "Nonfarm payrolls", "k", "level", "labour"),
    "claims":         ("ICSA", "Initial jobless claims", "count", "level", "labour"),
    "cont_claims":    ("CCSA", "Continuing claims", "count", "level", "labour"),
    "jolts":          ("JTSJOL", "JOLTS job openings", "k", "level", "labour"),
    "quits":          ("JTSQUR", "Quits rate", "%", "level", "labour"),
    "ahe":            ("CES0500000003", "Avg hourly earnings", "$", "level", "labour"),
    "sahm":           ("SAHMREALTIME", "Sahm rule (real-time)", "pp", "level", "labour"),
    "prime_epop":     ("LNS12300060", "Prime-age employment ratio", "%", "level", "labour"),
    # ---------------- Growth ----------------
    "gdp":            ("A191RL1Q225SBEA", "Real GDP (q/q SAAR)", "%", "level", "growth"),
    "gdpnow":         ("GDPNOW", "Atlanta Fed GDPNow", "%", "level", "growth"),
    "retail":         ("RSAFS", "Retail sales", "$m", "level", "growth"),
    "real_retail":    ("RRSFS", "Real retail sales", "$m", "level", "growth"),
    "indpro":         ("INDPRO", "Industrial production", "index", "level", "growth"),
    "cfnai":          ("CFNAI", "Chicago Fed National Activity", "index", "level", "growth"),
    "umcsent":        ("UMCSENT", "UMich consumer sentiment", "index", "level", "growth"),
    "houst":          ("HOUST", "Housing starts", "k", "level", "growth"),
    "permits":        ("PERMIT", "Building permits", "k", "level", "growth"),
    "core_capex":     ("NEWORDER", "Core capex orders", "$m", "level", "growth"),
    # ---------------- Fed & rates ----------------
    "ff_upper":       ("DFEDTARU", "Fed funds target (upper)", "%", "level", "rates"),
    "effr":           ("DFF", "Effective fed funds", "%", "level", "rates"),
    "t3m":            ("DGS3MO", "3m T-bill", "%", "level", "rates"),
    "t2":             ("DGS2", "2y Treasury", "%", "level", "rates"),
    "t10":            ("DGS10", "10y Treasury", "%", "level", "rates"),
    "t30":            ("DGS30", "30y Treasury", "%", "level", "rates"),
    "c2s10s":         ("T10Y2Y", "2s10s curve", "%", "level", "rates"),
    "c3m10":          ("T10Y3M", "3m10y curve", "%", "level", "rates"),
    "real10":         ("DFII10", "10y real yield (TIPS)", "%", "level", "rates"),
    "term_prem":      ("THREEFYTP10", "10y term premium (Kim-Wright)", "%", "level", "rates"),
    "mortgage":       ("MORTGAGE30US", "30y mortgage rate", "%", "level", "rates"),
    # ---------------- Liquidity ----------------
    "fed_bs":         ("WALCL", "Fed balance sheet", "$m", "level", "liquidity"),
    "tga":            ("WTREGEN", "Treasury General Account", "$m", "level", "liquidity"),
    "rrp":            ("RRPONTSYD", "Overnight reverse repo", "$bn", "level", "liquidity"),
    "reserves":       ("WRESBAL", "Bank reserves", "$m", "level", "liquidity"),
    "m2":             ("M2SL", "M2 money supply", "$bn", "level", "liquidity"),
    "nfci":           ("NFCI", "Chicago Fed NFCI", "index", "level", "liquidity"),
    "usd_broad":      ("DTWEXBGS", "Broad trade-weighted USD", "index", "level", "liquidity"),
    "sofr":           ("SOFR", "SOFR", "%", "level", "liquidity"),
    "iorb":           ("IORB", "Interest on reserve balances", "%", "level", "liquidity"),
    # ---------------- Credit & stress ----------------
    "hy_oas":         ("BAMLH0A0HYM2", "High-yield OAS", "%", "level", "credit"),
    "ig_oas":         ("BAMLC0A0CM", "Investment-grade OAS", "%", "level", "credit"),
    "stlfsi":         ("STLFSI4", "St. Louis Fed Financial Stress", "index", "level", "credit"),
    "sloos":          ("DRTSCILM", "Banks tightening C&I standards", "% net", "level", "credit"),
    # ---------------- Fiscal & trade ----------------
    "trade_bal":      ("BOPGSTB", "Trade balance (goods & services)", "$m", "level", "fiscal"),
    "exports":        ("BOPTEXP", "Exports of goods & services", "$m", "level", "fiscal"),
    "imports":        ("BOPTIMP", "Imports of goods & services", "$m", "level", "fiscal"),
    "budget":         ("MTSDS133FMS", "Federal budget surplus/deficit (month)", "$m", "level", "fiscal"),
    "gdp_nom":        ("GDP", "Nominal GDP (SAAR)", "$bn", "level", "fiscal"),
    "interest_out":   ("A091RC1Q027SBEA", "Federal interest payments (SAAR)", "$bn", "level", "fiscal"),
    "debt_gdp":       ("GFDEGDQ188S", "Federal debt (total public), % of GDP", "%", "level", "fiscal"),
    # ---------------- Markets (FRED copies) ----------------
    "sp500_fred":     ("SP500", "S&P 500", "index", "level", "markets"),
    "vix_fred":       ("VIXCLS", "VIX", "index", "level", "markets"),
    "wti":            ("DCOILWTICO", "WTI crude", "$/bbl", "level", "markets"),
}

# Market tickers (Yahoo symbols)
INDICES = {
    "^GSPC": "S&P 500", "^NDX": "Nasdaq 100", "^DJI": "Dow Jones", "^RUT": "Russell 2000",
    "^GSPTSE": "S&P/TSX Composite", "RSP": "S&P 500 Equal Weight",
}
MACRO_TICKERS = {
    "^VIX": "VIX", "^VIX9D": "VIX 9-day", "^VIX3M": "VIX 3-month", "^SKEW": "Cboe SKEW",
    "^MOVE": "MOVE (bond vol)", "DX-Y.NYB": "US Dollar Index", "CAD=X": "USD/CAD",
    "GC=F": "Gold", "CL=F": "WTI crude", "HG=F": "Copper", "^TNX": "10y yield",
}
SECTORS = {
    "XLK": "Technology", "XLC": "Communication Services", "XLY": "Consumer Discretionary",
    "XLP": "Consumer Staples", "XLE": "Energy", "XLF": "Financials", "XLV": "Health Care",
    "XLI": "Industrials", "XLB": "Materials", "XLRE": "Real Estate", "XLU": "Utilities",
}
# Halal-screen relevance of each sector (AAOIFI): financials are largely excluded,
# real estate only via Shariah REIT screens, utilities/telecom often fail debt ratios.
SECTOR_HALAL_NOTE = {
    "XLK": "Core of SPUS/HLAL/SPTE", "XLC": "Mixed — screen individually",
    "XLY": "Mixed — leverage screen", "XLP": "Mixed — alcohol/tobacco excluded",
    "XLE": "Mixed — debt screen", "XLF": "Largely excluded (interest)",
    "XLV": "Largely compliant", "XLI": "Mixed — defence excluded",
    "XLB": "Largely compliant", "XLRE": "Only via SPRE-type screens",
    "XLU": "Mostly fails debt ratio",
}
FACTORS = {
    "MTUM": "Momentum", "QUAL": "Quality", "USMV": "Min volatility", "VLUE": "Value",
    "IWF": "Large growth", "IWD": "Large value", "IWM": "Small caps", "SPHB": "High beta",
}
# ticker: (name, benchmark, expense ratio, Shariah board / certifier, asset class)
HALAL_ETFS = {
    "SPUS":    ("SP Funds S&P 500 Sharia Industry Exclusions", "SPY", 0.45, "S&P DJI Shariah / Ratings Intelligence", "US large cap"),
    "HLAL":    ("Wahed FTSE USA Shariah", "VTI", 0.50, "Wahed Shariah board", "US all cap"),
    "MNZL":    ("Manzil Russell Halal USA Broad Market", "VTI", 0.40, "IdealRatings screen", "US broad market"),
    "SPTE":    ("SP Funds S&P Global Technology", "XLK", 0.55, "S&P DJI Shariah / Ratings Intelligence", "Global tech"),
    "SPWO":    ("SP Funds S&P World ex-US", "ACWX", 0.55, "S&P DJI Shariah / Ratings Intelligence", "International"),
    "UMMA":    ("Wahed Dow Jones Islamic World", "ACWX", 0.65, "Shariyah Review Bureau", "International"),
    "SPRE":    ("SP Funds S&P Global REIT Sharia", "VNQ", 0.55, "S&P DJI Shariah / Ratings Intelligence", "Real estate"),
    "SPSK":    ("SP Funds Dow Jones Global Sukuk", "AGG", 0.55, "S&P DJI Shariah / Ratings Intelligence", "Sukuk (fixed income)"),
    "WSHR.NE": ("Wealthsimple Shariah World Equity (CAD)", "URTH", 0.50, "Ratings Intelligence", "Global (Canada-listed)"),
}
BENCHMARKS = ["SPY", "VTI", "XLK", "ACWX", "VNQ", "AGG", "URTH", "QQQ"]

# CFTC Traders in Financial Futures (futures only) — contract market codes
COT_CONTRACTS = {"es": ("13874A", "E-mini S&P 500"), "nq": ("209742", "E-mini Nasdaq-100")}

# Bank of Canada Valet series
BOC_SERIES = {
    "boc_rate": ("V39079", "BoC policy rate", "%"),
    "goc2": ("BD.CDN.2YR.DQ.YLD", "GoC 2y yield", "%"),
    "goc10": ("BD.CDN.10YR.DQ.YLD", "GoC 10y yield", "%"),
    "usdcad": ("FXUSDCAD", "USD/CAD (BoC)", "CAD"),
    "cpi_trim": ("CPI_TRIM", "CPI-trim y/y", "%"),
    "cpi_median": ("CPI_MEDIAN", "CPI-median y/y", "%"),
}
# Statistics Canada WDS vectors
STATCAN_VECTORS = {
    "ca_cpi": (41690973, "Canada CPI (all items)", "index"),
    "ca_unrate": (2062815, "Canada unemployment rate", "%"),
}

SP500_CONSTITUENTS_URL = (
    "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
)
