"""
rate-ripple — 금리 파급효과 분석 대시보드 진입점

사용법 (저장소 루트에서 실행):
    streamlit run app/app.py
"""

from pathlib import Path
import sys

APP_DIR = Path(__file__).resolve().parent
ROOT = APP_DIR.parent
for path in (ROOT, APP_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import streamlit as st

from screen_transmission import render_transmission_screen

# 추후 화면 2·3을 여기에 추가한다.
SCREENS = {
    "기준금리 → 신규 대출금리 전달": render_transmission_screen,
}


def main() -> None:
    st.set_page_config(page_title="rate-ripple", layout="centered")
    st.title("rate-ripple")

    # 화면이 1개뿐일 때는 불필요한 선택 위젯을 두지 않고 바로 렌더링한다.
    next(iter(SCREENS.values()))()


if __name__ == "__main__":
    main()
