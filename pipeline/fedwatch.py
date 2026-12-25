"""Fed watch: collects recent Fed speeches and the latest FOMC statement, scores each
one hawkish/dovish with a transparent phrase lexicon, and builds a weighted Fed tone index.

Sources (all public RSS):
  * Board of Governors speeches & testimony (Chair, Vice Chairs, Governors)
  * Board monetary-policy press releases (FOMC statements)
  * BIS central bankers' speeches, filtered to the Federal Reserve System (adds Reserve Bank presidents)
  * Reserve Bank feeds listed in REGIONAL_FEEDS

Scoring is keyword-based, not a human judgment: each speech's text is scanned for hawkish and
dovish phrases (with a simple negation check), net tone = (hawk − dove) / (hawk + dove + 2),
range about −1 (very dovish) … +1 (very hawkish). Generic phrases that are not about policy
("strong economy", "slowdown", "vigilant") are deliberately left out of the lexicon.
"""
from __future__ import annotations

import html
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

BOARD_SPEECHES = "https://www.federalreserve.gov/feeds/speeches_and_testimony.xml"
BOARD_MONETARY = "https://www.federalreserve.gov/feeds/press_monetary.xml"
BOARD_FEEDS_PAGE = "https://www.federalreserve.gov/feeds/feeds.htm"
BIS_SPEECHES = "https://www.bis.org/doclist/cbspeeches.rss?paging_length=60"
REGIONAL_FEEDS = {
    "Boston": "https://www.bostonfed.org/feeds/rss_speeches.xml",
    "Minneapolis": "https://minneapolisfed.org/speeches/rss",
    "Dallas": "https://www.dallasfed.org/rss/speeches.xml",
}
BANKS = ["New York", "Boston", "Philadelphia", "Cleveland", "Richmond", "Atlanta", "Chicago",
         "St. Louis", "Minneapolis", "Kansas City", "Dallas", "San Francisco"]

HAWKISH = [
    "inflation remains elevated", "inflation is too high", "inflation remains too high", "elevated inflation",
    "upside risks to inflation", "upside risk to inflation", "inflation risks remain", "persistent inflation",
    "inflation has been sticky", "stubborn inflation", "further tightening", "additional tightening",
    "raise the policy rate", "raising the policy rate", "rate increase", "rate hike", "hold the policy rate",
    "holding the policy rate", "keep policy restrictive", "remain restrictive", "restrictive for longer",
    "higher for longer", "premature to cut", "no rush", "not in a hurry", "in no hurry", "more work to do",
    "cautious about cutting", "fewer cuts", "wage pressures", "tight labor market", "overheating",
    "inflation expectations could become unanchored", "unanchored", "price stability first",
    "not yet confident",
]
DOVISH = [
    "rate cut", "cut rates", "cutting rates", "lower the policy rate", "lowering the policy rate",
    "reduce the policy rate", "reducing the policy rate", "further easing", "additional easing",
    "less restrictive", "too restrictive", "overly restrictive", "downside risks to employment",
    "downside risks to the labor market", "downside risks", "labor market has softened",
    "softening labor market", "softening in the labor market", "weakening labor market", "cooling labor market",
    "labor market is cooling", "rising unemployment", "unemployment has risen", "disinflation",
    "inflation has come down", "inflation has eased", "inflation continues to ease", "progress on inflation",
    "inflation is moving toward", "transitory", "one-time increase", "one-time effect", "slack",
    "support the labor market", "support employment", "recession risk", "weaker growth",
]
NEG = re.compile(r"\b(not|no|nor|never|n't|without|unlikely)\b[^.]{0,25}$")


def _clean(text):
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html.unescape(text)).lower()


def score_text(text):
    t = _clean(text)
    hits = {"hawk": {}, "dove": {}}
    for side, words in (("hawk", HAWKISH), ("dove", DOVISH)):
        for w in words:
            for m in re.finditer(re.escape(w), t):
                if NEG.search(t[max(0, m.start() - 40): m.start()]):
                    continue
                hits[side][w] = hits[side].get(w, 0) + 1
    # "downside risks" also counts inside the longer phrases; avoid double counting
    if "downside risks" in hits["dove"]:
        extra = sum(v for k, v in hits["dove"].items() if k.startswith("downside risks to"))
        hits["dove"]["downside risks"] -= extra
        if hits["dove"]["downside risks"] <= 0:
            hits["dove"].pop("downside risks")
    h, d = sum(hits["hawk"].values()), sum(hits["dove"].values())
    score = (h - d) / (h + d + 2)
    top = lambda side: sorted(hits[side].items(), key=lambda kv: -kv[1])[:3]  # noqa: E731
    return {"score": round(score, 2), "hawk": h, "dove": d, "words": len(t.split()),
            "hawk_top": top("hawk"), "dove_top": top("dove")}


