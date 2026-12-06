"""OSRS total-level table for Discord.

Reads player names from players.txt, asks Wise Old Man to refresh each
player from the official hiscores, then edits one Discord message with a
ranked table. Standard library only - nothing to install.

Environment variables:
  WEBHOOK_URL  Discord webhook URL (required)
  MESSAGE_ID   ID of the message to keep editing (leave empty on first run)
"""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

WOM_API = "https://api.wiseoldman.net/v2"
USER_AGENT = "osrs-discord-total-level-table/1.0"
DELAY_BETWEEN_PLAYERS = 4  # seconds; keeps us under WOM's free rate limit
TITLE = "🏆 Total Level Leaderboard"


def request(url, method="GET", body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("User-Agent", USER_AGENT)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else None


def fetch_player(name):
    """Refresh the player on WOM (pulls fresh hiscores) and return their data.
    Falls back to the last known data if the refresh is refused (cooldown etc.)."""
    quoted = urllib.parse.quote(name)
    try:
        return request(f"{WOM_API}/players/{quoted}", method="POST")
    except urllib.error.HTTPError as e:
        print(f"  refresh failed for {name} ({e.code}), using last known data")
        try:
            return request(f"{WOM_API}/players/{quoted}")
        except urllib.error.HTTPError as e2:
            print(f"  no data for {name} ({e2.code})")
            return None


def overall(player):
    try:
        o = player["latestSnapshot"]["data"]["skills"]["overall"]
        return o.get("level", 0), o.get("experience", 0)
    except (KeyError, TypeError):
        return None


def build_message(rows):
    rows.sort(key=lambda r: (r[1], r[2]), reverse=True)
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    name_w = max([len(r[0]) for r in rows] + [6])
    lines = [f"{'#':<3} {'Player':<{name_w}} {'Total':>5} {'XP':>13}"]
    for i, (name, level, xp) in enumerate(rows, 1):
        lines.append(f"{i:<3} {name:<{name_w}} {level:>5} {xp:>13,}")
    table = "\n".join(lines)
    leader = f"{medals[1]} **{rows[0][0]}** leads with **{rows[0][1]}** total" if rows else ""
    return (
        f"## {TITLE}\n{leader}\n```\n{table}\n```\n"
        f"-# Updated <t:{int(time.time())}:R> · refreshes every ~15 min"
    )


def main():
    webhook = os.environ.get("WEBHOOK_URL", "").strip()
    message_id = os.environ.get("MESSAGE_ID", "").strip()
    if not webhook:
        sys.exit("WEBHOOK_URL is not set")

    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "players.txt"), encoding="utf-8") as f:
        names = [l.strip() for l in f if l.strip() and not l.startswith("#")]

    rows = []
    for i, name in enumerate(names):
        if i:
            time.sleep(DELAY_BETWEEN_PLAYERS)
        print(f"Fetching {name}")
        player = fetch_player(name)
        stats = overall(player) if player else None
        if stats:
            display = player.get("displayName") or name
            rows.append((display, stats[0], stats[1]))

    if not rows:
        sys.exit("No player data fetched - not touching the message")

    content = build_message(rows)
    payload = {"content": content, "allowed_mentions": {"parse": []}}

    if message_id:
        request(f"{webhook}/messages/{message_id}", method="PATCH", body=payload)
        print("Leaderboard message updated")
    else:
        msg = request(f"{webhook}?wait=true", method="POST", body=payload)
        print("=" * 50)
        print(f"Posted new leaderboard. MESSAGE_ID = {msg['id']}")
        print("Save this as the MESSAGE_ID secret so future runs edit it.")
        print("=" * 50)


if __name__ == "__main__":
    main()
