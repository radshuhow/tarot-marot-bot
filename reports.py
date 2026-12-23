"""Read-only operational reports. Money is integer XTR; provider estimates are USD."""

import csv
import difflib
import io
import time
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from fastapi import HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import Date, and_, case, cast, distinct, func, or_, select
from sqlalchemy.orm import aliased

from catalog import PLAN_DAYS, catalog
from models import Event, User, local
from personal import LANGUAGES

PLANS = ("FREE", *PLAN_DAYS, "DAY")  # include historical day-pass receipts
REVIEWS = ("payment_review", "refund_review")
UNRESOLVED = and_(
    Event.kind.in_(REVIEWS),
    func.coalesce(Event.data["state"].as_string(), "open") != "closed",
)
FAILED_INVOICE = and_(
    Event.kind == "invoice",
    Event.data["charged"].as_string().is_(None),
    Event.data["failure"].as_string().is_not(None),
)
ACTIVITY = ("reading", "gpt_use")
FINANCIAL = ("payment", "refund", *REVIEWS)
PAGE_SIZE = 20
STARS = Event.data["stars"].as_integer()
XTR = and_(func.coalesce(Event.data["currency"].as_string(), "XTR") == "XTR", STARS > 0)
PAID = and_(Event.kind == "payment", XTR)
REFUND = and_(Event.kind == "refund", XTR)
ACTIVE = Event.kind.in_(ACTIVITY)


def utc(value):
    if value is None:
        return None
    return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


def midnight(day):
    return datetime.combine(day, datetime.min.time(), tzinfo=UTC)


def sql_day(column):
    if local:
        return func.date(column)
    return cast(func.timezone("UTC", column), Date)


def current_plan(now):
    return case(
        (
            and_(
                User.plan.in_(PLAN_DAYS),
                or_(User.expires.is_(None), User.expires > now),
            ),
            User.plan,
        ),
        else_="FREE",
    )


def validate_dates(start, end):
    if start and end and start > end:
        raise HTTPException(422, "Начало периода должно быть не позже конца.")
    if any(d and not 1900 <= d.year < 9999 for d in (start, end)):
        raise HTTPException(422, "Проверьте даты периода.")


def total_if(condition, amount=1):
    return func.coalesce(func.sum(case((condition, amount), else_=0)), 0)


def active_filters(start, end):
    return and_(Event.created >= start, Event.created < end)


async def retention(db, start, end, today):
    # Only include cohorts whose entire Nth UTC day has already finished.
    days = (1, 3, 7, 14, 30)
    joined = and_(User.joined >= start, User.joined < end)
    age = (
        func.julianday(sql_day(Event.created)) - func.julianday(sql_day(User.joined))
        if local
        else sql_day(Event.created) - sql_day(User.joined)
    )
    eligible = [User.joined < today - timedelta(days=n) for n in days]
    sizes = (
        await db.execute(
            select(*(total_if(condition) for condition in eligible)).where(joined)
        )
    ).one()
    counts = (
        await db.execute(
            select(
                *(
                    func.count(distinct(User.id)).filter(condition, age == n)
                    for n, condition in zip(days, eligible)
                )
            )
            .join(Event, Event.uid == User.id)
            .where(joined, ACTIVE, active_filters(start, today))
        )
    ).one()
    return [
        {"day": n, "eligible": size, "returned": count}
        for n, size, count in zip(days, sizes, counts)
    ]


