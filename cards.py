#!/usr/bin/env python3
"""Adds what Garage61 does not have (start, finish, SR, split, SoF, laps led, incidents) to log.txt, taken from the race
reports of RacePulseBot in the team's Discord. The reports come from the edge function in functions/results.
Usage: SALT=<secret> python3 cards.py <address of the edge function>
Add a message id as second argument to read the 100 messages before it."""
import json, sys, urllib.request

from sync import log_key, read_log, write_log

LIMITS = {"ir": (1, 15000), "st": (1, 80), "fi": (1, 80), "dir": (-400, 400), "dsr": (-5, 5), "sp": (1, 200), "spn": (1, 200),
          "sof": (1, 12000), "ent": (1, 80), "led": (0, 1000), "inc": (0, 200)}


def add(log, reports):
    """Same subsession and same driver = same race. RacePulseBot names the driver by Discord user or by iRacing name ("u").
    Who that is follows from the first race where laps and average fit only one driver of the subsession."""
    who, used = {r["x"]["u"]: r["d"] for r in log.values() if r.get("x", {}).get("u")}, 0
    pairs = [(p, [r for r in log.values() if r["sub"] and str(r["sub"]) == str(p.get("sub"))]) for p in reports if p.get("u")]
    for p, races in pairs:
        fit = [r for r in races if r["avg"] and p.get("avg") and r["n"] == p["n"] > 1 and abs(r["avg"] - p["avg"]) < 0.01]
        if len(fit) == 1:
            who.setdefault(p["u"], fit[0]["d"])
    for p, races in pairs:
        for r in races:
            if r["d"] == who.get(p["u"]):
                x = {k: p[k] for k, (low, high) in LIMITS.items() if k in p and low <= p[k] <= high}
                r["x"], used = {**r.get("x", {}), **x, "u": p["u"]}, used + 1
    return used


def main():
    req = urllib.request.Request(sys.argv[1] + "".join("?before=" + str(int(b)) for b in sys.argv[2:]), headers={"x-key": log_key().hex()})
    with urllib.request.urlopen(req, timeout=30) as r:
        reports = json.load(r)
    log = read_log()
    used = add(log, reports)
    if used:
        write_log(sorted(log.values(), key=lambda r: (r["at"], r["d"])))
    print(used, "of", len(reports), "reports matched")


if __name__ == "__main__":
    main()
