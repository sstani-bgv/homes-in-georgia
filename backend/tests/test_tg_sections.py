"""David / Stanislav 11-23: posts go to the channel of their kind — flats / houses for rent → the agency channel, sale →
@sale_in_tbilisi, commercial → @homesingeorgia, cars (channel unknown yet) → the agency channel (Управление → Настройки
publish_chat_<kind>); the bot not admin there → the agency channel and a
warning on the object card. Telegram is mocked (tg.call)."""
from types import SimpleNamespace

import pytest

from app.models import Property
from app.services import properties
from app.telegram import client as tg
from app.telegram import notify, store

MAIN = "-1001832464267"
REAL_NOTIFY = dict(vars(notify))  # module import time: before the autouse `sent` fixture stubs notify.*


@pytest.fixture
def bot(monkeypatch):
    """tg.call: getChatMember answers `admins` (chat -> member) else refuses; every sent message recorded."""
    for k, v in REAL_NOTIFY.items():
        if callable(v) and not k.startswith("__"):
            monkeypatch.setattr(notify, k, v)
    monkeypatch.setenv("PUBLISH_CHAT_ID", MAIN)
    monkeypatch.setenv("BOT_TOKEN", "123:abc")
    monkeypatch.setattr(notify, "storage", SimpleNamespace(fetch=lambda key, tmp: None))
    st = SimpleNamespace(admins={}, sent=[], settings={})
    monkeypatch.setattr(store, "setting", lambda k: st.settings.get(k))

    def call(method, files=None, **p):
        if method == "getChatMember":
            assert p["user_id"] == "123"
            return st.admins.get(p["chat_id"])
        st.sent.append((method, p.get("chat_id")))
        return {"message_id": 5, "chat": {"id": -100, "username": str(p.get("chat_id")).lstrip("@")}}
    monkeypatch.setattr(tg, "call", call)
    monkeypatch.setattr(tg, "send", lambda chat, text, *a, **kw: call("sendMessage", chat_id=chat))
    return st


ADMIN = {"status": "administrator", "can_post_messages": True, "can_delete_messages": True}


def _post(kind):
    return SimpleNamespace(id=None, post_channel=kind, post_text="x", post_media_keys=[], owner_id=None)


def test_kinds_route_to_their_channels(bot):
    bot.admins["@homesingeorgia"] = bot.admins["@sale_in_tbilisi"] = ADMIN
    assert notify.publish_post(_post("rent"))[2:5] == (MAIN, [5], None)
    assert notify.publish_post(_post("cars"))[2:5] == (MAIN, [5], None)  # an empty setting: the agency channel
    for kind, chat in (("sale", "sale_in_tbilisi"), ("commercial", "homesingeorgia")):
        ref = notify.publish_post(_post(kind))
        assert ref[1] == f"https://t.me/{chat}/5" and ref[2] == f"@{chat}" and ref[4] is None
    bot.settings["publish_chat_sale"] = ""  # cleared by hand in Настройки: the agency channel, not the default
    assert notify.publish_post(_post("sale"))[2] == MAIN
    bot.settings["publish_chat_cars"] = "@cars_tbilisi"
    bot.admins["@cars_tbilisi"] = ADMIN
    assert notify.publish_post(_post("cars"))[2] == "@cars_tbilisi"


def test_bot_not_admin_falls_back_to_the_main_channel_with_a_warning(bot):
    ref = notify.publish_post(_post("sale"))  # getChatMember refused: «member list is inaccessible»
    assert ref[2] == MAIN and "@sale_in_tbilisi" in ref[4] and bot.sent == [("sendMessage", MAIN)]
    bot.admins["@sale_in_tbilisi"] = {"status": "administrator", "can_post_messages": True, "can_delete_messages": False}
    assert notify.publish_post(_post("sale"))[2] == MAIN  # no delete right: unpost could not take it down later


def test_channel_kind():
    p = lambda **f: Property(post_fields=f)  # noqa: E731
    assert properties.channel_kind(p()) == "rent"
    assert properties.channel_kind(p(deal="Rent", prop_type="House")) == "rent"
    assert properties.channel_kind(p(deal="Sale", prop_type="Apartment")) == "sale"
    assert properties.channel_kind(p(deal="Rent", prop_type="Commercial")) == "commercial"
    assert properties.channel_kind(p(prop_type="Warehouses")) == "commercial"


