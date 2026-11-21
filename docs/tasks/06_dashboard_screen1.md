# 작업 지시 06 · 대시보드 화면 1: 기준금리 → 신규 대출금리 전달

담당: Gemini (실행), 판단: 사용자
먼저 `AGENTS.md` 세션 시작 체크리스트를 실행하고 `CLAUDE.md` 를 읽는다. 단계마다 `docs/reports/06-N_*.md` 보고서를 올린다.

## 사용자가 정한 설계 (2026-11-21)
| 항목 | 결정 |
|---|---|
| 화면 구성 | 누적 전달률 그림 + 핵심 수치 + 기준금리·대출금리 원자료 시계열 |
| 그래프 방식 | matplotlib 재사용 (`analysis/plot_transmission.py` 의 `plot_cumulative()` 를 불러 `st.pyplot` 으로 표시) |
| 범위 | 로컬 실행까지만. 배포는 화면 3개가 갖춰진 뒤 별도 지시서 |

## 원칙
- 입력은 커밋된 CSV 3개만: `data/processed/ecos_monthly.csv`, `transmission_coefs.csv`, `transmission_timing.csv`. **회귀를 다시 돌리지 않는다.**
- 화면의 모든 숫자는 CSV 에서 읽어 코드로 표시한다. 숫자를 문자열에 직접 적지 않는다.
- 각 그래프·수치 묶음 아래에 출처(파일·함수)를 작은 글씨(`st.caption`)로 남긴다.
- 지시서에 없는 화면 요소(선택 상자, 추가 차트, 해석 문장 등)는 넣지 않는다. 넣고 싶은 것이 있으면 보고서 '제안' 칸에 적는다.

## 화면 1 내용 (위에서 아래 순서)
1. **앱 제목** `rate-ripple`, 화면 제목 "기준금리 → 신규 대출금리 전달", 한 줄 질문: "기준금리 변화는 몇 개월 뒤, 어느 크기로 예금은행 신규 대출금리에 반영되는가?"
2. **핵심 수치 카드 4개** (`st.metric`, 모두 `main`, K=12, 관행식 HAC 시차 행):
   - 같은 달 반응 B_0 — `transmission_coefs.csv` 의 k=0 `cum`
   - 1개월 누적 B_1 — k=1 `cum`
   - 12개월 누적 B_12 — k=12 `cum`, 도움말(`help`)에 95% 신뢰구간 `cum ± 1.96·cum_se`
   - 최종값의 90% 도달 — `transmission_timing.csv` 의 `k_90` ("N개월")
   - 단위 표기: "기준금리 1%p 당 %p". 소수 둘째 자리까지.
3. **누적 전달률 그림**: `load_plot_data()` → `plot_cumulative(main_df, crisis_df, out_path=None)` 의 Figure 를 `st.pyplot` 으로. 그림 아래 캡션은 `docs/report.md` 의 그림 1 캡션과 같은 뜻으로.
4. **원자료 시계열**: `ecos_monthly.csv` 의 `base_rate`(기준금리)와 `loan_rate_avg`(신규 대출금리 대출평균) 수준(%)을 한 그림에 두 선으로. x축 월, y축 "금리 (%)". 각 시리즈는 자기 결측만 빼고 그린다(최근 달은 기준금리만 있을 수 있음). 글꼴·크기 설정은 05 그림과 맞춘다. 그림 아래 자료 기간(시리즈별 첫 달 ~ 마지막 달)을 캡션으로 표시.
5. **맺음 한 줄** (`st.caption`): "해석과 한계(내생성, 표본 기간, 구조변화)는 보고서 docs/report.md 2.4~2.5 절 참고"

## 단계
### 06-1 · 구현 계획 제안 (코드 전에 3~5줄 → 사용자 확인)
- `docs/reports/06-1_plan.md` 에 아래를 적고 커밋·푸시한 뒤 멈춘다.
  - 파일 구성 제안. 기본안: 진입점 `app/app.py`(앱 제목·화면 목록, 나중에 화면 2·3 추가), 화면 1 `app/screen_transmission.py`. 다른 구성이 낫다면 이유와 함께.
  - `streamlit run app/app.py` 를 저장소 루트에서 실행할 때 `analysis.plot_transmission` 을 어떻게 import 할지 (Streamlit 은 스크립트 폴더 `app/` 을 경로에 넣으므로 그냥은 안 될 수 있다). 선택지와 장단점.
  - 시계열 그림 함수를 어디에 둘지 (`analysis/plot_transmission.py` 에 추가 vs 화면 파일 안).
  - Streamlit 을 한 문단으로 설명 (무엇이고, 스크립트가 위에서 아래로 다시 실행되는 방식, `st.cache_data` 를 쓸지).
- 설치는 아직 하지 않는다. 현재 설치 여부만 확인해 적는다.

### 06-2 · 구현과 실행
- `streamlit` 을 설치하고 **실제 버전으로 `==` 고정**해 `requirements.txt` 에 이유와 함께 추가한다.
- `analysis/plot_transmission.py` 의 기존 동작(그림 파일 저장, 콘솔 출력)은 바꾸지 않는다. 바꿔야 하면 멈추고 보고한다.
- 실행: `streamlit run app/app.py --server.headless true` 로 띄우고, 화면이 오류 없이 뜨는지 확인한다.
- 화면 캡처: 가능하면 headless 브라우저로 전체 화면을 캡처해 `docs/figures/app_screen1.png` 로 커밋한다. 환경에 브라우저가 없으면 설치하지 말고 보고서에 적는다 (사용자가 직접 캡처).

## 보고 (`docs/reports/06-2_screen1.md`)
- 실행 명령, Streamlit 버전, 실행 로그(오류·경고 그대로)
- 화면에 표시된 수치 4개와 같은 값을 CSV 에서 직접 읽은 값을 나란히 적은 대조표 (반올림 전 값 포함)
- 시계열 캡션에 나온 시리즈별 자료 기간
- 캡처 파일 경로 (또는 캡처하지 못한 이유)
- 해석은 하지 않는다.
