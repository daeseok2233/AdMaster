# frontend/auth_guard.py
"""
Session Guard Utilities
=======================
- Streamlit 세션 기반 로그인 보호(require_login)
- 간단한 파일 기반 "의사-쿠키" 저장/복원(로컬 파일을 쿠키처럼 사용)
- 세션 만료(기본 3시간) 처리

Notes
-----
- 실제 프로덕션 쿠키/세션 관리는 프록시(예: Nginx) + 서버 세션 혹은 JWT를 권장.
- 이 모듈은 Streamlit 앱에서 빠르게 로그인 상태를 유지하기 위한 경량 구현 예시.
"""

from __future__ import annotations

import base64
import json
import os
import time
import streamlit as st

# 파일 기반 세션 저장 경로 (로컬 사용자 홈 디렉터리)
_SESSION_FILE = os.path.join(os.path.expanduser("~"), ".streamlit_session")
# 세션 유지 시간(초) - 3시간
_SESSION_TTL = 10800


def require_login(redirect: str = "pages/00_login.py",
                  remember_dest: bool = True,
                  dest: str | None = None) -> None:
    """
    로그인 필수 보호 장치.
    - 세션에 유효한 auth_user 가 없으면 로그인 페이지로 이동.
    - remember_dest=True 이고 dest 가 주어지면, 로그인 후 돌아올 경로를 세션에 저장.

    Parameters
    ----------
    redirect : str
        로그인 페이지 경로(스트림릿 multipage 기준).
    remember_dest : bool
        로그인 후 원래 가려던 목적지를 기억할지 여부.
    dest : Optional[str]
        복귀 목적지(페이지 경로 또는 식별자).
    """
    # 영속 세션 복원/만료 체크
    _check_session_persistence()

    user = st.session_state.get("auth_user")
    is_valid = isinstance(user, dict) and bool(user.get("id"))
    if not is_valid:
        st.warning("로그인이 필요합니다.")
        if remember_dest and dest:
            st.session_state["next_page"] = dest
        try:
            st.switch_page(redirect)
        except Exception:
            # 구 Streamlit 버전 호환: 페이지 이동 불가 시 즉시 종료로 접근 차단
            st.stop()


def _check_session_persistence() -> None:
    """
    세션 영속성 확인/복원/만료 처리.
    - 세션이 없으면 파일에서 복원 시도.
    - 만료되었으면 세션/파일 정리 후 경고 메시지.
    """
    current_time = time.time()

    # 1) 세션이 없으면 파일에서 복원 시도
    if "auth_user" not in st.session_state:
        _restore_session_from_cookie()

    # 2) 만료 체크(자동 연장 없음)
    session_expiry = st.session_state.get("session_expiry", 0)
    if session_expiry > 0 and current_time > session_expiry:
        st.session_state.pop("auth_user", None)
        st.session_state.pop("session_expiry", None)
        try:
            if os.path.exists(_SESSION_FILE):
                os.remove(_SESSION_FILE)
        except Exception:
            pass
        st.warning("세션이 만료되었습니다. 다시 로그인해주세요.")


def set_session_persistence(user_data: dict) -> None:
    """
    로그인 성공 시 호출:
    - Streamlit 세션에 로그인 정보/만료시간 저장
    - 파일(_SESSION_FILE)에 직렬화/암호화(Base64) 형태로 저장

    Parameters
    ----------
    user_data : dict
        {"id": int, "username": str} 형태 가정.
    """
    st.session_state["auth_user"] = user_data
    st.session_state["session_expiry"] = time.time() + _SESSION_TTL
    _save_session_to_cookie(user_data)


def _save_session_to_cookie(user_data: dict) -> None:
    """
    파일 기반 "의사-쿠키" 저장.
    - Base64 인코딩은 보안 목적이 아닌 단순 직렬화 포맷임.
    - 민감정보는 여기 저장하지 말 것(토큰/비밀키 금지).
    """
    try:
        session_data = {
            "auth_user": user_data,
            "session_expiry": time.time() + _SESSION_TTL,
        }
        session_json = json.dumps(session_data, ensure_ascii=False)
        session_b64 = base64.b64encode(session_json.encode()).decode()

        with open(_SESSION_FILE, "w", encoding="utf-8") as f:
            f.write(session_b64)
    except Exception:
        # 저장 실패는 무시(세션 자체로는 동작함)
        pass


def _restore_session_from_cookie() -> None:
    """
    파일 기반 "의사-쿠키" 복원.
    - 유효기간 내면 st.session_state 로 복원
    - 만료/오류 시 파일 제거
    """
    try:
        if not os.path.exists(_SESSION_FILE):
            return

        with open(_SESSION_FILE, "r", encoding="utf-8") as f:
            session_b64 = f.read().strip()

        session_json = base64.b64decode(session_b64).decode()
        session_data = json.loads(session_json)

        current_time = time.time()
        session_expiry = session_data.get("session_expiry", 0)

        if session_expiry > 0 and current_time < session_expiry:
            st.session_state["auth_user"] = session_data.get("auth_user")
            st.session_state["session_expiry"] = session_expiry
        else:
            os.remove(_SESSION_FILE)
    except Exception:
        # 파싱/복원 실패 시 파일 삭제
        try:
            if os.path.exists(_SESSION_FILE):
                os.remove(_SESSION_FILE)
        except Exception:
            pass
