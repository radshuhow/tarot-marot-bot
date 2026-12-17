from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from models import Event, settings


async def enqueue(db, user, status, identifier):
    if not settings.keitaro_url or not user.source:
        return
    touch = await db.scalar(select(Event).filter_by(key="track:" + user.source))
    if touch:
        await db.execute(
            insert(Event)
            .values(
                uid=user.id,
                key="send:" + identifier,
                kind="postback",
                data=dict(subid=touch.data["subid"], status=status, tid=identifier),
            )
            .on_conflict_do_nothing()
        )