def tone_label(s):
    if s is None:
        return "Not scored"
    if s >= 0.35:
        return "Hawkish"
    if s >= 0.12:
        return "Leans hawkish"
    if s <= -0.35:
        return "Dovish"
    if s <= -0.12:
        return "Leans dovish"
    return "Balanced"


def voters(year):
    """Rotating Reserve Bank presidents with an FOMC vote in `year` (New York always votes)."""
    groups = [(["Boston", "Philadelphia", "Richmond"], 2025), (["Chicago", "Cleveland"], 2025),
              (["St. Louis", "Dallas", "Atlanta"], 2025), (["Kansas City", "Minneapolis", "San Francisco"], 2025)]
    out = {"New York"}
    for banks, base in groups:
        out.add(banks[(year - base) % len(banks)])
    return out


def _text(r):
    """Decode a feed from raw bytes: the Board's feeds send text/xml without a charset, so
    requests' default (ISO-8859-1) would turn a UTF-8 byte-order mark into junk at column 1."""
    raw = r.content if hasattr(r, "content") and isinstance(getattr(r, "content"), (bytes, bytearray)) else r.text.encode("utf-8")
    t = raw.decode("utf-8-sig", errors="replace")
    return t[t.find("<"):] if "<" in t else t


def _parse_rss(xml_text):
    xml_text = re.sub(r"<\\channel>", "<channel>", xml_text)
    # HTML named entities (e.g. &nbsp;) are not valid XML: turn them into characters first
    xml_text = re.sub(r"&(?!amp;|lt;|gt;|quot;|apos;|#)([A-Za-z][A-Za-z0-9]{1,10});", lambda m: html.unescape(m.group(0)), xml_text)
    root = ET.fromstring(xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text)
    items = []
    for it in root.iter():
        if not it.tag.lower().endswith("item"):
            continue
        g = lambda name: next((c.text or "" for c in it if c.tag.lower().split("}")[-1] in (name,)), "")  # noqa: E731
        date = g("pubdate") or g("date")
        try:
            dt = parsedate_to_datetime(date.strip())
        except Exception:  # noqa: BLE001
            try:
                dt = datetime.fromisoformat(date.strip()[:19])
            except Exception:  # noqa: BLE001
                continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        raw = g("description") or g("decription")
        raw_txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(html.unescape(raw)))).strip()
        items.append({"title": html.unescape(g("title").strip()), "link": g("link").strip(),
                      "desc": raw_txt.lower(), "desc_raw": raw_txt, "dt": dt})
    return items


def board_roles(get, errors):
    """Map Board member surnames to their role, read from the Fed's own feed directory."""
    roles = {}
    r = get(BOARD_FEEDS_PAGE, errors, "Fed feeds page")
    if r is None:
        return roles
    pat = r">\s*(Vice Chair for Supervision|Vice Chair|Chairman|Chairwoman|Chair|Governor)\s+([A-Z][^<]{2,60}?)\s*<"
    for role, name in re.findall(pat, r.text):
        name = html.unescape(name).strip().rstrip(":")
        surname = name.split()[-1]
        if surname and surname not in roles:
            roles[surname] = ("Chair" if role.startswith("Chair") else role, name)
    return roles


