# rate-ripple — 금리 파급효과 분석 대시보드

기준금리 변화가 가계와 기업에 어떻게 번지는지 한국은행·금융감독원 공공 데이터로 분석하는 프로젝트입니다.
결과는 Streamlit 대시보드와 짧은 보고서(`docs/report.md`)로 정리합니다.

## 질문
1. 기준금리 변화는 몇 개월 뒤, 어느 크기로 예금은행 신규 대출금리에 반영되는가? — **분석 ① 완료**
2. 금리가 +1%p·+2%p 오르면 상장사 중 이자보상배율 1 미만 한계기업 비중은 얼마나 늘어나는가? — 분석 ② 진행 예정 (OpenDART)

## 분석 ① 결과 요약
2009-04 ~ 2026-09 월별 자료(210개월)로 분포시차 회귀(시차 12개월, Newey-West 표준오차)를 추정했습니다.

| 항목 | 값 (기준금리 1%p 당, %p) |
|---|---|
| 같은 달 반응 B_0 | 0.44 |
| 1개월 누적 B_1 | 0.78 |
| 12개월 누적 B_12 (95% 신뢰구간) | 0.68 (0.38 ~ 0.99) |
| 최종 누적분의 90% 도달 | 1개월 |

출처: `data/processed/transmission_coefs.csv`, `data/processed/transmission_timing.csv` (`analysis/transmission.py`).
해석과 한계(내생성, 표본 기간, 구조변화)는 [`docs/report.md`](docs/report.md) 2절에 있습니다.

![시차별 누적 전달률](docs/figures/transmission_cumulative.png)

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
| 예금은행 대출금리(신규취급액): 대출평균·기업·가계·주택담보 | 한국은행 ECOS | 121Y006 / BECBLA01·02·03·0302 |
| 가계대출 잔액: 예금은행·예금취급기관 전체 | 한국은행 ECOS | 151Y002 / 1111000·1110000 |
| 상장사 재무제표 (분석 ②) | 금융감독원 OpenDART | 수집 예정 |
| 유가증권시장 상장폐지 현황 (분석 ②) | 한국거래소 KIND | `inputs/kind_delisted.xls` ([설명](inputs/README.md)) |

ECOS 자료는 GitHub Actions 워크플로 `ECOS 수집`(수동 실행)이 저장소 Secrets 의 키로 받아 `data/processed/ecos_monthly.csv` 로 커밋합니다.
직접 수집하려면 `.env` 에 `ECOS_API_KEY` 를 넣고 `python collect_ecos.py` 를 실행합니다.

## 구조
```
collect_ecos.py                 ECOS 수집
analysis/transmission.py        분석 ① 분포시차 회귀 → data/processed/transmission_*.csv
analysis/plot_transmission.py   분석 ① 그림
app/app.py                      대시보드 진입점
app/screen_transmission.py      대시보드 화면 1
data/processed/                 분석·대시보드용 정리 표 (커밋)
inputs/                         손으로 내려받은 원본 파일
docs/report.md                  분석 보고서
docs/DEVLOG.md                  개발 기록 (단계별 결정과 검증)
docs/tasks/, docs/reports/      AI 실행 담당에게 준 작업 지시서와 실행 보고서
```

## 작업 방식
분석 방법(모형, 시차 길이, 표본 기간 등)은 저자가 정하고, 코드 작성·실행은 AI 도구(Claude, Gemini)가 지시서에 따라 맡았습니다.
단계마다 누가 무엇을 정했고 어떻게 검증했는지는 `docs/DEVLOG.md` 에 남겼습니다.
