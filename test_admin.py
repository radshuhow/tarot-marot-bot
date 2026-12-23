"""Operator boundaries, privacy and reconciliation on isolated test accounts."""

import asyncio
import csv
import io
import secrets
import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import select

import api
import admin
import bot
from models import Event, Item, Session, User, engine, settings
from seed import seed

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def staff(monkeypatch):
    owner = 1000000 + secrets.randbits(42)
    member = owner + 1
    customer = owner + 2
    async with Session.begin() as db:
        db.add_all(
            [
                User(id=owner),
                User(id=member, profile={"name": "Сотрудник"}),
                User(
                    id=customer,
                    profile={
                        "name": f"Клиент{owner}",
                        "_username": f"client{owner}",
                        "birth": "1989-04-21",
                        "status": "private_relationship",
                    },
                ),
            ]
        )
        await db.flush()
        db.add_all(
            [
                Event(uid=customer, kind="support", data={"text": f"Чек {customer}"}),
                Event(uid=customer, kind="note", data={"text": "private_note"}),
                Event(
                    uid=customer,
                    kind="reading",
                    data={
                        "spread": "Одна карта",
                        "question": "private_question",
                        "cards": [],
                        "partner": "private_date",
                    },
                ),
            ]
        )

    def login(uid):
        monkeypatch.setitem(api.app.dependency_overrides, api.identity, lambda: uid)

    login(owner)
    monkeypatch.setattr(settings, "admin_ids", [owner])
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=api.app), base_url="http://local"
    ) as c:
        yield c, login, owner, member, customer
    await engine.dispose()


async def test_grant_change_and_revoke_have_no_client_side_bypass(staff, monkeypatch):
    c, login, owner, member, customer = staff
    path = f"/api/admin/team/{member}"
    new = {"role": "admin", "version": 0}
    assert (await c.put(f"/api/admin/team/{owner}", json=new)).status_code == 403
    assert (await c.put(f"/api/admin/team/{owner + 3}", json=new)).status_code == 404
    assert (await c.put(path, json={**new, "role": "owner"})).status_code == 422
    assert (await c.put(path, json={**new, "permissions": ["team"]})).status_code == 422
    assert (await c.put(path, json=new)).json()["version"] == 1
    await seed()
    login(member)
    assert (await c.get("/api/me")).json()["admin"]
    assert (await c.get("/api/admin")).json()["role"] == "admin"
    assert (await c.get("/api/admin/billing")).is_success
    assert (await c.get("/api/admin/billing.csv")).status_code == 403
    assert (await c.put("/api/admin/gpt", json={"paused": True})).status_code == 403
    assert (await c.put("/api/admin/plans", json={})).status_code == 403
    assert (await c.get("/api/admin/audit")).status_code == 403
    assert (await c.get("/api/admin/team")).status_code == 403
    assert (await c.put(f"/api/admin/team/{customer}", json=new)).status_code == 403
    assert (await c.put(path, json={**new, "version": 1})).status_code == 403
    login(owner)
    changes = await asyncio.gather(
        *(
            c.put(path, json={"role": role, "version": 1})
            for role in ("analyst", "editor")
        )
    )
    assert sorted(r.status_code for r in changes) == [200, 409]
    monkeypatch.setattr(settings, "admin_ids", [owner, member])
    assert (await c.put(path, json={"role": "revoked", "version": 2})).is_success
    log = (await c.get("/api/admin/audit")).json()["items"]
    assert (
        sum(
            e["actor"] == owner and e["target"] == member and e["action"] == "role"
            for e in log
        )
        == 3
    )
    login(member)
    assert not (await c.get("/api/me")).json()["admin"]
    assert (await c.put("/api/admin/gpt", json={"paused": True})).status_code == 403
    assert (await c.get("/api/admin")).status_code == 403
    assert (await c.get("/api/admin/billing.csv")).status_code == 403
    await c.put("/api/me", json={"admin": True, "role": "owner", "_username": "owner"})
    assert (await c.get("/api/admin/team")).status_code == 403