def test_publish_records_the_channel_and_the_warning(db, client, monkeypatch):
    from tests.test_publish_card import _submitted
    seen = []

    def publish_post(prop):
        seen.append(prop.post_channel)
        return 7, "https://t.me/rent_tbilisi_ge/7", MAIN, [7], "Бот не админ в @homesingeorgia"
    monkeypatch.setattr(notify, "publish_post", publish_post)
    _, nino, pid, _ = _submitted(db, client)
    p = db.get(Property, pid)
    p.post_fields = {**(p.post_fields or {}), "deal": "Sale"}
    db.commit()
    properties.publish(db, pid, nino)
    assert seen == ["sale"]
    pub = db.query(properties.PropertyPublication).filter_by(property_id=pid).one()
    assert pub.messages == {"chat": MAIN, "ids": [7], "warning": "Бот не админ в @homesingeorgia"}
    assert properties.card(db, db.get(Property, pid), nino)["publications"][0]["warning"] == "Бот не админ в @homesingeorgia"


# Irakli 11-23: «HIG Original Photos» — the photos without the watermark after a publication, once per photo set


def test_originals_post_photos_then_text_then_video(bot, monkeypatch, tmp_path):
    big, small = tmp_path / "big.mp4", tmp_path / "small.mp4"
    small.write_bytes(b"v")
    with open(big, "wb") as f:
        f.truncate(notify.BOT_UPLOAD_MAX + 1)
    rows = [{"kind": "photo", "path": f"k{n}"} for n in range(12)] + [{"kind": "video", "path": "small"}, {"kind": "video", "path": "big"}]
    monkeypatch.setattr(store, "q", lambda sql, args: rows)
    paths = {"small": str(small), "big": str(big)}
    monkeypatch.setattr(notify, "storage", SimpleNamespace(fetch=lambda key, tmp: paths.get(key, f"/tmp/{key}.jpg")))
    texts = []
    monkeypatch.setattr(tg, "send", lambda chat, text, *a, **kw: texts.append(text) or bot.sent.append(("sendMessage", chat)) or {"message_id": 1})
    from app.telegram import userbot
    via = []
    monkeypatch.setattr(userbot, "send_media", lambda chat, key, caption=None: via.append((chat, key)) or 77)
    assert notify.originals_post(5, "-4001", "🏠 x") == 14  # the big video: through the operator account (11-24)
    assert bot.sent == [("sendMediaGroup", "-4001"), ("sendMediaGroup", "-4001"), ("sendMessage", "-4001"), ("sendDocument", "-4001")]
    assert texts == ["🏠 x"] and via == [("-4001", "big")]
    monkeypatch.setattr(userbot, "send_media", lambda chat, key, caption=None: None)  # the account couldn't: a note
    texts.clear()
    assert notify.originals_post(5, "-4001", "🏠 x") == 13 and "больше 50 МБ" in texts[-1]


def test_originals_only_at_the_first_publication(db, client, monkeypatch):
    """Irakli 11-25: an updated post sent the originals again — they go once, when the object is first published."""
    from app import worker
    from app.models import PropertyMedia
    from app.services import settings
    from tests.test_publish_card import _submitted
    sent = []
    monkeypatch.setattr(notify, "publish_post", lambda prop: (7, "https://t.me/rent_tbilisi_ge/7", MAIN, [7]))
    monkeypatch.setattr(notify, "originals_post", lambda pid, chat, text: sent.append((pid, chat, text)) or 2)
    monkeypatch.setattr(notify, "post_html", REAL_NOTIFY["post_html"])
    settings.set(db, "originals_chat_id", "-4001")
    _, nino, pid, _ = _submitted(db, client)
    properties.publish(db, pid, nino)
    worker.tick()
    assert len(sent) == 1 and sent[0][1] == "-4001" and f"CRM #{pid}" in sent[0][2] and "t.me/rent_tbilisi_ge/7" in sent[0][2]
    assert sent[0][2].startswith(notify.post_html(properties.post_text(db, db.get(Property, pid)), pid)[:40])
    db.add(PropertyMedia(property_id=pid, kind="photo", path="new.jpg", position=99))
    db.commit()
    properties.publish(db, pid, nino)  # an update / repost, even with a new photo: nothing
    worker.tick()
    assert len(sent) == 1


