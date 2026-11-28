#!/usr/bin/env python3
"""
TSK · THE GOLD CLOUD — the arcade's signature wall
==================================================
Anyone can sign the wall with one click:
  issue "Cloud: Add <name>"  -> the name joins the cloud, PNG regenerates
  issue "Cloud: Shuffle"     -> same names, brand new layout
Powered by GitHub Issues (input) + Actions (compute), same as the arcade.

Local usage:
  python .github/scripts/cloud.py --init              # seed host name only
  ARCADE_DRY_RUN=1 ISSUE_TITLE="Cloud: Add Ada" python .github/scripts/cloud.py
"""

import os
import random
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
NAMES_FILE = REPO_ROOT / "arcade" / "cloud_names.txt"
PNG = REPO_ROOT / "assets" / "wordcloud.png"
OWNER = "mua47105-hue"
MAX_NAMES = 400
NAME_RE = re.compile(r"^[A-Za-z0-9_\-]{1,20}$")
FORBIDDEN = {"your_name", "yourname", "name", "name_here"}

GOLDS = ["#FFD75E", "#F6E27A", "#D4AF37", "#E8C84A", "#B8860B", "#FFE9A3", "#8C6D1F"]
BG = "#0B0E14"

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def git(args):
    return subprocess.run(["git"] + args, cwd=REPO_ROOT, check=False,
                          capture_output=True, text=True)


def load_names():
    if NAMES_FILE.exists():
        seen, out = set(), []
        for line in NAMES_FILE.read_text(encoding="utf-8").splitlines():
            n = line.strip()
            if n and n.lower() not in seen:
                seen.add(n.lower())
                out.append(n)
        return out
    return []


def save_names(names):
    NAMES_FILE.parent.mkdir(parents=True, exist_ok=True)
    NAMES_FILE.write_text("\n".join(names) + "\n", encoding="utf-8")


def gold_color_func(word, font_size, position, orientation, random_state=None, **kw):
    return random.choice(GOLDS)


def render(names, seed=None):
    from wordcloud import WordCloud
    font = next((f for f in FONT_CANDIDATES if Path(f).exists()), None)
    freq = {}
    for n in names:
        freq[n] = freq.get(n, 0) + 1
    host = OWNER.lower()
    for n in names:  # the host signs biggest — his wall, his gold
        if n.lower() == host:
            freq[n] += max(2, len(names) // 2)
    wc = WordCloud(
        width=1010, height=320,
        background_color=BG,
        color_func=gold_color_func,
        font_path=font,
        prefer_horizontal=0.92,
        min_font_size=14 if len(names) > 1 else 26,
        max_font_size=110,
        relative_scaling=0.55,
        regexp=r"[A-Za-z0-9_\-]+",
        random_state=seed if seed is not None else random.randint(0, 2**31 - 1),
        margin=6,
    ).generate_from_frequencies(freq)
    PNG.parent.mkdir(parents=True, exist_ok=True)
    wc.to_file(str(PNG))
    print(f"cloud rendered: {len(names)} name(s) -> {PNG.name}")


def commit_and_push(msg):
    if os.environ.get("ARCADE_DRY_RUN"):
        print("[dry-run] would commit:", msg)
        return
    git(["config", "user.name", "TSK Cloud Bot"])
    git(["config", "user.email", "actions@github.com"])
    git(["add", str(NAMES_FILE), str(PNG)])
    diff = git(["diff", "--cached", "--quiet"])
    if diff.returncode != 0:
        git(["commit", "-m", msg])
        git(["push"])
        print("pushed:", msg)
    else:
        print("nothing to commit")


def close_issue(number, comment):
    if os.environ.get("ARCADE_DRY_RUN") or not number:
        print("[dry-run] would close issue #%s: %s" % (number, comment[:80]))
        return
    subprocess.run(["gh", "issue", "close", number, "--repo", f"{OWNER}/{OWNER}",
                    "--comment", comment], check=False, capture_output=True, text=True)


ADD_RE = re.compile(r"^Cloud:\s*Add\s+([A-Za-z0-9_\-]+)\s*$", re.I)
SHUF_RE = re.compile(r"^Cloud:\s*Shuffle\s*$", re.I)


def main():
    init = "--init" in sys.argv
    title = os.environ.get("ISSUE_TITLE", "").strip()
    user = os.environ.get("ISSUE_USER", "").strip() or "ghost"
    number = os.environ.get("ISSUE_NUMBER", "").strip()

    if init:
        names = load_names()
        if OWNER not in [n.lower() for n in names]:
            names.insert(0, OWNER)
        save_names(names)
        render(names, seed=4747)
        return

    m_add, m_shuf = ADD_RE.match(title), SHUF_RE.match(title)
    if not m_add and not m_shuf:
        print("issue not a cloud action — ignoring:", title)
        return

    names = load_names()

    if m_add:
        name = m_add.group(1)
        if name.lower() in FORBIDDEN:
            close_issue(number, f"@{user}, that's the placeholder — replace YOUR_NAME with your actual GitHub handle and submit again ;)")
            return
        if name.lower() in (n.lower() for n in names):
            close_issue(number, f"@{user}, **{name}** is already on the wall — but it gets bigger every time someone new signs. Shuffles are free: open a **Cloud: Shuffle** issue!")
            return
        if len(names) >= MAX_NAMES:
            close_issue(number, f"@{user}, the wall is full ({MAX_NAMES} names) — the gallery is closed. Thanks for visiting the arcade!")
            return
        names.append(name)
        save_names(names)
        render(names)
        commit_and_push(f"☁️ gold cloud: @{name} signed the wall (total {len(names)})")
        close_issue(number, f"☁️ Welcome to the wall, **{name}** — the cloud just redrew itself with your name in gold: https://github.com/{OWNER}#readme")
    else:
        if len(names) < 1:
            close_issue(number, "the wall is empty — nothing to shuffle yet. Add the first name!")
            return
        render(names)
        commit_and_push(f"☁️ gold cloud: reshuffled ({len(names)} names)")
        close_issue(number, f"🎲 Shuffled! Same signatures, brand new constellation: https://github.com/{OWNER}#readme")


if __name__ == "__main__":
    main()
