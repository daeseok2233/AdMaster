# frontend/app.py
"""
AI 콘텐츠 생성 스튜디오 (Streamlit)
- 로그인/회원가입 (auth_db, auth_guard 의존)
- 세션 영속화 지원 (앱 재실행 후에도 로그인 상태 복원)
- 메인 홈 화면 및 시스템 상태(expander) 표시

Repo Notes
----------
- auth_db.py: DB 스키마 보장, 사용자 생성/검증
- auth_guard.py: 세션 영속화(파일/쿠키 등 구현체에 따라 상이)
- poster/src/comfy_api.py (선택): 외부 추론 서버/큐 상태 제공 (없어도 실행 가능)

Security
--------
- 비밀번호는 반드시 서버측에서 해시/솔트(bcrypt 등) 처리 (auth_db 내 구현 가정)
- .env/비밀키는 커밋 금지 (.gitignore 포함 권장)
"""

from __future__ import annotations

import os
import sys
import pathlib
import streamlit as st

# ---------------------------------------------------------------------------
# Import Path
# - 현재 파일 위치를 sys.path 에 추가하여 로컬 모듈 import 보장
# ---------------------------------------------------------------------------
ROOT = pathlib.Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# ---------------------------------------------------------------------------
# Optional Dependencies
# - 시스템/추론 상태 표시용 함수 (없어도 앱 실행 가능)
# ---------------------------------------------------------------------------
try:
    from poster.src.comfy_api import system_stats  # optional
except Exception:
    system_stats = None

# ---------------------------------------------------------------------------
# Auth / Session Utilities
# - init_db: users 테이블 등 스키마 보장
# - create_user: 회원가입
# - verify_user: 로그인 검증
# - set_session_persistence: 로그인 상태 영속화
# - _check_session_persistence: 영속 세션 존재 시 현재 세션으로 복원
# ---------------------------------------------------------------------------
from auth_db import init_db, create_user, verify_user
from auth_guard import set_session_persistence, _check_session_persistence

# ---------------------------------------------------------------------------
# Global Page Config (세션당 1회만 유효)
# ---------------------------------------------------------------------------
try:
    st.set_page_config(page_title="AI 콘텐츠 생성 스튜디오", page_icon="✨", layout="wide")
except Exception:
    # 이미 다른 모듈/페이지에서 호출된 경우를 무시
    pass


def render_login_ui() -> None:
    """
    로그인/회원가입 UI 탭 렌더링.
    - 로그인 성공 시: 세션 상태 및 영속 세션에 사용자 정보 저장 후 rerun()
    - 회원가입: 기본 검증(비번 일치) 후 create_user 호출
    """
    st.title("로그인 / 회원가입")
    tab_login, tab_signup = st.tabs(["로그인", "회원가입"])

    # --- 로그인 탭 ---
    with tab_login:
        st.subheader("로그인")
        with st.form("login_form", border=True):
            username_input = st.text_input("아이디")
            password_input = st.text_input("비밀번호", type="password")
            submit = st.form_submit_button("로그인", type="primary", use_container_width=True)

        if submit:
            username = username_input.strip()
            success, user_id = verify_user(username, password_input)
            if success:
                # 영속 세션 저장(구현체: auth_guard 참고)
                set_session_persistence({"id": user_id, "username": username})

                # 표준 키로 세션 상태 저장 (다른 페이지에서 일관 접근)
                st.session_state["auth_user"] = {"id": user_id, "username": username}
                st.session_state["user_id"] = user_id
                st.session_state["username"] = username

                st.success("로그인 성공")
                st.rerun()
            else:
                st.error("아이디 또는 비밀번호가 올바르지 않습니다.")

    # --- 회원가입 탭 ---
    with tab_signup:
        st.subheader("회원가입")
        with st.form("signup_form", border=True):
            u = st.text_input("아이디 (3자 이상)")
            p1 = st.text_input("비밀번호 (6자 이상)", type="password")
            p2 = st.text_input("비밀번호 확인", type="password")
            submit = st.form_submit_button("회원가입", type="primary", use_container_width=True)

        if submit:
            if p1 != p2:
                st.error("비밀번호 확인이 일치하지 않습니다.")
            else:
                ok, msg = create_user(u.strip(), p1)
                (st.success if ok else st.error)(msg)


def render_main_home() -> None:
    """
    로그인 이후 홈 화면 렌더링.
    - 사이드바 사용자 인사 및 로그아웃
    - 메인 기능 개요
    - system_stats() 제공 시 시스템 상태(expander) 표시
    """
    user = st.session_state["auth_user"]
    st.sidebar.success(f"안녕하세요, {user['username']} 님")

    # 로그아웃: 세션 상태/영속 세션 정리 후 rerun()
    _, col_btn = st.columns([1, 0.16])
    with col_btn:
        if st.button("로그아웃", use_container_width=True):
            # 세션 상태 정리
            st.session_state.pop("auth_user", None)
            st.session_state.pop("session_expiry", None)
            st.session_state.pop("user_id", None)
            st.session_state.pop("username", None)

            # 영속 세션 파일 제거 (auth_guard 구현과 경로 일치 필요)
            session_file = os.path.join(os.path.expanduser("~"), ".streamlit_session")
            try:
                if os.path.exists(session_file):
                    os.remove(session_file)
            except Exception:
                pass

            st.rerun()

    st.title("AI 콘텐츠 생성 스튜디오")
    st.sidebar.info("사이드바에서 기능을 선택하세요.")

    st.markdown(
        """
        이 앱은 소상공인을 위한 AI 기반 콘텐츠 생성 도구입니다.
        왼쪽 사이드바에서 원하는 작업을 선택하여 시작하세요.

        ### 제공 기능
        - 로고 생성: 브랜드 로고 자동 생성
        - 인스타그램 게시물 생성: 이미지/캡션 생성
        - 포스터 생성: 이벤트/신제품 홍보물 디자인
        - 광고 네컷: SNS용 감성 4컷 광고 자동 제작
        """
    )

    # 선택: 외부 추론/자원 상태 표시
    if system_stats:
        with st.expander("시스템 상태", expanded=False):
            try:
                st.json(system_stats())
            except Exception as e:
                st.caption(f"system_stats 호출 실패: {e}")


def main() -> None:
    """
    앱 엔트리 포인트.
    - DB 스키마 보장
    - 영속 세션 체크 후 세션 복원
    - 표준 세션 키 동기화(user_id, username)
    - 로그인 상태에 따라 화면 전환
    """
    init_db()
    _check_session_persistence()

    # 영속 세션에서 복원된 사용자 정보를 표준 키로 동기화
    au = st.session_state.get("auth_user")
    if isinstance(au, dict):
        st.session_state.setdefault("user_id", au.get("id"))
        st.session_state.setdefault("username", au.get("username"))

    if "auth_user" not in st.session_state:
        render_login_ui()
    else:
        render_main_home()


if __name__ == "__main__":
    main()
