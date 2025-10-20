# pages/logo.py
# =====================================================================
# 🎨 Streamlit Multi-Step Logo Workflow Launcher
#
# 이 스크립트는 /pages/logo_pages/ 디렉터리 아래의 하위 단계 파일들을
# 동적으로 로드하고, 사이드바 네비게이션 + URL 쿼리 파라미터 동기화를 통해
# 단계별 페이지를 전환/표시합니다.
#
# ✅ 핵심 특징
#  - 하위 단계(.py) 자동 수집 및 자연스러운 정렬(숫자 프리픽스 기준)
#  - 세션 상태(st.session_state["logo_step"])와 URL(?step=) 동기화
#  - 사이드바 버튼으로 즉시 단계 이동
#  - 각 단계 모듈은 `TITLE` 상수(선택)와 `render()` 함수를 가질 것을 권장
#  - 로그인 가드(require_login)로 비로그인 접근 차단
#
# 📁 디렉터리 구조 예시
#  pages/
#    logo.py                 ← (현재 파일)
#    logo_pages/
#      01_brief.py
#      02_text.py
#      03_sketch.py
#      04_generate.py
#
# 🔧 하위 페이지 작성 규칙(권장)
#  - 상단에 TITLE = "…"
#  - def render(): 내부에 Streamlit UI 구현
#
# 🧭 정렬 규칙
#  - 파일명이 "02_text.py" 처럼 숫자 프리픽스를 가지면 해당 숫자 오름차순으로 정렬
#  - 프리픽스가 없으면 뒤로 밀려 표시(정렬 키 9999)
#
# 🙋 사용법
#  - 이 파일을 Streamlit 멀티페이지 앱에서 사용(예: `streamlit run Home.py`)
#  - 또는 단독 페이지로도 활용 가능
# =====================================================================

from pathlib import Path
import importlib.util
import streamlit as st
import re, unicodedata
from auth_guard import require_login

# -----------------------------------------------------------------------------
# 🔐 로그인 가드
# - 세션에 유효한 로그인 정보가 없으면 지정 페이지로 이동시키는 보호막.
# - dest 인자는 로그인 성공 후 돌아올 목적지(또는 리디렉션 경로)에 사용.
#   프로젝트 규칙에 맞게 필요 시 수정하세요.
# -----------------------------------------------------------------------------
require_login(dest="pages/insta.py")

# -----------------------------------------------------------------------------
# 🧩 페이지 메타 설정
# - set_page_config는 멀티페이지/중복 호출 환경에서 예외가 날 수 있어 안전 처리
# -----------------------------------------------------------------------------
try:
    st.set_page_config(page_title="Logo", page_icon="🎨", layout="wide")
except Exception:
    pass

# -----------------------------------------------------------------------------
# ✅ 외부 백엔드 상태 플래그 (필요 시 UI 경고 등에 활용)
# -----------------------------------------------------------------------------
OK = True

# -----------------------------------------------------------------------------
# 📂 하위 단계(.py) 파일들이 위치한 디렉터리
#   - 현재 파일 기준으로 /logo_pages 폴더를 바라봅니다.
# -----------------------------------------------------------------------------
LOGO_DIR = Path(__file__).resolve().parent / "logo_pages"

def _load_module(py_path: Path, module_name: str):
    """
    동적으로 .py 파일을 import하여 모듈 객체를 반환합니다.

    Args:
        py_path: 불러올 파이썬 파일 경로
        module_name: 임의의 유니크 모듈명(충돌 방지용)

    Returns:
        모듈 객체 (importlib로 로드됨)
    """
    spec = importlib.util.spec_from_file_location(module_name, str(py_path))
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader  # 로더가 없으면 import 불가
    spec.loader.exec_module(mod)  # 실제 로드/실행
    return mod

def _natural_key(file_stem: str):
    """
    파일명에서 숫자 프리픽스를 추출하여 '자연스러운' 정렬 키를 만듭니다.
    예: '01_brief' → (1, '01_brief'), 'text' → (9999, 'text')

    Args:
        file_stem: 확장자를 제외한 파일명

    Returns:
        (정렬용 숫자, 소문자 파일명) 튜플
    """
    m = re.match(r"(\d+)[_\-]?(.*)", file_stem)
    return (int(m.group(1)) if m else 9999, file_stem.lower())

