"""The paid boundaries are exercised with no network, Telegram token or real key."""

import asyncio
import json
import secrets
import time
from datetime import datetime, timedelta, timezone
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
import gpt
import seed as catalog_seed
from catalog import catalog
from models import Event, Item, Session, engine, settings
from readings import QUESTIONS
from seed import seed

pytestmark = pytest.mark.asyncio


def spread(**changes):
    return {
        "key": str(uuid4()),
        "spread": "Три карты",
        "picks": [2, 4, 6],
        "question": "Как подготовиться к новому проекту?",
        "consent": True,
        **changes,
    }


@pytest_asyncio.fixture
async def app(monkeypatch):
    uid = -secrets.randbits(52)
    for key, value in {
        "ai_key": "mock",
        "mode": "production",
        "stars": {"BASIC": 100, "PREMIUM": 225, "VIP": 500, "UNLIMITED": 2500},
        "app_url": "https://example.invalid",
    }.items():
        monkeypatch.setattr(settings, key, value)
    # Only substitute the production switches with the provider already stubbed.
    provider = AsyncMock(
        return_value=gateway.Completion(
            gateway.Answer(insight="Смысл", why="Связь", action="Первый шаг"),
            (410, 180),
        )
    )
    monkeypatch.setattr(gateway, "interpret", provider)
    monkeypatch.setattr(gateway, "local", False)
    monkeypatch.setattr(api, "local", False)
    monkeypatch.setitem(api.app.dependency_overrides, api.identity, lambda: uid)
    async with Session.begin() as db:
        meter = await db.get(Item, "gpt_budget")
        previous = meter.data
        meter.data = {}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=api.app), base_url="http://test"
    ) as client:
        yield client, uid, provider
    async with Session.begin() as db:
        (await db.get(Item, "gpt_budget")).data = previous
    await engine.dispose()


async def checkout(uid, plan="UNLIMITED"):
    payload = f"invoice:{uuid4()}"
    cost = settings.stars.get(plan, settings.free_gpt_credit_stars)
    user = SimpleNamespace(id=uid)
    async with Session.begin() as db:
        await api.account(db, uid)
        db.add(
            Event(
                uid=uid,
                kind="invoice",
                key=payload,
                data={"plan": plan, "stars": cost, "until": time.time() + 1800},
            )
        )
    p = SimpleNamespace(
        invoice_payload=payload,
        total_amount=cost,
        currency="XTR",
        telegram_payment_charge_id=uuid4().hex,
    )
    query = SimpleNamespace(
        **vars(p), id=uuid4().hex, from_user=user, answer=AsyncMock()
    )
    await bot.checkout(query)
    query.answer.assert_awaited_once_with(ok=True, error_message=None)
    return SimpleNamespace(
        successful_payment=p,
        refunded_payment=p,
        from_user=user,
        chat=user,
        answer=AsyncMock(),
    )


async def test_catalog_upgrade_preserves_prices_and_later_edits(app, monkeypatch):
    monkeypatch.setattr(catalog_seed, "local", True)
    async with Session.begin() as db:
        plans = await db.get(Item, "plans")
        original = plans.data
        plans.data = {"VIP": {"stars": 455, "limit": 10}, "DAY": {"limit": 1}}
        (await db.get(Item, "spreads")).data = {"Одна карта": ["Ответ"]}
    try:
        await seed()
        async with Session.begin() as db:
            plans = await db.get(Item, "plans")
            assert plans.data.keys() == catalog["plans"].keys()
            assert plans.data["VIP"] == {**catalog["plans"]["VIP"], "stars": 455}
            assert (await db.get(Item, "spreads")).data == catalog["spreads"]
            plans.data = {**plans.data, "VIP": {**plans.data["VIP"], "limit": 6}}
        await seed()
        async with Session() as db:
            assert (await db.get(Item, "plans")).data["VIP"]["limit"] == 6
    finally:
        async with Session.begin() as db:
            (await db.get(Item, "plans")).data = original
            (await db.get(Item, "spreads")).data = catalog["spreads"]


