"""Browser release checks on an isolated database, never on a configured server."""

import os
import re
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from playwright.sync_api import expect, sync_playwright

from catalog import ROOT

OUT = ROOT / "screenshots/release"


@contextmanager
def standalone(database, *, sample=False):
    env = dict(
        os.environ,
        MODE="test",
        FREE_UNLIMITED_READINGS="false",
        BOT_TOKEN="",
        AI_KEY="",
        ADMIN_IDS="[1]",
        KEITARO_URL="",
        BOT_NAME="",
        STARS="{}",
        PYTHONUTF8="1",
        DATABASE_URL=f"sqlite+aiosqlite:///{database.as_posix()}",
    )
    subprocess.run([sys.executable, "seed.py"], cwd=ROOT, env=env, check=True)
    if sample:
        subprocess.run([sys.executable, "demo_data.py"], cwd=ROOT, env=env, check=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    with subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "api:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=ROOT,
        env=env,
    ) as process:
        try:
            with httpx.Client(trust_env=False) as http:
                for _ in range(150):
                    if process.poll() is not None:
                        raise RuntimeError("Test API exited")
                    try:
                        if http.get(url + "/api/health").is_success:
                            break
                    except httpx.ConnectError:
                        pass
                    time.sleep(0.15)
                else:
                    raise RuntimeError(
                        "Test API did not start. Check the frontend build."
                    )
            yield url
        finally:
            if process.poll() is None:
                process.terminate()


