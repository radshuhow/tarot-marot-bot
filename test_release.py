import asyncio
import json
import secrets
import time
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import select

import api
import bot
import gateway
import worker
from catalog import ROOT, catalog, deck
from models import Event, Session, User, engine
from readings import BOOK, QUESTIONS, from_book


@pytest_asyncio.fixture
async def client(monkeypatch):
    uid = -secrets.randbits(52)
    monkeypatch.setitem(api.app.dependency_overrides, api.identity, lambda: uid)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=api.app), base_url="http://local"
    ) as c:
        yield c, uid
    await engine.dispose()


def draw(spread="Карта дня", picks=(0,), question="", **values):
    return {
        "key": str(uuid4()),
        "spread": spread,
        "picks": picks,
        "question": question,
        **values,
    }


@pytest.mark.asyncio
async def test_quoted_price_renewal_and_refund(client, monkeypatch):
    _, uid = client
    monkeypatch.setattr(api.settings, "stars", {"VIP": 300})

    async def purchase():
        key = f"invoice:{uuid4()}"
        async with Session.begin() as db:
            await api.account(db, uid)
            db.add(
                Event(
                    uid=uid,
                    kind="invoice",
                    key=key,
                    data={
                        "plan": "VIP",
                        "stars": 300,
                        "until": time.time() + 120,
                    },
                )
            )
        p = SimpleNamespace(
            currency="XTR",
            total_amount=300,
            invoice_payload=key,
            telegram_payment_charge_id=str(uuid4()),
        )
        user = SimpleNamespace(id=uid)
        q = SimpleNamespace(**vars(p), from_user=user, id="one", answer=AsyncMock())
        await bot.checkout(q)
        q.answer.assert_awaited_once_with(ok=True, error_message=None)
        q.id = "two"
        await bot.checkout(q)
        assert not q.answer.await_args.kwargs["ok"]
        m = SimpleNamespace(
            successful_payment=p,
            from_user=user,
            answer=AsyncMock(),
            chat=user,
            refunded_payment=p,
        )
        api.settings.stars["VIP"] = 500
        await bot.paid(m)
        await bot.paid(m)
        m.answer.assert_awaited_once_with("Активирован VIP")
        api.settings.stars["VIP"] = 300
        async with Session() as db:
            return m, (await db.get(User, uid)).expires

    first, expiry = await purchase()
    second, extended = await purchase()
    assert extended - expiry == timedelta(days=30)
    await bot.refunded(second)
    await bot.refunded(second)
    async with Session() as db:
        assert (await db.get(User, uid)).expires == expiry
    await bot.refunded(first)
    async with Session() as db:
        assert (await db.get(User, uid)).plan == "FREE"


@pytest.mark.asyncio
async def test_provider_fallback_and_data_minimization(monkeypatch):
    calls = []

    def provider(request):
        data = json.loads(request.content)
        calls.append(data["model"])
        payload = json.loads(data["messages"][1]["content"])
        assert set(payload) == {
            "spread",
            "question",
            "cards",
            "day",
            "facts",
            "language",
        }
        if len(calls) == 1:
            return httpx.Response(503)
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "Ответ"}}]}
        )

    transport = httpx.MockTransport(provider)
    factory = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kwargs: factory(transport=transport, **kwargs)
    )
    for key, value in {
        "mode": "production",
        "ai_key": "mock",
        "ai_url": "https://test.invalid",
        "ai_model": "first",
        "fallback_model": "second",
    }.items():
        monkeypatch.setattr(api.settings, key, value)
    reading = {
        "spread": "Совместимость",
        "day": "2026-01-01",
        "partner": "1991-07-05",
        "facts": {},
        "cards": [],
        "question": "",
    }
    assert (
        await gateway.interpret({"name": "Гость", "birth": "2000-05-10"}, reading)
        == "Ответ"
    )
    assert calls == ["first", "second"]


