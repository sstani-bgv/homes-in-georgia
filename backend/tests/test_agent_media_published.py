"""Irakli / David 12-03: the object's agent adds and deletes photo/video of a PUBLISHED object; another agent can't."""
import pytest

from app.services import properties
from app.services.errors import DomainError
from tests.conftest import make_user
from tests.test_david_feedback import _ready


def test_agent_media_on_published_own_object_only(db):
    ag, other = make_user(db, "agent"), make_user(db, "agent")
    p = _ready(db, ag, "pm1")
    p.status = "published"
    db.commit()
    m = properties.upload_media(db, p.id, [("v.mp4", b"video")], None, ag)
    assert m[0].kind == "video"
    properties.delete_media(db, p.id, m[0].id, ag)
    assert all(x.id != m[0].id for x in properties.media(db, p.id))
    with pytest.raises(DomainError):
        properties.upload_media(db, p.id, [("a.jpg", b"\xff\xd8jpeg")], None, other)
    with pytest.raises(DomainError):
        properties.delete_media(db, p.id, properties.media(db, p.id)[0].id, other)
    p.status = "review"  # moderation lock is unchanged
    db.commit()
    with pytest.raises(DomainError):
        properties.upload_media(db, p.id, [("a.jpg", b"\xff\xd8jpeg")], None, ag)
