from sky import calculate
from rewards import reward
import time, secrets, random
from datetime import datetime, timezone, date, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from fastapi import FastAPI, HTTPException, Depends, Header
from fastapi.staticfiles import StaticFiles
from aiogram.utils.web_app import safe_parse_webapp_init_data
from pydantic import BaseModel, Field
from redis.asyncio import Redis
from sqlalchemy import select, func
from sqlalchemy.dialects.postgresql import insert
from models import Session, settings, Item, User, Event
from gateway import interpret

app = FastAPI()
cache = Redis.from_url(settings.redis_url)


async def identity(authorization: str = Header("")):
    if settings.mode == "test":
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
        except Exception:
            raise HTTPException(401, "Откройте приложение заново в Telegram")
    key = f"rate:{uid}:{int(time.time() / 60)}"
    if await cache.incr(key) > 90:
        raise HTTPException(429, "Слишком много запросов")
    await cache.expire(key, 65)
    return uid


async def account(db, uid):
    await db.execute(insert(User).values(id=uid).on_conflict_do_nothing())
    u = await db.get(User, uid, with_for_update=True)
    if u.expires and u.expires <= datetime.now(timezone.utc):
        u.plan = "FREE"
    return u


def period(u):
    now = datetime.now(ZoneInfo(u.profile.get("zone", "UTC")))
    return now.strftime("%Y-%m" if u.plan == "FREE" else "%Y-%m-%d")


async def available(db, u):
    cap = (await db.get(Item, "plans")).data[u.plan]["limit"]
    spent = await db.scalar(
        select(func.count())
        .select_from(Event)
        .filter_by(uid=u.id, kind="debit")
        .where(
            Event.data["period"].as_string() == period(u),
            Event.data["fund"].as_string() == "plan",
        )
    )
    return max(0, cap - spent)


@app.get("/api/health")
async def health():
    async with Session() as db:
        return {
            "ready": await cache.ping()
            and await db.scalar(select(func.count()).select_from(Item)) == 4
        }


@app.get("/api/me")
async def me(uid=Depends(identity)):
    async with Session.begin() as db:
        u = await account(db, uid)
        history = await db.scalars(
            select(Event)
            .filter_by(uid=uid, kind="reading")
            .order_by(Event.id.desc())
            .limit(3 if u.plan == "FREE" else 100)
        )
        return dict(
            brand=settings.brand,
            invite=f"https://t.me/{settings.bot_name}?start=ref_{uid}"
            if settings.bot_name
            else "",
            test=settings.mode == "test",
            admin=uid in settings.admin_ids,
            profile=u.profile,
            plan=u.plan,
            left=await available(db, u) + u.bonus + u.purchased,
            history=[dict(**e.data, date=e.created, reading_id=e.id) for e in history],
            stars=settings.stars,
            **{
                i.name: i.data
                for i in await db.scalars(select(Item))
                if i.name != "deck"
            },
        )


class Profile(BaseModel):
    name: str = Field(max_length=64)
    gender: str = ""
    status: str = ""
    birth: date | None = None
    zone: str = "UTC"
    language: str = "ru"
    notifications: bool = False


@app.put("/api/me")
async def profile(p: Profile, uid=Depends(identity)):
    try:
        ZoneInfo(p.zone)
    except (ValueError, ZoneInfoNotFoundError):
        raise HTTPException(422, "Часовой пояс")
    async with Session.begin() as db:
        u = await account(db, uid)
        if u.profile.get("zone", p.zone) != p.zone:
            raise HTTPException(409, "Часовой пояс уже задан")
        u.profile = p.model_dump(mode="json")
    return True


class Draw(BaseModel):
    key: UUID
    spread: str
    question: str = Field(default="", max_length=500)
    picks: list[int]
    partner: date | None = None


