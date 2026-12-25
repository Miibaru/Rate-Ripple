# rate-ripple — 금리 파급효과 분석 대시보드

> Source available for review only; all rights reserved.

기준금리 변화가 가계와 기업에 어떻게 번지는지 한국은행·금융감독원 공공 데이터로 분석하는 프로젝트입니다.
결과는 [웹 페이지](https://miibaru.github.io/Rate-Ripple/), [2쪽 요약](docs/summary.md), [상세 보고서](docs/report.md), Streamlit 대시보드에 정리했습니다.

## 핵심 발견
- **대출금리는 다음 달까지 대부분 따라 움직였습니다.** 기준금리가 1%p 움직일 때 은행의 신규 대출금리는 다음 달까지 0.78%p 움직였습니다.
- **금리가 1%p 높았다면 한계기업은 122개에서 133개로 늘었을 것입니다.** 2025년 유가증권시장 비금융 기업 735개 중 비중으로는 16.6%에서 18.1%입니다. 영업이익은 그대로라고 가정했습니다.
- **한계기업 122개 중 78개는 금리가 내려도 벗어나지 못합니다.** 3년 모두 영업손실이라 이자가 줄어도 이자를 낼 이익이 없습니다.

한계기업은 영업이익으로 이자를 다 내지 못한 해가 3년 이어진 기업입니다. 첫 번째 결과는 함께 움직인 크기이며 인과효과로 단정하지 않습니다.

<img src="docs/figures/app_screen1.gif" width="780" alt="대시보드 화면 1을 위에서 아래로 훑는 GIF: 핵심 수치 카드, 시차별 누적 전달률, 기준금리와 신규 대출금리 추이">

**English summary.** rate-ripple measures how Bank of Korea policy-rate changes pass through to households and firms, using only public data.

- **Method:** a monthly distributed-lag regression (12 lags, Newey-West HAC standard errors) of new bank lending rates on the base rate, 2009-04 – 2026-09; finding: about 0.78 %p of a 1 %p change reaches new lending rates within one month (`analysis/transmission.py`).
- **Firms:** share of KOSPI non-financial firms whose operating income failed to cover interest for three straight years: 16.6 % in 2025, rising to 18.1 % / 19.9 % had borrowing rates been 1 %p / 2 %p higher throughout, holding operating income fixed (`analysis/firm_risk.py`).
- **Data pipeline:** `collect_ecos.py` (Bank of Korea ECOS API) and `collect_dart.py` (OpenDART financial statements, 2015–2025) run in GitHub Actions with repository secrets, store raw data in SQLite, and commit only tidy CSVs to `data/processed/`.
- **Stack:** Python 3.11+, pandas, statsmodels, SQLite, matplotlib, Streamlit, GitHub Actions.
- **Live page:** https://miibaru.github.io/Rate-Ripple/ (Korean, static GitHub Pages).
- **Run the dashboard locally (no API key needed):** `pip install -r requirements.txt` then `streamlit run app/app.py`.
- **See:** the charts and dashboard screenshots below (`docs/figures/`), the two-page summary in `docs/summary.md` and the full report in `docs/report.md` (both in Korean).

## 질문
1. 기준금리 변화는 몇 개월 뒤, 어느 크기로 예금은행 신규 대출금리에 반영되는가? — **분석 ① 완료**
2. 금리가 +1%p·+2%p 오르면 상장사 중 이자보상배율 1 미만 한계기업 비중은 얼마나 늘어나는가? — **분석 ② 완료**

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

## 분석 ② 결과 요약
한계기업은 이자보상배율(영업이익 ÷ 이자)이 3년 연속 1 미만인 기업입니다. 유가증권시장 비금융 기업의 2015~2025년 재무제표로 이자보상배율을 계산하고, 금리가 3년 내내 1%p·2%p 높았다면 비중이 얼마나 늘어나는지 보았습니다. 영업이익은 그대로라고 가정했습니다.

| 항목 | 실제 | 금리 +1%p | 금리 +2%p |
|---|---|---|---|
| 2025년 한계기업 비중 (735개 기업) | 16.6% (122개) | 18.1% (133개) | 19.9% (146개) |
| 2017~2025년 평균 증가폭 | | 1.4%p | 2.8%p |

출처: `data/processed/firm_risk_share.csv` (`analysis/firm_risk.py`, 주 결과 `main`).
조건을 바꾼 비교 6가지와 해석·한계(영업이익 고정, 고정금리 차입금, 구조변화)는 [`docs/report.md`](docs/report.md) 3.2~3.5절에 있습니다.

![연도별 한계기업 비중](docs/figures/firm_risk_by_year.png)

## 대시보드
화면 1은 기준금리 → 신규 대출금리 전달, 화면 2는 금리 상승과 한계기업 비중입니다.

| 화면 1 | 화면 2 |
|---|---|
| ![대시보드 화면 1](docs/figures/app_screen1.png) | ![대시보드 화면 2](docs/figures/app_screen2.png) |

두 화면의 내용은 [웹 페이지](https://miibaru.github.io/Rate-Ripple/)에서 설치 없이 볼 수 있습니다. 이 페이지는 `main` 이 바뀌면 GitHub Actions 가 같은 결과 파일로 다시 만들어 GitHub Pages 에 올립니다.
대시보드를 직접 띄우려면 저장소 루트에서 실행합니다 (Python 3.11 이상).

```bash
pip install -r requirements.txt
streamlit run app/app.py
```

분석, 그림, 대시보드, 웹 페이지는 모두 커밋된 `data/processed/` 의 CSV 만 읽으므로 API 키 없이 실행됩니다.

## 데이터
| 자료 | 출처 | 통계표·항목 |
|---|---|---|
| 한국은행 기준금리 | 한국은행 ECOS | 722Y001 / 0101000 |
| 예금은행 대출금리(신규취급액): 대출평균·기업·가계·주택담보 | 한국은행 ECOS | 121Y006 / BECBLA01·BECBLA02·BECBLA03·BECBLA0302 |
| 가계대출 잔액: 예금은행·예금취급기관 전체 | 한국은행 ECOS | 151Y002 / 1111000·1110000 |
| 상장사 재무제표 (분석 ②) | 금융감독원 OpenDART | 사업보고서의 연결재무제표, 없으면 개별재무제표 (2015~2025년) |
| 연말 유가증권시장 상장 기업 목록 (분석 ②) | 한국거래소 (pykrx) | 2015~2025년 각 연말 |
| 유가증권시장 상장폐지 현황 (분석 ②) | 한국거래소 KIND | 직접 내려받음, 저장소에는 넣지 않음 ([내려받는 방법](inputs/README.md)) |

ECOS 자료는 GitHub Actions 워크플로 `ECOS 수집`(수동 실행)이 저장소 Secrets 의 키로 받아 `data/processed/ecos_monthly.csv` 로 커밋합니다.
직접 수집하려면 `.env` 에 `ECOS_API_KEY` 를 넣고 `python collect_ecos.py --start 200803` 을 실행합니다 (기본 시작 월 `201001` 은 분석 ① 표본 시작보다 늦습니다).

DART·KRX 자료는 워크플로 `DART 수집`(수동 실행)이 단계별로 받아 정리한 표만 커밋합니다. 재무제표 원자료 DB 는 저장소에 넣지 않고 암호화해 Actions 에 보관합니다.

## 구조
```
.github/workflows/collect_ecos.yml  ECOS 수동 수집 워크플로 (GitHub Actions)
.github/workflows/collect_dart.yml  DART·KRX 수동 수집 워크플로 (GitHub Actions)
.github/workflows/pages.yml         웹 페이지 배포 워크플로 (GitHub Pages)
.streamlit/config.toml              대시보드 테마 설정
collect_ecos.py                     ECOS 수집
collect_dart.py                     DART·KRX 수집과 영업이익·이자·차입금 추출 (분석 ②)
analysis/transmission.py            분석 ① 분포시차 회귀 → data/processed/transmission_*.csv
analysis/plot_transmission.py       분석 ① 그림 (보고서·대시보드 공용)
analysis/firm_risk.py               분석 ② 한계기업 비중 → data/processed/firm_risk_*.csv
analysis/plot_firm_risk.py          분석 ② 그림 (보고서·대시보드 공용)
app/app.py                          대시보드 진입점
app/screen_transmission.py          대시보드 화면 1
app/screen_firm_risk.py             대시보드 화면 2
web/build_page.py                   웹 페이지 만들기 (글은 web/template.html, 모양은 web/style.css)
data/processed/                     분석·대시보드용 정리 표 (커밋)
inputs/                             손으로 내려받는 원본 파일 안내 (원본은 커밋하지 않음)
docs/figures/                       보고서·README용 그림과 화면 캡처
docs/summary.md                     2쪽 요약
docs/report.md                      상세 보고서
docs/DEVLOG.md                      개발 기록 (단계별 결정과 검증)
docs/tasks/, docs/reports/          AI 실행 담당에게 준 작업 지시서와 실행 보고서
```

## 작업 방식
전체 계획과 분석 방법·설계의 최종 결정(모형, 시차 길이, 표본 기간, 한계기업 기준 등)은 저자가 맡고, 실제 작업은 AI 도구(Claude, Gemini)가 역할을 나누어 수행했습니다. 분석 ①, 화면 1, 분석 ② 의 표본 구성까지는 Claude 가 작업 지시서·검산·문서 초안을, Gemini 가 지시서에 따른 코드 작성과 실행을 맡았습니다. 분석 ② 의 재무제표 수집부터 계산, 화면 2까지는 Claude 가 코드 작성·실행·검증을 맡았습니다.
단계마다 누가 무엇을 정했고 어떻게 검증했는지는 [`docs/DEVLOG.md`](docs/DEVLOG.md) 에 남겼습니다.
