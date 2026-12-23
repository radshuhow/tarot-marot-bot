import asyncio
import secrets
import uuid
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import delete, select

import api
from bot import validate
from models import Event, Session, User, engine
from seed import catalog


def test_catalog():
    assert len(catalog["deck"]) == 78
    assert len(catalog["questions"]) == 9
    assert sum(map(len, catalog["questions"].values())) == 93


def test_stars(monkeypatch):
    monkeypatch.setattr(api.settings, "stars", {"VIP": 300})
    p = SimpleNamespace(currency="XTR", total_amount=300, invoice_payload="42:VIP:300")
    assert validate(42, p) == "VIP"
    assert not validate(43, p)
    p.total_amount = 1
    assert not validate(42, p)


@pytest.mark.asyncio
async def test_flow(monkeypatch):
    uid = -secrets.randbits(52)
    monkeypatch.setattr(api.settings, "mode", "production")
    monkeypatch.setattr(api.settings, "ai_key", "")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=api.app), base_url="http://local"
    ) as c:
        assert (await c.get("/api/me")).status_code == 401
        api.app.dependency_overrides[api.identity] = lambda: uid
        try:
            assert (await c.get("/api/admin")).status_code == 403

            def draw(spread="Три карты", picks=(0, 1, 2), key=None):
                return c.post(
                    "/api/read",
                    json=dict(spread=spread, picks=picks, key=key or str(uuid.uuid4())),
                )

            assert (await draw()).status_code == 422
            monkeypatch.setattr(api.settings, "mode", "test")
            assert (await c.get("/api/me")).json()["left"] == 3
            assert (await draw("Три карты", [1, 1, 2])).status_code == 422
            for old, count in (
                ("Неделя", 7),
                ("Одна карта", 1),
                ("Да или нет", 1),
                ("Отношения", 5),
                ("Пять карт", 5),
                ("Совместимость", 0),
            ):
                assert (await draw(old, list(range(count)))).status_code == 422
            daily = await draw("Карта дня", [0])
            assert (
                daily.is_success
                and daily.json() == (await draw("Карта дня", [1])).json()
            )
            key = str(uuid.uuid4())
            a, b = await asyncio.gather(draw(key=key), draw(key=key))
            assert a.json() == b.json()
            assert sorted(
                r.status_code for r in await asyncio.gather(*[draw() for _ in range(4)])
            ) == [200, 200, 402, 402]
            assert (await c.get("/api/me")).json()["left"] == 0
        finally:
            api.app.dependency_overrides.clear()
            async with Session.begin() as db:
                await db.execute(delete(Event).where(Event.uid == uid))
                await db.execute(delete(User).where(User.id == uid))
            await engine.dispose()


def test_calculations():
    from datetime import date

    from sky import calculate, sky

    day = date(2024, 4, 8)
    assert float(sky(day)["Освещённость Луны"][:-1]) < 1
    assert (
        calculate({"birth": "1990-01-01"}, day, "Нумерология", None)["Жизненный путь"]
        == 3
    )


@pytest.mark.asyncio
async def test_payment_and_referral(monkeypatch):
    from unittest.mock import AsyncMock

    from sqlalchemy import func

    from bot import paid

    parent = secrets.randbelow(10**17) + 10**17
    child = -parent
    monkeypatch.setattr(api.settings, "stars", {"VIP": 300})
    monkeypatch.setattr(api.settings, "keitaro_url", "")
    async with Session.begin() as db:
        db.add(User(id=parent))
    try:
        async with Session.begin() as db:
            db.add(User(id=child, source=f"ref_{parent}"))
        p = SimpleNamespace(
            total_amount=300,
            currency="XTR",
            invoice_payload=f"{child}:VIP:300",
            telegram_payment_charge_id=str(uuid.uuid4()),
        )
        m = SimpleNamespace(
            successful_payment=p,
            from_user=SimpleNamespace(id=child),
            answer=AsyncMock(),
        )
        await asyncio.gather(paid(m), paid(m))
        m.answer.assert_awaited_once()
        async with Session() as db:
            assert (await db.get(User, parent)).bonus == 5
            assert (await db.get(User, child)).plan == "VIP"
            assert (
                await db.scalar(
                    select(func.count())
                    .select_from(Event)
                    .filter_by(uid=child, kind="payment")
                )
                == 1
            )
    finally:
        async with Session.begin() as db:
            await db.execute(delete(Event).where(Event.uid.in_([parent, child])))
            await db.execute(delete(User).where(User.id.in_([parent, child])))
        await engine.dispose()


@pytest.mark.asyncio
async def test_local_queue(monkeypatch):
    from unittest.mock import AsyncMock

    from worker import deliver

    uid = -secrets.randbits(52)
    key = str(uuid.uuid4())
    monkeypatch.setattr(api.settings, "keitaro_url", "https://example.invalid")
    client = AsyncMock()
    client.get.side_effect = httpx.ConnectError("offline")
    bot = AsyncMock()
    async with Session.begin() as db:
        await api.account(db, uid)
        db.add(
            Event(
                uid=uid,
                kind="postback",
                key=key,
                data=dict(subid="a", status="lead", tid=key),
            )
        )
        db.add(Event(uid=uid, kind="reminder", key=key + "b", data=dict(until=0)))
    try:
        assert await deliver(bot, client, only_uid=uid)
        assert await deliver(bot, client, only_uid=uid)
        client.get.assert_awaited_once()
        bot.send_message.assert_not_awaited()
        async with Session() as db:
            assert (await db.scalar(select(Event).filter_by(key=key))).data[
                "tries"
            ] == 1
            assert (
                await db.scalar(select(Event).filter_by(key="done:" + key + "b"))
            ).kind == "skipped"
    finally:
        async with Session.begin() as db:
            await db.execute(delete(Event).where(Event.uid == uid))
            await db.execute(delete(User).where(User.id == uid))
        await engine.dispose()
