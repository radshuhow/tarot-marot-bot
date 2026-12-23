"""Telegram-authenticated staff workspace. Permissions are checked on every request."""

import secrets
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

import gpt
import reports
from access import RIGHTS, identity, resolve_role, role_for
from billing import (
    account,
    balances,
    normalize_plan,
    prices,
    today_for,
    unlimited_readings,
)
from models import AdminGrant, Event, Item, Session, User, settings

router = APIRouter(prefix="/api/admin")
Page = Annotated[int, Query(ge=1, le=100000000)]
UserID = Annotated[int, Path(gt=0, lt=2**53)]


@dataclass
class Operator:
    db: AsyncSession
    uid: int
    role: str

    def allows(self, permission):
        return permission in RIGHTS[self.role]

    def log(self, action, detail, target=None):
        self.db.add(
            Event(
                uid=self.uid,
                kind="admin_log",
                data={
                    "action": action,
                    "detail": detail,
                    "target": target,
                    "role": self.role,
                },
            )
        )


async def operator(request: Request, uid: Annotated[int, Depends(identity)]):
    async with Session.begin() as db:
        if request.method != "GET" or request.url.path.endswith(".csv"):
            # Grant changes lock the same user's row. A revoked operator cannot
            # start a write with a permission check from a previous transaction.
            await account(db, uid)
        role = await role_for(db, uid)
        if not role:
            raise HTTPException(403, "Нет доступа к кабинету. Обновите профиль.")
        yield Operator(db, uid, role)


Staff = Annotated[Operator, Depends(operator, scope="function")]
Filters = Annotated[reports.LedgerFilter, Depends()]


def require(permission):
    async def allowed(op: Staff):
        if not op.allows(permission):
            raise HTTPException(403, "Для этого раздела у вас нет прав.")
        return op

    return Depends(allowed)


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


async def revision(db, name):
    return (
        await db.scalar(
            select(func.max(Event.id)).where(
                Event.kind == "edit", Event.data["name"].as_string() == name
            )
        )
        or 0
    )


@router.get("")
async def workspace(op: Staff, compact: bool = False):
    db = op.db
    result = {"uid": op.uid, "role": op.role, "permissions": RIGHTS[op.role]}
    if not compact and op.allows("analytics"):
        result["users"] = await db.scalar(select(func.count()).select_from(User))
        result["events"] = dict(
            (
                await db.execute(
                    select(Event.kind, func.count())
                    .where(Event.kind.is_not(None))
                    .group_by(Event.kind)
                )
            ).all()
        )
    if not compact and op.allows("support"):
        kinds = ["support", *reports.REVIEWS] if op.allows("billing") else ["support"]
        rows = await db.scalars(
            select(Event)
            .where(Event.kind.in_(kinds))
            .order_by(Event.id.desc())
            .limit(30)
        )
        result["requests"] = [
            {
                "id": e.id,
                "uid": e.uid,
                "kind": e.kind,
                "date": reports.utc(e.created),
                "text": e.data.get("text") or f"{e.data.get('stars')} Stars",
            }
            for e in rows
        ]
    if op.allows("gpt"):
        result["gpt"] = await gpt.report(db)
    for name, permission in (("questions", "content"), ("plans", "plans")):
        if op.allows(permission):
            result[name] = (await db.get(Item, name)).data
            result[f"{name}_version"] = await revision(db, name)
    if op.allows("plans"):
        result["stars"] = prices(result["plans"])
        result["base_prices"] = settings.stars
    return result


@router.get("/analytics")
async def dashboard(
    op: Annotated[Operator, require("analytics")],
    start: date | None = None,
    end: date | None = None,
):
    return await reports.analytics(op.db, start, end)


@router.get("/users")
async def user_list(
    op: Annotated[Operator, require("users")],
    page: Page = 1,
    q: str = Query("", max_length=64),
    plan: str = "",
):
    result = await reports.users(op.db, op.allows("billing"), page, q, plan)
    term = q.strip().removeprefix("@")
    if result["total"] == 0 and term and not term.isdigit():
        uid = await reports.find_user(op.db, term)
        if uid:
            return await reports.users(
                op.db, op.allows("billing"), page, str(uid), plan
            )
    return result