@pytest.mark.parametrize(
    ("role", "permitted"),
    [
        ("analyst", {"analytics"}),
        ("finance", {"analytics", "billing", "billing.csv", "users"}),
        ("support", {"users", "support"}),
        ("editor", set()),
    ],
)
async def test_role_sections_and_profile_privacy(staff, role, permitted):
    c, login, owner, member, customer = staff
    assert (
        await c.put(f"/api/admin/team/{member}", json={"role": role, "version": 0})
    ).is_success
    login(member)
    overview = (await c.get("/api/admin")).json()
    assert "gpt" not in overview and "base_prices" not in overview
    assert ("requests" in overview) == (role == "support")
    for section in (
        "analytics",
        "users",
        "billing",
        "billing.csv",
        "support",
        "team",
        "audit",
    ):
        response = await c.get("/api/admin/" + section)
        assert response.status_code == (200 if section in permitted else 403)
    info = await c.get(f"/api/admin/users/{customer}")
    if "users" in permitted:
        assert info.status_code == 200
        for private in ("private_", "1989-04-21", "profile", "role", "access"):
            assert private not in info.text
        assert ("gross" in info.json()) == (role == "finance")
        for q in (str(customer), f"@client{owner}", f"Клиент{owner}"):
            result = (await c.get("/api/admin/users", params={"q": q})).json()
            assert result["total"] == 1 and result["items"][0]["uid"] == customer
    else:
        assert info.status_code == 403
    assert (await c.put("/api/admin/plans", json={})).status_code == 403
    assert (await c.put("/api/admin/questions", json={})).status_code == (
        422 if role == "editor" else 403
    )
    assert (await c.post("/api/admin/track", json={"subid": "test"})).status_code == 403
    assert (await c.put("/api/admin/gpt", json={"paused": True})).status_code == 403


async def test_user_search_tolerates_username_typos(staff):
    c, login, owner, _, customer = staff
    login(owner)
    async with Session.begin() as db:
        user = await db.get(User, customer)
        user.profile = {**user.profile, "_username": "FineGuuy"}
    result = (await c.get("/api/admin/users", params={"q": "@FineGuGuy"})).json()
    assert result["total"] == 1 and result["items"][0]["uid"] == customer


async def test_support_form_is_private_and_retry_safe(staff):
    c, login, owner, member, customer = staff
    login(customer)
    form = {"key": str(uuid4()), "text": "  Stars списались дважды  "}
    for text in ("  ", "x" * 2001):
        assert (
            await c.post("/api/support", json={**form, "text": text})
        ).status_code == 422
    sent, retry = await asyncio.gather(
        *(c.post("/api/support", json=form) for _ in range(2))
    )
    assert sent.is_success and sent.json() == retry.json()
    assert (
        await c.post("/api/support", json={**form, "text": "Другая проблема"})
    ).status_code == 409
    login(member)
    assert (await c.get("/api/support")).json() == []
    login(owner)
    tickets = (await c.get(f"/api/admin/support?uid={customer}")).json()["items"]
    matches = [t for t in tickets if t["text"] == form["text"].strip()]
    assert len(matches) == 1 and matches[0]["id"] == sent.json()["id"]


async def test_support_assignment_bonus_and_concurrent_edits(staff):
    c, login, owner, member, customer = staff
    await c.put(f"/api/admin/team/{member}", json={"role": "support", "version": 0})
    login(member)
    ticket = next(
        row
        for row in (await c.get("/api/admin/support")).json()["items"]
        if row["uid"] == customer
    )
    data = {
        "state": "working",
        "comment": "Нужна квитанция",
        "version": 0,
        "reply": "Проверяем ваш платёж",
    }
    path = f"/api/admin/support/{ticket['id']}"
    assert (await c.put(path, json=data)).is_success
    assert (await c.put(path, json={**data, "state": "closed"})).status_code == 409
    update = (await c.get("/api/admin/support?state=working")).json()["items"][0]
    assert update["comment"] == data["comment"] and update["operator"] == member
    assert (await c.get("/api/support")).json() == []
    path = f"/api/admin/users/{customer}/bonus"
    payload = {"amount": 2, "reason": "Сбой загрузки", "key": str(uuid4())}
    results = await asyncio.gather(
        c.post(path, json=payload), c.post(path, json=payload)
    )
    assert sorted(r.json()["repeated"] for r in results) == [False, True]
    assert (await c.post(path, json={**payload, "amount": 3})).status_code == 409
    assert (
        await c.post(f"/api/admin/users/{owner}/bonus", json=payload)
    ).status_code == 403
    assert (await c.post(path, json={**payload, "amount": True})).status_code == 422
    login(customer)
    tickets = (await c.get("/api/support")).json()
    assert (
        tickets[0]["reply"] == data["reply"]
        and "comment" not in tickets[0]
        and "operator" not in tickets[0]
    )
    me = (await c.get("/api/me")).json()
    assert me["funds"]["bonus"] == 2 and me["gpt"]["left"] == 0 and not me["admin"]
    assert (await c.get("/api/admin/support")).status_code == 403


