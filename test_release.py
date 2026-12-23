import asyncio
import json
import secrets
import time
from datetime import date, datetime, timedelta, timezone
from itertools import product
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
import pytest_asyncio
from aiogram import Bot
from aiogram.types import Update
from sqlalchemy import select

import api
import bot
import gateway
import worker
from catalog import ROOT, catalog, deck
from models import Event, Session, User, engine
from personal import ZODIAC, portrait
from readings import BOOK, QUESTIONS, from_book, offline
from sky import calculate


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
async def test_provider_single_attempt_and_data_minimization(monkeypatch):
    calls = []

    def provider(request):
        data = json.loads(request.content)
        calls.append(data["model"])
        assert request.url == "https://api.openai.com/v1/chat/completions"
        assert not data["store"] and data["max_completion_tokens"] <= 480
        assert data["reasoning_effort"] == "none"
        assert data["response_format"]["json_schema"]["strict"] is True
        payload = json.loads(data["messages"][1]["content"])
        assert set(payload) == {
            "spread",
            "question",
            "cards",
            "day",
            "facts",
            "language",
        }
        assert payload["facts"] == {"Знак": "Телец"}
        assert "Гость" not in str(payload) and "1991" not in str(payload)
        if len(calls) == 1:
            return httpx.Response(503)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": '{"insight":"Ответ","why":"Символы","action":"Шаг"}'
                        },
                    }
                ],
                "usage": {"prompt_tokens": 420, "completion_tokens": 110},
            },
        )

    transport = httpx.MockTransport(provider)
    factory = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kwargs: factory(transport=transport, **kwargs)
    )
    monkeypatch.setattr(gateway, "local", False)
    for key, value in {
        "mode": "production",
        "ai_key": "mock",
        "fallback_model": "second",
    }.items():
        monkeypatch.setattr(api.settings, key, value)
    reading = {
        "spread": "Совместимость",
        "day": "2026-01-01",
        "partner": "1991-07-05",
        "facts": {"Знак": "Телец", "birth": "1991-07-05"},
        "cards": [],
        "question": "",
    }
    body = gateway.prepare(
        {"name": "Гость", "birth": "2000-05-10"}, reading, "synthesis"
    )
    assert (await gateway.interpret(body)).error == "http_503"
    assert calls == ["gpt-6-luna"]
    result = await gateway.interpret(body)
    assert result.answer.insight == "Ответ" and result.tokens == (420, 110)
    assert calls == ["gpt-6-luna"] * 2
    monkeypatch.setattr(api.settings, "ai_url", "https://test.invalid")
    assert (await gateway.interpret(body)).error == "disabled"
    assert len(calls) == 2


def test_two_dates_choose_a_dialogue_and_signs_add_a_way_to_continue():
    today = date(2026, 12, 23)
    facts = calculate(
        {"birth": "1994-06-09"}, today, "Совместимость", date(1994, 1, 13)
    )
    assert facts == {
        "Жизненный путь": 2,
        "Путь партнёра": 1,
        "Знак": "Близнецы",
        "Знак партнёра": "Козерог",
    }

    def match(**values):
        result = {"spread": "Совместимость", "facts": {**facts, **values}}
        offline(result)
        return result

    pair = match()
    assert "Столик" in pair["answer"]
    reverse = match(
        **calculate({"birth": "1994-01-13"}, today, "Совместимость", date(1994, 6, 9))
    )
    assert pair["guide"]["voices"] == reverse["guide"]["voices"][::-1]
    assert pair["sections"] == reverse["sections"]
    openings = set()
    for a, b in product(range(1, 10), repeat=2):
        r = match(**{"Жизненный путь": a, "Путь партнёра": b})
        parts = {s["kind"]: s["text"] for s in r["sections"]}
        assert all(parts[k] for k in ("lead", "example", "step", "repair"))
        assert parts["phrase"] in r["guide"]["followup"]
        assert len(r["guide"]["followup"]) <= 240
        openings.add(parts["phrase"])
    assert len(openings) == 45
    continuations = set()
    for a, b in product(ZODIAC, repeat=2):
        r = match(**{"Знак": a, "Знак партнёра": b})
        continuations.add(
            next(s["text"] for s in r["sections"] if s["kind"] == "repair")
        )
    assert len(continuations) == 10


