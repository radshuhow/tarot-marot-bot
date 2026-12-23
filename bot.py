import asyncio
import time
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from aiogram import Bot, Dispatcher, F
from aiogram.enums import ChatType
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    MenuButtonWebApp,
    WebAppInfo,
)
from sqlalchemy import select

from api import account
from models import Event, Item, Session, settings
from rewards import reward
from tracking import enqueue

dp = Dispatcher()


@dp.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def welcome(m):
    async with Session.begin() as db:
        u = await account(db, m.from_user.id)
        if u.source is None:
            u.source = m.text.partition(" ")[2][:64]
            u.profile = {
                "language": m.from_user.language_code or "ru",
                "name": m.from_user.first_name[:64],
                **u.profile,
            }
            await enqueue(db, u, "lead", f"lead-{u.id}")
        limit = (await db.get(Item, "plans")).data["FREE"]["limit"]
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Открыть " + settings.brand,
                    web_app=WebAppInfo(url=settings.app_url),
                )
            ]
        ]
    )
    await m.answer(
        f"✦ {settings.brand}\nКарта дня и гороскоп доступны каждый день без списаний. "
        f"Расклады по готовым вопросам на тарифе Free: {limit} в месяц. "
        "Ежедневный бонус даёт ещё один запрос.\n\n"
        "Результаты — повод для размышлений, а не точные предсказания.",
        reply_markup=keyboard,
    )


@dp.message(Command("paysupport"), F.chat.type == ChatType.PRIVATE)
async def support(m):
    text = m.text.partition(" ")[2].strip()
    if not text:
        await m.answer(
            "Пришлите /paysupport и описание проблемы одним сообщением. Не отправляйте пароли или банковские данные."
        )
        return
    async with Session.begin() as db:
        await account(db, m.from_user.id)
        event = Event(uid=m.from_user.id, kind="support", data={"text": text})
        db.add(event)
        await db.flush()
    await m.answer(f"Обращение №{event.id} сохранено. Сохраните квитанцию Telegram.")


async def make_invoice(uid, plan):
    cost = settings.stars[plan]
    payload = f"invoice:{uuid4()}"
    async with Session.begin() as db:
        await account(db, uid)
        db.add(
            Event(
                uid=uid,
                kind="invoice",
                key=payload,
                data={
                    "plan": plan,
                    "stars": cost,
                    "until": time.time() + 1800,
                },
            )
        )
    async with Bot(settings.bot_token) as bot:
        return await bot.create_invoice_link(
            title=plan,
            description="30 дней без автопродления",
            payload=payload,
            currency="XTR",
            prices=[LabeledPrice(label=plan, amount=cost)],
        )


def validate(uid, p):
    for plan, cost in settings.stars.items():
        if (
            plan in ("BASIC", "PREMIUM", "VIP")
            and p.currency == "XTR"
            and cost == p.total_amount
            and p.invoice_payload == f"{uid}:{plan}:{cost}"
        ):
            return plan


async def invoice_for(db, uid, payment):
    invoice = await db.scalar(
        select(Event)
        .filter_by(kind="invoice", uid=uid, key=payment.invoice_payload)
        .with_for_update()
    )
    if (
        invoice
        and payment.currency == "XTR"
        and payment.total_amount == invoice.data["stars"]
        and not invoice.data.get("charged")
    ):
        return invoice


@dp.pre_checkout_query()
async def checkout(q):
    async with Session.begin() as db:
        invoice = await invoice_for(db, q.from_user.id, q)
        ok = bool(
            invoice
            and invoice.data["until"] > time.time()
            and settings.stars.get(invoice.data["plan"]) == q.total_amount
            and invoice.data.get("checkout", q.id) == q.id
        )
        if ok:
            invoice.data = {**invoice.data, "checkout": q.id}
    await q.answer(ok=ok, error_message=None if ok else "Обновите счёт")


@dp.message(F.successful_payment)
async def paid(m):
    p = m.successful_payment
    uid = m.from_user.id
    async with Session.begin() as db:
        u = await account(db, uid)
        key = "stars:" + p.telegram_payment_charge_id
        if await db.scalar(select(Event).filter_by(key=key)):
            return
        invoice = await invoice_for(db, uid, p)
        # Delayed confirmations must use the checkout price, not a new price list.
        if invoice and invoice.data.get("checkout"):
            plan = invoice.data["plan"]
            invoice.data = {**invoice.data, "charged": key}
        else:
            plan = validate(uid, p)  # In-flight payments from the earlier bot.
        if not plan:
            db.add(
                Event(
                    uid=uid,
                    kind="payment_review",
                    key=key,
                    data={
                        "stars": p.total_amount,
                        "currency": p.currency,
                        "invoice": p.invoice_payload,
                    },
                )
            )
        else:
            await activate(db, u, plan, key, p)
    if plan:
        await m.answer("Активирован " + plan)
    else:
        await m.answer(
            "Платёж требует сверки. Не оплачивайте повторно. Напишите /paysupport и описание проблемы."
        )


async def activate(db, u, plan, key, p):
    now = datetime.now(timezone.utc)
    before = {"plan": u.plan, "expires": u.expires.isoformat() if u.expires else None}
    u.expires = (
        max(now, u.expires or now) + timedelta(days=30)
        if plan == u.plan
        else now + timedelta(days=30)
    )
    await enqueue(db, u, "sale", key)
    u.plan = plan
    await reward(db, u, "payment")
    db.add(
        Event(
            uid=u.id,
            key=key,
            kind="payment",
            data=dict(
                plan=plan,
                stars=p.total_amount,
                before=before,
                expires=u.expires.isoformat(),
                invoice=p.invoice_payload,
            ),
        )
    )


@dp.message(F.refunded_payment)
async def refunded(m):
    # Telegram reports an existing refund here. This handler never initiates one.
    payment = m.refunded_payment
    key = "stars:" + payment.telegram_payment_charge_id
    uid = m.chat.id
    async with Session.begin() as db:
        u = await account(db, uid)
        if await db.scalar(select(Event.id).filter_by(key="refund:" + key)):
            return
        original = await db.scalar(
            select(Event).filter_by(key=key, uid=uid, kind="payment")
        )
        data = original.data if original else {}
        matches = (
            payment.currency == "XTR"
            and data.get("stars") == payment.total_amount
            and data.get("invoice") == payment.invoice_payload
            and data.get("before")
        )
        current = (
            matches
            and u.plan == data["plan"]
            and u.expires
            and u.expires == datetime.fromisoformat(data["expires"])
        )
        if current:
            previous = data["before"]
            expiry = (
                datetime.fromisoformat(previous["expires"])
                if previous["expires"]
                else None
            )
            if expiry and expiry > datetime.now(timezone.utc):
                u.plan, u.expires = previous["plan"], expiry
            else:
                u.plan, u.expires = "FREE", None
        db.add(
            Event(
                uid=uid,
                key="refund:" + key,
                kind="refund" if current else "refund_review",
                data={"stars": payment.total_amount},
            )
        )


async def main(*, handle_signals=True):
    if settings.mode == "test" or not settings.app_url.startswith("https://"):
        raise ValueError("Configure production HTTPS")
    async with Bot(settings.bot_token) as bot:
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(
                text="Открыть", web_app=WebAppInfo(url=settings.app_url)
            )
        )
        await dp.start_polling(
            bot, handle_signals=handle_signals, close_bot_session=False
        )


if __name__ == "__main__":
    asyncio.run(main())
