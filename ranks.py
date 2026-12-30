#!/usr/bin/env python3
"""Writes ranks.txt: world and country rank per driver (Sports Car iRating), as read by hand from Pitwall Hub.
There is no approved interface for this, so it is not part of the scheduled run. Encrypted like log.txt, see sync.py.
Usage: SALT=<secret> python3 ranks.py < ranks.json      (never commit ranks.json)
Input: {"at":day,"n":drivers worldwide,"c":{country:drivers},"r":{driver id of the hub:{"ir":iRating,"w":world rank,"l":[[country,rank,1 if approximate]],
"s":[poles,wins,top 3,top 5,races] since "from"}}}"""
import base64, json, os, sys, zlib

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from sync import log_key

d = json.load(sys.stdin)
for r in d["r"].values():
    assert 0 < r["w"] <= d["n"] and all(0 < x[1] <= d["c"][x[0]] for x in r["l"])
for r in d["r"].values():
    p, w, t3, t5, n = r["s"]
    assert w <= t3 <= t5 <= n and p <= n
nonce = os.urandom(12)
data = zlib.compress(json.dumps(d, separators=(",", ":")).encode(), 9)
with open("ranks.txt", "w") as f:
    f.write(base64.b64encode(nonce + AESGCM(log_key()).encrypt(nonce, data, None)).decode())
print(len(d["r"]), "drivers", d["at"])