async def analytics(db, start: date | None, end: date | None):
    now = datetime.now(UTC)
    today = midnight(now.date())
    end = end or now.date()
    validate_dates(start, end)
    start = start or end - timedelta(days=6)
    if (end - start).days >= 366 or end > now.date():
        raise HTTPException(
            422, "Выберите до 366 дней включительно, не позднее сегодняшнего дня (UTC)."
        )
    first, until = midnight(start), midnight(end) + timedelta(days=1)
    in_period = active_filters(first, until)
    joined = and_(User.joined >= first, User.joined < until)
    series = {}
    for i in range((end - start).days + 1):
        day = str(start + timedelta(days=i))
        series[day] = {
            "day": day,
            "new": 0,
            "active": 0,
            "readings": 0,
            "gpt": 0,
            "gross": 0,
            "refunds": 0,
            "net": 0,
        }
    for day, count in await db.execute(
        select(sql_day(User.joined).label("day"), func.count())
        .where(joined)
        .group_by("day")
    ):
        series[str(day)]["new"] = count
    for day, active, readings, generated, gross, refunds in await db.execute(
        select(
            sql_day(Event.created).label("day"),
            func.count(distinct(Event.uid)).filter(ACTIVE),
            total_if(Event.kind == "reading"),
            total_if(Event.kind == "gpt_use"),
            total_if(PAID, STARS),
            total_if(REFUND, STARS),
        )
        .where(in_period, Event.kind.in_((*ACTIVITY, "payment", "refund")))
        .group_by("day")
    ):
        series[str(day)].update(
            active=active,
            readings=readings,
            gpt=generated,
            gross=gross,
            refunds=refunds,
            net=gross - refunds,
        )
    totals = {
        k: sum(row[k] for row in series.values())
        for k in ("new", "readings", "gpt", "gross", "refunds", "net")
    }
    unique = func.count(distinct(Event.uid))
    active, dau, wau, mau = (
        await db.execute(
            select(
                unique.filter(in_period),
                *(
                    unique.filter(Event.created >= today - timedelta(days=d))
                    for d in (0, 6, 29)
                ),
            ).where(
                ACTIVE,
                Event.created >= min(first, today - timedelta(days=29)),
                Event.created <= now,
            )
        )
    ).one()
    # A repeat buyer made at least one purchase in this interval and had a prior
    # purchase (possibly before the interval). Refunds are separate cash flows.
    buyers = (
        select(
            Event.uid,
            func.min(Event.created).label("first"),
            func.max(Event.created).label("last"),
            func.count().label("n"),
        )
        .where(PAID, Event.created < until)
        .group_by(Event.uid)
        .subquery()
    )
    payers, repeat, converted = (
        await db.execute(
            select(
                func.count(),
                func.count().filter(buyers.c.n > 1),
                func.count().filter(joined, buyers.c.first >= first),
            )
            .select_from(buyers)
            .join(User, buyers.c.uid == User.id)
            .where(buyers.c.last >= first)
        )
    ).one()
    month = today.replace(day=1)
    sales, reviews, declines, net_today, net_month, cost, failures = (
        await db.execute(
            select(
                total_if(and_(in_period, PAID)),
                total_if(and_(in_period, UNRESOLVED)),
                total_if(and_(in_period, FAILED_INVOICE)),
                *(
                    total_if(and_(Event.created >= since, PAID), STARS)
                    - total_if(and_(Event.created >= since, REFUND), STARS)
                    for since in (today, month)
                ),
                total_if(
                    and_(in_period, Event.data["fund"].as_string() == "gpt"),
                    func.coalesce(Event.data["cost"].as_integer(), 0),
                ),
                total_if(and_(in_period, Event.kind == "gpt_failed")),
            ).where(
                Event.kind.in_(
                    (
                        *FINANCIAL,
                        "invoice",
                        "gpt_use",
                        "gpt_failed",
                        "expired",
                        "pending",
                    )
                ),
                Event.created >= min(first, month),
                Event.created <= now,
            )
        )
    ).one()
    total_users, subscribers, passes, base = (
        await db.execute(
            select(
                func.count(),
                func.count().filter(User.plan.in_(PLAN_DAYS), User.expires > now),
                func.count().filter(User.plan == "DAY", User.expires > now),
                func.count().filter(User.joined < until),
            ).select_from(User)
        )
    ).one()
    plans = dict(
        (
            await db.execute(
                select(current_plan(now).label("tariff"), func.count()).group_by(
                    "tariff"
                )
            )
        ).all()
    )
    source = case(
        (or_(User.source.is_(None), User.source == ""), "Без метки"),
        (User.source.startswith("ref_", autoescape=True), "Приглашение"),
        else_="Другие ссылки",
    )
    sources = dict(
        (
            await db.execute(
                select(source.label("channel"), func.count())
                .where(joined)
                .group_by("channel")
            )
        ).all()
    )
    languages = Counter()
    for lang, count in await db.execute(
        select(User.profile["language"].as_string().label("lang"), func.count())
        .where(joined)
        .group_by("lang")
    ):
        languages[LANGUAGES.get(lang, "Не указан")] += count
    spreads = dict(
        (
            await db.execute(
                select(Event.data["spread"].as_string().label("practice"), func.count())
                .where(
                    in_period,
                    Event.kind == "reading",
                    Event.data["spread"].as_string().in_(catalog["spreads"]),
                )
                .group_by("practice")
                .order_by(func.count().desc(), "practice")
            )
        ).all()
    )
    return {
        "start": start,
        "end": end,
        "daily": list(series.values()),
        "plans": plans,
        "sources": sources,
        "languages": languages,
        "spreads": spreads,
        "retention": await retention(db, first, until, today),
        "current": {
            "users": total_users,
            "subscribers": subscribers,
            "passes": passes,
            "dau": dau,
            "wau": wau,
            "mau": mau,
            "today": net_today,
            "month": net_month,
        },
        "totals": dict(
            **totals,
            active=active,
            payers=payers,
            sales=sales,
            reviews=reviews,
            declines=declines,
            repeat=repeat,
            converted=converted,
            cost=cost / 1e9,
            failures=failures,
            base=base,
        ),
    }