async def test_temporary_free_readings_preserve_quota_and_paid_boundaries(
    app, monkeypatch
):
    c, uid, provider = app
    question = next(iter(QUESTIONS))
    preset = next(
        q
        for group in catalog["questions"].values()
        for q in group
        if q not in QUESTIONS
    )

    async def read(q):
        return await c.post("/api/read", json=spread(question=q, consent=False))

    for _ in range(3):
        assert (await read(question)).is_success
    assert (await read(question)).status_code == 402
    async with Session.begin() as db:
        user = await api.account(db, uid)
        user.bonus, user.purchased = 2, 4

    with monkeypatch.context() as active:
        active.setattr(settings, "free_unlimited_readings", True)
        for _ in range(5):
            assert (await read(question)).json()["source"] == "book"
            local = (await read(preset)).json()
            assert local["source"] == "local"
        me = (await c.get("/api/me")).json()
        assert me["plan"] == "FREE" and me["plans"]["FREE"]["unlimited_readings"]
        assert not me["unlimited"] and not me["ai"] and not me["gpt"]["paid"]
        assert not me["plans"]["BASIC"]["unlimited_readings"]
        assert (await c.post("/api/read", json=spread())).status_code == 403
        assert (
            await c.post("/api/read", json=spread(spread="Нумерология", picks=[]))
        ).status_code == 422
        assert (
            await c.post(
                f"/api/gpt/{local['reading_id']}",
                json={"mode": "steps", "consent": True},
            )
        ).status_code == 403
        message = SimpleNamespace(from_user=SimpleNamespace(id=uid), answer=AsyncMock())
        await bot.show_plans(message)
        assert "на Free без ограничений" in message.answer.await_args.args[0]

    restored = (await c.get("/api/me")).json()
    assert not restored["plans"]["FREE"]["unlimited_readings"]
    assert restored["funds"] == {"plan": 0, "bonus": 2, "purchased": 4}
    async with Session() as db:
        debits = await db.scalars(select(Event.id).filter_by(uid=uid, kind="debit"))
        assert len(debits.all()) == 3
    provider.assert_not_awaited()


async def test_free_open_question(app, monkeypatch):
    c, uid, provider = app
    monkeypatch.setattr(settings, "free_unlimited_readings", True)
    req = spread(free_summary=True)
    result = (await c.post("/api/read", json=req)).json()
    assert result["summary"] and result["question"] == req["question"]
    assert len(result["cards"]) == 3
    assert (await c.post("/api/read", json=spread(free_summary=True))).json()["summary"]
    assert provider.await_count == 2
    credit = await checkout(uid, "GPT_CREDIT")
    await bot.paid(credit)
    async with Session() as db:
        assert await db.scalar(select(Event).filter_by(kind="payment_credit"))


async def test_free_clarify_keeps_context_and_credit_pays(app, monkeypatch):
    c, uid, provider = app
    monkeypatch.setattr(settings, "free_unlimited_readings", True)
    result = (
        await c.post("/api/read", json=spread(free_summary=True, question="Своя тема?"))
    ).json()
    rid = result["reading_id"]
    ask = {"mode": "clarify", "followup": "А если всё пойдёт не так?", "consent": True}
    first = (await c.post(f"/api/gpt/{rid}", json=ask)).json()
    assert first["insights"] and first["insights"][-1]["followup"] == ask["followup"]
    sent = provider.await_args.args[0].decode()
    assert "previous_answer" in sent and "Суть" in sent

    monkeypatch.setattr(settings, "free_unlimited_readings", False)
    again = {"mode": "clarify", "followup": "И что делать потом?", "consent": True}
    assert (await c.post(f"/api/gpt/{rid}", json=again)).status_code == 402
    await bot.paid(await checkout(uid, "GPT_CREDIT"))
    paid = (await c.post(f"/api/gpt/{rid}", json=again)).json()
    assert paid["insights"][-1]["followup"] == again["followup"]
    assert provider.await_count == 3
    assert (
        await c.post(f"/api/gpt/{rid}", json={**again, "followup": "Ещё один?"})
    ).status_code == 402


