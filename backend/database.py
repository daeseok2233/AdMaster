# backend/database.py
# =====================================================================
# 📦 Database layer (SQLAlchemy ORM)
#
# 이 모듈은 다음을 담당합니다:
#   1) .env 로딩 및 DATABASE_URL 결정(우선순위: ENV → SQLite 플래그 → 기본 MySQL)
#   2) SQLAlchemy Engine/Session/Declarative Base 초기화
#   3) SQLite일 때 외래키(PRAGMA) 활성화
#   4) 앱에서 사용하는 ORM 모델(User, Logo, GeneratedPost, UsersData, FourcutsImage) 정의
#
# 🔌 환경 변수 개요
#   - DATABASE_URL: 전체 DSN이 주어지면 최우선 사용
#   - USE_SQLITE=true|1: 강제로 SQLite 사용(storage/app.db)
#   - (MySQL 기본값용) MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DB
#
# 🧪 개발 팁
#   - SQLAlchemy 2.x 스타일(future=True) 사용
#   - MySQL에서는 커넥션 프리핑/리사이클 설정
#   - SQLite는 멀티스레드 허용(check_same_thread=False) + 외래키 ON
# =====================================================================

from __future__ import annotations

import os
from sqlalchemy import (
    create_engine, Column, Integer, String, Text, JSON,
    TIMESTAMP, func, ForeignKey, LargeBinary, event
)
from sqlalchemy.orm import sessionmaker, declarative_base, relationship

# ---------------------------------------------------------------------
# (중요) .env 로딩
# - main.py보다 먼저 import될 수 있으므로 여기서도 로드
# - 실행 방해하지 않도록 예외는 삼킴
# ---------------------------------------------------------------------
try:  # [FIX] 원문 오탈자 'try:s' → 'try:' 로 수정
    from dotenv import load_dotenv
    load_dotenv(override=False)
except Exception:
    pass

# ---------------------------------------------------------------------
# DB 연결 환경 변수 (MySQL 기본값)
# ---------------------------------------------------------------------
MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
MYSQL_PORT = os.getenv("MYSQL_PORT", "3306")
MYSQL_USER = os.getenv("MYSQL_USER", "user1")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")  # VM .env 기준 기본값
MYSQL_DB = os.getenv("MYSQL_DB", "app")

DEFAULT_MYSQL_URL = (
    f"mysql+pymysql://{MYSQL_USER}:{MYSQL_PASSWORD}@{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DB}"
    "?charset=utf8mb4"
)

# ---------------------------------------------------------------------
# DATABASE_URL 결정 로직
# 우선순위: 1) DATABASE_URL → 2) USE_SQLITE=true → 3) MySQL 기본 DSN
# ---------------------------------------------------------------------
DATABASE_URL = (os.getenv("DATABASE_URL") or "").strip()
if not DATABASE_URL:
    if os.getenv("USE_SQLITE", "").lower() in ("1", "true", "yes"):
        os.makedirs("./storage", exist_ok=True)
        DATABASE_URL = "sqlite:///./storage/app.db"
    else:
        DATABASE_URL = DEFAULT_MYSQL_URL

# ---------------------------------------------------------------------
# 엔진 생성 (DB에 따라 옵션 분기)
#  - SQLite: 멀티스레드 허용(check_same_thread=False)
#  - MySQL: pre_ping/recycle 적용
# ---------------------------------------------------------------------
is_sqlite = DATABASE_URL.startswith("sqlite")
engine_kwargs = {"future": True}

if is_sqlite:
    # FastAPI/uvicorn 멀티스레드에서 SQLite 안전 옵션
    engine_kwargs.update({
        "connect_args": {"check_same_thread": False},
    })
else:
    # MySQL 커넥션 풀 옵션
    engine_kwargs.update({
        "pool_pre_ping": True,   # 끊어진 커넥션 미리 감지
        "pool_recycle": 3600,    # 오래된 커넥션 재활용(초)
    })

engine = create_engine(DATABASE_URL, **engine_kwargs)

# 세션 팩토리: 요청 단위로 SessionLocal() 받아 사용
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, future=True)

# Declarative Base
Base = declarative_base()

# ---------------------------------------------------------------------
# SQLite 외래키 활성화(PRAGMA)
# - SQLAlchemy가 커넥션을 열 때마다 PRAGMA foreign_keys=ON 실행
# ---------------------------------------------------------------------
if is_sqlite:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        """SQLite에서 외래키 제약을 활성화합니다."""
        try:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
        except Exception:
            pass

# =====================================================================
# ORM 모델 정의
# =====================================================================

# ---------------------------------------------------------------------
# 인스타그램 포스트(기존 기능과의 호환 테이블)
# ---------------------------------------------------------------------
class GeneratedPost(Base):
    """인스타그램용 생성 포스트 기록(레거시/예시 테이블)."""
    __tablename__ = "generated_posts"

    id = Column(Integer, primary_key=True, index=True)
    brand_persona = Column(Text)
    product_info = Column(Text)
    store_address = Column(String(255))
    target_audience = Column(String(255))
    generated_captions = Column(JSON)        # 생성된 문구 묶음
    generated_hashtags = Column(JSON)        # 생성된 해시태그 묶음
    engagement_prediction = Column(JSON)     # 예측 메타(선택)

# ---------------------------------------------------------------------
# users / logos (저장 기능 관련)
# ---------------------------------------------------------------------
class User(Base):
    """앱 사용자 계정."""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(64), unique=True, nullable=False)
    # MySQL: VARBINARY(60) ↔ SQLAlchemy: LargeBinary(60)
    password_hash = Column(LargeBinary(60), nullable=False)
    created_at = Column(TIMESTAMP, server_default=func.now(), nullable=True)

    # Logos와 1:N 관계(유저 삭제 시 로고도 삭제)
    logos = relationship("Logo", back_populates="user", cascade="all, delete-orphan")


class Logo(Base):
    """사용자가 저장한 로고 파일 메타 정보."""
    __tablename__ = "logos"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE", onupdate="CASCADE"),
        nullable=False
    )
    image_path = Column(String(512), nullable=False)  # 예: logos/3/uuid.png
    created_at = Column(TIMESTAMP, server_default=func.now(), nullable=False)

    # 역참조: Logo.user
    user = relationship("User", back_populates="logos")

# ---------------------------------------------------------------------
# cartoon(ComfyUI 워크플로우 관련) 예시 테이블
# ---------------------------------------------------------------------
class UsersData(Base):
    """ComfyUI 작업 기록(클라이언트/프롬프트/상태/생성일)."""
    __tablename__ = "usersdata"

    id = Column(Integer, primary_key=True, autoincrement=True)
    client_id = Column(String(64), nullable=True, index=True)
    prompt_id = Column(String(64), nullable=True, index=True)
    status    = Column(String(32), nullable=True, index=True)
    created_at = Column(TIMESTAMP, server_default=func.now(), nullable=False)

class FourcutsImage(Base):
    """생성된 4컷 이미지 파일 경로 기록(선택적으로 User 연결)."""
    __tablename__ = "fourcuts_image"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL", onupdate="CASCADE"),
        nullable=True
    )
    image_path = Column(Text, nullable=False)
    created_at = Column(TIMESTAMP, server_default=func.now(), nullable=False)
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now(), nullable=False)

    # User.fourcuts_images 로 역참조(backref) 제공
    user = relationship("User", backref="fourcuts_images")
