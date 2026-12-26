#!/usr/bin/env python3
"""Writes laps.txt: race laps per track and driver in the last three times 12 months, from the Garage61 team statistics.
The hub uses it for the starting odds of "Wer fährt die meisten Runden?". Encrypted like log.txt, see sync.py.
Usage: SALT=<secret> python3 laps.py      (run it now and then, e.g. once per season; the hub adds newer races itself)
Output: {"to":day,"t":{track:{driver key:[laps last 12 months, the 12 months before, and before that]}}}"""
import base64, json, os, re, zlib
from datetime import date, timedelta

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from sync import TEAM, get, key, log_key


def main():
    tracks = get("/tracks")
    tracks = tracks.get("items", tracks) if isinstance(tracks, dict) else tracks
    name = {t["id"]: re.sub(r" - (Oval - )?20\d\d$", "", t["name"]) for t in tracks}
    today, out = date.today(), {}
    for r in get("/teams/" + TEAM + "/statistics").get("drivingStatistics", []):
        age = (today - date.fromisoformat(r["day"])) // timedelta(days=365)
        if r["sessionType"] != 3 or not 0 <= age < 3 or not r["lapsDriven"] or r["track"] not in name:
            continue
        out.setdefault(name[r["track"]], {}).setdefault(key(r["user"]), [0, 0, 0])[age] += r["lapsDriven"]
    nonce = os.urandom(12)
    data = zlib.compress(json.dumps({"to": today.isoformat(), "t": out}, separators=(",", ":"), ensure_ascii=False).encode(), 9)
    with open("laps.txt", "w") as f:
        f.write(base64.b64encode(nonce + AESGCM(log_key()).encrypt(nonce, data, None)).decode())
    print(len(out), "tracks", {k: v for k, v in out.items() if k.startswith("Watkins")})


if __name__ == "__main__":
    main()
