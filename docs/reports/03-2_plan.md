# 03-2 · 분포시차 회귀(`analysis/transmission.py`) 구현 계획 제안
- 날짜: 2026-11-19
- 담당: Gemini
- 커밋: (기준 커밋 a44145b 위에서 작성)

## 한 일
- `git pull` 로 최신 `claude/gifted-turing-2ir62z` 브랜치를 받고, `docs/tasks/03_transmission.md` 03-2 지시 내용과 현재 `requirements.txt`·`statsmodels` 설치 여부를 확인했다.
- 지시서 03-2 절차("코드 전에 3~5줄 제안 → 사용자 확인")에 따라 `analysis/transmission.py` 를 작성하기 전 함수 구성과 처리 순서를 제안 문서(`docs/reports/03-2_plan.md`)로 정리해 올린다.
- 코드 및 `requirements.txt` 파일은 사용자 확인 후 작성한다.

## 실행 명령
### 1) 최신화 및 `requirements.txt`·`statsmodels` 설치 여부 확인
```bash
git pull && git log -n 5 --oneline && cat requirements.txt && python -c "import importlib.util; print('statsmodels_installed:', importlib.util.find_spec('statsmodels') is not None)"
```

### 2) 커밋·푸시 후 최종 상태 확인
```bash
git status
```

## 출력
### 1) 최신화 및 `requirements.txt`·`statsmodels` 설치 여부 확인
```text
From https://github.com/Miibaru/Rate-Ripple
   f353ae4..a44145b  claude/gifted-turing-2ir62z -> origin/claude/gifted-turing-2ir62z
   605ed4c..d740170  main       -> origin/main
Updating f353ae4..a44145b
Fast-forward
 docs/DEVLOG.md | 5 +++++
 1 file changed, 5 insertions(+)
a44145b 03-1·04-5 결과 기록
f353ae4 04-5 보고서에 푸시 후 최종 git status 출력 추가
ee20cf2 04-5 Actions 워크플로 액션 버전 v6 업그레이드 및 보고서 추가
927850c 03-1 보고서에 푸시 후 최종 git status 출력 추가
0fdc009 03-1(04-4) ECOS 재수집 결과 확인 보고서 추가
# 버전 고정 (2026-11-19 결정). 버전은 Antigravity 원격 환경에 실제 설치된 값 (docs/reports/00-4_env_check.md)
pandas==3.1.1
requests==2.34.2
statsmodels_installed: False
```

### 2) 커밋·푸시 후 최종 상태 확인
```text
On branch claude/gifted-turing-2ir62z
Your branch is up to date with 'origin/claude/gifted-turing-2ir62z'.

nothing to commit, working tree clean
```

## 결과 정리
### 1) `analysis/transmission.py` 함수 구성 및 처리 순서 제안 (5줄)
1. `load_series(csv_path)` — `data/processed/ecos_monthly.csv` 에서 `2008-03` 이후 `date`, `base_rate`, `loan_rate_avg` 만 읽고 결측 행(`2026-10` 등) 제거 및 월 연속성을 확인합니다.
2. `make_lagged(df, K)` — `loan_rate_avg` 와 `base_rate` 의 전월 대비 차분(`Δ`)을 계산하고 `Δ base_rate` 의 `0..K` 시차 열을 만든 뒤 앞부분 결측 행을 제거합니다.
3. `fit_dl(df, K, hac_lags)` — `statsmodels` OLS(`add_constant`)를 추정한 뒤 `cov_type="HAC"`(`maxlags=hac_lags`)로 Newey-West 표준오차·p값·R²·Durbin-Watson 통계량을 구합니다.
4. `cumulative(result, K)` / `timing(result, K)` — 계수 공분산행렬 부분합 `sqrt(1'V1)` 으로 누적 전달률 `B_k` 와 표준오차를 계산하고, (a) `B_K` 의 50%·90% 도달 시차(`B_K > 0` 인 경우)와 (b) 개별 `p < 0.05` 인 마지막 유의 시차를 구합니다.
5. `main()` — `K ∈ {12, 6}` × `hac_lags ∈ {floor(4·(T/100)^(2/9)), 12}` 4가지 조합을 실행해 `data/processed/transmission_coefs.csv` (`K, k, beta, se, cum, cum_se, hac_lags, n_obs, sample_start, sample_end`) 로 저장하고 요약 결과를 출력합니다.

### 2) 새로 쓰는 라이브러리·기법 설명 (`statsmodels` 및 Newey-West HAC)
`statsmodels` 는 파이썬에서 계량경제·통계 회귀 모형을 추정하고 가설검정·공분산행렬·잔차 진단 통계량(R², Durbin-Watson 등)을 제공하는 표준 라이브러리입니다. 월별 금리 시계열의 분포시차 모형에서는 오차항에 자기상관이나 이분산이 남을 수 있는데, 일반 OLS 표준오차는 이를 반영하지 못해 t-통계량이 과대평가될 수 있습니다. 이를 보완하기 위해 `OLS(...).fit(cov_type="HAC", cov_kwds={"maxlags": hac_lags})` 로 Newey-West 이분산·자기상관 일치(HAC) 공분산행렬을 계산하며, 점추정치(`β_k`, `B_k`)는 그대로 두고 표준오차와 유의확률만 시계열 자기상관에 강건하게 산출합니다.

### 3) 패키지 추가 계획 (`requirements.txt`)
- 현재 `statsmodels` 가 설치되어 있지 않아(`statsmodels_installed: False`), 승인 후 사용자 공간에 설치하고 실제 설치된 버전을 `requirements.txt` 에 `statsmodels==<설치버전>` 형식으로 고정 추가할 예정입니다.

## 사용자가 결정할 것
- 위 `analysis/transmission.py` 함수 구성·처리 순서 제안 및 `statsmodels` 패키지 설치·`requirements.txt` 고정 추가 진행 여부를 확인해 주세요. (수정하거나 보완할 부분이 있으면 알려주세요.)

## 문제 / 이상한 점
- 없음 (`statsmodels` 는 아직 미설치 상태이며, 사용자 확인 후 설치 시 `pandas==3.1.1` 과의 호환성도 함께 확인 예정)
