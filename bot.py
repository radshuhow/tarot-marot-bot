from tracking import enqueue
from rewards import reward
import asyncio
from datetime import datetime, timedelta, timezone
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    WebAppInfo,
    LabeledPrice,
)
from sqlalchemy import select
from models import settings, Session, Event
from api import account

dp = Dispatcher()


@dp.message(CommandStart())
async def welcome(m):
    async with Session.begin() as db:
        u = await account(db, m.from_user.id)
        if u.source is None:
            u.source = m.text.partition(" ")[2][:64]
            u.profile = {**u.profile, "language": m.from_user.language_code or "ru"}
            await enqueue(db, u, "lead", f"lead-{u.id}")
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
        f"✦ {settings.brand}\nВыберите карту дня, узнайте гороскоп или задайте вопрос. Бесплатно доступны три расклада в месяц. Результаты предназначены для развлечения.",
        reply_markup=keyboard,
    )


@dp.message(Command("paysupport"))
async def support(m):
    async with Session.begin() as db:
        await account(db, m.from_user.id)
        db.add(Event(uid=m.from_user.id, kind="support", data={"text": m.text}))
    await m.answer("Обращение сохранено. Сохраните квитанцию Telegram.")


async def make_invoice(uid, plan):
    cost = settings.stars[plan]
    async with Bot(settings.bot_token) as bot:
        return await bot.create_invoice_link(
            title=plan,
            description="30 дней без автопродления",
            payload=f"{uid}:{plan}:{cost}",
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


@dp.pre_checkout_query()
async def checkout(q):
    ok = bool(validate(q.from_user.id, q))
    await q.answer(ok=ok, error_message=None if ok else "Обновите счёт")


@dp.message(F.successful_payment)
async def paid(m):
    p = m.successful_payment
    uid = m.from_user.id
    plan = validate(uid, p)
    if not plan:
        raise ValueError("Payment requires reconciliation")
    async with Session.begin() as db:
        u = await account(db, uid)
        key = "stars:" + p.telegram_payment_charge_id
        if await db.scalar(select(Event).filter_by(key=key)):
            return
        now = datetime.now(timezone.utc)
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
                uid=uid,
                key=key,
                kind="payment",
                data=dict(plan=plan, stars=p.total_amount),
            )
        )
    await m.answer("Активирован " + plan)


async def main():
    if settings.mode == "test" or not settings.app_url.startswith("https://"):
        raise ValueError("Configure production HTTPS")
    await dp.start_polling(Bot(settings.bot_token))


if __name__ == "__main__":
    asyncio.run(main())