async def test_trial_summary(app, monkeypatch):
    c, uid, provider = app
    monkeypatch.setattr(settings, "free_unlimited_readings", True)
    assert (await c.get("/api/me")).json()["free_summary"]
    req = spread(question=next(iter(QUESTIONS)), free_summary=True)
    assert (
        await c.post("/api/read", json=spread(free_summary=True, consent=False))
    ).status_code == 403
    result = (await c.post("/api/read", json=req)).json()
    assert result["summary"] and result["source"] == "book"
    assert (await c.post("/api/read", json=req)).json() == result
    assert (await c.get("/api/me")).json()["free_summary"]
    assert (
        "summary"
        in (await c.post("/api/read", json={**req, "key": str(uuid4())})).json()
    )
    assert provider.await_count == 2


async def test_free_daily_and_bonus_never_call_openai(app, monkeypatch):
    c, uid, provider = app
    monkeypatch.setattr(settings, "admin_ids", [uid])
    assert not (await c.post("/api/bonus")).is_success
    async with Session.begin() as db:
        user = await api.account(db, uid)
        user.purchased = 100
        user.bonus = 5
    for name, picks in (("Карта дня", [0]), ("Гороскоп", [])):
        r = (await c.post("/api/read", json=spread(spread=name, picks=picks))).json()
        assert r["source"] in {"book", "local"}
        assert (
            await c.post(
                f"/api/gpt/{r['reading_id']}", json={"mode": "steps", "consent": True}
            )
        ).status_code == 403
    preset = next(
        q
        for items in catalog["questions"].values()
        for q in items
        if q not in QUESTIONS
    )
    local = await c.post("/api/read", json=spread(question=preset, consent=False))
    assert local.json()["source"] == "local"
    assert (await c.post("/api/read", json=spread(question=preset))).status_code == 403
    assert (await c.post("/api/read", json=spread())).status_code == 403
    assert (await c.post("/api/demo/plan/VIP")).status_code == 404
    # Neither a forged plan with an expiry nor an approved but unpaid invoice suffices.
    await checkout(uid)
    async with Session.begin() as db:
        user = await api.account(db, uid)
        user.plan = "UNLIMITED"
        user.expires = datetime.now(timezone.utc) + timedelta(days=30)
    assert not (await c.get("/api/me")).json()["ai"]
    assert (await c.post("/api/read", json=spread())).status_code == 403
    provider.assert_not_awaited()


@pytest.mark.parametrize("code,limit", [("BASIC", 1), ("PREMIUM", 3), ("VIP", 5)])
async def test_standard_subscriptions_cannot_use_medium(app, code, limit):
    c, uid, provider = app
    await bot.paid(await checkout(uid, code))
    me = (await c.get("/api/me")).json()
    assert me["left"] == limit and not me["ai"] and not me["gpt"]["limit"]
    assert (await c.post("/api/read", json=spread())).status_code == 403
    for _ in range(limit):
        result = await c.post("/api/read", json=spread(question=next(iter(QUESTIONS))))
        assert result.json()["source"] == "book"
    assert (
        await c.post("/api/read", json=spread(question=next(iter(QUESTIONS))))
    ).status_code == 402
    rid = result.json()["reading_id"]
    assert (
        await c.post(f"/api/gpt/{rid}", json={"mode": "steps", "consent": True})
    ).status_code == 403
    provider.assert_not_awaited()


async def test_unlimited_local_and_separate_paid_limit_and_refund(app, monkeypatch):
    c, uid, provider = app
    assert "DAY" not in (await c.get("/api/me")).json()["stars"]
    purchase = await checkout(uid)
    assert (await c.post("/api/read", json=spread())).status_code == 403
    now = datetime.now(timezone.utc)
    await bot.paid(purchase)
    await bot.paid(purchase)
    purchase.answer.assert_awaited_once()
    me = (await c.get("/api/me")).json()
    assert me["unlimited"] and me["gpt"]["left"] == 10 and me["ai"]
    assert (
        abs((datetime.fromisoformat(me["expires"]) - now).total_seconds() - 30 * 86400)
        < 5
    )
    assert "DAY" not in me["stars"]
    assert (await c.post("/api/invoice/DAY")).status_code == 403
    assert (
        await c.post("/api/read", json=spread(spread="Неделя", picks=list(range(7))))
    ).status_code == 422
    for _ in range(12):
        assert (
            await c.post("/api/read", json=spread(question=next(iter(QUESTIONS))))
        ).is_success
    assert (await c.get("/api/me")).json()["gpt"]["left"] == 10
    provider.assert_not_awaited()
    assert (await c.post("/api/read", json=spread(consent=False))).status_code == 422
    assert (await c.post("/api/read", json=spread(consent="true"))).status_code == 422
    req = spread()
    first = await c.post("/api/read", json=req)
    assert first.json()["source"] == "ai"
    for _ in range(9):
        assert (await c.post("/api/read", json=spread())).is_success
    assert (await c.post("/api/read", json=spread())).status_code == 402
    tomorrow = now.date() + timedelta(days=1)
    monkeypatch.setattr(gpt, "today_for", lambda u: tomorrow)
    assert (await c.get("/api/me")).json()["gpt"]["left"] == 10
    await bot.refunded(purchase)
    assert not (await c.get("/api/me")).json()["gpt"]["paid"]
    assert (await c.post("/api/read", json=spread())).status_code == 403
    assert (await c.post("/api/read", json=req)).json() == first.json()
    assert first.json() in (await c.get("/api/gpt")).json()
    assert provider.await_count == 10


