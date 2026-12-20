#!/usr/bin/env python3
"""Generate animated dark-gradient GitHub profile SVGs using only Python stdlib.

Generates:
  - assets/hero.svg             Animated dark gradient hero panel
  - assets/stats-panel.svg      Live stats + top languages glass panel
  - assets/city-3d.svg          Isometric 3D contribution city + HUD stats
  - assets/fish-empty-days.svg  Animated fish that eats ONLY empty (0-commit) days

Works both live (fetching GitHub public endpoints) and offline via --local-* flags.
Zero external Python packages required.
"""

from __future__ import annotations

import argparse
import html as html_mod
import json
import math
import os
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple


DEFAULT_USERNAME = "vivek092002"
USER_AGENT = "vivek092002-profile-generator/1.0"

LANG_COLORS = {
    "Java": "#f89820",
    "CSS": "#663399",
    "TypeScript": "#3178c6",
    "JavaScript": "#f1e05a",
    "HTML": "#e34c26",
    "Python": "#3572a5",
    "Jupyter Notebook": "#da5b0b",
    "C#": "#178600",
    "Go": "#00add8",
    "Rust": "#dea584",
    "Shell": "#89e051",
    "Kotlin": "#a97bff",
    "SQL": "#e38c00",
}

LEVEL_COLORS_CITY = {
    # (top, left, right, glow_or_stroke)
    0: ("#172036", "#101729", "#0b101d", "#24304d"),
    1: ("#22d3ee", "#0e7490", "#084c61", "#22d3ee"),
    2: ("#34d399", "#059669", "#065f46", "#34d399"),
    3: ("#818cf8", "#4f46e5", "#3730a3", "#818cf8"),
    4: ("#f472b6", "#db2777", "#9d174d", "#f472b6"),
}

LEVEL_COLORS_GRID = {
    0: "#122038",
    1: "#0e7490",
    2: "#10b981",
    3: "#6366f1",
    4: "#ec4899",
}


def fetch_url(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="replace")


def load_data(
    username: str,
    local_user: Optional[str] = None,
    local_repos: Optional[str] = None,
    local_contribs: Optional[str] = None,
) -> Tuple[dict, list, str]:
    if local_user and Path(local_user).exists():
        user_data = json.loads(Path(local_user).read_text(encoding="utf-8"))
    else:
        user_data = json.loads(fetch_url(f"https://api.github.com/users/{username}"))

    if local_repos and Path(local_repos).exists():
        repos_data = json.loads(Path(local_repos).read_text(encoding="utf-8"))
    else:
        repos_data = json.loads(
            fetch_url(f"https://api.github.com/users/{username}/repos?per_page=100&sort=updated")
        )

    if local_contribs and Path(local_contribs).exists():
        contribs_html = Path(local_contribs).read_text(encoding="utf-8")
    else:
        contribs_html = fetch_url(f"https://github.com/users/{username}/contributions")

    return user_data, repos_data, contribs_html


def parse_contributions(contribs_html: str) -> Tuple[int, List[dict]]:
    # Map component id -> count from <tool-tip> tags
    id_to_count: Dict[str, int] = {}
    for comp_id, tip_text in re.findall(
        r'for="(contribution-day-component-[^"]+)"[^>]*>([^<]+)</tool-tip>',
        contribs_html,
    ):
        if "No contribution" in tip_text:
            id_to_count[comp_id] = 0
        else:
            m_cnt = re.search(r"(\d[\d,]*)\s+contribution", tip_text)
            id_to_count[comp_id] = int(m_cnt.group(1).replace(",", "")) if m_cnt else 0

    # Extract each <td> cell with data-date, id, data-level
    days: List[dict] = []
    for tag in re.findall(r"<td\b[^>]*data-date=\"\d{4}-\d{2}-\d{2}\"[^>]*>", contribs_html):
        m_date = re.search(r'data-date="(\d{4}-\d{2}-\d{2})"', tag)
        m_level = re.search(r'data-level="(\d+)"', tag)
        m_id = re.search(r'id="(contribution-day-component-[^"]+)"', tag)
        if not m_date or not m_level:
            continue
        date_str = m_date.group(1)
        level = int(m_level.group(1))
        comp_id = m_id.group(1) if m_id else ""
        count = id_to_count.get(comp_id, level)
        if level > 0 and count == 0:
            count = level
        days.append({"date": date_str, "level": level, "count": count})

    days.sort(key=lambda d: d["date"])

    m_total = re.search(r"([\d,]+)\s+contributions?\s+in\s+the\s+last\s+year", contribs_html)
    if m_total:
        total = int(m_total.group(1).replace(",", ""))
    else:
        total = sum(d["count"] for d in days)

    return total, days


