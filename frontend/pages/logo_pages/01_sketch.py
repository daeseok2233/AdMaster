# pages/logo_pages/01_sketch.py
# =====================================================================
# ✏️ Step 1/4. Sketch — 로고 심볼 HINT 스케치/업로드 페이지
#
# 이 모듈은 1024x1024 고정 캔버스에서:
#  1) 직접 그리기(freedraw/line/rect/circle/transform)
#  2) 이미지 업로드 후 리사이즈(Fit: Stretch/Contain/Cover)
#  3) 건너뛰기(스케치 없이 다음 단계)
# 를 지원합니다.
#
# ✅ 핵심 특징
#  - 계정 전환 가드: 로그인 사용자 변경 시 이전 세션 흔적(스케치 등) 완전 초기화
#  - 세션 저장: 스케치 결과를 다양한 키(b64/bytes/rgba 등)로 세션에 저장
#  - 캔버스: streamlit-drawable-canvas 기반, 배경/선 색·두께 선택
#  - 업로드: 1024x1024로 맞춤(Contain 시 여백 색상 지정), 초기 드로잉으로 삽입
#  - 건너뛰기: 스케치 없이 다음 단계로 진행(세션 값 클리어)
#
# 🧩 의존성
#  - Pillow, NumPy, streamlit, streamlit-drawable-canvas(직접 그리기 사용 시)
#
# 🧭 하위 단계로의 이동
#  - _go_text_page(): step=1(Text/Mask)로 이동(세션/쿼리파라미터 동기화 + rerun)
#
# 🧱 세션 키 설계
#  - LOGO_STATE_KEYS: 사용자 전환 시 초기화할 로고 관련 키 묶음
#  - sketch_*: 스케치 결과를 여러 형식으로 저장(b64/bytes/rgba/size)
#
# 🙋 사용 팁
#  - 컨테이너/배포 환경에서 캔버스가 없으면 업로드 이미지만 저장 가능
#  - 업로드 FIT 모드 선택에 따라 배경/여백 처리 로직이 달라짐
# =====================================================================

from __future__ import annotations
import io, base64, hashlib, uuid, time   # ← time 추가 (cache busting, timestamp)
from datetime import datetime
from typing import Optional, Tuple

import numpy as np
from PIL import Image, ImageOps, ImageDraw
import streamlit as st

# ===== 계정 전환 가드 & 세션/캐시 리셋 유틸 =====
# - 다른 계정으로 전환되면 이전 사용자 흔적(스케치/프롬프트 등)을 제거합니다.
LOGO_STATE_KEYS = [
    "generated_images", "used_prompt", "job_id", "brief_id",
    "sketch_png_b64","sketch_final_png_b64","sketch_result_b64",
    "sketch_canvas_b64","sketch_bytes_b64","sketch_rgba_b64",
    "text_mask_png_b64","text_info","llm_inputs",
    "logo_step",
]

def _read_current_owner() -> tuple[Optional[int], Optional[str]]:
    """세션에서 현재 로그인 사용자 식별자 추출 (id/username)."""
    uid = st.session_state.get("user_id")
    uname = st.session_state.get("username")
    return uid, uname

def _reset_logo_state_all():
    """로고 관련 세션 상태/캐시를 완전 초기화."""
    for k in LOGO_STATE_KEYS:
        if k in st.session_state:
            del st.session_state[k]
    try:
        st.cache_data.clear()
    except Exception:
        pass
    # 캐시 무효화를 강제하고 싶을 때 사용할 수 있는 넘버
    st.session_state["cache_bust"] = str(int(time.time() * 1000))

def _ensure_session_owner_guard():
    """
    로그인 사용자 변경 감지 → 이전 사용자 잔여 상태 제거.
    - 서로 다른 계정 간 스케치/마스크 값이 섞여 보이는 문제 예방.
    """
    cur_owner = _read_current_owner()
    prev_owner = st.session_state.get("_logo_session_owner")
    if cur_owner and cur_owner != prev_owner and (cur_owner[0] is not None or cur_owner[1]):
        _reset_logo_state_all()
        st.session_state["_logo_session_owner"] = cur_owner

# ===== 캔버스 모듈 확인 =====
# - 캔버스가 없으면 업로드 이미지만 저장 가능(직접 그리기 비활성)
try:
    from streamlit_drawable_canvas import st_canvas  # type: ignore
    _HAS_CANVAS = True
