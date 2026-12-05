#!/usr/bin/env python3
"""Fetch GitHub contribution calendar data and render Kurisu-styled SVG."""

from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import subprocess
import sys
import urllib.error
import urllib.request

USERNAME = os.environ.get("GITHUB_USERNAME", "CateDesu")
OUT_PATH = pathlib.Path(__file__).resolve().parent.parent / "assets" / "contributions-dark.svg"

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionLevel
          }
        }
      }
    }
  }
}
"""

LEVEL_STYLE = {
    "NONE": ("#12101c", "#252038"),
    "FIRST_QUARTILE": ("#3e2373", "#553299"),
    "SECOND_QUARTILE": ("#7e3fd6", "#995cf0"),
    "THIRD_QUARTILE": ("#38bdf8", "#6cd2ff"),
    "FOURTH_QUARTILE": ("#67f9ff", "#a6fcff"),
}

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def get_token() -> str:
    for key in ("PROFILE_TOKEN", "GITHUB_TOKEN", "GH_TOKEN"):
        val = os.environ.get(key, "").strip()
        if val:
            return val
    try:
        out = subprocess.check_output(["gh", "auth", "token"], text=True).strip()
        if out:
            return out
    except Exception:
        pass
    raise SystemExit("No GitHub token found in PROFILE_TOKEN, GITHUB_TOKEN, or gh auth.")


def fetch_calendar(login: str, token: str) -> dict:
    payload = json.dumps({"query": QUERY, "variables": {"login": login}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "CateDesu-profile-contributions",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            response = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        with error:
            body = error.read().decode("utf-8", errors="replace").strip()
        raise SystemExit(f"GitHub GraphQL HTTP {error.code}: {body}") from None

    if not isinstance(response, dict):
        raise SystemExit("Expected an object in the GitHub GraphQL response.")
    if response.get("errors"):
        raise SystemExit(f"GitHub GraphQL error: {response['errors']}")
    calendar = response
    for key in ("data", "user", "contributionsCollection", "contributionCalendar"):
        calendar = calendar.get(key)
        if not isinstance(calendar, dict):
            raise SystemExit(f"GitHub GraphQL response is missing {key}.")
    return calendar


def render_svg(calendar: dict) -> str:
    # Keep at most 53 weeks aligned to the right edge.
    weeks = (calendar.get("weeks") or [])[-53:]
    if not weeks:
        raise SystemExit("GitHub contribution calendar has no weeks.")
    week_days = [
        [(dt.date.fromisoformat(day["date"]), day["contributionLevel"]) for day in week.get("contributionDays") or []]
        for week in weeks
    ]
    all_days = [date for days in week_days for date, _ in days]
    if not all_days:
        raise SystemExit("GitHub contribution calendar has no days.")

    total = int(calendar["totalContributions"])
    # The first week's Sunday may be padding from the prior month.
    first_date = next(days[-1][0] for days in week_days if days)
    last_date = all_days[-1]
    start_col = 53 - len(weeks)

    # Grid geometry aligned to x=67..812 inside 840px plate
    grid_x = 67.0
    grid_y = 104.0
    cell = 11.0
    col_step = 14.1
    row_step = 13.6

    month_starts = [next((date for date, _ in days if date.day == 1), None) for days in week_days]
    month_labels: list[str] = []
    last_label_x = -999.0

    cells: list[str] = []
    for wi, days in enumerate(week_days):
        col = start_col + wi
        x = grid_x + col * col_step
        month_start = month_starts[wi]
        # Leave room for the next month label before adding the leading label.
        if month_start is None and wi == 0 and days:
            first_day = days[0][0]
            if first_day.day <= 14 and not any(month_starts[1:3]):
                month_start = first_day
        if month_start is not None and x - last_label_x >= 34:
            position = 'x="812" text-anchor="end"' if x > 790 else f'x="{x:.1f}"'
            month_labels.append(
                f'  <text {position} y="94" font-family="\'Courier New\', \'Noto Sans Mono\', \'Liberation Mono\', monospace" font-size="11.5" fill="#aba8ba">{MONTH_NAMES[month_start.month - 1]}</text>'
            )
            last_label_x = x

        for d_obj, level in days:
            # GitHub calendar rows run Sunday=0 .. Saturday=6
            row = (d_obj.weekday() + 1) % 7
            y = grid_y + row * row_step
            fill, stroke = LEVEL_STYLE.get(level, LEVEL_STYLE["NONE"])
            cells.append(
                f'    <rect x="{x:.1f}" y="{y:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="1.5" fill="{fill}" stroke="{stroke}" stroke-width="0.7"/>'
            )

    weekday_rows = [(1, "Mon"), (3, "Wed"), (5, "Fri")]
    weekday_labels = [
        f'  <text x="28" y="{grid_y + r * row_step + 9.2:.1f}" font-family="\'Courier New\', \'Noto Sans Mono\', \'Liberation Mono\', monospace" font-size="11.5" fill="#858199">{name}</text>'
        for r, name in weekday_rows
    ]

    # Bottom legend swatches aligned to x=812
    legend_levels = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
    legend_rects = []
    swatch_x0 = 708.0
    for idx, lv in enumerate(legend_levels):
        fill, stroke = LEVEL_STYLE[lv]
        sx = swatch_x0 + idx * 14.0
        legend_rects.append(
            f'    <rect x="{sx:.1f}" y="206.5" width="10.5" height="10.5" rx="1.5" fill="{fill}" stroke="{stroke}" stroke-width="0.7"/>'
        )

    date_span = f"{MONTH_NAMES[first_date.month - 1].upper()} {first_date.year} · {MONTH_NAMES[last_date.month - 1].upper()} {last_date.year}"
    total_word = "CONTRIBUTION" if total == 1 else "CONTRIBUTIONS"

    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="840" height="232" viewBox="0 0 840 232" role="img" aria-label="Contributions, {total:,} {total_word.lower()} in the past year">',
            '  <defs>',
            '    <linearGradient id="contrib-bg" x1="0" y1="0" x2="1" y2="1">',
            '      <stop offset="0%" stop-color="#110b1f"/>',
            '      <stop offset="55%" stop-color="#09080e"/>',
            '      <stop offset="100%" stop-color="#08151d"/>',
            '    </linearGradient>',
            '    <linearGradient id="contrib-accent" x1="0" y1="0" x2="1" y2="0">',
            '      <stop offset="0%" stop-color="#a855f7"/>',
            '      <stop offset="100%" stop-color="#56eef0"/>',
            '    </linearGradient>',
            '  </defs>',
            '  <rect x="0.5" y="0.5" width="839" height="231" fill="url(#contrib-bg)" stroke="#3b3257" stroke-width="1"/>',
            '  <path d="M 10 22 V 10 H 22 M 818 10 H 830 V 22 M 10 210 V 222 H 22 M 818 222 H 830 V 210" fill="none" stroke="#b668f7" stroke-width="1.1" opacity="0.72"/>',
            "",
            '  <text x="28" y="30" font-family="\'Trebuchet MS\', \'Segoe UI\', \'Noto Sans\', sans-serif" font-size="12" letter-spacing="2.0" fill="#aba8ba">ACTIVITY LOG<tspan fill="#b668f7">  /  </tspan><tspan fill="#b668f7">PAST YEAR</tspan></text>',
            '  <text x="28" y="61" font-family="Baskerville, \'Palatino Linotype\', \'Book Antiqua\', Georgia, \'Noto Serif\', \'Liberation Serif\', serif" font-size="27" fill="#f0eef7">Contributions<tspan fill="#56eef0">.</tspan></text>',
            "",
            f'  <text x="812" y="30" text-anchor="end" font-family="\'Courier New\', \'Noto Sans Mono\', \'Liberation Mono\', monospace" font-size="13" letter-spacing="1.0" fill="#56eef0">{total:,}<tspan fill="#aba8ba"> {total_word}</tspan></text>',
            f'  <text x="812" y="55" text-anchor="end" font-family="\'Courier New\', \'Noto Sans Mono\', \'Liberation Mono\', monospace" font-size="12" letter-spacing="1.0" fill="#858199">{date_span}</text>',
            "",
            '  <line x1="28" y1="73" x2="812" y2="73" stroke="#3b3257" stroke-width="1"/>',
            '  <line x1="28" y1="73" x2="112" y2="73" stroke="url(#contrib-accent)" stroke-width="2"/>',
            "",
            *month_labels,
            *weekday_labels,
            "  <g>",
            *cells,
            "  </g>",
            "",
            '  <text x="67" y="215.5" font-family="\'Courier New\', \'Noto Sans Mono\', \'Liberation Mono\', monospace" font-size="11.5" letter-spacing="1.0" fill="#858199">GITHUB ACTIVITY</text>',
            '  <text x="700" y="215.5" text-anchor="end" font-family="\'Courier New\', \'Noto Sans Mono\', \'Liberation Mono\', monospace" font-size="11.5" letter-spacing="0.8" fill="#858199">LESS</text>',
            "  <g>",
            *legend_rects,
            "  </g>",
            '  <text x="812" y="215.5" text-anchor="end" font-family="\'Courier New\', \'Noto Sans Mono\', \'Liberation Mono\', monospace" font-size="11.5" letter-spacing="0.8" fill="#aba8ba">MORE</text>',
            "</svg>",
            "",
        ]
    )


def main() -> int:
    token = get_token()
    calendar = fetch_calendar(USERNAME, token)
    svg = render_svg(calendar)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(svg, encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({calendar['totalContributions']} contributions)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
