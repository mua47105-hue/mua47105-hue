#!/usr/bin/env python3
"""
TSK · THE GOLDEN ARCADE ENGINE v2
=================================
A playable GitHub profile: chess + connect 4, powered by GitHub Issues
(for input) and GitHub Actions (for compute).

v2 — ORPHAN RECOVERY: GitHub's concurrency group cancels queued runs when
newer ones arrive, which can silently drop a visitor's move. Every run now
DRAINS all open move-issues after handling its own, so a cancelled run's
move is replayed by the next trigger. Never lose a move.

Modes:
  * ISSUE_TITLE set          -> play that move, then drain the rest
  * --render-only            -> just fill README markers, no git, no drain
  * --drain-only             -> replay every open move-issue, no re-render
  * no title, no flags       -> repair mode: re-render boards + drain
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote_plus

import chess

OWNER = "mua47105-hue"
REPO_ROOT = Path(__file__).resolve().parent.parent
README = REPO_ROOT / "README.md"
STATE_FILE = Path(__file__).resolve().parent / "state.json"
ISSUE_BODY = "Just+click+%22Submit+new+issue%22.+Do+not+change+the+title+%3B%29"

UNICODE_PIECES = {
    "R": "\u2656", "N": "\u2658", "B": "\u2657", "Q": "\u2655", "K": "\u2654", "P": "\u2659",
    "r": "\u265C", "n": "\u265E", "b": "\u265D", "q": "\u265B", "k": "\u265A", "p": "\u265F",
}
C4_SYM = {0: "\u2B1C", 1: "\U0001F534", 2: "\U0001F7E1"}
MEDALS = ["\U0001F947", "\U0001F948", "\U0001F949"]


# ---------------------------------------------------------------- state
def initial_state():
    return {
        "chess": {
            "fen": chess.STARTING_FEN,
            "last_moves": [],
            "leaderboard": {},
            "games": 0,
            "pending_result": None,
        },
        "connect4": {
            "grid": [[0] * 7 for _ in range(6)],
            "last_moves": [],
            "leaderboard": {},
            "games": 0,
            "pending_result": None,
        },
    }


def load_state():
    if STATE_FILE.exists():
        try:
            state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            chess.Board(state["chess"]["fen"])
            assert len(state["connect4"]["grid"]) == 6
            return state
        except Exception:
            print("state.json corrupt -> resetting")
    return initial_state()


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- helpers
def issue_link(title):
    return "https://github.com/{o}/{o}/issues/new?title={t}&body={b}".format(
        o=OWNER, t=quote_plus(title), b=ISSUE_BODY
    )


def sq(sq_int):
    return chess.square_name(sq_int).upper()


# ---------------------------------------------------------------- chess render
def render_chess_board(state):
    board = chess.Board(state["chess"]["fen"])
    lines = ["|   | **A** | **B** | **C** | **D** | **E** | **F** | **G** | **H** |   |",
             "|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|"]
    for rank in range(8, 0, -1):
        cells = []
        for file in range(8):
            piece = board.piece_at(chess.square(file, rank - 1))
            cells.append(UNICODE_PIECES[piece.symbol()] if piece else "\u00B7")
        lines.append("| **%d** | %s | **%d** |" % (rank, " | ".join(cells), rank))
    return lines


def render_chess_moves(state):
    board = chess.Board(state["chess"]["fen"])
    if board.is_game_over():
        return ["*Game over \u2014 the board resets automatically. Watch this space.*"]
    by_from, seen = {}, set()
    for mv in board.legal_moves:
        key = (mv.from_square, mv.to_square)
        if key in seen:  # collapse promotion variants
            continue
        seen.add(key)
        by_from.setdefault(mv.from_square, []).append(mv.to_square)
    if not by_from:
        return ["*No legal moves.*"]
    lines = ["| FROM | CLICK A DESTINATION \u2192 each opens an issue \u2014 just hit Submit |", "|:---:|:---|"]
    for frm in sorted(by_from):
        links = " ".join(
            "[%s](%s)" % (sq(to), issue_link("Chess: Move %s to %s" % (sq(frm), sq(to))))
            for to in sorted(by_from[frm])
        )
        lines.append("| **%s** | %s |" % (sq(frm), links))
    return lines


def render_chess_turn(state):
    c = state["chess"]
    board = chess.Board(c["fen"])
    out = []
    if c.get("pending_result"):
        out.append("\U0001F3C6 **Last game:** %s \u2014 fresh board dealt." % c["pending_result"])
    side = "White \u2654" if board.turn == chess.WHITE else "Black \u265A"
    if board.is_check():
        out.append("\u2694\uFE0F It's **%s** to move \u2014 **CHECK!**" % side)
    else:
        out.append("It's **%s** to move." % side)
    return " ".join(out)


# ---------------------------------------------------------------- connect4 render
def render_c4_board(state):
    grid = state["connect4"]["grid"]
    lines = ["| 1 | 2 | 3 | 4 | 5 | 6 | 7 |", "|:-:|:-:|:-:|:-:|:-:|:-:|:-:|"]
    for row in grid:
        lines.append("| " + " | ".join(C4_SYM[c] for c in row) + " |")
    return lines


def render_c4_turn(state):
    g = state["connect4"]
    out = []
    if g.get("pending_result"):
        out.append("\U0001F3C6 **Last game:** %s \u2014 board cleared." % g["pending_result"])
    moves_made = sum(1 for row in g["grid"] for cell in row if cell)
    turn = "Red \U0001F534" if moves_made % 2 == 0 else "Yellow \U0001F7E1"
    out.append("It's **%s** to drop." % turn)
    return " ".join(out)


# ---------------------------------------------------------------- shared renders
def render_last_moves(entries):
    if not entries:
        return ["| Move | By |", "|:---:|:---|", "| \u2014 | *the board is virgin \u2014 be the first* |"]
    lines = ["| Move | By |", "|:---:|:---|"]
    for m in entries[:5]:
        lines.append("| `%s` | [@%s](https://github.com/%s) |" % (m["move"], m["user"], m["user"]))
    return lines


def render_leaderboard(board_lb):
    if not board_lb:
        return ["| Moves | Player |", "|:---:|:---|", "| \u2014 | *the throne is empty \u2014 claim it* |"]
    top = sorted(board_lb.items(), key=lambda kv: (-kv[1], kv[0].lower()))[:10]
    lines = ["| Moves | Player |", "|:---:|:---|"]
    for i, (user, count) in enumerate(top):
        medal = MEDALS[i] + " " if i < len(MEDALS) else ""
        lines.append("| %d | %s[@%s](https://github.com/%s) |" % (count, medal, user, user))
    return lines


# ---------------------------------------------------------------- README rewrite
def update_section(text, marker, new_lines):
    begin, end = "<!-- BEGIN %s -->" % marker, "<!-- END %s -->" % marker
    pattern = re.compile(re.escape(begin) + r".*?" + re.escape(end), re.S)
    replacement = begin + "\n" + "\n".join(new_lines) + "\n" + end
    if pattern.search(text):
        return pattern.sub(lambda _: replacement, text, count=1)
    return text  # marker missing -> no-op


def apply_readme(state):
    text = README.read_text(encoding="utf-8")
    text = update_section(text, "CHESS TURN", [render_chess_turn(state)])
    text = update_section(text, "CHESS BOARD", render_chess_board(state))
    text = update_section(text, "CHESS MOVES", render_chess_moves(state))
    text = update_section(text, "CHESS LAST", render_last_moves(state["chess"]["last_moves"]))
    text = update_section(text, "CHESS TOP", render_leaderboard(state["chess"]["leaderboard"]))
    text = update_section(text, "C4 TURN", [render_c4_turn(state)])
    text = update_section(text, "C4 BOARD", render_c4_board(state))
    text = update_section(text, "C4 LAST", render_last_moves(state["connect4"]["last_moves"]))
    text = update_section(text, "C4 TOP", render_leaderboard(state["connect4"]["leaderboard"]))
    README.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------- move handlers
def handle_chess(state, user, frm, to):
    c = state["chess"]
    board = chess.Board(c["fen"])
    try:
        from_sq = chess.parse_square(frm.lower())
        to_sq = chess.parse_square(to.lower())
    except ValueError:
        return None, "@%s, `%s\u2192%s` isn't a valid square. Use letters A\u2013H + 1\u20138." % (user, frm, to)
    candidates = [m for m in board.legal_moves if m.from_square == from_sq and m.to_square == to_sq]
    if not candidates:
        return None, "@%s, `%s\u2192%s` is **not legal** in the current position \u2014 board unchanged. Pick a move from the table!" % (user, frm, to)
    move = next((m for m in candidates if m.promotion in (None, chess.QUEEN)), candidates[0])
    san = board.san(move)
    board.push(move)
    c["fen"] = board.fen()
    c["last_moves"] = [{"move": "%s\u2192%s \u00B7 %s" % (frm, to, san), "user": user}] + c["last_moves"][:9]
    lb = c.setdefault("leaderboard", {})
    lb[user] = lb.get(user, 0) + 1
    c["pending_result"] = None
    if board.is_checkmate():
        winner = "Black \u265A" if board.turn == chess.WHITE else "White \u2654"
        c["games"] += 1
        c["pending_result"] = "Game #%d \u2014 checkmate, %s wins (mated by @%s)" % (c["games"], winner, user)
        c["fen"] = chess.STARTING_FEN
    elif board.is_stalemate():
        c["games"] += 1
        c["pending_result"] = "Game #%d \u2014 stalemate, draw (last move by @%s)" % (c["games"], user)
        c["fen"] = chess.STARTING_FEN
    elif board.is_insufficient_material():
        c["games"] += 1
        c["pending_result"] = "Game #%d \u2014 draw, insufficient material (last move by @%s)" % (c["games"], user)
        c["fen"] = chess.STARTING_FEN
    elif board.is_fifty_moves():
        c["games"] += 1
        c["pending_result"] = "Game #%d \u2014 draw, 50-move rule (last move by @%s)" % (c["games"], user)
        c["fen"] = chess.STARTING_FEN
    note = " \u2014 CHECKMATE!" if board.is_checkmate() else (" \u2014 check!" if board.is_check() else "")
    return True, "\u265F\uFE0F `%s\u2192%s` (%s) by @%s played \u2714%s" % (frm, to, san, user, note)


def c4_win(grid, r, col, player):
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
        count = 1
        for sign in (1, -1):
            rr, cc = r + dr * sign, col + dc * sign
            while 0 <= rr < 6 and 0 <= cc < 7 and grid[rr][cc] == player:
                count += 1
                rr += dr * sign
                cc += dc * sign
        if count >= 4:
            return True
    return False


def handle_c4(state, user, col):
    g = state["connect4"]
    grid = g["grid"]
    col_idx = col - 1
    placed = None
    for r in range(5, -1, -1):
        if grid[r][col_idx] == 0:
            placed = r
            break
    if placed is None:
        return None, "@%s, column **%d** is full \u2014 pick another one. Board unchanged." % (user, col)
    moves_made = sum(1 for row in grid for cell in row if cell)
    player = 1 if moves_made % 2 == 0 else 2
    grid[placed][col_idx] = player
    g["last_moves"] = [{"move": "col %d" % col, "user": user}] + g["last_moves"][:9]
    lb = g.setdefault("leaderboard", {})
    lb[user] = lb.get(user, 0) + 1
    g["pending_result"] = None
    color = "Red \U0001F534" if player == 1 else "Yellow \U0001F7E1"
    if c4_win(grid, placed, col_idx, player):
        g["games"] += 1
        g["pending_result"] = "Game #%d \u2014 %s connected four (winner move by @%s)" % (g["games"], color, user)
        g["grid"] = [[0] * 7 for _ in range(6)]
    elif all(cell for row in grid for cell in row):
        g["games"] += 1
        g["pending_result"] = "Game #%d \u2014 the grid filled up, draw (last drop by @%s)" % (g["games"], user)
        g["grid"] = [[0] * 7 for _ in range(6)]
    return True, "\u25CF\uFE0F %s dropped into column **%d** by @%s \u2714" % (color, col, user)


# ---------------------------------------------------------------- git / gh
def git(args):
    return subprocess.run(["git"] + args, cwd=REPO_ROOT, check=False,
                          capture_output=True, text=True)


def commit_and_push(message):
    if os.environ.get("ARCADE_DRY_RUN"):
        print("[dry-run] would commit:", message)
        return
    git(["config", "user.name", "TSK Arcade Bot"])
    git(["config", "user.email", "actions@github.com"])
    git(["add", "README.md", str(STATE_FILE)])
    diff = git(["diff", "--cached", "--quiet"])
    if diff.returncode != 0:
        git(["commit", "-m", message])
        git(["push"])
        print("pushed:", message)
    else:
        print("nothing to commit")


def close_issue(number, comment):
    if os.environ.get("ARCADE_DRY_RUN") or not number:
        print("[dry-run] would close issue #%s: %s" % (number, comment))
        return
    subprocess.run(
        ["gh", "issue", "close", number, "--repo", "%s/%s" % (OWNER, OWNER), "--comment", comment],
        check=False, capture_output=True, text=True,
    )


# ---------------------------------------------------------------- move dispatch
CHESS_RE = re.compile(r"^Chess:\s*Move\s+([A-Ha-h][1-8])\s+to\s+([A-Ha-h][1-8])$")
C4_RE = re.compile(r"^Connect4:\s*Put\s+([1-7])$")


def issue_is_open(number):
    """Defense in depth: an already-closed issue was handled by another run."""
    if os.environ.get("ARCADE_DRY_RUN") or not number:
        return True
    out = subprocess.run(
        ["gh", "issue", "view", number, "--repo", "%s/%s" % (OWNER, OWNER),
         "--json", "state"], check=False, capture_output=True, text=True)
    try:
        return json.loads(out.stdout).get("state") == "OPEN"
    except Exception:
        return True


def play_issue_move(title, user, number):
    """Play a single move described by an issue title. True if handled."""
    m_chess, m_c4 = CHESS_RE.match(title), C4_RE.match(title)
    if not m_chess and not m_c4:
        return False
    if not issue_is_open(number):
        print("issue #%s already handled elsewhere — skipping" % number)
        return True
    state = load_state()
    if m_chess:
        ok, msg = handle_chess(state, user, m_chess.group(1), m_chess.group(2))
        commit_msg = "\u265F\uFE0F arcade: %s\u2192%s by @%s" % (m_chess.group(1), m_chess.group(2), user)
    else:
        col = int(m_c4.group(1))
        ok, msg = handle_c4(state, user, col)
        commit_msg = "\u25CF\uFE0F arcade: red/yellow \u2192 col %d by @%s" % (col, user)
    if ok:
        save_state(state)
        apply_readme(state)
        commit_and_push(commit_msg)
        close_issue(number, msg + " \u2014 the board updated: https://github.com/%s/%s#readme" % (OWNER, OWNER))
    else:
        close_issue(number, msg)
    return True


def drain_open_issues():
    """Replay moves whose runs were cancelled by the concurrency group."""
    if os.environ.get("ARCADE_DRY_RUN"):
        print("[dry-run] drain skipped")
        return 0
    out = subprocess.run(
        ["gh", "issue", "list", "--repo", "%s/%s" % (OWNER, OWNER),
         "--state", "open", "--limit", "50", "--json", "number,title,author"],
        check=False, capture_output=True, text=True)
    try:
        issues = json.loads(out.stdout or "[]")
    except ValueError:
        print("drain: could not parse issue list:", (out.stderr or "")[:120])
        return 0
    replayed = 0
    for it in issues:
        title = (it.get("title") or "").strip()
        user = ((it.get("author") or {}) or {}).get("login") or "ghost"
        number = str(it.get("number") or "")
        if number and (CHESS_RE.match(title) or C4_RE.match(title)):
            print("drain: replaying dropped move:", title)
            if play_issue_move(title, user, number):
                replayed += 1
    if not replayed:
        print("drain: no dropped moves")
    return replayed


# ---------------------------------------------------------------- main
def main():
    render_only = "--render-only" in sys.argv
    drain_only = "--drain-only" in sys.argv
    title = os.environ.get("ISSUE_TITLE", "").strip()
    user = os.environ.get("ISSUE_USER", "").strip() or "ghost"
    number = os.environ.get("ISSUE_NUMBER", "").strip()

    if render_only:
        state = load_state()
        apply_readme(state)
        save_state(state)
        print("README boards re-rendered from state (render-only)")
        return

    if drain_only:
        drain_open_issues()
        return

    if title:
        if not play_issue_move(title, user, number):
            print("issue not an arcade move \u2014 ignoring:", title)
    else:
        # repair mode (manual dispatch): re-render + commit
        state = load_state()
        apply_readme(state)
        save_state(state)
        print("README boards re-rendered from state")
        commit_and_push("\U0001F3AE arcade: boards re-rendered (auto)")

    # orphan recovery: runs cancelled while queued drop their move — sweep
    drain_open_issues()


if __name__ == "__main__":
    main()