def test_album_refused_falls_back_without_the_video(bot, monkeypatch, tmp_path):
    """2026-11-28 #15720: sendMediaGroup «Message was not sent» sank the publish (502). Now: the album without the video and
    right after it the text, NO lone video (12-04 #15923: it landed apart from the post), a warning; nothing goes: the text."""
    f = tmp_path / "f"
    f.write_bytes(b"x")
    monkeypatch.setattr(notify, "storage", SimpleNamespace(fetch=lambda key, tmp: str(f)))
    monkeypatch.setattr(notify, "_tg_video", lambda key, tmp, p=None: p)
    monkeypatch.setattr(notify, "_bot_media", lambda media, tmp: media)
    monkeypatch.setattr(notify, "_meta", lambda k, p: {})
    monkeypatch.setattr(notify, "post_chat", lambda kind: (MAIN, None))
    post = _post("sale")
    post.post_media_keys = [("photo", "a"), ("photo", "b"), ("video", "v")]
    base = tg.call
    refuse = {"sendMediaGroup": lambda p: any(i["type"] == "video" for i in p["media"])}

    def call(method, files=None, **p):
        if method in refuse and refuse[method](p):
            return None
        r = base(method, files, **p)
        return [r] if method == "sendMediaGroup" else r
    monkeypatch.setattr(tg, "call", call)
    ref = notify.publish_post(post)
    assert ref and [m for m, _ in bot.sent] == ["sendMediaGroup", "sendMessage"]
    assert "видео не вошло в пост" in ref[4] and "отдельным" not in ref[4]
    refuse["sendMediaGroup"] = lambda p: True
    bot.sent.clear()
    ref = notify.publish_post(post)
    assert ref and bot.sent == [("sendMessage", MAIN)] and "без медиа" in ref[4]


def test_refused_album_is_retried_once_with_the_video(bot, monkeypatch, tmp_path):
    f = tmp_path / "f"
    f.write_bytes(b"x")
    monkeypatch.setattr(notify, "storage", SimpleNamespace(fetch=lambda key, tmp: str(f)))
    monkeypatch.setattr(notify, "_tg_video", lambda key, tmp, p=None: p)
    monkeypatch.setattr(notify, "_bot_media", lambda media, tmp: media)
    monkeypatch.setattr(notify, "_meta", lambda k, p: {})
    monkeypatch.setattr(notify, "post_chat", lambda kind: (MAIN, None))
    post = _post("sale")
    post.post_media_keys = [("photo", "a"), ("photo", "b"), ("video", "v")]
    base, tries = tg.call, []

    def call(method, files=None, **p):
        if method == "sendMediaGroup":
            tries.append(len(p["media"]))
            return None if len(tries) == 1 else [{"message_id": 5}, {"message_id": 6}, {"message_id": 7}]
        return base(method, files, **p)
    monkeypatch.setattr(tg, "call", call)
    ref = notify.publish_post(post)
    assert tries == [3, 3] and ref and "видео не вошло" not in (ref[4] or "")  # the second try, with the video, went through


