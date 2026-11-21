# 작업 지시 05 · 분석 ① 그림: 시차별 누적 전달률

담당: Gemini (실행), 판단: 사용자
먼저 `AGENTS.md` 세션 시작 체크리스트. 보고서는 `docs/reports/05-N_*.md`.

## 목적
`docs/report.md` 2.2 절에 넣을 그림 1개. 같은 그림을 나중에 대시보드 화면 1 에서도 쓴다.

## 그림 명세
- 입력: `data/processed/transmission_coefs.csv` 만 사용 (다시 추정하지 않는다)
- 출력: `docs/figures/transmission_cumulative.png` (가로 약 8인치 × 세로 4.5인치, dpi 200)
- x축: 기준금리 변화 후 경과 개월 k (0 ~ 12), y축: 누적 전달률 B_k (기준금리 1%p 당 %p)
- 선 2개 (hac_lags = 관행식 값인 행 사용):
  1. `main`, K=12 — 주 결과, 진한 단색 선 + 95% 신뢰구간(B_k ± 1.96·cum_se) 옅은 음영
  2. `crisis_check`, K=6 — 점검, 회색 점선 (음영 없음)
- 기준선: y = 1 (완전 전달) 가는 점선, 라벨 "완전 전달"
- 범례: "주 결과 (2009-04~, K=12)", "금융위기 포함 (2008-10~, K=6)"
- 제목 없음 (보고서 본문 캡션이 대신함), 그림 아래 작은 글씨로 출처: "출처: 한국은행 ECOS, analysis/transmission.py"
- 한글 글꼴: 먼저 `fc-list :lang=ko` 로 한글 글꼴이 있는지 확인한다. **없으면 설치하지 말고 멈춰서** 선택지(글꼴 설치 방법, 영문 라벨 사용 등)를 보고서에 적는다.

## 코드
- 새 파일 `analysis/plot_transmission.py`, 작은 함수 2~3개(데이터 읽기, 그리기, main). 코드 전에 3~5줄 제안 → `docs/reports/05-1_plan.md` 커밋 → 사용자 확인.
- matplotlib 을 설치하고 **실제 버전으로 `==` 고정**해 `requirements.txt` 에 이유와 함께 추가.

## 보고
- `docs/reports/05-2_figure.md`: 실행 명령, 그림 경로, 그림에 쓴 값 중 k=0·1·6·12 의 B_k 와 신뢰구간 (CSV 값과 같은지 확인용). 해석은 하지 않는다.
