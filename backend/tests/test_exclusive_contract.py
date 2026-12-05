"""Exclusive object: «Отправить оператору» needs the owner's signed contract PDF; the PDF never goes into the post."""
import json

import pytest

from app.services import properties
from app.services.errors import DomainError
from tests.conftest import make_user
from tests.test_david_feedback import _code, _ready

PDF = b"%PDF-1.4 signed"
JPG = b"\xff\xd8\xff\xe0passport"


def test_exclusive_submit_needs_contract_pdf(db):
    ag = make_user(db, "agent")
    plain = _ready(db, ag, "ss1", address="Пекини 1")
    assert _code(db, plain.id, ag)[0] == "ok"  # not exclusive: unaffected

    p = _ready(db, ag, "ss2", address="Пекини 2")
    p.is_exclusive = True
    db.commit()
    assert "эксклюзивный договор (PDF)" in properties.out(db, p, ag, full=True)["missing"]
    assert _code(db, p.id, ag)[0] == "no_exclusive_contract"

    with pytest.raises(DomainError) as e:
        properties.upload_contract(db, p.id, "c.pdf", b"junk", ag)
    assert e.value.code == "bad_file"
    db.rollback()
    scan = properties.upload_contract(db, p.id, "scan.jpg", JPG, ag)  # David 12-04: a photo of the paper contract counts
    assert scan.path.endswith(".jpg") and properties.contract(db, p.id).id == scan.id
    properties.upload_contract(db, p.id, "old.pdf", PDF, ag)
    c = properties.upload_contract(db, p.id, "c.pdf", PDF, ag)  # replaces the first one

    d = properties.out(db, p, ag, full=True)
    assert d["exclusive_contract"]["id"] == c.id and "эксклюзивный договор (PDF)" not in d["missing"]
    # the PDF is not a post file: not in the card's media, the album, nor pickable for publishing
    assert [m["kind"] for m in d["media"]] == ["photo"]
    assert c.id not in {m.id for m in properties.media(db, p.id)}
    assert _code(db, p.id, ag)[0] == "ok"  # David 12-04: the passport / extract never block sending
    assert len(d["missing_owner_docs"]) == 2 and not set(d["missing_owner_docs"]) & set(d["missing"])
    properties.upload_owner_doc(db, p.id, "owner_id_doc", "id.jpg", JPG, ag)
    properties.upload_owner_doc(db, p.id, "registry_extract", "ex.pdf", PDF, ag)
    assert properties.out(db, p, ag, full=True)["missing_owner_docs"] == []

    op = make_user(db, "operator")
    p.is_exclusive = False  # skip the «exclusive still on ss» publish block (this test listing is an ss ad)
    db.commit()
    with pytest.raises(DomainError) as e:
        properties.publish(db, p.id, op, media_ids=[c.id])
    assert e.value.code == "not_found"


def test_contract_only_upload_does_not_count_as_media(db):
    ag = make_user(db, "agent")
    p = _ready(db, ag, "ss3")
    p.is_exclusive = True
    for m in properties.media(db, p.id):
        properties.delete_media(db, p.id, m.id, ag)
    properties.upload_contract(db, p.id, "c.pdf", PDF, ag)
    assert _code(db, p.id, ag)[0] == "no_media"


def test_owner_signs_by_public_link(db, client):
    ag = make_user(db, "agent")
    p = _ready(db, ag, "ss4", address="Пекини 4")
    p.is_exclusive = True
    db.commit()
    token = properties.out(db, p, ag, full=True)["exclusive_sign_token"]
    assert client.get("/api/public/exclusive/garbage").status_code == 404

    v = client.get(f"/api/public/exclusive/{token}").json()  # no login: the token is the access
    assert (v["address"], v["owner_name"], v["signed_at"]) == ("Пекини 4", "Гиорги", None)
    form = {"full_name": "Гиорги Беридзе", "personal_id": "01001012345", "phone": "+995 555 12 34 56", "consent": "true"}
    docs = {"id_doc": ("passport.jpg", JPG), "extract": ("amonatseri.pdf", PDF)}
    r = client.post(f"/api/public/exclusive/{token}", data={**form, "consent": "false"}, files={"file": ("c.pdf", PDF), **docs})
    assert r.json()["code"] == "consent_required" and properties.contract(db, p.id) is None
    r = client.post(f"/api/public/exclusive/{token}", data=form, files={"file": ("c.pdf", PDF), "extract": docs["extract"]})
    assert r.json()["code"] == "missing_fields" and properties.contract(db, p.id) is None  # no passport
    r = client.post(f"/api/public/exclusive/{token}", data=form,
                    files={"file": ("c.pdf", PDF), "id_doc": ("passport.exe", b"MZ"), "extract": docs["extract"]})
    assert r.json()["code"] == "bad_file" and properties.contract(db, p.id) is None
    app = {"app_id": "35575905", "reg_number": "882026909236", "date": "2026-10-07T11:34:56+00:00", "type": "ამონაწერი", "x": 1}
    r = client.post(f"/api/public/exclusive/{token}", data={**form, "registry_app": json.dumps(app)},
                    files={"file": ("c.pdf", PDF), **docs})
    assert r.status_code == 200 and r.json()["signed_at"]
    db.expire_all()
    assert properties.contract(db, p.id) and _code(db, p.id, ag)[0] == "ok"
    from app.models import Event
    ev = db.query(Event).filter_by(entity_id=str(p.id), action="exclusive_contract_signed").one()
    assert ev.data["personal_id"] == "01001012345" and len(ev.data["pdf_sha256"]) == 64
    assert ev.data["registry_app"]["reg_number"] == "882026909236" and "x" not in ev.data["registry_app"]
    d = properties.out(db, p, ag, full=True)
    assert d["registry_app"]["url"].endswith("#/view/35575905")
    r = client.post(f"/api/public/exclusive/{token}", data=form, files={"file": ("c.pdf", PDF), **docs})
    assert r.json()["code"] == "already_signed"

    p.is_exclusive = False  # no longer exclusive: the link stops working
    db.commit()
    assert client.get(f"/api/public/exclusive/{token}").status_code == 404