except Exception:
    _HAS_CANVAS = False

TITLE = "✏️ Step 1/4. Sketch"
CANVAS_W = CANVAS_H = 1024  # 1:1 정사각, 출력 사이즈 고정

# ================= Utils =================
def pil_to_data_url(im: Image.Image, fmt: str = "PNG") -> str:
    """PIL 이미지를 data URL(base64)로 변환 → 캔버스 초기 드로잉에 삽입 시 사용."""
    buf = io.BytesIO()
    im.save(buf, format=fmt)
    return f"data:image/{fmt.lower()};base64,{base64.b64encode(buf.getvalue()).decode()}"

def pil_to_b64_png(img: Image.Image) -> str:
    """PIL 이미지를 base64 PNG 문자열로 직렬화하여 세션에 저장."""
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("utf-8")

def pil_to_png_bytes(img: Image.Image) -> bytes:
    """다운로드 버튼에서 사용할 PNG 바이트 생성."""
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

def b64_to_pil(b64png: str) -> Image.Image:
    """base64 PNG를 PIL Image(RGBA)로 복원."""
    return Image.open(io.BytesIO(base64.b64decode(b64png))).convert("RGBA")

def file_to_pil(uploaded) -> Image.Image:
    """
    업로드 파일을 PIL Image로 변환.
    - EXIF 회전 보정
    - RGB/RGBA 외 모드는 RGBA로 변환(툴체인 일관성)
    """
    img = Image.open(uploaded)
    img = ImageOps.exif_transpose(img)
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA")
    return img

def np_to_pil(arr: np.ndarray) -> Image.Image:
    """
    캔버스에서 얻은 numpy image_data를 PIL로 변환.
    - dtype 보정(uint8) 및 채널 수(2D/3D)에 따른 모드 결정
    """
    if arr.dtype != np.uint8:
        arr = np.clip(arr, 0, 255).astype(np.uint8)
    if arr.ndim == 2:
        return Image.fromarray(arr, mode="L").convert("RGBA")
    if arr.ndim == 3 and arr.shape[-1] == 4:
        return Image.fromarray(arr, mode="RGBA")
    return Image.fromarray(arr, mode="RGB").convert("RGBA")

