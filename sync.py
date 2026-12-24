#!/usr/bin/env python3
"""Reads the team's races from Garage61 and writes races.json for the reward payouts of the hub.
Also writes log.txt, the race details for the dashboard: compressed and AES-GCM encrypted, because this repository is
public. Members of the hub get the key from its database after signing in.
Usage: SALT=<secret> python3 sync.py      (needs: pip install cryptography; token: env G61_TOKEN, or injected by the proxy)
Output: {"updated":iso,"races":[[driver key, race key, start, clean, endurance], ...]}
Keys are salted hashes, no names. Every race appears once per driver, so a second run never pays twice.
At most 1 request per second. The last 7 days are read again on each run, because laps can be uploaded late."""
import base64, hashlib, json, os, time, unicodedata, urllib.error, urllib.parse, urllib.request, zlib
from datetime import datetime, timedelta, timezone

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

FROM = datetime(2026, 12, 23, 3, 0, 5, tzinfo=timezone.utc)  # start of the reward system
LOG_FROM = datetime(2026, 9, 15, tzinfo=timezone.utc)  # 2026 Season 4
BASE, TEAM, OUT, LOG = "https://garage61.net/api/v1", "fric-simracing", "races.json", "log.txt"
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


def log_key():
    return hashlib.sha256((SALT + "log").encode()).digest()


def read_log():
    try:
        raw = base64.b64decode(open(LOG).read())
    except FileNotFoundError:
        return {}
    rows = json.loads(zlib.decompress(AESGCM(log_key()).decrypt(raw[:12], raw[12:], None)))
    return {(r["d"], r["id"]): r for r in rows}


def write_log(rows):
    nonce = os.urandom(12)
    data = zlib.compress(json.dumps(rows, separators=(",", ":"), ensure_ascii=False).encode(), 9)
    with open(LOG, "w") as f:
        f.write(base64.b64encode(nonce + AESGCM(log_key()).encrypt(nonce, data, None)).decode())


def details(slug, e, laps, start, clean, endurance):
    """One log entry. Laps, best and average are counted like iRacing does: pit laps included, last cut-off lap not."""
    done = [l for l in laps if not l.get("incomplete") and (l.get("lapTime") or 0) > 0]
    track, car = e.get("track") or {}, e.get("car") or {}
    return {"d": key(slug), "id": e["id"], "sub": e.get("platformEvent"), "at": iso(start), "ev": e.get("name") or "",
            "car": car.get("name"), "ci": car.get("id"), "tr": track.get("name"), "tv": track.get("variant") or "",
            "n": len(done), "best": round(min(l["lapTime"] for l in done), 4) if done else None,
            "avg": round(sum(l["lapTime"] for l in done) / len(done), 4) if done else None,
            "ir": next((l["driverRating"] for l in laps if l.get("driverRating")), None), "c": int(clean), "e": int(endurance)}


def races(after, log):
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
            # Garage61 lists some races without any laps: the race counts, but there are no times.
            if any(x["sessionType"] == 3 for x in event.get("sessions", [])) and not event.get("laps"):
                for slug in (x["slug"] for x in e.get("drivers", []) if x.get("slug")):
                    log[key(slug), e["id"]] = details(slug, e, [], time_of(e["startedAt"]), False, False)
                    out[key(slug), key(e["id"])] = [key(slug), key(e["id"]), e["startedAt"], 0, 0]
            continue
        end = max(time_of(l["startTime"]) + timedelta(seconds=l.get("lapTime") or 0) for x in laps.values() for l in x)
        first = min(time_of(l["startTime"]) for x in laps.values() for l in x)
        # A few events report a race start before the event itself: use the first race lap there.
        green = [t for t in (time_of(x["startedAt"]) for x in event["sessions"] if x["sessionType"] == 3) if t >= time_of(e["startedAt"])]
        endurance = end - min(green + [first]) >= timedelta(hours=2)
        for slug, x in laps.items():
            full = [l for l in x if not l.get("incomplete")]
            clean = len(full) >= 3 and not any(l.get("offtrack") for l in x)
            log[key(slug), e["id"]] = details(slug, e, x, min(green + [first]), clean, endurance)
            out[key(slug), key(e["id"])] = [key(slug), key(e["id"]), e["startedAt"], int(clean), int(endurance)]
    return out


def main():
    try:
        old = {(r[0], r[1]): r for r in json.load(open(OUT))["races"]}
    except FileNotFoundError:
        old = {}
    now = datetime.now(timezone.utc)
    log = read_log()
    cards = {k: r["x"] for k, r in log.items() if r.get("x")}  # values from the Discord cards, see cards.py
    new = races(now - timedelta(days=7) if old and log else LOG_FROM, log)
    for k, x in cards.items():
        log[k]["x"] = x
    new = {k: r for k, r in new.items() if time_of(r[2]) >= FROM}
    rows = sorted({**old, **new}.values(), key=lambda r: (r[2], r[0]))
    write_log(sorted(log.values(), key=lambda r: (r["at"], r["d"])))
    with open(OUT, "w") as f:
        json.dump({"updated": iso(now), "races": rows}, f, indent=0, separators=(",", ":"))
    print(len(old), "races before,", len(rows), "now,", len(log), "in the log")


if __name__ == "__main__":
    main()
