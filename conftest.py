"""Never connect tests to an application's DATABASE_URL or its providers."""

import asyncio
import os
import tempfile
from pathlib import Path

import pytest


def pytest_configure(config):
    folder = tempfile.TemporaryDirectory(prefix="arcana-tests-")
    config.add_cleanup(folder.cleanup)
    database = Path(folder.name) / "tests.sqlite"
    os.environ.update(
        MODE="test",
        FREE_UNLIMITED_READINGS="false",
        DATABASE_URL=os.environ.get("ARCANA_TEST_DATABASE_URL")
        or f"sqlite+aiosqlite:///{database.as_posix()}",
        BOT_TOKEN="",
        BOT_NAME="",
        AI_KEY="",
        AI_MODEL="gpt-6-luna",
        AI_URL="https://api.openai.com/v1",
        AI_DAY_CENTS="25",
        AI_MONTH_CENTS="500",
        AI_TOTAL_CENTS="1500",
        KEITARO_URL="",
        ADMIN_IDS="[]",
        STARS="{}",
    )


@pytest.fixture(scope="session", autouse=True)
def catalog_ready():
    from models import engine
    from seed import seed

    async def initialize():
        await seed()
        await engine.dispose()

    asyncio.run(initialize())
