import asyncio
import time
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from aiogram import Bot, Dispatcher, F
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    LinkPreviewOptions,
    MenuButtonWebApp,
    WebAppInfo,
)
from fastapi import HTTPException
from sqlalchemy import select

import gpt
from access import remember_username, role_for
from api import Draw, draw, zone_locked
from billing import account, offers, today_for
from catalog import PLAN_DAYS, QUESTION_ALIASES, ROOT
from models import Event, Item, Session, settings
from personal import FOCUS, StaleStep, advance, begin, portrait, prompt
from readings import QUESTIONS
from rewards import reward
from tracking import enqueue

dp = Dispatcher()
welcome_image = ROOT / "welcome.jpg"
welcome_file_id = None


def web_button(text, page=""):
    url = settings.app_url.rstrip("/") + "/" + (f"?page={page}" if page else "")
    return InlineKeyboardButton(text=text, web_app=WebAppInfo(url=url))


def web_markup(text, page=""):
    return InlineKeyboardMarkup(inline_keyboard=[[web_button(text, page)]])


def home_message(user):
    name = user.profile.get("name")
    lines = [f"✦ {settings.brand}", f"Здравствуйте{', ' + name if name else ''}!"]
    info = portrait(user.profile, today_for(user))
    if info:
        lines.append(f"{info['sign']} · {info['element']}")
    if user.profile.get("focus") in FOCUS:
        lines.append("Ваша тема: " + FOCUS[user.profile["focus"]])
    lines.extend(["", f"Ваш тариф: {user.plan}. Карта дня и гороскоп — бесплатно."])
    return "\n".join(lines), InlineKeyboardMarkup(
        inline_keyboard=[[web_button("✦ Открыть " + settings.brand)]]
    )


def free_terms(limit):
    if settings.free_unlimited_readings:
        return "На время тестирования расклады по темам на Free без ограничений."
    return f"Запросов в месяц на Free: {limit}."


def interview_message(user, limit, error=None):
    step = prompt(user.profile)
    if not step:
        return home_message(user)

    def button(label, action):
        return InlineKeyboardButton(
            text=label, callback_data=f"ob:{step['token']}:{action}"
        )

    rows = []
    stage = step["stage"]
    if stage == "intro":
        heading = f"✦ Аркана\n\nКарта дня и гороскоп — бесплатно. {free_terms(limit)}"
        rows.append([button("Начать анкету", "start")])
    elif stage == "review":
        heading = "✦ Ваш профиль"
        rows.append([button("Сохранить профиль", "save")])
    else:
        heading = f"✦ Шаг {step['index']} из {step['total']}"
        columns = 1 if stage in ("name", "birth", "focus", "status") else 2
        for i, option in enumerate(step["options"]):
            if i % columns == 0:
                rows.append([])
            mark = "✓ " if option["value"] == step["current"] else ""
            rows[-1].append(button(mark + option["label"], f"c{i}"))
    lines = [heading, "", step["title"], step["hint"]]
    if step["summary"]:
        lines.extend(["", *(f"{k}: {v}" for k, v in step["summary"].items())])
    if error:
        lines.extend(["", error])
    if stage != "intro":
        rows.append([button("Назад", "back")])
        if stage != "review":
            rows[-1].append(button("Пропустить", "skip"))
    rows.append(
        [
            button(
                "Сразу к картам" if stage == "intro" else "Выйти без сохранения", "exit"
            )
        ]
    )
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


async def free_limit(db):
    return (await db.get(Item, "plans")).data["FREE"]["limit"]


async def touch(db, uid, telegram_user=None):
    user = await account(db, uid)
    if telegram_user is not None:
        remember_username(user, telegram_user)
    return user


@dp.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def welcome(m):
    global welcome_file_id
    async with Session.begin() as db:
        u = await touch(db, m.from_user.id, m.from_user)
        begin(u, m.from_user)
        intro = u.profile.get("_setup", {}).get("stage") == "intro"
        if u.source is None:
            u.source = m.text.partition(" ")[2][:64]
            await enqueue(db, u, "lead", f"lead-{u.id}")
        text, keyboard = interview_message(u, await free_limit(db))
    if intro and welcome_image.is_file():
        try:
            sent = await m.answer_photo(
                welcome_file_id or FSInputFile(welcome_image),
                caption=text,
                reply_markup=keyboard,
            )
            if getattr(sent, "photo", None):
                welcome_file_id = sent.photo[-1].file_id
            return
        except TelegramBadRequest:
            welcome_file_id = None
    await m.answer(text, reply_markup=keyboard)


