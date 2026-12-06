#!/usr/bin/env python3
"""Generate self-hosted aerospace-themed SVG telemetry cards and activity graph."""

from __future__ import annotations

import html
import json
import math
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone

USERNAME = os.environ.get("GITHUB_USERNAME", "gauravmes9a11-alt")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS_DIR = os.path.join(REPO_ROOT, "assets")

LANG_COLORS = {
    "Python": "#3572A5",
    "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "C": "#555555",
    "C++": "#f34b7d",
    "Java": "#b07219",
    "Jupyter Notebook": "#DA5B0B",
    "Shell": "#89e051",
    "Makefile": "#427819",
}

PINNED_REPOS = [
    ("AeroPulse", "assets/pin-aeropulse.svg", "Real-time aerospace telemetry, propulsion modeling & flight analytics."),
    ("LAKD-Simulation", "assets/pin-lakd.svg", "Knowledge distillation simulation for autonomous UAV trajectory prediction."),
    ("PEIRL", "assets/pin-peirl.svg", "Physics-guided cross-modal satellite imagery retrieval for remote sensing."),
    ("Drowsiness-Detector", "assets/pin-drowsiness.svg", "MediaPipe EAR + Arduino microcontroller real-time safety alert system."),
    ("Maverick-AI", "assets/pin-maverick.svg", "Local RAG document intelligence platform with n8n & evidence retrieval."),
    ("Pump_Pulse", "assets/pin-pumppulse.svg", "Autonomous operations & anomaly-triage agent for fuel & EV forecourts."),
]


def http_get_text(url: str, extra_headers: dict[str, str] | None = None) -> str:
    headers = {"User-Agent": "gaurav-telemetry-generator/1.0"}
    if TOKEN and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {TOKEN}"
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="replace")


def http_get_json(url: str, extra_headers: dict[str, str] | None = None) -> dict | list:
    return json.loads(http_get_text(url, extra_headers))


def fetch_contributions() -> tuple[list[tuple[str, int]], int]:
    page = http_get_text(f"https://github.com/users/{USERNAME}/contributions")
    tips = dict(re.findall(r'for="(contribution-day-component-[^"]+)"[^>]*>([^<]+)</tool-tip>', page))
    cells = re.findall(
        r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*id="(contribution-day-component-[^"]+)"',
        page,
    )
    if not cells:
        raw = re.findall(
            r'id="(contribution-day-component-[^"]+)"[^>]*data-date="(\d{4}-\d{2}-\d{2})"',
            page,
        )
        cells = [(d, i) for i, d in raw]

    daily: list[tuple[str, int]] = []
    for date_str, comp_id in cells:
        tip = tips.get(comp_id, "")
        m = re.match(r"(\d+)\s+contribution", tip)
        count = int(m.group(1)) if m else 0
        daily.append((date_str, count))

    daily.sort(key=lambda x: x[0])

    m_total = re.search(r"([\d,]+)\s+contributions?\s+in\s+the\s+last\s+year", page)
    if m_total:
        total_year = int(m_total.group(1).replace(",", ""))
    else:
        total_year = sum(c for _, c in daily)

    return daily, total_year


def compute_streaks(daily: list[tuple[str, int]]) -> tuple[int, int]:
    longest = 0
    run = 0
    for _, c in daily:
        if c > 0:
            run += 1
            longest = max(longest, run)
        else:
            run = 0

    current = 0
    if daily:
        idx = len(daily) - 1
        # Allow today with 0 contributions if yesterday was active
        if daily[idx][1] == 0 and idx > 0 and daily[idx - 1][1] > 0:
            idx -= 1
        while idx >= 0 and daily[idx][1] > 0:
            current += 1
            idx -= 1
    return current, longest


