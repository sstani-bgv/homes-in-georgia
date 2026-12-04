"""Pulls the video of an object's live channel post into its gallery (property_media + the storage), for published
objects with no video: `python scripts/backfill_channel_videos.py [--apply] [--limit N]`. Without --apply only lists
the objects. WRITES to the DB and the bucket with --apply: run it on the server (docker compose exec api) once the
operator decides. Posts a repost already deleted have nothing to pull; the userbot (USERBOT_URL) must be connected."""
import argparse

from sqlalchemy import exists, select

from app.db import SessionLocal
from app.models import Property, PropertyMedia
from app.services import properties

ap = argparse.ArgumentParser()
ap.add_argument("--apply", action="store_true")
ap.add_argument("--limit", type=int, default=50)
a = ap.parse_args()
with SessionLocal() as db:
    ids = db.scalars(select(Property.id).where(Property.status == "published", ~exists().where(
        PropertyMedia.property_id == Property.id, PropertyMedia.kind == "video")).order_by(Property.id).limit(a.limit)).all()
    got = 0
    for pid in ids:
        if a.apply:
            p = db.get(Property, pid)
            properties._pull_old_video(db, p)
            db.commit()
            got += bool(properties.media(db, pid) and any(m.kind == "video" for m in properties.media(db, pid)))
        print(pid)
    print(f"{len(ids)} objects without a video; {got} got one" if a.apply else f"{len(ids)} objects without a video (dry run)")
