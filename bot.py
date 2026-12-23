import asyncio
import time
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from aiogram import Bot, Dispatcher, F
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    BotCommand,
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


def home_message(user):
    name = user.profile.get("name")
    lines = [f"✦ {settings.brand}", f"Здравствуйте{', ' + name if name else ''}!"]
    info = portrait(user.profile, today_for(user))
    if info:
        lines.append(f"{info['sign']} · {info['element']} · Число пути {info['path']}")
    if user.profile.get("focus") in FOCUS:
        lines.append("Ваша тема: " + FOCUS[user.profile["focus"]])
    lines.extend(
        [
            "",
            f"Ваш тариф: {user.plan}. Карта дня и гороскоп — бесплатно. Бонус дня даёт ещё один обычный расклад.",
            "Выберите готовый вопрос и прочитайте совет карт. Вечером вернитесь в дневник и отметьте, что пригодилось.",
            "",
            "Свой вопрос с деталями — /gpt. Сравнить тарифы — /plans.",
            "Карты помогают подумать, но не предсказывают будущее.",
            "Анкета — /profile · Выключить напоминания — /stop",
        ]
    )
    return "\n".join(lines), InlineKeyboardMarkup(
        inline_keyboard=[
            [web_button("✦ Открыть " + settings.brand)],
            [
                web_button("Карта дня", "today"),
                web_button("Задать вопрос", "questions"),
            ],
            [web_button("Мой дневник", "journal"), web_button("Профиль", "profile")],
            [web_button("Расклад с GPT", "gpt"), web_button("Тарифы", "plans")],
        ]
    )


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
        heading = f"✦ {settings.brand}\n\nКарта дня и гороскоп — бесплатно. Запросов в месяц на Free: {limit}. Ещё один можно получать каждый день как бонус."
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


@dp.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def welcome(m):
    global welcome_file_id
    async with Session.begin() as db:
        u = await account(db, m.from_user.id)
        begin(u, m.from_user)
        remember_username(u, m.from_user)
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
        u = await account(db, m.from_user.id)
        begin(u, m.from_user, edit=True)
        text, keyboard = interview_message(u, await free_limit(db))
    await m.answer(text, reply_markup=keyboard)


@dp.message(Command("stop"), F.chat.type == ChatType.PRIVATE)
async def stop_reminders(m):
    async with Session.begin() as db:
        u = await account(db, m.from_user.id)
        state = dict(u.profile.get("_setup", {}))
        if state.get("token"):
            state["draft"] = {**state["draft"], "notifications": False}
            state["token"] = uuid4().hex[:12]
        u.profile = {**u.profile, "notifications": False, "_setup": state}
    await m.answer("Напоминания выключены. Настройки и анкета — /profile.")


@dp.callback_query(F.data.startswith("ob:"), F.message.chat.type == ChatType.PRIVATE)
async def answer_button(q):
    async with Session.begin() as db:
        u = await account(db, q.from_user.id)
        step = prompt(u.profile)
        token, _, action = q.data.removeprefix("ob:").partition(":")
        error = None
        try:
            if not step or token != step["token"]:
                raise StaleStep("Это старый вопрос. Откройте /start для продолжения.")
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
    markup = InlineKeyboardMarkup(
        inline_keyboard=[[web_button("Мои обращения", "profile")]]
    )
    if not text:
        await m.answer(
            "Пришлите /paysupport и описание проблемы одним сообщением. Не отправляйте пароли или банковские данные. Ответы появятся в профиле в разделе «Мои обращения».",
            reply_markup=markup,
        )
        return
    async with Session.begin() as db:
        await account(db, m.from_user.id)
        event = Event(uid=m.from_user.id, kind="support", data={"text": text})
        db.add(event)
        await db.flush()
    await m.answer(
        f"Обращение №{event.id} принято. Сохраните квитанцию Telegram. Ответ появится в профиле в разделе «Мои обращения».",
        reply_markup=markup,
    )


