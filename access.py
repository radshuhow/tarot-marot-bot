"""One Telegram identity for the Mini App and its staff workspace."""

import time
from collections import Counter

from aiogram.utils.web_app import safe_parse_webapp_init_data
from fastapi import Header, HTTPException, Request
from redis.asyncio import Redis

from models import AdminGrant, local, settings

cache = None if local else Redis.from_url(settings.redis_url, socket_timeout=3)
local_limits = Counter()
minute = 0


async def identity(request: Request, authorization: str = Header("")):
    global minute
    if settings.mode == "test":
        if request.client is None or request.client.host not in (
            "127.0.0.1",
            "::1",
            "testclient",
        ):
            raise HTTPException(403, "Тестовый режим доступен только локально")
        uid = 1
    else:
        try:
            data = safe_parse_webapp_init_data(settings.bot_token, authorization)
            if (
                not settings.bot_token
                or data.user is None
                or not 0 < data.user.id < 2**53
                or not 0 <= time.time() - data.auth_date.timestamp() < 3600
            ):
                raise ValueError
            uid = data.user.id
            request.state.telegram_user = data.user
        except (ValueError, TypeError, KeyError, OverflowError, OSError):
            raise HTTPException(401, "Откройте приложение заново в Telegram") from None
    window = int(time.time() / 60)
    if local:
        if window != minute:
            minute = window
            local_limits.clear()
        local_limits[uid] += 1
        count = local_limits[uid]
    else:
        key = f"rate:{uid}:{window}"
        async with cache.pipeline() as pipe:
            count, _ = await pipe.incr(key).expire(key, 65).execute()
    if count > 90:
        raise HTTPException(429, "Слишком много запросов")
    return uid


OPERATIONS = (
    "analytics",
    "users",
    "billing",
    "support",
    "bonus",
    "content",
    "tracking",
)
RIGHTS = {
    "owner": (*OPERATIONS, "plans", "gpt", "export", "team", "audit"),
    "admin": OPERATIONS,
    "finance": ("analytics", "users", "billing", "export"),
    "support": ("users", "support", "bonus"),
    "analyst": ("analytics",),
    "editor": ("content",),
}


def resolve_role(uid, grant):
    # Only server configuration can name the owner. A revoked grant also
    # overrides an old secondary ADMIN_IDS entry, including after a restart.
    if not settings.admin_ids:
        return None
    if uid == settings.admin_ids[0]:
        return "owner"
    if grant:
        return grant.role if grant.role in RIGHTS and grant.role != "owner" else None
    return "admin" if uid in settings.admin_ids else None


async def role_for(db, uid):
    if not settings.admin_ids or uid == settings.admin_ids[0]:
        return resolve_role(uid, None)
    return resolve_role(uid, await db.get(AdminGrant, uid))


def remember_username(user, telegram_user):
    if telegram_user is not None:
        username = getattr(telegram_user, "username", None)
        if username != user.profile.get("_username"):
            user.profile = {**user.profile, "_username": username}
