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

from screen_firm_risk import render_firm_risk_screen
from screen_transmission import render_transmission_screen

# 추후 화면 3을 여기에 추가한다. (화면 함수, 메뉴 이름, 주소). 첫 화면의 주소는 항상 / 다
SCREENS = [
    (render_transmission_screen, "대출금리 전달", None),
    (render_firm_risk_screen, "한계기업 비중", "firm-risk"),
]


def main() -> None:
    st.set_page_config(page_title="rate-ripple", layout="centered")
    pages = [st.Page(render, title=title, url_path=path) for render, title, path in SCREENS]
    screen = st.navigation(pages, position="top")
    # 한글 단어가 줄 끝에서 끊기지 않게 한다
    st.html("<style>p, h1, h2, h3 { word-break: keep-all !important; }</style>")
    st.markdown("**rate-ripple** 금리 파급효과 분석")
    screen.run()


if __name__ == "__main__":
    main()