def fetch_repos_and_user() -> tuple[dict, list[dict], dict[str, int], int, int]:
    user_data = http_get_json(f"https://api.github.com/users/{USERNAME}")
    repos = http_get_json(f"https://api.github.com/users/{USERNAME}/repos?per_page=100")

    lang_bytes: dict[str, int] = {}
    for repo in repos:
        if repo.get("fork"):
            continue
        try:
            langs = http_get_json(repo["languages_url"])
            for lang, size in langs.items():
                lang_bytes[lang] = lang_bytes.get(lang, 0) + int(size)
        except Exception:
            lang = repo.get("language")
            if lang:
                lang_bytes[lang] = lang_bytes.get(lang, 0) + max(int(repo.get("size", 1)), 1) * 1024

    commits_count = 0
    try:
        res = http_get_json(
            f"https://api.github.com/search/commits?q=author:{USERNAME}",
            {"Accept": "application/vnd.github.cloak-preview+json"},
        )
        commits_count = int(res.get("total_count", 0))
    except Exception:
        commits_count = 0

    pr_count = 0
    try:
        res = http_get_json(f"https://api.github.com/search/issues?q=author:{USERNAME}+type:pr")
        pr_count = int(res.get("total_count", 0))
    except Exception:
        pr_count = 0

    return user_data, repos, lang_bytes, commits_count, pr_count


def catmull_rom_path(points: list[tuple[float, float]], y_min: float, y_max: float) -> str:
    if not points:
        return ""
    if len(points) == 1:
        return f"M {points[0][0]:.1f} {points[0][1]:.1f}"
    d = [f"M {points[0][0]:.2f} {points[0][1]:.2f}"]
    for i in range(len(points) - 1):
        p0 = points[i - 1] if i > 0 else points[i]
        p1 = points[i]
        p2 = points[i + 1]
        p3 = points[i + 2] if i + 2 < len(points) else points[i + 1]

        cp1x = p1[0] + (p2[0] - p0[0]) / 6.0
        cp1y = min(max(p1[1] + (p2[1] - p0[1]) / 6.0, y_min), y_max)
        cp2x = p2[0] - (p3[0] - p1[0]) / 6.0
        cp2y = min(max(p2[1] - (p3[1] - p1[1]) / 6.0, y_min), y_max)
        d.append(f"C {cp1x:.2f} {cp1y:.2f}, {cp2x:.2f} {cp2y:.2f}, {p2[0]:.2f} {p2[1]:.2f}")
    return " ".join(d)


