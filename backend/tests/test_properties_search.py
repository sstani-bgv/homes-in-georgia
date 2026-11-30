from app.models import Owner, Property
from tests.conftest import auth, make_user


def test_objects_search_finds_published_and_archived(db, client):
    op = make_user(db, "operator", "Оператор")
    ag1, ag2 = make_user(db, "agent", "Агент1"), make_user(db, "agent", "Агент2")
    o = Owner(name="Давид Гиоргадзе", phone="+995 555 12 34 56", phone_norm="555123456", phones=[])
    db.add(o); db.flush()
    pub = Property(address="ул. Алексидзе 3", status="published", agent_id=ag1.id, owner_id=o.id)
    arc = Property(address="ул. Алексидзе 7", status="archived", agent_id=ag2.id)
    db.add_all([pub, arc]); db.commit()
    ids = lambda qs, u: sorted(i["id"] for i in client.get(f"/api/properties?{qs}", headers=auth(u)).json()["items"])
    assert ids("q=Алексидзе", op) == [pub.id, arc.id]  # all statuses, no base filter
    assert ids("q=Алексидзе&status=archived", op) == [arc.id]
    assert ids("q=Гиоргадзе", op) == [pub.id]  # owner name
    assert ids("q=555 12 34", op) == [pub.id] and ids("q=Алексидзе 5551234", op) == [pub.id]  # owner phone fragment
    assert ids("q=Алексидзе", ag1) == [pub.id]  # an agent sees only his own
    assert ids("q=Гиоргадзе", ag2) == []