@dp.message(Command("profile"), F.chat.type == ChatType.PRIVATE)
async def setup_profile(m):
    async with Session.begin() as db:
        u = await touch(db, m.from_user.id, m.from_user)
        begin(u, m.from_user, edit=True)
        text, keyboard = interview_message(u, await free_limit(db))
    await m.answer(text, reply_markup=keyboard)


async def disable_reminders(uid, telegram_user=None):
    async with Session.begin() as db:
        u = await touch(db, uid, telegram_user)
        state = dict(u.profile.get("_setup", {}))
        if state.get("token"):
            state["draft"] = {**state["draft"], "notifications": False}
            state["token"] = uuid4().hex[:12]
        u.profile = {**u.profile, "notifications": False, "_setup": state}


@dp.message(Command("stop"), F.chat.type == ChatType.PRIVATE)
async def stop_reminders(m):
    await disable_reminders(m.from_user.id, m.from_user)
    await m.answer(
        "Напоминания выключены.", reply_markup=web_markup("Открыть профиль", "profile")
    )


@dp.callback_query(F.data == "reminders:off", F.message.chat.type == ChatType.PRIVATE)
async def unsubscribe(q):
    await disable_reminders(q.from_user.id, q.from_user)
    await q.answer("Напоминания выключены")
    try:
        await q.message.edit_reply_markup(
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [web_button("Открыть карту", "today")],
                    [web_button("Настроить напоминания", "profile")],
                ]
            )
        )
    except TelegramBadRequest:
        pass  # Telegram may no longer allow edits to an old reminder.


@dp.callback_query(F.data.startswith("ob:"), F.message.chat.type == ChatType.PRIVATE)
async def answer_button(q):
    async with Session.begin() as db:
        u = await touch(db, q.from_user.id, q.from_user)
        step = prompt(u.profile)
        token, _, action = q.data.removeprefix("ob:").partition(":")
        error = None
        try:
            if not step or token != step["token"]:
                raise StaleStep(
                    "Это старый вопрос. Нажмите «Открыть» и продолжите анкету в приложении."
                )
            value = ""
            if action.startswith("c") and action[1:].isdigit():
                value = step["options"][int(action[1:])]["value"]
                action = "answer"
            advance(u, token, action, value, zone_locked=await zone_locked(db, u))
        except IndexError:
            error = "Выберите актуальный вариант."
        except ValueError as exc:
            error = str(exc)
        if not error:
            text, keyboard = interview_message(u, await free_limit(db))
    if error:
        await q.answer(error, show_alert=True)
        return
    await q.answer()
    try:
        if q.message.photo:
            await q.message.edit_caption(caption=text, reply_markup=keyboard)
        else:
            await q.message.edit_text(text, reply_markup=keyboard)
    except TelegramBadRequest:
        await q.message.answer(text, reply_markup=keyboard)


@dp.message(Command("admin"), F.chat.type == ChatType.PRIVATE)
async def workspace(m):
    async with Session() as db:
        role = await role_for(db, m.from_user.id)
    if not role:
        await m.answer(f"Нет доступа к кабинету. Ваш Telegram ID: {m.from_user.id}")
        return
    await m.answer(
        "Кабинет команды Arcana",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[web_button("Открыть управление", "admin")]]
        ),
    )


@dp.message(Command("paysupport"), F.chat.type == ChatType.PRIVATE)
async def support(m):
    text = m.text.partition(" ")[2].strip()
    markup = web_markup("Открыть поддержку", "support")
    if not text:
        await m.answer(
            "Опишите проблему в приложении. Ответ появится в разделе «Поддержка».",
            reply_markup=markup,
        )
        return
    async with Session.begin() as db:
        await touch(db, m.from_user.id, m.from_user)
        event = Event(uid=m.from_user.id, kind="support", data={"text": text})
        db.add(event)
        await db.flush()
    await m.answer(
        f"Обращение №{event.id} принято. Сохраните квитанцию Telegram. Ответ появится в разделе «Поддержка».",
        reply_markup=markup,
    )