async def test_retired_numerology_remains_readable_but_not_purchasable(app):
    c, uid, provider = app
    await c.put("/api/me", json={"name": "Алиса", "birth": "1994-06-09"})
    assert (await c.get("/api/example/Нумерология")).status_code == 404
    req = spread(spread="Нумерология", picks=[])
    me = (await c.get("/api/me")).json()
    assert "Нумерология" not in me["spreads"]
    assert me["history"] == [] and me["left"] == 3
    purchase = await checkout(uid)
    await bot.paid(purchase)
    assert (await c.post("/api/read", json=req)).status_code == 422
    legacy = {
        "spread": "Нумерология",
        "facts": {"Знак": "Близнецы", "Жизненный путь": 2, "Число дня": 7},
        "question": "",
        "cards": [],
        "day": "2026-12-20",
    }
    api.offline(legacy)
    async with Session.begin() as db:
        db.add(Event(uid=uid, kind="reading", key=f"{uid}:{req['key']}", data=legacy))
    pair = (await c.post("/api/read", json=req)).json()
    assert pair["source"] == "local" and pair["facts"]["Знак"] == "Близнецы"
    assert (await c.post("/api/read", json=req)).json() == pair
    assert pair["question"] == "" and "1994-06-09" not in str(pair)
    rid = pair["reading_id"]
    async with Session() as db:
        assert "partner" not in (await db.get(Event, rid)).data
    await c.post(f"/api/save/{rid}")
    horoscope = (
        await c.post("/api/read", json=spread(spread="Гороскоп", picks=[]))
    ).json()
    for r in (pair, horoscope):
        assert r["guide"]["basis"] and r["guide"]["journal"]
        assert r["source"] == "local" and "GPT" not in r["answer"]
    me = (await c.get("/api/me")).json()
    assert me["gpt"]["left"] == 10 and me["unlimited"]
    provider.assert_not_awaited()
    clarify = {
        "mode": "clarify",
        "followup": pair["guide"]["followup"],
        "consent": True,
    }
    result = (await c.post(f"/api/gpt/{rid}", json=clarify)).json()
    provider.assert_awaited_once()
    sent = provider.await_args.args[0].decode()
    assert all(value not in sent for value in ("Алиса", "1994-06-09", pair["answer"]))
    assert result["answer"] == pair["answer"]
    await bot.refunded(purchase)
    assert (await c.get("/api/saved")).json() == [result]
    assert (await c.get("/api/gpt")).json() == [result]
    assert (await c.post("/api/read", json=req)).json() == result
    provider.assert_awaited_once()