def build_activity_graph_svg(daily: list[tuple[str, int]], total_year: int) -> str:
    recent = daily[-31:] if len(daily) >= 31 else daily
    w, h = 900, 310
    pad_l, pad_r, pad_t, pad_b = 58, 34, 72, 48
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b

    counts = [c for _, c in recent]
    max_val = max(counts) if counts else 1
    y_top = max(4, int(math.ceil(max_val / 2.0) * 2))
    window_total = sum(counts)
    peak_val = max(counts) if counts else 0

    pts: list[tuple[float, float]] = []
    n = max(len(recent) - 1, 1)
    for i, (_, cnt) in enumerate(recent):
        x = pad_l + (i / n) * plot_w
        y = pad_t + plot_h - (cnt / y_top) * plot_h
        pts.append((x, y))

    line_d = catmull_rom_path(pts, pad_t, pad_t + plot_h)
    area_d = f"{line_d} L {pts[-1][0]:.2f} {pad_t + plot_h:.2f} L {pts[0][0]:.2f} {pad_t + plot_h:.2f} Z"

    # Y gridlines (5 steps)
    y_grid_svg = []
    for step in range(5):
        frac = step / 4.0
        yv = pad_t + plot_h - frac * plot_h
        val = int(round(frac * y_top))
        y_grid_svg.append(
            f'<line x1="{pad_l}" y1="{yv:.1f}" x2="{w - pad_r}" y2="{yv:.1f}" '
            f'stroke="#1e3a8a" stroke-width="1" stroke-dasharray="4 4" opacity="0.55"/>'
        )
        y_grid_svg.append(
            f'<text x="{pad_l - 10}" y="{yv + 4:.1f}" text-anchor="end" fill="#7dd3fc" '
            f'font-family="Segoe UI, Ubuntu, monospace" font-size="11">{val}</text>'
        )

    # X axis labels every 5 days
    x_labels_svg = []
    for i, (d_str, _) in enumerate(recent):
        if i % 5 == 0 or i == len(recent) - 1:
            x = pts[i][0]
            dt = datetime.strptime(d_str, "%Y-%m-%d")
            lbl = dt.strftime("%b %d")
            x_labels_svg.append(
                f'<line x1="{x:.1f}" y1="{pad_t}" x2="{x:.1f}" y2="{pad_t + plot_h}" '
                f'stroke="#1e3a8a" stroke-width="1" opacity="0.25"/>'
            )
            x_labels_svg.append(
                f'<text x="{x:.1f}" y="{h - 18}" text-anchor="middle" fill="#94a3b8" '
                f'font-family="Segoe UI, Ubuntu, monospace" font-size="10.5">{lbl}</text>'
            )

    # Data nodes
    dots_svg = []
    for i, (d_str, cnt) in enumerate(recent):
        x, y = pts[i]
        if cnt > 0:
            r = 4.2 if cnt == peak_val else 3.2
            fill = "#ffffff" if cnt == peak_val else "#38bdf8"
            dots_svg.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" stroke="#00b4ff" stroke-width="1.5"/>'
            )
            if cnt == peak_val:
                dots_svg.append(
                    f'<circle cx="{x:.1f}" cy="{y:.1f}" r="9" fill="none" stroke="#38bdf8" stroke-width="1.2" opacity="0.65">'
                    f'<animate attributeName="r" values="5;12;5" dur="2.6s" repeatCount="indefinite"/>'
                    f'<animate attributeName="opacity" values="0.8;0.1;0.8" dur="2.6s" repeatCount="indefinite"/>'
                    f'</circle>'
                )
        else:
            dots_svg.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2" fill="#1e3a8a" opacity="0.85"/>'
            )

    date_span = f"{recent[0][0]} to {recent[-1][0]}" if recent else "Last 31 Days"

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="{html.escape(USERNAME)} Contribution Telemetry Graph">
  <defs>
    <linearGradient id="agBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#070d20"/>
      <stop offset="100%" stop-color="#0a1128"/>
    </linearGradient>
    <linearGradient id="agArea" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#00b4ff" stop-opacity="0.45"/>
      <stop offset="70%" stop-color="#0284c7" stop-opacity="0.12"/>
      <stop offset="100%" stop-color="#0a1128" stop-opacity="0.0"/>
    </linearGradient>
    <filter id="agGlow" x="-15%" y="-15%" width="130%" height="130%">
      <feGaussianBlur stdDeviation="2.5" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
    <clipPath id="agPlotClip">
      <rect x="{pad_l - 8}" y="{pad_t - 10}" width="{plot_w + 16}" height="{plot_h + 20}"/>
    </clipPath>
  </defs>

  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="10" fill="url(#agBg)" stroke="#1e3a8a" stroke-width="1.5"/>
  <path d="M 16 1 L 80 1 M {w - 80} 1 L {w - 16} 1" stroke="#38bdf8" stroke-width="2" stroke-linecap="round"/>

  <!-- Header Telemetry -->
  <text x="26" y="32" fill="#00b4ff" font-family="Segoe UI, Ubuntu, sans-serif" font-weight="700" font-size="17">
    FLIGHT CONTRIBUTION TELEMETRY // {html.escape(USERNAME)}
  </text>
  <text x="26" y="51" fill="#94a3b8" font-family="Segoe UI, Ubuntu, monospace" font-size="11.5">
    WINDOW: {html.escape(date_span)} · 31-DAY OUTPUT: {window_total} · PEAK DAY: {peak_val} · ANNUAL: {total_year}
  </text>

  <g transform="translate({w - 165}, 18)">
    <rect width="140" height="24" rx="12" fill="#0f1f47" stroke="#1e3a8a"/>
    <circle cx="15" cy="12" r="4" fill="#22c55e">
      <animate attributeName="opacity" values="1;0.35;1" dur="2s" repeatCount="indefinite"/>
    </circle>
    <text x="26" y="16" fill="#e2e8f0" font-family="Segoe UI, Ubuntu, monospace" font-size="10.5" font-weight="600">SIGNAL: NOMINAL</text>
  </g>

  <!-- Grid -->
  {''.join(x_labels_svg)}
  {''.join(y_grid_svg)}
  <line x1="{pad_l}" y1="{pad_t + plot_h}" x2="{w - pad_r}" y2="{pad_t + plot_h}" stroke="#38bdf8" stroke-width="1.2" opacity="0.55"/>

  <!-- Curve + Area -->
  <g clip-path="url(#agPlotClip)">
    <path d="{area_d}" fill="url(#agArea)"/>
    <path d="{line_d}" fill="none" stroke="#00b4ff" stroke-width="2.8" stroke-linecap="round" filter="url(#agGlow)"/>
  </g>

  <!-- Data Points -->
  {''.join(dots_svg)}