async def existing_user(db, uid, lock=False):
    user = await db.get(User, uid, with_for_update=lock)
    if not user:
        raise HTTPException(
            404,
            "Пользователь ещё не открывал бота. Попросите его открыть приложение в Telegram.",
        )
    return user


def membership(uid, grant):
    return {
        "role": resolve_role(uid, grant),
        "version": grant.version if grant else 0,
        "updated": reports.utc(grant.updated) if grant else None,
    }


@router.get("/users/{uid}")
async def user_info(uid: UserID, op: Annotated[Operator, require("users")]):
    db = op.db
    user = await existing_user(db, uid)
    db.expunge(user)
    normalize_plan(user)
    today = today_for(user)
    stats = await reports.usage(db, [uid], op.allows("billing"))
    result = dict(
        **reports.person(user),
        joined=reports.utc(user.joined),
        plan=user.plan,
        expires=user.expires,
        funds=await balances(db, user, today),
        unlimited_readings=unlimited_readings(user.plan),
        quota=await gpt.allowance(db, user, today),
        **stats[uid],
    )
    if op.allows("team"):
        result["access"] = membership(uid, await db.get(AdminGrant, uid))
    if op.allows("support"):
        profile = user.profile
        stage = profile.get("_setup", {}).get("stage")
        result["service"] = {
            "setup": {"done": "Заполнена", "skipped": "Пропущена"}.get(
                stage, "В процессе" if stage else "Нет данных"
            ),
            "zone": profile.get("zone", "UTC"),
            "language": profile.get("language", "ru"),
            "reminders": bool(profile.get("notifications")),
            "source": "Приглашение"
            if (user.source or "").startswith("ref_")
            else "Ссылка с меткой"
            if user.source
            else "Без метки",
        }
    if op.allows("bonus"):
        result["can_credit"] = not await role_for(db, uid)
        credits = await db.scalars(
            select(Event)
            .filter_by(uid=uid, kind="admin_bonus")
            .order_by(Event.id.desc())
            .limit(10)
        )
        result["credits"] = [
            {
                "date": reports.utc(e.created),
                "amount": e.data["amount"],
                "reason": e.data["reason"],
            }
            for e in credits
        ]
    return result


class Credit(Change):
    key: UUID
    amount: StrictInt = Field(ge=1, le=100)
    reason: str = Field(min_length=3, max_length=180)


@router.post("/users/{uid}/bonus")
async def credit(
    uid: UserID, change: Credit, op: Annotated[Operator, require("bonus")]
):
    if uid == op.uid or uid == settings.admin_ids[0]:
        raise HTTPException(403, "Начисление сотрудникам недоступно.")
    user = await existing_user(op.db, uid, lock=True)
    if await role_for(op.db, uid):
        raise HTTPException(403, "Начисление сотрудникам недоступно.")
    key = f"admin_bonus:{op.uid}:{change.key}"
    previous = await op.db.scalar(select(Event).filter_by(key=key))
    data = {"amount": change.amount, "reason": change.reason, "actor": op.uid}
    if previous:
        if previous.uid != uid or previous.data != data:
            raise HTTPException(409, "Ключ начисления уже использован.")
        return {"bonus": user.bonus, "repeated": True}
    user.bonus += change.amount
    op.db.add(Event(uid=uid, kind="admin_bonus", key=key, data=data))
    op.log("bonus", f"+{change.amount} · {change.reason}", uid)
    return {"bonus": user.bonus, "repeated": False}


@router.get("/billing")
async def billing(
    op: Annotated[Operator, require("billing")],
    filters: Filters,
    page: Page = 1,
):
    return await filters.collect(op.db, page)


@router.get("/billing.csv")
async def download(op: Annotated[Operator, require("export")], filters: Filters):
    rows = (await filters.collect(op.db))["items"]
    op.log("export", f"Выгрузка CSV · строк: {len(rows)}")
    return reports.csv_response(rows)


