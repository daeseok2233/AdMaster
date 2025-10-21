# frontend/auth_db.py
"""
Auth DB Utilities (Refactored to share backend engine/models)
=============================================================
- ✅ backend.database 의 SQLAlchemy 엔진/세션/모델을 그대로 공유합니다.
- 따라서 DATABASE_URL/AUTH_DATABASE_URL/경로 문제 없이 백엔드와 완전히 동일한 DB를 봅니다.
- 비밀번호는 bcrypt 해시로 저장/검증합니다.
"""

from __future__ import annotations
from typing import Tuple, Optional
import bcrypt

# --- ensure repo root on sys.path so that `backend` is importable ---
import os, sys
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
# --------------------------------------------------------------------

# 👉 백엔드와 동일한 엔진/세션/모델을 '공유'
from backend.database import SessionLocal, User, engine, Base  # noqa: E402

# 디버그: 실제 붙는 DB DSN 출력 (서버 시작 시 1회 정도 찍힘)
print("[AUTH] USING DB =", engine.url, flush=True)


def init_db() -> None:
    """
    (선택) 스키마 생성 보장.
    - 보통은 backend.main의 startup에서 Base.metadata.create_all()을 호출하므로 불필요합니다.
    - 필요할 때만 호출하세요.
    """
    # Base.metadata.create_all(bind=engine)
    pass


# -----------------------------
# Helpers
# -----------------------------
def _normalize_username(username: str) -> str:
    # 필요에 따라 lower()를 추가해 대소문자 무시 정책을 적용할 수 있음.
    return username.strip()


# -----------------------------
# Public APIs
# -----------------------------
def username_exists(username: str) -> bool:
    """해당 username이 존재하면 True."""
    name = _normalize_username(username)
    with SessionLocal() as db:
        return db.query(User).filter(User.username == name).first() is not None


def create_user(username: str, password: str) -> Tuple[bool, str]:
    """
    회원 생성 (bcrypt 해시 저장)
    Returns (ok, message)
    """
    if not username or not password:
        return False, "아이디/비밀번호를 입력하세요."
    if len(username) < 3:
        return False, "아이디는 3자 이상."
    if len(password) < 6:
        return False, "비밀번호는 6자 이상."

    name = _normalize_username(username)

    with SessionLocal() as db:
        # 중복 체크
        if db.query(User).filter(User.username == name).first():
            return False, "이미 사용 중인 아이디."

        # bcrypt 해시 생성
        pw_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())

        # INSERT
        u = User(username=name, password_hash=pw_hash)
        db.add(u)
        db.commit()
        # db.refresh(u)  # user_id가 필요하면 주석 해제

    return True, "회원가입 완료! 로그인하세요."


def verify_user(username: str, password: str) -> Tuple[bool, Optional[int]]:
    """
    자격 증명 검증
    Returns (ok, user_id or None)
    """
    name = _normalize_username(username)

    with SessionLocal() as db:
        u = db.query(User).filter(User.username == name).first()
        if not u:
            return False, None

        # sqlalchemy LargeBinary → bytes 보장
        try:
            stored = bytes(u.password_hash)
        except Exception:
            stored = u.password_hash

        try:
            ok = bcrypt.checkpw(password.encode("utf-8"), stored)
        except Exception:
            ok = False

        return (ok, u.id if ok else None)


__all__ = [
    "init_db",
    "username_exists",
    "create_user",
    "verify_user",
]


