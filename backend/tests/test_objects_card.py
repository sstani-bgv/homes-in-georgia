"""Stage 2: the object is the main entity: listings + publications per object, the publish paths write
property_publications, and the full card payload respects the owner-contact rule."""
from sqlalchemy import select, text

from app.models import ChannelPost, Deal, Property, PropertyListing, PropertyMedia, PropertyPublication
from app.services.properties import record_publication
from tests.conftest import auth, make_listing, make_user




def test_take_links_listing_and_publish_writes_publication(db, client):
    georgiy = make_user(db, "agent", "Георгий")
    nino = make_user(db, "operator", "Нино")
    listing = make_listing(db, "ss7002")
    pid = client.post("/api/properties", json={"listing_id": listing.id}, headers=auth(georgiy)).json()["id"]
    assert db.scalar(select(PropertyListing.property_id).where(PropertyListing.listing_id == "ss7002")) == pid
    db.add(PropertyMedia(property_id=pid, path="x/7002.jpg", kind="photo"))  # publishing needs a photo

    db.execute(text("UPDATE properties SET status = 'review' WHERE id = :i"), {"i": pid})
    db.commit()
    r = client.post(f"/api/properties/{pid}/publish", headers=auth(nino)).json()
    assert r["publications"] == [{**r["publications"][0], "channel": "tg", "status": "published",
                                  "url": "https://t.me/rent_tbilisi_ge/777", "message_id": "777"}]
    # the same post reported again updates its row, a new post adds one and links the matching channel post
    p = db.get(Property, pid)
    record_publication(db, p, "tg", "https://t.me/rent_tbilisi_ge/777", "777")
    db.add(ChannelPost(message_id="wg:45", link="https://t.me/c/123/45"))
    db.flush()
    record_publication(db, p, "tg", "https://t.me/c/123/45", "45")
    db.commit()
    r = client.get(f"/api/properties/{pid}", headers=auth(nino)).json()
    assert sorted(x["message_id"] for x in r["publications"]) == ["45", "777"]
    db.expire_all()
    assert db.scalar(select(ChannelPost.property_id).where(ChannelPost.message_id == "wg:45")) == pid


def test_card_payload_and_contact_rules(db, client):
    georgiy = make_user(db, "agent", "Георгий")
    levan = make_user(db, "agent", "Леван")
    listing = make_listing(db, "ss7003")
    pid = client.post("/api/properties", json={"listing_id": listing.id}, headers=auth(georgiy)).json()["id"]
    other = make_listing(db, "mh7003", source="myhome", urls='["https://myhome.ge/7003"]', price_usd=900)
    from app.services.properties import link_listing
    link_listing(db, db.get(Property, pid), other)
    db.add(Deal(property_id=pid, agent_id=georgiy.id, price=850, status="confirmed", client_name="Анна", client_phone="+995 5"))
    db.commit()

    mine = client.get(f"/api/properties/{pid}", headers=auth(georgiy)).json()
    ads = {a["listing_id"]: a for a in mine["listings"]}
    assert ads["ss7003"]["origin"] and not ads["mh7003"]["origin"]
    assert ads["mh7003"]["url"] == "https://myhome.ge/7003" and ads["mh7003"]["price_usd"] == 900
    assert mine["deals"][0]["price"] == 850 and mine["deals"][0]["agent"] == "Георгий"
    assert "client_phone" not in mine["deals"][0]
    assert mine["publications"] == []

    assert client.get(f"/api/properties/{pid}", headers=auth(levan)).status_code == 404  # another agent's card: closed (11-16)


def test_base_search_words_order_and_counts(db, client):
    from datetime import datetime, timezone
    zaza = make_user(db, "agent", "Zaza")
    nino = make_user(db, "operator", "Нино")
    t = lambda d: datetime(2026, 1, d, tzinfo=timezone.utc)
    a = Property(status="published", district="Vake", price=600, agent_id=zaza.id, published_at=t(1),
                 description="#Vake #2Bed for #Rent", address="5 Abashidze St")
    b = Property(status="rented", district="Saburtalo", price=600, agent_id=zaza.id, published_at=t(5),
                 description="#Saburtalo #1Bed", address="1 Kazbegi Ave")
    c = Property(status="archived", district="Vake", price=900, published_at=t(9), description="#Vake #2Bed")
    db.add_all([a, b, c])
    db.commit()
    ids = lambda q, **kw: [x["id"] for x in client.get("/api/properties", params={"base": 1, "status": "published,rented",
                                                                                 "q": q, **kw}, headers=auth(nino)).json()["items"]]
    assert ids("") == [b.id, a.id]                       # newest publication first; the archive is not the base
    assert ids("Vake 2Bed") == [a.id] and ids("#vake #2bed") == [a.id]
    assert ids("600 zaza") == [b.id, a.id] and ids("Saburtalo 600") == [b.id]
    assert ids("", limit=1, offset=1) == [a.id]
    counts = client.get("/api/properties/counts", headers=auth(nino)).json()
    assert counts == {"published": 1, "rented": 1, "archived": 1}


def test_published_photos_fit_telegram(tmp_path):
    """A 48 MP iPhone original (8064x6048, 11 MB) is refused by Telegram (PHOTO_INVALID_DIMENSIONS): the post gets a
    watermarked JPEG of at most 1920 px."""
    import importlib.util
    from PIL import Image
    from app.telegram import notify
    spec = importlib.util.spec_from_file_location("notify_real", notify.__file__)  # conftest stubs notify.*
    real = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(real)
    src = tmp_path / "big.jpg"
    Image.new("RGB", (8064, 6048), "white").save(src)
    with Image.open(real.watermarked(str(src), str(tmp_path))) as out:
        assert (out.format, out.size) == ("JPEG", (1920, 1440))


def test_previews_are_served_from_the_server_disk(db, client, tmp_path, monkeypatch):
    """S3 media: a preview is fetched from the bucket once, then served from MEDIA_DIR/cache with a long browser cache
    (no redirect to a fresh presigned link per card); a file without a preview still redirects to its original."""
    from app import storage
    calls = []

    class FakeS3:
        def get_object(self, Bucket, Key):
            calls.append(Key)
            if Key != "previews/legacy/a.jpg.webp":
                raise KeyError(Key)
            import io
            return {"Body": io.BytesIO(b"RIFFwebp")}

    monkeypatch.setattr(storage.env, "MEDIA_STORAGE", "s3")
    monkeypatch.setattr(storage.env, "MEDIA_DIR", str(tmp_path))
    monkeypatch.setattr(storage, "s3", lambda: FakeS3())
    monkeypatch.setattr(storage, "url", lambda key: f"https://bucket.example/{key}")
    h = auth(make_user(db, "operator", "Нино"))
    for _ in range(2):
        r = client.get("/api/media/legacy/a.jpg", params={"p": 1}, headers=h, follow_redirects=False)
        assert (r.status_code, r.content, r.headers["cache-control"]) == (200, b"RIFFwebp", "private, max-age=2592000, immutable")
    assert calls == ["previews/legacy/a.jpg.webp"]  # the second request came from the disk
    r = client.get("/api/media/legacy/b.heic", params={"p": 1}, headers=h, follow_redirects=False)
    assert (r.status_code, r.headers["location"]) == (307, "https://bucket.example/legacy/b.heic")