@router.get("/team")
async def team(op: Annotated[Operator, require("team")]):
    grants = {g.uid: g for g in await op.db.scalars(select(AdminGrant))}
    ids = list(dict.fromkeys([*settings.admin_ids, *grants]))
    members = {
        u.id: reports.person(u)
        for u in await op.db.scalars(select(User).where(User.id.in_(ids)))
    }
    return {
        "roles": RIGHTS,
        "members": [
            dict(
                **members.get(uid, {"uid": uid, "name": "", "username": ""}),
                **membership(uid, grants.get(uid)),
            )
            for uid in ids
            if resolve_role(uid, grants.get(uid))
        ],
    }


class Grant(Change):
    role: Literal["admin", "finance", "support", "analyst", "editor", "revoked"]
    version: StrictInt = Field(ge=0)


@router.put("/team/{uid}")
async def set_role(
    uid: UserID, change: Grant, op: Annotated[Operator, require("team")]
):
    if uid == op.uid or uid == settings.admin_ids[0]:
        raise HTTPException(403, "Владелец назначается только на сервере.")
    await existing_user(op.db, uid, lock=True)
    grant = await op.db.get(AdminGrant, uid, with_for_update=True)
    old = membership(uid, grant)
    if old["version"] != change.version:
        raise HTTPException(409, "Роль уже изменилась. Обновите список сотрудников.")
    before = old["role"] or "revoked"
    if change.role == before:
        return old
    if not grant:
        grant = AdminGrant(uid=uid)
        op.db.add(grant)
    grant.role, grant.version = change.role, change.version + 1
    grant.updated = datetime.now(UTC)
    op.log("role", f"{before} → {change.role}", uid)
    return membership(uid, grant)


@router.get("/audit")
async def audit(op: Annotated[Operator, require("audit")], page: Page = 1):
    total, rows = await reports.page_of(
        op.db, select(Event).filter_by(kind="admin_log").order_by(Event.id.desc()), page
    )
    return reports.pages(
        [
            dict(id=e.id, actor=e.uid, date=reports.utc(e.created), **e.data)
            for e in rows.scalars()
        ],
        total,
        page,
    )


@router.get("/support")
async def support(
    op: Annotated[Operator, require("support")],
    page: Page = 1,
    state: Literal["open", "working", "closed", "all"] = "open",
    uid: int | None = Query(None, gt=0, lt=2**53),
):
    query = select(Event).filter_by(kind="support")
    if uid is not None:
        query = query.where(Event.uid == uid)
    if state != "all":
        query = query.where(
            func.coalesce(Event.data["state"].as_string(), "open") == state
        )
    total, rows = await reports.page_of(op.db, query.order_by(Event.id.desc()), page)
    return reports.pages(
        [
            {
                "id": e.id,
                "uid": e.uid,
                "date": reports.utc(e.created),
                "text": e.data.get("text", ""),
                "state": e.data.get("state", "open"),
                "comment": e.data.get("comment", ""),
                "reply": e.data.get("reply", ""),
                "version": e.data.get("version", 0),
                "operator": e.data.get("operator"),
            }
            for e in rows.scalars()
        ],
        total,
        page,
    )


class Review(Change):
    state: Literal["open", "working", "closed"]
    comment: str = Field(default="", max_length=600)
    version: StrictInt = Field(ge=0)


class Ticket(Review):
    reply: str = Field(default="", max_length=1200)


async def annotate(op, number, change, kinds, action):
    ticket = await op.db.scalar(
        select(Event).where(Event.id == number, Event.kind.in_(kinds)).with_for_update()
    )
    if not ticket:
        raise HTTPException(404, "Запись не найдена.")
    if ticket.data.get("version", 0) != change.version:
        raise HTTPException(409, "Запись изменил другой сотрудник. Обновите страницу.")
    # Keep the original event kind and the receipt unchanged. A review comment
    # is never proof of a payment and cannot restore GPT after a disputed refund.
    ticket.data = {
        **ticket.data,
        **change.model_dump(exclude_unset=True),
        "version": change.version + 1,
        "operator": op.uid,
    }
    state = {"open": "Новое", "working": "В работе", "closed": "Закрыто"}[change.state]
    op.log(action, f"№{number} · {state}", ticket.uid)
    return True


@router.put("/support/{number}")
async def resolve(
    number: int, change: Ticket, op: Annotated[Operator, require("support")]
):
    return await annotate(op, number, change, ("support",), "support")


