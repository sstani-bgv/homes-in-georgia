"""Irakli 11-30 (#4588): a commercial deal lost its lease term. Create keeps both dates for commercial; staff can fix
the term of a pending deal (event logged, T14 follows), agents can't, confirmed deals are closed to it."""
from app.models import Deal, Event
from tests.conftest import auth, make_user


def _deal(client, ag, op, **kw):
    r = client.post("/api/deals", headers=auth(op), json={
        "agent_id": ag.id, "deal_type": "rent", "sub_type": "commercial", "price": 1000, "commission_pct": 100,
        "address": "Kostava 1", "new_object": False, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def test_commercial_create_keeps_dates(db, client):
    ag, op = make_user(db, "agent"), make_user(db, "operator")
    d = _deal(client, ag, op, rent_from="2026-12-04", rent_to="2027-12-03")
    assert (d["sub_type"], d["rent_from"], d["rent_to"]) == ("commercial", "2026-12-04", "2027-12-03")


def test_staff_fix_dates(db, client):
    ag, op = make_user(db, "agent"), make_user(db, "operator")
    d = _deal(client, ag, op, rent_from="2026-11-30")
    url = f"/api/deals/{d['id']}/rent-dates"
    assert client.patch(url, headers=auth(ag), json={"rent_from": "2026-12-04"}).status_code == 403
    assert client.patch(url, headers=auth(op), json={"rent_from": "2026-12-04", "rent_to": "2026-12-01"}).status_code == 400
    r = client.patch(url, headers=auth(op), json={"rent_from": "2026-12-04", "rent_to": "2027-12-03"})
    assert r.status_code == 200, r.text
    db.expire_all()
    deal = db.get(Deal, d["id"])
    assert (str(deal.rent_from), str(deal.rent_to), deal.month) == ("2026-12-04", "2027-12-03", "12/2026")
    assert str(deal.t14_date) > "2026-12-04"
    assert db.query(Event).filter_by(entity="deal", entity_id=str(d["id"]), action="rent_dates").count() == 1
    deal.status = "confirmed"
    db.commit()
    assert client.patch(url, headers=auth(op), json={"rent_from": "2026-12-05"}).status_code == 409
