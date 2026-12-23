from sqlalchemy import select

from models import Event, User


async def reward(db, user, kind):
    if not (user.source or "").startswith("ref_"):
        return
    raw = user.source[4:]
    if not raw.isascii() or not raw.isdigit() or len(raw) > 18:
        return
    parent = int(raw)
    if parent == user.id:
        return
    key = f"ref:{kind}:{user.id}"
    if await db.scalar(select(Event).filter_by(key=key)):
        return
    friend = await db.get(User, parent, with_for_update=True)
    if not friend or friend.joined >= user.joined:
        return
    amount = 5 if kind == "payment" else 1
    friend.bonus += amount
    db.add(Event(uid=parent, key=key, kind="referral", data=dict(amount=amount)))
