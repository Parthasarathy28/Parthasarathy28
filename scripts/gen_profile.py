#!/usr/bin/env python3
"""Draw the profile README cards (stats + contribution graph) from live GitHub data.

Runs daily in GitHub Actions with a token in GH_TOKEN. Private work is counted
because the token can see it; only totals are drawn, never repo names.
"""
import datetime as dt
import json
import os
import pathlib
import urllib.parse
import urllib.request

API = "https://api.github.com"
TOKEN = os.environ["GH_TOKEN"]
OUT = pathlib.Path(__file__).resolve().parent.parent / "assets"


def call(path, body=None):
    req = urllib.request.Request(
        API + path,
        data=json.dumps(body).encode() if body else None,
        headers={"Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json",
                 "User-Agent": "profile-stats"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def count(q, kind="issues"):
    return call(f"/search/{kind}?per_page=1&q=" + urllib.parse.quote(q))["total_count"]


def data():
    v = call("/graphql", {"query": "{viewer{login contributionsCollection{contributionCalendar{"
                                   "totalContributions weeks{contributionDays{date contributionCount}}}}}}"})["data"]["viewer"]
    login = v["login"]
    cal = v["contributionsCollection"]["contributionCalendar"]
    days = [(d["date"], d["contributionCount"]) for w in cal["weeks"] for d in w["contributionDays"]]
    frm, to = days[0][0], days[-1][0]
    rng = f"{frm}..{to}"
    commits = count(f"author:{login} author-date:{rng}", "commits")
    prs = count(f"author:{login} is:pr created:{rng}")
    merged = count(f"author:{login} is:pr is:merged merged:{rng}")
    # streaks: today may still be empty, so the current streak may start yesterday
    cur = 0
    for i, (_, n) in enumerate(reversed(days)):
        if n:
            cur += 1
        elif i == 0:
            continue
        else:
            break
    run = best = 0
    for _, n in days:
        run = run + 1 if n else 0
        best = max(best, run)
    top = max(days, key=lambda x: x[1])
    return dict(login=login, days=days, total=cal["totalContributions"], commits=commits, prs=prs,
                merged=merged, active=sum(1 for _, n in days if n), cur=cur, best=best, top=top, frm=frm, to=to)


def nice(d):
    return dt.date.fromisoformat(d).strftime("%-d %b %Y")


FONT = "font-family:'Segoe UI',Ubuntu,'Helvetica Neue',Arial,sans-serif"


def stats_svg(s):
    W, H = 900, 300
    tiles = [(s["total"], "contributions", "#39d353"), (s["commits"], "commits", "#38bdf8"),
             (s["prs"], "pull requests", "#a78bfa"), (s["merged"], "PRs merged", "#ff7b54")]
    tw = (W - 40 - 3 * 16) / 4
    parts = []
    for i, (n, label, c) in enumerate(tiles):
        x = 20 + i * (tw + 16)
        parts.append(
            f'<g class="t" style="animation-delay:{i * 0.15:.2f}s"><rect x="{x:.0f}" y="62" width="{tw:.0f}" height="96" rx="12" fill="#151c2a" stroke="#253043"/>'
            f'<text x="{x + 18:.0f}" y="112" fill="{c}" class="big">{n:,}</text>'
            f'<text x="{x + 18:.0f}" y="140" fill="#93a0b4" class="lab">{label}</text></g>')
    row = [(f'{s["active"]}', "active days", f'of the last {len(s["days"])}', "#e8edf5"),
           (f'{s["cur"]}', "day current streak", f'to {nice(s["to"])}', "#ff7b54"),
           (f'{s["best"]}', "day longest streak", f'best day: {s["top"][1]} on {nice(s["top"][0])}', "#e8edf5")]
    cw = (W - 40) / 3
    for i, (n, label, sub, c) in enumerate(row):
        cx = 20 + cw * i + cw / 2
        parts.append(f'<g class="t" style="animation-delay:{0.6 + i * 0.15:.2f}s">'
                     f'<text x="{cx:.0f}" y="214" fill="{c}" class="mid" text-anchor="middle">{n}</text>'
                     f'<text x="{cx:.0f}" y="240" fill="#e8edf5" class="lab" text-anchor="middle">{label}</text>'
                     f'<text x="{cx:.0f}" y="262" fill="#93a0b4" class="sm" text-anchor="middle">{sub}</text></g>')
        if i:
            parts.append(f'<line x1="{20 + cw * i:.0f}" x2="{20 + cw * i:.0f}" y1="186" y2="270" stroke="#253043"/>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="GitHub stats for the last year">
<style>text{{{FONT}}}.big{{font-size:34px;font-weight:800}}.mid{{font-size:30px;font-weight:800}}.lab{{font-size:15px}}.sm{{font-size:13px}}
.h{{font-size:18px;font-weight:700}}.t{{opacity:0;animation:in .6s ease forwards}}@keyframes in{{from{{opacity:0;transform:translateY(8px)}}to{{opacity:1;transform:none}}}}
@media (prefers-reduced-motion:reduce){{.t{{animation:none;opacity:1}}}}</style>
<rect width="{W}" height="{H}" rx="16" fill="#0f1520" stroke="#253043"/>
<text x="20" y="40" fill="#e8edf5" class="h">This year in numbers</text>
<text x="{W - 20}" y="40" fill="#93a0b4" class="sm" text-anchor="end">{nice(s["frm"])} – {nice(s["to"])} · private work included</text>
<rect x="20" y="176" width="{W - 40}" height="104" rx="12" fill="#151c2a" stroke="#253043"/>
{"".join(parts)}
</svg>'''


def heat_svg(s):
    days = s["days"]
    nz = sorted(n for _, n in days if n)
    q = lambda p: nz[int(p * (len(nz) - 1))] if nz else 1
    t1, t2, t3 = q(.25), q(.5), q(.75)
    colors = ["#1b2230", "#0e4429", "#006d32", "#26a641", "#39d353"]
    lvl = lambda n: 0 if n == 0 else 1 if n <= t1 else 2 if n <= t2 else 3 if n <= t3 else 4
    pad = (dt.date.fromisoformat(days[0][0]).weekday() + 1) % 7  # Sunday first
    cell, gap, x0, y0 = 13, 3, 20, 56
    rects, months, last_m = [], [], None
    for i, (d, n) in enumerate(days):
        k = i + pad
        col, row = k // 7, k % 7
        x, y = x0 + col * (cell + gap), y0 + row * (cell + gap)
        rects.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="3" fill="{colors[lvl(n)]}" '
                     f'style="animation-delay:{col * 0.07:.2f}s"><title>{d}: {n}</title></rect>')
        m = d[:7]
        if row == 0 and m != last_m and d[8:] <= "07":
            months.append(f'<text x="{x}" y="{y0 - 10}" class="m">{dt.date.fromisoformat(d).strftime("%b")}</text>')
            last_m = m
    cols = (len(days) + pad + 6) // 7
    W = x0 * 2 + cols * (cell + gap) - gap
    H = y0 + 7 * (cell + gap) + 30
    lx = W - 20 - 158
    leg = "".join(f'<rect x="{lx + 36 + i * 16}" y="{H - 25}" width="12" height="12" rx="2" fill="{c}"/>' for i, c in enumerate(colors))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Contribution graph">
<style>text{{{FONT};fill:#93a0b4}}.h{{font-size:16px;fill:#e8edf5}}.m,.s{{font-size:12px}}
rect[style]{{transform-box:fill-box;transform-origin:center;animation:pop 7s ease-in-out infinite}}
@keyframes pop{{0%,10%,100%{{transform:none}}4%{{transform:scale(1.45)}}}}
@media (prefers-reduced-motion:reduce){{rect[style]{{animation:none}}}}</style>
<rect width="{W}" height="{H}" rx="16" fill="#0f1520" stroke="#253043"/>
<text x="20" y="26" class="h"><tspan font-weight="700">{s["total"]:,}</tspan> contributions in the last year</text>
{"".join(months)}{"".join(rects)}
<text x="{lx}" y="{H - 15}" class="s">Less</text>{leg}<text x="{lx + 36 + 5 * 16 + 4}" y="{H - 15}" class="s">More</text>
</svg>'''


def main():
    s = data()
    OUT.mkdir(exist_ok=True)
    (OUT / "stats.svg").write_text(stats_svg(s))
    (OUT / "contributions.svg").write_text(heat_svg(s))
    print(json.dumps({k: v for k, v in s.items() if k not in ("days", "login")}))


if __name__ == "__main__":
    main()
