from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import Field, PositiveInt, StrictInt
from pydantic_settings import BaseSettings
from sqlalchemy import (
    JSON,
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    event,
    func,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from catalog import ROOT


class Settings(BaseSettings):
    mode: Literal["production", "test"] = "production"
    database_url: str = f"postgresql+asyncpg://arcana@/postgres?host={ROOT}/.local"
    redis_url: str = f"unix://{ROOT}/.local/redis.sock"
    bot_token: str = ""
    app_url: str = ""
    admin_ids: list[Annotated[StrictInt, Field(gt=0, lt=2**53)]] = []
    ai_url: str = "https://api.openai.com/v1"
    ai_key: str = Field(default="", repr=False)
    ai_model: str = "gpt-6-luna"
    fallback_model: str = ""  # Legacy setting; never issue a second paid request.
    ai_day_cents: int = Field(default=25, ge=0)
    ai_month_cents: int = Field(default=500, ge=0)
    ai_total_cents: int = Field(default=1500, ge=0)
    bot_name: str = ""
    keitaro_url: str = ""
    brand: str = "Arcana AI"
    free_unlimited_readings: bool = False
    free_gpt_credit_stars: PositiveInt = 10
    stars: dict[
        Literal["DAY", "BASIC", "PREMIUM", "VIP", "UNLIMITED"], PositiveInt
    ] = {}


settings = Settings(_env_file=ROOT / ".env")
engine = create_async_engine(settings.database_url, pool_pre_ping=True)
local = engine.dialect.name == "sqlite"
insert = sqlite_insert if local else pg_insert
Session = async_sessionmaker(engine, expire_on_commit=False)


if local:

    @event.listens_for(engine.sync_engine, "connect")
    def sqlite_text_search(connection, _):
        connection.create_function(
            "arcana_lower", 1, lambda value: str(value or "").lower()
        )


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id = Column(BigInteger, primary_key=True, autoincrement=False)
    profile = Column(JSON, default=dict)
    plan = Column(String, default="FREE")
    expires = Column(DateTime(timezone=True))
    bonus = Column(Integer, default=0)
    purchased = Column(Integer, default=0)
    source = Column(String)
    joined = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )


class Item(Base):
    __tablename__ = "catalog"
    name = Column(String, primary_key=True)
    data = Column(JSON, nullable=False)


class AdminGrant(Base):
    __tablename__ = "admin_grants"
    uid = Column(ForeignKey("users.id"), primary_key=True, autoincrement=False)
    role = Column(String(24), nullable=False)
    version = Column(Integer, nullable=False)
    updated = Column(DateTime(timezone=True), nullable=False)


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (Index("ix_events_kind_created", "kind", "created"),)
    id = Column(Integer, primary_key=True)
    uid = Column(ForeignKey("users.id"), index=True, nullable=False)
    kind = Column(String, index=True)
    key = Column(String, unique=True)
    data = Column(JSON, default=dict)
    created = Column(DateTime(timezone=True), server_default=func.now())
