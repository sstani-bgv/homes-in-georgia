"""Stage 7: a deal picks its object from the base (search, prefill, another agent's object blocked); «Объекта нет в
базе» creates an object the operator must verify before the deal is confirmed; the matcher sends known objects back."""
from app.models import Deal, Lead, Owner, Property
from app.services.common import now_text
from tests.conftest import auth, make_client, make_listing, make_user

PHONE = "+995 599 20 30 40"
E164 = "+995599203040"  # how the owner keeps it (11-18)


def _object(db, client, agent, lid="ss1", cadastral="01.14.05.003.017"):
    pid = client.post("/api/properties", json={"listing_id": make_listing(db, lid).id}, headers=auth(agent)).json()["id"]
    client.post(f"/api/properties/{pid}/owner", json={"is_owner": True, "owner_name": "Нана", "owner_phone": PHONE},
                headers=auth(agent))
    client.patch(f"/api/properties/{pid}", json={"cadastral_code": cadastral, "post_fields": {"metro": "Rustaveli"}},
                 headers=auth(agent))
    return pid


def _search(client, user, **params):
    return client.get("/api/properties/deal-search", params=params, headers=auth(user)).json()["items"]


def test_picker_search_scoping_and_prefill(db, client):
    zaza = make_user(db, "agent", "Zaza Beridze", agent_tag="Zaza")
    levan = make_user(db, "agent", "Леван")
    nino = make_user(db, "operator", "Нино")
    pid = _object(db, client, zaza)

    # the owner's agent finds it by address, #id, cadastral and the owner's phone in any format, with all the data
    for q in ("Палиашвили", f"#{pid}", "01.14.05", "599203040"):
        rows = _search(client, zaza, q=q)
        assert [r["id"] for r in rows] == [pid], q
    f = rows[0]["fields"]
    assert rows[0]["blocked"] is None and f["owner_phone"] == E164 and f["owner_name"] == "Нана"
    assert f["address"] == "ул. Палиашвили 10" and f["cadastral"] == "01.14.05.003.017" and f["metro"] == "Rustaveli"
    assert f["price"] == 850 and f["ad_link"] == "https://ss.ge/ss1" and f["is_exclusive"] is False
    # another agent sees the object only as «закреплён», no owner, no data
    r = _search(client, levan, q="599 20 30 40")[0]
    assert r["blocked"] == "Объект закреплён за #Zaza" and r["fields"] is None
    assert _search(client, nino, pid=pid)[0]["fields"]["owner_phone"] == E164  # staff see everything
    assert _search(client, zaza, q="x") == []

    # «Оформить сделку» from the object card (pid): the object's agent and the lead in work on it
    r = _search(client, zaza, pid=pid)[0]
    assert r["agent_id"] == zaza.id and r["lead_id"] is None
    lead = Lead(client_id=make_client(db).id, listing_id=make_listing(db, "ld1").id, agent_id=zaza.id, status="contract", created_at=now_text(), updated_at=now_text(),
                property_id=pid)
    db.add(lead)
    db.commit()
    assert _search(client, zaza, pid=pid)[0]["lead_id"] == lead.id
    assert _search(client, nino, pid=pid)[0]["lead_id"] == lead.id
    assert "lead_id" not in _search(client, levan, pid=pid)[0]  # another agent's object: nothing
    assert "lead_id" not in _search(client, zaza, q=f"#{pid}")[0]

    # the deal takes the object's data whatever the form says, and links the object
    r = client.post("/api/deals", headers=auth(zaza), json={
        "property_id": pid, "price": 1, "address": "липовый адрес", "owner_phone": "+995 500 00 00 00",
        "rent_from": "2030-01-01"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["property_id"] == pid and d["address"] == "ул. Палиашвили 10" and d["owner_phone"] == E164
    assert d["price"] == 1 and d["listing_price"] == 850 and d["cadastral"] == "01.14.05.003.017" and d["metro"] == "Rustaveli"
    card = client.get(f"/api/deals/{d['id']}", headers=auth(zaza)).json()
    assert card["property"] == {"id": pid, "address": "ул. Палиашвили 10", "status": "owner_confirmed", "needs_check": False}
    assert client.get(f"/api/properties/{pid}", headers=auth(zaza)).json()["deals"][0]["id"] == d["id"]

    # another agent can't file a deal on it; staff can
    r = client.post("/api/deals", headers=auth(levan), json={"property_id": pid, "price": 850, "rent_from": "2030-01-01"})
    assert r.status_code == 409 and r.json() == {"detail": "Объект закреплён за #Zaza", "code": "object_taken"}
    r = client.post("/api/deals", headers=auth(nino), json={"property_id": pid, "agent_id": levan.id, "price": 850})
    assert r.status_code == 200 and r.json()["owner_phone"] == E164


def test_new_object_from_deal_needs_verification(db, client):
    levan = make_user(db, "agent", "Леван", agent_tag="Levan")
    nino = make_user(db, "operator", "Нино")
    body = {"new_object": True, "price": 700, "address": "ул. Чавчавадзе 5", "cadastral": "01.10.13.001.002",
            "ad_link": "https://myhome.ge/123", "metro": "Rustaveli", "owner_name": "Гоча", "owner_phone": "555 11 22 33",
            "rent_from": "2030-02-01"}
    r = client.post("/api/deals", headers=auth(levan), json=body)
    assert r.status_code == 200, r.text
    d = r.json()
    p = db.get(Property, d["property_id"])
    assert p.source_type == "deal" and p.verified_at is None and p.agent_id == levan.id and p.address == "ул. Чавчавадзе 5"
    assert p.cadastral_code == "01.10.13.001.002" and p.source_url == "https://myhome.ge/123" and p.post_fields == {"metro": "Rustaveli"}
    assert db.get(Owner, p.owner_id).agent_id == levan.id  # stage 6.5: the owner is Levan's
    assert d["status"] == "pending" and d["owner_phone"] == "+995555112233"
    assert client.get(f"/api/deals/{d['id']}", headers=auth(nino)).json()["property"]["needs_check"] is True
    assert client.get(f"/api/properties/{p.id}", headers=auth(nino)).json()["needs_check"] is True

    # confirm is blocked until the operator verifies the object
    r = client.post(f"/api/deals/{d['id']}/confirm", headers=auth(nino))
    assert r.status_code == 409 and r.json()["code"] == "object_unverified"
    assert client.post(f"/api/properties/{p.id}/verify", headers=auth(levan)).status_code == 403
    v = client.post(f"/api/properties/{p.id}/verify", headers=auth(nino)).json()
    assert v["verified_at"] and v["needs_check"] is False
    r = client.post(f"/api/deals/{d['id']}/confirm", headers=auth(nino))
    assert r.status_code == 200 and r.json()["status"] == "confirmed"
    db.expire_all()
    assert db.get(Property, p.id).status == "rented"


def test_new_object_known_to_matcher_must_be_picked(db, client):
    zaza = make_user(db, "agent", "Zaza Beridze", agent_tag="Zaza")
    pid = _object(db, client, zaza)
    n = db.query(Property).count()
    db.get(Property, pid).post_url = "https://t.me/rent_tbilisi_ge/556045"  # Irakli 11-25: the link of our own post
    db.commit()
    for extra in ({"cadastral": "01 14 05 003 017"}, {"ad_link": "https://ss.ge/ss1"},
                  {"ad_link": "https://t.me/rent_tbilisi_ge/556045"},
                  {"owner_phone": "599203040", "address": "Палиашвили 10"}):
        body = {"new_object": True, "price": 850, "address": "где-то", "rent_from": "2030-01-01", **extra}
        r = client.post("/api/deals", headers=auth(zaza), json=body)
        assert r.status_code == 409 and r.json()["code"] == "object_exists", extra
        assert f"#{pid}" in r.json()["detail"]
    assert db.query(Property).count() == n and db.query(Deal).count() == 0
    # the same owner's phone at another address is a new object; another agent is stopped by the owner binding (6.5)
    levan = make_user(db, "agent", "Леван")
    r = client.post("/api/deals", headers=auth(levan), json={"new_object": True, "price": 500, "address": "ул. Другая 1",
                                                            "owner_phone": PHONE, "rent_from": "2030-01-01"})
    assert r.status_code == 409 and r.json()["code"] == "owner_taken"
    assert db.query(Property).count() == n and db.query(Deal).count() == 0


def test_deal_price_apart_from_listing_price(db, client):
    """P0-3: the object is published at 1100, the deal is made at 1000: the deal keeps 1000, the commission is counted
    from it, the ad's price is stored beside it (with the reason) and the object is not rewritten."""
    from app.models import Event, Property
    zaza = make_user(db, "agent", "Zaza Beridze", agent_tag="Zaza")
    pid = _object(db, client, zaza)
    db.get(Property, pid).price = 1100
    db.commit()
    r = client.post("/api/deals", headers=auth(zaza), json={"property_id": pid, "price": 1000, "price_reason": "скидка за срок", "rent_from": "2030-01-01"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert (d["price"], d["listing_price"], d["price_reason"]) == (1000, 1100, "скидка за срок")
    assert d["commission_total"] == 500  # 50% of the actual price, not of 1100
    db.expire_all()
    assert float(db.get(Property, pid).price) == 1100
    ev = db.query(Event).filter_by(entity="deal", entity_id=str(d["id"]), action="price_differs").one()
    assert ev.data["listing_price"] == 1100 and ev.data["price"] == 1000 and ev.data["reason"] == "скидка за срок"
    assert ev.actor_id == zaza.id and ev.at


def test_staff_deal_makes_object_exclusive(db, client):
    """The operator closes a deal as exclusive from the form: the object turns exclusive; an agent's flag is ignored."""
    from app.models import Property
    zaza = make_user(db, "agent", "Zaza Beridze", agent_tag="Zaza")
    nino = make_user(db, "operator", "Нино")
    p1 = _object(db, client, zaza)
    r2 = client.post("/api/properties", json={"listing_id": make_listing(db, "ss2", address="ул. Руставели 5", text="other").id}, headers=auth(zaza))
    p2 = r2.json()["id"]
    r = client.post("/api/deals", headers=auth(zaza), json={"property_id": p1, "is_exclusive": True, "rent_from": "2030-01-01"})
    assert r.status_code == 200 and r.json()["is_exclusive"] is False
    r = client.post("/api/deals", headers=auth(nino), json={"property_id": p2, "agent_id": zaza.id, "is_exclusive": True, "rent_from": "2030-01-01"})
    assert r.status_code == 200 and r.json()["is_exclusive"] is True
    db.expire_all()
    assert db.get(Property, p1).is_exclusive is False and db.get(Property, p2).is_exclusive is True


def test_staff_makes_pending_deal_exclusive(db, client):
    """Irakli #4589: a pending deal created non-exclusive is switched by staff; split recounted, object exclusive, agent forbidden."""
    from app.models import Property
    zaza = make_user(db, "agent", "Zaza Beridze", agent_tag="Zaza")
    nino = make_user(db, "operator", "Нино")
    p1 = _object(db, client, zaza)
    d = client.post("/api/deals", headers=auth(nino), json={"property_id": p1, "agent_id": zaza.id, "price": 1000, "commission_pct": 100, "rent_from": "2030-01-01"}).json()
    assert d["is_exclusive"] is False and d["platform_amount"] == 500
    url = f"/api/deals/{d['id']}/exclusive"
    assert client.patch(url, headers=auth(zaza)).status_code == 403
    r = client.patch(url, headers=auth(nino))
    assert r.status_code == 200 and r.json()["is_exclusive"] is True
    assert r.json()["platform_amount"] + r.json()["agent_amount"] == 1000  # recounted by calc(), the split adds up
    db.expire_all()
    assert db.get(Property, p1).is_exclusive is True