@pytest.mark.asyncio
async def test_historical_compatibility_keeps_original_without_exposing_birth(client):
    c, uid = client
    old = {
        "spread": "Совместимость",
        "source": "local",
        "facts": calculate(
            {"birth": "1994-06-09"},
            date(2026, 1, 9),
            "Совместимость",
            date(1994, 1, 13),
        ),
        "partner": "1994-01-13",
        "day": "2026-01-09",
        "cards": [],
        "question": "",
        "answer": "Первоначальный совет",
        "sections": [{"title": "Общий ритм", "text": "Первоначальный совет"}],
    }
    async with Session.begin() as db:
        await api.account(db, uid)
        row = Event(uid=uid, kind="reading", data=old)
        db.add(row)
    await c.post(f"/api/save/{row.id}")
    await c.put(f"/api/notes/{row.id}", json={"text": "Наш план", "version": 0})
    me = (await c.get("/api/me")).json()
    for r in (
        me["history"][0],
        (await c.get("/api/saved")).json()[0],
        (await c.get("/api/notes")).json()[0],
    ):
        assert r["original"] == old["answer"] and "Столик" in r["answer"]
        assert old["partner"] not in str(r)
    assert me["left"] == 3
    async with Session() as db:
        assert (await db.get(Event, row.id)).data == old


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
    monkeypatch.setattr(gateway, "local", False)
    monkeypatch.setattr(
        gateway,
        "interpret",
        AsyncMock(side_effect=AssertionError("Unexpected AI request")),
    )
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
    monkeypatch.setattr(gateway, "local", False)
    monkeypatch.setattr(api.settings, "stars", {"UNLIMITED": 2500})
    invoice = f"invoice:{uuid4()}"
    async with Session.begin() as db:
        await api.account(db, uid)
        db.add(
            Event(
                uid=uid,
                kind="invoice",
                key=invoice,
                data={"stars": 2500, "plan": "UNLIMITED", "checkout": uuid4().hex},
            )
        )
    p = SimpleNamespace(
        currency="XTR",
        total_amount=2500,
        invoice_payload=invoice,
        telegram_payment_charge_id=str(uuid4()),
    )
    await bot.paid(
        SimpleNamespace(
            from_user=SimpleNamespace(id=uid), successful_payment=p, answer=AsyncMock()
        )
    )
    payload = draw("Три карты", [1, 2, 3], "Как мне подготовиться к переезду?")
    started, finish = asyncio.Event(), asyncio.Event()

    async def delayed(*args):
        started.set()
        await finish.wait()
        raise RuntimeError

    monkeypatch.setattr(gateway, "interpret", delayed)
    assert (await c.post("/api/read", json=payload)).status_code == 422
    payload["consent"] = True
    task = asyncio.create_task(c.post("/api/read", json=payload))
    await asyncio.wait_for(started.wait(), 3)
    try:
        account = (await asyncio.wait_for(c.get("/api/me"), 3)).json()
        assert (
            account["unlimited"]
            and account["gpt"]["left"] == 9
            and account["gpt"]["busy"]
        )
        assert (await c.post("/api/read", json=payload)).status_code == 409
        assert (
            await c.post("/api/read", json={**payload, "key": str(uuid4())})
        ).status_code == 409
    finally:
        finish.set()
    assert (await task).status_code == 503
    assert (await c.get("/api/me")).json()["gpt"]["left"] == 10
    provider = AsyncMock(
        return_value=gateway.Completion(
            gateway.Answer(insight="Готово", why="Связь", action="Шаг"), (400, 150)
        )
    )
    monkeypatch.setattr(gateway, "interpret", provider)
    first = (await c.post("/api/read", json=payload)).json()
    assert first["sections"][0]["text"] == "Готово"
    assert (await c.post("/api/read", json=payload)).json() == first
    provider.assert_awaited_once()
    assert (await c.get("/api/me")).json()["gpt"]["left"] == 9
    async with Session() as db:
        debits = await db.scalars(select(Event).filter_by(uid=uid, kind="gpt_use"))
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
        await c.post("/api/read", json=draw("Три карты", [1, 2, 3], "Свой вопрос"))
    ).status_code == 403
    assert (await c.post("/api/read", json=draw("Нумерология", []))).status_code == 422
    assert (
        await c.post("/api/read", json=draw("Карта дня", [True]))
    ).status_code == 422
    assert (await c.post("/api/bonus")).status_code in (404, 405)
    data = (await c.get("/api/me")).json()
    assert data["left"] == 3 and "bonus_claimed" not in data
    assert (await c.put("/api/admin/questions", json={})).status_code == 403


