# backend/database.py
from __future__ import annotations
import os
from pathlib import Path
from sqlalchemy import (
    create_engine, Column, Integer, String, Text, JSON,
    TIMESTAMP, func, ForeignKey, LargeBinary, event
)
from sqlalchemy.orm import sessionmaker, declarative_base, relationship

# --- .env 로딩 (조용히 실패 허용) ---
try:
    from dotenv import load_dotenv
    load_dotenv(override=False)
except Exception:
    pass

Base = declarative_base()

# 레포 루트: backend/의 한 단계 위 (프로젝트 루트)
REPO_ROOT = Path(__file__).resolve().parents[1]

def _pick_db_url() -> str:
    """
    최종 DB URL 결정:
    1) DATABASE_URL → 2) AUTH_DATABASE_URL → 3) USE_SQLITE=true면 storage/app.db → 4) MySQL 기본 DSN
    그 후 sqlite 상대경로면 레포 루트 기준 '절대경로'로 승격.
    """
    # 1,2) 우선순위로 환경 변수 선택
    url = (os.getenv("DATABASE_URL") or "").strip() or (os.getenv("AUTH_DATABASE_URL") or "").strip()

    # 3) 둘 다 없고 USE_SQLITE=true면 기본 SQLite
    if not url and os.getenv("USE_SQLITE", "").lower() in ("1", "true", "yes"):
        (REPO_ROOT / "storage").mkdir(parents=True, exist_ok=True)
        url = "sqlite:///./storage/app.db"

    # 4) 그래도 없으면 MySQL 기본 DSN 조립
    if not url:
        MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
        MYSQL_PORT = os.getenv("MYSQL_PORT", "3306")
        MYSQL_USER = os.getenv("MYSQL_USER", "user1")
        MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
        MYSQL_DB = os.getenv("MYSQL_DB", "app")
        url = (
            f"mysql+pymysql://{MYSQL_USER}:{MYSQL_PASSWORD}@{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DB}"
            "?charset=utf8mb4"
        )

    # --- sqlite 상대경로면 절대경로로 승격 ---
    if url.startswith("sqlite:///"):
        raw = url[len("sqlite:///"):]  # 예: ./storage/app.db
        p = Path(raw)
        abs_path = (p if p.is_absolute() else (REPO_ROOT / p)).resolve()
        url = f"sqlite:///{abs_path.as_posix()}"

    return url

DB_URL = _pick_db_url()
IS_SQLITE = DB_URL.startswith("sqlite:///")

engine_kwargs = {"future": True}
if IS_SQLITE:
    engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    engine_kwargs.update({"pool_pre_ping": True, "pool_recycle": 3600})

engine = create_engine(DB_URL, **engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, future=True)

# SQLite 외래키 ON
if IS_SQLITE:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        try:
            cur = dbapi_connection.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()
        except Exception:
            pass

# ---- 모델들 ----
class GeneratedPost(Base):
    __tablename__ = "generated_posts"
    id = Column(Integer, primary_key=True, index=True)
    brand_persona = Column(Text)
    product_info = Column(Text)
    store_address = Column(String(255))
    target_audience = Column(String(255))
    generated_captions = Column(JSON)
    generated_hashtags = Column(JSON)
    engagement_prediction = Column(JSON)

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(64), unique=True, nullable=False)
    password_hash = Column(LargeBinary(60), nullable=False)
    created_at = Column(TIMESTAMP, server_default=func.now(), nullable=True)
    logos = relationship("Logo", back_populates="user", cascade="all, delete-orphan")

class Logo(Base):
    __tablename__ = "logos"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE", onupdate="CASCADE"), nullable=False)
    image_path = Column(String(512), nullable=False)
    created_at = Column(TIMESTAMP, server_default=func.now(), nullable=False)
    user = relationship("User", back_populates="logos")

class UsersData(Base):
    __tablename__ = "usersdata"
    id = Column(Integer, primary_key=True, autoincrement=True)
    client_id = Column(String(64), nullable=True, index=True)
    prompt_id = Column(String(64), nullable=True, index=True)
    status    = Column(String(32), nullable=True, index=True)
    created_at = Column(TIMESTAMP, server_default=func.now(), nullable=False)

class FourcutsImage(Base):
    __tablename__ = "fourcuts_image"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL", onupdate="CASCADE"), nullable=True)
    image_path = Column(Text, nullable=False)
    created_at = Column(TIMESTAMP, server_default=func.now(), nullable=False)
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now(), nullable=False)
    user = relationship("User", backref="fourcuts_images")

# 디버그 출력(서버 시작시 한 번)
print(f"[DB] USING: {DB_URL}", flush=True)