def test_album_that_landed_despite_the_error_is_not_posted_twice(bot, monkeypatch, tmp_path):
    """12-04 David: sendMediaGroup answered an error but the album was in the channel; the fallback made a second one.
    Now the channel is looked at first: the landed album's ids are taken, only the text follows."""
    from app.telegram import userbot
    f = tmp_path / "f"
    f.write_bytes(b"x")
    monkeypatch.setattr(notify, "storage", SimpleNamespace(fetch=lambda key, tmp: str(f)))
    monkeypatch.setattr(notify, "_tg_video", lambda key, tmp, p=None: p)
    monkeypatch.setattr(notify, "_bot_media", lambda media, tmp: media)
    monkeypatch.setattr(notify, "_meta", lambda k, p: {})
    monkeypatch.setattr(notify, "post_chat", lambda kind: (MAIN, None))
    monkeypatch.setattr(notify.time, "sleep", lambda s: None)
    looked = []
    monkeypatch.setattr(userbot, "recent_album", lambda chat, n, since: looked.append(n) or ([] if len(looked) == 1 else [41, 42, 43]))
    post = _post("sale")
    post.post_media_keys = [("photo", "a"), ("photo", "b"), ("video", "v")]
    base, albums = tg.call, []

    def call(method, files=None, **p):
        if method == "sendMediaGroup":
            albums.append(len(p["media"]))
            return None  # «error», yet the album is there
        return base(method, files, **p)
    monkeypatch.setattr(tg, "call", call)
    ref = notify.publish_post(post)
    assert albums == [3] and looked == [3, 3] and ref and {41, 42, 43} <= set(ref[3])  # one album call, its ids kept
    assert "видео не вошло" not in (ref[4] or "")


def test_post_is_an_album_then_a_text_message_with_buttons(bot, monkeypatch, tmp_path):
    """Irakli / David 12-03: Telegram's search and feed index a message's text, not an album's caption: the photos go as
    a caption-less album, the post's text + the inline buttons as its own message (the post's id), all ids kept for
    delete / edit; a refused text takes the bare album away again."""
    f = tmp_path / "f"
    f.write_bytes(b"x")
    monkeypatch.setattr(notify, "storage", SimpleNamespace(fetch=lambda key, tmp: str(f)))
    monkeypatch.setattr(notify, "_bot_media", lambda media, tmp: media)
    monkeypatch.setattr(notify, "_meta", lambda k, p: {})
    monkeypatch.setattr(notify, "post_chat", lambda kind: (MAIN, None))
    calls, ids = [], iter(range(10, 30))

    def call(method, files=None, **p):
        calls.append((method, p))
        if method == "sendMessage" and refuse_text:
            return None
        n = next(ids)
        return [{"message_id": n}, {"message_id": n + 100}] if method == "sendMediaGroup" else {"message_id": n, "chat": {"id": -100}}
    monkeypatch.setattr(tg, "call", call)
    monkeypatch.setattr(tg, "send", lambda chat, text, keyboard=None, **kw: call("sendMessage", chat_id=chat, text=text, reply_markup=keyboard))
    kb = {"inline_keyboard": [[{"text": "📍 On the map", "url": "https://x/map"}], [{"text": "💬 Contact", "url": "https://t.me/b"}]]}
    post = _post("rent")
    post.post_media_keys, post.post_text, post.post_keyboard = [("photo", "a"), ("photo", "b")], "#Rent #Vake $500", kb
    refuse_text = False
    ref = notify.publish_post(post)
    assert [m for m, _ in calls] == ["sendMediaGroup", "sendMessage"]
    assert not any("caption" in i for i in calls[0][1]["media"])  # the album has no caption
    assert "#Rent" in calls[1][1]["text"] and calls[1][1]["reply_markup"] == kb
    assert ref[0] == 11 and ref[3] == [10, 110, 11]  # the post's id is the text message; the album's ids are kept
    calls.clear()
    refuse_text = True
    assert notify.publish_post(post) is None
    assert calls[-1][0] == "deleteMessages" and calls[-1][1]["message_ids"] == [12, 112]


def test_uploads_get_a_long_read_timeout_plain_calls_keep_the_short_one(monkeypatch, tmp_path):
    """2026-12-04: a 36 MB video upload hit the 30 s ReadTimeout (video missing from the post, message id lost)."""
    seen = []

    class Resp:
        status_code = 200
        def json(self):
            return {"ok": True, "result": {"message_id": 1}}

    class Http:
        def post(self, url, data=None, files=None, **kw):
            seen.append(kw.get("timeout"))
            return Resp()
    monkeypatch.setattr(tg, "_client", lambda: Http())
    monkeypatch.setattr(tg, "base", lambda: "http://x/bot1")
    f = tmp_path / "v.mp4"
    f.write_bytes(b"x")
    tg._call("sendVideo", {"video": str(f)}, chat_id=1)
    tg._call("sendMessage", chat_id=1, text="hi")
    assert seen[0].read >= 180 and seen[1] is None