def collect(get, errors, now=None, days=45, max_fetch=35):
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    roles = board_roles(get, errors)
    vote_banks = voters(now.year)
    speeches = []

    def safe_items(r, label):
        try:
            return _parse_rss(_text(r))
        except Exception as e:  # noqa: BLE001
            errors.append(f"{label} parse: {type(e).__name__}: {str(e)[:100]}")
            return []

    r = get(BOARD_SPEECHES, errors, "Fed Board speeches feed")
    if r is not None:
        for it in safe_items(r, "Fed Board speeches feed"):
            if it["dt"] < cutoff:
                continue
            surname, _, topic = it["title"].partition(",")
            role, full = roles.get(surname.strip(), ("Governor", surname.strip()))
            speeches.append({"speaker": full, "role": role, "bank": "Board", "voter": True,
                             "title": topic.strip() or it["title"], "url": it["link"], "dt": it["dt"],
                             "kind": "Testimony" if "testimony" in it["desc"] else "Speech", "venue": it["desc"][:160]})

    have_board = any(sp["bank"] == "Board" for sp in speeches)
    r = get(BIS_SPEECHES, errors, "BIS central bankers' speeches")
    if r is not None:
        for it in safe_items(r, "BIS speeches feed"):
            blob = it["title"] + " " + it["desc_raw"]
            low = blob.lower()
            if it["dt"] < cutoff or "federal reserve" not in low:
                continue
            bank = next((b for b in BANKS if f"federal reserve bank of {b.lower()}" in low), None)
            if bank is None and ("board of governors of the federal reserve" not in low or have_board):
                continue  # Board speeches come from the Board feed when it works
            speaker, title = None, it["title"]
            head, sep, rest = it["title"].partition(":")
            if sep and re.fullmatch(r"[A-Z][A-Za-z.'\-]*(?: [A-Z][A-Za-z.'\-]*){1,3}", head.strip()):
                speaker, title = head.strip(), rest.strip()
            if not speaker:
                m = re.search(r"\b(?:Mr|Ms|Mrs|Dr|Prof)\.? ([A-Z][A-Za-z.'\-]*(?: [A-Z][A-Za-z.'\-]*){1,3}),", it["desc_raw"])
                speaker = m.group(1) if m else (f"{bank} Fed President" if bank else "Fed Board member")
            if bank:
                role, voter = "President", bank in vote_banks
            else:
                role = ("Vice Chair for Supervision" if "vice chair for supervision" in low else "Vice Chair" if "vice chair" in low
                        else "Chair" if re.search(r"\bchair(man|woman)? of the board", low) else "Governor")
                voter = True
            speeches.append({"speaker": speaker, "role": role, "bank": bank or "Board", "voter": voter,
                             "title": title, "url": it["link"], "dt": it["dt"], "kind": "Speech", "venue": it["desc"][:160]})

    for bank, url in REGIONAL_FEEDS.items():
        r = get(url, errors, f"{bank} Fed speeches feed")
        if r is None:
            continue
        try:
            items = _parse_rss(_text(r))
        except Exception as e:  # noqa: BLE001
            errors.append(f"{bank} Fed feed parse: {e}")
            continue
        for it in items:
            if it["dt"] < cutoff:
                continue
            blob = it["title"] + " " + it["desc_raw"]
            name_pat = r"[A-Z][a-z]+(?: [A-Z]\.?)? [A-Z][a-zA-Z'\-]+"
            cands = re.findall(rf"[Pp]resident(?: and (?:CEO|Chief Executive Officer))? ({name_pat})", blob) + \
                re.findall(rf"({name_pat}),? (?:the )?[Pp]resident", blob)
            cands = [c for c in cands if not re.search(r"\b(Fed|Bank|Reserve|Federal|Dallas|Boston|Minneapolis)\b", c)]
            speaker = cands[0] if cands else f"{bank} Fed President"
            if any(s["bank"] == bank and abs((s["dt"] - it["dt"]).days) <= 1 for s in speeches):
                continue  # already have it from BIS
            speeches.append({"speaker": speaker, "role": "President", "bank": bank, "voter": bank in vote_banks,
                             "title": it["title"], "url": it["link"], "dt": it["dt"], "kind": "Speech",
                             "venue": it["desc"][:160]})

    speeches.sort(key=lambda s: s["dt"], reverse=True)
    t0 = time.time()
    for i, s in enumerate(speeches):
        txt = None
        if i < max_fetch and s["url"] and not s["url"].lower().endswith(".pdf") and time.time() - t0 < 150:
            pr = get(s["url"], [], f"speech {s['url']}", tries=1, timeout=15)
            if pr is not None and len(pr.text) > 2000:
                txt = _text(pr)
        sc = score_text(txt) if txt else None
        if sc and sc["hawk"] + sc["dove"] == 0:
            sc["score"] = 0.0
        s.update({"scored": bool(sc), **({k: sc[k] for k in ("score", "hawk", "dove", "hawk_top", "dove_top")} if sc else
                                          {"score": None, "hawk": 0, "dove": 0, "hawk_top": [], "dove_top": []})})
        s["tone"] = tone_label(s["score"]) if sc and (sc["hawk"] + sc["dove"]) >= 2 else ("No policy signal" if sc else "Not scored")
        if sc and (sc["hawk"] + sc["dove"]) < 2:
            s["score"] = 0.0

    # Latest FOMC statement
    fomc = None
    r = get(BOARD_MONETARY, errors, "Fed monetary policy press feed")
    if r is not None:
        for it in safe_items(r, "Fed monetary policy feed"):
            if "fomc statement" in it["title"].lower() or "issues fomc" in it["title"].lower():
                pr = get(it["link"], errors, "FOMC statement page", tries=1, timeout=15)
                page = _text(pr) if pr is not None else ""
                sc = score_text(page) if page else None
                body = re.sub(r"[\u00a0\u202f\u2009]", " ", _clean(page))
                decision = None
                mm = re.search(r"(decided to (?:maintain|lower|raise|reduce|increase)[^.]{0,140}percent)", body)
                if mm:
                    decision = mm.group(1)
                fomc = {"date": it["dt"].strftime("%Y-%m-%d"), "title": it["title"], "url": it["link"],
                        "score": sc["score"] if sc else None, "tone": tone_label(sc["score"]) if sc else "Not scored",
                        "hawk_top": sc["hawk_top"] if sc else [], "dove_top": sc["dove_top"] if sc else [],
                        "decision": decision}
                break
    return speeches, fomc, sorted(vote_banks)