def _stem_to_title(stem: str) -> str:
    """
    파일 스템에서 숫자/구분자를 걷어내 사용자 친화적인 라벨을 생성합니다.
    예: '02_text' → 'text' → 'text' (표시 시엔 TITLE이 우선)

    Args:
        stem: 확장자 제외 파일명

    Returns:
        표시용 제목 문자열
    """
    s = unicodedata.normalize("NFC", stem)
    s = re.sub(r"^\d+[_-]?", "", s)   # 앞의 숫자 및 구분자(_/-) 제거
    return s.replace("_", " ").replace("-", " ").strip()

def _set_step(i: int):
    """
    현재 단계 index를 세션/URL에 반영합니다.
    - 세션: st.session_state["logo_step"]
    - URL:  st.query_params["step"]

    Args:
        i: 이동할 단계 인덱스(0-based)
    """
    st.session_state["logo_step"] = int(i)           # 세션 동기화
    st.query_params["step"] = str(int(i))            # URL 쿼리 파라미터 동기화(딥링크)

# -----------------------------------------------------------------------------
# 📥 하위 단계(.py) 수집
# - 언더스코어(_)로 시작하지 않는 파일만 대상으로 하려면 패턴을 조정하세요.
#   (현재는 "[!_]*.py"로 언더스코어 시작 파일은 제외)
# -----------------------------------------------------------------------------
files = sorted(LOGO_DIR.glob("[!_]*.py"), key=lambda p: _natural_key(p.stem))
if not files:
    st.error(f"하위 페이지가 없습니다: {LOGO_DIR}")
    st.stop()

# -----------------------------------------------------------------------------
# 🏷️ 모듈 로드 + 라벨 생성
# - 각 하위 페이지 모듈: TITLE(선택), render()(권장)
# -----------------------------------------------------------------------------
pages = []
for i, p in enumerate(files):
    # 충돌 방지를 위해 파일명+인덱스를 조합한 유니크 모듈명 부여
    mod = _load_module(p, f"logo_{p.stem}_{i}")
    title = getattr(mod, "TITLE", None) or _stem_to_title(p.stem)
    pages.append((p, title, mod))

labels = [t for _, t, _ in pages]

# -----------------------------------------------------------------------------
# 🔄 쿼리파라미터 ↔ 세션 동기화
# - 세션의 logo_step을 우선 사용하되, 없으면 URL ?step= 값 사용
# - 유효 범위를 벗어나면 보정
# - 최종적으로 URL에도 일치값을 반영
# -----------------------------------------------------------------------------
idx = st.session_state.pop("logo_step", None)  # 세션 우선
if idx is None:
    qp = st.query_params
    try:
        idx = int(qp.get("step", 0))
    except Exception:
        idx = 0

idx = max(0, min(idx, len(pages) - 1))  # 범위 보정

# URL에 표시된 step이 실제 선택 인덱스와 다르면 갱신
if st.query_params.get("step") != str(idx):
    st.query_params["step"] = str(idx)

# -----------------------------------------------------------------------------
# 🧭 사이드바 네비게이션
# - 각 단계로 직접 점프할 수 있는 버튼들을 렌더링합니다.
# -----------------------------------------------------------------------------
st.sidebar.subheader("🎨 Logo")
for i, label in enumerate(labels):
    st.sidebar.button(
        f"{i+1}) {label}",
        key=f"logo_nav_btn_{i}",
        use_container_width=True,
        on_click=lambda i=i: _set_step(i),  # 주의: late-binding 방지 위해 i=i
    )

# -----------------------------------------------------------------------------
# 🧱 페이지 헤더/상태 표시
# -----------------------------------------------------------------------------
st.title(f"Logo · {labels[idx]}")
if not OK:
    # 예: 외부 생성 백엔드가 오프라인일 때 알림
    st.warning("백엔드가 오프라인일 수 있어요. (진행은 가능)")

# -----------------------------------------------------------------------------
# 🖨️ 선택된 단계 렌더링
# - 하위 모듈에 render()가 있으면 호출
# - 없으면 import 시 실행된 코드만 존재할 수 있으므로 안내 메시지 출력
# -----------------------------------------------------------------------------
_, _, mod = pages[idx]
if hasattr(mod, "render") and callable(mod.render):
    mod.render()
else:
    st.info("이 페이지 파일에 render() 함수가 없어, import 시 실행된 코드만 표시됩니다.")