async def test_chat_and_invoice_terms_match_and_stale_quotes_cannot_charge(
    app, monkeypatch
):
    c, uid, provider = app
    telegram = AsyncMock()
    telegram.__aenter__.return_value = telegram
    telegram.create_invoice_link.return_value = "https://t.me/invoice"
    monkeypatch.setattr(bot, "Bot", lambda token: telegram)
    message = SimpleNamespace(from_user=SimpleNamespace(id=uid), answer=AsyncMock())
    await bot.show_plans(message)
    text = message.answer.await_args.args[0]
    assert "DAY ·" not in text and "PREMIUM · 225 ★" in text
    assert "VIP · 500 ★" in text and "BASIC · 100 ★" in text
    assert "UNLIMITED · 2500 ★" in text and "GPT" not in text
    assert "нумеролог" not in text.lower()
    url = "/api/invoice/PREMIUM"
    quote = {"current_plan": "FREE", "stars": 225, "limit": 3, "gpt_limit": 0}
    for key, wrong in (
        ("stars", 224),
        ("limit", 4),
        ("gpt_limit", 5),
        ("current_plan", "BASIC"),
    ):
        assert (await c.post(url, json={**quote, key: wrong})).status_code == 409
    telegram.create_invoice_link.assert_not_awaited()
    assert (await c.post(url, json=quote)).is_success
    details = telegram.create_invoice_link.await_args.kwargs
    assert (
        "Запросов в день: 3" in details["description"]
        and "30 дней" in details["description"]
    )
    query = SimpleNamespace(
        from_user=message.from_user,
        invoice_payload=details["payload"],
        total_amount=225,
        currency="XTR",
        id=uuid4().hex,
        answer=AsyncMock(),
    )
    with monkeypatch.context() as paused:
        paused.setattr(settings, "ai_day_cents", 0)
        await bot.show_plans(message)
        paused_text = message.answer.await_args.args[0]
        assert "UNLIMITED · продажи закрыты" in paused_text
        assert "PREMIUM · 225 ★" in paused_text
    async with Session.begin() as db:
        plans = await db.get(Item, "plans")
        original = plans.data
        plans.data = {
            **original,
            "PREMIUM": {**original["PREMIUM"], "limit": 2},
            "VIP": {**original["VIP"], "limit": 0},
        }
    try:
        await bot.checkout(query)
        assert query.answer.await_args.kwargs["ok"] is False
        assert (await c.post(url, json=quote)).status_code == 409
        with monkeypatch.context() as paused:
            paused.setattr(settings, "ai_total_cents", 0)
            assert (await c.get("/api/me")).json()["stars"] == {
                "BASIC": 100,
                "PREMIUM": 225,
            }
            assert (await c.post("/api/invoice/VIP")).status_code == 409
            await bot.show_plans(message)
            assert "VIP · продажи закрыты" in message.answer.await_args.args[0]
            telegram.create_invoice_link.assert_awaited_once()
    finally:
        async with Session.begin() as db:
            (await db.get(Item, "plans")).data = original
    assert (await c.get("/api/me")).json()["plan"] == "FREE"
    provider.assert_not_awaited()


async def test_wrong_stars_amount_does_not_grant_access(app):
    c, uid, provider = app
    purchase = await checkout(uid)
    purchase.successful_payment.total_amount = 1
    await bot.paid(purchase)
    assert (await c.post("/api/read", json=spread())).status_code == 403
    provider.assert_not_awaited()


async def test_expired_unlimited_has_no_access(app):
    c, uid, provider = app
    purchase = await checkout(uid)
    await bot.paid(purchase)
    async with Session.begin() as db:
        user = await api.account(db, uid)
        user.expires = datetime.now(timezone.utc) - timedelta(seconds=1)
    assert (await c.post("/api/read", json=spread())).status_code == 403
    assert (await c.get("/api/me")).json()["plan"] == "FREE"
    provider.assert_not_awaited()


