"""Paid readings: one reservation, at most one provider call, one settlement."""

import asyncio
import time
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select

import gateway
from billing import account, paid_access, period, today_for
from models import Event, Item, Session, settings
from readings import finish
from rewards import reward

CENT = 10_000_000  # All accounting is in integer billionths of a dollar.
HOLD_SECONDS = 90


def caps():
    return {
        "day": settings.ai_day_cents * CENT,
        "month": settings.ai_month_cents * CENT,
        "total": settings.ai_total_cents * CENT,
    }


def utc_day():
    return datetime.now(timezone.utc).date().isoformat()


def meter(data, day):
    previous = data.get("date", "")
    return {
        **data,
        "date": day,
        "day": data.get("day", 0) if previous == day else 0,
        "month": data.get("month", 0) if previous[:7] == day[:7] else 0,
        "total": data.get("total", 0),
    }


def available(state):
    return (
        gateway.configured()
        and not state.get("paused")
        and state.get("retry_after", 0) <= time.time()
        and all(
            state[k] + gateway.price(settings.ai_model) <= cap
            for k, cap in caps().items()
        )
    )


async def report(db):
    row = await db.get(Item, "gpt_budget")
    state = meter(row.data, utc_day())
    return dict(
        model=settings.ai_model,
        configured=gateway.configured(),
        paused=bool(state.get("paused")),
        ready=available(state),
        budget={
            k: {"used": state[k] / 1e9, "limit": v / 1e9} for k, v in caps().items()
        },
        attempts=state.get("attempts", 0),
        completed=state.get("completed", 0),
        uncertain=state.get("uncertain", 0),
        input_tokens=state.get("input", 0),
        output_tokens=state.get("output", 0),
        last_error=state.get("last_error", ""),
    )


async def allowance(db, user, today):
    paid = user.plan == "UNLIMITED" and await paid_access(db, user)
    limit = (
        (await db.get(Item, "plans")).data[user.plan].get("gpt_limit", 0) if paid else 0
    )
    used = attempts = 0
    busy = False
    if limit:
        current = period(user, today)
        rows = await db.scalars(
            select(Event).where(
                Event.uid == user.id,
                Event.kind.in_(("gpt_use", "gpt_failed", "pending", "expired")),
                Event.data["fund"].as_string() == "gpt",
                (Event.data["period"].as_string() == current)
                | (Event.kind == "pending"),
            )
        )
        for event in rows:
            active = event.kind == "pending" and event.data["until"] > time.time()
            busy |= active
            if event.data["period"] == current:
                attempts += 1
                used += int(active or event.kind == "gpt_use")
    return dict(
        paid=paid,
        limit=limit,
        left=max(0, limit - used),
        busy=busy,
        blocked=attempts >= limit + 2 or attempts - used >= 3,
    )


async def ready(db):
    budget = await db.get(Item, "gpt_budget")
    return bool(budget and available(meter(budget.data, utc_day())))


async def free_available(db, user):
    if user.plan != "FREE":
        return False
    # A paid credit unlocks one extra answer even after the test period ends.
    credit = await db.scalar(
        select(Event.id)
        .filter_by(uid=user.id)
        .where(
            Event.kind == "payment_credit",
            Event.data["used"].as_boolean().is_(False),
        )
        .limit(1)
    )
    if credit:
        return True
    if not settings.free_unlimited_readings:
        return False
    return not await db.scalar(
        select(Event.id)
        .filter_by(uid=user.id)
        .where(
            Event.kind == "pending",
            Event.data["fund"].as_string() == "gpt",
            Event.data["until"].as_float() > time.time(),
        )
        .limit(1)
    )


async def status(db, user):
    return {
        **await allowance(db, user, today_for(user)),
        "ready": await ready(db),
    }


def medium_context(data):
    """Previous Medium answer, so a follow-up stays inside the same reading."""
    insights = data.get("insights") or []
    sections = (
        insights[-1].get("sections", []) if insights else data.get("summary") or []
    )
    return " · ".join(
        f"{s.get('title', '')}: {s.get('text', '')}" for s in sections
    )[:1200]


@dataclass(frozen=True)
class Ticket:
    uid: int
    hold_id: int
    content: bytes
    reading: dict
    followup: str