@dp.message(Command("plans"), F.chat.type == ChatType.PRIVATE)
async def show_plans(m):
    async with Session.begin() as db:
        user = await account(db, m.from_user.id)
        plans = (await db.get(Item, "plans")).data
        ready = await gpt.ready(db)
        choices = await offers(db, user, plans, ready)
    lines = [
        f"Ваш тариф: {user.plan}",
        "",
        f"Бесплатно: карта дня, гороскоп и дневник. На FREE обычных раскладов в месяц: {plans['FREE']['limit']}.",
        "Обычный расклад даёт значения карт по готовому вопросу. Его можно сохранить и перечитать бесплатно.",
    ]
    if any(q["gpt_limit"] for q in choices.values()) or (
        ready and plans[user.plan].get("gpt_limit")
    ):
        lines.extend(
            [
                "",
                "С GPT можно описать свою ситуацию. Например: «Мне предлагают новую работу. Как обсудить гибкий график?» Вы получите разбор карт и пример следующего шага.",
                "Свой вопрос, уточнение или план из трёх шагов — по одному ответу GPT. Бонусы их не заменяют.",
            ]
        )
    else:
        lines.append("Сейчас GPT не предлагается. Обычные расклады работают.")
    goals = {
        "DAY": "Попробовать на 24 часа",
        "BASIC": "Базовые расклады каждый день",
        "PREMIUM": "Все расклады, совместимость и нумерология",
        "VIP": "Все практики для нескольких тем в день",
    }
    for key, goal in goals.items():
        if key not in choices:
            continue
        quote = choices[key]
        counts = f"Обычных: {quote['limit']}"
        if quote["gpt_limit"]:
            counts += f" · GPT: {quote['gpt_limit']}"
        lines.extend(
            [
                "",
                f"{key} · {quote['stars']} ★ · {goal}",
                counts + (" за весь срок." if key == "DAY" else " в день, 30 дней."),
            ]
        )
    lines.extend(
        [
            "",
            "Оплата в Telegram Stars, без автопродления. При смене тарифа остаток срока не переносится. Продление не обновляет дневной лимит."
            if choices
            else "Новые покупки сейчас недоступны. Помощь — /paysupport.",
        ]
    )
    await m.answer(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [web_button("Сравнить тарифы", "plans")],
                [web_button("Готовые вопросы", "questions")],
            ]
        ),
    )


async def current_offer(db, user, plan):
    plans = (await db.get(Item, "plans")).data
    return (await offers(db, user, plans, await gpt.ready(db))).get(plan)


