# Malik Invest — Macro, Liquidity & Markets Dashboard

A self-updating equity-strategist dashboard for a page on malikinvest.com.

```
GitHub Actions (free, scheduled)          GitHub repo (public)            malikinvest.com page
┌───────────────────────────────┐   commit   ┌──────────────────────┐   fetch  ┌──────────────────────────┐
│ pipeline/build_data.py         │ ─────────▶ │ docs/data/            │ ───────▶ │ WordPress Custom HTML     │
│  FRED · Yahoo · CFTC · CNN     │            │   dashboard.json      │          │ block (embed-hosted.html) │
│  Bank of Canada · StatCan      │            │ docs/assets/ (jsDelivr)│          │ + live TradingView widgets│
│  → scores + commentary         │            └──────────────────────┘          └──────────────────────────┘
└───────────────────────────────┘
```

No API keys, no server, no paid data. The workflow runs every weekday at ~8:45 AM, ~9:15 AM, ~10:20 AM
and ~4:40 PM ET (plus Friday evening for CFTC positioning). So CPI, jobs, PCE, GDP, claims, PPI, retail
sales and JOLTS appear on the page about 15–30 minutes after they're released. The page checks for new
data every 10 minutes and redraws itself, so a reader who has it open during a release sees the update
without reloading.

## What's on the page

| Section | Contents |
|---|---|
| Strategist view | Equity score (0–100) and stance; six pillars (growth, inflation, liquidity, credit, breadth, sentiment) with every input shown; growth/inflation regime quadrant; risk monitor; sector scorecard with overweight/underweight model tilt and a halal note for each sector |
| Data releases | Latest vs prior for 23 releases with a 2-year sparkline, an equity read-through signal and a NEW flag for the last 72 hours; live US/Canada economic calendar with consensus (TradingView) |
| Inflation | CPI, core, 3m annualised momentum, core PCE, services, sticky CPI, PPI, breakevens, consumer expectations |
| Labour | Payrolls, unemployment (U-3/U-6), claims, JOLTS, quits, wages vs inflation, Sahm rule, prime-age employment |
| Growth | GDP, GDPNow, real retail sales, industrial production, CFNAI, sentiment, housing, core capex orders |
| Fed & rates | Policy rate, 2y/10y/30y, 2s10s and 3m10y curves, real yields, term premium, real fed funds, mortgages |
| Fed watch | Recent speeches by the Chair, Governors and Reserve Bank presidents (Board, BIS and regional feeds), each scored hawkish/dovish from its text with the key phrases shown; 30-day voter-weighted Fed tone index; latest FOMC statement tone and decision |
| Liquidity | Net liquidity (Fed balance sheet − TGA − RRP) vs S&P 500, reserves, RRP, TGA, M2, NFCI, dollar, SOFR−IORB |
| Fiscal & trade | Federal budget balance (monthly vs a year ago, rolling 12m, % of GDP, fiscal year-to-date vs last year), interest outlays and debt as % of GDP, trade balance (monthly, 12m, % of GDP), exports and imports y/y |
| Credit | HY and IG spreads, St. Louis Fed stress index, bank lending standards |
| Equities | Indices, 11 sectors, factor ETFs (1D → 12M heatmap, RS vs S&P, trend, sortable); S&P 500 vs 200-day; leadership ratios; live S&P 500 heatmap |
| Breadth / market depth | % of S&P 500 members above 50/200-day, A/D line, McClellan oscillator, new highs/lows, breadth by sector |
| Positioning | VIX term structure, MOVE, SKEW, CNN Fear & Greed, CFTC leveraged-fund and asset-manager futures positioning (z-scores) |
| Halal ETFs | SPUS, HLAL, MNZL, SPTE, SPWO, UMMA, SPRE, SPSK, WSHR against their benchmarks, with trend, fees and Shariah certifier; SPUS÷SPY and tech÷financials explanation |
| Canada | BoC rate vs Fed, GoC yields, CPI with CPI-trim/median, unemployment vs US, USD/CAD |
| Method & disclaimer | Scoring rules, schedule, sources, limitations; US + Canada educational disclaimer |

