(function () {
  "use strict";
  var ROOT = document.getElementById("mb-dash");
  if (!ROOT) return;
  var SRC = ROOT.getAttribute("data-src");
  var LOGO = ROOT.getAttribute("data-logo") || "";
  var REFRESH_MIN = 10;
  var C = { s1: "#1f5fd1", s2: "#e76624", s3: "#0a9bb5", grid: "#e7ebf4", axis: "#5b6788", ref: "#9aa6c3",
            green: "#0e7a46", red: "#b5180e", navy: "#0d1b3e" };
  var D = null, RANGE = 5, CHARTS = {}, CHART_DEFS = {}, LAZY = [], TV_DONE = {}, LAST_GEN = null;

  // ------------------------------------------------------------- helpers
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function num(v, nd) { if (v == null || isNaN(v)) return "—"; return Number(v).toLocaleString("en-US", { minimumFractionDigits: nd, maximumFractionDigits: nd }); }
  function sgn(v, nd) { if (v == null || isNaN(v)) return "—"; if (Math.abs(v) < 0.5 * Math.pow(10, -(nd || 0))) v = 0; return (v > 0 ? "+" : v < 0 ? "−" : "") + num(Math.abs(v), nd); }
  function S(k) { return D.series[k]; }
  function withUnit(v, nd, unit) {
    if (v == null || isNaN(v)) return "—";
    if (unit && unit.charAt(0) === "$") return (v < 0 ? "−" : "") + "$" + num(Math.abs(v), nd) + unit.slice(1);
    return num(v, nd) + (unit || "");
  }
  function cls(v, goodUp) { if (v == null || Math.abs(v) < 1e-9 || goodUp == null) return "mb-fl"; return (v > 0) === goodUp ? "mb-up" : "mb-dn"; }
  function arrow(v) { return v == null || Math.abs(v) < 1e-9 ? "■" : v > 0 ? "▲" : "▼"; }
  function heat(v, scale) {
    if (v == null) return '<span class="mb-d-heat">—</span>';
    var a = Math.min(Math.abs(v) / (scale || 10), 1) * 0.55 + 0.08;
    var bg = v >= 0 ? "rgba(14,122,70," + a.toFixed(2) + ")" : "rgba(181,24,14," + a.toFixed(2) + ")";
    var fg = a > 0.4 ? "#fff" : "#14213d";
    return '<span class="mb-d-heat" style="background:' + bg + ";color:" + fg + '">' + sgn(v, 1) + "%</span>";
  }
  function spark(arr, w, h, color) {
    arr = (arr || []).filter(function (x) { return x != null; });
    if (arr.length < 2) return "";
    w = w || 84; h = h || 24;
    var mn = Math.min.apply(null, arr), mx = Math.max.apply(null, arr), rg = mx - mn || 1;
    var pts = arr.map(function (v, i) { return (i / (arr.length - 1) * (w - 4) + 2).toFixed(1) + "," + (h - 3 - (v - mn) / rg * (h - 6)).toFixed(1); });
    var last = pts[pts.length - 1].split(",");
    return '<svg class="mb-d-spark" width="' + w + '" height="' + h + '" viewBox="0 0 ' + w + " " + h + '" aria-hidden="true"><polyline fill="none" stroke="' + (color || C.s1) + '" stroke-width="1.6" stroke-linejoin="round" points="' + pts.join(" ") + '"/><circle cx="' + last[0] + '" cy="' + last[1] + '" r="2.4" fill="' + (color || C.s1) + '"/></svg>';
  }
  function fmtDate(iso) { var d = new Date(iso + "T12:00:00Z"); return d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" }); }
  function isNew(key) { var r = (D.releases || []).filter(function (x) { return x.key === key; })[0]; return r && r.is_new; }

  // ------------------------------------------------------------- tiles
  // spec: [key, label, decimals, scale, unitSuffix, goodUp(true/false/null)]
  function tile(spec) {
    var s = S(spec[0]);
    if (!s) return "";
    var sc = spec[3] || 1, nd = spec[2], suf = spec[4] || "";
    var v = s.last * sc, ch = s.chg == null ? null : s.chg * sc;
    if (ch != null && Math.abs(ch) < 0.5 * Math.pow(10, -nd)) ch = 0;
    var c = cls(ch, spec[5]);
    var border = c === "mb-up" ? "up" : c === "mb-dn" ? "dn" : "fl";
    var pre = suf.charAt(0) === "$" ? "$" : "", post = pre ? suf.slice(1) : suf;
    return '<div class="mb-d-tile ' + border + '">' + (isNew(spec[0]) ? '<span class="mb-d-new">NEW</span>' : "") +
      '<div class="mb-d-tl">' + esc(spec[1] || s.label) + "</div>" +
      '<div class="mb-d-tv">' + (pre ? withUnit(v, nd, suf) : num(v, nd) + post) + "</div>" +
      '<div class="mb-d-tc ' + c + '">' + arrow(ch) + " " + sgn(ch, nd) + post + ' <span class="mb-fl" style="font-weight:500">vs prior</span></div>' +
      '<div class="mb-d-tp">' + esc(s.period) + "</div></div>";
  }
  function tiles(list) { return '<div class="mb-d-tiles">' + list.map(tile).join("") + "</div>"; }
  function read(title, items) {
    if (!items || !items.length) return "";
    return '<div class="mb-d-read"><h4>' + esc(title) + "</h4><ul>" + items.map(function (t) { return "<li>" + esc(t) + "</li>"; }).join("") + "</ul></div>";
  }

  // ------------------------------------------------------------- charts
  // def: {title, cap, unit, series:[{k|data, label, color, scale, type}], ref:[{y,label}], rebase:bool, tall:bool, nd}
  var chartSeq = 0;
  function chartCard(def) {
    var id = "mbc" + (++chartSeq);
    var ok = def.series.some(function (s) { return (s.data || (S(s.k) || {}).hist || []).length; });
    if (!ok) return "";
    CHART_DEFS[id] = def;
    var multi = def.series.length > 1;
    var leg = multi ? '<div class="mb-d-legend">' + def.series.map(function (s, i) {
      var col = s.color || [C.s1, C.s2, C.s3][i];
      return "<span><i style=\"background:" + col + '"></i>' + esc(s.label || (S(s.k) || {}).label) + "</span>";
    }).join("") + "</div>" : "";
    return '<div class="mb-d-card"><div class="mb-d-h3">' + esc(def.title) + '</div><p class="mb-d-cap">' + esc(def.cap || "") + "</p>" + leg +
      '<div class="mb-d-chart' + (def.tall ? " tall" : "") + '"><canvas id="' + id + '" role="img" aria-label="' + esc(def.title) + '"></canvas></div></div>';
  }
  function cutoff() { var d = new Date(); d.setFullYear(d.getFullYear() - RANGE); return d.toISOString().slice(0, 10); }
  function seriesData(s) {
    var raw = s.data || ((S(s.k) || {}).hist) || [];
    var sc = s.scale || 1, co = cutoff();
    return raw.filter(function (p) { return p[0] >= co && p[1] != null; }).map(function (p) { return [p[0], p[1] * sc]; });
  }
  function buildChart(id) {
    var def = CHART_DEFS[id], el = document.getElementById(id);
    if (!def || !el || typeof Chart === "undefined") return;
    if (CHARTS[id]) CHARTS[id].destroy();
    var raws = def.series.map(seriesData);
    var base = raws.reduce(function (a, b) { return b.length > a.length ? b : a; }, []);
    if (!base.length) return;
    // align every series to the densest series' dates (as-of join)
    var labels = base.map(function (p) { return p[0]; });
    var sets = def.series.map(function (s, i) {
      var r = raws[i], j = 0, last = null, out = [];
      labels.forEach(function (d) { while (j < r.length && r[j][0] <= d) { last = r[j][1]; j++; } out.push(r.length && r[0][0] <= d ? last : null); });
      if (def.rebase) { var f = out.filter(function (x) { return x != null; })[0]; if (f) out = out.map(function (x) { return x == null ? null : x / f * 100; }); }
      var col = s.color || [C.s1, C.s2, C.s3][i];
      if (s.type === "bar") {
        return { type: "bar", label: s.label || (S(s.k) || {}).label, data: out, backgroundColor: out.map(function (v) { return s.signColor ? (v >= 0 ? col : C.red) : col; }),
                 borderRadius: 3, borderSkipped: "start", barPercentage: 0.82, categoryPercentage: 0.9, order: 2 };
      }
      return { type: "line", label: s.label || (S(s.k) || {}).label, data: out, borderColor: col, backgroundColor: col, borderWidth: 2,
               pointRadius: 0, pointHoverRadius: 4, pointHoverBorderWidth: 2, pointHoverBorderColor: "#fff", tension: 0, spanGaps: true, order: 1 };
    });
    (def.ref || []).forEach(function (r) {
      sets.push({ type: "line", label: r.label, data: labels.map(function () { return r.y; }), borderColor: C.ref, borderWidth: 1, borderDash: [4, 4],
                  pointRadius: 0, pointHoverRadius: 0, isRef: true, order: 3 });
    });
    var unit = def.unit || "", nd = def.nd == null ? 1 : def.nd;
    var fmtV = function (v) { return withUnit(v, nd, unit); };
    CHARTS[id] = new Chart(el, {
      data: { labels: labels, datasets: sets },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: "#0d1b3e", titleFont: { family: "Montserrat", weight: "600", size: 12 }, bodyFont: { family: "Montserrat", size: 12 },
            padding: 10, boxPadding: 4, usePointStyle: true,
            filter: function (it) { return !it.dataset.isRef && it.raw != null; },
            callbacks: {
              title: function (items) { return items.length ? fmtDate(items[0].label) : ""; },
              label: function (it) { return " " + it.dataset.label + ": " + fmtV(it.raw); }
            }
          }
        },
        scales: {
          x: { grid: { display: false }, border: { color: C.grid },
               ticks: { color: C.axis, font: { family: "Montserrat", size: 11 }, maxRotation: 0, autoSkip: true, maxTicksLimit: 6,
                        callback: function (v) { var d = new Date(this.getLabelForValue(v) + "T12:00:00Z"); return d.toLocaleDateString("en-US", { month: "short", year: "2-digit" }); } } },
          y: { grid: { color: C.grid }, border: { display: false }, beginAtZero: !!def.zero,
               ticks: { color: C.axis, font: { family: "Montserrat", size: 11 }, maxTicksLimit: 6, callback: function (v) { return fmtV(v); } } }
        }
      }
    });
  }
  function observeCharts() {
    var ids = Object.keys(CHART_DEFS);
    if (!("IntersectionObserver" in window)) { ids.forEach(buildChart); return; }
    var io = new IntersectionObserver(function (ents) {
      ents.forEach(function (e) { if (e.isIntersecting) { buildChart(e.target.id); io.unobserve(e.target); } });
    }, { rootMargin: "300px" });
    ids.forEach(function (id) { var el = document.getElementById(id); if (el) io.observe(el); });
  }

  // ------------------------------------------------------------- TradingView (live, lazy)
  function tvBox(name, height) {
    return '<div class="mb-d-tv-wrap" data-tv="' + name + '" style="height:' + height + 'px"><div class="mb-d-loading" style="padding:30px">Loading live widget…</div></div>';
  }
  var TV = {
    calendar: ["embed-widget-events.js", { colorTheme: "light", isTransparent: false, width: "100%", height: "100%", locale: "en", importanceFilter: "0,1", countryFilter: "us,ca" }],
    heatmap: ["embed-widget-stock-heatmap.js", { exchanges: [], dataSource: "SPX500", grouping: "sector", blockSize: "market_cap_basic", blockColor: "change", locale: "en",
               symbolUrl: "", colorTheme: "light", hasTopBar: true, isDataSetEnabled: false, isZoomEnabled: true, hasSymbolTooltip: true, isMonoSize: false, width: "100%", height: "100%" }],
    tape: ["embed-widget-ticker-tape.js", { symbols: [
      { proName: "FOREXCOM:SPXUSD", title: "S&P 500" }, { proName: "FOREXCOM:NSXUSD", title: "Nasdaq 100" }, { proName: "AMEX:SPUS", title: "SPUS" },
      { proName: "NASDAQ:HLAL", title: "HLAL" }, { proName: "AMEX:SPSK", title: "SPSK" }, { proName: "TVC:US10Y", title: "US 10Y" },
      { proName: "TVC:DXY", title: "DXY" }, { proName: "FX_IDC:USDCAD", title: "USD/CAD" }, { proName: "TVC:GOLD", title: "Gold" }, { proName: "TVC:USOIL", title: "WTI" }],
      showSymbolLogo: true, isTransparent: false, displayMode: "adaptive", colorTheme: "light", locale: "en" }]
  };
  function mountTV(box) {
    var name = box.getAttribute("data-tv");
    if (TV_DONE[name + box.offsetTop]) return;
    TV_DONE[name + box.offsetTop] = 1;
    var cfg = TV[name];
    box.innerHTML = '<div class="tradingview-widget-container" style="height:100%;width:100%"><div class="tradingview-widget-container__widget" style="height:100%;width:100%"></div></div>';
    var sc = document.createElement("script");
    sc.src = "https://s3.tradingview.com/external-embedding/" + cfg[0];
    sc.async = true; sc.type = "text/javascript";
    sc.innerHTML = JSON.stringify(cfg[1]);
    box.firstChild.appendChild(sc);
  }
  function observeTV() {
    var boxes = ROOT.querySelectorAll("[data-tv]");
    if (!("IntersectionObserver" in window)) { boxes.forEach(mountTV); return; }
    var io = new IntersectionObserver(function (ents) { ents.forEach(function (e) { if (e.isIntersecting) { mountTV(e.target); io.unobserve(e.target); } }); }, { rootMargin: "200px" });
    boxes.forEach(function (b) { io.observe(b); });
  }

  // ------------------------------------------------------------- tables
  function perfTable(rows, opts) {
    opts = opts || {};
    if (!rows || !rows.length) return "";
    var cols = [["r1d", "1D", 3], ["r1w", "1W", 5], ["r1m", "1M", 8], ["r3m", "3M", 12], ["ytd", "YTD", 25], ["r12m", "12M", 30]];
    var h = '<div class="mb-d-tw"><table class="mb-d-tbl" data-sortable="1"><thead><tr><th>' + (opts.first || "Name") + "</th>" +
      cols.map(function (c) { return '<th class="sort" data-k="' + c[0] + '">' + c[1] + "</th>"; }).join("") +
      '<th class="sort" data-k="rs3m">RS 3M</th><th class="sort" data-k="vs200">vs 200d</th><th>Trend</th>' + (opts.extra ? "<th>" + opts.extra[0] + "</th>" : "") + "<th>6M</th></tr></thead><tbody>";
    rows.forEach(function (r) {
      var tp = r.trend === "Uptrend" ? "mb-pill-y" : r.trend === "Downtrend" ? "mb-pill-n" : "mb-pill-a";
      h += "<tr data-row='" + esc(JSON.stringify({ r1d: r.r1d, r1w: r.r1w, r1m: r.r1m, r3m: r.r3m, ytd: r.ytd, r12m: r.r12m, rs3m: r.rs3m, vs200: r.vs200 })) + "'>" +
        '<td class="l"><span class="nm">' + esc(r.name) + '</span> <span class="tk">' + esc(r.ticker.replace("^", "")) + "</span></td>" +
        cols.map(function (c) { return "<td>" + heat(r[c[0]], c[2]) + "</td>"; }).join("") +
        '<td class="' + cls(r.rs3m, true) + '">' + sgn(r.rs3m, 1) + '</td><td class="' + cls(r.vs200, true) + '">' + sgn(r.vs200, 1) + "%</td>" +
        '<td><span class="mb-pill ' + tp + '">' + esc(r.trend) + "</span></td>" +
        (opts.extra ? '<td class="l" style="font-size:12px;color:#5b6788">' + esc(r[opts.extra[1]] || "") + "</td>" : "") +
        "<td>" + spark(r.spark, 84, 24, (r.r6m || 0) >= 0 ? C.green : C.red) + "</td></tr>";
    });
    return h + "</tbody></table></div>";
  }
  function wireSorting() {
    ROOT.querySelectorAll("table[data-sortable] th.sort").forEach(function (th) {
      th.addEventListener("click", function () {
        var tb = th.closest("table").querySelector("tbody"), k = th.getAttribute("data-k");
        var dir = th.getAttribute("data-dir") === "desc" ? 1 : -1;
        th.setAttribute("data-dir", dir === -1 ? "desc" : "asc");
        Array.prototype.slice.call(tb.rows).sort(function (a, b) {
          var x = JSON.parse(a.getAttribute("data-row"))[k], y = JSON.parse(b.getAttribute("data-row"))[k];
          return ((x == null ? -1e9 : x) - (y == null ? -1e9 : y)) * dir;
        }).forEach(function (r) { tb.appendChild(r); });
      });
    });
  }

  // ------------------------------------------------------------- sections
  function sec(id, title, lede, inner) {
    return '<section class="mb-d-sec" id="mbs-' + id + '"><p class="mb-section">' + esc(title) + '</p><p class="mb-d-lede">' + esc(lede) + "</p>" + inner + "</section>";
  }
  function quadSVG(q) {
    var g = Math.max(-2, Math.min(2, q.growth || 0)), inf = Math.max(-2, Math.min(2, q.inflation || 0));
    var x = 20 + (g + 2) / 4 * 240, y = 20 + (2 - inf) / 4 * 200;
    function cell(x0, y0, lab, key) {
      var on = q.key === key;
      return '<rect x="' + x0 + '" y="' + y0 + '" width="120" height="100" fill="' + (on ? "#e6fbff" : "#f7f9fc") + '" stroke="#d0d6e8"/>' +
        '<text x="' + (x0 + 60) + '" y="' + (y0 + 54) + '" text-anchor="middle" font-size="11.5" font-weight="' + (on ? 700 : 600) + '" fill="' + (on ? "#0d1b3e" : "#7b86a6") + '">' + lab + "</text>";
    }
    return '<svg class="mb-d-quad" viewBox="0 0 280 262" width="100%" style="max-width:340px;display:block;margin:4px auto 0" role="img" aria-label="Growth-inflation regime: ' + esc(q.label) + '">' +
      cell(20, 20, "Stagflation", "stagflation") + cell(140, 20, "Reflation", "reflation") + cell(20, 120, "Slowdown", "slowdown") + cell(140, 120, "Goldilocks", "goldilocks") +
      '<text x="140" y="240" text-anchor="middle" font-size="10.5" fill="#5b6788">Growth →  (weaker | stronger)</text>' +
      '<text x="10" y="120" text-anchor="middle" font-size="10.5" fill="#5b6788" transform="rotate(-90 10 120)">Inflation pressure →</text>' +
      '<circle cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="9" fill="#1f5fd1" stroke="#fff" stroke-width="3"/></svg>';
  }
  function pillarRows(P) {
    var order = ["growth", "inflation", "liquidity", "credit", "breadth", "sentiment"];
    return order.filter(function (k) { return P[k] && P[k].score != null; }).map(function (k) {
      var p = P[k], impact = k === "inflation" ? -p.score : p.score;
      var w = Math.abs(impact) / 2 * 50, left = impact >= 0 ? 50 : 50 - w;
      var col = impact > 0.25 ? C.green : impact < -0.25 ? C.red : "#9aa6c3";
      var lab = impact > 0.25 ? "Supportive" : impact < -0.25 ? "Headwind" : "Neutral";
      var tbl = '<table class="mb-d-tbl" style="font-size:12px"><thead><tr><th>Input</th><th>Reading</th><th>Score</th></tr></thead><tbody>' +
        p.inputs.map(function (i) { return '<tr><td class="l">' + esc(i.name) + "</td><td>" + esc(i.value) + '</td><td class="' + cls(k === "inflation" ? -i.score : i.score, true) + '">' + sgn(i.score, 1) + "</td></tr>"; }).join("") + "</tbody></table>";
      return '<div class="mb-d-prow"><div><b>' + esc(p.name) + '</b><br><span style="font-size:11px;color:' + col + ';font-weight:600">' + lab + "</span></div>" +
        '<div class="mb-d-pbar" title="' + esc(p.name) + '"><i style="left:' + left + "%;width:" + Math.max(w, 1) + "%;background:" + col + '"></i></div>' +
        '<div class="mb-d-pv ' + (impact > 0.25 ? "mb-up" : impact < -0.25 ? "mb-dn" : "mb-fl") + '">' + sgn(impact, 1) + "</div></div>" +
        '<details class="mb-d-dt" style="margin:-2px 0 6px"><summary>' + p.n + " inputs · weight " + Math.round(p.weight * 100) + "%" + (k === "inflation" ? " · hotter = headwind" : "") + "</summary>" + tbl + "</details>";
    }).join("");
  }

  function render() {
    chartSeq = 0; CHART_DEFS = {}; Object.keys(CHARTS).forEach(function (k) { CHARTS[k].destroy(); }); CHARTS = {}; TV_DONE = {};
    var A = D.analysis, M = D.markets, B = D.breadth, P = D.positioning, meta = D.meta;
    var newRel = (D.releases || []).filter(function (r) { return r.is_new; });
    var h = "";
    // hero
    h += '<div class="mb-d-hero"><div class="mb-d-brand">' + (LOGO ? '<img src="' + esc(LOGO) + '" alt="Malik Invest">' : '<div class="mb-d-word"><b>MALIK</b> <span>INVEST</span></div>') + "</div>" +
      '<span class="mb-d-tag">Equity Strategist Dashboard</span><div class="mb-d-title">Macro, Liquidity &amp; Markets Monitor</div>' +
      '<div class="mb-d-sub">Economy, inflation, liquidity, credit, sector leadership, market breadth, positioning and halal ETFs — scored and interpreted for equity investors. Refreshes automatically after every major release.</div>' +
      '<div class="mb-d-meta"><span><span class="mb-d-dot"></span>Updated <strong>' + esc(meta.generated_et) + "</strong></span><span>Stance <strong>" + esc(A.stance) + " · " + num(A.score100, 0) + "/100</strong></span><span>Regime <strong>" + esc(A.quadrant.label) + "</strong></span></div></div>";
    if (meta.demo) h += '<div class="mb-d-demo">⚠ SAMPLE DATA — layout preview only. Numbers are synthetic until the data pipeline is connected (see README). Do not publish this state.</div>';
    if (newRel.length) h += '<div class="mb-d-newbar"><b>New data:</b> ' + newRel.map(function (r) { return esc(r.name) + " " + esc(r.period) + " " + num(r.last, 1) + esc(r.unit); }).join(" · ") + "</div>";
    h += '<div class="mb-d-tv-wrap" data-tv="tape" style="height:46px;border-radius:0;border-left:0;border-right:0"></div>';
    var nav = [["summary", "Strategist view"], ["releases", "Data releases"], ["inflation", "Inflation"], ["labour", "Labour"], ["growth", "Growth"], ["rates", "Fed & rates"], ["fed", "Fed watch"],
      ["liquidity", "Liquidity"], ["fiscal", "Fiscal & trade"], ["credit", "Credit"], ["equities", "Equities & sectors"], ["breadth", "Breadth"], ["positioning", "Positioning"], ["halal", "Halal ETFs"], ["canada", "Canada"], ["method", "Method"]];
    h += '<nav class="mb-d-nav">' + nav.map(function (n) { return '<a href="#mbs-' + n[0] + '">' + n[1] + "</a>"; }).join("") + "</nav>";
    h += '<div class="mb-d-body">';
    h += '<div class="mb-d-range"><span>Chart range</span>' + [1, 3, 5, 10].map(function (y) { return '<button type="button" data-range="' + y + '" class="' + (y === RANGE ? "on" : "") + '">' + y + "Y</button>"; }).join("") + "</div>";

    // ---- strategist summary
    var risksH = A.risks.map(function (r) {
      var p = r.level === "high" ? '<span class="mb-pill mb-pill-n">High</span>' : r.level === "med" ? '<span class="mb-pill mb-pill-a">Watch</span>' : '<span class="mb-pill mb-pill-y">Clear</span>';
      return '<div class="mb-d-risk">' + p + "<div>" + esc(r.text) + "</div></div>";
    }).join("");
    var marker = Math.max(0, Math.min(100, A.score100 || 50));
    h += sec("summary", "Strategist view", "Six pillars scored −2 to +2 from the latest data, combined into one equity-backdrop score. Rewritten automatically after every release.",
      '<div class="mb-d-sumgrid"><div class="mb-d-card"><div class="mb-d-stance">Equity backdrop score</div><div class="mb-d-score"><b>' + num(A.score100, 0) + "</b><span>" + esc(A.stance) + "</span></div>" +
      '<div class="mb-d-meter"><i style="left:calc(' + marker + '% - 2px)"></i></div><div class="mb-d-mscale"><span>Defensive</span><span>Neutral</span><span>Constructive</span></div>' +
      '<div class="mb-d-pillars" style="margin-top:14px">' + pillarRows(A.pillars) + "</div></div>" +
      '<div class="mb-d-card"><p class="mb-d-headline">' + esc(A.headline) + '</p><div class="mb-d-sum"><ul>' + A.summary.map(function (s) { return "<li>" + esc(s) + "</li>"; }).join("") + "</ul></div>" +
      '<div class="mb-d-grid mb-d-g2" style="margin-top:12px;gap:10px"><div>' + quadSVG(A.quadrant) + '</div><div><div class="mb-d-h3" style="margin-bottom:4px">Risk monitor</div>' + risksH + "</div></div></div></div>" +
      '<div class="mb-d-card" style="margin-top:14px"><div class="mb-d-h3">Sector scorecard &amp; model tilt</div><p class="mb-d-cap">Ranks the 11 S&amp;P sectors on 3m and 1m relative strength, trend, internal breadth and fit with the current regime. Educational model only.</p>' +
      '<div class="mb-d-tw"><table class="mb-d-tbl"><thead><tr><th>#</th><th style="text-align:left">Sector</th><th>Tilt</th><th>Score</th><th>RS 3M</th><th>% &gt; 200d</th><th>Trend</th><th>Regime fit</th><th>Halal relevance</th></tr></thead><tbody>' +
      A.sector_ranking.map(function (r) {
        var tp = r.tilt === "Overweight" ? "mb-pill-y" : r.tilt === "Underweight" ? "mb-pill-n" : "mb-pill-b";
        return "<tr><td>" + r.rank + '</td><td class="l"><span class="nm">' + esc(r.name) + '</span> <span class="tk">' + r.ticker + '</span></td><td><span class="mb-pill ' + tp + '">' + r.tilt + "</span></td><td>" + sgn(r.score, 2) +
          '</td><td class="' + cls(r.rs3m, true) + '">' + sgn(r.rs3m, 1) + "</td><td>" + (r.breadth200 == null ? "—" : num(r.breadth200, 0) + "%") + "</td><td>" + esc(r.trend) + "</td><td>" +
          (r.regime_fit > 0 ? "Favoured" : r.regime_fit < 0 ? "Unfavoured" : "—") + '</td><td class="l" style="font-size:12px;color:#5b6788">' + esc(r.halal_note) + "</td></tr>";
      }).join("") + "</tbody></table></div></div>");

    // ---- releases
    var rel = (D.releases || []).map(function (r) {
      return "<tr><td class=\"l\"><span class=\"nm\">" + esc(r.name) + "</span>" + (r.is_new ? '<span class="mb-d-new">NEW</span>' : "") + '<br><span class="tk">' + esc(r.cat) + "</span></td><td>" + esc(r.period) +
        "</td><td><b>" + withUnit(r.last, r.nd, r.unit) + "</b></td><td>" + withUnit(r.prev, r.nd, r.unit) + (r.prev_label === "yr ago" ? ' <span class="tk">yr ago</span>' : "") + '</td><td class="mb-' + (r.tone === "pos" ? "up" : r.tone === "neg" ? "dn" : "fl") + '">' + sgn(r.chg, r.nd === 0 ? 0 : Math.max(r.nd, 2)) + esc(r.unit === "%" ? "pp" : r.unit.replace("$", "")) +
        "</td><td>" + spark(r.spark, 84, 24, C.s1) + '</td><td><span class="mb-pill ' + (r.tone === "pos" ? "mb-pill-y" : r.tone === "neg" ? "mb-pill-n" : "mb-pill-b") + '">' + esc(r.signal) + "</span></td></tr>";
    }).join("");
    h += sec("releases", "Data releases", "Latest print for every market-moving release. NEW flags data that landed in the past 72 hours; signal colour shows the read-through for equities (green = supportive).",
      '<div class="mb-d-tw"><table class="mb-d-tbl"><thead><tr><th>Indicator</th><th>Period</th><th>Latest</th><th>Prior</th><th>Change</th><th>2-year trend</th><th>Signal</th></tr></thead><tbody>' + rel + "</tbody></table></div>" +
      '<div class="mb-d-card" style="margin-top:14px"><div class="mb-d-h3">Economic calendar — US &amp; Canada (live)</div><p class="mb-d-cap">Upcoming releases with consensus forecasts and actuals as they print.</p>' + tvBox("calendar", 520) + "</div>");

    // ---- inflation
    h += sec("inflation", "Inflation", "Headline, core and sticky measures, short-run momentum and expectations. The Fed targets 2% core PCE.",
      tiles([["cpi_yoy", "CPI y/y", 1, 1, "%", false], ["core_cpi_yoy", "Core CPI y/y", 1, 1, "%", false], ["core_cpi_3m", "Core CPI 3m annualised", 1, 1, "%", false],
             ["core_pce_yoy", "Core PCE y/y", 2, 1, "%", false], ["services_cpi_yoy", "Services ex-energy y/y", 1, 1, "%", false], ["sticky_cpi", "Sticky CPI y/y", 1, 1, "%", false],
             ["ppi_yoy", "PPI y/y", 1, 1, "%", false], ["be5", "5y breakeven", 2, 1, "%", false], ["mich_infl", "Consumer 1y expectations", 1, 1, "%", false]]) +
      read("Strategist read — inflation", A.sections.inflation) +
      '<div class="mb-d-grid mb-d-g2">' +
      chartCard({ title: "Headline vs core inflation", cap: "Year-over-year %, dashed line = 2% target", unit: "%", series: [{ k: "cpi_yoy", label: "CPI" }, { k: "core_cpi_yoy", label: "Core CPI" }, { k: "core_pce_yoy", label: "Core PCE" }], ref: [{ y: 2, label: "2% target" }] }) +
      chartCard({ title: "Core CPI momentum", cap: "3-month annualised vs year-over-year — when 3m runs above y/y, inflation is re-accelerating", unit: "%", series: [{ k: "core_cpi_3m", label: "3m annualised" }, { k: "core_cpi_yoy", label: "y/y" }], ref: [{ y: 2, label: "2%" }] }) +
      chartCard({ title: "Inflation expectations", cap: "Market-implied (breakevens) and consumer survey, %", unit: "%", nd: 2, series: [{ k: "be5", label: "5y breakeven" }, { k: "be5y5y", label: "5y5y forward" }, { k: "mich_infl", label: "UMich 1y" }] }) +
      chartCard({ title: "Services vs goods pressure", cap: "Services ex-energy CPI vs PPI final demand, y/y %", unit: "%", series: [{ k: "services_cpi_yoy", label: "Services ex-energy" }, { k: "ppi_yoy", label: "PPI final demand" }] }) +
      "</div>");

    // ---- labour
    h += sec("labour", "Labour market", "Employment is the swing factor for consumer earnings and the Fed's reaction function.",
      tiles([["unrate", "Unemployment rate", 1, 1, "%", false], ["nfp_chg", "Payrolls (m/m)", 0, 1, "k", true], ["nfp_3m", "Payrolls 3m avg", 0, 1, "k", true],
             ["claims_4w", "Initial claims 4wk", 0, 0.001, "k", false], ["jolts", "Job openings", 2, 0.001, "m", true], ["quits", "Quits rate", 1, 1, "%", null],
             ["ahe_yoy", "Wages y/y", 1, 1, "%", null], ["sahm", "Sahm rule", 2, 1, "", false], ["prime_epop", "Prime-age employment", 1, 1, "%", true]]) +
      read("Strategist read — labour", A.sections.labour) +
      '<div class="mb-d-grid mb-d-g2">' +
      chartCard({ title: "Nonfarm payrolls", cap: "Monthly change (bars) and 3-month average (line), thousands", unit: "k", nd: 0, zero: true, series: [{ k: "nfp_chg", label: "Monthly change", type: "bar", color: "#8fb0ec", signColor: true }, { k: "nfp_3m", label: "3m average", color: C.s1 }] }) +
      chartCard({ title: "Unemployment", cap: "Headline U-3 and broad U-6 rates, %", unit: "%", series: [{ k: "unrate", label: "U-3" }, { k: "u6", label: "U-6" }] }) +
      chartCard({ title: "Initial jobless claims", cap: "4-week average, thousands — the most timely read on layoffs", unit: "k", nd: 0, series: [{ k: "claims_4w", label: "Claims 4wk avg", scale: 0.001 }] }) +
      chartCard({ title: "Wages vs core inflation", cap: "Average hourly earnings y/y vs core CPI y/y — the gap is real wage growth", unit: "%", series: [{ k: "ahe_yoy", label: "Wages y/y" }, { k: "core_cpi_yoy", label: "Core CPI y/y" }] }) +
      "</div>");

    // ---- growth
    h += sec("growth", "Growth & activity", "Real-time nowcasts and hard data on the consumer, industry and investment.",
      tiles([["gdpnow", "GDPNow (current qtr)", 1, 1, "%", true], ["gdp", "Real GDP (last qtr)", 1, 1, "%", true], ["real_retail_yoy", "Real retail sales y/y", 1, 1, "%", true],
             ["retail_mom", "Retail sales m/m", 1, 1, "%", true], ["indpro_yoy", "Industrial prod. y/y", 1, 1, "%", true], ["cfnai", "CFNAI", 2, 1, "", true],
             ["umcsent", "Consumer sentiment", 1, 1, "", true], ["houst", "Housing starts", 0, 1, "k", true], ["core_capex_yoy", "Core capex orders y/y", 1, 1, "%", true]]) +
      read("Strategist read — growth", A.sections.growth) +
      '<div class="mb-d-grid mb-d-g2">' +
      chartCard({ title: "Real GDP growth", cap: "Quarter-on-quarter, seasonally adjusted annual rate, %", unit: "%", zero: true, series: [{ k: "gdp", label: "Real GDP", type: "bar", color: C.s1, signColor: true }] }) +
      chartCard({ title: "Atlanta Fed GDPNow", cap: "Real-time estimate of current-quarter GDP, %", unit: "%", series: [{ k: "gdpnow", label: "GDPNow" }] }) +
      chartCard({ title: "Consumer & industry", cap: "Real retail sales and industrial production, y/y %", unit: "%", series: [{ k: "real_retail_yoy", label: "Real retail sales" }, { k: "indpro_yoy", label: "Industrial production" }], ref: [{ y: 0, label: "0" }] }) +
      chartCard({ title: "Business investment", cap: "Core capital-goods orders (ex-defence, ex-aircraft), y/y %", unit: "%", series: [{ k: "core_capex_yoy", label: "Core capex orders" }], ref: [{ y: 0, label: "0" }] }) +
      "</div>");

    // ---- rates
    h += sec("rates", "Fed & rates", "Policy stance, the Treasury curve and real yields — the discount rate for every equity valuation.",
      tiles([["ff_upper", "Fed funds (upper)", 2, 1, "%", null], ["t2", "2y Treasury", 2, 1, "%", null], ["t10", "10y Treasury", 2, 1, "%", false],
             ["t30", "30y Treasury", 2, 1, "%", null], ["c2s10s", "2s10s curve", 0, 100, "bp", null], ["c3m10", "3m10y curve", 0, 100, "bp", null],
             ["real10", "10y real yield", 2, 1, "%", false], ["term_prem", "10y term premium", 2, 1, "%", false], ["real_policy", "Real fed funds", 2, 1, "%", false], ["mortgage", "30y mortgage", 2, 1, "%", false]]) +
      read("Strategist read — Fed & rates", A.sections.rates) +
      '<div class="mb-d-grid mb-d-g2">' +
      chartCard({ title: "Policy rate vs Treasury yields", cap: "Fed funds upper bound, 2y and 10y yields, %", unit: "%", nd: 2, series: [{ k: "ff_upper", label: "Fed funds (upper)" }, { k: "t2", label: "2y" }, { k: "t10", label: "10y" }] }) +
      chartCard({ title: "Yield curve", cap: "10y minus 2y and 10y minus 3m, basis points. Below zero = inverted", unit: "bp", nd: 0, series: [{ k: "c2s10s", label: "2s10s", scale: 100 }, { k: "c3m10", label: "3m10y", scale: 100 }], ref: [{ y: 0, label: "0" }] }) +
      chartCard({ title: "Real yield & term premium", cap: "10y TIPS yield and Kim-Wright 10y term premium, %", unit: "%", nd: 2, series: [{ k: "real10", label: "10y real yield" }, { k: "term_prem", label: "Term premium" }] }) +
      chartCard({ title: "Real policy rate", cap: "Effective fed funds minus core PCE inflation, % — above ~1% is restrictive", unit: "%", nd: 2, series: [{ k: "real_policy", label: "Real fed funds" }], ref: [{ y: 1, label: "≈neutral" }] }) +
      "</div>");


    // ---- Fed watch
    var F = D.fed;
    if (F) {
      var tonePill = function (t) {
        var c = /hawk/i.test(t) ? "mb-pill-n" : /dov/i.test(t) ? "mb-pill-y" : t === "Balanced" ? "mb-pill-b" : "mb-pill-a";
        return '<span class="mb-pill ' + c + '">' + esc(t) + "</span>";
      };
      var ft = function (lab, v, sub, tone) { return '<div class="mb-d-tile ' + tone + '"><div class="mb-d-tl">' + lab + '</div><div class="mb-d-tv">' + v + '</div><div class="mb-d-tp">' + sub + "</div></div>"; };
      var chair = (F.speeches || []).filter(function (x) { return x.role === "Chair" && x.score != null && x.tone !== "No policy signal"; })[0];
      var toneCls = function (v) { return v == null ? "fl" : v > 0.12 ? "dn" : v < -0.12 ? "up" : "fl"; };
      var phr = function (arr) { return (arr || []).map(function (p) { return esc(p[0]) + (p[1] > 1 ? " ×" + p[1] : ""); }).join(", "); };
      var rowOf = function (x) {
        var who = x.bank === "Board" ? x.role : x.bank + " Fed";
        return '<tr><td>' + esc(x.date.slice(5)) + '</td><td class="l"><span class="nm">' + esc(x.speaker) + '</span><br><span class="tk">' + esc(who) + (x.voter ? " · voter" : "") + "</span></td>" +
          '<td class="l" style="min-width:220px"><a href="' + esc(x.url) + '" target="_blank" rel="noopener">' + esc(x.title) + "</a></td><td>" + tonePill(x.tone) + "</td><td>" + (x.score == null ? "—" : sgn(x.score, 2)) +
          '</td><td class="l" style="font-size:11.5px;color:#5b6788;min-width:220px">' + (x.hawk_top && x.hawk_top.length ? "<b style=\"color:#b5180e\">H:</b> " + phr(x.hawk_top) : "") +
          (x.dove_top && x.dove_top.length ? (x.hawk_top && x.hawk_top.length ? "<br>" : "") + "<b style=\"color:#0e7a46\">D:</b> " + phr(x.dove_top) : "") + "</td></tr>";
      };
      var isPol = function (x) { return x.tone !== "No policy signal" && x.tone !== "Not scored"; };
      var thead = '<thead><tr><th>Date</th><th style="text-align:left">Speaker</th><th style="text-align:left">Speech</th><th>Tone</th><th>Score</th><th style="text-align:left">Key phrases</th></tr></thead>';
      var pol = (F.speeches || []).filter(isPol), other = (F.speeches || []).filter(function (x) { return !isPol(x); });
      var rows = pol.length ? '<div class="mb-d-tw"><table class="mb-d-tbl">' + thead + "<tbody>" + pol.map(rowOf).join("") + "</tbody></table></div>" : '<p class="mb-d-cap">No policy-focused Fed speeches in the window.</p>';
      if (other.length) rows += '<details class="mb-d-dt"><summary>Show ' + other.length + " other appearances (welcome remarks, supervision, payments — no policy signal)</summary>" +
        '<div class="mb-d-tw" style="margin-top:8px"><table class="mb-d-tbl">' + thead + "<tbody>" + other.map(rowOf).join("") + "</tbody></table></div></details>";
      h += sec("fed", "Fed watch — speeches & tone", "Every recent speech by the Chair, Governors and Reserve Bank presidents, scored hawkish or dovish from its text. Upcoming Fed speakers appear in the live calendar above.",
        '<div class="mb-d-tiles">' + ft("Fed tone index (30d)", sgn(F.index, 2), esc(F.label) + " · −1 dovish … +1 hawkish", toneCls(F.index)) +
        ft("Change vs 2 weeks ago", sgn(F.change_2w, 2), F.change_2w == null ? "—" : F.change_2w > 0 ? "more hawkish" : F.change_2w < 0 ? "more dovish" : "unchanged", toneCls(F.change_2w)) +
        ft("Speeches scored", (F.n_scored || 0) + " / " + (F.n_speeches || 0), "last " + F.window_days + " days", "fl") +
        (chair ? ft("Chair " + esc(chair.speaker), esc(chair.tone), esc(chair.date), toneCls(chair.score)) : "") +
        (F.fomc ? ft("Latest FOMC statement", esc(F.fomc.tone), esc(F.fomc.date), toneCls(F.fomc.score)) : "") +
        ft("FOMC voting presidents (this year)", (F.voters || []).length, esc((F.voters || []).join(", ")), "fl") + "</div>" +
        read("Strategist read — Fed communication", A.sections.fed) +
        rows +
        '<p class="mb-d-cap" style="margin-top:8px">Tone is scored automatically from hawkish and dovish phrases in each speech (e.g. “inflation remains elevated” vs “downside risks to employment”), with negations ignored. Chair and Vice Chair speeches carry more weight, recent speeches more than older ones. It is a guide, not a reading of intent — follow the links for the full text.</p>');
    }

    // ---- liquidity
    var spxData = (M.spx_hist || []);
    h += sec("liquidity", "Liquidity", "Fed balance sheet, Treasury cash, reverse repo, reserves and financial conditions — the plumbing behind asset prices.",
      tiles([["net_liq", "Net liquidity", 2, 0.001, "$tn", true], ["fed_bs", "Fed balance sheet", 2, 0.000001, "$tn", true], ["reserves", "Bank reserves", 2, 0.000001, "$tn", true],
             ["tga", "Treasury General Acct", 0, 0.001, "$bn", false], ["rrp", "Reverse repo", 0, 1, "$bn", null], ["m2_yoy", "M2 y/y", 1, 1, "%", true],
             ["nfci", "Financial conditions (NFCI)", 2, 1, "", false], ["usd_broad", "Broad dollar", 1, 1, "", false], ["sofr_iorb", "SOFR − IORB", 0, 1, "bp", false]]) +
      read("Strategist read — liquidity", A.sections.liquidity) +
      '<div class="mb-d-grid mb-d-g2">' +
      chartCard({ title: "Net liquidity vs S&P 500", cap: "Both rebased to 100 at the start of the range. Net liquidity = Fed balance sheet − TGA − reverse repo", unit: "", nd: 1, rebase: true, series: [{ k: "net_liq", label: "Net liquidity" }, { data: spxData, label: "S&P 500" }] }) +
      chartCard({ title: "Liquidity drains", cap: "Treasury General Account and overnight reverse repo, $bn — rises drain reserves", unit: "$bn", nd: 0, series: [{ k: "tga", label: "TGA", scale: 0.001 }, { k: "rrp", label: "ON RRP" }] }) +
      chartCard({ title: "Bank reserves", cap: "Reserve balances at the Fed, $tn", unit: "$tn", nd: 2, series: [{ k: "reserves", label: "Reserves", scale: 0.000001 }] }) +
      chartCard({ title: "Financial conditions", cap: "Chicago Fed NFCI — below zero = looser than average", unit: "", nd: 2, series: [{ k: "nfci", label: "NFCI" }], ref: [{ y: 0, label: "Average" }] }) +
      "</div>");


    // ---- fiscal & trade
    if (S("budget") || S("trade_bal")) {
      var fy = S("budget_fytd"), bm = S("budget");
      var mt = function (lab, v, sub, tone) { return '<div class="mb-d-tile ' + tone + '"><div class="mb-d-tl">' + lab + '</div><div class="mb-d-tv">' + v + '</div><div class="mb-d-tp">' + sub + "</div></div>"; };
      var bn = function (v, nd) { return withUnit(v, nd == null ? 0 : nd, "$bn"); };
      h += sec("fiscal", "Fiscal & trade", "The federal budget (Monthly Treasury Statement) and the US trade balance (Census/BEA), in dollars and as a share of GDP.",
        '<div class="mb-d-tiles">' +
        (S("budget_12m") ? mt("Budget balance, last 12m", bn(S("budget_12m").last), esc(S("budget_12m").period), S("budget_12m").last < 0 ? "dn" : "up") : "") +
        (S("budget_gdp") ? mt("Deficit / surplus, % GDP", sgn(S("budget_gdp").last, 1) + "%", "rolling 12 months", S("budget_gdp").last < -5 ? "dn" : "fl") : "") +
        (fy ? mt("Fiscal year " + fy.fy + " to date", bn(fy.last), fy.months + " months · same point last FY " + bn(fy.yr_ago), fy.last < (fy.yr_ago || 0) ? "dn" : "up") : "") +
        (bm ? mt("Budget balance — " + esc(bm.period), bn(bm.last / 1000), "same month last year " + bn(bm.yr_ago / 1000), "fl") + "" : "") +
        tile(["interest_gdp", "Interest outlays, % GDP", 1, 1, "%", false]) + tile(["debt_gdp", "Federal debt, % GDP", 0, 1, "%", false]) +
        tile(["trade_bal", "Trade balance (month)", 1, 0.001, "$bn", true]) +
        (S("trade_12m") ? mt("Trade balance, last 12m", bn(S("trade_12m").last), sgn(S("trade_gdp") ? S("trade_gdp").last : null, 1) + "% of GDP", "fl") : "") +
        tile(["exports_yoy", "Exports y/y", 1, 1, "%", true]) + tile(["imports_yoy", "Imports y/y", 1, 1, "%", null]) + "</div>" +
        read("Strategist read — fiscal & trade", A.sections.fiscal) +
        '<div class="mb-d-grid mb-d-g2">' +
        chartCard({ title: "Federal budget balance, % of GDP", cap: "Rolling 12-month surplus (+) or deficit (−) as a share of nominal GDP", unit: "%", nd: 1, series: [{ k: "budget_gdp", label: "Budget balance % GDP" }], ref: [{ y: 0, label: "Balanced" }] }) +
        chartCard({ title: "Monthly budget balance", cap: "$bn, not seasonally adjusted — April and some quarter-end months show tax-receipt surpluses", unit: "$bn", nd: 0, zero: true, series: [{ k: "budget", label: "Monthly balance", type: "bar", scale: 0.001, color: C.s1, signColor: true }] }) +
        chartCard({ title: "Trade balance", cap: "Goods & services, monthly, $bn", unit: "$bn", nd: 1, zero: true, series: [{ k: "trade_bal", label: "Trade balance", type: "bar", scale: 0.001, color: C.s1, signColor: true }] }) +
        chartCard({ title: "Exports vs imports", cap: "Year-over-year % change", unit: "%", series: [{ k: "exports_yoy", label: "Exports" }, { k: "imports_yoy", label: "Imports" }], ref: [{ y: 0, label: "0" }] }) +
        chartCard({ title: "Cost of the debt", cap: "Federal interest payments as a % of GDP", unit: "%", nd: 1, series: [{ k: "interest_gdp", label: "Interest % GDP" }] }) +
        chartCard({ title: "Federal debt", cap: "Total public debt as a % of GDP", unit: "%", nd: 0, series: [{ k: "debt_gdp", label: "Debt % GDP" }] }) +
        "</div>");
    }

    // ---- credit
    h += sec("credit", "Credit & stress", "Credit spreads usually lead equities at turning points; stress indices capture funding and volatility strain.",
      tiles([["hy_oas", "High-yield spread", 0, 100, "bp", false], ["ig_oas", "Inv.-grade spread", 0, 100, "bp", false], ["stlfsi", "St. Louis Fed stress", 2, 1, "", false], ["sloos", "Banks tightening C&I", 1, 1, "%", false]]) +
      read("Strategist read — credit", A.sections.credit) +
      '<div class="mb-d-grid mb-d-g2">' +
      chartCard({ title: "Corporate credit spreads", cap: "ICE BofA option-adjusted spreads, basis points", unit: "bp", nd: 0, series: [{ k: "hy_oas", label: "High yield", scale: 100 }, { k: "ig_oas", label: "Investment grade", scale: 100 }] }) +
      chartCard({ title: "Financial stress", cap: "St. Louis Fed Financial Stress Index — zero = normal", unit: "", nd: 2, series: [{ k: "stlfsi", label: "Stress index" }], ref: [{ y: 0, label: "Normal" }] }) +
      "</div>");

    // ---- equities
    h += sec("equities", "Equities & sectors", "Index and sector performance, relative strength vs the S&P 500, factor leadership and a live heatmap. Tap a column header to sort.",
      '<div class="mb-d-h3" style="margin-bottom:6px">Major indices</div>' + perfTable(M.indices, { first: "Index" }) +
      '<div class="mb-d-h3" style="margin:16px 0 6px">S&amp;P 500 sectors (SPDR ETFs)</div>' + perfTable(M.sectors, { first: "Sector", extra: ["Halal relevance", "halal_note"] }) +
      '<div class="mb-d-h3" style="margin:16px 0 6px">Factor leadership</div><p class="mb-d-cap">Style ETFs used as analytics only — not Shariah-screened.</p>' + perfTable(M.factors, { first: "Factor" }) +
      '<div class="mb-d-grid mb-d-g2" style="margin-top:14px">' +
      chartCard({ title: "S&P 500 trend", cap: "Index level and 200-day moving average", unit: "", nd: 0, series: [{ data: M.spx_hist || [], label: "S&P 500" }, { data: M.spx_ma200 || [], label: "200-day average" }] }) +
      chartCard({ title: "Leadership ratios", cap: "Rebased to 100. Rising = numerator outperforming", unit: "", nd: 1, rebase: true, series: [{ data: M.ratios.xlk_xlf, label: "Tech / Financials" }, { data: M.ratios.rsp_spy, label: "Equal / Cap weight" }, { data: M.ratios.xly_xlp, label: "Discretionary / Staples" }] }) +
      "</div>" +
      '<div class="mb-d-card" style="margin-top:14px"><div class="mb-d-h3">S&amp;P 500 heatmap (live)</div><p class="mb-d-cap">Today\'s move by stock, sized by market cap, grouped by sector.</p>' + tvBox("heatmap", 520) + "</div>");

    // ---- breadth
    if (B) {
      var bt = function (lab, v, sub, good) { return '<div class="mb-d-tile ' + (good == null ? "fl" : good ? "up" : "dn") + '"><div class="mb-d-tl">' + lab + '</div><div class="mb-d-tv">' + v + '</div><div class="mb-d-tp">' + sub + "</div></div>"; };
      h += sec("breadth", "Breadth & market depth", "How many stocks are participating. Narrow rallies are fragile; broad ones tend to persist. Based on " + B.n + " current S&P 500 members.",
        '<div class="mb-d-tiles">' + bt("% above 200-day", num(B.above200, 0) + "%", "1m ago " + num(B.above200_1m_ago, 0) + "%", B.above200 >= 50) +
        bt("% above 50-day", num(B.above50, 0) + "%", "1m ago " + num(B.above50_1m_ago, 0) + "%", B.above50 >= 50) +
        bt("52-week highs / lows", B.new_highs + " / " + B.new_lows, "10-day net " + sgn(B.nh_nl_10d, 0), B.new_highs >= B.new_lows) +
        bt("Advancers / decliners", B.adv + " / " + B.dec, "last session", B.adv >= B.dec) +
        bt("McClellan oscillator", sgn(B.mcclellan, 0), "> 0 = breadth momentum up", B.mcclellan >= 0) + "</div>" +
        read("Strategist read — breadth", A.sections.breadth) +
        '<div class="mb-d-grid mb-d-g2">' +
        chartCard({ title: "Participation", cap: "% of S&P 500 members above their 50- and 200-day averages", unit: "%", nd: 0, series: [{ data: B.hist_above50, label: "Above 50-day" }, { data: B.hist_above200, label: "Above 200-day" }], ref: [{ y: 50, label: "50%" }] }) +
        chartCard({ title: "Advance–decline line", cap: "Cumulative daily advancers minus decliners (S&P 500 members)", unit: "", nd: 0, series: [{ data: B.hist_ad, label: "A/D line" }] }) +
        chartCard({ title: "McClellan oscillator", cap: "19/39-day EMA spread of net advances — momentum of participation", unit: "", nd: 0, zero: true, series: [{ data: B.hist_mcc, label: "McClellan", type: "bar", color: C.s1, signColor: true }] }) +
        '<div class="mb-d-card"><div class="mb-d-h3">Breadth by sector</div><p class="mb-d-cap">% of members above the 200-day average</p>' +
        B.by_sector.map(function (s) {
          var col = s.above200 >= 60 ? C.green : s.above200 >= 40 ? "#9aa6c3" : C.red;
          return '<div style="display:grid;grid-template-columns:150px 1fr 44px;gap:8px;align-items:center;font-size:12.5px;margin:5px 0"><span>' + esc(s.sector) + '</span><div style="background:#f4f6fa;border-radius:4px;height:12px"><div style="width:' + s.above200 + "%;height:12px;border-radius:4px;background:" + col + '"></div></div><b style="text-align:right">' + num(s.above200, 0) + "%</b></div>";
        }).join("") + "</div></div>");
    }

    // ---- positioning
    var V = P.vol || {}, FG = P.fear_greed, ES = (P.cot || {}).es, NQ = (P.cot || {}).nq;
    var pt = function (lab, v, sub, tone) { return '<div class="mb-d-tile ' + tone + '"><div class="mb-d-tl">' + lab + '</div><div class="mb-d-tv">' + v + '</div><div class="mb-d-tp">' + sub + "</div></div>"; };
    var cotTile = function (c, who, key) { if (!c) return ""; var z = c[key + "_z"]; return pt(c.name.replace("E-mini ", "") + " — " + who, sgn(c[key + "_net"], 0), "z " + sgn(z, 2) + " · wk " + sgn(c[key + "_chg"], 0), z > 1.5 ? "dn" : z < -1.5 ? "up" : "fl"); };
    h += sec("positioning", "Positioning & sentiment", "Volatility structure, futures positioning (CFTC) and crowd sentiment — read contrarian at extremes.",
      '<div class="mb-d-tiles">' + pt("VIX", num(V.vix, 1), num(V.vix_pct_1y, 0) + "th pct of 1y", V.vix > 25 ? "dn" : "fl") +
      pt("VIX / VIX3M", num(V.term_ratio, 2), V.term_ratio > 1 ? "Backwardation — stress" : "Contango — normal", V.term_ratio > 1 ? "dn" : "up") +
      pt("MOVE (bond vol)", num(V.move, 0), "Treasury implied vol", V.move > 120 ? "dn" : "fl") + pt("Cboe SKEW", num(V.skew, 0), "Tail-hedge demand", "fl") +
      (FG ? pt("CNN Fear &amp; Greed", num(FG.score, 0), esc(FG.rating) + " · 1w ago " + num(FG.week_ago, 0), FG.score < 25 ? "up" : FG.score > 75 ? "dn" : "fl") : "") +
      cotTile(ES, "lev. funds", "lev") + cotTile(ES, "asset mgrs", "am") + cotTile(NQ, "lev. funds", "lev") + "</div>" +
      read("Strategist read — positioning", A.sections.positioning) +
      '<div class="mb-d-grid mb-d-g2">' +
      chartCard({ title: "VIX term structure", cap: "VIX ÷ VIX3M. Above 1.0 = backwardation (acute fear, often near lows)", unit: "", nd: 2, series: [{ data: V.hist_term || [], label: "VIX / VIX3M" }], ref: [{ y: 1, label: "1.0" }] }) +
      (FG ? chartCard({ title: "CNN Fear & Greed", cap: "0 = extreme fear, 100 = extreme greed (last 12 months)", unit: "", nd: 0, series: [{ data: FG.hist || [], label: "Fear & Greed" }], ref: [{ y: 25, label: "Fear" }, { y: 75, label: "Greed" }] }) : "") +
      (ES ? chartCard({ title: "E-mini S&P 500 — leveraged funds", cap: "Net futures contracts (CFTC TFF, weekly)", unit: "", nd: 0, series: [{ data: ES.hist_lev, label: "Leveraged funds net" }], ref: [{ y: 0, label: "0" }] }) : "") +
      (ES ? chartCard({ title: "E-mini S&P 500 — asset managers", cap: "Net futures contracts (CFTC TFF, weekly)", unit: "", nd: 0, series: [{ data: ES.hist_am, label: "Asset managers net", color: C.s3 }] }) : "") +
      "</div>");

    // ---- halal
    var hl = (M.halal || []).map(function (r) {
      return "<tr data-row='" + esc(JSON.stringify({ r1m: r.r1m, r3m: r.r3m, ytd: r.ytd, r12m: r.r12m, vs_bench_ytd: r.vs_bench_ytd, er: r.er })) + "'>" +
        '<td class="l"><span class="nm">' + esc(r.ticker) + '</span><br><span class="tk">' + esc(r.name) + "</span></td><td class=\"l\" style=\"font-size:12px\">" + esc(r.cls) + "</td><td>" + num(r.last, 2) + "</td>" +
        "<td>" + heat(r.r1m, 8) + "</td><td>" + heat(r.r3m, 12) + "</td><td>" + heat(r.ytd, 25) + "</td><td>" + heat(r.r12m, 30) + "</td>" +
        '<td class="' + cls(r.vs_bench_ytd, true) + '">' + sgn(r.vs_bench_ytd, 1) + ' <span class="tk">vs ' + esc(r.bench) + "</span></td>" +
        "<td>" + sgn(r.from_high, 1) + '%</td><td><span class="mb-pill ' + (r.trend === "Uptrend" ? "mb-pill-y" : r.trend === "Downtrend" ? "mb-pill-n" : "mb-pill-a") + '">' + r.trend + "</span></td>" +
        "<td>" + num(r.er, 2) + '%</td><td class="l" style="font-size:11.5px;color:#5b6788">' + esc(r.board) + "</td></tr>";
    }).join("");
    h += sec("halal", "Halal ETF monitor", "Shariah-compliant ETFs available to US and Canadian investors, measured against their conventional benchmarks.",
      '<div class="mb-d-tw"><table class="mb-d-tbl" data-sortable="1"><thead><tr><th>ETF</th><th>Exposure</th><th>Price</th><th class="sort" data-k="r1m">1M</th><th class="sort" data-k="r3m">3M</th><th class="sort" data-k="ytd">YTD</th><th class="sort" data-k="r12m">12M</th><th class="sort" data-k="vs_bench_ytd">YTD vs bench</th><th>From 52w high</th><th>Trend</th><th class="sort" data-k="er">Fee</th><th>Shariah certification</th></tr></thead><tbody>' + hl + "</tbody></table></div>" +
      '<div style="margin-top:14px">' + read("Strategist read — halal portfolios", A.sections.halal) + "</div>" +
      '<div class="mb-d-grid mb-d-g2">' +
      chartCard({ title: "Halal vs conventional: SPUS ÷ SPY", cap: "Rebased to 100 — rising means the Shariah-screened S&P 500 is outperforming", unit: "", nd: 1, rebase: true, series: [{ data: M.ratios.spus_spy, label: "SPUS / SPY" }] }) +
      chartCard({ title: "Why halal indices diverge", cap: "Tech ÷ Financials ratio, rebased — halal screens overweight tech and exclude banks", unit: "", nd: 1, rebase: true, series: [{ data: M.ratios.xlk_xlf, label: "XLK / XLF", color: C.s2 }] }) +
      "</div>" +
      '<div class="mb-d-callout"><b>Halal investing note:</b> Shariah status can change at each index review as debt, cash and impure-revenue ratios move. Always confirm a fund\'s current certification and any purification amount on Zoya, Musaffa or MuslimXchange (AAOIFI methodology) before investing. Canadian investors: US-listed ETFs in a TFSA/FHSA lose ~15% of distributions to US withholding tax; an RRSP avoids it under the tax treaty.</div>');

    // ---- canada
    h += sec("canada", "Canada", "Bank of Canada policy, Canadian inflation and jobs, and the USD/CAD channel for Canadian investors.",
      tiles([["boc_rate", "BoC policy rate", 2, 1, "%", null], ["goc2", "GoC 2y", 2, 1, "%", null], ["goc10", "GoC 10y", 2, 1, "%", null], ["ca_cpi_yoy", "Canada CPI y/y", 1, 1, "%", false],
             ["cpi_trim", "CPI-trim", 1, 1, "%", false], ["cpi_median", "CPI-median", 1, 1, "%", false], ["ca_unrate", "Unemployment", 1, 1, "%", false], ["usdcad", "USD/CAD", 4, 1, "", null]]) +
      read("Strategist read — Canada", A.sections.canada) +
      '<div class="mb-d-grid mb-d-g2">' +
      chartCard({ title: "Policy rates: BoC vs Fed", cap: "Bank of Canada overnight target vs Fed funds upper bound, %", unit: "%", nd: 2, series: [{ k: "boc_rate", label: "Bank of Canada" }, { k: "ff_upper", label: "Federal Reserve" }] }) +
      chartCard({ title: "Canadian inflation", cap: "Total CPI and the BoC's preferred core measures, y/y %", unit: "%", series: [{ k: "ca_cpi_yoy", label: "CPI" }, { k: "cpi_trim", label: "CPI-trim" }, { k: "cpi_median", label: "CPI-median" }], ref: [{ y: 2, label: "2% target" }] }) +
      chartCard({ title: "Unemployment: Canada vs US", cap: "%", unit: "%", series: [{ k: "ca_unrate", label: "Canada" }, { k: "unrate", label: "United States" }] }) +
      chartCard({ title: "USD/CAD", cap: "Bank of Canada daily rate — higher = weaker loonie", unit: "", nd: 4, series: [{ k: "usdcad", label: "USD/CAD" }] }) +
      "</div>");

    // ---- method
    h += sec("method", "Methodology & sources", "How the scores and commentary are built.",
      '<div class="mb-d-card mb-d-method"><h4>Scoring</h4><ul>' +
      "<li>Each pillar averages several indicators, each mapped to −2…+2 against fixed thresholds (e.g. core PCE 2.0% = −1, 3.0% = +1). Inflation is scored as pressure, so a higher reading counts against equities.</li>" +
      "<li>Composite weights: growth 25%, liquidity 20%, inflation 15%, credit 15%, breadth 15%, sentiment 10%; rescaled to 0–100. 65+ constructive, 45–55 neutral, below 35 defensive.</li>" +
      "<li>Regime = sign of the growth and inflation pillars (Goldilocks, Reflation, Stagflation, Slowdown). Each regime carries historically favoured sectors used in the sector scorecard.</li>" +
      "<li>Fed tone: each speech is scanned for hawkish and dovish phrases; tone = (hawkish − dovish) ÷ (hawkish + dovish + 2). The 30-day index weights the Chair ×3, Vice Chair ×2, Governors and the New York Fed ×1.5, voting presidents ×1.25, non-voters ×0.75, with a 14-day half-life. It feeds the liquidity pillar (dovish = supportive).</li>" +
      "<li>Sector scorecard: 35% 3-month relative strength, 20% 1-month relative strength, 15% trend, 15% internal breadth, 15% regime fit.</li></ul>" +
      "<h4>Update schedule</h4><ul><li>Data refresh runs automatically each weekday at 8:45 AM, 10:15 AM and 4:30 PM ET (plus Friday evening for CFTC positioning), so CPI, jobs, PCE, GDP, claims and JOLTS appear within about 15–30 minutes of release. The page itself re-checks for new data every " + REFRESH_MIN + " minutes.</li></ul>" +
      "<h4>Data</h4><ul><li>" + meta.sources.map(esc).join("</li><li>") + "</li><li>Live calendar, ticker tape and heatmap by TradingView.</li></ul>" +
      "<h4>Limitations</h4><ul><li>Breadth uses today's S&amp;P 500 members, so history carries survivorship bias. GDPNow is a model estimate, not an official release. Consensus forecasts appear only in the live calendar.</li></ul>" +
      (meta.errors && meta.errors.length ? '<p class="mb-d-err">Sources unavailable at last refresh: ' + meta.errors.map(esc).join("; ") + "</p>" : "") + "</div>");
    h += "</div>";
    h += '<div class="mb-d-foot"><h5>Disclaimer</h5><p><b>For educational and informational purposes only — not investment advice.</b> Content on this dashboard is general market commentary produced by Malik Invest and does not consider the objectives, financial situation or needs of any individual. It is not a recommendation or solicitation to buy or sell any security.</p>' +
      "<p><b>United States:</b> Malik Invest is a publisher and is not registered as an investment adviser with the SEC or any state; content is provided under the publisher's exclusion of the Investment Advisers Act of 1940. <b>Canada:</b> Malik Invest is not registered with any Canadian securities regulator; content is general commentary that is not tailored to the needs of any person. Model tilts and scores are illustrative and hypothetical.</p>" +
      "<p>Data is provided by third parties and may contain errors or delays; past performance does not guarantee future results. Shariah compliance status should be independently verified with a qualified scholar or screening service. Consult a registered professional before making investment decisions.</p>" +
      "<p>© " + new Date().getFullYear() + " Malik Invest · malikinvest.com</p></div>";
    ROOT.innerHTML = h;

    // wire up
    ROOT.querySelectorAll(".mb-d-range button").forEach(function (b) {
      b.addEventListener("click", function () {
        RANGE = +b.getAttribute("data-range");
        ROOT.querySelectorAll(".mb-d-range button").forEach(function (x) { x.classList.toggle("on", x === b); });
        Object.keys(CHARTS).forEach(buildChart);
      });
    });
    wireSorting();
    observeCharts();
    observeTV();
  }

  // ------------------------------------------------------------- data loading
  function load(first) {
    var inline = document.getElementById("mb-dash-data");
    if (first && inline) { D = JSON.parse(inline.textContent); LAST_GEN = D.meta.generated_utc; render(); return; }
    if (!SRC) return;
    fetch(SRC + (SRC.indexOf("?") > -1 ? "&" : "?") + "t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (j) {
        if (j.meta && j.meta.generated_utc === LAST_GEN) return;
        var y = window.scrollY; D = j; LAST_GEN = j.meta.generated_utc; render(); if (!first) window.scrollTo(0, y);
      })
      .catch(function (e) { if (first) ROOT.innerHTML = '<div class="mb-d-loading">Market data is temporarily unavailable (' + esc(e.message) + "). Please refresh shortly.</div>"; });
  }
  function start() {
    load(true);
    setInterval(function () { if (!document.hidden && !document.getElementById("mb-dash-data")) load(false); }, REFRESH_MIN * 60000);
  }
  if (typeof Chart === "undefined") {
    var s = document.createElement("script");
    s.src = "https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js";
    s.onload = start; s.onerror = start; document.head.appendChild(s);
  } else start();
})();