def weight(s, now):
    role_w = {"Chair": 3.0, "Vice Chair": 2.0, "Vice Chair for Supervision": 1.5, "Governor": 1.5}.get(s["role"], 1.0)
    if s["role"] == "President":
        role_w = 1.5 if s["bank"] == "New York" else (1.25 if s["voter"] else 0.75)
    age = max(0.0, (now - s["dt"]).total_seconds() / 86400)
    return role_w * 0.5 ** (age / 14)  # 14-day half-life


def build(speeches, fomc, vote_banks, now=None):
    now = now or datetime.now(timezone.utc)
    scored = [s for s in speeches if s["score"] is not None and (s["hawk"] + s["dove"]) >= 2]

    def index_at(t, pool):
        pool = [s for s in pool if s["dt"] <= t and (t - s["dt"]).days <= 30]
        if not pool:
            return None
        ws = [weight(s, t) for s in pool]
        return sum(w * s["score"] for w, s in zip(ws, pool)) / sum(ws)

    idx = index_at(now, scored)
    prev = index_at(now - timedelta(days=14), scored)
    by_speaker = {}
    for s in scored:
        by_speaker.setdefault(s["speaker"], []).append(s)
    leaders = sorted(((k, sum(x["score"] for x in v) / len(v), v[0]) for k, v in by_speaker.items()), key=lambda x: x[1])
    out_speeches = [{
        "date": s["dt"].strftime("%Y-%m-%d"), "speaker": s["speaker"], "role": s["role"], "bank": s["bank"],
        "voter": s["voter"], "title": s["title"][:140], "url": s["url"], "kind": s["kind"],
        "score": s["score"], "tone": s["tone"], "hawk_top": s["hawk_top"], "dove_top": s["dove_top"],
    } for s in speeches[:30]]
    return {
        "index": round(idx, 2) if idx is not None else None, "label": tone_label(idx) if idx is not None else "Not enough data",
        "change_2w": round(idx - prev, 2) if idx is not None and prev is not None else None,
        "n_speeches": len(speeches), "n_scored": len(scored), "speeches": out_speeches, "fomc": fomc,
        "most_hawkish": [{"speaker": k, "score": round(v, 2), "role": s["role"], "bank": s["bank"]} for k, v, s in leaders[::-1][:3] if v > 0.1],
        "most_dovish": [{"speaker": k, "score": round(v, 2), "role": s["role"], "bank": s["bank"]} for k, v, s in leaders[:3] if v < -0.1],
        "voters": vote_banks, "window_days": 30,
    }