</svg>
'''


def compute_rank(total_year: int, stars: int, prs: int, repos_count: int) -> tuple[str, float]:
    score = total_year * 1.0 + stars * 15.0 + prs * 12.0 + repos_count * 4.0
    if score >= 500:
        return "S", 0.92
    if score >= 320:
        return "A+", 0.85
    if score >= 220:
        return "A", 0.78
    if score >= 140:
        return "B+", 0.70
    return "B", 0.60


def build_stats_svg(
    user_data: dict,
    repos: list[dict],
    total_year: int,
    commits_count: int,
    pr_count: int,
    curr_streak: int,
    longest_streak: int,
) -> str:
    w, h = 450, 195
    own_repos = [r for r in repos if not r.get("fork")]
    total_stars = sum(int(r.get("stargazers_count", 0)) for r in repos)
    followers = int(user_data.get("followers", 0))
    display_commits = max(commits_count, total_year)

    rank_label, rank_pct = compute_rank(total_year, total_stars, pr_count, len(own_repos))
    radius = 36
    circumference = 2 * math.pi * radius
    dash_offset = circumference * (1.0 - rank_pct)

    rows = [
        ("Annual Contributions", str(total_year), "#38bdf8"),
        ("Total Commits (All-Time)", str(display_commits), "#00b4ff"),
        ("Owned / Public Repos", f"{len(own_repos)} / {len(repos)}", "#7dd3fc"),
        ("Pull Requests · Stars", f"{pr_count} PRs · {total_stars} ★", "#38bdf8"),
        ("Streak (Cur / Best) · Flw", f"{curr_streak}d / {longest_streak}d · {followers}", "#93c5fd"),
    ]

    row_svg = []
    for idx, (label, val, col) in enumerate(rows):
        y = 66 + idx * 25
        row_svg.append(
            f'<circle cx="28" cy="{y - 4}" r="3.2" fill="{col}"/>'
            f'<text x="40" y="{y}" fill="#cbd5e1" font-family="Segoe UI, Ubuntu, sans-serif" font-size="12.5" font-weight="600">{html.escape(label)}:</text>'
            f'<text x="290" y="{y}" text-anchor="end" fill="#ffffff" font-family="Segoe UI, Ubuntu, monospace" font-size="13" font-weight="700">{html.escape(val)}</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{html.escape(USERNAME)} GitHub Stats">
  <defs>
    <linearGradient id="stBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#070d20"/>
      <stop offset="100%" stop-color="#0a1128"/>
    </linearGradient>
  </defs>
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="8" fill="url(#stBg)" stroke="#1e3a8a" stroke-width="1.5"/>
  <line x1="16" y1="1" x2="130" y2="1" stroke="#00b4ff" stroke-width="2"/>

  <text x="24" y="32" fill="#00b4ff" font-family="Segoe UI, Ubuntu, sans-serif" font-size="16" font-weight="700">
    Gaurav's Flight Telemetry Stats
  </text>
  <line x1="24" y1="42" x2="295" y2="42" stroke="#1e3a8a" stroke-width="1"/>

  {''.join(row_svg)}

  <!-- Rank Gauge -->
  <g transform="translate(375, 102)">
    <circle cx="0" cy="0" r="{radius}" fill="none" stroke="#172554" stroke-width="6.5"/>
    <circle cx="0" cy="0" r="{radius}" fill="none" stroke="#00b4ff" stroke-width="6.5"
      stroke-dasharray="{circumference:.2f}" stroke-dashoffset="{dash_offset:.2f}"
      stroke-linecap="round" transform="rotate(-90)"/>
    <text x="0" y="6" text-anchor="middle" fill="#ffffff" font-family="Segoe UI, Ubuntu, sans-serif" font-size="22" font-weight="700">{rank_label}</text>
    <text x="0" y="54" text-anchor="middle" fill="#7dd3fc" font-family="Segoe UI, Ubuntu, monospace" font-size="10">FLIGHT GRADE</text>
  </g>
</svg>
'''


