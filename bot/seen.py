"""Rolling raw files of the site fetchers. A fetch sees only the newest PAGES of a site (4 for the frequent pass, ~30 for
the deep one), so raw/<site>.json is the union of what recent passes saw: every item carries `_seen` (when a pass last saw
it), a pass refreshes the stamp of what it saw and keeps the rest until it was unseen for GONE_DAYS. db.sync marks a
site listing `gone` by the same rule (listings.last_seen), never because one pass did not return it."""
from datetime import datetime, timedelta, timezone

GONE_DAYS = 3


def stamp(days_ago=0):
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat(timespec="seconds")


def merge(path, fresh, key, seller="owner"):
    """fresh items (newest first) + the older ones of the file still within GONE_DAYS -> the file; returns the new list.
    `_seller`: owner | agency, set by the pass that saw the item (a fresh one overrides the old)."""
    import json
    import os
    t, cutoff = stamp(), stamp(GONE_DAYS)
    for i in fresh:
        i["_seen"] = t
        i.setdefault("_seller", seller)
    old = json.load(open(path)) if os.path.exists(path) else []
    ids = {key(i) for i in fresh}
    keep = [i for i in old if key(i) not in ids and (i.get("_seen") or "") >= cutoff]  # pre-`_seen` files: dropped once
    items = fresh + keep
    json.dump(items, open(path, "w"), ensure_ascii=False)
    return items


# myhome.ge / livo.ge show at most 5 pages (120 ads) of any query: a deep pass walks price bands (USD, filter price_from/price_to),
# each band is its own 5 pages, newest first. The frequent pass takes the first pages of the plain query.
OWNER_BANDS = [(0, 250), (250, 300), (300, 350), (350, 400), (400, 450), (450, 500), (500, 600), (600, 700), (700, 850),
               (850, 1100), (1100, 1600), (1600, 3000), (3000, None)]
AGENT_BANDS = [(0, 350), (350, 500), (500, 700), (700, 1000), (1000, None)]


def tnet_passes(deep):
    """[(owner_type, extra query, pages)] of one myhome / livo fetch; 24 ads a page."""
    if not deep:
        return [("physical", "", 4), ("agent", "", 2)]
    band = lambda a, b: f"&price_from={a}" + (f"&price_to={b}" if b else "")
    return [("physical", band(a, b), 5) for a, b in OWNER_BANDS] + [("agent", band(a, b), 3) for a, b in AGENT_BANDS]
