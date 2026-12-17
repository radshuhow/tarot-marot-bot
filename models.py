from pathlib import Path
from pydantic_settings import BaseSettings
from sqlalchemy import (
    Column,
    BigInteger,
    String,
    JSON,
    Integer,
    DateTime,
    func,
    ForeignKey,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker


class Settings(BaseSettings):
    mode: str = "production"
    database_url: str = (
        f"postgresql+asyncpg://arcana@/postgres?host={Path.cwd()}/.local"
    )
    redis_url: str = f"unix://{Path.cwd()}/.local/redis.sock"
    bot_token: str = ""
    app_url: str = ""
    admin_ids: list[int] = []
    ai_url: str = "https://api.openai.com/v1"
    ai_key: str = ""
    ai_model: str = "gpt-4o-mini"
    fallback_model: str = ""
    bot_name: str = ""
    keitaro_url: str = ""
    brand: str = "Arcana AI"
    stars: dict[str, int] = {}


settings = Settings(_env_file=".env")
engine = create_async_engine(settings.database_url, pool_pre_ping=True)
Session = async_sessionmaker(engine, expire_on_commit=False)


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
    joined = Column(DateTime(timezone=True), server_default=func.now())


class Item(Base):
    __tablename__ = "catalog"
    name = Column(String, primary_key=True)
    data = Column(JSON, nullable=False)


class Event(Base):
    __tablename__ = "events"
    id = Column(Integer, primary_key=True)
    uid = Column(ForeignKey("users.id"), index=True, nullable=False)
    kind = Column(String, index=True)
    key = Column(String, unique=True)
    data = Column(JSON, default=dict)
    created = Column(DateTime(timezone=True), server_default=func.now())