async def test_ledger_links_old_refunds_excludes_reviews_and_exports_all_pages(staff):
    c, _, _, _, uid = staff
    at = datetime(2022, 3, 1, 15, tzinfo=UTC)
    charge = f"stars:=TEST{uid}"
    async with Session.begin() as db:
        db.add_all(
            [
                Event(
                    uid=uid,
                    created=at,
                    kind="payment",
                    key=charge,
                    data={"plan": "VIP", "stars": 500, "invoice": "private_payload"},
                ),
                Event(
                    uid=uid,
                    created=at,
                    kind="payment",
                    data={"plan": "VIP", "stars": 450, "before": {"plan": "VIP"}},
                ),
                Event(
                    uid=uid,
                    created=at,
                    kind="refund",
                    key="refund:" + charge,
                    data={"stars": 500},
                ),
                Event(uid=uid, created=at, kind="payment_review", data={"stars": 900}),
                Event(uid=uid, created=at, kind="refund_review", data={"stars": 300}),
                Event(
                    uid=uid,
                    created=at,
                    kind="invoice",
                    data={"stars": 450, "charged": charge},
                ),
                Event(
                    uid=uid,
                    created=at,
                    kind="invoice",
                    data={"stars": 111, "until": time.time() - 60},
                ),
                Event(
                    uid=uid,
                    created=at + timedelta(days=1),
                    kind="payment",
                    data={"plan": "BASIC", "stars": 70},
                ),
            ]
        )
        db.add_all(
            Event(
                uid=uid, created=at, kind="invoice", data={"stars": 222, "plan": "DAY"}
            )
            for _ in range(20)
        )
    params = {"uid": uid, "start": "2022-03-01", "end": "2022-03-01"}
    path = "/api/admin/billing"
    rows = (await c.get(path, params=params)).json()
    assert (rows["total"], rows["gross"], rows["refunds"], rows["reviews"]) == (
        26,
        950,
        500,
        2,
    )
    assert len((await c.get(path, params={**params, "page": 2})).json()["items"]) == 6
    refunds = (
        await c.get(path, params={**params, "kind": "refund", "plan": "VIP"})
    ).json()
    assert refunds["total"] == 1 and refunds["items"][0]["plan"] == "VIP"
    assert (await c.get(path, params={**params, "kind": "renewal"})).json()[
        "gross"
    ] == 450
    export = await c.get(path + ".csv", params=params)
    assert (
        export.headers["cache-control"] == "no-store"
        and "private_payload" not in export.text
    )
    cells = list(
        csv.reader(io.StringIO(export.content.decode("utf-8-sig")), delimiter=";")
    )
    assert len(cells) == 27 and sum(int(r[8]) for r in cells[1:]) == 450
    assert any(r[-1].startswith("'=TEST") for r in cells)
    details = (await c.get(f"/api/admin/users/{uid}")).json()
    assert details["gross"] - details["refunds"] == 520 and details["payments"] == 3


async def test_review_cannot_unlock_a_disputed_subscription(staff):
    c, login, owner, manager, uid = staff
    expiry = datetime.now(UTC) + timedelta(days=20)
    async with Session.begin() as db:
        u = await db.get(User, uid)
        u.plan, u.expires = "VIP", expiry
        db.add_all(
            [
                Event(
                    uid=uid,
                    kind="payment",
                    key=f"stars:{uid}",
                    data={
                        "invoice": f"{uid}:VIP:100",
                        "stars": 100,
                        "currency": "XTR",
                        "expires": expiry.isoformat(),
                        "plan": "VIP",
                    },
                ),
                Event(
                    uid=uid,
                    kind="refund_review",
                    key=f"refund:stars:{uid}",
                    data={"stars": 100},
                ),
            ]
        )
    await c.put(f"/api/admin/team/{manager}", json={"role": "finance", "version": 0})
    login(manager)
    rows = (await c.get(f"/api/admin/billing?uid={uid}")).json()
    assert rows["reviews"] == 1
    ids = {r["kind"]: r["id"] for r in rows["items"]}
    endpoint = f"/api/admin/billing/{ids['refund_review']}/review"
    note = {"state": "closed", "comment": "Передано на ручную сверку", "version": 0}
    assert (
        await c.put(f"/api/admin/billing/{ids['payment']}/review", json=note)
    ).status_code == 404
    assert (await c.put(endpoint, json={**note, "stars": 50})).status_code == 422
    assert (await c.put(endpoint, json=note)).is_success
    assert (await c.put(endpoint, json=note)).status_code == 409
    rows = (await c.get(f"/api/admin/billing?uid={uid}")).json()
    assert rows["reviews"] == 0 and rows["gross"] == 100 and rows["refunds"] == 0
    login(uid)
    assert not (await c.get("/api/me")).json()["gpt"]["paid"]
    login(owner)
    assert (await c.get("/api/admin/audit")).json()["items"][0]["action"] == "review"


