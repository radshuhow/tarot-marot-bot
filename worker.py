"""One scheduler and a bounded PostgreSQL-backed delivery queue."""

import asyncio
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from redis.asyncio import Redis
from sqlalchemy import exists, func, select
from sqlalchemy.orm import aliased

from models import Event, Session, User, insert, local, settings
from sky import sky


async def schedule(now):
    if not local:
        async with Redis.from_url(settings.redis_url) as redis:
            key = "sky:" + str(now.date())
            if not await redis.exists(key):
                await redis.hset(key, mapping=await asyncio.to_thread(sky, now.date()))
                await redis.expire(key, 172800)
    async with Session.begin() as db:
        rows = await db.stream_scalars(
            select(User)
            .where(User.profile["notifications"].as_boolean().is_(True))
            .execution_options(yield_per=200)
        )
        async for u in rows:
            if not u.profile.get("zone"):
                continue
            user_time = now.astimezone(ZoneInfo(u.profile["zone"]))
            hour = u.profile.get("reminder_hour", 9)
            if user_time.hour != hour:
                continue
            await db.execute(
                insert(Event)
                .values(
                    uid=u.id,
                    key=f"remind:{u.id}:{user_time.date()}",
                    kind="reminder",
                    data={
                        "until": (now + timedelta(hours=1)).timestamp(),
                        "hour": hour,
                        "zone": u.profile["zone"],
                    },
                )
                .on_conflict_do_nothing()
            )


async def deliver(bot, client, *, only_uid=None):
    async with Session.begin() as db:
        done = aliased(Event)
        event = await db.scalar(
            select(Event)
            .where(
                Event.kind.in_(["reminder", "postback"]),
                Event.uid == only_uid if only_uid is not None else True,
                func.coalesce(Event.data["retry_at"].as_float(), 0)
                <= datetime.now(timezone.utc).timestamp(),
                ~exists().where(done.key == "done:" + Event.key),
            )
            .order_by(Event.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if not event:
            return False
        u = await db.get(User, event.uid)
        status = "skipped"
        try:
            if (
                event.kind == "reminder"
                and u.profile.get("notifications")
                and event.data.get("hour", 9) == u.profile.get("reminder_hour", 9)
                and event.data.get("zone", u.profile.get("zone"))
                == u.profile.get("zone")
                and event.data["until"] > datetime.now(timezone.utc).timestamp()
            ):
                day = event.key.rsplit(":", 1)[-1]
                opened = await db.scalar(
                    select(Event.id).filter_by(
                        uid=u.id, kind="reading", key=f"{u.id}:Карта дня:{day}"
                    )
                )
                markup = None
                if settings.app_url.startswith("https://"):
                    markup = InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text="Открыть карту" if opened else "Выбрать карту",
                                    web_app=WebAppInfo(
                                        url=settings.app_url.rstrip("/")
                                        + "/?page=today"
                                    ),
                                )
                            ],
                            [
                                InlineKeyboardButton(
                                    text="Выключить напоминания",
                                    callback_data="reminders:off",
                                )
                            ],
                        ]
                    )
                await bot.send_message(
                    u.id,
                    (
                        "✧ Как прошёл день? Перечитайте свою карту дня."
                        if opened
                        else "✧ Ваша карта дня уже ждёт. Выберите её и найдите одну идею на сегодня."
                    ),
                    reply_markup=markup,
                )
                status = "sent"
            elif event.kind == "postback" and settings.keitaro_url:
                response = await client.get(
                    settings.keitaro_url,
                    params={k: event.data[k] for k in ("subid", "status", "tid")},
                )
                response.raise_for_status()
                status = "sent"
        except (httpx.HTTPError, TelegramAPIError, TimeoutError):
            tries = event.data.get("tries", 0) + 1
            if tries < 5:
                event.data = {
                    **event.data,
                    "tries": tries,
                    "retry_at": datetime.now(timezone.utc).timestamp()
                    + 60 * 2 ** (tries - 1),
                }
                return True
            status = "failed"
        db.add(Event(uid=u.id, key="done:" + event.key, kind=status))
        return True


async def main():
    if settings.mode == "test":
        await schedule(datetime.now(timezone.utc))
        return
    async with Bot(settings.bot_token) as bot, httpx.AsyncClient(timeout=10) as client:
        while True:
            await schedule(datetime.now(timezone.utc))
            for _ in range(100):
                try:
                    if not await deliver(bot, client):
                        break
                except Exception:
                    print(
                        "Delivery failed. Check Telegram and tracker settings.",
                        flush=True,
                    )
                    break
                await asyncio.sleep(0.1)
            await asyncio.sleep(60)


if __name__ == "__main__":
    asyncio.run(main())
