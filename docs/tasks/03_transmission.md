# 작업 지시 03 · 분석 ① 기준금리 → 신규 대출금리 전달 (analysis/transmission.py)

담당: Gemini (실행), 판단: 사용자
먼저 `AGENTS.md` 세션 시작 체크리스트를 실행하고 `CLAUDE.md` 를 읽는다. 단계마다 `docs/reports/03-N_*.md` 보고서를 올린다.

## 사용자가 정한 설계 (2026-11-19)
| 항목 | 결정 |
|---|---|
| 모형 | 분포시차 회귀(M1) + Newey-West(HAC) 표준오차 |
| 시차 길이 | K = 12 로 추정, K = 6 결과를 함께 보고 |
| 표본 | 2008-03 ~ 최신 (기준금리 체계 도입부터) |
| 종속변수 | 예금은행 신규취급액 대출금리 대출평균 `loan_rate_avg` (121Y006 / BECBLA01) 하나 |

추정식 (월별, Δ 는 전월 대비 차분, 단위 %p):

    Δ loan_rate_avg_t = α + Σ_{k=0..K} β_k · Δ base_rate_{t-k} + ε_t

- β_k: 기준금리가 1%p 바뀐 뒤 k개월째 달에 대출금리가 추가로 움직이는 크기
- 누적 전달률 B_k = β_0 + … + β_k, 표준오차는 계수 공분산행렬 V 로 sqrt(1'V1) (1 은 0..k 위치가 1 인 벡터)

## 열린 질문 (해당 단계 전에 사용자 확인, 스스로 정하지 말 것)
1. "몇 개월 뒤"를 읽는 기준: 예) 누적 전달률이 12개월 누적값의 50%·90% 를 처음 넘는 달 / 개별 β_k 가 5% 유의한 마지막 달 / 둘 다 보고
2. Newey-West 시차 수: 예) 관행식 floor(4·(T/100)^(2/9)) / K 와 같게 12 / 둘 다 보고

## 단계
### 03-1 · 표본 기간 재수집
- `python collect_ecos.py --start 200803` 실행 → `data/processed/ecos_monthly.csv` 갱신·커밋.
- 보고: 시리즈별 행 수·기간, `base_rate` 와 `loan_rate_avg` 의 2008-03 첫 값, 결측 월 여부.
- 주의: 다른 시리즈(가계대출 잔액 등)의 시작 시점이 2008-03 보다 늦으면 그대로 보고만 한다.

### 03-2 · 추정 코드 작성 (코드 전에 3~5줄 제안 → 사용자 확인)
- 새 파일 `analysis/transmission.py`. 작은 함수로 나눈다. 제안 이름:
  - `load_series()` — CSV 읽기, 2008-03 ~ 끝, 두 열만, 결측 행 제거
  - `make_lagged(df, K)` — 차분과 0..K 시차 열 만들기
  - `fit_dl(df, K, hac_lags)` — statsmodels OLS + `cov_type="HAC"`
  - `cumulative(result, K)` — 누적 전달률과 표준오차
  - `main()` — K=12, K=6 실행 → `data/processed/transmission_coefs.csv` 저장
- CSV 열: `K, k, beta, se, cum, cum_se, hac_lags, n_obs, sample_start, sample_end`
- `requirements.txt` 에 statsmodels 를 **설치된 실제 버전으로 `==` 고정**해 추가하고 이유를 적는다.

### 03-3 · 실행과 결과 보고
- 보고: 유효 표본(시차·차분으로 앞부분이 줄어듦) 시작·끝·관측치 수, K=12·K=6 의 β_k 표와 누적 전달률 표, R², 잔차 자기상관(예: Durbin-Watson).
- 열린 질문 1·2 에 대한 사용자 답에 따라 "몇 개월 뒤" 수치를 계산해 보고.
- 해석은 하지 않는다 (해석·한계 정리는 기획 담당과 사용자가 한다). 이상해 보이는 값(누적 전달률이 음수이거나 2 이상 등)은 '문제' 칸에 적는다.

## 완료 기준
- [ ] 03-1 재수집 CSV 커밋
- [ ] 열린 질문 1·2 사용자 답 반영
- [ ] `analysis/transmission.py`, `transmission_coefs.csv` 커밋, 모든 수치의 출처가 이 파일·함수
- [ ] statsmodels 버전 고정
- [ ] 보고서 03-1 ~ 03-3, 상태 출력은 커밋·푸시 후 최종 상태로
