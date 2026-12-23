"""Account, Stars receipt and quota periods shared by Telegram and the API."""

import time
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from catalog import PLAN_DAYS
from models import Event, Item, User, insert, settings


async def account(db, uid):
    await db.execute(insert(User).values(id=uid).on_conflict_do_nothing())
    u = await db.get(User, uid, with_for_update=True)
    normalize_plan(u)
    return u


def normalize_plan(u):
    if u.expires:
        if not u.expires.tzinfo:
            u.expires = u.expires.replace(tzinfo=UTC)
        if u.expires <= datetime.now(UTC):
            u.plan, u.expires = "FREE", None


def prices(plans):
    # An operator may reprice an enabled product, never enable sales from the UI.
    return {
        plan: plans[plan].get("stars", value)
        for plan, value in settings.stars.items()
        if plan in PLAN_DAYS and plan in plans
    }


async def disputed_refund(db, uid):
    return bool(
        await db.scalar(
            select(Event.id).filter_by(uid=uid, kind="refund_review").limit(1)
        )
    )


async def offers(db, user, plans, ready):
    """One set of purchasable terms for the store, bot, invoice and checkout."""
    costs = prices(plans)
    if not costs or await disputed_refund(db, user.id):
        return {}
    result = {}
    for code, stars in costs.items():
        limits = plans[code]
        gpt_limit = limits["gpt_limit"] if ready and code == "UNLIMITED" else 0
        if not (gpt_limit if code == "UNLIMITED" else limits["limit"]):
            continue
        result[code] = {
            "current_plan": user.plan,
            "stars": stars,
            "limit": limits["limit"],
            "gpt_limit": gpt_limit,
        }
    return result


def today_for(user):
    return datetime.now(ZoneInfo(user.profile.get("zone", "UTC"))).date()


def period(user, today):
    # Midnight must not create a second allowance during one 24-hour pass.
    if user.plan == "DAY":
        return "day:" + (user.expires.isoformat() if user.expires else "demo")
    return today.strftime("%Y-%m" if user.plan == "FREE" else "%Y-%m-%d")


def unlimited_readings(plan):
    # Only the local quota changes. Never use this to grant paid features.
    return plan == "UNLIMITED" or (plan == "FREE" and settings.free_unlimited_readings)


async def balances(db, u, today):
    if unlimited_readings(u.plan):
        return {"plan": 0, "bonus": u.bonus, "purchased": u.purchased}
    if u.plan == "DAY":
        # Honour the local allowance of a previously purchased day pass.
        cap = 1
    else:
        cap = (await db.get(Item, "plans")).data[u.plan]["limit"]
    spent = await db.scalar(
        select(func.count())
        .select_from(Event)
        .filter_by(uid=u.id, kind="debit")
        .where(
            Event.data["period"].as_string() == period(u, today),
            Event.data["fund"].as_string() == "plan",
        )
    )
    holds = await db.scalars(select(Event).filter_by(uid=u.id, kind="pending"))
    funds = {"plan": cap - spent, "bonus": u.bonus, "purchased": u.purchased}
    for hold in holds:
        if hold.data["until"] <= time.time():
            continue
        fund = hold.data["fund"]
        if fund in funds and (
            fund != "plan" or hold.data["period"] == period(u, today)
        ):
            funds[fund] -= 1
    return {k: max(0, v) for k, v in funds.items()}


async def paid_access(db, user):
    """A plan label, balance, invoice or pre-checkout alone is not a purchase."""
    if (
        user.plan not in PLAN_DAYS
        or not user.expires
        or user.expires <= datetime.now(UTC)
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
    if payload == f"{user.id}:{user.plan}:{amount}" and user.plan in (
        "BASIC",
        "PREMIUM",
        "VIP",
    ):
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