def exercise(browser, url):
    errors = []
    page = browser.new_page(
        viewport={"width": 390, "height": 844}, timezone_id="Europe/Moscow"
    )
    page.set_default_timeout(7000)
    page.add_init_script(
        "Object.defineProperty(navigator, 'clipboard', {value: "
        "{writeText: async text => {window.copied = text}}})"
    )
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on(
        "response",
        lambda res: (
            errors.append(f"{res.status}: {res.url}") if res.status >= 400 else None
        ),
    )

    def click(text):
        page.get_by_text(text, exact=True).first.click()

    def shot(name):
        page.evaluate("document.fonts.ready")
        page.wait_for_function(
            "Array.from(document.images).every(i=>i.complete && i.naturalWidth>0)"
        )
        page.wait_for_timeout(550)
        assert page.evaluate("document.body.scrollWidth<=innerWidth"), name
        assert not re.search(
            r"/(paysupport|start|profile|admin|stop|medium|plans|gpt|skip|cancel)\b",
            page.locator("body").inner_text(),
        ), name
        assert not errors, errors
        page.screenshot(path=OUT / f"{name}.png", animations="disabled")

    page.goto(url)
    page.get_by_text("Давайте знакомиться").wait_for()
    shot("welcome")
    click("Начать анкету")
    page.get_by_label("Как к вам обращаться?").fill("Алиса")
    click("Дальше")
    click("Женский")
    page.get_by_label("Когда вы родились?").fill("1995-02-15")
    click("Дальше")
    click("Без отношений")
    page.reload()
    page.get_by_text("Что сейчас важнее всего?").wait_for()
    shot("topics")
    page.set_viewport_size({"width": 320, "height": 740})
    shot("topics-320")
    click("Любовь и отношения")
    expect(page.get_by_text("Русский", exact=True)).to_have_count(0)
    page.get_by_text("Какой у вас часовой пояс?").wait_for()
    click("Дальше")
    click("Без напоминаний")
    page.get_by_text("Всё верно?").wait_for()
    shot("review")
    page.set_viewport_size({"width": 390, "height": 844})
    click("Сохранить профиль")
    page.get_by_text("Здравствуйте, Алиса!").wait_for()
    expect(page.locator(".suggest strong")).to_have_text(
        re.compile("встречу|привлечь|будущая любовь", re.IGNORECASE)
    )
    page.get_by_text("Выбрать карту", exact=True).wait_for()
    shot("home")
    for w, h in [(1366, 855), (320, 740)]:
        page.set_viewport_size({"width": w, "height": h})
        shot(f"home-{w}")
    page.set_viewport_size({"width": 390, "height": 844})
    expect(page.locator(".practice-list")).not_to_contain_text(
        re.compile("Бонус|Библиотека|Совместимость|GPT|Медиум")
    )
    click("Тарифы")
    click("Помощь с оплатой")
    page.get_by_label("Чем вам помочь?").fill("Проверьте оплату тарифа")
    click("Отправить обращение")
    expect(page.locator(".oracle-answer")).to_contain_text("Проверьте оплату тарифа")
    expect(page.get_by_role("button", name="Отправить обращение")).to_be_disabled()
    page.get_by_role("button", name="Назад", exact=True).click()
    expect(page.locator(".offer-name b")).to_have_text(
        ["FREE", "BASIC", "PREMIUM", "VIP", "UNLIMITED"]
    )
    for code in ["BASIC", "PREMIUM", "VIP", "UNLIMITED", "FREE"]:
        page.locator(f"[data-plan={code}] .offer-label").click()
        click(f"Попробовать {code} в демо")
        expect(page.locator(".balance")).to_contain_text(code)
    click("Сегодня")
    page.locator(".suggest").click()
    expect(page.locator(".deck button")).to_have_count(78)
    click("Сегодня")
    click("Выбрать карту")
    click("Перемешать")
    shot("deck")
    page.get_by_role("button", name="Карта 1", exact=True).click()
    page.get_by_text("Совет на день", exact=True).wait_for()
    expect(page.locator(".reflection")).to_have_count(0)
    answer = page.locator(".insight").inner_text()
    shot("reading")
    click("В избранное")
    page.get_by_text("В избранном", exact=True).wait_for()
    page.reload()
    click("Открыть карту")
    assert page.locator(".insight").inner_text() == answer
    click("История")
    shot("history")
    click("Медиум")
    page.get_by_text("Здесь появятся личные расклады", exact=False).wait_for()
    click("Избранное")
    page.locator(".journal").click()
    click("В избранном")
    page.get_by_text("В избранное", exact=True).wait_for()
    page.get_by_role("button", name="Назад", exact=True).click()
    page.get_by_text("Нажмите «В избранное»", exact=False).wait_for()
    click("Сегодня")
    click("Нумерология")
    expect(page.locator(".offer")).to_have_count(5)
    click("Пример без списания")
    page.locator(".numbers .guide-step").wait_for()
    assert page.request.get(url + "/api/me").json()["left"] == 3
    click("Расклады")
    click("Любовь и отношения")
    shot("questions")
    page.get_by_role("searchbox").fill("чувствует")
    click("Что человек чувствует ко мне?")
    shot("spreads")
    for i in [1, 2, 3]:
        page.get_by_role("button", name=f"Карта {i}", exact=True).click()
    click("Получить ответ")
    expect(page.locator("figure")).to_have_count(3)
    expect(page.locator(".position-list details[open]")).to_have_count(3)
    expect(page.locator("article")).not_to_contain_text(
        re.compile("Что можно сделать сейчас|Авторская трактовка|Нажмите на карту")
    )
    shot("three")
    page.get_by_label("Текст заметки").fill("Сегодня попробую сделать первый шаг.")
    click("Сохранить заметку")
    page.get_by_text("Заметка сохранена", exact=True).wait_for()
    shot("reflection")
    click("История")
    click("Заметки")
    page.get_by_role("searchbox").fill("первый шаг")
    page.locator(".journal").click()
    expect(page.get_by_label("Текст заметки")).to_have_value(
        "Сегодня попробую сделать первый шаг."
    )
    click("Профиль")
    page.get_by_text("Водолей", exact=True).wait_for()
    shot("profile")
    click("Поддержка")
    expect(page.locator(".oracle-answer")).to_have_count(1)
    page.set_viewport_size({"width": 320, "height": 740})
    shot("support-320")
    page.set_viewport_size({"width": 390, "height": 844})
    page.get_by_role("button", name="Назад", exact=True).click()
    page.locator("[name=birth]").fill("")
    click("Сохранить профиль")
    page.get_by_text("Профиль сохранён", exact=True).wait_for()
    click("Управление")
    page.locator(".desk-population").wait_for()
    click("В профиль")
    page.goto(url + "/?page=support")
    expect(page.locator(".oracle-answer")).to_contain_text("Проверьте оплату тарифа")

    click("Сегодня")
    click("Нумерология")
    click("Попробовать PREMIUM в демо")
    click("Продолжить расклад")
    page.locator("[name=birth]").fill("1994-06-09")
    click("Сохранить профиль")
    click("Показать результат")
    page.locator(".numbers .guide-step").wait_for()
    shot("numbers")
    click("Почему именно эта тема?")
    expect(page.locator(".guide-basis")).to_contain_text("Число имени")
    click("Сегодня")
    click("Гороскоп")
    click("Показать результат")
    page.locator(".horoscope .guide-step").wait_for()
    shot("sky")
    expect(page.locator(".guide-basis, .reflection")).to_have_count(0)
    expect(page.locator("main")).not_to_contain_text(
        re.compile("UTC|Почему именно эта тема|GPT")
    )
    page.goto(url + "/?page=today")
    expect(page.locator(".insight")).to_have_text(
        answer.replace("\n", " "), use_inner_text=True
    )
    page.goto(url + "/?page=profile")
    click("Пройти анкету заново")
    click("Сразу к картам")
    page.get_by_text("Здравствуйте, Алиса!").wait_for()
    exercise_paid_ui(page, url, click, shot)
    assert not errors, errors
    page.close()