@dp.message(Command("plans"), F.chat.type == ChatType.PRIVATE)
async def show_plans(m):
    async with Session.begin() as db:
        user = await touch(db, m.from_user.id, m.from_user)
        plans = (await db.get(Item, "plans")).data
        ready = await gpt.ready(db)
        choices = await offers(db, user, plans, ready)
    lines = [
        f"Ваш тариф: {user.plan}",
        "",
        f"Бесплатно: карта дня, гороскоп и дневник. {free_terms(plans['FREE']['limit'])}",
        "Один запрос — расклад из трёх карт на вопрос из списка. Перечитывать можно бесплатно.",
    ]
    for code in PLAN_DAYS:
        price = f"{choices[code]['stars']} ★" if code in choices else "продажи закрыты"
        plan = plans[code]
        lines.extend(
            ["", f"{code} · {price} · ориентир {plan['rub']} ₽", plan_terms(code, plan)]
        )
    lines.extend(
        [
            "",
            "30 дней без автопродления. Оплата только в Telegram Stars. При смене тарифа остаток срока не переносится. Продление не обновляет дневной лимит."
            if choices
            else "Новые покупки сейчас недоступны.",
        ]
    )
    await m.answer(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [web_button("Сравнить тарифы", "plans")],
                [web_button("Помощь с оплатой", "support")],
            ]
        ),
    )


def plan_terms(code, plan):
    if code == "UNLIMITED":
        return f"Расклады без ограничений. Свои вопросы Медиуму: до {plan['gpt_limit']} ответов в день."
    return f"Запросов в день: {plan['limit']}."


async def current_offer(db, user, plan):
    plans = (await db.get(Item, "plans")).data
    return (await offers(db, user, plans, await gpt.ready(db))).get(plan)


async def make_invoice(uid, plan, shown=None):
    payload = f"invoice:{uuid4()}"
    async with Session.begin() as db:
        user = await account(db, uid)
        if plan == "GPT_CREDIT":
            cost = settings.free_gpt_credit_stars
            quote = {"current_plan": user.plan, "stars": cost, "limit": 1, "gpt_limit": 1}
            if shown is not None and shown != quote:
                raise HTTPException(409, "Условия изменились. Обновите страницу.")
        else:
            quote = await current_offer(db, user, plan)
            if not quote or (shown is not None and quote != shown):
                raise HTTPException(
                    409,
                    "Условия изменились или тариф недоступен. Обновите тарифы перед оплатой.",
                )
            cost = quote["stars"]
        terms = plan_terms(plan, quote)
        if plan == "GPT_CREDIT":
            terms = "Один ответ Медиума на один вопрос. При ошибке запрос не расходуется."
        elif plan == user.plan:
            terms += " Продление не обновляет лимит сегодня."
        elif user.plan != "FREE":
            terms += f" Заменит {user.plan} без переноса оставшегося срока."
        db.add(
            Event(
                uid=uid,
                kind="invoice",
                key=payload,
                data={
                    "plan": plan,
                    "stars": cost,
                    "quote": quote,
                    "until": time.time() + 1800,
                },
            )
        )
    try:
        async with Bot(settings.bot_token) as bot:
            return await bot.create_invoice_link(
                title="GPT_CREDIT" if plan == "GPT_CREDIT" else plan,
                description=(f"Один ответ Медиума. {terms}" if plan == "GPT_CREDIT" else f"30 дней, без автопродления. {terms}"),
                payload=payload,
                currency="XTR",
                prices=[LabeledPrice(label=plan, amount=cost)],
            )
    except (TelegramAPIError, TimeoutError):
        async with Session.begin() as db:
            failed = await db.scalar(
                select(Event)
                .filter_by(uid=uid, key=payload, kind="invoice")
                .with_for_update()
            )
            if failed and not failed.data.get("checkout"):
                failed.data = {**failed.data, "failure": "link"}
        raise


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
        user = await touch(db, q.from_user.id, q.from_user)
        invoice = await invoice_for(db, q.from_user.id, q)
        if invoice and invoice.data.get("plan") == "GPT_CREDIT":
            ok = bool(
                invoice.data.get("checkout", q.id) == q.id
                and invoice.data.get("until", 0) > time.time()
                and invoice.data.get("stars") == q.total_amount
                and invoice.data.get("charged") is None
                and q.currency == "XTR"
            )
            if ok:
                invoice.data = {**invoice.data, "checkout": q.id, "checkout_until": time.time() + 90}
            await q.answer(ok=ok, error_message=None if ok else "Обновите счёт")
            return
        ok = bool(
            invoice
            and invoice.data["plan"] in PLAN_DAYS
            and invoice.data["until"] > time.time()
            and invoice.data.get("checkout", q.id) == q.id
        )
        if ok:
            # Recheck advertised quotas and plan changes before Telegram can charge.
            quote = await current_offer(db, user, invoice.data["plan"])
            ok = (
                quote is not None
                and quote["stars"] == q.total_amount
                and invoice.data.get("quote", quote) == quote
            )
        if ok:
            # Serialize overlapping purchases while waiting for Telegram's confirmation.
            ok = not await db.scalar(
                select(Event.id)
                .where(
                    Event.uid == user.id,
                    Event.kind == "invoice",
                    Event.id != invoice.id,
                    Event.data["charged"].as_string().is_(None),
                    Event.data["checkout_until"].as_float() > time.time(),
                )
                .limit(1)
            )
        if ok:
            invoice.data = {
                **invoice.data,
                "checkout": q.id,
                "checkout_until": time.time() + 90,
                "failure": None,
            }
        elif invoice and not invoice.data.get("checkout"):
            invoice.data = {**invoice.data, "failure": "checkout"}
    await q.answer(ok=ok, error_message=None if ok else "Обновите счёт")