def test_owner_docs_are_private(db, client):
    """The passport / extract: private storage, not post media, only staff and the object's agent see them."""
    from tests.conftest import auth
    ag, other, op = make_user(db, "agent"), make_user(db, "agent"), make_user(db, "operator")
    p = _ready(db, ag, "ss5", address="Пекини 5")
    p.is_exclusive = True
    db.commit()
    with pytest.raises(DomainError) as e:
        properties.upload_owner_doc(db, p.id, "owner_id_doc", "id.pdf", JPG, ag)  # a JPEG named .pdf
    assert e.value.code == "bad_file"
    db.rollback()
    m = properties.upload_owner_doc(db, p.id, "owner_id_doc", "id.jpg", JPG, ag)
    assert m.path.startswith("private/") and m.id not in {x.id for x in properties.media(db, p.id)}
    d = properties.out(db, p, ag, full=True)
    assert d["owner_docs"]["owner_id_doc"]["id"] == m.id and d["missing_owner_docs"] == ["выписка из Публичного реестра (PDF)"]
    assert all(x["kind"] in ("photo", "video") for x in d["media"])
    assert properties.out(db, p, other, full=True)["owner_docs"] == {}
    assert properties.out(db, p, other)["media_count"] == len(properties.media(db, p.id))  # the passport isn't counted

    url = f"/api/media/{m.path}"
    assert client.get(url, headers=auth(other)).status_code == 404
    assert client.get(url, headers=auth(ag)).content == JPG
    assert client.get(url, headers=auth(op)).status_code == 200
    assert client.get(url).status_code == 401
    r = client.post(f"/api/properties/{p.id}/owner-docs/nonsense", files={"file": ("a.pdf", PDF)}, headers=auth(ag))
    assert r.status_code == 404


def test_registry_lookup_is_scoped_to_a_signing_link(db, client, monkeypatch):
    """GET /public/exclusive/<token>/registry: NAPR's application list, only for a live link, validated, cached."""
    import httpx
    from app.services import registry
    calls = []

    class R:
        def raise_for_status(self): pass
        def json(self): return {"page": 1, "lastpage": 1, "total": 1, "applist": [
            {"appID": "35575905", "regNumber": "882026909236", "statusId": "10", "status": "done", "appRegDate": "1791386696",
             "webTransact": "ამონაწერი", "address": "Tbilisi", "applicants": ["X"]}]}

    monkeypatch.setattr(httpx, "post", lambda url, json, **kw: calls.append(json) or R())
    registry._cache.clear()
    ag = make_user(db, "agent")
    p = _ready(db, ag, "ss6", address="Пекини 6")
    p.is_exclusive = True
    db.commit()
    token = properties.sign_token(p.id)
    assert client.get("/api/public/exclusive/garbage/registry?personal_id=01001012345").status_code == 404
    assert client.get(f"/api/public/exclusive/{token}/registry?personal_id=123").json()["code"] == "bad_personal_id"
    r = client.get(f"/api/public/exclusive/{token}/registry?personal_id=01001012345").json()
    assert r["items"][0]["reg_number"] == "882026909236" and r["items"][0]["done"] and r["items"][0]["date"].startswith("2026-10-07")
    assert r["items"][0]["url"].endswith("#/view/35575905")
    assert calls[0]["person"] == "01001012345" and calls[0]["cadcode"] == ""
    client.get(f"/api/public/exclusive/{token}/registry?personal_id=01001012345")
    assert len(calls) == 1  # cached
    # the contract generator (CRM login): the same search by the owner's personal ID
    from tests.conftest import auth
    assert client.get("/api/registry/applications?personal_id=01001012345").status_code == 401
    assert client.get("/api/registry/applications?personal_id=01001012345", headers=auth(ag)).json()["total"] == 1


