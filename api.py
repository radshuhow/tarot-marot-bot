import secrets
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from aiogram.exceptions import TelegramAPIError
from aiogram.utils.web_app import safe_parse_webapp_init_data
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictBool, StrictInt
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import aliased

import gpt
from billing import account, period, today_for
from catalog import (
    BASE_PLANS,
    BASIC,
    CARD_IDS,
    DAILY,
    PLAN_DAYS,
    QUESTION_ALIASES,
    ROOT,
    deck,
)
from models import Event, Item, Session, User, insert, local, settings
from personal import (
    FOCUS,
    GENDERS,
    LANGUAGES,
    RELATIONSHIPS,
    StaleStep,
    advance,
    begin,
    portrait,
    prompt,
    public_profile,
)
from readings import BOOK, QUESTIONS, from_book, offline
from rewards import reward
from sky import calculate

app = FastAPI(title=settings.brand, docs_url=None, redoc_url=None, openapi_url=None)
cache = None if local else Redis.from_url(settings.redis_url, socket_timeout=3)
local_limits = Counter()
minute = 0


@app.middleware("http")
async def private_data(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/") or request.url.path in ("/", "/index.html"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RedisError)
@app.exception_handler(SQLAlchemyError)
async def unavailable(request, exc):
    return JSONResponse(
        {"detail": "Сервис временно недоступен. Повторите попытку позже."},
        status_code=503,
    )


async def identity(request: Request, authorization: str = Header("")):
    global minute
    if settings.mode == "test":
        if request.client is None or request.client.host not in (
            "127.0.0.1",
            "::1",
            "testclient",
        ):
            raise HTTPException(403, "Тестовый режим доступен только локально")
        uid = 1
    else:
        try:
            data = safe_parse_webapp_init_data(settings.bot_token, authorization)
            if (
                not settings.bot_token
                or not 0 <= time.time() - data.auth_date.timestamp() < 3600
            ):
                raise ValueError
            uid = data.user.id
            request.state.telegram_user = data.user
        except Exception:
            raise HTTPException(401, "Откройте приложение заново в Telegram")
    window = int(time.time() / 60)
    if local:
        if window != minute:
            minute = window
            local_limits.clear()
        local_limits[uid] += 1
        count = local_limits[uid]
    else:
        key = f"rate:{uid}:{window}"
        async with cache.pipeline() as pipe:
            count, _ = await pipe.incr(key).expire(key, 65).execute()
    if count > 90:
        raise HTTPException(429, "Слишком много запросов")
    return uid


async def zone_locked(db, u):
    return bool(
        await db.scalar(
            select(Event.id)
            .where(
                Event.uid == u.id,
                Event.kind.in_(["reading", "pending", "bonus", "debit"]),
            )
            .limit(1)
        )
    )


async def set_zone(db, u, zone):
    if "zone" not in u.profile:
        # Existing accounts with prior usage already operate on UTC.
        u.profile = {**u.profile, "zone": "UTC" if await zone_locked(db, u) else zone}


async def balances(db, u, today):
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
    # Holds expire even after a process crash; only completed readings create debits.
    holds = await db.scalars(select(Event).filter_by(uid=u.id, kind="pending"))
    funds = dict(plan=cap - spent, bonus=u.bonus, purchased=u.purchased)
    for hold in holds:
        if hold.data["until"] <= time.time():
            continue
        fund = hold.data["fund"]
        if fund in funds and (
            fund != "plan" or hold.data["period"] == period(u, today)
        ):
            funds[fund] -= 1
    return {k: max(0, v) for k, v in funds.items()}


def reading(e):
    data = dict(e.data, reading_id=e.id)
    data["cards"] = [
        dict(c, id=CARD_IDS.get(c["name"], c.get("id"))) for c in data.get("cards", [])
    ]
    return data


@app.get("/api/health")
async def health():
    async with Session() as db:
        names = set(await db.scalars(select(Item.name)))
        ready = (local or await cache.ping()) and {
            "deck",
            "gpt_budget",
            "questions",
            "plans",
            "spreads",
        } <= names
        ready = ready and (ROOT / "web/dist/index.html").is_file()
        ready = ready and (settings.mode == "test" or bool(settings.bot_token))
        return JSONResponse({"ready": ready}, status_code=200 if ready else 503)


@app.get("/api/me")
async def me(request: Request, uid=Depends(identity), x_timezone: str = Header("")):
    async with Session.begin() as db:
        u = await account(db, uid)
        begin(u, getattr(request.state, "telegram_user", None))
        if x_timezone and "zone" not in u.profile:
            try:
                ZoneInfo(x_timezone)
            except (ValueError, ZoneInfoNotFoundError):
                raise HTTPException(422, "Неизвестный часовой пояс")
            await set_zone(db, u, x_timezone)
        today = today_for(u)
        funds = await balances(db, u, today)
        today_readings = await db.scalars(
            select(Event).where(
                Event.uid == uid,
                Event.kind == "reading",
                Event.key.in_([f"{uid}:{s}:{today}" for s in DAILY]),
            )
        )
        favorites = await db.scalars(
            select(Event.key).filter_by(uid=uid, kind="favorite")
        )
        history = await db.scalars(
            select(Event)
            .filter_by(uid=uid, kind="reading")
            .order_by(Event.id.desc())
            .limit(3 if u.plan == "FREE" else 100)
        )
        access = await gpt.status(db, u)
        stars = (
            dict(settings.stars) if settings.mode == "production" and not local else {}
        )
        if "DAY" in stars and not await gpt.day_for_sale(db, u):
            del stars["DAY"]
        return dict(
            brand=settings.brand,
            invite=f"https://t.me/{settings.bot_name}?start=ref_{uid}"
            if settings.bot_name
            else "",
            test=settings.mode == "test",
            demo_plans=local and settings.mode == "test",
            admin=uid in settings.admin_ids,
            profile=public_profile(u.profile),
            onboarding=prompt(u.profile),
            portrait=portrait(u.profile, today),
            focuses=FOCUS,
            profile_options=dict(
                gender=GENDERS, status=RELATIONSHIPS, language=LANGUAGES
            ),
            plan=u.plan,
            expires=u.expires,
            today=str(today),
            funds=funds,
            left=sum(funds.values()),
            daily={e.data["spread"]: reading(e) for e in today_readings},
            bonus_claimed=bool(
                await db.scalar(select(Event.id).filter_by(key=f"bonus:{uid}:{today}"))
            ),
            favorites=[int(key.split(":")[1]) for key in favorites],
            history=[dict(reading(e), date=e.created) for e in history],
            stars=stars,
            plan_days=PLAN_DAYS,
            gpt=access,
            ai=bool(
                access["ready"]
                and access["paid"]
                and access["left"]
                and not access["busy"]
                and not access["blocked"]
            ),
            book_questions=list(QUESTIONS),
            question_aliases=QUESTION_ALIASES,
            basic_spreads=sorted(BASIC),
            **{
                i.name: i.data
                for i in await db.scalars(
                    select(Item).where(Item.name.in_(("spreads", "plans", "questions")))
                )
            },
        )


class Step(BaseModel):
    token: str = Field(min_length=1, max_length=32)
    action: str = Field(max_length=12)
    value: str = Field(default="", max_length=100)


@app.post("/api/onboarding")
async def onboarding(step: Step, uid=Depends(identity)):
    async with Session.begin() as db:
        u = await account(db, uid)
        if step.action == "restart":
            begin(u, edit=True)
            return {"step": prompt(u.profile)}
        try:
            advance(
                u,
                step.token,
                step.action,
                step.value,
                zone_locked=await zone_locked(db, u),
            )
        except StaleStep as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {"step": prompt(u.profile)}


class Profile(BaseModel):
    name: str = Field(default="", max_length=64)
    gender: str = Field(default="", max_length=64)
    status: str = Field(default="", max_length=100)
    birth: date | None = None
    zone: str = Field(default="UTC", max_length=64)
    language: str = Field(default="ru", max_length=32)
    notifications: bool = False
    reminder_hour: StrictInt = Field(default=9, ge=0, le=23)
    focus: str = Field(default="", max_length=24)


@app.put("/api/me")
async def profile(p: Profile, uid=Depends(identity)):
    try:
        ZoneInfo(p.zone)
    except (ValueError, ZoneInfoNotFoundError):
        raise HTTPException(422, "Часовой пояс")
    async with Session.begin() as db:
        u = await account(db, uid)
        requested_zone = (
            p.zone if "zone" in p.model_fields_set else u.profile.get("zone", "UTC")
        )
        await set_zone(db, u, requested_zone)
        if u.profile["zone"] != requested_zone and await zone_locked(db, u):
            raise HTTPException(409, "Часовой пояс уже задан")
        if p.focus and p.focus not in FOCUS:
            raise HTTPException(422, "Выберите тему из списка")
        if (
            "language" in p.model_fields_set
            and p.language not in LANGUAGES
            and p.language != u.profile.get("language")
        ):
            raise HTTPException(422, "Выберите язык из списка")
        u.profile = {**u.profile, "zone": requested_zone}
        if p.birth and not date(1900, 1, 1) <= p.birth <= today_for(u):
            raise HTTPException(422, "Проверьте дату рождения")
        update = p.model_dump(mode="json", exclude_unset=True)
        if "name" in update:
            update["name"] = p.name.strip()
        u.profile = {**u.profile, **update, "_setup": {"stage": "done"}}
    return True


class Draw(BaseModel):
    key: UUID
    spread: str = Field(max_length=64)
    question: str = Field(default="", max_length=500)
    picks: list[StrictInt] = Field(max_length=7)
    partner: date | None = None
    consent: StrictBool = False


async def complete(db, user, event, result, fund, billing_period):
    event.kind, event.data = "reading", result
    if fund != "daily":
        if fund in ("bonus", "purchased"):
            setattr(user, fund, getattr(user, fund) - 1)
        db.add(
            Event(
                uid=user.id,
                kind="debit",
                data=dict(period=billing_period, fund=fund, reading=event.key),
            )
        )
    await reward(db, user, "activation")
    await db.flush()
    return reading(event)


@app.post("/api/read")
async def draw(d: Draw, uid=Depends(identity)):
    async with Session.begin() as db:
        u = await account(db, uid)
        cat = {
            i.name: i.data
            for i in await db.scalars(
                select(Item).where(Item.name.in_(("deck", "questions", "spreads")))
            )
        }
        daily = d.spread in DAILY
        await set_zone(db, u, "UTC")
        today = today_for(u)
        key = f"{uid}:{d.spread}:{today}" if daily else f"{uid}:{d.key}"
        old = await db.scalar(select(Event).filter_by(key=key))
        if old:
            if old.kind == "reading":
                return reading(old)
            if old.data["until"] > time.time():
                raise HTTPException(
                    409, "Ответ ещё готовится. Повторите запрос чуть позже."
                )
            old.key, old.kind = None, "expired"
            await db.flush()
        positions = cat["spreads"].get(d.spread)
        if (
            positions is None
            or len(positions) != len(d.picks)
            or len(set(d.picks)) != len(d.picks)
            or any(i not in range(78) for i in d.picks)
        ):
            raise HTTPException(422, "Выберите карты")
        if u.plan in BASE_PLANS and d.spread not in BASIC:
            raise HTTPException(403, "Нужен Premium")
        question = d.question.strip() if positions and not daily else ""
        question = QUESTION_ALIASES.get(question, question)
        custom = bool(question) and not any(
            question in qs for qs in cat["questions"].values()
        )
        if custom and u.plan not in PLAN_DAYS:
            raise HTTPException(403, "Для своего вопроса нужен оплаченный тариф.")
        if positions and not daily and not question and settings.mode != "test":
            raise HTTPException(422, "Выберите вопрос для расклада.")
        if d.spread in ("Совместимость", "Нумерология") and not u.profile.get("birth"):
            raise HTTPException(422, "Укажите дату рождения в профиле")
        if d.spread == "Совместимость":
            if not d.partner or not date(1900, 1, 1) <= d.partner <= today:
                raise HTTPException(422, "Проверьте дату рождения партнёра")
        elif d.partner:
            raise HTTPException(422, "Дата партнёра нужна только для совместимости")
        billing_period = period(u, today)
        fund = "daily"
        with_gpt = bool(
            question and question not in QUESTIONS and (custom or d.consent)
        )
        if not daily and not with_gpt:
            funds = await balances(db, u, today)
            fund = next((f for f, amount in funds.items() if amount), None)
            if not fund:
                raise HTTPException(402, "Лимит исчерпан")
        deck = list(cat["deck"].items())
        secrets.SystemRandom().shuffle(deck)
        if d.spread == "Карта дня":
            previous = await db.scalars(
                select(Event).where(
                    Event.uid == uid,
                    Event.kind == "reading",
                    Event.data["spread"].as_string() == d.spread,
                    Event.created >= datetime.now(timezone.utc) - timedelta(days=30),
                )
            )
            used = {e.data["cards"][0]["name"] for e in previous}
            index = d.picks[0]
            if deck[index][0] in used:
                other = secrets.choice(
                    [j for j, c in enumerate(deck) if c[0] not in used]
                )
                deck[index], deck[other] = deck[other], deck[index]
        cards = [
            dict(
                id=CARD_IDS[deck[i][0]],
                position=p,
                name=deck[i][0],
                theme=deck[i][1],
                reversed=False,
            )
            for p, i in zip(positions, d.picks)
        ]
        result = dict(
            facts=calculate(u.profile, today, d.spread, d.partner),
            question=question,
            spread=d.spread,
            cards=cards,
            partner=str(d.partner or ""),
            day=str(today),
        )
        if not with_gpt:
            event = Event(uid=uid, key=key)
            db.add(event)
            if not from_book(result):
                offline(result)
            return await complete(db, u, event, result, fund, billing_period)
        for card in cards:
            card["reversed"] = bool(secrets.randbits(1))
        ticket = await gpt.reserve(db, u, result, d.consent, key=key)

    return reading(await gpt.run(ticket))


class Insight(BaseModel):
    mode: Literal["synthesis", "steps", "clarify"]
    followup: str = Field(default="", max_length=240)
    consent: StrictBool


@app.get("/api/gpt")
async def gpt_history(uid=Depends(identity), before: int | None = None):
    # A paid answer stays readable after the pass expires, without another call.
    async with Session() as db:
        rows = await db.scalars(
            select(Event)
            .where(
                Event.uid == uid,
                Event.kind == "reading",
                (Event.data["source"].as_string() == "ai")
                | Event.data["insights"][0]["mode"].as_string().is_not(None),
                Event.id < before if before is not None else True,
            )
            .order_by(Event.id.desc())
            .limit(50)
        )
        return [reading(e) for e in rows]


@app.post("/api/gpt/{rid}")
async def insight(rid: int, request: Insight, uid=Depends(identity)):
    question = " ".join(request.followup.split())
    if (request.mode == "clarify") != bool(question):
        raise HTTPException(
            422, "Уточняющий вопрос нужен только для режима «Уточнить»."
        )
    async with Session.begin() as db:
        user = await account(db, uid)
        original = await db.scalar(
            select(Event).filter_by(uid=uid, kind="reading", id=rid)
        )
        if not original:
            raise HTTPException(404, "Расклад не найден.")
        existing = [
            a for a in original.data.get("insights", []) if a["mode"] == request.mode
        ]
        if any(a["followup"].casefold() == question.casefold() for a in existing):
            return reading(original)
        if len(existing) >= 3:
            raise HTTPException(
                409, "К одному раскладу можно задать три уточняющих вопроса."
            )
        ticket = await gpt.reserve(
            db,
            user,
            original.data,
            request.consent,
            rid=rid,
            mode=request.mode,
            followup=question,
        )
    return reading(await gpt.run(ticket))


async def admin(uid=Depends(identity)):
    if uid not in settings.admin_ids:
        raise HTTPException(403)
    return uid


@app.post("/api/save/{rid}")
async def save(rid: int, uid=Depends(identity)):
    async with Session.begin() as db:
        await account(db, uid)
        e = await db.scalar(select(Event).filter_by(id=rid, uid=uid, kind="reading"))
        if not e:
            raise HTTPException(404)
        await db.execute(
            insert(Event)
            .values(uid=uid, key=f"favorite:{rid}", kind="favorite", data=e.data)
            .on_conflict_do_update(
                index_elements=[Event.key], set_={"kind": "favorite"}
            )
        )
    return True


@app.delete("/api/save/{rid}")
async def unsave(rid: int, uid=Depends(identity)):
    async with Session.begin() as db:
        await account(db, uid)
        entry = await db.scalar(select(Event).filter_by(uid=uid, key=f"favorite:{rid}"))
        if entry:
            entry.kind = "unsaved"
    return True


@app.get("/api/saved")
async def saved(uid=Depends(identity)):
    async with Session() as db:
        return [
            dict(reading(e), reading_id=int(e.key.split(":")[1]))
            for e in await db.scalars(
                select(Event)
                .filter_by(uid=uid, kind="favorite")
                .order_by(Event.id.desc())
            )
        ]


@app.get("/api/library")
async def library(uid=Depends(identity)):
    return [
        dict(
            id=CARD_IDS[name],
            name=name,
            theme=theme,
            meaning=BOOK["daily"][name][0],
            advice=BOOK["daily"][name][1],
        )
        for name, theme in deck.items()
    ]


@app.get("/api/activity")
async def activity(uid=Depends(identity)):
    async with Session() as db:
        user = await db.get(User, uid)
        today = today_for(user) if user else datetime.now(timezone.utc).date()
        days = {str(today - timedelta(days=i)): 0 for i in reversed(range(7))}
        rows = await db.execute(
            select(Event.data["day"].as_string(), Event.data["cards"]).where(
                Event.kind == "reading",
                Event.uid == uid,
                Event.data["day"].as_string().in_(days),
            )
        )
        counts = Counter()
        for day, cards in rows:
            days[day] += 1
            counts.update(c["name"] for c in cards or [] if c["name"] in CARD_IDS)
        return dict(
            days=days,
            unique=len(counts),
            recurring=[
                dict(name=name, id=CARD_IDS[name], count=n)
                for name, n in counts.most_common(3)
                if n > 1
            ],
        )


class Note(BaseModel):
    text: str = Field(max_length=2000)
    version: StrictInt = Field(ge=0)


async def note_for(db, uid, rid):
    if not await db.scalar(select(Event.id).filter_by(uid=uid, id=rid, kind="reading")):
        raise HTTPException(404, "Расклад не найден")
    return await db.scalar(select(Event).filter_by(uid=uid, key=f"note:{rid}"))


@app.get("/api/notes/{rid}")
async def get_note(rid: int, uid=Depends(identity)):
    async with Session() as db:
        note = await note_for(db, uid, rid)
        return note.data if note else {"text": "", "version": 0}


@app.put("/api/notes/{rid}")
async def save_note(rid: int, p: Note, uid=Depends(identity)):
    async with Session.begin() as db:
        await account(db, uid)
        note = await note_for(db, uid, rid)
        if p.version != (note.data["version"] if note else 0):
            raise HTTPException(
                409,
                "Заметка изменилась на другом устройстве. Скопируйте свой текст и откройте её снова.",
            )
        if not note:
            note = Event(uid=uid, key=f"note:{rid}")
            db.add(note)
        note.kind = "note" if p.text.strip() else "cleared_note"
        note.data = {"text": p.text.strip(), "version": p.version + 1, "rid": rid}
        return note.data


@app.get("/api/notes")
async def notes(uid=Depends(identity), before: int | None = None):
    async with Session() as db:
        note = aliased(Event)
        rows = await db.execute(
            select(Event, note.data["text"].as_string())
            .join(note, note.data["rid"].as_integer() == Event.id)
            .where(
                Event.kind == "reading",
                Event.uid == uid,
                note.kind == "note",
                note.uid == uid,
                Event.id < before if before is not None else True,
            )
            .order_by(Event.id.desc())
            .limit(50)
        )
        return [dict(reading(e), note=text) for e, text in rows]


@app.post("/api/bonus")
async def bonus(uid=Depends(identity)):
    async with Session.begin() as db:
        u = await account(db, uid)
        await set_zone(db, u, "UTC")
        key = f"bonus:{uid}:{today_for(u)}"
        if await db.scalar(select(Event).filter_by(key=key)):
            raise HTTPException(409, "Сегодня бонус уже получен")
        u.bonus += 1
        db.add(Event(uid=uid, kind="bonus", key=key, data=dict(amount=1)))
    return True


@app.post("/api/admin/track")
async def track(data: dict[str, str], uid=Depends(admin)):
    if not data.get("subid") or not settings.bot_name:
        raise HTTPException(422)
    token = secrets.token_urlsafe(18)
    async with Session.begin() as db:
        await account(db, uid)
        db.add(Event(uid=uid, kind="tracking", key="track:" + token, data=data))
    return f"https://t.me/{settings.bot_name}?start={token}"


@app.get("/api/admin")
async def stats(uid=Depends(admin)):
    async with Session() as db:
        requests = await db.scalars(
            select(Event)
            .where(Event.kind.in_(["support", "payment_review", "refund_review"]))
            .order_by(Event.id.desc())
            .limit(30)
        )
        return dict(
            users=await db.scalar(select(func.count()).select_from(User)),
            gpt=await gpt.report(db),
            requests=[
                dict(
                    id=e.id,
                    uid=e.uid,
                    kind=e.kind,
                    date=e.created,
                    text=e.data.get("text") or f"{e.data.get('stars')} Stars",
                )
                for e in requests
            ],
            events=dict(
                (
                    await db.execute(
                        select(Event.kind, func.count()).group_by(Event.kind)
                    )
                ).all()
            ),
        )


class GptSwitch(BaseModel):
    paused: StrictBool


@app.put("/api/admin/gpt")
async def pause_gpt(change: GptSwitch, uid=Depends(admin)):
    async with Session.begin() as db:
        await account(db, uid)
        budget = await db.get(Item, "gpt_budget", with_for_update=True)
        budget.data = {**budget.data, "paused": change.paused}
        db.add(Event(uid=uid, kind="gpt_switch", data=change.model_dump()))
    return True


@app.put("/api/admin/{name}")
async def edit(name: str, data: dict, uid=Depends(admin)):
    async with Session.begin() as db:
        await account(db, uid)
        if name == "questions":
            if not data or not all(
                k.strip()
                and len(k) <= 100
                and isinstance(v, list)
                and v
                and all(
                    isinstance(s, str) and s.strip() == s and 0 < len(s) <= 500
                    for s in v
                )
                and len(v) == len(set(v))
                for k, v in data.items()
            ):
                raise HTTPException(
                    422, "Проверьте категории, пустые вопросы и повторы"
                )
        elif name == "plans":
            if set(data) != set((await db.get(Item, name)).data) or not all(
                isinstance(v, dict)
                and all(
                    type(v.get(k)) is int and 0 <= v[k] <= 1000000
                    for k in ["limit", "rub"]
                )
                and type(v.get("gpt_limit")) is int
                and 0 <= v["gpt_limit"] <= (0 if plan == "FREE" else 100)
                for plan, v in data.items()
            ):
                raise HTTPException(
                    422,
                    "Цены и лимиты должны быть целыми. Лимит GPT: 0–100, для FREE — 0.",
                )
        else:
            raise HTTPException(404)
        (await db.get(Item, name)).data = data
        db.add(Event(uid=uid, kind="edit", data={"name": name}))
    return True


@app.post("/api/demo/plan/{plan}")
async def demo_plan(plan: str, uid=Depends(identity)):
    if not local or settings.mode != "test" or uid != 1:
        raise HTTPException(404)
    async with Session.begin() as db:
        if plan not in (await db.get(Item, "plans")).data:
            raise HTTPException(422, "Неизвестный тариф")
        user = await account(db, uid)
        user.plan, user.expires = plan, None
    return True


@app.post("/api/invoice/{plan}")
async def invoice(plan: str, uid=Depends(identity)):
    from bot import make_invoice

    if (
        plan not in settings.stars
        or plan not in PLAN_DAYS
        or settings.mode == "test"
        or local
    ):
        raise HTTPException(403)
    try:
        return await make_invoice(uid, plan)
    except (TelegramAPIError, TimeoutError):
        raise HTTPException(503, "Не удалось открыть счёт. Попробуйте позже.")


app.mount("/", StaticFiles(directory=ROOT / "web/dist", html=True, check_dir=False))