@app.post("/api/read")
async def draw(d: Draw, uid=Depends(identity)):
    async with Session.begin() as db:
        u = await account(db, uid)
        cat = {i.name: i.data for i in await db.scalars(select(Item))}
        daily = d.spread in ("Карта дня", "Гороскоп")
        today = datetime.now(ZoneInfo(u.profile.get("zone", "UTC"))).date()
        key = f"{uid}:{d.spread}:{today}" if daily else f"{uid}:{d.key}"
        old = await db.scalar(select(Event).filter_by(key=key))
        if old:
            for card in old.data.get("cards", []):
                card.setdefault("id", list(cat["deck"]).index(card["name"]))
            return dict(old.data, reading_id=old.id)
        positions = cat["spreads"].get(d.spread)
        if (
            positions is None
            or len(positions) != len(d.picks)
            or len(set(d.picks)) != len(d.picks)
            or any(i not in range(78) for i in d.picks)
        ):
            raise HTTPException(422, "Выберите карты")
        if (
            u.plan in ("FREE", "BASIC")
            and not daily
            and d.spread not in ("Одна карта", "Три карты", "Да или нет")
        ):
            raise HTTPException(403, "Нужен Premium")
        if (
            d.question
            and u.plan != "VIP"
            and not any(d.question in qs for qs in cat["questions"].values())
        ):
            raise HTTPException(403, "Свой вопрос доступен на VIP")
        fund = "daily"
        if not daily:
            if await available(db, u):
                fund = "plan"
            elif u.bonus:
                fund = "bonus"
                u.bonus -= 1
            elif u.purchased:
                fund = "purchased"
                u.purchased -= 1
            else:
                raise HTTPException(402, "Лимит исчерпан")
        deck = list(cat["deck"].items())
        random.Random(secrets.randbits(256)).shuffle(deck)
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
                id=list(cat["deck"]).index(deck[i][0]),
                position=p,
                name=deck[i][0],
                theme=deck[i][1],
                reversed=bool(secrets.randbits(1)),
            )
            for p, i in zip(positions, d.picks)
        ]
        if d.spread in ("Совместимость", "Нумерология") and not u.profile.get("birth"):
            raise HTTPException(422, "Укажите дату рождения в профиле")
        if d.spread == "Совместимость" and not d.partner:
            raise HTTPException(422, "Нужна дата рождения партнёра")
        result = dict(
            facts=calculate(u.profile, today, d.spread, d.partner),
            question=d.question,
            spread=d.spread,
            cards=cards,
            partner=str(d.partner or ""),
            day=str(today),
        )
        try:
            result["answer"] = await interpret(u.profile, result)
        except RuntimeError:
            raise HTTPException(503, "Генерация недоступна. Запрос не списан")
        db.add(Event(uid=uid, kind="reading", key=key, data=result))
        if not daily:
            db.add(
                Event(
                    uid=uid,
                    kind="debit",
                    data=dict(period=period(u), fund=fund, reading=key),
                )
            )
        await reward(db, u, "activation")
        return dict(
            result, reading_id=(await db.scalar(select(Event.id).filter_by(key=key)))
        )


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
            .on_conflict_do_nothing()
        )
    return True


@app.get("/api/saved")
async def saved(uid=Depends(identity)):
    async with Session() as db:
        return [
            e.data
            for e in await db.scalars(
                select(Event)
                .filter_by(uid=uid, kind="favorite")
                .order_by(Event.id.desc())
            )
        ]


@app.post("/api/bonus")
async def bonus(uid=Depends(identity)):
    async with Session.begin() as db:
        u = await account(db, uid)
        key = f"bonus:{uid}:{datetime.now(timezone.utc).date()}"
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
        return dict(
            users=await db.scalar(select(func.count()).select_from(User)),
            events=dict(
                (
                    await db.execute(
                        select(Event.kind, func.count()).group_by(Event.kind)
                    )
                ).all()
            ),
        )


@app.put("/api/admin/{name}")
async def edit(name: str, data: dict, uid=Depends(admin)):
    async with Session.begin() as db:
        if name == "questions":
            if not all(
                isinstance(v, list) and all(isinstance(s, str) for s in v)
                for v in data.values()
            ):
                raise HTTPException(422)
        elif name == "plans":
            if set(data) != set((await db.get(Item, name)).data) or not all(
                isinstance(v, dict)
                and all(type(v.get(k)) == int and v[k] >= 0 for k in ["limit", "rub"])
                for v in data.values()
            ):
                raise HTTPException(422)
        else:
            raise HTTPException(404)
        (await db.get(Item, name)).data = data
        db.add(Event(uid=uid, kind="edit", data={"name": name}))
    return True


@app.post("/api/invoice/{plan}")
async def invoice(plan: str, uid=Depends(identity)):
    from bot import make_invoice

    if (
        plan not in settings.stars
        or plan not in ("BASIC", "PREMIUM", "VIP")
        or settings.mode == "test"
    ):
        raise HTTPException(403)
    return await make_invoice(uid, plan)


app.mount("/", StaticFiles(directory="web/dist", html=True, check_dir=False))