def _pdf(text: str) -> bytes:
    """A minimal one-page PDF with an ASCII text line (stands in for a NAPR extract)."""
    stream = f"BT /F1 12 Tf 40 700 Td ({text}) Tj ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % x for x in offs)
    return out + b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objs) + 1, xref)


def test_cadastral_code_from_the_extract(db, client):
    """The owner doesn't type the code: it's read from his extract (the flat's longer code beats the plot's)."""
    from app.services import registry
    pdf = _pdf("Plot 01.10.13.015.029 , date 07.10.2026 , flat 01.10.13.015.029.01.123 area 72.5")
    assert registry.extract_code(pdf) == "01.10.13.015.029.01.123"
    assert registry.extract_code(_pdf("no code here 12.5")) is None and registry.extract_code(b"%PDF-broken") is None

    ag = make_user(db, "agent")
    p = _ready(db, ag, "ss7", address="Пекини 7")
    p.is_exclusive, p.cadastral_code = True, None
    db.commit()
    token = properties.sign_token(p.id)
    assert client.post(f"/api/public/exclusive/{token}/extract-code", files={"file": ("e.pdf", pdf)}).json()["cadastral_code"] == \
        "01.10.13.015.029.01.123"
    form = {"full_name": "Гиорги Беридзе", "personal_id": "01001012345", "phone": "+995 555 12 34 56", "consent": "true"}
    r = client.post(f"/api/public/exclusive/{token}", data=form,
                    files={"file": ("c.pdf", PDF), "id_doc": ("id.jpg", JPG), "extract": ("e.pdf", pdf)})
    assert r.status_code == 200
    db.expire_all()
    assert p.cadastral_code == "01.10.13.015.029.01.123"  # the empty card took it


def test_sign_page_draft(db, client, monkeypatch):
    """Stanislav 11-16: the owner's link keeps everything as a draft — typed fields, the extract (by its link, as in the
    contract wizard) and the passport; reopening continues it, signing needs no re-upload and clears it."""
    from app.services import registry
    ag = make_user(db, "agent")
    p = _ready(db, ag, "ss8", address="Пекини 8")
    p.is_exclusive, p.cadastral_code = True, None
    db.commit()
    token = properties.sign_token(p.id)
    base = f"/api/public/exclusive/{token}"
    assert client.get(base).json()["draft"] == {}

    r = client.put(f"{base}/draft", json={"full_name": " Гиорги ", "personal_id": "01001012345", "lang": "ru", "junk": "x",
                                          "registry_app": {"app_id": "77", "reg_number": "N1"}})
    assert r.status_code == 200 and r.json()["full_name"] == "Гиорги" and "junk" not in r.json()
    pdf = _pdf("flat 01.10.13.015.029.01.124 area 50")
    monkeypatch.setattr(registry, "download_extract", lambda url: pdf)
    r = client.post(f"{base}/extract-from-url", json={"url": "https://bs.napr.gov.ge/GetBlob?pid=1"})
    assert r.status_code == 200 and r.json()["cadastral_code"] == "01.10.13.015.029.01.124"
    assert client.post(f"{base}/id-doc", files={"file": ("id.jpg", JPG)}).json()["id_doc_name"] == "id.jpg"
    assert client.post(f"{base}/id-doc", files={"file": ("id.txt", b"x")}).status_code >= 400

    d = client.get(base).json()["draft"]  # reopened: everything is back, storage keys are not shown
    assert d["full_name"] == "Гиорги" and d["cadastral_code"] == "01.10.13.015.029.01.124" and d["extract_name"] == "extract.pdf"
    assert d["extract_url"].startswith("https://bs.napr") and d["registry_app"]["app_id"] == "77"
    assert not any(k.endswith("_file") for k in d)

    form = {"full_name": "Гиорги", "personal_id": "01001012345", "phone": "+995 555 12 34 57", "consent": "true",
            "cadastral_code": d["cadastral_code"]}
    assert client.post(base, data=form, files={"file": ("c.pdf", PDF)}).status_code == 200  # the files come from the draft
    db.expire_all()
    out = properties.out(db, p, ag, full=True)
    assert out["owner_docs"]["owner_id_doc"] and out["owner_docs"]["registry_extract"] and p.sign_draft == {}
    assert properties.registry_app(db, p.id)["app_id"] == "77"
    assert client.get(base).json()["draft"] is None
    assert client.put(f"{base}/draft", json={"full_name": "x"}).status_code >= 400


def test_require_status_message_is_russian():
    from types import SimpleNamespace
    from app.services import properties as P
    with pytest.raises(DomainError) as e:
        P._require_status(SimpleNamespace(status="review"), "media_uploaded")
    assert e.value.code == "bad_status" and e.value.message == "Объект уже на модерации"
    with pytest.raises(DomainError) as e:
        P._require_status(SimpleNamespace(status="published"), "media_uploaded")
    assert "опубликован" in e.value.message and "expected" not in e.value.message
