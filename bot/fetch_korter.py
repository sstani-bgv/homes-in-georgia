"""korter.ge: Tbilisi flat rentals, owners and agencies (item `_seller`) -> raw/korter.json (+ detail fields in raw/korter_details.json).
Pages are server-rendered with the app state in window.INITIAL_STATE: the listing (?seller_type=owner) gives price, area,
rooms, floor, district and the building pin; the detail page adds the description, all photos, bedrooms, bathrooms,
balcony and the seller type. Details are cached by object id, so a refresh only opens pages of new listings.
Phones from the page are not stored.
Only ?seller_type=owner filters: the plain listing (newest first) minus the owner ads is the agencies'. The owner pass is
always longer than the plain one, so an owner ad on the plain pages is on the owner pages too. Rolling raw file (seen.py)."""
import json
import os
import sys
import time

import httpx

import seen

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0 Safari/537.36"
BASE = "https://korter.ge"
URL = BASE + "/en/apartments-for-rent-tbilisi?{}page={}"
SHALLOW = {"seller_type=owner&": 4, "": 2}  # query -> pages (20 each); "" = all sellers, the owner ads are dropped from it
DEEP = {"seller_type=owner&": 20, "": 8}
DETAIL_CAP = 150
DETAILS = "raw/korter_details.json"
KEEP = ("description", "bedroomCount", "bathroomCount", "hasBalcony", "hasTerrace", "parking", "videoLink", "livingArea",
        "kitchenArea", "ceilingHeight", "builtYear", "publishTime")


def state(html):
    i = html.find("window.INITIAL_STATE")
    if i < 0:
        raise ValueError("no INITIAL_STATE on the page")
    return json.JSONDecoder().raw_decode(html, html.index("{", i))[0]


def listing(html):
    return state(html)["apartmentListingStore"]["apartments"]


def detail_fields(html):
    s = state(html)["layoutLandingStore"]
    lay, seller = s["layout"], s.get("seller") or {}
    d = {k: lay.get(k) for k in KEEP}
    d["images"] = [im["mediaSrc"]["default"]["x1"] for im in lay.get("images") or [] if im.get("mediaSrc")]
    d["seller_type"] = seller.get("sellerType")
    return d


def main(details_only=False, deep=False):
    with httpx.Client(headers={"User-Agent": UA}, timeout=30, follow_redirects=True) as c:
        if details_only:  # --details-only: detail pages for the listings already in raw/korter.json
            return details(c, json.load(open("raw/korter.json")))
        items, ids = [], set()
        for query, n in (DEEP if deep else SHALLOW).items():
            for page in range(1, n + 1):
                r = c.get(URL.format(query, page))
                r.raise_for_status()
                batch = [i for i in listing(r.text) if i.get("section") == "rent" and i["objectId"] not in ids]
                for i in batch:  # the owner pass comes first: whatever it saw is already in ids
                    i["_seller"] = "owner" if query else "agency"
                ids.update(i["objectId"] for i in batch)
                items += batch
                print(query or "all", "page", page, len(batch))
                time.sleep(1)
                if not batch:
                    break
        assert items, "no rentals parsed: the page layout changed"
        items = seen.merge("raw/korter.json", items, lambda i: i["objectId"])
        print("saved", len(items))
        details(c, items)


def details(c, items):
    cache = json.load(open(DETAILS)) if os.path.exists(DETAILS) else {}
    new = [i for i in items if str(i["objectId"]) not in cache]
    new.sort(key=lambda i: i.get("_seller") != "owner")  # owners first; the rest next pass
    new = new[:DETAIL_CAP]
    for n, i in enumerate(new, 1):
        try:
            r = c.get(BASE + i["link"])
            r.raise_for_status()
            cache[str(i["objectId"])] = detail_fields(r.text)
        except Exception as e:  # a missing detail only means fewer facts for that listing
            print("detail failed", i["objectId"], repr(e)[:120])
        if n % 20 == 0 or n == len(new):
            json.dump(cache, open(DETAILS, "w"), ensure_ascii=False)
        time.sleep(1)
    live = {str(i["objectId"]) for i in items}
    json.dump({k: v for k, v in cache.items() if k in live}, open(DETAILS, "w"), ensure_ascii=False)
    print(f"details: {len(new)} new pages, {len(live & set(cache))}/{len(items)} have details")


if __name__ == "__main__":
    main("--details-only" in sys.argv, "--deep" in sys.argv)
