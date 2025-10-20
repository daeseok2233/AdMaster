# frontend/auth_db.py
"""
Auth DB Utilities
=================
- SQLite / MySQL 이중 모드 지원 (환경 변수로 선택)
- 사용자 테이블 스키마 보장
- 회원가입(해시 저장) / 로그인 검증(bcrypt)

Mode Selection
--------------
1) AUTH_DATABASE_URL 이 존재하면 우선 사용
   - "sqlite:///./path.db" → SQLite 모드
   - "sqlite:////abs/path.db" → 절대경로 (권장)
   - "mysql://..."        → MySQL 모드 (이 파일은 mysql.connector 사용)
2) 없으면 AUTH_USE_SQLITE=true 면 SQLite 모드
3) 그 외는 MySQL 모드

Security
--------
- 비밀번호는 bcrypt 해시로 저장 (평문 금지)
- .env 의 자격 증명은 반드시 .gitignore 로 커밋 제외
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Optional, Tuple

from dotenv import load_dotenv
import bcrypt

load_dotenv()

# ----------------------------------------------------------------------------
# 절대경로 기반 고정 (상대경로 함정 방지)
#   - 이 파일(frontend/auth_db.py) 기준으로 프로젝트 루트 추정: ../
#   - 기본 SQLite 파일: <repo_root>/storage/app.db
# ----------------------------------------------------------------------------
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STORAGE_DIR = os.path.join(BASE_DIR, "storage")
APP_DB_ABS = os.path.join(STORAGE_DIR, "app.db")

# ----------------------------------------------------------------------------
# Mode Decision
# ----------------------------------------------------------------------------
AUTH_DATABASE_URL = (os.getenv("AUTH_DATABASE_URL") or "").strip()
USE_SQLITE = os.getenv("AUTH_USE_SQLITE", "").lower() in ("1", "true", "yes")

# 기본 SQLite 경로를 절대경로로 고정
DEFAULT_SQLITE_PATH = APP_DB_ABS


def _decide_mode() -> bool:
    """Return True if SQLite mode, else False (MySQL)."""
    if AUTH_DATABASE_URL:
        return AUTH_DATABASE_URL.startswith("sqlite:///")
    if USE_SQLITE:
        return True
    return False


_IS_SQLITE = _decide_mode()

print(
    "[AUTH MODE]",
    {
        "is_sqlite": _IS_SQLITE,
        "AUTH_DATABASE_URL": AUTH_DATABASE_URL or "(empty)",
        "BASE_DIR": BASE_DIR,
    },
)


def _resolve_sqlite_path() -> str:
    """
    AUTH_DATABASE_URL이 sqlite:///... 로 주어지면 그 경로 우선.
    - 상대경로면 절대경로로 보정(CWD 기준).
    - 없으면 DEFAULT_SQLITE_PATH(APP_DB_ABS) 사용.
    - ✅ 실제로 사용할 db_path의 부모 폴더를 여기서 반드시 생성.
    """
    if AUTH_DATABASE_URL.startswith("sqlite:///"):
        path = AUTH_DATABASE_URL.replace("sqlite:///", "", 1)
        if not os.path.isabs(path):
            path = os.path.abspath(os.path.join(os.getcwd(), path))
    else:
        path = DEFAULT_SQLITE_PATH

    # 부모 폴더 생성(없으면 생성) — 경로/폴더 타이밍 문제 해결의 핵심
    parent = os.path.dirname(path)
    os.makedirs(parent, exist_ok=True)
    return path


# ----------------------------------------------------------------------------
# MySQL Config (used only in MySQL mode)
# ----------------------------------------------------------------------------
MYSQL_HOST = os.environ.get("MYSQL_HOST", "127.0.0.1")
MYSQL_PORT = int(os.environ.get("MYSQL_PORT", "3306"))
MYSQL_USER = os.environ.get("MYSQL_USER", "user1")
MYSQL_PASSWORD = os.environ.get("MYSQL_PASSWORD", "")
MYSQL_DB = os.environ.get("MYSQL_DB", "app")

_mysql_pool = None  # lazy-initialized on first use


def _ensure_mysql_pool() -> None:
    """Create a global connection pool once (lazy import to avoid import-time errors)."""
    global _mysql_pool
    if _mysql_pool is not None:
        return
    import mysql.connector  # lazy import
    from mysql.connector import pooling

    _mysql_pool = pooling.MySQLConnectionPool(
        pool_name="app_pool",
        pool_size=5,
        host=MYSQL_HOST,
        port=MYSQL_PORT,
        user=MYSQL_USER,
        password=MYSQL_PASSWORD,
        database=MYSQL_DB,
        charset="utf8mb4",
        autocommit=True,
    )


# ----------------------------------------------------------------------------
# Connection Context
# ----------------------------------------------------------------------------
@contextmanager
def get_conn():
    """
    Yield a DB connection for the active mode.
    - SQLite: ensures parent folder exists, auto-commit on exit
    - MySQL: uses pooled connections
    """
    if _IS_SQLITE:
        import sqlite3

        db_path = _resolve_sqlite_path()  # ✅ 항상 이걸로 경로 확정
        # 안전을 위해 한 번 더 보장(중복 호출 무해)
        os.makedirs(os.path.dirname(db_path), exist_ok=True)

        print(
            "[AUTH SQLITE MODE]",
            "db_path=",
            db_path,
            "| CWD=",
            os.getcwd(),
            "| AUTH_DATABASE_URL=",
            AUTH_DATABASE_URL or "(empty)",
        )

        conn = sqlite3.connect(db_path, check_same_thread=False)
        # 성능/안정 관련 권장 PRAGMA (필요 없으면 주석 처리)
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
        except Exception:
            pass

        try:
            yield conn
        finally:
            try:
                conn.commit()
            finally:
                conn.close()
    else:
        _ensure_mysql_pool()
        conn = _mysql_pool.get_connection()
        try:
            yield conn
        finally:
            conn.close()


# ----------------------------------------------------------------------------
# Schema
# ----------------------------------------------------------------------------
def init_db() -> None:
    """
    Ensure the 'users' table exists.

    Schema
    ------
    id            : PK
    username      : UNIQUE
    password_hash : bcrypt hash (BLOB/VARBINARY)
    created_at    : timestamp
    """
    with get_conn() as conn:
        cur = conn.cursor()
        if _IS_SQLITE:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  username TEXT UNIQUE NOT NULL,
                  password_hash BLOB NOT NULL,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        else:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                  id INT AUTO_INCREMENT PRIMARY KEY,
                  username VARCHAR(64) NOT NULL UNIQUE,
                  password_hash VARBINARY(60) NOT NULL,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
        conn.commit()


# ----------------------------------------------------------------------------
# Queries
# ----------------------------------------------------------------------------
def username_exists(username: str) -> bool:
    """Return True if a user with the given username exists."""
    with get_conn() as conn:
        cur = conn.cursor()
        if _IS_SQLITE:
            cur.execute("SELECT 1 FROM users WHERE username = ? LIMIT 1", (username,))
        else:
            cur.execute("SELECT 1 FROM users WHERE username = %s LIMIT 1", (username,))
        return cur.fetchone() is not None


def create_user(username: str, password: str) -> Tuple[bool, str]:
    """
    Create a new user with bcrypt-hashed password.

    Returns
    -------
    (ok, msg)
      ok  : True if created
      msg : result message (user-facing)
    """
    if not username or not password:
        return False, "아이디/비밀번호를 입력하세요."
    if len(username) < 3:
        return False, "아이디는 3자 이상."
    if len(password) < 6:
        return False, "비밀번호는 6자 이상."
    if username_exists(username):
        return False, "이미 사용 중인 아이디."

    pw_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())

    try:
        with get_conn() as conn:
            cur = conn.cursor()
            if _IS_SQLITE:
                cur.execute(
                    "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                    (username, pw_hash),
                )
            else:
                cur.execute(
                    "INSERT INTO users (username, password_hash) VALUES (%s, %s)",
                    (username, pw_hash),
                )
            conn.commit()
        return True, "회원가입 완료! 로그인하세요."
    except Exception as e:
        # Handle UNIQUE constraint, etc.
        msg = "이미 사용 중인 아이디." if "UNIQUE" in str(e).upper() else f"회원가입 오류: {e}"
        return False, msg


def verify_user(username: str, password: str) -> Tuple[bool, Optional[int]]:
    """
    Validate credentials against stored hash.

    Returns
    -------
    (ok, user_id)
      ok      : True if password matches
      user_id : int if ok else None
    """
    with get_conn() as conn:
        cur = conn.cursor()
        if _IS_SQLITE:
            cur.execute(
                "SELECT id, password_hash FROM users WHERE username = ? LIMIT 1",
                (username,),
            )
        else:
            cur.execute(
                "SELECT id, password_hash FROM users WHERE username = %s LIMIT 1",
                (username,),
            )

        row = cur.fetchone()
        if not row:
            return False, None

        user_id, stored = row

        # mysql.connector 가 VARBINARY를 memoryview 로 반환하는 경우 대비
        if isinstance(stored, memoryview):
            stored = stored.tobytes()

        try:
            ok = bcrypt.checkpw(password.encode("utf-8"), stored)
        except Exception:
            ok = False

        return (ok, user_id if ok else None)