def exercise_paid_ui(page, url, click, shot):
    """Browser-only fixtures; no test switch exists on the production server."""
    me = page.request.get(url + "/api/me").json()
    me.update(test=False, demo_plans=False, ai=True)
    me["gpt"].update(ready=True, paid=True, left=3, limit=10)
    result = next(r for r in me["history"] if len(r["cards"]) == 3)
    sections = [
        {
            "title": "Суть",
            "text": "Начните с небольшого дела, которое можно завершить за вечер.",
        },
        {
            "title": "Как это связано",
            "text": "Маг напоминает о навыках, Отшельник помогает выбрать свой ритм, а Звезда возвращает к долгой цели.",
        },
        {
            "title": "Что попробовать",
            "text": "Выберите один инструмент и сделайте первый набросок.",
        },
    ]
    calls = []

    def post(route):
        data = route.request.post_data_json
        assert data["consent"] is True
        if route.request.url.endswith("/read"):
            assert data["spread"] == "Три карты" and data["picks"] == [0, 1, 2]
            for card, card_id, name in zip(
                result["cards"], [1, 9, 17], ["Маг", "Отшельник", "Звезда"]
            ):
                card.update(id=card_id, name=name, theme="")
            result.update(
                source="ai",
                question=data["question"],
                sections=sections,
                answer="\n".join(s["text"] for s in sections),
            )
        else:
            assert data["mode"] == "steps"
            result["insights"] = [
                {
                    "mode": "steps",
                    "followup": "",
                    "sections": [
                        {
                            "title": "Три шага",
                            "text": "1. Найдите спокойное место.\n2. Поставьте таймер на 15 минут.\n3. Отметьте, что захотелось продолжить.",
                        }
                    ],
                }
            ]
        calls.append(data)
        me["gpt"]["left"] -= 1
        route.fulfill(json=result)

    page.route("**/api/me", lambda route: route.fulfill(json=me))
    page.route("**/api/read", post)
    page.route("**/api/gpt/*", post)
    page.route("**/api/gpt", lambda route: route.fulfill(json=[result]))
    me.update(
        plan="FREE",
        ai=False,
        left=3,
        stars={},
        funds={"plan": 3, "bonus": 0, "purchased": 0},
    )
    me["gpt"].update(limit=0, left=0, ready=False, paid=False)
    page.goto(url + "/?page=plans")
    expect(page.locator(".offer")).to_have_count(5)
    expect(page.locator(".plans button.primary")).to_have_count(0)
    page.locator("[data-plan=UNLIMITED] .offer-label").click()
    expect(page.locator(".selected")).to_contain_text("Медиум временно недоступен")
    me.update(stars={"BASIC": 100, "PREMIUM": 225, "VIP": 500, "UNLIMITED": 2500})
    me["gpt"]["ready"] = True
    page.goto(url + "/?page=plans")
    expect(page.locator(".offer")).to_have_count(5)
    page.set_viewport_size({"width": 320, "height": 740})
    page.locator("[data-plan=UNLIMITED] .offer-label").click()
    expect(page.locator(".selected")).to_contain_text("10 ответов в день")
    shot("plans-unlimited-320")
    page.locator("[data-plan=UNLIMITED] .offer-label").click()
    page.set_viewport_size({"width": 849, "height": 930})
    page.locator(".offers-title").evaluate("el => el.scrollIntoView()")
    shot("plans-compare")
    page.set_viewport_size({"width": 390, "height": 844})
    me.update(plan="PREMIUM", ai=False)
    page.goto(url + "/?page=plans")
    page.locator(".plan-intro").wait_for()
    shot("plans")
    page.locator('[data-plan="VIP"] .offer-label').click()
    expect(page.locator(".selected .offer-count")).to_contain_text("5 запросов в день")
    expect(page.locator(".selected .purchase-warning")).to_contain_text(
        "заменит PREMIUM"
    )
    page.locator(".selected").evaluate("el => el.scrollIntoView({block:'center'})")
    shot("plans-vip")
    click("Выбрать на 30 дней · 500 ★")
    page.get_by_text("Для оплаты откройте приложение", exact=False).wait_for()
    me.update(plan="UNLIMITED", ai=True, unlimited=True)
    me["gpt"].update(limit=10, left=10, paid=True)
    page.goto(url + "/?page=journal")
    page.locator(".journal").filter(has_text="Нумерология").first.click()
    click("Уточнить")
    click("Вставить пример вопроса")
    followup = page.get_by_label("Уточняющий вопрос")
    expect(followup).to_have_value(re.compile("Тема дня"))
    send = page.get_by_role("button", name="Отправить · 1 ответ Медиума")
    expect(send).to_be_disabled()
    page.get_by_role("checkbox").check()
    expect(send).to_be_enabled()
    followup.fill("Как обсудить это перед выходными?")
    expect(send).to_be_disabled()
    assert not calls
    page.goto(url + "/?page=gpt")
    page.get_by_label("Ваш вопрос Медиуму").fill("Как вернуться к любимому делу?")
    shot("gpt-question")
    click("Выбрать три карты")
    for i in (1, 2, 3):
        page.get_by_role("button", name=f"Карта {i}", exact=True).click()
    submit = page.get_by_text("Получить разбор · 1 ответ Медиума", exact=True)
    expect(submit).to_be_disabled()
    page.get_by_role("checkbox").check()
    third = page.get_by_role("button", name="Карта 3", exact=True)
    third.click()
    third.click()
    expect(submit).to_be_disabled()
    page.get_by_role("checkbox").check()
    assert not calls
    submit.click()
    page.get_by_text("Суть", exact=True).wait_for()
    page.set_viewport_size({"width": 320, "height": 740})
    click("Три шага")
    expect(page.get_by_text("Отправить · 1 ответ Медиума")).to_be_disabled()
    page.get_by_role("checkbox").check()
    click("Отправить · 1 ответ Медиума")
    page.locator(".oracle-answer").wait_for()
    shot("gpt-steps-320")
    click("История")
    click("Медиум")
    page.locator(".journal").click()
    expect(page.locator(".oracle-answer")).to_contain_text("Поставьте таймер")
    assert len(calls) == 2


