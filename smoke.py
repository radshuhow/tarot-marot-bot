"""Browser release checks on an isolated database, never on a configured server."""

import os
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
def standalone(database):
    env = dict(
        os.environ,
        MODE="test",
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
        assert not errors, errors
        page.screenshot(path=OUT / f"{name}.png", animations="disabled")

    page.goto(url)
    page.get_by_text("Выбрать карту", exact=True).wait_for()
    shot("home")
    for w, h in [(1366, 855), (320, 740)]:
        page.set_viewport_size({"width": w, "height": h})
        shot(f"home-{w}")
    page.set_viewport_size({"width": 390, "height": 844})
    click("Выбрать карту")
    click("Перемешать")
    page.get_by_role("button", name="Карта 1", exact=True).click()
    shot("deck")
    click("Получить ответ")
    page.get_by_text("Совет на день", exact=True).wait_for()
    answer = page.locator(".insight").inner_text()
    shot("reading")
    click("Сохранить")
    page.get_by_text("В избранном", exact=True).wait_for()
    page.reload()
    click("Открыть карту")
    assert page.locator(".insight").inner_text() == answer
    click("История")
    shot("history")
    click("Избранное")
    page.locator(".journal").click()
    click("В избранном")
    page.get_by_text("Сохранить", exact=True).wait_for()
    page.get_by_role("button", name="Назад", exact=True).click()
    page.get_by_text("Нажмите «Сохранить»", exact=False).wait_for()
    click("Сегодня")
    click("Забрать")
    page.get_by_text("Бонус получен", exact=True).wait_for()
    click("Нумерология")
    page.get_by_text("Осталось запросов: 4").wait_for()
    shot("plans")
    click("Расклады")
    click("Любовь и отношения")
    shot("questions")
    page.get_by_role("searchbox").fill("чувствует")
    click("Что человек чувствует ко мне?")
    shot("spreads")
    click("Три карты")
    for i in [1, 2, 3]:
        page.get_by_role("button", name=f"Карта {i}", exact=True).click()
    click("Получить ответ")
    expect(page.locator("figure")).to_have_count(3)
    shot("three")
    click("Профиль")
    shot("profile")
    click("Управление")
    page.get_by_text("Пользователи", exact=False).wait_for()
    shot("admin")

    page.locator("header .balance").click()
    click("Попробовать VIP в демо")
    expect(page.locator(".current h2")).to_have_text("VIP")
    page.reload()
    click("Совместимость")
    page.locator("[name=birth]").fill("1995-02-15")
    click("Сохранить профиль")
    page.locator("input[type=date]:not([name])").fill("1991-05-09")
    click("Показать результат")
    page.get_by_text("Общий ритм").wait_for()
    shot("match")
    click("Сегодня")
    click("Гороскоп")
    click("Показать результат")
    page.get_by_text("Луна в знаке", exact=False).wait_for()
    shot("sky")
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
            finally:
                browser.close()
    print(f"Browser checks passed. Screenshots: {OUT}")


if __name__ == "__main__":
    main()