def compute_stats(user_data: dict, repos_data: list, total_contribs: int, days: List[dict]) -> dict:
    non_fork = [r for r in repos_data if not r.get("fork")]
    stars = sum(int(r.get("stargazers_count", 0)) for r in non_fork)
    forks = sum(int(r.get("forks_count", 0)) for r in non_fork)

    lang_counts: Dict[str, int] = {}
    for r in non_fork:
        lang = r.get("language")
        if lang:
            lang_counts[lang] = lang_counts.get(lang, 0) + 1
    top_langs = sorted(lang_counts.items(), key=lambda x: (-x[1], x[0]))[:6]
    total_lang_repos = sum(c for _, c in top_langs) or 1

    active_days = sum(1 for d in days if d["count"] > 0)
    empty_days = sum(1 for d in days if d["count"] == 0)

    best_day = max(days, key=lambda d: d["count"]) if days else {"date": "-", "count": 0}

    # Streaks
    longest_streak = 0
    running = 0
    for d in days:
        if d["count"] > 0:
            running += 1
            if running > longest_streak:
                longest_streak = running
        else:
            running = 0

    current_streak = 0
    for d in reversed(days):
        if d["count"] > 0:
            current_streak += 1
        elif current_streak == 0 and d == days[-1]:
            # Allow today to be 0 without breaking yesterday's streak
            continue
        else:
            break

    # Best month
    month_totals: Dict[str, int] = {}
    for d in days:
        mk = d["date"][:7]
        month_totals[mk] = month_totals.get(mk, 0) + d["count"]
    best_month_key, best_month_val = max(month_totals.items(), key=lambda x: x[1]) if month_totals else ("-", 0)
    try:
        best_month_label = datetime.strptime(best_month_key, "%Y-%m").strftime("%b %Y")
    except ValueError:
        best_month_label = best_month_key

    try:
        best_day_label = datetime.strptime(best_day["date"], "%Y-%m-%d").strftime("%b %d")
    except ValueError:
        best_day_label = best_day["date"]

    updated_at = datetime.now(timezone.utc).strftime("%b %d, %Y")

    return {
        "username": user_data.get("login", DEFAULT_USERNAME),
        "name": (user_data.get("name") or user_data.get("login") or DEFAULT_USERNAME).upper(),
        "location": (user_data.get("location") or "India").title(),
        "public_repos": int(user_data.get("public_repos", len(repos_data))),
        "non_fork_repos": len(non_fork),
        "followers": int(user_data.get("followers", 0)),
        "following": int(user_data.get("following", 0)),
        "stars": stars,
        "forks": forks,
        "total_contribs": total_contribs,
        "active_days": active_days,
        "empty_days": empty_days,
        "total_days": len(days),
        "longest_streak": longest_streak,
        "current_streak": current_streak,
        "best_day_count": best_day["count"],
        "best_day_label": best_day_label,
        "best_month_label": best_month_label,
        "best_month_val": best_month_val,
        "top_langs": top_langs,
        "total_lang_repos": total_lang_repos,
        "updated_at": updated_at,
    }


def esc(text: object) -> str:
    return html_mod.escape(str(text))


