#!/usr/bin/env python3
"""Refresh the star count on each program linked from the profile."""

import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
CARD = re.compile(
    r'<a href="https://github.com/(?P<repo>[\w.-]+/[\w.-]+)">'
    r'<img src="(?P<asset>assets/prog-[\w-]+\.svg)"[^>]* alt="(?P<alt>[^"]*)"></a>'
)


def fetch_counts():
    pages = json.loads(subprocess.check_output([
        "gh", "api", "--paginate", "--slurp",
        "users/CateDesu/repos?type=owner&per_page=100",
    ]))
    return {repo["full_name"]: repo["stargazers_count"] for page in pages for repo in page}


def update_cards(counts, root=ROOT):
    readme = root / "README.md"
    original = readme.read_text(encoding="utf-8")
    changes = {}

    def update(match):
        repo = match["repo"]
        count = counts.get(repo)
        if type(count) is not int or count < 0:
            raise ValueError(f"Missing or invalid star count for {repo}")
        description = re.sub(r" · [0-9,]+ stars?$", "", match["alt"])
        label = f"{description} · {count:,} {'star' if count == 1 else 'stars'}"
        path = root / match["asset"]
        svg = path.read_text(encoding="utf-8")
        updated, markers = re.subn(
            r'<tspan id="stars">[0-9,]+</tspan>',
            f'<tspan id="stars">{count:,}</tspan>', svg,
        )
        if markers != 1:
            raise ValueError(f"Expected one star count in {path.name}")
        updated = re.sub(r'aria-label="[^"]*"', lambda _: f'aria-label="{label}"', updated, count=1)
        if updated != svg:
            changes[path] = updated
        return match[0].replace(f'alt="{match["alt"]}"', f'alt="{label}"')

    result, cards = CARD.subn(update, original)
    if not cards or cards != original.count('src="assets/prog-'):
        raise ValueError("Could not match every program card in README.md")
    if result != original:
        changes[readme] = result
    for path, content in changes.items():
        path.write_text(content, encoding="utf-8")
    print(f"Checked {cards} programs. Updated {len(changes)} files.")


if __name__ == "__main__":
    update_cards(fetch_counts())