def pages(items, total, page):
    return {"items": items, "total": total, "page": page, "size": PAGE_SIZE}


async def page_of(db, statement, page):
    total = await db.scalar(
        select(func.count()).select_from(statement.order_by(None).subquery())
    )
    rows = await db.execute(statement.offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE))
    return total, rows


def person(user):
    profile = user.profile or {}
    return {
        "uid": user.id,
        "name": profile.get("name") or "",
        "username": profile.get("_username") or "",
    }


async def usage(db, ids, billing):
    if not ids:
        return {}
    fields = [
        total_if(Event.kind == "reading").label("readings"),
        total_if(Event.kind == "gpt_use").label("gpt"),
        func.max(Event.created).filter(ACTIVE).label("last"),
    ]
    if billing:
        fields.extend(
            [
                total_if(PAID).label("payments"),
                total_if(PAID, STARS).label("gross"),
                total_if(REFUND, STARS).label("refunds"),
                total_if(UNRESOLVED).label("reviews"),
                total_if(
                    Event.data["fund"].as_string() == "gpt",
                    func.coalesce(Event.data["cost"].as_integer(), 0),
                ).label("cost"),
            ]
        )
    rows = await db.execute(
        select(Event.uid, *fields)
        .where(
            Event.uid.in_(ids),
            Event.kind.in_(
                (*ACTIVITY, *FINANCIAL, "gpt_failed", "pending", "expired")
                if billing
                else ACTIVITY
            ),
        )
        .group_by(Event.uid)
    )
    by_id = {row["uid"]: dict(row) for row in rows.mappings()}
    result = {}
    for uid in ids:
        data = {field.name: by_id.get(uid, {}).get(field.name, 0) for field in fields}
        data["last"] = utc(data["last"]) if data["last"] else None
        if billing:
            data["cost"] /= 1e9
        result[uid] = data
    return result


def check_plan(plan):
    if plan and plan not in PLANS:
        raise HTTPException(422, "Неизвестный тариф.")


async def users(db, billing, page, q, plan):
    check_plan(plan)
    tariff = current_plan(datetime.now(UTC))
    query = select(User, tariff.label("tariff"))
    q = q.strip().removeprefix("@")
    if q:
        if q.isascii() and q.isdigit():
            if int(q) >= 2**63:
                raise HTTPException(422, "Проверьте Telegram ID.")
            query = query.where(User.id == int(q))
        else:
            # SQLite and PostgreSQL clusters with LC_CTYPE=C only fold ASCII.
            name = User.profile["name"].as_string()
            if local:
                name = func.arcana_lower(name)
            else:
                letters = "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"
                name = func.translate(func.lower(name), letters.upper(), letters)
            query = query.where(
                or_(
                    name.contains(q.lower(), autoescape=True),
                    func.lower(User.profile["_username"].as_string()).contains(
                        q.lower(), autoescape=True
                    ),
                )
            )
    if plan:
        query = query.where(tariff == plan)
    total, rows = await page_of(
        db, query.order_by(User.joined.desc(), User.id.desc()), page
    )
    records = rows.all()
    stats = await usage(db, [user.id for user, _ in records], billing)
    return pages(
        [
            dict(
                **person(user),
                plan=tariff,
                joined=utc(user.joined),
                expires=utc(user.expires) if tariff != "FREE" else None,
                **stats[user.id],
            )
            for user, tariff in records
        ],
        total,
        page,
    )


def _similar(term, value):
    term = "".join(ch for ch in (term or "").lower() if ch.isalnum())
    value = "".join(ch for ch in (value or "").lower() if ch.isalnum())
    if not term or not value:
        return 0.0
    if term in value or value in term:
        return 1.0
    return difflib.SequenceMatcher(None, term, value).ratio()


async def find_user(db, term):
    """Best-effort lookup for misspelled or partially remembered usernames."""
    term = term.strip().removeprefix("@").strip()
    if len(term) < 4 or term.isdigit():
        return None
    rows = (
        await db.execute(
            select(
                User.id,
                User.profile["_username"].as_string(),
                User.profile["name"].as_string(),
            )
        )
    ).all()
    best, score = None, 0.0
    for uid, username, name in rows:
        match = max(_similar(term, username), _similar(term, name))
        if match > score:
            best, score = uid, match
    return best if score >= 0.8 else None