@pytest.mark.asyncio
async def test_first_start_and_admin_support(client, monkeypatch):
    c, uid = client
    monkeypatch.setattr(api.settings, "app_url", "https://example.invalid")
    m = SimpleNamespace(
        text="/start first",
        from_user=SimpleNamespace(id=uid, first_name="Анна", language_code="ru"),
        answer=AsyncMock(),
        answer_photo=AsyncMock(return_value=None),
    )
    await bot.welcome(m)
    m.answer_photo.assert_awaited_once()
    assert (await c.get("/api/me")).json()["profile"]["name"] == "Анна"
    assert (
        await c.put("/api/me", json={"name": "Аня", "zone": "Asia/Tbilisi"})
    ).is_success
    m.text = "/start another"
    await bot.welcome(m)
    home = m.answer.await_args
    assert all(
        t not in home.args[0]
        for t in ("GPT", "Бонус дня", "/profile", "Карты помогают")
    )
    rows = home.kwargs["reply_markup"].inline_keyboard
    assert len(rows) == len(rows[0]) == 1 and "Открыть" in rows[0][0].text
    async with Session() as db:
        u = await db.get(User, uid)
        assert u.source == "first" and u.profile["name"] == "Аня"
    m.text = "/paysupport"
    await bot.support(m)
    help_message = m.answer.await_args
    assert "/" not in help_message.args[0]
    button = help_message.kwargs["reply_markup"].inline_keyboard[0][0]
    assert button.web_app.url == "https://example.invalid/?page=support"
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
    monkeypatch.setattr(worker.settings, "app_url", "https://example.invalid")
    profile = {"zone": "Asia/Tbilisi", "notifications": True}
    assert (await c.put("/api/me", json=profile)).is_success
    morning = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=5, minute=0)
    await worker.schedule(morning)
    await worker.schedule(morning + timedelta(minutes=25))
    bot_mock = AsyncMock()
    assert await worker.deliver(bot_mock, AsyncMock(), only_uid=uid)
    assert not await worker.deliver(bot_mock, AsyncMock(), only_uid=uid)
    bot_mock.send_message.assert_awaited_once()
    reminder = bot_mock.send_message.await_args
    assert "/" not in reminder.args[1]
    off = reminder.kwargs["reply_markup"].inline_keyboard[1][0]
    assert off.text == "Выключить напоминания" and off.callback_data == "reminders:off"


def test_portrait_recalculates_on_birthday():
    p = {"birth": "2000-03-21"}
    assert portrait(p, date(2026, 3, 20)) == {
        "age": 25,
        "sign": "Овен",
        "element": "Огонь",
    }
    assert portrait(p, date(2026, 3, 21))["age"] == 26


@pytest.mark.asyncio
async def test_journal_is_private_and_edits_never_change_draws(client, monkeypatch):
    c, uid = client
    daily = (await c.post("/api/read", json=draw())).json()
    rid = daily["reading_id"]
    path = f"/api/notes/{rid}"
    data = {"version": 0, "text": "Новая цель"}
    assert (await c.put(path, json=data)).json()["version"] == 1
    assert (await c.put(path, json=data)).status_code == 409
    assert (await c.get("/api/notes")).json() == [dict(daily, note=data["text"])]
    assert (await c.post("/api/read", json=draw())).json() == daily
    assert (await c.post(f"/api/save/{rid}")).is_success
    assert (await c.get("/api/saved")).json() == [daily]
    week = (await c.get("/api/activity")).json()
    assert (
        len(week["days"]) == 7
        and week["days"][daily["day"]] == 1
        and week["unique"] == 1
    )
    assert (await c.get("/api/library")).status_code == 404
    assert BOOK["daily"][daily["cards"][0]["name"]][1] == daily["sections"][1]["text"]
    assert (await c.get("/api/me")).json()["left"] == 3
    with monkeypatch.context() as other:
        other.setitem(api.app.dependency_overrides, api.identity, lambda: uid - 1)
        assert (await c.get(path)).status_code == 404
        assert (await c.put(path, json=data)).status_code == 404
        assert (await c.get("/api/notes")).json() == []
        assert (await c.get("/api/activity")).json()["unique"] == 0
    assert (await c.put(path, json={"text": "", "version": 1})).is_success
    assert not (await c.get("/api/notes")).json()
    assert not (await c.get(path)).json()["text"]


