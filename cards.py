#!/usr/bin/env python3
"""Adds what Garage61 does not have (start, finish, SR, split, SoF, laps led, incidents) to log.txt, taken from the race
reports of RacePulseBot in the team's Discord. The reports come from the edge function in functions/results.
Usage: SALT=<secret> python3 cards.py <address of the edge function>
Add a message id as second argument to read the 100 messages before it."""
import json, re, sys, unicodedata, urllib.request
from datetime import datetime, timezone

from sync import TEAM, get, iso, key, log_key, read_log, write_log

LIMITS = {"ir": (1, 15000), "st": (1, 80), "fi": (1, 80), "dir": (-400, 400), "dsr": (-5, 5), "sp": (1, 200), "spn": (1, 200),
          "sof": (1, 12000), "ent": (1, 80), "led": (0, 1000), "inc": (0, 200), "len": (1, 1600), "n": (0, 3000), "avg": (5, 1500)}  # n, avg: laps as iRacing counts them


def plain(name):
    n = "".join(c for c in unicodedata.normalize("NFKD", name or "").lower() if c == " " or "a" <= c <= "z")
    return re.sub("([aou])e", r"\1", n).strip()


def add(log, reports, team=()):
    """Same subsession and same driver = same race. RacePulseBot names the driver by Discord user or by iRacing name ("u").
    Who that is follows from the first race where laps and average fit only one driver of the subsession. Until then the
    display name decides, if it is exactly the full name of one team member. team: [(full name, driver key), ...]"""
    who, used = {r["x"]["u"]: r["d"] for r in log.values() if r.get("x", {}).get("u")}, 0
    pairs = [(p, [r for r in log.values() if r["sub"] and str(r["sub"]) == str(p.get("sub"))]) for p in reports if p.get("u")]
    for p, races in pairs:
        fit = [r for r in races if r["avg"] and p.get("avg") and r["n"] == p["n"] > 1 and abs(r["avg"] - p["avg"]) < 0.01]
        if len(fit) == 1:
            who.setdefault(p["u"], fit[0]["d"])
    for p, races in pairs:
        named = [d for name, d in team if " " in plain(name) and plain(name) == plain(p.get("nm"))]
        if p["u"] not in who and len(named) == 1 and named[0] not in who.values():
            who[p["u"]] = named[0]
    for p, races in pairs:
        d = who.get(p["u"])
        if not d or not p.get("sub") or not p.get("at"):
            continue
        # A race that Garage61 does not have stays in the log on its own ("sub..."), so its rewards never disappear.
        own = (d, "sub%d" % p["sub"])
        r = next((r for r in races if r["d"] == d and r["id"] != own[1]), None)
        if r:
            log.pop(own, None)
        else:
            r = log[own] = {**log.get(own, {}), "d": d, "id": own[1], "sub": p["sub"], "at": iso(datetime.fromtimestamp(p["at"], timezone.utc)),
                            "ev": p.get("ev", ""), "car": p.get("car"), "tr": p.get("tr"), "tv": "", "n": p["n"], "best": p.get("best"),
                            "avg": p.get("avg"), "ir": p.get("ir"), "c": 0, "e": 0}
        r["ev"] = r["ev"] or p.get("ev", "")  # Garage61 does not always know the series
        x = {k: p[k] for k, (low, high) in LIMITS.items() if p.get(k) is not None and low <= p[k] <= high}
        x.update({k: p[k] for k in ("sr0", "sr") if re.fullmatch(r"[RDCBAP] \d\.\d\d", str(p.get(k)))})  # license before and after
        r["x"], used = {**r.get("x", {}), **x, "u": p["u"], "at": p["at"]}, used + 1
    return used


def main():
    req = urllib.request.Request(sys.argv[1] + "".join("?before=" + str(int(b)) for b in sys.argv[2:]), headers={"x-key": log_key().hex()})
    with urllib.request.urlopen(req, timeout=30) as r:
        reports = json.load(r)
    log = read_log()
    team = [(m.get("firstName", "") + " " + m.get("lastName", ""), key(m["slug"])) for m in get("/teams/" + TEAM).get("members", [])]
    used = add(log, reports, team)
    if used:
        write_log(sorted(log.values(), key=lambda r: (r["at"], r["d"])))
    print(used, "of", len(reports), "reports matched")


if __name__ == "__main__":
    main()