def test_all_editorial_entries_are_reachable():
    assert BOOK["daily"].keys() == deck.keys()
    assert len(QUESTIONS) == 39
    assert sum(len(q["pairs"]) for q in QUESTIONS.values()) == 201
    assert QUESTIONS.keys() <= {
        q for group in catalog["questions"].values() for q in group
    }
    for i, name in enumerate(deck):
        assert name in (ROOT / "web/public/cards" / f"{i}.svg").read_text(
            encoding="utf-8"
        )
    for q, values in QUESTIONS.items():
        assert values["cards"].keys() == deck.keys()
        for name, (keywords, text) in values["cards"].items():
            r = {"spread": "Одна карта", "question": q, "cards": [{"name": name}]}
            assert from_book(r) and r["cards"][0]["theme"] == keywords
            assert r["sections"][0]["text"] == text
        for pair, (_, text) in values["pairs"].items():
            cards = [
                {"name": name, "position": "A"} for name in reversed(pair.split(" + "))
            ]
            r = {"spread": "Три карты", "question": q, "cards": cards}
            assert from_book(r) and text in r["answer"]
    assert (
        "Хочет ли он вернуться?"
        in QUESTIONS["Хочет ли он вернуться?"]["cards"]["Шут"][1]
    )
    assert "сожаление" in QUESTIONS["Жалеет ли он о расставании?"]["cards"]["Шут"][1]


@pytest.mark.asyncio
async def test_day_reopen_repetition_and_zone(client, monkeypatch):
    c, uid = client
    current = date(2026, 1, 1)
    monkeypatch.setattr(api, "today_for", lambda u: current)
    first, repeat = await asyncio.gather(
        *[c.post("/api/read", json=draw()) for _ in range(2)]
    )
    assert first.json() == repeat.json()
    data = first.json()
    card = data["cards"][0]["name"]
    assert [part["text"] for part in data["sections"]] == BOOK["daily"][card]
    assert (await c.put("/api/me", json={"zone": "Asia/Tokyo"})).status_code == 409
    assert (await c.get("/api/me")).json()["daily"]["Карта дня"] == data
    async with Session.begin() as db:
        for i, name in enumerate(n for n in deck if n != card):
            if i == 29:
                break
            db.add(
                Event(
                    uid=uid,
                    kind="reading",
                    data={"spread": "Карта дня", "cards": [{"name": name}]},
                )
            )
    current += timedelta(days=1)
    monkeypatch.setattr(secrets.SystemRandom, "shuffle", lambda self, seq: None)
    next_day = (await c.post("/api/read", json=draw())).json()
    assert next_day["cards"][0]["name"] not in {card, *list(deck)[:29]}
    assert (await c.get("/api/me")).json()["left"] == 3


@pytest.mark.asyncio
async def test_book_overrides_ai_and_favorites_are_private(client, monkeypatch):
    c, uid = client
    monkeypatch.setattr(api.settings, "mode", "production")
    monkeypatch.setattr(api.settings, "ai_key", "mock")
    gateway = AsyncMock(side_effect=AssertionError("Unexpected AI request"))
    monkeypatch.setattr(api, "interpret", gateway)
    question = "Что человек чувствует ко мне?"
    payload = draw("Три карты", [2, 5, 8], question)
    r = (await c.post("/api/read", json=payload)).json()
    assert r["source"] == "book" and len(r["cards"]) == 3
    for card in r["cards"]:
        assert QUESTIONS[question]["cards"][card["name"]][1] in r["answer"]
        assert not card["reversed"]
    rid = r["reading_id"]
    assert (await c.post(f"/api/save/{rid}")).is_success
    assert (await c.post(f"/api/save/{rid}")).is_success
    assert (await c.get("/api/saved")).json() == [r]
    with monkeypatch.context() as other:
        other.setitem(api.app.dependency_overrides, api.identity, lambda: uid - 1)
        assert (await c.post(f"/api/save/{rid}")).status_code == 404
        assert (await c.get("/api/saved")).json() == []
    assert (await c.delete(f"/api/save/{rid}")).is_success
    assert not (await c.get("/api/saved")).json()
    assert (await c.post("/api/read", json=payload)).json() == r
    assert (await c.get("/api/me")).json()["left"] == 2


