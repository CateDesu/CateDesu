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
    "NONE": "#211d36",
    "FIRST_QUARTILE": "#503185",
    "SECOND_QUARTILE": "#9658ef",
    "THIRD_QUARTILE": "#47b5ff",
    "FOURTH_QUARTILE": "#83faff",
}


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
    raise SystemExit("No GitHub token found in PROFILE_TOKEN, GITHUB_TOKEN, GH_TOKEN, or gh auth.")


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
    weeks = (calendar.get("weeks") or [])[-53:]
    if not weeks:
        raise SystemExit("GitHub contribution calendar has no weeks.")

    cells = []
    for col, week in enumerate(weeks, start=53 - len(weeks)):
        for day in week.get("contributionDays") or []:
            date = dt.date.fromisoformat(day["date"])
            row = (date.weekday() + 1) % 7
            color = LEVEL_STYLE.get(day["contributionLevel"], LEVEL_STYLE["NONE"])
            cells.append(
                f'    <rect x="{32 + col * 14.7:.1f}" y="{78 + row * 14.7:.1f}" width="12" height="12" fill="{color}"/>'
            )
    if not cells:
        raise SystemExit("GitHub contribution calendar has no days.")

    total = int(calendar["totalContributions"])
    noun = "contribution" if total == 1 else "contributions"
    legend = [
        f'    <rect x="{678 + i * 16}" y="196" width="11" height="11" fill="{color}"/>'
        for i, color in enumerate(LEVEL_STYLE.values())
    ]
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="840" height="230" viewBox="0 0 840 230" role="img" aria-label="{total:,} {noun} in the past year">',
        '  <style>',
        '    .title { font: 32px Georgia, "Noto Serif", "Liberation Serif", serif }',
        '    .note { font: 16px "Trebuchet MS", "Noto Sans", sans-serif }',
        '    .key { font: 14px "Courier New", monospace }',
        '    @media (max-width: 520px) {',
        '      .title { font-size: 42px }',
        '      .note { font-size: 23px }',
        '      .key { font-size: 21px }',
        '    }',
        '  </style>',
        '  <rect width="840" height="230" fill="#0b0914"/>',
        '  <path d="M0 .5H840" stroke="#3a314f"/>',
        '  <text class="title" x="32" y="52" fill="#f2f0fa">Contributions<tspan fill="#c599ff">.</tspan></text>',
        '  <text class="note" x="808" y="52" text-anchor="end" fill="#bcb9ce">I have a lot of deleted history :3</text>',
        '  <g>',
        *cells,
        '  </g>',
        '  <g class="key" fill="#aaa5bf">',
        '    <text x="32" y="207">Past year</text>',
        '    <text x="670" y="207" text-anchor="end">Less</text>',
        *legend,
        '    <text x="808" y="207" text-anchor="end">More</text>',
        '  </g>',
        '</svg>',
        '',
    ])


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