class LedgerFilter:
    def __init__(
        self,
        start: date | None = None,
        end: date | None = None,
        uid: int | None = Query(None, ge=-(2**63), lt=2**63),
        plan: str = "",
        kind: Literal[
            "", "paid", "renewal", "refund", "review", "checked", "invoice", "failed"
        ] = "",
    ):
        validate_dates(start, end)
        check_plan(plan)
        original = aliased(Event)
        tariff = Event.data["plan"].as_string()
        renewal = Event.data["before"]["plan"].as_string() == tariff
        status = case(
            (and_(PAID, renewal), "renewal"),
            (PAID, "paid"),
            (REFUND, "refund"),
            (
                and_(
                    Event.kind.in_(REVIEWS), Event.data["state"].as_string() == "closed"
                ),
                "checked",
            ),
            (FAILED_INVOICE, "failed"),
            (Event.kind == "invoice", "invoice"),
            else_="review",
        )
        # Historical refund rows only carry the Star amount. Match the original
        # receipt, never the customer's current plan, to reconstruct the tariff.
        query = (
            select(
                Event.id,
                Event.created,
                Event.uid,
                Event.kind,
                Event.key,
                status.label("status"),
                func.coalesce(tariff, original.data["plan"].as_string()).label(
                    "tariff"
                ),
                STARS.label("stars"),
                Event.data["currency"].as_string().label("currency"),
                Event.data["until"].as_float().label("deadline"),
                Event.data["expires"].as_string().label("expires"),
                Event.data["failure"].as_string().label("failure"),
                Event.data["state"].as_string().label("state"),
                Event.data["comment"].as_string().label("comment"),
                Event.data["version"].as_integer().label("version"),
            )
            .outerjoin(
                original,
                and_(
                    Event.kind.in_(("refund", "refund_review")),
                    original.kind == "payment",
                    original.uid == Event.uid,
                    original.key == func.substr(Event.key, 8),
                ),
            )
            .where(
                or_(
                    Event.kind.in_(FINANCIAL),
                    and_(
                        Event.kind == "invoice",
                        Event.data["charged"].as_string().is_(None),
                    ),
                )
            )
        )
        if start:
            query = query.where(Event.created >= midnight(start))
        if end:
            query = query.where(Event.created < midnight(end) + timedelta(days=1))
        if uid is not None:
            query = query.where(Event.uid == uid)
        rows = query.subquery()
        query = select(rows)
        if kind:
            query = query.where(
                rows.c.status.in_(("paid", "renewal"))
                if kind == "paid"
                else rows.c.status == kind
            )
        if plan:
            query = query.where(rows.c.tariff == plan)
        self.rows = query.subquery()

    async def collect(self, db, page=None):
        columns = self.rows.c
        summary = dict(
            (
                await db.execute(
                    select(
                        func.count().label("total"),
                        total_if(
                            columns.status.in_(("paid", "renewal")), columns.stars
                        ).label("gross"),
                        total_if(columns.status == "refund", columns.stars).label(
                            "refunds"
                        ),
                        total_if(columns.status == "review").label("reviews"),
                    ).select_from(self.rows)
                )
            )
            .mappings()
            .one()
        )
        query = select(self.rows).order_by(columns.created.desc(), columns.id.desc())
        if page is not None:
            query = query.offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE)
        elif summary["total"] > 20000:
            raise HTTPException(
                422, "В отчёте больше 20 000 строк. Выберите меньший период."
            )
        else:
            query = query.limit(20000)
        items = []
        for row in await db.execute(query):
            charge = (row.key or "").removeprefix("refund:")
            items.append(
                {
                    "id": row.id,
                    "date": utc(row.created),
                    "uid": row.uid,
                    "kind": row.kind,
                    "status": "expired"
                    if row.status == "invoice" and (row.deadline or 0) <= time.time()
                    else row.status,
                    "plan": row.tariff,
                    "stars": row.stars,
                    "currency": row.currency or "XTR",
                    "expires": row.expires,
                    "charge": charge[6:] if charge.startswith("stars:") else "",
                    "failure": row.failure,
                    "review": {
                        "state": row.state or "open",
                        "comment": row.comment or "",
                        "version": row.version or 0,
                    }
                    if row.kind in REVIEWS
                    else None,
                }
            )
        return dict(**summary, items=items, page=page, size=PAGE_SIZE)


def csv_response(rows):
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter=";")
    writer.writerow(
        [
            "Операция",
            "Дата UTC",
            "Telegram ID",
            "Событие",
            "Статус",
            "Тариф",
            "Сумма",
            "Валюта",
            "Учтено XTR",
            "ID платежа Telegram",
        ]
    )
    for row in rows:
        sign = {"paid": 1, "renewal": 1, "refund": -1}.get(row["status"], 0)
        cells = [
            row["id"],
            row["date"].isoformat(),
            row["uid"],
            row["kind"],
            row["status"],
            row["plan"],
            row["stars"],
            row["currency"],
            sign * (row["stars"] or 0),
            row["charge"],
        ]
        writer.writerow(
            [
                "'" + c
                if isinstance(c, str) and c.lstrip().startswith(("=", "+", "-", "@"))
                else c
                for c in cells
            ]
        )
    return Response(
        output.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="arcana-stars.csv"'},
    )