async def make_invoice(uid, plan, shown=None):
    payload = f"invoice:{uuid4()}"
    async with Session.begin() as db:
        user = await account(db, uid)
        quote = await current_offer(db, user, plan)
        if not quote or (shown is not None and quote != shown):
            raise HTTPException(
                409,
                "Условия изменились или тариф недоступен. Обновите тарифы перед оплатой.",
            )
        cost = quote["stars"]
        duration = "24 часа с момента оплаты" if plan == "DAY" else "30 дней"
        terms = f"Обычные расклады: {quote['limit']}"
        if quote["gpt_limit"]:
            terms += f", ответы GPT: {quote['gpt_limit']}"
        else:
            terms += ", без GPT"
        terms += " за весь срок" if plan == "DAY" else " в день"
        if plan == user.plan:
            terms += ". Продление не обновляет лимит сегодня"
        elif user.plan != "FREE":
            terms += f". Заменит {user.plan} без переноса оставшегося срока"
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
                title="GPT на 24 часа" if plan == "DAY" else plan,
                description=f"{duration}, без автопродления. {terms}.",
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
        user = await account(db, q.from_user.id)
        invoice = await invoice_for(db, q.from_user.id, q)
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
        u = await account(db, uid)
        key = "stars:" + p.telegram_payment_charge_id
        if await db.scalar(select(Event).filter_by(key=key)):
            return
        invoice = await invoice_for(db, uid, p)
        # Delayed confirmations must use the checkout price, not a new price list.
        if (
            invoice
            and invoice.data.get("checkout")
            and invoice.data.get("plan") in PLAN_DAYS
        ):
            plan = invoice.data["plan"]
            invoice.data = {**invoice.data, "charged": key}
        else:
            plan = validate(uid, p)  # In-flight payments from the earlier bot.
        if plan == "DAY" and u.plan != "FREE":
            plan = None  # Never replace a longer subscription with a late pass.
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
        await m.answer(
            "GPT на 24 часа активирован. Открыть расклад — /gpt"
            if plan == "DAY"
            else "Активирован " + plan
        )
    else:
        await m.answer(
            "Платёж требует сверки. Не оплачивайте повторно. Напишите /paysupport и описание проблемы."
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


@dp.message(Command("gpt"), F.chat.type == ChatType.PRIVATE)
async def ask_gpt(m):
    question = m.text.partition(" ")[2].strip()
    async with Session.begin() as db:
        user = await account(db, m.from_user.id)
        access = await gpt.status(db, user)
    rows = [[web_button("К раскладам", "questions"), web_button("Тарифы", "plans")]]
    if not access["ready"]:
        text = "GPT сейчас недоступен. Карта дня и обычные расклады работают без него."
    elif user.plan != "FREE" and not access["paid"]:
        text = "Платёж не подтверждён. Не платите повторно, напишите /paysupport."
    elif not access["paid"]:
        text = (
            "Ваш вопрос пока никуда не отправлен.\n\n"
            "В обычном раскладе вы читаете значения карт по готовой теме. "
            "GPT свяжет карты с вашей ситуацией и предложит следующий шаг. "
            "Например, как заговорить о совместных планах, если вы часто спорите.\n\n"
            "Один разбор — один ответ GPT. Нужна подтверждённая оплата в Stars и ваше согласие. "
            "Бонусы действуют только на обычные расклады. Варианты — /plans."
        )
    elif access["busy"]:
        text = "Ваш ответ GPT уже готовится."
    elif not access["limit"]:
        text = "В вашем тарифе нет ответов GPT. Сравнить условия — /plans."
    elif access["blocked"] or not access["left"]:
        text = "Лимит GPT исчерпан. Сохранённые ответы доступны в истории."
    elif not question or len(question) > 500:
        text = (
            f"Осталось запросов GPT: {access['left']}. Пришлите вопрос до 500 знаков, например:\n\n"
            "/gpt Что поможет мне решиться на перемены?\n\n"
            "Не указывайте имена, даты рождения и контакты. Я попрошу подтвердить отправку."
        )
    elif QUESTION_ALIASES.get(question, question) in QUESTIONS:
        text = (
            "Этот вопрос уже есть в авторской колоде. Откройте его в приложении "
            "и при желании добавьте разбор GPT под результатом."
        )
    else:
        key = uuid4().hex
        rows.insert(
            0,
            [
                InlineKeyboardButton(
                    text=f"{label} · 1 GPT", callback_data=f"gpt:{key}:{n}"
                )
                for label, n in (("Одна карта", 1), ("Три карты", 3))
            ],
        )
        await m.reply(
            f"Осталось запросов GPT: {access['left']}.\n\n"
            "Бот вытянет карты, а GPT свяжет их с вашим вопросом. Нажимая кнопку, вы разрешаете "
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
            count not in {"1", "3"}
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
        await q.answer("Откройте новый вопрос командой /gpt", show_alert=True)
        return
    await q.answer()
    try:
        result = await draw(
            Draw(
                key=key,
                spread="Одна карта" if count == "1" else "Три карты",
                picks=list(range(int(count))),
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
    text = f"✦ {result['spread']} · GPT\n{cards}\n\n{result['answer']}\n\nДля размышления, не предсказание."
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
            "Меню — /start. Расклад — /gpt. Тарифы — /plans. Анкета — /profile. Поддержка — /paysupport."
        )
        return
    async with Session.begin() as db:
        user = await account(db, m.from_user.id)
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
        await bot.set_my_commands(
            commands=[
                BotCommand(
                    command="start", description="Открыть меню и продолжить анкету"
                ),
                BotCommand(
                    command="gpt", description="Задать свой вопрос картам с GPT"
                ),
                BotCommand(
                    command="plans", description="За что платить и как выбрать тариф"
                ),
                BotCommand(command="profile", description="Настроить профиль"),
                BotCommand(command="stop", description="Выключить напоминания"),
                BotCommand(command="paysupport", description="Помощь с оплатой"),
            ]
        )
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
