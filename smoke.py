from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/chromium")
    page = b.new_page(viewport={"width": 390, "height": 844})
    page.set_default_timeout(5000)
    page.on("pageerror", lambda err: print(err))
    page.goto("http://127.0.0.1:8000")

    def shot(name):
        page.wait_for_timeout(450)
        page.screenshot(path="screenshots/" + name + ".png")

    def click(s):
        page.get_by_text(s, exact=True).first.click()

    page.get_by_text("ТЕСТОВЫЙ РЕЖИМ", exact=False).wait_for()
    shot("home")
    click("Выбрать карту ✧")
    page.get_by_role("button", name="Карта 1", exact=True).click()
    shot("deck")
    click("Получить ответ")
    page.get_by_text("Результат", exact=True).wait_for()
    shot("reading")
    click("☆ Сохранить")
    page.get_by_text("В избранном", exact=True).wait_for()
    for title, name in [
        ("История", "history"),
        ("Профиль", "profile"),
        ("Управление", "admin"),
        ("Сегодня", "today"),
        ("Задать вопрос", "questions"),
    ]:
        click(title)
        if name != "today":
            shot(name)
    page.locator("summary").first.click()
    page.locator("details button").first.click()
    shot("spreads")
    page.locator("header button").click()
    shot("plans")
    b.close()