async def reserve(
    db,
    user,
    reading,
    consent,
    *,
    key=None,
    rid=None,
    mode="spread",
    followup="",
    free=False,
):
    """Caller holds the account row. The global lock is released before network I/O."""
    if not consent:
        raise HTTPException(422, "Подтвердите отправку вопроса Медиуму.")
    today = today_for(user)
    quota = await allowance(db, user, today)
    if free:
        original = await db.get(Event, rid) if rid else None
        if not (
            original is not None
            and original.kind == "reading"
            and original.uid == user.id
        ):
            raise HTTPException(403, "Расклад не найден.")
        answered = bool(
            original.data.get("summary") or original.data.get("insights")
        )
        allowed = (
            mode == "spread" and reading.get("spread") == "Три карты"
        ) or (mode == "clarify" and bool(followup) and answered)
        if not allowed:
            raise HTTPException(403, "Бесплатный ответ Медиуму недоступен.")
        if not await free_available(db, user):
            raise HTTPException(402, "Оплатите один ответ Медиума.")
    elif not quota["paid"]:
        raise HTTPException(
            403, "Для разговора с Медиумом нужна подтверждённая оплата Unlimited."
        )
    if quota["busy"]:
        raise HTTPException(409, "Медиум ещё готовит предыдущий ответ.")
    if not free and not quota["left"]:
        raise HTTPException(
            402,
            "Ответы Медиума на сегодня закончились. Обычные расклады доступны без ограничений.",
        )
    if quota["blocked"]:
        raise HTTPException(
            429,
            "Лимит попыток исчерпан. Помощь доступна в профиле в разделе «Поддержка».",
        )
    try:
        payload = {**reading, "facts": {}} if free else reading
        if mode == "clarify":
            payload = {**payload, "context": medium_context(reading)}
        content = gateway.prepare(
            {} if free else user.profile,
            payload,
            mode,
            followup,
        )
        if free:
            used = await db.scalar(
                select(Event.id)
                .filter_by(uid=user.id, kind="payment_credit")
                .where(Event.data["used"].as_boolean().is_(False))
                .limit(1)
            )
            if used:
                event = await db.get(Event, used)
                event.data = {**event.data, "used": True}
                await db.flush()
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    budget = await db.get(
        Item, "gpt_budget", with_for_update=True, populate_existing=True
    )
    day = utc_day()
    state = meter(budget.data, day) if budget else None
    if not state or not available(state):
        raise HTTPException(503, "Медиум временно недоступен. Запрос не списан.")
    reserve_cost = gateway.price(settings.ai_model)
    for k in caps():
        state[k] += reserve_cost
    state["attempts"] = state.get("attempts", 0) + 1
    state["uncertain"] = state.get("uncertain", 0) + 1
    budget.data = state
    hold = Event(
        uid=user.id,
        key=key,
        kind="pending",
        data=dict(
            fund="gpt",
            period="free:" + str(today) if free else period(user, today),
            plan=user.plan,
            mode=mode,
            rid=rid,
            model=settings.ai_model,
            date=day,
            cost=reserve_cost,
            until=time.time() + HOLD_SECONDS,
        ),
    )
    db.add(hold)
    await db.flush()
    return Ticket(user.id, hold.id, content, reading, followup)


def settle_cost(state, meta, response):
    # If the process dies, times out, or receives no usage, keep the entire
    # reservation in the operator's budget. Never debit the user for failure.
    if response.tokens:
        actual = gateway.price(meta["model"], *response.tokens)
        delta = actual - meta["cost"]
        state["total"] += delta
        if state["date"][:7] == meta["date"][:7]:
            state["month"] += delta
        if state["date"] == meta["date"]:
            state["day"] += delta
        if delta > 0:
            state.update(paused=True, last_error="reservation_exceeded")
        state["uncertain"] -= 1
        for field, value in zip(("input", "output"), response.tokens):
            state[field] = state.get(field, 0) + value
            meta[field] = value
        meta["cost"] = actual
    if response.error:
        meta["error"] = state["last_error"] = response.error
        state["failures"] = state.get("failures", 0) + 1
        if state["failures"] >= 3 or response.error in {
            "http_401",
            "http_403",
            "http_429",
        }:
            state["retry_after"] = time.time() + 120
    else:
        state["failures"] = 0
        state["completed"] = state.get("completed", 0) + 1


async def save_answer(db, user, hold, meta, ticket, answer):
    sections = [
        ("Суть", answer.insight),
        ("Как это связано", answer.why),
        ("Три шага" if meta["mode"] == "steps" else "Что попробовать", answer.action),
    ]
    if meta["mode"] == "spread" and meta["rid"] is None:
        result = dict(ticket.reading)
        finish(result, "ai", sections)
        hold.kind, hold.data = "reading", result
        db.add(Event(uid=user.id, kind="gpt_use", data=dict(meta, rid=hold.id)))
        return hold
    original = await db.get(Event, meta["rid"])
    extra = dict(
        mode=meta["mode"],
        followup=ticket.followup,
        sections=[dict(title=t, text=s) for t, s in sections],
    )
    if meta["mode"] == "spread":
        original.data = {
            **original.data,
            "summary": [dict(title=t, text=s) for t, s in sections],
        }
    else:
        original.data = {
            **original.data,
            "insights": [*original.data.get("insights", []), extra],
        }
    favorite = await db.scalar(
        select(Event).filter_by(uid=user.id, key=f"favorite:{original.id}")
    )
    if favorite:
        favorite.data = original.data
    hold.kind, hold.data = "gpt_use", meta
    return original


async def run(ticket):
    cancelled = False
    try:
        response = await asyncio.wait_for(gateway.interpret(ticket.content), 35)
    except (RuntimeError, TimeoutError, asyncio.CancelledError) as exc:
        cancelled = isinstance(exc, asyncio.CancelledError)
        response = gateway.Completion(error="interrupted")
    async with Session.begin() as db:
        user = await account(db, ticket.uid)
        hold = await db.get(Event, ticket.hold_id)
        if hold.kind != "pending" or hold.data["until"] <= time.time():
            raise HTTPException(409, "Время ожидания истекло. Запрос не списан.")
        meta = dict(hold.data)
        if response.answer and meta["mode"] == "spread" and meta["rid"] is None:
            # Referral rewards can lock a second account; do this before the meter.
            await reward(db, user, "activation")
        budget = await db.get(Item, "gpt_budget", with_for_update=True)
        state = meter(budget.data, utc_day())
        settle_cost(state, meta, response)
        budget.data = state
        if response.answer:
            return await save_answer(db, user, hold, meta, ticket, response.answer)
        hold.kind, hold.key, hold.data = "gpt_failed", None, meta
    if cancelled:
        raise asyncio.CancelledError
    raise HTTPException(
        503, "Медиум не завершил ответ. Запрос не списан. Попробуйте позже."
    )