@pytest.mark.asyncio
async def test_ai_hold_failure_retry_and_concurrency(client, monkeypatch):
    c, uid = client
    monkeypatch.setattr(api.settings, "mode", "production")
    monkeypatch.setattr(api.settings, "ai_key", "mock")
    async with Session.begin() as db:
        db.add(User(id=uid, plan="BASIC"))
    payload = draw("Одна карта", [1], "Что меня ждёт в ближайший месяц?")
    started, finish = asyncio.Event(), asyncio.Event()

    async def delayed(*args):
        started.set()
        await finish.wait()
        raise RuntimeError

    monkeypatch.setattr(api, "interpret", delayed)
    assert (await c.post("/api/read", json=payload)).status_code == 422
    payload["consent"] = True
    task = asyncio.create_task(c.post("/api/read", json=payload))
    await asyncio.wait_for(started.wait(), 3)
    try:
        assert (await asyncio.wait_for(c.get("/api/me"), 3)).json()["left"] == 0
        assert (await c.post("/api/read", json=payload)).status_code == 409
        assert (
            await c.post("/api/read", json={**payload, "key": str(uuid4())})
        ).status_code == 402
    finally:
        finish.set()
    assert (await task).status_code == 503
    assert (await c.get("/api/me")).json()["left"] == 1
    monkeypatch.setattr(api, "interpret", AsyncMock(return_value="Готово"))
    assert (await c.post("/api/read", json=payload)).json()["answer"] == "Готово"
    assert (await c.get("/api/me")).json()["left"] == 0
    async with Session() as db:
        debits = await db.scalars(select(Event).filter_by(uid=uid, kind="debit"))
        assert len(debits.all()) == 1


@pytest.mark.asyncio
async def test_profile_bonus_and_access(client):
    c, _ = client
    assert (await c.get("/api/me", headers={"X-Timezone": "Europe/Moscow"})).json()[
        "profile"
    ]["zone"] == "Europe/Moscow"
    assert (
        await c.put("/api/me", json={"birth": "2100-01-01", "zone": "Europe/Moscow"})
    ).status_code == 422
    assert (
        await c.post("/api/read", json=draw("Одна карта", [1], "Свой вопрос"))
    ).status_code == 403
    assert (await c.post("/api/read", json=draw("Нумерология", []))).status_code == 403
    assert (
        await c.post("/api/read", json=draw("Карта дня", [True]))
    ).status_code == 422
    claims = await asyncio.gather(c.post("/api/bonus"), c.post("/api/bonus"))
    assert sorted(r.status_code for r in claims) == [200, 409]
    data = (await c.get("/api/me")).json()
    assert data["left"] == 4 and data["bonus_claimed"]
    assert (await c.put("/api/admin/questions", json={})).status_code == 403


@pytest.mark.asyncio
async def test_first_start_and_admin_support(client, monkeypatch):
    c, uid = client
    monkeypatch.setattr(api.settings, "app_url", "https://example.invalid")
    m = SimpleNamespace(
        text="/start first",
        from_user=SimpleNamespace(id=uid, first_name="Анна", language_code="ru"),
        answer=AsyncMock(),
    )
    await bot.welcome(m)
    assert (await c.get("/api/me")).json()["profile"]["name"] == "Анна"
    assert (
        await c.put("/api/me", json={"name": "Аня", "zone": "Asia/Tbilisi"})
    ).is_success
    m.text = "/start another"
    await bot.welcome(m)
    async with Session() as db:
        u = await db.get(User, uid)
        assert u.source == "first" and u.profile["name"] == "Аня"
    m.text = "/paysupport Нужна проверка"
    await bot.support(m)
    assert (await c.get("/api/admin")).status_code == 403
    monkeypatch.setattr(api.settings, "admin_ids", [uid])
    stats = (await c.get("/api/admin")).json()
    assert any(
        r["uid"] == uid and r["text"] == "Нужна проверка" for r in stats["requests"]
    )
    assert (
        await c.put("/api/admin/questions", json={"Пример": [""]})
    ).status_code == 422


@pytest.mark.asyncio
async def test_reminder_once_in_local_time(client, monkeypatch):
    c, uid = client
    monkeypatch.setattr(worker, "local", True)
    profile = {"zone": "Asia/Tbilisi", "notifications": True}
    assert (await c.put("/api/me", json=profile)).is_success
    morning = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=5, minute=0)
    await worker.schedule(morning)
    await worker.schedule(morning + timedelta(minutes=25))
    bot_mock = AsyncMock()
    assert await worker.deliver(bot_mock, AsyncMock(), only_uid=uid)
    assert not await worker.deliver(bot_mock, AsyncMock(), only_uid=uid)
    bot_mock.send_message.assert_awaited_once()
    assert (await c.put("/api/me", json={**profile, "notifications": False})).is_success