async def test_unlimited_invoice_checks_provider_and_concurrent_checkout(
    app, monkeypatch
):
    c, uid, provider = app
    telegram = AsyncMock()
    telegram.__aenter__.return_value = telegram
    telegram.create_invoice_link.return_value = "https://t.me/invoice"
    monkeypatch.setattr(bot, "Bot", lambda token: telegram)
    with monkeypatch.context() as offline:
        offline.setattr(settings, "ai_key", "")
        assert "UNLIMITED" not in (await c.get("/api/me")).json()["stars"]
        assert (await c.post("/api/invoice/UNLIMITED")).status_code == 409
        telegram.create_invoice_link.assert_not_awaited()
    queries = []
    for _ in range(2):
        assert (await c.post("/api/invoice/UNLIMITED")).json() == "https://t.me/invoice"
        invoice = telegram.create_invoice_link.await_args.kwargs
        assert (
            "без ограничений" in invoice["description"]
            and "10 ответов" in invoice["description"]
        )
        assert invoice["currency"] == "XTR" and invoice["prices"][0].amount == 2500
        queries.append(
            SimpleNamespace(
                from_user=SimpleNamespace(id=uid),
                invoice_payload=invoice["payload"],
                total_amount=2500,
                currency="XTR",
                id=uuid4().hex,
                answer=AsyncMock(),
            )
        )
    with monkeypatch.context() as offline:
        offline.setattr(settings, "ai_day_cents", 0)
        await bot.checkout(queries[0])
        assert not queries[0].answer.await_args.kwargs["ok"]
    await asyncio.gather(*(bot.checkout(q) for q in queries))
    assert sum(q.answer.await_args.kwargs["ok"] for q in queries) == 1
    assert not (await c.get("/api/me")).json()["gpt"]["paid"]
    provider.assert_not_awaited()


async def test_failed_outputs_have_a_bounded_attempt_limit_and_no_user_debit(
    app, monkeypatch
):
    c, uid, provider = app
    await bot.paid(await checkout(uid))
    provider.return_value = gateway.Completion(tokens=(380, 300), error="incomplete")
    for _ in range(3):
        assert (await c.post("/api/read", json=spread())).status_code == 503
    assert (await c.post("/api/read", json=spread())).status_code == 429
    quota = (await c.get("/api/me")).json()["gpt"]
    assert quota["left"] == 10 and quota["blocked"] and provider.await_count == 3
    monkeypatch.setattr(settings, "admin_ids", [uid])
    stats = (await c.get("/api/admin")).json()["gpt"]
    assert stats["completed"] == 0 and not stats["uncertain"]
    assert stats["budget"]["total"]["used"] == pytest.approx(
        3 * gateway.price(settings.ai_model, 380, 300) / 1e9
    )


async def test_addons_keep_book_private_and_are_reused(app, monkeypatch):
    c, uid, provider = app
    await bot.paid(await checkout(uid))
    await c.put(
        "/api/me", json={"name": "Анна", "birth": "1994-06-12", "focus": "work"}
    )
    req = spread(question=next(iter(QUESTIONS)))
    book = (await c.post("/api/read", json=req)).json()
    assert book["source"] == "book"
    rid = book["reading_id"]
    await c.post(f"/api/save/{rid}")
    await c.put(f"/api/notes/{rid}", json={"text": "Личная заметка", "version": 0})
    path = f"/api/gpt/{rid}"
    data = {"mode": "synthesis", "consent": True}
    assert (await c.post(path, json={**data, "consent": False})).status_code == 422
    with monkeypatch.context() as other:
        other.setitem(api.app.dependency_overrides, api.identity, lambda: uid - 1)
        assert (await c.post(path, json=data)).status_code == 404
    provider.assert_not_awaited()
    result = (await c.post(path, json=data)).json()
    assert result["answer"] == book["answer"] and result["cards"] == book["cards"]
    assert result["insights"][0]["mode"] == "synthesis"
    assert (await c.post(path, json=data)).json() == result
    assert (await c.get("/api/saved")).json() == [result]
    assert (await c.get("/api/gpt")).json() == [result]
    with monkeypatch.context() as other:
        other.setitem(api.app.dependency_overrides, api.identity, lambda: uid - 1)
        assert (await c.get("/api/gpt")).json() == []
    assert (await c.post("/api/read", json=req)).json() == result
    q = {"mode": "clarify", "followup": "На что обратить внимание?", "consent": True}
    assert (await c.post(path, json=q)).is_success
    assert (
        await c.post(path, json={**q, "followup": "  на что   обратить внимание? "})
    ).is_success
    assert (await c.post(path, json={"mode": "steps", "consent": True})).is_success
    assert provider.await_count == 3
    for call in provider.await_args_list:
        content = call.args[0].decode()
        assert all(
            s not in content
            for s in (
                "Анна",
                "1994-06-12",
                "Личная заметка",
                book["sections"][0]["text"],
                "insights",
            )
        )
        assert (
            json.loads(json.loads(content)["messages"][1]["content"])["question"]
            == req["question"]
        )
    me = (await c.get("/api/me")).json()
    assert me["gpt"]["left"] == 7 and me["unlimited"]


