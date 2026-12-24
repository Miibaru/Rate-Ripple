# rate-ripple — 금리 파급효과 분석 대시보드

> Source available for review only; all rights reserved.

**English summary.** rate-ripple measures how Bank of Korea policy-rate changes pass through to households and firms, using only public data.

- **Method:** a monthly distributed-lag regression (12 lags, Newey-West HAC standard errors) of new bank lending rates on the base rate, 2009-04 – 2026-09; finding: about 0.78 %p of a 1 %p change reaches new lending rates within one month (`analysis/transmission.py`).
- **Data pipeline:** `collect_ecos.py` (Bank of Korea ECOS API) and `collect_dart.py` (OpenDART financial statements, firm-level analysis in progress) run in GitHub Actions with repository secrets, store raw data in SQLite, and commit only tidy CSVs to `data/processed/`.
- **Stack:** Python 3.11+, pandas, statsmodels, SQLite, matplotlib, Streamlit, GitHub Actions.
- **Run (no API key needed):** `pip install -r requirements.txt` then `streamlit run app/app.py`.
- **See:** the cumulative pass-through chart and dashboard screenshot below (`docs/figures/`) and the report in `docs/report.md` (Korean).

기준금리 변화가 가계와 기업에 어떻게 번지는지 한국은행·금융감독원 공공 데이터로 분석하는 프로젝트입니다.
결과는 Streamlit 대시보드와 짧은 보고서(`docs/report.md`)로 정리합니다.

## 질문
1. 기준금리 변화는 몇 개월 뒤, 어느 크기로 예금은행 신규 대출금리에 반영되는가? — **분석 ① 완료**
2. 금리가 +1%p·+2%p 오르면 상장사 중 이자보상배율 1 미만 한계기업 비중은 얼마나 늘어나는가? — 분석 ② 진행 예정 (OpenDART)

## 분석 ① 결과 요약
예금은행 신규취급액 대출금리(대출평균)를 대상으로 2009-04 ~ 2026-09 월별 자료(210개월)에 분포시차 회귀(시차 12개월, Newey-West 표준오차, 관행식 HAC 시차 4)를 추정했습니다.

| 항목 | 값 |
|---|---|
| 같은 달 반응 B_0 (기준금리 1%p 당) | 0.44%p |
| 1개월 누적 B_1 (기준금리 1%p 당) | 0.78%p |
| 12개월 누적 B_12 (기준금리 1%p 당, 95% 신뢰구간) | 0.68%p (0.38 ~ 0.99%p) |
| 최종 누적분의 90% 도달 | 1개월 |

출처: `data/processed/transmission_coefs.csv`, `data/processed/transmission_timing.csv` (`analysis/transmission.py`, 주 결과 `main` · `K=12` · `hac_lags=4`).
해석과 한계(내생성, 표본 기간, 구조변화)는 [`docs/report.md`](docs/report.md) 2.4~2.5절에 있습니다.

![시차별 누적 전달률](docs/figures/transmission_cumulative.png)

*실선은 주 결과(2009-04 ~ 2026-09, K=12), 음영은 95% 신뢰구간(HAC 시차 4), 회색 점선은 금융위기 포함 점검(2008-10 ~ 2026-09, K=6), 가는 점선은 완전 전달(B_k = 1)입니다.*

## 대시보드
화면 1 (기준금리 → 신규 대출금리 전달). 화면 2·3 은 분석 ② 이후 추가합니다.

![대시보드 화면 1](docs/figures/app_screen1.png)

저장소 루트에서 실행합니다 (Python 3.11 이상).

```bash
pip install -r requirements.txt
streamlit run app/app.py
```

대시보드와 그림은 커밋된 `data/processed/*.csv` 만 읽으므로 API 키 없이 실행됩니다.

## 데이터
| 자료 | 출처 | 통계표·항목 |
|---|---|---|
| 한국은행 기준금리 | 한국은행 ECOS | 722Y001 / 0101000 |
| 예금은행 대출금리(신규취급액): 대출평균·기업·가계·주택담보 | 한국은행 ECOS | 121Y006 / BECBLA01·BECBLA02·BECBLA03·BECBLA0302 |
| 가계대출 잔액: 예금은행·예금취급기관 전체 | 한국은행 ECOS | 151Y002 / 1111000·1110000 |
| 상장사 재무제표 (분석 ②) | 금융감독원 OpenDART | 수집 예정 |
| 유가증권시장 상장폐지 현황 (분석 ②) | 한국거래소 KIND | 직접 내려받음, 저장소에는 넣지 않음 ([내려받는 방법](inputs/README.md)) |

ECOS 자료는 GitHub Actions 워크플로 `ECOS 수집`(수동 실행)이 저장소 Secrets 의 키로 받아 `data/processed/ecos_monthly.csv` 로 커밋합니다.
직접 수집하려면 `.env` 에 `ECOS_API_KEY` 를 넣고 `python collect_ecos.py --start 200803` 을 실행합니다 (기본 시작 월 `201001` 은 분석 ① 표본 시작보다 늦습니다).

## 구조
```
.github/workflows/collect_ecos.yml  ECOS 수동 수집 워크플로 (GitHub Actions)
.streamlit/config.toml              대시보드 테마 설정
collect_ecos.py                     ECOS 수집
collect_dart.py                     DART·KRX 수집 (분석 ②)
analysis/transmission.py            분석 ① 분포시차 회귀 → data/processed/transmission_*.csv
analysis/plot_transmission.py       분석 ① 그림 (보고서·대시보드 공용)
app/app.py                          대시보드 진입점
app/screen_transmission.py          대시보드 화면 1
data/processed/                     분석·대시보드용 정리 표 (커밋)
inputs/                             손으로 내려받는 원본 파일 안내 (원본은 커밋하지 않음)
docs/figures/                       보고서·README용 그림과 화면 캡처
docs/report.md                      분석 보고서
docs/DEVLOG.md                      개발 기록 (단계별 결정과 검증)
docs/tasks/, docs/reports/          AI 실행 담당에게 준 작업 지시서와 실행 보고서
```

## 작업 방식
전체 계획과 분석 방법·설계의 최종 결정(모형, 시차 길이, 표본 기간 등)은 저자가 맡고, 실제 작업은 AI 도구(Claude, Gemini)가 역할을 나누어 수행했습니다. Claude 는 작업 지시서 작성·검산·문서 초안을, Gemini 는 지시서에 따른 코드 작성과 실행을 맡았습니다.
단계마다 누가 무엇을 정했고 어떻게 검증했는지는 [`docs/DEVLOG.md`](docs/DEVLOG.md) 에 남겼습니다.
