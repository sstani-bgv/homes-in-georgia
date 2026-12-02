from app.models import Property
from app.services import properties
from tests.conftest import auth, make_listing, make_user


def _take(db, client, lid, **kw):
    ag = make_user(db, "agent", "Георгий")
    listing = make_listing(db, lid, **kw)
    pid = client.post("/api/properties", json={"listing_id": listing.id}, headers=auth(ag)).json()["id"]
    return db.get(Property, pid).description


def test_take_never_copies_the_russian_ad_text(db, client, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert _take(db, client, "ss8001", description_ru="Просторная квартира в Ваке") is None  # no translator: nothing


def test_take_uses_the_english_text_of_the_ad(db, client):
    assert _take(db, client, "ss8002", description_ru="Просторная квартира", description_en="Spacious flat") == "Spacious flat"


def test_take_translates_the_russian_text(db, client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    class L:
        def ask(self, *a, **k): return {"en": "Spacious flat in Vake"}
    monkeypatch.setattr("app.services.contracts._llm", lambda: L())
    assert _take(db, client, "ss8003", description_ru="Просторная квартира в Ваке") == "Spacious flat in Vake"
    assert properties.listing_description_en.__doc__