@dp.message(F.successful_payment)
async def paid(m):
    p = m.successful_payment
    uid = m.from_user.id
    async with Session.begin() as db:
        u = await touch(db, uid, m.from_user)
        key = "stars:" + p.telegram_payment_charge_id
        if await db.scalar(select(Event).filter_by(key=key)):
            return
        invoice = await invoice_for(db, uid, p)
        # Delayed confirmations must use the checkout price, not a new price list.
        if (
            invoice
            and invoice.data.get("plan") == "GPT_CREDIT"
            and invoice.data.get("checkout")
        ):
            # One-off credit payment; quota usage is settled by the GPT worker.
            plan = "GPT_CREDIT"
            credit = Event(uid=uid, kind="payment_credit", key=key, data={
                "stars": p.total_amount, "invoice": p.invoice_payload, "used": False,
            })
            db.add(credit)
            await db.flush()
            invoice.data = {**invoice.data, "charged": key}
        elif (
            invoice
            and invoice.data.get("checkout")
            and invoice.data.get("plan") in PLAN_DAYS
        ):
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
            if plan != "GPT_CREDIT":
                await activate(db, u, plan, key, p)
    if plan == "GPT_CREDIT":
        await m.answer("Оплата принята. Вы можете задать свой вопрос и выбрать три карты.")
    elif plan:
        await m.answer("Активирован " + plan)
    else:
        await m.answer(
            "Платёж требует сверки. Не оплачивайте повторно.",
            reply_markup=web_markup("Помощь с оплатой", "support"),
        )


async def activate(db, u, plan, key, p):
    now = datetime.now(UTC)
    before = {"plan": u.plan, "expires": u.expires.isoformat() if u.expires else None}
    start = max(now, u.expires or now) if plan == u.plan else now
    u.expires = start + timedelta(days=PLAN_DAYS[plan])
    await enqueue(db, u, "sale", key)
    u.plan = plan
    await reward(db, u, "payment")
    db.add(
        Event(
            uid=u.id,
            key=key,
            kind="payment",
            data={
                "plan": plan,
                "stars": p.total_amount,
                "currency": p.currency,
                "before": before,
                "expires": u.expires.isoformat(),
                "invoice": p.invoice_payload,
            },
        )
    )


@dp.message(F.refunded_payment)
async def refunded(m):
    # Telegram reports an existing refund here. This handler never initiates one.
    payment = m.refunded_payment
    key = "stars:" + payment.telegram_payment_charge_id
    uid = m.chat.id
    async with Session.begin() as db:
        u = await touch(db, uid, m.from_user)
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
            if expiry and expiry > datetime.now(UTC):
                u.plan, u.expires = previous["plan"], expiry
            else:
                u.plan, u.expires = "FREE", None
        db.add(
            Event(
                uid=uid,
                key="refund:" + key,
                kind="refund" if current else "refund_review",
                data={
                    "stars": payment.total_amount,
                    "currency": payment.currency,
                    "plan": data.get("plan"),
                },
            )
        )