async def test_unknown_or_unsigned_identity_has_no_admin_access(staff, monkeypatch):
    c, _, owner, _, _ = staff
    monkeypatch.delitem(api.app.dependency_overrides, api.identity)
    monkeypatch.setattr(settings, "mode", "production")
    for path in [
        "admin",
        "admin/analytics",
        "admin/billing.csv",
        "admin/users",
        "admin/team",
    ]:
        assert (
            await c.get("/api/" + path, headers={"Authorization": str(owner)})
        ).status_code == 401
    assert (await c.get("/api/admin")).status_code == 401


async def test_analytics_distinguishes_new_repeat_and_daily_active_users(staff):
    c, _, owner, _, _ = staff
    start = datetime(2000, 1, 1, tzinfo=UTC) + timedelta(days=secrets.randbelow(6000))
    query = {"start": str(start.date()), "end": str((start + timedelta(days=1)).date())}

    async def report():
        return (await c.get("/api/admin/analytics", params=query)).json()

    before = await report()
    uid = owner + 10
    async with Session.begin() as db:
        db.add(User(id=uid, joined=start, source="ref_1"))
        await db.flush()
        db.add_all(
            [
                Event(uid=uid, created=start, kind="payment", data={"stars": 23}),
                Event(uid=uid, created=start, kind="payment", data={"stars": 15}),
                Event(
                    uid=uid, created=start, kind="payment_review", data={"stars": 800}
                ),
                Event(uid=uid, created=start, kind="refund", data={"stars": 15}),
                Event(
                    uid=uid,
                    created=start,
                    kind="gpt_use",
                    data={"cost": 900000, "fund": "gpt"},
                ),
                Event(
                    uid=uid,
                    created=start,
                    kind="gpt_failed",
                    data={"cost": 100000, "fund": "gpt"},
                ),
                Event(
                    uid=uid,
                    created=start,
                    kind="reading",
                    data={"spread": "Одна карта"},
                ),
                Event(
                    uid=uid,
                    created=start + timedelta(days=1),
                    kind="reading",
                    data={"spread": "Одна карта"},
                ),
            ]
        )
    after = await report()
    for metric, delta in {
        "new": 1,
        "converted": 1,
        "payers": 1,
        "repeat": 1,
        "active": 1,
        "sales": 2,
        "readings": 2,
        "gpt": 1,
        "reviews": 1,
        "failures": 1,
        "cost": 0.001,
        "net": 23,
    }.items():
        assert after["totals"][metric] - before["totals"][metric] == pytest.approx(
            delta
        )
    assert after["retention"][0]["returned"] == before["retention"][0]["returned"] + 1
    assert [
        a["active"] - b["active"] for a, b in zip(after["daily"], before["daily"])
    ] == [1, 1]
    assert (
        await c.get("/api/admin/analytics?start=2001-03-02&end=2001-03-01")
    ).status_code == 422


async def test_prices_affect_new_quotes_and_protect_approved_checkout(
    staff, monkeypatch
):
    c, _, _, _, uid = staff
    monkeypatch.setattr(settings, "stars", {"VIP": 500})
    telegram = AsyncMock()
    telegram.__aenter__.return_value = telegram
    monkeypatch.setattr(bot, "Bot", lambda token: telegram)
    original = (await c.get("/api/admin")).json()
    new = {**original["plans"], "VIP": {**original["plans"]["VIP"], "stars": 440}}

    async def invoice():
        await bot.make_invoice(uid, "VIP")
        fields = telegram.create_invoice_link.await_args.kwargs
        return SimpleNamespace(
            id=uuid4().hex,
            invoice_payload=fields["payload"],
            from_user=SimpleNamespace(id=uid),
            total_amount=fields["prices"][0].amount,
            currency="XTR",
            answer=AsyncMock(),
        )

    old = await invoice()
    path = f"/api/admin/plans?version={original['plans_version']}"
    try:
        assert (await c.put(path, json=new)).is_success
        assert (await c.put(path, json=original["plans"])).status_code == 409
        await bot.checkout(old)
        assert not old.answer.await_args.kwargs["ok"]
        failed = (await c.get(f"/api/admin/billing?uid={uid}&kind=failed")).json()
        assert failed["total"] == 1 and failed["gross"] == 0
        current = await invoice()
        assert current.total_amount == 440
        await bot.checkout(current)
        assert current.answer.await_args.kwargs["ok"]
    finally:
        async with Session.begin() as db:
            (await db.get(Item, "plans")).data = original["plans"]
    current.telegram_payment_charge_id = uuid4().hex
    await bot.paid(
        SimpleNamespace(
            successful_payment=current, from_user=current.from_user, answer=AsyncMock()
        )
    )
    async with Session() as db:
        payment = await db.scalar(select(Event).filter_by(uid=uid, kind="payment"))
        assert payment.data["stars"] == 440