## Setup

Already done for the MalikInvest GitHub account: the code lives in the public repo
`MalikInvest/malik-macro-dashboard`, the workflow refreshes the data on schedule, and the page code is
served by jsDelivr's free CDN straight from the repo (no GitHub Pages or server needed).

To publish on malikinvest.com:
1. *Pages → Add New* → add a **Custom HTML** block → paste the contents of `wordpress/embed-hosted.html`.
2. Optional logo: paste the URL of *Malik_Invest_Logo_Dark_Background.png* from your WordPress Media
   Library into `data-logo=""` (otherwise a text wordmark shows).
3. Choose a full-width page template → Publish.

To refresh by hand: *Actions → Update dashboard data → Run workflow*.
Changing the design or logic: edit `src/`, run `python tools/build_site.py`, commit. jsDelivr caches
`@main` for up to 12 hours; to push a change live at once, open
`https://purge.jsdelivr.net/gh/MalikInvest/malik-macro-dashboard@main/docs/assets/dashboard.js` (and `.css`).

### Two embed options
- `wordpress/embed-hosted.html` (**recommended**): a few lines; CSS/JS load from the repo via jsDelivr, so code
  updates deploy without touching WordPress.
- `wordpress/embed-inline.html` (in the zip): everything in one block; still reads the JSON from the repo.

### Troubleshooting
- **Blank page / "Loading…" forever:** a caching or optimization plugin (WP Rocket, Autoptimize,
  LiteSpeed, SiteGround Optimizer) is deferring or combining scripts. Exclude `dashboard.js`,
  `chart.umd.min.js` and `tradingview` from JS optimization/delay.
- **Scripts stripped on save:** only administrators can save `<script>` in Custom HTML. Security plugins
  that strip scripts need an exception for this page.
- **"Market data is temporarily unavailable":** the JSON URL is wrong (check the username/repo/branch in
  `data-src`), or the first workflow run hasn't finished yet.
- **A section is missing:** a source failed on the last run. The page hides empty blocks; the failed
  source is listed at the bottom of the Method section. The next scheduled run usually fixes it.
- **Scheduled runs stop after ~60 days:** GitHub pauses schedules in repos with no activity. The
  workflow's own data commits normally count. If you get the email, click *Enable workflow*.
- **Yahoo throttling:** if prices fail, the pipeline falls back to Stooq automatically.

## Run it yourself
```bash
pip install -r pipeline/requirements.txt
python pipeline/build_data.py          # live data → docs/data/dashboard.json
python pipeline/build_data.py --demo   # synthetic data → dashboard.demo.json (layout testing only)
python tools/build_site.py --logo <logo-url>
```
Open `preview/index.html` to see the layout with demo data.

## Tuning
- Series: `pipeline/config.py` (FRED ids, tickers, halal ETF list with benchmarks/fees/certifiers).
- Scoring thresholds, pillar weights, regime → sector mapping and all commentary rules:
  `pipeline/analysis.py`. Each threshold table reads as (value, score) pairs.
- Fed tone lexicon, speaker weights and feed list: `pipeline/fedwatch.py`.
- Look and layout: `src/dashboard.css`, `src/dashboard.js` (all classes prefixed `mb-d-`, scoped under `.mb-dash`).

## Data sources
FRED (St. Louis Fed) for BLS, BEA, Federal Reserve H.4.1/H.15, US Treasury, ICE BofA, Atlanta Fed and Chicago Fed
series · Yahoo Finance (Stooq fallback) for prices · CFTC Traders in Financial Futures · CNN Fear & Greed ·
Bank of Canada Valet · Statistics Canada WDS · TradingView widgets (calendar, ticker tape, heatmap).
Check each provider's terms for public display. FRED series carry their original source's copyright notes.
