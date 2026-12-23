"""Optional fictional accounts for an empty, isolated local dashboard."""

import asyncio
from datetime import UTC, datetime, timedelta
from random import Random

from sqlalchemy import select

from models import Event, Session, User, engine, local, settings


async def examples(*, owner=False):
    if (
        not local
        or settings.mode != "test"
        or settings.bot_token
        or settings.ai_key
        or settings.stars
    ):
        raise RuntimeError("Examples require an offline SQLite demo")
    rng = Random(208)
    names = [
        "Анна",
        "Вера",
        "Олег",
        "Алиса",
        "Марина",
        "Артём",
        "София",
        "Лев",
        "Елена",
        "Андрей",
        "Дарья",
        "Саша",
    ]
    tariffs = {"DAY": 15, "BASIC": 100, "PREMIUM": 225, "VIP": 500}
    spreads = [
        "Карта дня",
        "Гороскоп",
        "Совместимость",
        "Нумерология",
        "Три карты",
        "Одна карта",
    ]
    now = datetime.now(UTC)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    events = []
    async with Session.begin() as db:
        if await db.scalar(select(User.id).limit(1)) is not None:
            return
        if owner:
            db.add(
                User(
                    id=1,
                    plan="PREMIUM",
                    profile={
                        "_setup": {"stage": "done"},
                        "name": "Алиса",
                        "focus": "love",
                        "birth": "1994-06-09",
                        "zone": "Europe/Moscow",
                    },
                )
            )
        for i in range(96):
            uid = 700101 + i
            age = rng.randrange(31)
            joined = today - timedelta(days=age)
            plan = "FREE"
            expires = None
            if i % 3 == 0:
                plan = rng.choice(list(tariffs))
                date = joined + timedelta(days=rng.randint(0, age))
                key = f"stars:DEMO-{uid}"
                expires = date + timedelta(days=1 if plan == "DAY" else 30)
                events.append(
                    Event(
                        uid=uid,
                        created=date,
                        kind="payment",
                        key=key,
                        data={
                            "stars": tariffs[plan],
                            "plan": plan,
                            "expires": expires.isoformat(),
                            "currency": "XTR",
                        },
                    )
                )
                if i % 27 == 0:
                    events.append(
                        Event(
                            uid=uid,
                            created=date,
                            kind="refund",
                            key="refund:" + key,
                            data={"stars": tariffs[plan]},
                        )
                    )
                    plan, expires = "FREE", None
            db.add(
                User(
                    id=uid,
                    joined=joined,
                    plan=plan,
                    expires=expires,
                    source="ref_1" if i % 4 == 0 else "",
                    profile={
                        "name": names[i % len(names)],
                        "_username": f"demo_{uid}",
                        "language": "ru" if i % 5 else "en",
                    },
                )
            )
            for d in range(min(age, 9) + 1):
                if d == 0 or rng.random() < 0.53:
                    events.append(
                        Event(
                            uid=uid,
                            created=joined + timedelta(days=d),
                            kind="reading",
                            data={"spread": rng.choice(spreads)},
                        )
                    )
        events.extend(
            [
                Event(
                    uid=700102,
                    created=now,
                    kind="support",
                    data={"text": "Где найти чек и дату окончания тарифа?"},
                ),
                Event(
                    uid=700103,
                    created=now,
                    kind="payment_review",
                    key="stars:DEMO-CHECK",
                    data={"stars": 15, "currency": "XTR"},
                ),
            ]
        )
        await db.flush()
        db.add_all(events)


if __name__ == "__main__":

    async def main():
        await examples(owner=True)
        await engine.dispose()

    asyncio.run(main())
