"""数据库初始化：SQLite + SQLAlchemy。"""
import logging
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings

logger = logging.getLogger(__name__)

# 确保数据目录与报告目录存在
if settings.DATABASE_URL.startswith("sqlite:///"):
    db_path = settings.DATABASE_URL.removeprefix("sqlite:///")
    os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
settings.REPORTS_DIR.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    settings.DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def init_db() -> None:
    """导入模型并建表。"""
    from . import models  # noqa: F401

    Base.metadata.create_all(engine)
    logger.info("数据库已初始化: %s", settings.DATABASE_URL)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