@pytest.mark.asyncio
async def test_reminders_use_custom_hour_and_respect_stop(client, monkeypatch):
    c, uid = client
    monkeypatch.setattr(worker, "local", True)
    now = (datetime.now(timezone.utc) + timedelta(days=2)).replace(hour=5, minute=0)
    data = {"zone": "Asia/Tbilisi", "notifications": True, "reminder_hour": 20}
    assert (await c.put("/api/me", json=data)).is_success
    assert (await c.put("/api/me", json={"reminder_hour": 24})).status_code == 422
    await worker.schedule(now)
    bot_mock = AsyncMock()
    assert not await worker.deliver(bot_mock, AsyncMock(), only_uid=uid)
    await worker.schedule(now.replace(hour=16))
    await bot.stop_reminders(
        SimpleNamespace(from_user=SimpleNamespace(id=uid), answer=AsyncMock())
    )
    assert await worker.deliver(bot_mock, AsyncMock(), only_uid=uid)
    bot_mock.send_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_interview_via_real_dispatcher_and_mini_app(client, monkeypatch):
    c, uid = client
    monkeypatch.setattr(api.settings, "app_url", "https://example.invalid")
    tg = Bot("123456:mock")
    send = AsyncMock(return_value=True)
    monkeypatch.setattr(tg.session, "make_request", send)
    actor = {"id": uid, "first_name": "Анна", "language_code": "ru", "is_bot": False}
    serial = 0

    async def dispatch(text=None, button=None, photo=False):
        nonlocal serial
        serial += 1
        message = {
            "message_id": serial,
            "date": int(time.time()),
            "chat": {"id": uid, "type": "private"},
            "from": actor,
            "text": text or "Вопрос",
        }
        if photo:
            message["photo"] = [
                dict(file_id="demo", file_unique_id="one", width=100, height=100)
            ]
        update = (
            {"message": message}
            if text
            else {
                "callback_query": {
                    "id": str(serial),
                    "from": actor,
                    "chat_instance": "private",
                    "message": message,
                    "data": button,
                }
            }
        )
        await bot.dp.feed_update(
            tg, Update.model_validate({"update_id": serial, **update})
        )
        return send.await_args.args[1]

    def callback(message, title):
        return next(
            b.callback_data
            for row in message.reply_markup.inline_keyboard
            for b in row
            if title in b.text
        )

    first = await dispatch("/start source")
    assert "AI" not in first.caption and "GPT" not in first.caption
    start = callback(first, "Начать анкету")
    assert "Как к вам" in (await dispatch(button=start, photo=True)).caption
    assert (await dispatch(button=start)).show_alert
    gender = await dispatch("Аня")
    await dispatch(button=callback(gender, "Женский"))
    assert "Такой даты нет" in (await dispatch("31.02.1990")).text
    assert "Когда вы родились" in (await dispatch("/start another")).text
    await dispatch("21.03.2000")
    await dispatch("/skip")
    current = (await c.get("/api/me")).json()
    assert (
        current["onboarding"]["stage"] == "focus" and "birth" not in current["profile"]
    )
    token = current["onboarding"]["token"]

    async def step(action, value=""):
        nonlocal token
        res = await c.post(
            "/api/onboarding", json={"token": token, "action": action, "value": value}
        )
        assert res.status_code == 200, res.text
        part = res.json()["step"]
        token = part["token"] if part else ""
        return part

    await step("answer", "work")
    assert (await step("back"))["stage"] == "focus"
    zone = await step("answer", "money")
    assert zone["stage"] == "zone" and zone["total"] == 7
    await step("answer", "Asia/Tbilisi")
    review = await step("answer", "20")
    assert review["summary"]["Напоминания"] == "20:00"
    assert "Язык AI" not in review["summary"]
    await step("save")
    result = (await c.get("/api/me")).json()
    assert not result["onboarding"] and result["portrait"]["element"] == "Огонь"
    assert result["profile"] == dict(
        name="Аня",
        language="ru",
        birth="2000-03-21",
        gender="Женский",
        focus="money",
        zone="Asia/Tbilisi",
        notifications=True,
        reminder_hour=20,
    )
    greeting = (await dispatch("/start")).text
    assert "Овен · Огонь" in greeting and "Число пути" not in greeting
    await dispatch(button="reminders:off")
    assert not (await c.get("/api/me")).json()["profile"]["notifications"]
    await dispatch("/profile")
    await dispatch("/cancel")
    assert (await c.get("/api/me")).json()["profile"]["name"] == "Аня"
    await tg.session.close()


@pytest.mark.asyncio
async def test_first_visit_skip_is_persistent_and_stale_taps_are_rejected(client):
    c, uid = client
    data = (await c.get("/api/me", headers={"X-Timezone": "Asia/Tokyo"})).json()
    payload = {"action": "start", "token": data["onboarding"]["token"]}
    responses = await asyncio.gather(
        *(c.post("/api/onboarding", json=payload) for _ in range(2))
    )
    assert sorted(r.status_code for r in responses) == [200, 409]
    state = (await c.get("/api/me")).json()["onboarding"]
    assert state["stage"] == "name"
    await c.post("/api/onboarding", json={"action": "exit", "token": state["token"]})
    assert (await c.get("/api/me")).json()["onboarding"] is None
    async with Session() as db:
        assert (await db.get(User, uid)).profile["_setup"] == {"stage": "skipped"}
