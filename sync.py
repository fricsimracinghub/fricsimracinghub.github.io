#!/usr/bin/env python3
"""Reads the team's races from Garage61 and writes races.json for the reward payouts of the hub.
Usage: SALT=<secret> python3 sync.py      (token: env G61_TOKEN, or injected by the network proxy)
Output: {"updated":iso,"races":[[driver key, race key, start, clean, endurance], ...]}
Keys are salted hashes, no names. Every race appears once per driver, so a second run never pays twice.
At most 1 request per second. The last 7 days are read again on each run, because laps can be uploaded late."""
import hashlib, json, os, time, unicodedata, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

FROM = datetime(2026, 12, 23, 3, 0, 5, tzinfo=timezone.utc)  # start of the reward system
BASE, TEAM, OUT = "https://garage61.net/api/v1", "fric-simracing", "races.json"
TOKEN, SALT = os.environ.get("G61_TOKEN", "dummy"), os.environ["SALT"]
last = [0.0]


def get(path, **q):
    url = BASE + path + ("?" + urllib.parse.urlencode(q) if q else "")
    for attempt in range(4):
        time.sleep(max(0, 1 - (time.time() - last[0])))
        last[0] = time.time()
        try:
            req = urllib.request.Request(url, headers={"Authorization": "Bearer " + TOKEN, "User-Agent": "fric-team-manager/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                time.sleep(float(e.headers.get("Retry-After") or 10))
                continue
            raise
    raise RuntimeError("Garage61 does not answer: " + path)


def key(s):
    return hashlib.sha256((SALT + s).encode()).hexdigest()[:10]


def iso(d):
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def time_of(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def is_ai(name):
    n = unicodedata.normalize("NFKD", name or "").lower()
    n = " " + " ".join("".join(c if c.isalnum() else " " for c in n).split()) + " "
    return "offline" in n or " ai " in n


def races(after):
    events = []
    while True:
        page = get("/events", team=TEAM, after=iso(after), limit=100, offset=len(events)).get("items", [])
        events += page
        if len(page) < 100:
            break
    out = {}
    for e in events:
        if e.get("eventType") != 1 or is_ai(e.get("name")) or time_of(e["startedAt"]) < after:
            continue
        event, laps = get("/events/" + e["id"]), {}
        for l in event.get("laps", []):
            if l.get("sessionType") == 3 and l.get("driver"):
                laps.setdefault(l["driver"]["slug"], []).append(l)
        if not laps:
            continue
        end = max(time_of(l["startTime"]) + timedelta(seconds=l.get("lapTime") or 0) for x in laps.values() for l in x)
        first = min(time_of(l["startTime"]) for x in laps.values() for l in x)
        # A few events report a race start before the event itself: use the first race lap there.
        green = [t for t in (time_of(x["startedAt"]) for x in event["sessions"] if x["sessionType"] == 3) if t >= time_of(e["startedAt"])]
        endurance = end - min(green + [first]) >= timedelta(hours=2)
        for slug, x in laps.items():
            full = [l for l in x if not l.get("incomplete")]
            clean = len(full) >= 3 and not any(l.get("offtrack") for l in x)
            out[key(slug), key(e["id"])] = [key(slug), key(e["id"]), e["startedAt"], int(clean), int(endurance)]
    return out


def main():
    try:
        old = {(r[0], r[1]): r for r in json.load(open(OUT))["races"]}
    except FileNotFoundError:
        old = {}
    now = datetime.now(timezone.utc)
    new = races(max(FROM, now - timedelta(days=7)) if old else FROM)
    rows = sorted({**old, **new}.values(), key=lambda r: (r[2], r[0]))
    with open(OUT, "w") as f:
        json.dump({"updated": iso(now), "races": rows}, f, indent=0, separators=(",", ":"))
    print(len(old), "races before,", len(rows), "now")


if __name__ == "__main__":
    main()
