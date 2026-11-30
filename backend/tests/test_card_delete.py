"""David 11-30: «Удалить карточку» — admin / superadmin only, a soft delete: the object leaves every list and the site."""
import pytest

from app.models import Event, Property, PropertyMedia
from app.services import channel_import, site_feed
from tests.conftest import auth, make_listing, make_user


def _pub(db, lid="ss1"):
    ag = make_user(db, "agent")
    from app.services import properties
    p = properties.take(db, make_listing(db, lid).id, ag)
    p.status, p.published_at, p.post_url = "published", properties.now(), "https://t.me/ch/77"
    db.add(PropertyMedia(property_id=p.id, kind="photo", path="x/1.jpg"))
    db.commit()
    return p


@pytest.mark.parametrize("role", ["operator", "agent", "recruit"])
def test_others_get_403(db, client, role):
    p = _pub(db)
    u = make_user(db, role)
    assert client.delete(f"/api/properties/{p.id}", headers=auth(u)).status_code == 403
    assert db.get(Property, p.id).deleted_at is None


@pytest.mark.parametrize("role", ["admin", "superadmin"])
def test_admin_deletes_and_it_disappears(db, client, role):
    p = _pub(db)
    pid, op = p.id, make_user(db, "operator")
    u = make_user(db, role)
    assert client.get(f"/api/properties/{pid}", headers=auth(op)).status_code == 200
    assert site_feed.find(db, f"o{pid}") is not None
    assert client.delete(f"/api/properties/{pid}", headers=auth(u)).json() == {"ok": True}
    assert client.get(f"/api/properties/{pid}", headers=auth(op)).status_code == 404
    ids = lambda qs: [x["id"] for x in client.get(f"/api/properties?{qs}", headers=auth(op)).json()["items"]]
    assert pid not in ids("base=1") and pid not in ids("base=1&status=archived") and pid not in ids("")
    assert pid not in [x["id"] for x in client.get("/api/properties/board", headers=auth(op)).json()["published"]]
    assert site_feed.find(db, f"o{pid}") is None and not site_feed.feed(db)["items"]
    row = db.query(Property).execution_options(include_deleted=True, populate_existing=True).filter(Property.id == pid).one()
    assert row.deleted_at is not None and row.deleted_by == u.id
    ev = db.query(Event).filter(Event.entity == "property", Event.entity_id == str(pid), Event.action == "deleted").one()
    assert ev.actor_id == u.id
    assert channel_import.known(db, "ch", 77)  # the import does not bring the same post back
