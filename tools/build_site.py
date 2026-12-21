"""Assemble the deployable files from src/.

    python tools/build_site.py --user <github-user> [--repo malik-macro-dashboard] [--logo <url>]

Writes:
  docs/assets/dashboard.css|js   — hosted on GitHub Pages
  docs/index.html                — standalone page (also usable inside an iframe)
  wordpress/embed-hosted.html    — RECOMMENDED: 4-line WordPress Custom HTML block
  wordpress/embed-inline.html    — fully self-contained alternative
  preview/index.html             — local preview with the demo data baked in
"""
import argparse
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">\n'
         '<link href="https://fonts.googleapis.com/css2?family=Montserrat:wght@300;400;500;600;700&display=swap" rel="stylesheet">\n'
         '<link href="https://fonts.googleapis.com/css2?family=Noto+Kufi+Arabic:wght@300;400;500;600;700&display=swap" rel="stylesheet">')
CHART = '<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>'


def read(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return f.read()


def write(p, s):
    p = os.path.join(ROOT, p)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(s)


def root_div(src, logo):
    return (f'<div class="mb-wrap mb-dash" id="mb-dash" data-src="{src}" data-logo="{logo}">'
            '<div class="mb-d-loading">Loading the Malik Invest macro dashboard…</div></div>')


def page(title, body):
    return ("<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f"<title>{title}</title>\n{FONTS}\n<style>body{{margin:0;background:#e9edf5;padding:16px 0}}"
            "@media(max-width:600px){body{padding:0}}</style></head><body>\n" + body + "\n</body></html>\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default="MalikInvest", help="GitHub username or org")
    ap.add_argument("--repo", default="malik-macro-dashboard")
    ap.add_argument("--branch", default="main")
    ap.add_argument("--logo", default="", help="URL of the logo in your WordPress media library")
    a = ap.parse_args()
    # Code is served by jsDelivr straight from the public repo (no GitHub Pages needed).
    base = f"https://cdn.jsdelivr.net/gh/{a.user}/{a.repo}@{a.branch}/docs"
    css, js = read("src/dashboard.css"), read("src/dashboard.js")
    os.makedirs(os.path.join(ROOT, "docs/assets"), exist_ok=True)
    shutil.copy(os.path.join(ROOT, "src/dashboard.css"), os.path.join(ROOT, "docs/assets/dashboard.css"))
    shutil.copy(os.path.join(ROOT, "src/dashboard.js"), os.path.join(ROOT, "docs/assets/dashboard.js"))
    # Data is read from raw.githubusercontent.com (CORS-enabled, ~5 min cache) so new
    # releases show up as soon as the workflow commits, without waiting for a Pages build.
    data_url = f"https://raw.githubusercontent.com/{a.user}/{a.repo}/{a.branch}/docs/data/dashboard.json"

    write("wordpress/embed-hosted.html",
          "<!-- Malik Invest | Macro, Liquidity & Markets Dashboard — paste into a WordPress Custom HTML block -->\n"
          f"{FONTS}\n<link rel=\"stylesheet\" href=\"{base}/assets/dashboard.css\">\n"
          f"{root_div(data_url, a.logo)}\n{CHART}\n<script src=\"{base}/assets/dashboard.js\" defer></script>\n")
    write("wordpress/embed-inline.html",
          "<!-- Malik Invest | Macro, Liquidity & Markets Dashboard — self-contained WordPress Custom HTML block -->\n"
          f"{FONTS}\n<style>\n{css}</style>\n{root_div(data_url, a.logo)}\n{CHART}\n<script>\n{js}</script>\n")
    write("docs/index.html", page("Malik Invest — Macro & Markets Dashboard",
          f"<link rel=\"stylesheet\" href=\"assets/dashboard.css\">\n{root_div('data/dashboard.json', a.logo)}\n{CHART}\n<script src=\"assets/dashboard.js\"></script>"))
    demo = os.path.join(ROOT, "docs/data/dashboard.demo.json")
    if os.path.exists(demo):
        with open(demo, encoding="utf-8") as f:
            data = f.read().replace("</", "<\\/")
        write("preview/index.html", page("Malik Invest — Dashboard preview (sample data)",
              f"<style>\n{css}</style>\n<script type=\"application/json\" id=\"mb-dash-data\">{data}</script>\n"
              f"{root_div('', a.logo)}\n{CHART}\n<script>\n{js}</script>"))
    print("built: wordpress/embed-hosted.html, wordpress/embed-inline.html, docs/index.html, preview/index.html")


if __name__ == "__main__":
    main()
