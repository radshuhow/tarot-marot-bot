import asyncio
from datetime import UTC, datetime

from sqlalchemy import select

from catalog import QUESTION_ALIASES, catalog
from models import Base, Item, Session, User, engine, insert, local


async def seed():
    if local:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
    async with Session.begin() as db:
        for name, data in catalog.items():
            await db.execute(
                insert(Item).values(name=name, data=data).on_conflict_do_nothing()
            )
        # Upgrade only the original labels, preserving admin additions and order.
        row = await db.get(Item, "questions", with_for_update=True)
        updated = {
            group: list(dict.fromkeys(QUESTION_ALIASES.get(q, q) for q in questions))
            for group, questions in row.data.items()
        }
        if updated != row.data:
            row.data = updated
        spreads = await db.get(Item, "spreads", with_for_update=True)
        spreads.data = catalog["spreads"]
        plans = await db.get(Item, "plans", with_for_update=True)
        # Migrate once; later restarts must preserve the owner's edits.
        if "UNLIMITED" not in plans.data:
            if not local and await db.scalar(
                select(User.id)
                .where(User.plan != "FREE", User.expires > datetime.now(UTC))
                .limit(1)
            ):
                raise RuntimeError(
                    "Active legacy subscriptions: reconcile paid terms before changing the catalog."
                )
            plans.data = {
                code: {
                    **values,
                    **(
                        {"stars": plans.data[code]["stars"]}
                        if "stars" in plans.data.get(code, {})
                        else {}
                    ),
                }
                for code, values in catalog["plans"].items()
            }
        # The spending meter is shared by all API and bot processes. Never reset on deploy.
        await db.execute(
            insert(Item).values(name="gpt_budget", data={}).on_conflict_do_nothing()
        )


if __name__ == "__main__":
    asyncio.run(seed())