@pytest.mark.parametrize("cap", ["day", "month", "total"])
async def test_budget_atomic_across_accounts_and_survives_seed(app, monkeypatch, cap):
    c, uid, provider = app
    await bot.paid(await checkout(uid))
    await bot.paid(await checkout(uid - 1))
    reserve = gateway.price(settings.ai_model)
    async with Session.begin() as db:
        row = await db.get(Item, "gpt_budget")
        row.data = {"date": gpt.utc_day(), cap: gpt.caps()[cap] - reserve}

    async def call(user):
        try:
            result = await api.draw(api.Draw(**spread()), user)
            return 200 if result["source"] == "ai" else 500
        except api.HTTPException as exc:
            return exc.status_code

    assert sorted(await asyncio.gather(call(uid), call(uid - 1))) == [200, 503]
    provider.assert_awaited_once()
    await seed()
    monkeypatch.setattr(settings, "admin_ids", [uid])
    stats = (await c.get("/api/admin")).json()["gpt"]
    cost = gateway.price(settings.ai_model, 410, 180)
    assert stats["budget"][cap]["used"] == pytest.approx(
        (gpt.caps()[cap] - reserve + cost) / 1e9
    )
    assert stats["attempts"] == stats["completed"] == 1 and not stats["uncertain"]
    assert not stats["ready"]
    assert not (await c.get("/api/me")).json()["ai"]


async def test_unknown_cost_and_emergency_stop(app, monkeypatch):
    c, uid, provider = app
    await bot.paid(await checkout(uid))
    assert (await c.put("/api/admin/gpt", json={"paused": True})).status_code == 403
    monkeypatch.setattr(settings, "admin_ids", [uid])
    assert (await c.put("/api/admin/gpt", json={"paused": True})).is_success
    assert (await c.post("/api/read", json=spread())).status_code == 503
    assert (await c.put("/api/admin/gpt", json={"paused": False})).is_success
    provider.assert_not_awaited()
    provider.side_effect = TimeoutError
    assert (await c.post("/api/read", json=spread())).status_code == 503
    report = (await c.get("/api/admin")).json()["gpt"]
    assert report["uncertain"] == 1 and report["completed"] == 0
    assert report["budget"]["total"]["used"] == pytest.approx(
        gateway.price(settings.ai_model) / 1e9
    )
    assert (await c.get("/api/me")).json()["gpt"]["left"] == 10
    monkeypatch.setattr(settings, "ai_total_cents", 0)
    assert (await c.post("/api/read", json=spread())).status_code == 503
    provider.assert_awaited_once()


async def test_chat_requires_payment_and_explicit_confirmation(app):
    c, uid, provider = app
    m = SimpleNamespace(
        from_user=SimpleNamespace(id=uid),
        text="/medium Что поможет в работе?",
        answer=AsyncMock(),
        reply=AsyncMock(),
    )
    await bot.ask_gpt(m)
    m.reply.assert_not_awaited()
    await bot.paid(await checkout(uid))
    await bot.ask_gpt(m)
    m.reply.assert_awaited_once()
    provider.assert_not_awaited()
    buttons = m.reply.await_args.kwargs["reply_markup"].inline_keyboard[0]
    assert len(buttons) == 1 and "Медиума" in buttons[0].text
    button = buttons[0]
    message = SimpleNamespace(
        reply_to_message=m,
        date=datetime.now(timezone.utc),
        edit_text=AsyncMock(),
        answer=AsyncMock(),
    )
    callback = SimpleNamespace(
        data=button.callback_data,
        from_user=m.from_user,
        message=message,
        answer=AsyncMock(),
    )
    await bot.confirm_gpt(callback)
    await bot.confirm_gpt(callback)
    provider.assert_awaited_once()
    assert "Три карты" in message.edit_text.await_args.args[0]
    me = (await c.get("/api/me")).json()
    assert (
        me["history"][0]["question"] == "Что поможет в работе?"
        and me["gpt"]["left"] == 9
    )
    async with Session() as db:
        assert (
            len(
                (
                    await db.scalars(select(Event).filter_by(uid=uid, kind="gpt_use"))
                ).all()
            )
            == 1
        )
