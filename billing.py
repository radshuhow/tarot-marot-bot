"""Account, Stars receipt and quota periods shared by Telegram and the API."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select

from catalog import PLAN_DAYS
from models import Event, User, insert


async def account(db, uid):
    await db.execute(insert(User).values(id=uid).on_conflict_do_nothing())
    u = await db.get(User, uid, with_for_update=True)
    if u.expires:
        if not u.expires.tzinfo:
            u.expires = u.expires.replace(tzinfo=timezone.utc)
        if u.expires <= datetime.now(timezone.utc):
            u.plan, u.expires = "FREE", None
    return u


def today_for(user):
    return datetime.now(ZoneInfo(user.profile.get("zone", "UTC"))).date()


def period(user, today):
    # Midnight must not create a second allowance during one 24-hour pass.
    if user.plan == "DAY":
        return "day:" + (user.expires.isoformat() if user.expires else "demo")
    return today.strftime("%Y-%m" if user.plan == "FREE" else "%Y-%m-%d")


async def paid_access(db, user):
    """A plan label, balance, invoice or pre-checkout alone is not a purchase."""
    if (
        user.plan not in PLAN_DAYS
        or not user.expires
        or user.expires <= datetime.now(timezone.utc)
    ):
        return False
    receipt = await db.scalar(
        select(Event)
        .filter_by(uid=user.id, kind="payment")
        .where(
            Event.data["plan"].as_string() == user.plan,
            Event.data["expires"].as_string() == user.expires.isoformat(),
        )
        .order_by(Event.id.desc())
        .limit(1)
    )
    if (
        not receipt
        or not (receipt.key or "").startswith("stars:")
        or not receipt.key[6:]
    ):
        return False
    data = receipt.data
    amount = data.get("stars")
    if type(amount) is not int or amount <= 0 or data.get("currency", "XTR") != "XTR":
        return False
    # Unresolved out-of-order refunds can invalidate an entire renewal chain.
    if await db.scalar(
        select(Event.id)
        .where(
            Event.uid == user.id,
            (Event.key == "refund:" + receipt.key) | (Event.kind == "refund_review"),
        )
        .limit(1)
    ):
        return False
    payload = data.get("invoice")
    if payload == f"{user.id}:{user.plan}:{amount}" and user.plan != "DAY":
        return True  # A settled legacy Stars payment, not a new invoice.
    if not payload:
        return False
    invoice = await db.scalar(
        select(Event).filter_by(uid=user.id, kind="invoice", key=payload)
    )
    return bool(
        invoice
        and invoice.data.get("checkout")
        and invoice.data.get("charged") == receipt.key
        and invoice.data.get("plan") == user.plan
        and invoice.data.get("stars") == amount
    )