def generate_hero_svg(stats: dict) -> str:
    name = esc(stats["name"])
    username = esc(stats["username"])
    location = esc(stats["location"])
    updated = esc(stats["updated_at"])

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="220" viewBox="0 0 900 220" role="img" aria-label="{name} GitHub Profile Banner">
  <defs>
    <linearGradient id="heroBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#050816"/>
      <stop offset="48%" stop-color="#0c1230"/>
      <stop offset="100%" stop-color="#190e38"/>
    </linearGradient>
    <linearGradient id="titleGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#67e8f9"/>
      <stop offset="45%" stop-color="#a78bfa"/>
      <stop offset="100%" stop-color="#f472b6"/>
    </linearGradient>
    <linearGradient id="borderGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#22d3ee" stop-opacity="0.7"/>
      <stop offset="50%" stop-color="#8b5cf6" stop-opacity="0.45"/>
      <stop offset="100%" stop-color="#ec4899" stop-opacity="0.7"/>
    </linearGradient>
    <radialGradient id="orbCyan" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#22d3ee" stop-opacity="0.34"/>
      <stop offset="100%" stop-color="#22d3ee" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="orbPink" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#ec4899" stop-opacity="0.28"/>
      <stop offset="100%" stop-color="#ec4899" stop-opacity="0"/>
    </radialGradient>
    <pattern id="heroGrid" width="32" height="32" patternUnits="userSpaceOnUse">
      <path d="M 32 0 L 0 0 0 32" fill="none" stroke="#94a3b8" stroke-opacity="0.06" stroke-width="1"/>
    </pattern>
    <clipPath id="heroClip">
      <rect x="1" y="1" width="898" height="218" rx="18"/>
    </clipPath>
  </defs>

  <style>
    .orb1 {{ animation: floatA 9s ease-in-out infinite; }}
    .orb2 {{ animation: floatB 11s ease-in-out infinite; }}
    .pulse {{ animation: pulseDot 2.2s ease-in-out infinite; }}
    .cursor {{ animation: blink 1s step-end infinite; }}
    .scan {{ animation: sweep 7s linear infinite; }}
    @keyframes floatA {{
      0%, 100% {{ transform: translate(0px, 0px); }}
      50% {{ transform: translate(24px, -16px); }}
    }}
    @keyframes floatB {{
      0%, 100% {{ transform: translate(0px, 0px); }}
      50% {{ transform: translate(-26px, 18px); }}
    }}
    @keyframes pulseDot {{
      0%, 100% {{ opacity: 1; r: 4.5px; }}
      50% {{ opacity: 0.45; r: 6.5px; }}
    }}
    @keyframes blink {{
      0%, 50% {{ opacity: 1; }}
      51%, 100% {{ opacity: 0; }}
    }}
    @keyframes sweep {{
      0% {{ transform: translateX(-260px); opacity: 0; }}
      15% {{ opacity: 0.35; }}
      85% {{ opacity: 0.35; }}
      100% {{ transform: translateX(960px); opacity: 0; }}
    }}
  </style>

  <g clip-path="url(#heroClip)">
    <rect width="900" height="220" rx="18" fill="url(#heroBg)"/>
    <rect width="900" height="220" fill="url(#heroGrid)"/>
    <circle class="orb1" cx="170" cy="40" r="180" fill="url(#orbCyan)"/>
    <circle class="orb2" cx="760" cy="185" r="200" fill="url(#orbPink)"/>
    <rect class="scan" x="0" y="0" width="160" height="220" fill="#67e8f9" opacity="0.06" transform="skewX(-18)"/>

    <!-- Decorative skyline silhouettes on right -->
    <g opacity="0.22" fill="#818cf8">
      <rect x="690" y="138" width="14" height="82" rx="2"/>
      <rect x="710" y="106" width="18" height="114" rx="2" fill="#22d3ee"/>
      <rect x="734" y="128" width="14" height="92" rx="2"/>
      <rect x="754" y="84" width="22" height="136" rx="2" fill="#a78bfa"/>
      <rect x="782" y="118" width="16" height="102" rx="2" fill="#f472b6"/>
      <rect x="804" y="96" width="20" height="124" rx="2" fill="#22d3ee"/>
      <rect x="830" y="136" width="14" height="84" rx="2"/>
      <rect x="850" y="112" width="18" height="108" rx="2" fill="#818cf8"/>
    </g>

    <!-- Live badge -->
    <rect x="40" y="32" width="196" height="26" rx="13" fill="#0f172a" fill-opacity="0.72" stroke="#334155" stroke-width="1"/>
    <circle class="pulse" cx="58" cy="45" r="4.5" fill="#34d399"/>
    <text x="71" y="49" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10.5" font-weight="600" letter-spacing="0.8" fill="#cbd5e1">LIVE · UPDATED {updated.upper()}</text>

    <!-- Main heading -->
    <text x="40" y="114" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif" font-size="48" font-weight="800" letter-spacing="1.2" fill="url(#titleGrad)">{name}</text>

    <!-- Handle + Location -->
    <text x="42" y="146" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="15" font-weight="500" fill="#94a3b8">@{username}  ·  {location}  ·  Building Full-Stack Systems</text>

    <!-- Terminal tagline -->
    <rect x="40" y="164" width="520" height="32" rx="8" fill="#070b1a" fill-opacity="0.78" stroke="#1e293b" stroke-width="1"/>
    <text x="56" y="185" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="13" fill="#22d3ee">&gt;</text>
    <text x="72" y="185" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="13" fill="#e2e8f0">Java · Spring Boot · MySQL · TypeScript · React</text>
    <rect class="cursor" x="458" y="173" width="8" height="15" rx="1" fill="#f472b6"/>
  </g>

  <rect x="1" y="1" width="898" height="218" rx="18" fill="none" stroke="url(#borderGrad)" stroke-width="1.5"/>
</svg>'''


def generate_stats_panel_svg(stats: dict) -> str:
    # 4 metric cards + language bars panel
    cards = [
        ("CONTRIBUTIONS (1Y)", str(stats["total_contribs"]), "#67e8f9", f'{stats["active_days"]} active days'),
        ("PUBLIC REPOS", str(stats["public_repos"]), "#a78bfa", f'{stats["non_fork_repos"]} original repos'),
        ("LONGEST STREAK", f'{stats["longest_streak"]}d', "#34d399", f'Best: {stats["best_day_count"]} on {stats["best_day_label"]}'),
        ("FOLLOWERS / STARS", f'{stats["followers"]} / {stats["stars"]}', "#f472b6", f'{stats["following"]} following'),
    ]

    card_svgs = []
    for idx, (label, value, accent, sub) in enumerate(cards):
        col = idx % 2
        row = idx // 2
        x = 24 + col * 212
        y = 24 + row * 98
        card_svgs.append(f'''
    <g transform="translate({x}, {y})">
      <rect width="198" height="84" rx="14" fill="#0b1124" fill-opacity="0.88" stroke="#1e293b" stroke-width="1"/>
      <rect x="0" y="16" width="3.5" height="52" rx="2" fill="{accent}"/>
      <text x="16" y="25" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="9.5" font-weight="600" letter-spacing="0.9" fill="#94a3b8">{esc(label)}</text>
      <text x="16" y="57" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif" font-size="29" font-weight="800" fill="#f8fafc">{esc(value)}</text>
      <text x="16" y="74" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10" fill="{accent}" opacity="0.9">{esc(sub)}</text>
    </g>''')

    # Language bars on the right half
    lang_svgs = []
    bar_x = 468
    bar_w = 396
    start_y = 66
    for i, (lang, count) in enumerate(stats["top_langs"][:5]):
        pct = round((count / stats["total_lang_repos"]) * 100)
        color = LANG_COLORS.get(lang, "#818cf8")
        fill_w = max(8, round((count / stats["total_lang_repos"]) * (bar_w - 28)))
        ly = start_y + i * 27
        delay = round(i * 0.12, 2)
        lang_svgs.append(f'''
    <g transform="translate({bar_x + 14}, {ly})">
      <text x="0" y="0" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif" font-size="11.5" font-weight="600" fill="#e2e8f0">{esc(lang)}</text>
      <text x="{bar_w - 28}" y="0" text-anchor="end" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10.5" fill="#94a3b8">{pct}% ({count})</text>
      <rect x="0" y="6" width="{bar_w - 28}" height="7" rx="3.5" fill="#1e293b"/>
      <rect x="0" y="6" width="0" height="7" rx="3.5" fill="{color}">
        <animate attributeName="width" from="0" to="{fill_w}" dur="0.9s" begin="{delay}s" fill="freeze"/>
      </rect>
    </g>''')

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="230" viewBox="0 0 900 230" role="img" aria-label="GitHub Stats and Top Languages">
  <defs>
    <linearGradient id="statsBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#060a18"/>
      <stop offset="55%" stop-color="#0d1430"/>
      <stop offset="100%" stop-color="#170f32"/>
    </linearGradient>
    <linearGradient id="statsBorder" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.55"/>
      <stop offset="50%" stop-color="#8b5cf6" stop-opacity="0.4"/>
      <stop offset="100%" stop-color="#f472b6" stop-opacity="0.55"/>
    </linearGradient>
  </defs>

  <rect x="1" y="1" width="898" height="228" rx="18" fill="url(#statsBg)" stroke="url(#statsBorder)" stroke-width="1.5"/>

  {''.join(card_svgs)}

  <!-- Right glass panel: Top Languages -->
  <rect x="468" y="24" width="408" height="182" rx="14" fill="#0b1124" fill-opacity="0.88" stroke="#1e293b" stroke-width="1"/>
  <text x="482" y="45" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10.5" font-weight="700" letter-spacing="1" fill="#a78bfa">TOP LANGUAGES · BY REPOS</text>
  <text x="862" y="45" text-anchor="end" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="9.5" fill="#64748b">LIVE API</text>
  {''.join(lang_svgs)}
</svg>'''


def group_into_weeks(days: List[dict]) -> List[List[Optional[dict]]]:
    if not days:
        return []
    # Align first day to Sunday (weekday 0 = Sunday)
    first_dt = datetime.strptime(days[0]["date"], "%Y-%m-%d")
    pad_start = (first_dt.weekday() + 1) % 7
    padded: List[Optional[dict]] = [None] * pad_start + list(days)
    weeks: List[List[Optional[dict]]] = []
    for i in range(0, len(padded), 7):
        chunk = padded[i : i + 7]
        if len(chunk) < 7:
            chunk += [None] * (7 - len(chunk))
        weeks.append(chunk)
    return weeks


def generate_city_3d_svg(stats: dict, days: List[dict]) -> str:
    weeks = group_into_weeks(days)
    n_weeks = len(weeks)
    n_rows = 7

    width, height = 900, 470
    # Isometric projection parameters tuned to fill the wide 900x470 canvas gracefully
    tile_w = 13.6
    tile_h = 6.8
    origin_x = 128.0
    origin_y = 264.0

    def iso(gx: float, gy: float, gz: float = 0.0) -> Tuple[float, float]:
        sx = origin_x + (gx - gy) * (tile_w * 0.5)
        sy = origin_y + (gx + gy) * (tile_h * 0.5) - gz
        return sx, sy

    # Wait: with 53 weeks (x: 0..52) and 7 days (y: 0..6), let's tilt nicely diagonally across canvas
    # Let's compute exact bounds and center automatically!
    raw_xs, raw_ys = [], []
    for wx in range(n_weeks):
        for dy in range(n_rows):
            sx = (wx - dy) * (tile_w * 0.5)
            sy = (wx + dy) * (tile_h * 0.5)
            raw_xs.append(sx)
            raw_ys.append(sy)
    min_x, max_x = min(raw_xs), max(raw_xs)
    min_y, max_y = min(raw_ys), max(raw_ys)

    # Center horizontally and place slightly lower to leave room for header/skyline height
    origin_x = (width / 2.0) - (min_x + max_x) / 2.0
    origin_y = 228.0 - (min_y + max_y) / 2.0

    # Wait: swap axis orientation so the long 53-week strip runs LEFT-BOTTOM -> RIGHT-TOP (classic GitHub 3D Skyline!)
    # That makes the skyline super dramatic and fills the entire 900px width beautifully.
    tile_w = 14.0
    tile_h = 7.2

    def iso_skyline(wx: float, dy: float, gz: float = 0.0) -> Tuple[float, float]:
        # wx goes left->right (+x, -y), dy goes back->front (+x, +y)
        sx = (wx + dy) * (tile_w * 0.5)
        sy = (-wx * 0.48 + dy) * (tile_h * 0.5) - gz
        return sx, sy

    # Actually let's use exact orthogonal diamond axes:
    # u_x = (+dx_w, -dy_w), u_y = (+dx_d, +dy_d)
    wx_dx, wx_dy = 13.8, -3.55
    dy_dx, dy_dy = 11.4, 7.6

    # Compute base bounds
    b_xs, b_ys = [], []
    for wx in (0, n_weeks):
        for dy in (0, n_rows):
            b_xs.append(wx * wx_dx + dy * dy_dx)
            b_ys.append(wx * wx_dy + dy * dy_dy)
    shift_x = (width / 2.0) - (min(b_xs) + max(b_xs)) / 2.0
    shift_y = 302.0 - (min(b_ys) + max(b_ys)) / 2.0

    def pt(wx: float, dy: float, gz: float = 0.0) -> Tuple[float, float]:
        return (
            shift_x + wx * wx_dx + dy * dy_dx,
            shift_y + wx * wx_dy + dy * dy_dy - gz,
        )

    def fmt_pts(pts: List[Tuple[float, float]]) -> str:
        return " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)

    # Platform slab (thick glowing base plinth)
    slab_depth = 14.0
    p00 = pt(-0.4, -0.4, 0)
    p10 = pt(n_weeks + 0.4, -0.4, 0)
    p11 = pt(n_weeks + 0.4, n_rows + 0.4, 0)
    p01 = pt(-0.4, n_rows + 0.4, 0)

    b01 = (p01[0], p01[1] + slab_depth)
    b11 = (p11[0], p11[1] + slab_depth)
    b10 = (p10[0], p10[1] + slab_depth)

    # Painter's algorithm: draw back-to-front (smaller screen y first, i.e., dy asc, wx desc)
    max_count = max((d["count"] for d in days), default=1) or 1
    buildings: List[str] = []
    windows_svg: List[str] = []

    gap = 0.14
    for dy in range(n_rows):
        for wx in range(n_weeks - 1, -1, -1):
            day = weeks[wx][dy]
            if day is None:
                continue
            level = day["level"]
            count = day["count"]
            top_c, left_c, right_c, stroke_c = LEVEL_COLORS_CITY.get(level, LEVEL_COLORS_CITY[0])

            if count == 0:
                h = 3.2
            else:
                # Non-linear dramatic height curve so both small & peak commits look great
                ratio = count / max_count
                h = 14.0 + (ratio ** 0.72) * 108.0

            c00 = pt(wx + gap, dy + gap, h)
            c10 = pt(wx + 1 - gap, dy + gap, h)
            c11 = pt(wx + 1 - gap, dy + 1 - gap, h)
            c01 = pt(wx + gap, dy + 1 - gap, h)

            f01 = pt(wx + gap, dy + 1 - gap, 0)
            f11 = pt(wx + 1 - gap, dy + 1 - gap, 0)
            f10 = pt(wx + 1 - gap, dy + gap, 0)

            stroke_op = "0.65" if level > 0 else "0.45"
            stroke_w = "0.55" if level > 0 else "0.35"

            # Left/front face (facing viewer-left)
            buildings.append(
                f'<polygon points="{fmt_pts([c01, c11, f11, f01])}" fill="{left_c}" stroke="#050814" stroke-width="0.3"/>'
            )
            # Right face (facing viewer-right)
            buildings.append(
                f'<polygon points="{fmt_pts([c11, c10, f10, f11])}" fill="{right_c}" stroke="#050814" stroke-width="0.3"/>'
            )
            # Top roof face
            buildings.append(
                f'<polygon points="{fmt_pts([c00, c10, c11, c01])}" fill="{top_c}" stroke="{stroke_c}" stroke-opacity="{stroke_op}" stroke-width="{stroke_w}"/>'
            )

            # Tiny illuminated skyscraper windows on tall towers
            if h >= 32:
                rows_win = min(6, int(h // 15))
                for r in range(rows_win):
                    wz = h - 9 - r * 12
                    if wz < 8:
                        break
                    w0 = pt(wx + 0.32, dy + 1 - gap, wz)
                    w1 = pt(wx + 0.72, dy + 1 - gap, wz)
                    windows_svg.append(
                        f'<line x1="{w0[0]:.1f}" y1="{w0[1]:.1f}" x2="{w1[0]:.1f}" y2="{w1[1]:.1f}" stroke="#fef9c3" stroke-opacity="0.72" stroke-width="1.3"/>'
                    )

            # Peak beacon glow on the tallest day(s)
            if count == max_count and count > 0:
                bx, by = pt(wx + 0.5, dy + 0.5, h + 10)
                buildings.append(
                    f'<line x1="{bx:.1f}" y1="{by + 10:.1f}" x2="{bx:.1f}" y2="{by:.1f}" stroke="#f9a8d4" stroke-width="1.2"/>'
                )
                buildings.append(
                    f'<circle class="beacon" cx="{bx:.1f}" cy="{by:.1f}" r="3.2" fill="#f9a8d4"/>'
                )

    # Subtle ambient stars
    stars_svg = []
    for i in range(34):
        sx = (i * 97 + 41) % (width - 60) + 30
        sy = (i * 53 + 29) % 190 + 18
        r = 0.8 + (i % 3) * 0.45
        op = 0.25 + (i % 4) * 0.14
        stars_svg.append(f'<circle cx="{sx}" cy="{sy}" r="{r:.1f}" fill="#e2e8f0" opacity="{op:.2f}"/>')

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="3D Contribution City for {esc(stats['username'])}">
  <defs>
    <linearGradient id="cityBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#050816"/>
      <stop offset="52%" stop-color="#0a1026"/>
      <stop offset="100%" stop-color="#170b33"/>
    </linearGradient>
    <linearGradient id="cityBorder" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#22d3ee" stop-opacity="0.6"/>
      <stop offset="50%" stop-color="#8b5cf6" stop-opacity="0.45"/>
      <stop offset="100%" stop-color="#ec4899" stop-opacity="0.6"/>
    </linearGradient>
    <radialGradient id="cityGlow" cx="50%" cy="62%" r="48%">
      <stop offset="0%" stop-color="#4f46e5" stop-opacity="0.32"/>
      <stop offset="55%" stop-color="#06b6d4" stop-opacity="0.12"/>
      <stop offset="100%" stop-color="#050816" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="slabTop" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#111a34"/>
      <stop offset="100%" stop-color="#0b1224"/>
    </linearGradient>
    <linearGradient id="slabEdge" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#22d3ee"/>
      <stop offset="50%" stop-color="#8b5cf6"/>
      <stop offset="100%" stop-color="#ec4899"/>
    </linearGradient>
  </defs>

  <style>
    .beacon {{ animation: ping 2s ease-in-out infinite; }}
    @keyframes ping {{
      0%, 100% {{ opacity: 1; r: 3.2px; }}
      50% {{ opacity: 0.35; r: 6.2px; }}
    }}
  </style>

  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="18" fill="url(#cityBg)" stroke="url(#cityBorder)" stroke-width="1.5"/>
  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="18" fill="url(#cityGlow)"/>

  <!-- Stars -->
  <g>{''.join(stars_svg)}</g>

  <!-- Title Header -->
  <text x="30" y="38" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="11" font-weight="700" letter-spacing="1.4" fill="#67e8f9">3D CONTRIBUTION CITY</text>
  <text x="30" y="59" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif" font-size="22" font-weight="800" fill="#f8fafc">@{esc(stats['username'])} Skyline · Past 365 Days</text>

  <!-- Right Legend -->
  <g transform="translate(652, 34)">
    <text x="0" y="9" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10" fill="#94a3b8">HEIGHT</text>
    <rect x="48" y="0" width="12" height="12" rx="3" fill="#172036" stroke="#24304d"/>
    <rect x="66" y="0" width="12" height="12" rx="3" fill="#22d3ee"/>
    <rect x="84" y="0" width="12" height="12" rx="3" fill="#34d399"/>
    <rect x="102" y="0" width="12" height="12" rx="3" fill="#818cf8"/>
    <rect x="120" y="0" width="12" height="12" rx="3" fill="#f472b6"/>
    <text x="140" y="9" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10" fill="#94a3b8">PEAK ({stats['best_day_count']})</text>
  </g>

  <!-- Isometric Base Platform -->
  <polygon points="{fmt_pts([p01, p11, b11, b01])}" fill="#0c152d" stroke="#22d3ee" stroke-opacity="0.35" stroke-width="0.8"/>
  <polygon points="{fmt_pts([p11, p10, b10, b11])}" fill="#070d1e" stroke="#ec4899" stroke-opacity="0.35" stroke-width="0.8"/>
  <polygon points="{fmt_pts([p00, p10, p11, p01])}" fill="url(#slabTop)" stroke="url(#slabEdge)" stroke-opacity="0.7" stroke-width="1.1"/>

  <!-- 3D Contribution Buildings -->
  <g>{''.join(buildings)}</g>
  <g>{''.join(windows_svg)}</g>

  <!-- Floating Bottom HUD Stats Bar -->
  <g transform="translate(26, 398)">
    <rect width="848" height="50" rx="12" fill="#070c1c" fill-opacity="0.88" stroke="#1e293b" stroke-width="1"/>
    <g transform="translate(28, 17)">
      <text x="0" y="0" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="9.5" fill="#94a3b8">TOTAL COMMITS</text>
      <text x="0" y="21" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif" font-size="18" font-weight="800" fill="#67e8f9">{stats['total_contribs']}</text>
    </g>
    <line x1="176" y1="10" x2="176" y2="40" stroke="#1e293b"/>
    <g transform="translate(202, 17)">
      <text x="0" y="0" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="9.5" fill="#94a3b8">ACTIVE DAYS</text>
      <text x="0" y="21" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif" font-size="18" font-weight="800" fill="#34d399">{stats['active_days']} / {stats['total_days']}</text>
    </g>
    <line x1="364" y1="10" x2="364" y2="40" stroke="#1e293b"/>
    <g transform="translate(390, 17)">
      <text x="0" y="0" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="9.5" fill="#94a3b8">LONGEST STREAK</text>
      <text x="0" y="21" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif" font-size="18" font-weight="800" fill="#a78bfa">{stats['longest_streak']} days</text>
    </g>
    <line x1="538" y1="10" x2="538" y2="40" stroke="#1e293b"/>
    <g transform="translate(564, 17)">
      <text x="0" y="0" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="9.5" fill="#94a3b8">PEAK DAY</text>
      <text x="0" y="21" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif" font-size="18" font-weight="800" fill="#f472b6">{stats['best_day_count']} ({stats['best_day_label']})</text>
    </g>
    <line x1="704" y1="10" x2="704" y2="40" stroke="#1e293b"/>
    <g transform="translate(724, 17)">
      <text x="0" y="0" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="9.5" fill="#94a3b8">BEST MONTH</text>
      <text x="0" y="21" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif" font-size="16" font-weight="800" fill="#fde68a">{stats['best_month_label']}</text>
    </g>
  </g>
</svg>'''


def generate_fish_empty_days_svg(stats: dict, days: List[dict]) -> str:
    weeks = group_into_weeks(days)
    n_weeks = len(weeks)
    width, height = 900, 265

    cell = 11.4
    gap = 3.2
    step = cell + gap
    grid_w = n_weeks * step - gap
    grid_x = (width - grid_w) / 2.0
    grid_y = 84.0

    # Collect grid cells and build a serpentine fish path visiting ONLY empty (count == 0) days!
    cells_svg: List[str] = []
    empty_waypoints: List[Tuple[float, float]] = []

    for wx in range(n_weeks):
        # Serpentine vertical order so the fish flows smoothly up/down each column
        row_order = range(7) if wx % 2 == 0 else range(6, -1, -1)
        for dy in row_order:
            day = weeks[wx][dy]
            if day is None:
                continue
            cx = grid_x + wx * step
            cy = grid_y + dy * step
            if day["count"] == 0:
                empty_waypoints.append((cx + cell / 2.0, cy + cell / 2.0))

    # Build normalized time fractions for each empty cell along the loop
    dur = 26.0  # seconds for full sweep
    total_empty = len(empty_waypoints) or 1
    empty_pos_to_idx = {
        (round(x, 1), round(y, 1)): idx for idx, (x, y) in enumerate(empty_waypoints)
    }

    # Generate static cells (active days stay bright & untouched!) and animated empty cells
    for wx in range(n_weeks):
        for dy in range(7):
            day = weeks[wx][dy]
            if day is None:
                continue
            cx = grid_x + wx * step
            cy = grid_y + dy * step
            level = day["level"]
            color = LEVEL_COLORS_GRID.get(level, LEVEL_COLORS_GRID[0])

            if day["count"] > 0:
                # Active day: protected coral block with subtle bright border — NEVER eaten!
                cells_svg.append(
                    f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="2.6" fill="{color}" stroke="#e0f2fe" stroke-opacity="0.28" stroke-width="0.6"/>'
                )
            else:
                # Empty day: gets eaten right as the fish reaches it, then respawns at loop end
                idx = empty_pos_to_idx[(round(cx + cell / 2.0, 1), round(cy + cell / 2.0, 1))]
                t = (idx / total_empty) * 0.92
                t_pre = max(0.0, t - 0.008)
                t_post = min(0.95, t + 0.006)
                t_reset = 0.985
                key_times = f"0;{t_pre:.4f};{t:.4f};{t_post:.4f};{t_reset:.4f};1"
                op_vals = "1;1;0.9;0.08;0.08;1"
                cells_svg.append(
                    f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="2.6" fill="{color}" stroke="#1e3a5f" stroke-opacity="0.65" stroke-width="0.5">'
                    f'<animate attributeName="opacity" values="{op_vals}" keyTimes="{key_times}" dur="{dur}s" repeatCount="indefinite"/>'
                    f'</rect>'
                )

    # Sample waypoints so the motion path is compact & smooth while still strictly on empty cells
    # (Skip active cells completely — the path connects only empty-day centers!)
    sample_step = 1 if len(empty_waypoints) <= 320 else 2
    path_points = empty_waypoints[::sample_step]
    if empty_waypoints and path_points[-1] != empty_waypoints[-1]:
        path_points.append(empty_waypoints[-1])

    if path_points:
        start_x, start_y = path_points[0]
        path_d = f"M {start_x:.1f},{start_y:.1f} " + " ".join(
            f"L {x:.1f},{y:.1f}" for x, y in path_points[1:]
        )
    else:
        path_d = f"M {grid_x:.1f},{grid_y:.1f} L {grid_x + grid_w:.1f},{grid_y:.1f}"

    # Subtle ambient rising ocean bubbles
    bubbles = []
    for i in range(14):
        bx = 42 + i * 62
        by = 240 - (i % 3) * 18
        r = 2.0 + (i % 3) * 1.1
        bdur = 5.5 + (i % 4) * 1.4
        bdel = (i * 0.7) % 4.0
        bubbles.append(
            f'<circle cx="{bx}" cy="{by}" r="{r:.1f}" fill="none" stroke="#67e8f9" stroke-opacity="0.28" stroke-width="1">'
            f'<animate attributeName="cy" from="{by}" to="54" dur="{bdur:.1f}s" begin="{bdel:.1f}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0;0.35;0.35;0" dur="{bdur:.1f}s" begin="{bdel:.1f}s" repeatCount="indefinite"/>'
            f'</circle>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Animated fish eating only empty contribution days">
  <defs>
    <linearGradient id="oceanBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#040814"/>
      <stop offset="50%" stop-color="#07152c"/>
      <stop offset="100%" stop-color="#0d1030"/>
    </linearGradient>
    <linearGradient id="oceanBorder" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#06b6d4" stop-opacity="0.65"/>
      <stop offset="55%" stop-color="#3b82f6" stop-opacity="0.4"/>
      <stop offset="100%" stop-color="#a855f7" stop-opacity="0.65"/>
    </linearGradient>
    <linearGradient id="fishBody" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#f472b6"/>
      <stop offset="50%" stop-color="#fb923c"/>
      <stop offset="100%" stop-color="#fde047"/>
    </linearGradient>
    <radialGradient id="fishGlow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.35"/>
      <stop offset="100%" stop-color="#38bdf8" stop-opacity="0"/>
    </radialGradient>
    <path id="fishRoute" d="{path_d}"/>
  </defs>

  <style>
    .tail {{ transform-origin: -8px 0px; animation: wag 0.28s ease-in-out infinite alternate; }}
    .jaw {{ animation: chomp 0.35s ease-in-out infinite alternate; }}
    @keyframes wag {{
      from {{ transform: rotate(-18deg); }}
      to {{ transform: rotate(18deg); }}
    }}
    @keyframes chomp {{
      from {{ d: path("M 8,-2 L 13,0 L 8,2 Z"); }}
      to {{ d: path("M 8,-4.5 L 13,0 L 8,4.5 Z"); }}
    }}
  </style>

  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="18" fill="url(#oceanBg)" stroke="url(#oceanBorder)" stroke-width="1.5"/>

  <!-- Subtle rising ocean bubbles -->
  <g>{''.join(bubbles)}</g>

  <!-- Header -->
  <text x="30" y="36" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="11" font-weight="700" letter-spacing="1.4" fill="#38bdf8">CONTRIBUTION REEF · EMPTY-DAY FEEDER</text>
  <text x="30" y="57" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif" font-size="19" font-weight="800" fill="#f8fafc">Fish eats ONLY 0-commit days — active days stay untouched</text>

  <!-- Status Pill -->
  <rect x="646" y="26" width="224" height="28" rx="14" fill="#0b1830" stroke="#1e3a5f" stroke-width="1"/>
  <text x="758" y="44" text-anchor="middle" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10.5" font-weight="600" fill="#7dd3fc">{stats['empty_days']} EMPTY  ·  {stats['active_days']} PROTECTED</text>

  <!-- Contribution Reef Grid -->
  <g>{''.join(cells_svg)}</g>

  <!-- Animated Neon Fish strictly traversing empty days -->
  <g>
    <animateMotion dur="{dur}s" repeatCount="indefinite" rotate="auto">
      <mpath href="#fishRoute"/>
    </animateMotion>
    <!-- Soft underwater halo around fish -->
    <circle cx="0" cy="0" r="18" fill="url(#fishGlow)"/>
    <!-- Wagging tail -->
    <g class="tail">
      <path d="M -7,0 L -15,-6.5 L -13,0 L -15,6.5 Z" fill="#ec4899"/>
    </g>
    <!-- Dorsal & bottom fins -->
    <path d="M -2,-5.5 L -6,-10 L 3,-6 Z" fill="#fb7185"/>
    <path d="M -1,5.5 L -5,9.5 L 2,5.5 Z" fill="#f97316"/>
    <!-- Fish body -->
    <ellipse cx="0" cy="0" rx="10" ry="6.2" fill="url(#fishBody)" stroke="#fff7ed" stroke-width="0.7"/>
    <!-- Chomping mouth cutout -->
    <path class="jaw" d="M 8,-2.5 L 12.5,0 L 8,2.5 Z" fill="#07152c"/>
    <!-- Eye -->
    <circle cx="4.8" cy="-2" r="1.7" fill="#0f172a"/>
    <circle cx="5.4" cy="-2.5" r="0.65" fill="#ffffff"/>
  </g>

  <!-- Bottom Legend -->
  <g transform="translate(30, 224)">
    <rect x="0" y="0" width="11" height="11" rx="2.5" fill="#122038" stroke="#1e3a5f"/>
    <text x="17" y="9.5" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10.5" fill="#94a3b8">Empty day (eaten)</text>

    <rect x="160" y="0" width="11" height="11" rx="2.5" fill="#0e7490"/>
    <rect x="175" y="0" width="11" height="11" rx="2.5" fill="#10b981"/>
    <rect x="190" y="0" width="11" height="11" rx="2.5" fill="#6366f1"/>
    <rect x="205" y="0" width="11" height="11" rx="2.5" fill="#ec4899"/>
    <text x="223" y="9.5" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10.5" fill="#cbd5e1">Active commit day (protected)</text>

    <text x="840" y="9.5" text-anchor="end" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10" fill="#64748b">AUTO-SYNCED DAILY VIA GITHUB ACTIONS</text>
  </g>
</svg>'''


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate animated GitHub profile SVGs")
    parser.add_argument("--username", default=os.environ.get("GITHUB_USERNAME", DEFAULT_USERNAME))
    parser.add_argument("--out-dir", default="assets")
    parser.add_argument("--local-user")
    parser.add_argument("--local-repos")
    parser.add_argument("--local-contribs")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    user_data, repos_data, contribs_html = load_data(
        args.username, args.local_user, args.local_repos, args.local_contribs
    )
    total_contribs, days = parse_contributions(contribs_html)
    stats = compute_stats(user_data, repos_data, total_contribs, days)

    (out_dir / "hero.svg").write_text(generate_hero_svg(stats), encoding="utf-8")
    (out_dir / "stats-panel.svg").write_text(generate_stats_panel_svg(stats), encoding="utf-8")
    (out_dir / "city-3d.svg").write_text(generate_city_3d_svg(stats, days), encoding="utf-8")
    (out_dir / "fish-empty-days.svg").write_text(generate_fish_empty_days_svg(stats, days), encoding="utf-8")

    print(
        f"Generated 4 SVGs for @{stats['username']} in {out_dir}/ "
        f"(contribs={stats['total_contribs']}, active={stats['active_days']}, "
        f"empty={stats['empty_days']}, repos={stats['public_repos']}, streak={stats['longest_streak']}d)"
    )


if __name__ == "__main__":
    main()
