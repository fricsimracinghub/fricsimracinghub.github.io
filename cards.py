#!/usr/bin/env python3
"""Adds the values Garage61 does not have (start, finish, points, SR, split, SoF) to log.txt, taken from the result
cards that the iRacing Reports bot posts in the team's Discord channel. Needs a read-only bot of the team
(View Channel, Read Message History, Message Content intent). Never posts, edits or deletes anything.
Usage:  SALT=<secret> python3 cards.py channels             channels the bot can see
        SALT=<secret> python3 cards.py fetch <channel> <dir>  saves new cards as <dir>/<message>.png, their text as .txt
        SALT=<secret> python3 cards.py apply <cards.json>     checks the values that were read and writes them to log.txt
cards.json: {"<message>": {"best":"2:01.689","avg":"2:04.538","laps":20,"st":5,"fi":1,"dir":64,"dsr":-0.2,"pts":253,
             "sp":1,"spn":6,"sof":4229,"ent":26,"nr":3}}   (leave out what cannot be read, never guess)
A card is only accepted if laps, best and average lap match exactly one race from Garage61.
Token: env DISCORD_TOKEN, or injected by the proxy."""
import json, os, re, sys, time, urllib.error, urllib.request
from datetime import datetime, timedelta, timezone

from sync import read_log, time_of, write_log

API, POSTER = "https://discord.com/api/v10", re.compile(r"iracing\s*reports", re.I)
TOKEN = os.environ.get("DISCORD_TOKEN", "dummy")
LIMITS = {"st": (1, 80), "fi": (1, 80), "dir": (-400, 400), "dsr": (-5, 5), "pts": (0, 1000), "sp": (1, 200),
          "spn": (1, 200), "sof": (1, 12000), "ent": (1, 80), "nr": (0, 9999)}


def api(path):
    for _ in range(4):
        req = urllib.request.Request(API + path, headers={"Authorization": "Bot " + TOKEN, "User-Agent": "DiscordBot (https://fricsimracinghub.github.io, 1.0)"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500:
                raise
            time.sleep(float(e.headers.get("Retry-After") or 5))
    raise RuntimeError("Discord does not answer: " + path)


def posted(message):
    return datetime.fromtimestamp(((int(message) >> 22) + 1420070400000) / 1000, timezone.utc)


def images(m):
    urls = [a["url"] for a in m.get("attachments", []) if (a.get("content_type") or "").startswith("image/")]
    return urls or [e["image"].get("proxy_url") or e["image"]["url"] for e in m.get("embeds", []) if e.get("image")]


def texts(m):
    out = [m.get("content") or ""]
    for e in m.get("embeds", []):
        out += [e.get("title") or "", e.get("description") or ""] + [f["name"] + ": " + f["value"] for f in e.get("fields", [])]
    return "\n".join(t for t in out if t)


def channels():
    for g in api("/users/@me/guilds"):
        for c in api("/guilds/" + g["id"] + "/channels"):
            if c["type"] in (0, 5):
                print(c["id"], g["name"], "#" + c["name"])


def fetch(channel, folder):
    os.makedirs(folder, exist_ok=True)
    done, before, new, end = {(r.get("x") or {}).get("m") for r in read_log().values()}, "", 0, datetime.now(timezone.utc) - timedelta(days=7)
    while True:
        page = api(f"/channels/{int(channel)}/messages?limit=100{before}")
        for m in page:
            if not POSTER.search(m["author"]["username"]) or m["id"] in done or posted(m["id"]) < end:
                continue
            for url in images(m)[:1]:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r, open(f"{folder}/{m['id']}.png", "wb") as f:
                    f.write(r.read())
            with open(f"{folder}/{m['id']}.txt", "w") as f:
                f.write(texts(m))
            new += 1
        if len(page) < 100 or posted(page[-1]["id"]) < end:
            break
        before = "&before=" + page[-1]["id"]
    print(new, "new cards")


def seconds(t):
    m, s = t.split(":")
    return int(m) * 60 + float(s)


def apply(path):
    log, ok = read_log(), 0
    for message, c in json.load(open(path)).items():
        at = posted(message)
        # The card cuts lap times off after the millisecond, Garage61 has four digits.
        hit = [r for r in log.values() if r["best"] and r["n"] == c.get("laps") and timedelta(0) < at - time_of(r["at"]) < timedelta(days=3)
               and abs(r["best"] - seconds(c["best"])) < 0.0015 and abs(r["avg"] - seconds(c["avg"])) < 0.0015]
        x = {k: c[k] for k in LIMITS if c.get(k) is not None}
        bad = [k for k, v in x.items() if not LIMITS[k][0] <= v <= LIMITS[k][1]]
        bad += [k for k in ("st", "fi") if x.get(k, 0) > x.get("ent", 80)] + ["sp"] * (x.get("sp", 0) > x.get("spn", 200))
        if len(hit) != 1 or bad:
            print(message, "not used:", "values out of range: " + ", ".join(bad) if bad else f"{len(hit)} matching races")
            continue
        hit[0]["x"], ok = {**x, "m": message}, ok + 1
    if ok:
        write_log(sorted(log.values(), key=lambda r: (r["at"], r["d"])))
    print(ok, "races completed")


if __name__ == "__main__":
    {"channels": channels, "fetch": fetch, "apply": apply}[sys.argv[1]](*sys.argv[2:])
