"""Single-machine launcher: same API and bot, SQLite instead of PostgreSQL/Redis."""

import argparse
import asyncio
import importlib
import os
import re
import socket
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
DATA = ROOT / ".local"


@contextmanager
def tunnel(port):
    executable = ROOT / ("cloudflared.exe" if os.name == "nt" else "cloudflared")
    if not executable.is_file():
        raise SystemExit(
            "Задайте APP_URL с HTTPS или установите cloudflared рядом со скриптом."
        )
    log = DATA / f"tunnel-{time.time_ns()}.log"
    with (
        log.open("xb") as output,
        subprocess.Popen(
            [str(executable), "tunnel", "--url", f"http://127.0.0.1:{port}"],
            stdout=output,
            stderr=subprocess.STDOUT,
        ) as process,
    ):
        try:
            for _ in range(80):
                match = re.search(
                    r"https://[\w-]+\.trycloudflare\.com",
                    log.read_text("utf-8", errors="replace"),
                )
                if match:
                    yield match.group()
                    return
                if process.poll() is not None:
                    break
                time.sleep(0.5)
            raise SystemExit(f"Туннель не запустился. Журнал: {log}")
        finally:
            if process.poll() is None:
                process.terminate()


async def serve(listener, telegram, sample=False):
    # Configure the database before importing modules that create the engine.
    api = importlib.import_module("api")
    seed = importlib.import_module("seed")
    await seed.seed()
    if sample:
        await importlib.import_module("demo_data").examples(owner=True)
    server = uvicorn.Server(
        uvicorn.Config(
            api.app,
            host="127.0.0.1",
            port=listener.getsockname()[1],
            proxy_headers=False,
            access_log=False,
        )
    )
    tasks = [asyncio.create_task(server.serve(sockets=[listener]))]
    try:
        if telegram:
            bot = importlib.import_module("bot")
            worker = importlib.import_module("worker")
            tasks.extend(
                [
                    asyncio.create_task(bot.main(handle_signals=False)),
                    asyncio.create_task(worker.main()),
                ]
            )
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    finally:
        server.should_exit = True
        for task in tasks[1:]:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await seed.engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Browser only, without Telegram, tunnel, AI or payments",
    )
    parser.add_argument(
        "--admin", action="store_true", help="Enable admin tools in the local demo"
    )
    parser.add_argument(
        "--sample",
        action="store_true",
        help="Separate fictional staff demo; requires --demo --admin",
    )
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Invalid port")
    if not (ROOT / "web/dist/index.html").is_file():
        raise SystemExit("Сначала выполните в web: npm ci && npm run build")
    load_dotenv(ROOT / ".env")
    telegram = bool(os.getenv("BOT_TOKEN")) and not args.demo
    if args.admin and telegram:
        parser.error("--admin requires --demo")
    if args.sample and not (args.admin and args.demo):
        parser.error("--sample requires --demo --admin")
    DATA.mkdir(exist_ok=True)
    filename = "telegram.sqlite" if telegram else "demo.sqlite"
    if args.sample:
        filename = "sample-office.sqlite"
    os.environ.update(
        MODE="production" if telegram else "test",
        DATABASE_URL="sqlite+aiosqlite:///" + (DATA / filename).as_posix(),
        STARS="{}",
        AI_KEY="",
        KEITARO_URL="",
    )
    # Own the port before starting a tunnel, even if another demo is running.
    with socket.socket() as listener:
        try:
            listener.bind(("127.0.0.1", args.port))
        except OSError as exc:
            raise SystemExit(
                f"Порт {args.port} недоступен. Укажите другой --port."
            ) from exc
        if not telegram:
            os.environ.update(
                BOT_TOKEN="",
                BOT_NAME="",
                ADMIN_IDS="[1]" if args.admin else "[]",
            )
            print(f"Local demo: http://127.0.0.1:{args.port}", flush=True)
        elif not os.getenv("APP_URL"):
            with tunnel(args.port) as url:
                os.environ["APP_URL"] = url
                print(f"Telegram Mini App: {url}", flush=True)
                asyncio.run(serve(listener, True))
            return
        asyncio.run(serve(listener, telegram, args.sample))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
