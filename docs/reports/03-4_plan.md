# 03-4 · 공통 표본 재추정(`analysis/transmission.py` 수정) 계획 제안
- 날짜: 2026-11-19
- 담당: Gemini
- 커밋: (기준 커밋 5441dfc 위에서 작성)

## 한 일
- `git pull` 로 최신 `claude/gifted-turing-2ir62z` 브랜치를 받고, `docs/tasks/03_transmission.md` 에 추가된 `03-4` 지시사항(공통 표본 `2009-04 ~` 주 결과 + `2008-10 ~` 금융위기 포함 점검, `spec` 열 추가)을 확인했다.
- 코드 수정 전에 함수 변경·실행 조합·CSV 스키마 변경 계획을 5줄로 정리해 제안한다.
- `analysis/transmission.py` 및 CSV 파일은 사용자 확인 후 수정·실행한다.

## 실행 명령
### 1) 최신화 확인
```bash
git pull && git log -n 5 --oneline
```

### 2) 커밋·푸시 후 최종 상태 확인
```bash
git status
```

## 출력
### 1) 최신화 확인
```text
From https://github.com/Miibaru/Rate-Ripple
   1302db2..5441dfc  claude/gifted-turing-2ir62z -> origin/claude/gifted-turing-2ir62z
Updating 1302db2..5441dfc
Fast-forward
 docs/DEVLOG.md                |  8 ++++++++
 docs/tasks/03_transmission.md | 15 ++++++++++++++-
 2 files changed, 22 insertions(+), 1 deletion(-)
5441dfc 분석 ① 공통 표본 재추정(03-4) 지시 추가
077f159 03-3 결과·검산 기록
1302db2 03-3 보고서에 푸시 후 최종 git status 출력 추가
8daf234 03-2·03-3 분포시차 회귀 코드 구현, 결과 CSV 및 보고서 추가
2decde2 03-2 제안 검토: pvalue 열·시점 CSV·정의 보완
```

### 2) 커밋·푸시 후 최종 상태 확인
```text
On branch claude/gifted-turing-2ir62z
Your branch is up to date with 'origin/claude/gifted-turing-2ir62z'.

nothing to commit, working tree clean
```

## 결과 정리
### `analysis/transmission.py` 수정 제안 (5줄)
1. `make_lagged(df, K, sample_start=None)` — 원자료는 `2008-03` 부터 그대로 읽어 차분과 `0..K` 시차 열을 만든 **뒤**, `sample_start` 가 지정되면 `date >= sample_start` 로 자르고(시차 부족으로 지정 시작일부터 시작할 수 없으면 예외 발생) 유효 표본을 확정합니다.
2. 실행 조합 `SPECS` 정의 — `main` (`sample_start="2009-04"`, `K ∈ (12, 6)`) 4개 조합과 `crisis_check` (`sample_start="2008-10"`, `K ∈ (6,)`) 2개 조합, 총 6개 조합을 순회하며 각 조합의 유효 관측치 `T` 로 관행식 `floor(4·(T/100)^(2/9))` 와 `12` 를 `hac_lags` 로 사용합니다.
3. 추정·HAC 옵션 유지 — `fit_dl()`, `cumulative()`, `timing()` 의 계산식과 `statsmodels` HAC 기본값(`use_correction=False`, `use_t=False`, Bartlett 커널)은 기존과 동일하게 유지합니다.
4. CSV 스키마 확장 — `data/processed/transmission_coefs.csv` (`spec, K, k, beta, se, pvalue, cum, cum_se, hac_lags, n_obs, sample_start, sample_end`, 총 54행)와 `data/processed/transmission_timing.csv` (`spec, K, hac_lags, n_obs, B_K, k_50, k_90, last_sig_k, r2, dw`, 총 6행) 맨 앞에 `spec` 열을 추가해 덮어씁니다.
5. 확인 출력 추가 — `main` 의 `K=12`·`K=6` 이 동일한 `n_obs` 와 표본 기간인지 점검해 출력하고, `main (K=6)` 과 `crisis_check (K=6)` 의 `β_0`, `B_K`, `k_50`, `k_90` 나란히 비교 결과를 함께 출력합니다.

## 사용자가 결정할 것
- 위 `03-4` 수정 제안을 승인해 주시면 `analysis/transmission.py` 수정, 실행(CSV 갱신), `docs/reports/03-4_results.md` 보고를 진행하겠습니다. (수정·보완할 부분이 있으면 알려주세요.)

## 문제 / 이상한 점
- 없음
