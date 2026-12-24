#!/usr/bin/env python3
"""Adds what Garage61 does not have (start, finish, SR, split, SoF, laps led, incidents) to log.txt, taken from the race
reports of RacePulseBot in the team's Discord. The reports come from the edge function in functions/results.
Usage: SALT=<secret> python3 cards.py <address of the edge function>
A report is only used if laps, best and average lap match exactly one race from Garage61."""
import json, sys, urllib.request

from sync import log_key, read_log, write_log

LIMITS = {"st": (1, 80), "fi": (1, 80), "dir": (-400, 400), "dsr": (-5, 5), "sp": (1, 200), "spn": (1, 200),
          "sof": (1, 12000), "ent": (1, 80), "led": (0, 1000), "inc": (0, 200)}


def add(log, reports):
    used = 0
    for p in reports:
        if not p.get("best") or not p.get("avg"):
            continue
        hit = [r for r in log.values() if r["best"] and r["n"] == p["n"] and abs(r["best"] - p["best"]) < 0.0015 and abs(r["avg"] - p["avg"]) < 0.0015]
        x = {k: p[k] for k, (low, high) in LIMITS.items() if k in p and low <= p[k] <= high}
        if len(hit) == 1:
            # "u" is the Discord user, so the page can show a new report before Garage61 has the race.
            hit[0]["x"], used = {**hit[0].get("x", {}), **x, "m": p["m"], **({"u": p["u"]} if "u" in p else {})}, used + 1
    return used


def main():
    req = urllib.request.Request(sys.argv[1], headers={"x-key": log_key().hex()})
    with urllib.request.urlopen(req, timeout=30) as r:
        reports = json.load(r)
    log = read_log()
    used = add(log, reports)
    if used:
        write_log(sorted(log.values(), key=lambda r: (r["at"], r["d"])))
    print(used, "of", len(reports), "reports matched")


if __name__ == "__main__":
    main()