@dp.message(Command("medium", "gpt"), F.chat.type == ChatType.PRIVATE)
async def ask_gpt(m):
    question = m.text.partition(" ")[2].strip()
    async with Session.begin() as db:
        user = await touch(db, m.from_user.id, m.from_user)
        access = await gpt.status(db, user)
    rows = [
        [
            web_button(
                "✦ Открыть " + settings.brand, "gpt" if access["paid"] else "plans"
            )
        ]
    ]
    if user.plan != "UNLIMITED":
        text = "Свой вопрос Медиуму можно задать только на тарифе Unlimited. Вопрос не отправлен."
    elif not access["ready"]:
        text = "Медиум сейчас недоступен. Обычные расклады работают."
    elif not access["paid"]:
        text = "Платёж не подтверждён. Не платите повторно."
        rows = [[web_button("Помощь с оплатой", "support")]]
    elif access["busy"]:
        text = "Медиум уже готовит ответ."
    elif not access["limit"]:
        text = "Ответы Медиума временно отключены."
    elif access["blocked"]:
        text = "Лимит попыток исчерпан."
        rows = [[web_button("Открыть поддержку", "support")]]
    elif not access["left"]:
        text = "Лимит ответов Медиума исчерпан. Сохранённые ответы доступны в истории."
        rows = [[web_button("Открыть историю", "journal")]]
    elif not question or len(question) > 500:
        text = (
            f"Осталось ответов Медиума: {access['left']}. Задайте вопрос в приложении, например: "
            "«Что поможет мне решиться на перемены?»"
        )
        rows = [[web_button("Задать вопрос Медиуму", "gpt")]]
    elif QUESTION_ALIASES.get(question, question) in QUESTIONS:
        text = (
            "Этот вопрос уже есть в авторской колоде. Откройте его в приложении "
            "и при желании добавьте разбор Медиума под результатом."
        )
    else:
        key = uuid4().hex
        rows.insert(
            0,
            [
                InlineKeyboardButton(
                    text="Три карты · 1 ответ Медиума", callback_data=f"gpt:{key}:3"
                )
            ],
        )
        await m.reply(
            f"Осталось ответов Медиума: {access['left']}.\n\n"
            "Бот вытянет три карты, а Медиум свяжет их с вашим вопросом. Нажимая кнопку, вы разрешаете "
            "передать OpenAI текст вопроса, язык, карты, день и знак зодиака, если он указан. "
            "Ответ сохранится в истории. Без нажатия ничего не отправится.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )
        return
    await m.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("gpt:"), F.message.chat.type == ChatType.PRIVATE)
async def confirm_gpt(q):
    original = getattr(q.message, "reply_to_message", None)
    try:
        _, raw_key, count = q.data.split(":")
        key = UUID(raw_key)
        if (
            count != "3"
            or not original
            or not original.from_user
            or original.from_user.id != q.from_user.id
            or not original.text
            or time.time() - q.message.date.timestamp() > 900
        ):
            raise ValueError
        question = original.text.partition(" ")[2].strip()
        if (
            not 0 < len(question) <= 500
            or QUESTION_ALIASES.get(question, question) in QUESTIONS
        ):
            raise ValueError
    except ValueError:
        await q.answer(
            "Этот вопрос устарел. Задайте новый в приложении.", show_alert=True
        )
        await q.message.answer(
            "Медиум", reply_markup=web_markup("Задать вопрос", "gpt")
        )
        return
    await q.answer()
    try:
        result = await draw(
            Draw(
                key=key,
                spread="Три карты",
                picks=[0, 1, 2],
                question=question,
                consent=True,
            ),
            q.from_user.id,
        )
    except HTTPException as exc:
        await q.message.answer(str(exc.detail))
        return
    cards = "\n".join(
        f"{c['position']}: {c['name']}" + (" (перевёрнутая)" if c["reversed"] else "")
        for c in result["cards"]
    )
    text = f"✦ {result['spread']} · Медиум\n{cards}\n\n{result['answer']}"
    options = {
        "reply_markup": InlineKeyboardMarkup(
            inline_keyboard=[[web_button("Открыть историю", "journal")]]
        ),
        "link_preview_options": LinkPreviewOptions(is_disabled=True),
    }
    try:
        await q.message.edit_text(text, **options)
    except TelegramBadRequest:
        await q.message.answer(text, **options)


@dp.message(F.chat.type == ChatType.PRIVATE, F.text)
async def answer_text(m):
    command = m.text.split("@", 1)[0].lower()
    if command.startswith("/") and command not in ("/skip", "/cancel"):
        await m.answer(
            "Выберите действие",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [web_button("Открыть " + settings.brand)],
                    [web_button("Поддержка", "support")],
                ]
            ),
        )
        return
    async with Session.begin() as db:
        user = await touch(db, m.from_user.id, m.from_user)
        step = prompt(user.profile)
        if m.message_id <= user.profile.get("_last_input", 0):
            return
        error = None
        if step:
            action = {"/skip": "skip", "/cancel": "exit"}.get(command, "answer")
            try:
                advance(
                    user,
                    step["token"],
                    action,
                    m.text,
                    zone_locked=await zone_locked(db, user),
                )
            except ValueError as exc:
                error = str(exc)
            user.profile = {**user.profile, "_last_input": m.message_id}
        text, keyboard = interview_message(user, await free_limit(db), error)
    await m.answer(text, reply_markup=keyboard)


async def main(*, handle_signals=True):
    if settings.mode == "test" or not settings.app_url.startswith("https://"):
        raise ValueError("Configure production HTTPS")
    async with Bot(settings.bot_token) as bot:
        # Keep legacy handlers for old messages, but expose only the Mini App.
        await bot.delete_my_commands()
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
