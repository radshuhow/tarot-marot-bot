"""Offline release checks and allowlisted source + frontend archive."""

import argparse
from datetime import datetime
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

from catalog import ROOT

FILES = [
    ".env.example",
    ".gitignore",
    ".github/workflows/check.yml",
    "README.md",
    "ADMIN.md",
    "GPT_SETUP.md",
    "PROJECT_STATUS.md",
    "ECONOMICS.md",
    "TASKS.md",
    "PRODUCT_RESEARCH.md",
    "requirements.txt",
    "requirements.lock",
    "pytest.ini",
    "alembic.ini",
    "setup.sh",
    "deploy.sh",
    "services.sh",
    "demo.cmd",
    "nginx.conf",
    "ecosystem.config.cjs",
    "access.py",
    "admin.py",
    "api.py",
    "art.py",
    "billing.py",
    "bot.py",
    "catalog.py",
    "compatibility.py",
    "conftest.py",
    "demo_data.py",
    "gateway.py",
    "gpt.py",
    "guidance.py",
    "import_workbook.py",
    "models.py",
    "personal.py",
    "readings.py",
    "release.py",
    "reports.py",
    "rewards.py",
    "run_no_db.py",
    "seed.py",
    "sky.py",
    "smoke.py",
    "test_admin.py",
    "test_app.py",
    "test_gpt.py",
    "test_release.py",
    "tracking.py",
    "worker.py",
    "questions.json",
    "meanings.json",
    "welcome.jpg",
    "migrations/README",
    "migrations/env.py",
    "migrations/script.py.mako",
    "web/package.json",
    "web/package-lock.json",
    "web/index.html",
    "web/vite.config.mjs",
    "web/account.tsx",
    "web/guide.tsx",
    "web/guide.css",
    "web/plans.tsx",
    "web/plans.css",
    "web/practice.tsx",
    "web/main.tsx",
    "web/client.ts",
    "web/style.css",
    "web/setup.tsx",
    "web/personal.css",
    "web/diary.tsx",
    "web/gpt.css",
    "web/gpt.tsx",
    "web/office.tsx",
    "web/office.css",
    "web/staff.tsx",
    "web/dashboard.tsx",
    "web/customers.tsx",
    "web/public/night.svg",
    "web/public/back.svg",
    "web/dist/index.html",
    "web/dist/night.svg",
    "web/dist/back.svg",
]


def production():
    from aiogram.utils.token import validate_token

    import gateway
    from models import settings

    def https(url):
        parsed = urlsplit(url)
        return (
            parsed.scheme == "https"
            and parsed.hostname
            and not (
                parsed.username or parsed.password or parsed.query or parsed.fragment
            )
        )

    if settings.mode != "production":
        raise SystemExit("Production deployment requires MODE=production")
    if not settings.database_url.startswith("postgresql+asyncpg://"):
        raise SystemExit("Deployment requires PostgreSQL (DATABASE_URL)")
    if not https(settings.app_url) or urlsplit(settings.app_url).path not in ("", "/"):
        raise SystemExit("APP_URL must be a public HTTPS origin")
    if not settings.bot_token:
        raise SystemExit("Missing BOT_TOKEN")
    validate_token(settings.bot_token)
    if settings.ai_key and not gateway.configured():
        raise SystemExit(
            "Check AI_KEY, AI_MODEL and AI_URL (official OpenAI endpoint only)"
        )
    if "UNLIMITED" in settings.stars and not settings.ai_key:
        raise SystemExit(
            "UNLIMITED requires AI_KEY. Otherwise remove UNLIMITED from STARS."
        )
    if gateway.configured():
        print(
            f"GPT: {settings.ai_model}; conservative reservation: ${gateway.price(settings.ai_model) / 1e9:.7f}."
        )
        print(
            f"Caps (USD cents): day={settings.ai_day_cents}, month={settings.ai_month_cents}, total={settings.ai_total_cents}."
        )
        if not min(
            settings.ai_day_cents, settings.ai_month_cents, settings.ai_total_cents
        ):
            print("GPT is stopped by a zero cap.")
    else:
        print("GPT is disabled: AI_KEY is not set.")
    if not settings.stars:
        print("New sales are disabled: STARS is empty.")
    if settings.keitaro_url and not https(settings.keitaro_url):
        raise SystemExit("KEITARO_URL must be HTTPS without query parameters")
    if settings.stars and not settings.admin_ids:
        raise SystemExit("Configure an administrator for payment support (ADMIN_IDS)")
    print("Production configuration checked offline; no provider contacted.")


def package():
    files = {ROOT / name: name for name in FILES}
    for directory in ("web/public/cards", "web/dist/cards"):
        for i in range(78):
            path = ROOT / directory / f"{i}.svg"
            files[path] = path.relative_to(ROOT).as_posix()
    for pattern in (
        "migrations/versions/*.py",
        "web/dist/assets/*.js",
        "web/dist/assets/*.css",
        "web/dist/assets/*.woff",
        "web/dist/assets/*.woff2",
        "screenshots/release/*.png",
    ):
        for path in ROOT.glob(pattern):
            files[path] = path.relative_to(ROOT).as_posix()
    for package_name in (
        "@fontsource-variable/manrope",
        "@fontsource/cormorant-garamond",
    ):
        files[ROOT / "web/node_modules" / package_name / "LICENSE"] = (
            f"licenses/{package_name.split('/')[-1]}.txt"
        )
    for path, name in files.items():
        if not path.is_file() or not path.resolve().is_relative_to(ROOT):
            raise SystemExit(
                f"Missing {name}; install dependencies and rebuild web first"
            )
    output = ROOT / f"Arcana-AI-{datetime.now():%Y%m%d-%H%M%S}.zip"
    with ZipFile(output, "x", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for path, name in files.items():
            archive.write(path, name)
    with ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise SystemExit("Archive validation failed")
    print(f"{output.name}: {len(files)} files")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--production",
        action="store_true",
        help="Validate production settings instead of packaging",
    )
    if parser.parse_args().production:
        production()
    else:
        package()