def build_top_langs_svg(lang_bytes: dict[str, int]) -> str:
    w, h = 400, 195
    sorted_langs = sorted(lang_bytes.items(), key=lambda x: x[1], reverse=True)[:6]
    total_bytes = sum(v for _, v in sorted_langs) or 1

    bar_x, bar_y, bar_w, bar_h = 24, 54, w - 48, 10
    segments = []
    cur_x = float(bar_x)
    for lang, b in sorted_langs:
        seg_w = (b / total_bytes) * bar_w
        color = LANG_COLORS.get(lang, "#38bdf8")
        segments.append(
            f'<rect x="{cur_x:.2f}" y="{bar_y}" width="{max(seg_w, 1.5):.2f}" height="{bar_h}" fill="{color}"/>'
        )
        cur_x += seg_w

    legend_svg = []
    for idx, (lang, b) in enumerate(sorted_langs):
        col_idx = idx % 2
        row_idx = idx // 2
        lx = 24 + col_idx * 185
        ly = 90 + row_idx * 30
        pct = (b / total_bytes) * 100.0
        color = LANG_COLORS.get(lang, "#38bdf8")
        display_name = "Jupyter" if lang == "Jupyter Notebook" else lang
        short_lang = display_name if len(display_name) <= 14 else display_name[:12] + ".."
        legend_svg.append(
            f'<circle cx="{lx + 5}" cy="{ly - 4}" r="4.5" fill="{color}"/>'
            f'<text x="{lx + 16}" y="{ly}" fill="#e2e8f0" font-family="Segoe UI, Ubuntu, sans-serif" font-size="12" font-weight="600">{html.escape(short_lang)}</text>'
            f'<text x="{lx + 165}" y="{ly}" text-anchor="end" fill="#7dd3fc" font-family="Segoe UI, Ubuntu, monospace" font-size="11.5">{pct:.1f}%</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="Most Used Languages">
  <defs>
    <linearGradient id="tlBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#070d20"/>
      <stop offset="100%" stop-color="#0a1128"/>
    </linearGradient>
    <clipPath id="tlBarClip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5"/>
    </clipPath>
  </defs>
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="8" fill="url(#tlBg)" stroke="#1e3a8a" stroke-width="1.5"/>
  <line x1="16" y1="1" x2="120" y2="1" stroke="#38bdf8" stroke-width="2"/>

  <text x="24" y="32" fill="#00b4ff" font-family="Segoe UI, Ubuntu, sans-serif" font-size="16" font-weight="700">
    Most Used Avionics Languages
  </text>

  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5" fill="#172554"/>
  <g clip-path="url(#tlBarClip)">
    {''.join(segments)}
  </g>

  {''.join(legend_svg)}
</svg>
'''


def wrap_text(text: str, max_chars: int = 56, max_lines: int = 2) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        candidate = (cur + " " + w).strip()
        if len(candidate) <= max_chars:
            cur = candidate
        else:
            if cur:
                lines.append(cur)
            cur = w
            if len(lines) == max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if len(lines) == max_lines and len(" ".join(words)) > len(" ".join(lines)):
        if len(lines[-1]) > max_chars - 3:
            lines[-1] = lines[-1][: max_chars - 3].rstrip() + "..."
        elif not lines[-1].endswith("..."):
            lines[-1] = lines[-1] + "..."
    return lines


def build_pin_card_svg(repo_info: dict, fallback_desc: str) -> str:
    w, h = 430, 134
    name = repo_info.get("name", "Repository")
    raw_desc = (repo_info.get("description") or "").strip()
    desc = raw_desc if len(raw_desc) >= 20 else fallback_desc
    lang = repo_info.get("language") or "Multi-Stack"
    stars = int(repo_info.get("stargazers_count", 0))
    forks = int(repo_info.get("forks_count", 0))
    lang_col = LANG_COLORS.get(lang, "#38bdf8")

    lines = wrap_text(desc, max_chars=56, max_lines=2)
    desc_svg = []
    for i, line in enumerate(lines):
        desc_svg.append(
            f'<text x="22" y="{62 + i * 19}" fill="#cbd5e1" font-family="Segoe UI, Ubuntu, sans-serif" font-size="12.2">{html.escape(line)}</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{html.escape(name)}">
  <defs>
    <linearGradient id="pinBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#070d20"/>
      <stop offset="100%" stop-color="#0a1128"/>
    </linearGradient>
  </defs>
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="8" fill="url(#pinBg)" stroke="#1e3a8a" stroke-width="1.5"/>
  <line x1="14" y1="1" x2="96" y2="1" stroke="#00b4ff" stroke-width="2"/>

  <!-- Repo Icon -->
  <g transform="translate(20, 20)" fill="none" stroke="#38bdf8" stroke-width="1.6">
    <path d="M4 2h9a1 1 0 0 1 1 1v11l-4-2.2L6 14V3a1 1 0 0 1 1-1z" stroke-linejoin="round"/>
  </g>
  <text x="42" y="34" fill="#00b4ff" font-family="Segoe UI, Ubuntu, sans-serif" font-size="15.5" font-weight="700">{html.escape(name)}</text>

  <rect x="{w - 86}" y="18" width="66" height="20" rx="10" fill="#0f1f47" stroke="#1e3a8a"/>
  <text x="{w - 53}" y="31.5" text-anchor="middle" fill="#7dd3fc" font-family="Segoe UI, Ubuntu, monospace" font-size="10">PUBLIC</text>

  {''.join(desc_svg)}

  <!-- Footer Metadata -->
  <circle cx="27" cy="111" r="5" fill="{lang_col}"/>
  <text x="38" y="115" fill="#e2e8f0" font-family="Segoe UI, Ubuntu, sans-serif" font-size="12">{html.escape(lang)}</text>

  <text x="175" y="115" fill="#94a3b8" font-family="Segoe UI, Ubuntu, monospace" font-size="12">★ {stars}</text>
  <text x="235" y="115" fill="#94a3b8" font-family="Segoe UI, Ubuntu, monospace" font-size="12">⑂ {forks}</text>
  <text x="{w - 20}" y="115" text-anchor="end" fill="#38bdf8" font-family="Segoe UI, Ubuntu, monospace" font-size="10.5">MISSION READY</text>
</svg>
'''


def main() -> None:
    os.makedirs(ASSETS_DIR, exist_ok=True)
    daily, total_year = fetch_contributions()
    curr_streak, longest_streak = compute_streaks(daily)
    user_data, repos, lang_bytes, commits_count, pr_count = fetch_repos_and_user()

    repo_map = {r["name"]: r for r in repos}

    outputs = {
        "assets/activity-graph.svg": build_activity_graph_svg(daily, total_year),
        "assets/github-stats.svg": build_stats_svg(
            user_data, repos, total_year, commits_count, pr_count, curr_streak, longest_streak
        ),
        "assets/top-langs.svg": build_top_langs_svg(lang_bytes),
    }

    for repo_name, out_rel, fallback_desc in PINNED_REPOS:
        info = repo_map.get(repo_name, {"name": repo_name, "description": fallback_desc, "language": "Python"})
        outputs[out_rel] = build_pin_card_svg(info, fallback_desc)

    for rel_path, svg_content in outputs.items():
        abs_path = os.path.join(REPO_ROOT, rel_path)
        with open(abs_path, "w", encoding="utf-8") as f:
            f.write(svg_content)
        print(f"Generated {rel_path} ({len(svg_content)} bytes)")


if __name__ == "__main__":
    main()
