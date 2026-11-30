"""myhome.ge: Tbilisi flat rentals, owners and agencies (item `_seller`) -> raw/myhome.json (+ detail fields in raw/myhome_details.json).
The JSON API needs login now, but search pages embed page data in __NEXT_DATA__;
curl_cffi's Chrome TLS fingerprint gets past Cloudflare. Detail pages add the exact pin, the parameters list
(amenities, pets), rent period, YouTube / 3D links and the rendered labels (Status, Condition, Heating, Parking,
Bathrooms); cached by id, a refresh only opens pages of new listings (at most DETAIL_CAP a run, owners first).
Passes: frequent (the first 4 pages, newest by date) and `--deep` (price bands, 5 pages each: the site stops at page 5); raw/myhome.json is rolling (seen.py).
Phones are not stored."""
import json
import os
import re
import sys
import time

from curl_cffi import requests

import seen

URL = "https://www.myhome.ge/en/real-estate/?deal_types=2&real_estate_types=1&cities=1&owner_type={}&currency_id=2&page={}"
DETAIL_CAP = 150
DETAILS = "raw/myhome_details.json"
KEEP = ("lat", "lng", "parameters", "balconies", "rent_period", "youtube_link", "3d_url", "condition", "total_floors")
LABELS = ("Status", "Condition", "Bathrooms", "Heating", "Parking", "Hot water", "Ceiling height")


def next_data(html):
    return json.loads(re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.S).group(1))


def labels(html):
    """Rendered "Label|Value" pairs of the details block (the ids behind them have no public dictionary)."""
    t = re.sub(r"<(script|style)\b.*?</\1>", "", html, flags=re.S)
    toks = [x.strip() for x in re.sub(r"<[^>]+>", "|", t).split("|") if x.strip()]
    return {k: toks[n + 1] for n, k in enumerate(toks[:-1]) if k in LABELS}


def detail(i):
    html = requests.get(f"https://www.myhome.ge/en/pr/{i['id']}/{i.get('dynamic_slug') or ''}", impersonate="chrome", timeout=30).text
    qs = next_data(html)["props"]["pageProps"]["dehydratedState"]["queries"]
    st = next(q["state"]["data"]["data"]["statement"] for q in qs if q["queryKey"][1:2] == ["details"])
    out = {k: st.get(k) for k in KEEP}
    out["parameters"] = [{"key": p.get("key")} for p in st.get("parameters") or []]
    out["labels"] = labels(html)
    return out


def main(details_only=False, deep=False):
    if details_only:  # --details-only: detail pages for the listings already in raw/myhome.json
        return details(json.load(open("raw/myhome.json")))
    items, ids = [], set()
    for owner_type, extra, n in seen.tnet_passes(deep):
        for page in range(1, n + 1):
            got = None
            for attempt in range(3):  # a page without __NEXT_DATA__ (Cloudflare, a rate limit) is retried, then the band is skipped
                try:
                    html = requests.get(URL.format(owner_type, page) + extra, impersonate="chrome", timeout=30).text
                    qs = next_data(html)["props"]["pageProps"]["dehydratedState"]["queries"]
                    # past the last page (the site stops at 5) the page has no list query at all
                    got = next((q["state"]["data"]["data"]["data"] for q in qs if q["queryKey"][:2] == ["statements", "list"]), [])
                    break
                except Exception as e:  # noqa: BLE001
                    print(owner_type, extra, "page", page, "failed:", repr(e)[:100])
                    time.sleep(10 * (attempt + 1))
            if got is None:
                break
            batch = [i for i in got if i["id"] not in ids]
            for i in batch:  # the site's own mark wins: physical = owner, agent / broker = agency
                i["_seller"] = "owner" if i["user_type"]["type"] == "physical" else "agency"
            ids.update(i["id"] for i in batch)
            items += batch
            print(owner_type, extra, "page", page, len(batch))
            time.sleep(1)
            if len(got) < 24:
                break
    items.sort(key=lambda i: i.get("last_updated") or "", reverse=True)  # price bands came one after another: newest first again
    assert items, "no listings parsed: the page layout changed"
    items = seen.merge("raw/myhome.json", items, lambda i: i["id"])
    print("saved", len(items))
    details(items)


def details(items):
    cache = json.load(open(DETAILS)) if os.path.exists(DETAILS) else {}
    new = [i for i in items if str(i["id"]) not in cache]
    new.sort(key=lambda i: i.get("_seller") != "owner")  # owners first; the rest next pass (ingest works without a detail)
    new = new[:DETAIL_CAP]
    for n, i in enumerate(new, 1):
        try:
            cache[str(i["id"])] = detail(i)
        except Exception as e:  # a missing detail only means fewer facts for that listing
            print("detail failed", i["id"], repr(e)[:120])
        if n % 20 == 0 or n == len(new):
            json.dump(cache, open(DETAILS, "w"), ensure_ascii=False)
        time.sleep(1)
    live = {str(i["id"]) for i in items}
    json.dump({k: v for k, v in cache.items() if k in live}, open(DETAILS, "w"), ensure_ascii=False)
    print(f"details: {len(new)} new pages, {len(live & set(cache))}/{len(items)} have details")


if __name__ == "__main__":
    main("--details-only" in sys.argv, "--deep" in sys.argv)