def exercise_office(browser, url):
    page = browser.new_page(viewport={"width": 1366, "height": 880})
    page.set_default_timeout(7000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "response",
        lambda r: errors.append((r.status, r.url)) if r.status >= 400 else None,
    )

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def shot(name):
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(350)
        assert page.evaluate("document.body.scrollWidth<=innerWidth"), name
        assert not errors, errors
        page.screenshot(path=OUT / f"{name}.png", animations="disabled")

    page.goto(url + "/?page=admin")
    page.locator(".desk-population").wait_for()
    click("30 дней")
    expect(page.get_by_role("slider")).to_have_attribute("max", "29")
    shot("admin")
    click("Платежи")
    expect(page.locator(".ledger-item")).to_have_count(20)
    shot("admin-billing")
    click("Следующая страница")
    expect(page.locator(".desk-pager")).to_contain_text("2 из")
    with page.expect_download() as dl:
        click("Скачать CSV")
    assert len(dl.value.path().read_text(encoding="utf-8-sig").splitlines()) > 21
    click("Пользователи")
    page.get_by_role("searchbox").fill("@demo_700102")
    click("Найти")
    expect(page.locator("button.people")).to_have_count(1)
    page.locator("button.people").click()
    page.get_by_text("Платежи за всё время").wait_for()
    shot("admin-customer")
    page.get_by_label("Причина").fill("Тестовая компенсация")
    click("Проверить")
    click("Начислить")
    page.locator(".desk-entry").filter(has_text="Тестовая компенсация").wait_for()
    click("Назначить сотрудником")
    page.get_by_label("Новая роль").select_option("support")
    shot("admin-team")
    click("Предоставить доступ")
    click("Подтвердить")
    expect(page.locator(".staff-row")).to_have_count(2)
    page.locator(".staff-row").filter(has_text="700102").click()
    page.get_by_label("Новая роль").select_option("revoked")
    click("Отозвать доступ")
    click("Подтвердить")
    expect(page.locator(".staff-row")).to_have_count(1)
    click("Журнал действий")
    expect(page.locator(".desk-entry")).to_have_count(4)
    click("Бюджет Медиума")
    click("Остановить запросы Медиуму")
    click("Возобновить работу Медиума")
    page.get_by_role("button", name="Остановить запросы Медиуму").wait_for()
    click("Обзор")
    page.set_viewport_size({"width": 390, "height": 844})
    page.locator(".desk-population").wait_for()
    shot("admin-mobile")
    page.set_viewport_size({"width": 320, "height": 740})
    menu = page.get_by_label("Раздел кабинета")
    menu.select_option("billing")
    page.locator(".ledger-item summary").first.click()
    shot("admin-billing-320")
    page.get_by_label("Ход сверки").select_option("working")
    page.get_by_label("Итог сверки").fill("Проверяем чек")
    click("Сохранить отметку")
    page.get_by_text("Отметка сохранена.", exact=False).wait_for()
    menu.select_option("support")
    page.locator("details summary").first.click()
    page.get_by_label("Ответ клиенту").fill("Запрос принят")
    page.get_by_label("Статус").select_option("working")
    click("Сохранить обращение")
    page.get_by_text("Нет обращений с этим статусом", exact=False).wait_for()
    menu.select_option("plans")
    page.locator('[name="VIP-limit"]').fill("12")
    click("Проверить изменения")
    click("Применить")
    page.get_by_text("Условия обновлены", exact=True).wait_for()
    menu.select_option("content")
    page.get_by_label("По одному вопросу").fill("Что я могу изменить?")
    click("Сохранить вопросы")
    click("Отмена")
    assert not errors, errors
    page.close()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as temp, sync_playwright() as pw:
        db = Path(temp) / "smoke.sqlite"
        with standalone(db) as url:
            options = {}
            if os.getenv("CHROME_PATH"):
                options["executable_path"] = os.environ["CHROME_PATH"]
            elif (
                sys.platform == "win32"
                and not Path(pw.chromium.executable_path).exists()
            ):
                options["channel"] = (
                    "chrome"
                    if Path(
                        "C:/Program Files/Google/Chrome/Application/chrome.exe"
                    ).exists()
                    else "msedge"
                )
            browser = pw.chromium.launch(**options)
            try:
                exercise(browser, url)
                with standalone(
                    Path(temp) / "office.sqlite", sample=True
                ) as office_url:
                    exercise_office(browser, office_url)
            finally:
                browser.close()
    print(f"Browser checks passed. Screenshots: {OUT}")


if __name__ == "__main__":
    main()
