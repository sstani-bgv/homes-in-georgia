"""Public API for the site hge.ge (no login; same origin behind Caddy). Logic: services/site_feed.py."""
import mimetypes
import json
import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import storage
from app.config import settings as env
from app.db import get_db
from app.models import Property, PropertyMedia
from app.services import site_analytics, site_feed
from app.services.errors import DomainError

public = APIRouter(prefix="/public/site", tags=["site"])
CACHE = {"Cache-Control": "public, max-age=60"}
PHOTO_CACHE = {"Cache-Control": "public, max-age=86400"}


def _file(key: str, preview: bool = False):
    """The stored file: s3 -> preview from the local cache or a redirect; local -> the file (preview made on demand)."""
    if storage.is_s3():
        if preview and (f := storage.cached(storage.preview_key(key))):
            return FileResponse(f, media_type="image/webp", headers=PHOTO_CACHE)
        return RedirectResponse(storage.url(key), status_code=307, headers=PHOTO_CACHE)
    f = storage.local_path(key)
    if not f.is_file():
        raise DomainError("not_found", "file missing")
    f = (storage.local_preview(f, key) if preview else None) or f
    return FileResponse(f, media_type=mimetypes.guess_type(f.name)[0] or "image/jpeg", headers=PHOTO_CACHE)


def _marked(key: str, preview: bool):
    """Our own uploads (uploaded_by set) are stored without the agency watermark (the originals chat / zip need them
    clean); the site shows them watermarked, like the old stand's photos (Irakli 12-03: none on new publications).
    A derivative made on first view, cached under MEDIA_DIR/cache/wm (gone with the cache -> made again)."""
    base = Path(env.MEDIA_DIR) / "cache" / "wm" / key
    dest = base.with_name(base.name + (".p.webp" if preview else ".jpg"))
    if dest.is_file():
        return FileResponse(dest, media_type=mimetypes.guess_type(dest.name)[0], headers=PHOTO_CACHE)
    from app.telegram.notify import watermarked
    with tempfile.TemporaryDirectory() as tmp:
        if not (src := storage.fetch(key, tmp)):
            raise DomainError("not_found", "file missing")
        out = watermarked(src, tmp)
        data = Path(out).read_bytes() if out != src else None
    if data is None:  # Pillow could not read it: the plain file, nothing cached
        return _file(key, preview)
    if preview and (pv := storage.make_preview(data)):
        data = pv
    else:  # no preview made: the watermarked JPEG itself
        dest = base.with_name(base.name + ".jpg")
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(f"{dest.name}.{os.getpid()}.tmp")
    part.write_bytes(data)
    os.replace(part, dest)  # atomic: two first views never serve half a file
    return FileResponse(dest, media_type=mimetypes.guess_type(dest.name)[0], headers=PHOTO_CACHE)


@public.get("/listings")
def listings(response: Response, db: Session = Depends(get_db, scope="function")):
    response.headers.update(CACHE)
    return site_feed.cached_feed(db)


@public.get("/listings/{ident}")
def listing(ident: str, response: Response, db: Session = Depends(get_db, scope="function")):
    if (d := site_feed.detail(db, ident)) is None:
        raise DomainError("not_found", "listing not found")
    response.headers.update(CACHE)
    return d


@public.get("/photos/{ident}/{n}")
def photo(ident: str, n: int, preview: bool = Query(False, alias="p"), db: Session = Depends(get_db, scope="function")):
    o = site_feed.find(db, ident)
    keys = site_feed.keys(db, o) if o else []
    if not 0 <= n < len(keys):
        raise DomainError("not_found", "photo not found")
    if isinstance(o, Property) and db.scalar(select(PropertyMedia.uploaded_by).where(
            PropertyMedia.property_id == o.id, PropertyMedia.path == keys[n]).limit(1)) is not None:
        return _marked(keys[n], preview)
    return _file(keys[n], preview)


@public.get("/video/{ident}")
def video(ident: str, db: Session = Depends(get_db, scope="function")):
    o = site_feed.find(db, ident)
    if not o or not (key := site_feed.video_key(db, o)):
        raise DomainError("not_found", "video not found")
    return _file(key)


@public.post("/events")
async def events(request: Request, db: Session = Depends(get_db, scope="function")):
    """The site's anonymous visitor counter (web/src/lib/analytics.ts; text/plain or sendBeacon, so no preflight)."""
    body = await request.body()
    try:
        data = json.loads(body[:65536]) if len(body) <= 65536 else {}
    except ValueError:
        data = {}
    return {"ok": True, "n": site_analytics.record(db, data.get("events") if isinstance(data, dict) else None)}
