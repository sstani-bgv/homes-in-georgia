"""livo.ge: Tbilisi flat rentals, owners and agencies (item `_seller`) -> raw/livo.json (rolling, seen.py).
Livo is a TNET front over the same statements base as myhome.ge (same ids, fields and tnet.ge photos), but its search
pages answer plain HTTP: the page streams the results in the Next.js flight data (self.__next_f), parsed here. Items keep
the myhome item shape, so ingest reuses the myhome conversion; the same flat from both sites is merged by dedupe.
Phones are not stored."""
import json
import re

import sys
import time

import httpx

import seen

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0 Safari/537.36"
URL = "https://livo.ge/en/rent?deal_types=2&real_estate_types=1&cities=1&owner_type={}&currency_id=2&order_by=date&sequence=desc&page={}"


def flight(html):
    """Concatenated self.__next_f payload of a Next.js app-router page."""
    return "".join(json.loads(f'"{c}"') for c in re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', html, re.S))


def statements(html):
    """Search result statements embedded in the page (objects that start with id + metro_station_id)."""
    txt, dec, out = flight(html), json.JSONDecoder(), []
    for m in re.finditer(r'\{"id":\d+,"metro_station_id"', txt):
        try:
            out.append(dec.raw_decode(txt, m.start())[0])
        except ValueError:
            continue
    return out


def main(deep=False):
    items, ids = [], set()
    with httpx.Client(headers={"User-Agent": UA}, timeout=30, follow_redirects=True) as c:
        for owner_type, extra, n in seen.tnet_passes(deep):
            for page in range(1, n + 1):
                got = None
                for attempt in range(3):  # a transient error is retried, then the band is skipped: one bad page must not drop the pass
                    try:
                        r = c.get(URL.format(owner_type, page) + extra)
                        r.raise_for_status()
                        got = [i for i in statements(r.text) if i["deal_type_id"] == 2]
                        break
                    except Exception as e:  # noqa: BLE001
                        print(owner_type, extra, "page", page, "failed:", repr(e)[:100])
                        time.sleep(10 * (attempt + 1))
                if got is None:
                    break
                batch = [i for i in got if i["id"] not in ids]
                for i in batch:  # the site's own mark wins (TNET user_type, as on myhome); else the query's
                    ut = (i.get("user_type") or {}).get("type") or ("physical" if owner_type == "physical" else "agent")
                    i["_seller"] = "owner" if ut == "physical" else "agency"
                ids.update(i["id"] for i in batch)
                items += batch
                print(owner_type, extra, "page", page, len(batch))
                time.sleep(1)
                if len(got) < 24:  # the last page (the site stops at 5)
                    break
    items.sort(key=lambda i: i.get("last_updated") or "", reverse=True)  # price bands came one after another: newest first again
    assert items, "no rentals parsed: the page layout changed"
    items = seen.merge("raw/livo.json", items, lambda i: i["id"])
    print("saved", len(items))


if __name__ == "__main__":
    main("--deep" in sys.argv)