def overlay_grid(img: Image.Image, step: int = 128, alpha: int = 80) -> Image.Image:
    """
    (옵션) 미리보기용 격자/중심선 오버레이 생성.
    - 디자인 배치/정렬 가이드로 활용.
    """
    im = img.copy()
    draw = ImageDraw.Draw(im, "RGBA")
    w, h = im.size
    draw.rectangle([(0, 0), (w - 1, h - 1)], outline=(0, 0, 0, alpha))
    for x in range(step, w, step):
        draw.line([(x, 0), (x, h)], fill=(0, 0, 0, alpha // 2), width=1)
    for y in range(step, h, step):
        draw.line([(0, y), (w, y)], fill=(0, 0, 0, alpha // 2), width=1)
    draw.line([(w // 2, 0), (w // 2, h)], fill=(0, 0, 0, alpha), width=2)
    draw.line([(0, h // 2), (w, h // 2)], fill=(0, 0, 0, alpha), width=2)
    return im

def _rgba_or_hex_to_hex(v) -> str:
    """RGBA 튜플/HEX 문자열을 HEX로 정규화."""
    if isinstance(v, str) and v.startswith("#"):
        return v
    if isinstance(v, tuple) and len(v) in (3, 4):
        r, g, b = v[:3]
        return f"#{r:02x}{g:02x}{b:02x}"
    return "#000000"

def fit_to_1024(img: Image.Image, mode: str = "Stretch", letterbox_color: Tuple[int,int,int,int] = (255,255,255,255)) -> Image.Image:
    """
    업로드 이미지를 1024x1024로 맞추는 유틸.
    - Stretch: 종횡비 무시/늘림
    - Contain: 긴 변 기준 축소 후 여백 채우기(letterbox_color)
    - Cover: 짧은 변 기준 확대 후 중앙 크롭
    """
    img = img.convert("RGBA")
    w, h = img.size

    if mode == "Stretch":
        return img.resize((CANVAS_W, CANVAS_H), Image.LANCZOS)

    scale_contain = min(CANVAS_W / w, CANVAS_H / h)
    scale_cover   = max(CANVAS_W / w, CANVAS_H / h)

    if mode == "Contain":
        nw, nh = int(w * scale_contain), int(h * scale_contain)
        resized = img.resize((nw, nh), Image.LANCZOS)
        canvas = Image.new("RGBA", (CANVAS_W, CANVAS_H), letterbox_color)
        ox, oy = (CANVAS_W - nw) // 2, (CANVAS_H - nh) // 2
        canvas.alpha_composite(resized, (ox, oy))
        return canvas

    if mode == "Cover":
        nw, nh = int(w * scale_cover), int(h * scale_cover)
        resized = img.resize((nw, nh), Image.LANCZOS)
        left = (nw - CANVAS_W) // 2
        top  = (nh - CANVAS_H) // 2
        return resized.crop((left, top, left + CANVAS_W, CANVAS_H + top))

    # 지정 외 값은 안전하게 Stretch로 처리
    return img.resize((CANVAS_W, CANVAS_H), Image.LANCZOS)

# ── 내부 라우터 ─────────────────────────────
def _go_text_page():
    """다음 단계(step=1: Text/Mask)로 이동. 쿼리파라미터/세션 동기화 후 rerun."""
    st.session_state["logo_step"] = 1
    try:
        st.query_params.update({"step": "1"})
    except Exception:
        # 구버전 호환
        st.experimental_set_query_params(step="1")
    st.rerun()

# ===== 세션 저장 =====
def _save_sketch_to_session(img: Image.Image):
    """스케치 이미지를 여러 형식으로 세션에 동기 저장."""
    b64 = pil_to_b64_png(img)
    for k in ("sketch_png_b64","sketch_final_png_b64","sketch_result_b64","sketch_canvas_b64","sketch_bytes_b64","sketch_rgba_b64"):
        st.session_state[k] = b64
    st.session_state["sketch_W"], st.session_state["sketch_H"] = (CANVAS_W, CANVAS_H)

def _clear_sketch_from_session():
    """건너뛰기 선택 시 스케치 관련 값을 완전 제거(다음 단계 혼선 방지)."""
    for k in ("sketch_png_b64","sketch_final_png_b64","sketch_result_b64","sketch_canvas_b64","sketch_bytes_b64","sketch_rgba_b64","sketch_W","sketch_H"):
        st.session_state.pop(k, None)

# =============== Page ===============
def render():
    """
    메인 렌더 함수.
    - UI 레이아웃: 좌(입력/캔버스) · 우(도구/옵션)
    - 모드: 직접 그리기 / 이미지 업로드 / 건너뛰기
    - 결과: PNG 다운로드, 세션 자동 저장, 다음 단계 이동
    """
    try:
        st.set_page_config(page_title=TITLE, page_icon="✏️", layout="wide")
    except Exception:
        pass

    # ★★★ 로그인 사용자 변경 가드 (가장 먼저 실행) ★★★
    _ensure_session_owner_guard()

    # 진행률/헤더/가이드
    st.progress(25, text="Step 1/4 — Sketch")
    st.title("✏️ Step 1. Sketch")
    st.caption("이 단계에서는 만들고 싶은 로고 이미지를 스케치 합니다. 다음 단계(2/4 Text)에서는 텍스트를 배치합니다.")

    # 사용 방법 안내(기본 펼침)
    with st.expander("🧭 사용 방법 ", expanded=True):
        st.markdown(
            "**로고의 심볼 HINT 이미지**를  제작하는 페이지 입니다  \n"
            "**원하는 HINT 입력 방식**을 선택하고 이미지를 업로드 하거나, 캔버스 위에 직접 그려보세요!  \n"
            "캔버스에 그리거나, 업로드 이미지를 배경으로 두고 **즉시 미리보기**를 확인합니다.  \n"
            "HINT를 참고하여 로고를 제작해 드릴게요!"
        )

    st.info("출력 해상도: **1024 × 1024 px 고정** ")
    st.divider()

    # 좌: 입력/캔버스, 우: 도구/옵션
    left, right = st.columns([1.35, 1], gap="large")

    # ────────── 우측: 도구/옵션 패널 ──────────
    with right:
        st.subheader("🎛️ 도구 & 옵션")

        # 드로잉 모드(캔버스 모듈 필요)
        drawing_mode = st.selectbox(
            "드로잉 모드",
            ["freedraw", "line", "rect", "circle", "transform", None],
            index=0,
            format_func=lambda x: "그리기 없음" if x is None else x,
            key="draw_mode",
        )
        stroke_w = st.slider("선 두께", 1, 80, 6, key="stroke_w")

        # 펜/지우개 선택(흰색은 업샘플·마스킹 가이드 등에서 유용)
        stroke_color_label = st.radio("펜/지우개 선택", ("검정", "흰색"), index=0, horizontal=True, key="stroke_color_choice")
        if stroke_color_label == "검정":
            st.session_state["stroke_c"] = "#000000"
        else:
            st.session_state["stroke_c"] = "#FFFFFF"

        st.markdown("#### 업로드 맞춤 방식")
        # 업로드 이미지를 1024로 맞추는 방식(Stretch/Contain/Cover)
        fit_mode = st.selectbox(
            "이미지 업로드 시 1024×1024에 맞추는 방법",
            ["Stretch(늘림)", "Contain(여백 추가)", "Cover(가운데 크롭)"],
            index=0, key="fit_mode",
        )

        # Contain 모드일 때만 여백 색상 노출
        letterbox_color = st.session_state.get("letterbox_color", "#FFFFFF")
        if "Contain" in st.session_state.get("fit_mode", "Stretch"):
            letterbox_color = st.color_picker("Contain 여백 색상", letterbox_color, key="letterbox_color")

        st.markdown("#### 빈 캔버스 옵션 (직접 그리기/건너뛰기)")
        bg_color_blank = st.color_picker("빈 캔버스 배경색", "#ffffff", key="bg_blank")

        st.markdown("---")
        # 미리보기용 격자 가이드(렌더 결과 시 오버레이에 사용할 수 있음)
        guide_grid = st.toggle("격자 가이드(미리보기 전용)", value=True, key="guide_grid")

    # ────────── 좌측: 입력/캔버스 ──────────
    result_img: Optional[Image.Image] = None
    with left:
        st.subheader("🧩 입력 방식")
        mode = st.radio(
            "원하는 방식을 고르세요",
            options=["직접 그리기", "이미지 업로드", "건너뛰기(빈 배경)"],
            horizontal=True, key="sketch_mode",
        )

        st.markdown("### 🎨 스케치 영역")
        canvas = None

        # 1) 직접 그리기
        if mode == "직접 그리기":
            if not _HAS_CANVAS:
                st.error("`streamlit-drawable-canvas` 미설치: `pip install streamlit-drawable-canvas`")
            else:
                # 캔버스 배경(빈 캔버스 색)
                bg_hex = _rgba_or_hex_to_hex(st.session_state.get("bg_blank", "#ffffff"))
                canvas = st_canvas(
                    fill_color="#0000ff55",  # 도형 내부 기본 색(반투명 파랑)
                    stroke_width=st.session_state["stroke_w"],
                    stroke_color=st.session_state["stroke_c"],
                    background_color=bg_hex,
                    height=CANVAS_H, width=CANVAS_W,
                    drawing_mode=st.session_state["draw_mode"],
                    update_streamlit=True,
                    key="canvas_draw_fixed",
                )
                if canvas is not None and canvas.image_data is not None:
                    result_img = np_to_pil(canvas.image_data)

        # 2) 이미지 업로드
        elif mode == "이미지 업로드":
            up = st.file_uploader("이미지 업로드 (PNG/JPG)", type=["png", "jpg", "jpeg"], key="upload_main")
            reset = st.button("↩️ 캔버스 리셋", use_container_width=True)

            if up is None:
                st.info("이미지를 업로드하면 1024×1024로 맞춘 배경 위에서 바로 그릴 수 있어요.")
            else:
                raw = file_to_pil(up)
                # 스트림릿 selectbox 표시문구 → 내부 로직용 키 변환
                fit_choice = "Stretch" if "Stretch" in st.session_state.get("fit_mode", "Stretch") \
                    else ("Contain" if "Contain" in st.session_state.get("fit_mode", "Stretch") else "Cover")

                # Contain 모드일 때 letterbox RGBA 생성
                if fit_choice == "Contain":
                    hexv = st.session_state.get("letterbox_color", "#FFFFFF")
                    lb_rgba = (int(hexv[1:3], 16), int(hexv[3:5], 16), int(hexv[5:7], 16), 255)
                else:
                    lb_rgba = (255, 255, 255, 255)

                # 업로드 이미지를 1024로 맞춤
                fitted = fit_to_1024(raw, mode=fit_choice, letterbox_color=lb_rgba)

                if not _HAS_CANVAS:
                    # 캔버스 미사용 환경: 업로드 이미지만 저장/미리보기
                    st.warning("캔버스 모듈이 없어 업로드 이미지만 저장할 수 있습니다. (`pip install streamlit-drawable-canvas`)")
                    st.image(fitted, caption="1024×1024로 맞춘 업로드 이미지", use_container_width=True)
                    result_img = fitted
                else:
                    # 캔버스 초기 드로잉에 업로드 이미지를 '배경' 레이어처럼 삽입
                    initial = {
                        "objects": [{
                            "type": "image",
                            "left": 0, "top": 0,
                            "width": CANVAS_W, "height": CANVAS_H,
                            "scaleX": 1, "scaleY": 1,
                            "opacity": 1,
                            "src": pil_to_data_url(fitted, fmt="PNG"),
                            "selectable": False, "evented": False,  # 배경 고정
                        }]
                    }
                    # 캔버스 키에 변화를 주어 리셋/옵션 변경 시 새로 생성되도록 구성
                    key_seed_src = hashlib.md5(fitted.tobytes()).hexdigest()[:8]
                    key_seed_mode = hashlib.md5(fit_choice.encode()).hexdigest()[:4]
                    key_seed_reset = uuid.uuid4().hex[:6] if reset else "noreset"
                    canvas_key = f"canvas_upload_{key_seed_src}_{key_seed_mode}_{key_seed_reset}"

                    canvas = st_canvas(
                        fill_color="#0000ff55",
                        stroke_width=st.session_state["stroke_w"],
                        stroke_color=st.session_state["stroke_c"],
                        background_color=None,      # 배경은 initial_drawing의 image로 대체
                        height=CANVAS_H, width=CANVAS_W,
                        drawing_mode=st.session_state["draw_mode"],
                        initial_drawing=initial,   # 업로드 이미지를 첫 레이어로
                        update_streamlit=True,
                        key=canvas_key,
                    )

                    # 업로드만의 결과(배경) + 드로잉 결과를 합쳐 result_img로 사용
                    result_img = fitted
                    if canvas is not None and canvas.image_data is not None:
                        result_img = np_to_pil(canvas.image_data)

        # 3) 건너뛰기: 스케치 생성/저장 없이 다음 단계로
        else:
            result_img = None
            _clear_sketch_from_session()
            st.info("스케치를 건너뛰고 진행합니다. 스케치 이미지는 전달되지 않습니다.")

    # ────────── 하단 액션: 다운로드/저장/다음 ──────────
    st.markdown("---")
    c1, c2, c3 = st.columns(3)

    # (1) PNG 다운로드: result_img가 있을 때만 활성화
    with c1:
        if result_img is not None:
            st.download_button(
                "⬇️ PNG 다운로드",
                data=pil_to_png_bytes(result_img),
                file_name=f"sketch_{datetime.now():%Y%m%d_%H%M%S}.png",
                mime="image/png",
                use_container_width=True,
            )
        else:
            st.download_button("⬇️ PNG 다운로드", b"", disabled=True, use_container_width=True)

    # (2) 자동 저장(세션): 동일 이미지 중복 저장 최소화
    with c2:
        if result_img is not None:
            new_b64 = pil_to_b64_png(result_img)
            if st.session_state.get("sketch_png_b64") != new_b64:
                for k in ("sketch_png_b64","sketch_final_png_b64","sketch_result_b64",
                          "sketch_canvas_b64","sketch_bytes_b64","sketch_rgba_b64"):
                    st.session_state[k] = new_b64
                st.session_state["sketch_W"], st.session_state["sketch_H"] = (CANVAS_W, CANVAS_H)
            st.caption("자동 저장됨 (세션)")
        else:
            st.caption("")

    # (3) 다음 단계로 이동: 건너뛰기 or 스케치 존재 시 허용
    with c3:
        if st.button("➡️ 다음 (2/4) Text / Masking", type="primary", use_container_width=True):
            if st.session_state.get("sketch_mode") == "건너뛰기(빈 배경)":
                _go_text_page()
            elif st.session_state.get("sketch_png_b64"):
                _go_text_page()
            else:
                st.warning("먼저 스케치를 만들고 미리보기를 확인해 주세요.")

# ===== entry =====
if __name__ == "__main__":
    render()