@router.put("/billing/{number}/review")
async def review(
    number: int, change: Review, op: Annotated[Operator, require("billing")]
):
    if change.state == "closed" and not change.comment:
        raise HTTPException(422, "Запишите итог сверки.")
    return await annotate(op, number, change, reports.REVIEWS, "review")


@router.post("/track")
async def track(data: dict[str, str], op: Annotated[Operator, require("tracking")]):
    if not data.get("subid") or not settings.bot_name:
        raise HTTPException(422, "Проверьте subid и настройку BOT_NAME.")
    token = secrets.token_urlsafe(18)
    op.db.add(Event(uid=op.uid, kind="tracking", key="track:" + token, data=data))
    op.log("tracking", "Создана ссылка для отслеживания перехода")
    return f"https://t.me/{settings.bot_name}?start={token}"


class GptSwitch(Change):
    paused: StrictBool


@router.put("/gpt")
async def pause_gpt(change: GptSwitch, op: Annotated[Operator, require("gpt")]):
    budget = await op.db.get(Item, "gpt_budget", with_for_update=True)
    budget.data = {**budget.data, "paused": change.paused}
    op.log("gpt", "Пауза" if change.paused else "Пауза снята")
    return True


async def save_catalog(op, name, row, data, version, detail):
    if version is not None and version != await revision(op.db, name):
        raise HTTPException(
            409, "Данные изменились. Обновите раздел перед сохранением."
        )
    row.data = data
    op.db.add(Event(uid=op.uid, kind="edit", data={"name": name}))
    op.log(name, detail)
    return True


@router.put("/questions")
async def edit_questions(
    data: dict[str, list[str]],
    op: Annotated[Operator, require("content")],
    version: int | None = None,
):
    if not data or not all(
        k.strip() == k
        and 0 < len(k) <= 100
        and v
        and all(s.strip() == s and 0 < len(s) <= 500 for s in v)
        and len(v) == len(set(v))
        for k, v in data.items()
    ):
        raise HTTPException(422, "Проверьте категории, пустые вопросы и повторы.")
    row = await op.db.get(Item, "questions", with_for_update=True)
    changed = [
        k for k in row.data.keys() | data.keys() if row.data.get(k) != data.get(k)
    ]
    return await save_catalog(
        op,
        "questions",
        row,
        data,
        version,
        ", ".join(sorted(changed)) or "Без изменений",
    )


@router.put("/plans")
async def edit_plans(
    data: dict[str, dict],
    op: Annotated[Operator, require("plans")],
    version: int | None = None,
):
    row = await op.db.get(Item, "plans", with_for_update=True)
    if set(data) != set(row.data):
        raise HTTPException(422, "Не меняйте список тарифов.")
    differences = []
    for plan, values in data.items():
        previous = row.data[plan]
        if not (
            values.keys() <= {"limit", "gpt_limit", "rub", "stars"}
            and all(
                type(values.get(k)) is int and 0 <= values[k] <= 1000000
                for k in ["limit", "rub"]
            )
            and type(values.get("gpt_limit")) is int
            and 0 <= values["gpt_limit"] <= (100 if plan == "UNLIMITED" else 0)
            and (plan != "UNLIMITED" or values["limit"] == 0)
            and (
                "stars" not in values
                or (
                    plan != "FREE"
                    and type(values["stars"]) is int
                    and 1 <= values["stars"] <= 1000000
                )
            )
        ):
            raise HTTPException(
                422,
                "Проверьте цены и лимиты. Ответы Медиума доступны только в Unlimited: до 100 в день.",
            )
        if plan not in settings.stars and values.get("stars") != previous.get("stars"):
            raise HTTPException(422, "Продажи этого тарифа не включены на сервере.")
        for key, label in (
            ("limit", "запросы"),
            ("gpt_limit", "Медиум"),
            ("stars", "★"),
            ("rub", "₽"),
        ):
            default = settings.stars.get(plan) if key == "stars" else None
            if previous.get(key) != values.get(key):
                differences.append(
                    f"{plan} {label}: {previous.get(key, default)} → {values.get(key, default)}"
                )
    return await save_catalog(
        op, "plans", row, data, version, "; ".join(differences) or "Без изменений"
    )
