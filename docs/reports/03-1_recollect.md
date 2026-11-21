# 03-1 (04-4) · GitHub Actions 재수집 결과 확인 (`2008-03 ~`)
- 날짜: 2026-11-19
- 담당: Gemini
- 커밋: (기준 커밋 bc770da 위에서 작성, 대상 CSV 커밋 2fdd303)

## 한 일
- `git pull` 로 `claude/gifted-turing-2ir62z` 브랜치 최신 상태를 받은 뒤, GitHub Actions(`github-actions[bot]`, 커밋 `2fdd303`)가 커밋한 `data/processed/ecos_monthly.csv` 를 읽기 전용으로 검증했다.
- 지시서 04-4 및 03-1 지침에 따라 재수집은 실행하지 않고, 시리즈별 행 수·기간, `base_rate`·`loan_rate_avg` 의 `2008-03` 첫 값, 달력 연속성 및 결측 월 여부를 계산했다.
- 사용자로부터 전달받은 Actions 실행 시간(`30초`, `0.5분`)을 함께 기록했다.

## 실행 명령
### 1) `data/processed/ecos_monthly.csv` 검증
```bash
python -c "
import pandas as pd

df = pd.read_csv('data/processed/ecos_monthly.csv')
print('=== CSV shape & columns ===')
print(df.shape, list(df.columns))

print('=== date range & calendar continuity ===')
dates = pd.to_datetime(df['date'], format='%Y-%m')
expected = pd.date_range(dates.min(), dates.max(), freq='MS').strftime('%Y-%m').tolist()
missing_dates = sorted(set(expected) - set(df['date']))
print(f'min={df[\"date\"].min()}, max={df[\"date\"].max()}, rows={len(df)}, expected_months={len(expected)}, missing_calendar_months={missing_dates}')

print('=== head(3) ===')
print(df.head(3).to_string(index=False))

print('=== tail(3) ===')
print(df.tail(3).to_string(index=False))

print('=== 2008-03 row ===')
print(df[df['date'] == '2008-03'].to_string(index=False))

print('=== per-series summary ===')
for col in df.columns:
    if col == 'date':
        continue
    s = df[['date', col]].dropna()
    na_dates = df.loc[df[col].isna(), 'date'].tolist()
    print(f'{col}: count={len(s)}, min_date={s[\"date\"].min()}, max_date={s[\"date\"].max()}, first_val={s[col].iloc[0]}, last_val={s[col].iloc[-1]}, na_count={len(na_dates)}, na_dates={na_dates}')
"
```

### 2) 커밋·푸시 후 최종 상태 확인
```bash
git status
```

## 출력
### 1) `data/processed/ecos_monthly.csv` 검증
```text
=== CSV shape & columns ===
(224, 8) ['date', 'base_rate', 'household_loan_all', 'household_loan_bank', 'loan_rate_avg', 'loan_rate_corporate', 'loan_rate_household', 'loan_rate_mortgage']
=== date range & calendar continuity ===
min=2008-03, max=2026-10, rows=224, expected_months=224, missing_calendar_months=[]
=== head(3) ===
   date  base_rate  household_loan_all  household_loan_bank  loan_rate_avg  loan_rate_corporate  loan_rate_household  loan_rate_mortgage
2008-03        5.0            480414.6             367714.4           6.90                 6.92                 6.89                6.70
2008-04        5.0            485302.9             371091.0           6.91                 6.91                 6.99                6.80
2008-05        5.0            489620.6             373854.5           6.96                 6.96                 6.95                6.79
=== tail(3) ===
   date  base_rate  household_loan_all  household_loan_bank  loan_rate_avg  loan_rate_corporate  loan_rate_household  loan_rate_mortgage
2026-08        3.0           1360752.7            1032219.8           4.40                 4.30                 4.76                4.66
2026-09        3.0           1358536.3            1030984.2           4.57                 4.49                 4.96                4.88
2026-10        3.0                 NaN                  NaN            NaN                  NaN                  NaN                 NaN
=== 2008-03 row ===
   date  base_rate  household_loan_all  household_loan_bank  loan_rate_avg  loan_rate_corporate  loan_rate_household  loan_rate_mortgage
2008-03        5.0            480414.6             367714.4            6.9                 6.92                 6.89                 6.7
=== per-series summary ===
base_rate: count=224, min_date=2008-03, max_date=2026-10, first_val=5.0, last_val=3.0, na_count=0, na_dates=[]
household_loan_all: count=223, min_date=2008-03, max_date=2026-09, first_val=480414.6, last_val=1358536.3, na_count=1, na_dates=['2026-10']
household_loan_bank: count=223, min_date=2008-03, max_date=2026-09, first_val=367714.4, last_val=1030984.2, na_count=1, na_dates=['2026-10']
loan_rate_avg: count=223, min_date=2008-03, max_date=2026-09, first_val=6.9, last_val=4.57, na_count=1, na_dates=['2026-10']
loan_rate_corporate: count=223, min_date=2008-03, max_date=2026-09, first_val=6.92, last_val=4.49, na_count=1, na_dates=['2026-10']
loan_rate_household: count=223, min_date=2008-03, max_date=2026-09, first_val=6.89, last_val=4.96, na_count=1, na_dates=['2026-10']
loan_rate_mortgage: count=223, min_date=2008-03, max_date=2026-09, first_val=6.7, last_val=4.88, na_count=1, na_dates=['2026-10']
```

### 2) 커밋·푸시 후 최종 상태 확인
```text
On branch claude/gifted-turing-2ir62z
Your branch is up to date with 'origin/claude/gifted-turing-2ir62z'.

nothing to commit, working tree clean
```

## 결과 정리
- CSV 전체 크기: `(224, 8)`, 기간 `2008-03 ~ 2026-10` (달력상 빠진 중간 월 없음: `missing_calendar_months=[]`)
- `2008-03` 첫 값:
  - `base_rate`: `5.0`
  - `loan_rate_avg`: `6.90` (`6.9`)
- 시리즈별 행 수·기간·결측 월:

| 시리즈 | 행 수(비결측) | 기간 | 첫 값 (`2008-03`) | 최근 값 | 결측 월 |
| --- | --- | --- | --- | --- | --- |
| `base_rate` | 224 | `2008-03 ~ 2026-10` | `5.0` | `3.0` (`2026-10`) | 없음 (`0`건) |
| `loan_rate_avg` | 223 | `2008-03 ~ 2026-09` | `6.9` | `4.57` (`2026-09`) | `2026-10` (`1`건) |
| `loan_rate_corporate` | 223 | `2008-03 ~ 2026-09` | `6.92` | `4.49` (`2026-09`) | `2026-10` (`1`건) |
| `loan_rate_household` | 223 | `2008-03 ~ 2026-09` | `6.89` | `4.96` (`2026-09`) | `2026-10` (`1`건) |
| `loan_rate_mortgage` | 223 | `2008-03 ~ 2026-09` | `6.7` | `4.88` (`2026-09`) | `2026-10` (`1`건) |
| `household_loan_bank` | 223 | `2008-03 ~ 2026-09` | `367714.4` | `1030984.2` (`2026-09`) | `2026-10` (`1`건) |
| `household_loan_all` | 223 | `2008-03 ~ 2026-09` | `480414.6` | `1358536.3` (`2026-09`) | `2026-10` (`1`건) |

- 7개 시리즈 모두 `2008-03` 부터 시작하며, 중간 결측 월은 없다.
- GitHub Actions 실행 시간 (사용량 추적, 사용자 보고): `30초 (0.5분)`

## 사용자가 결정할 것
- 없음 (`03-2` 진행 시 `docs/tasks/03_transmission.md` 절차에 따라 코드 작성 전 3~5줄 제안 예정)

## 문제 / 이상한 점
- `2026-10` 행은 `base_rate`(`3.0`)만 존재하고, 나머지 6개 시리즈(`loan_rate_*`, `household_loan_*`)는 아직 미발표 시점이라 `NaN` 이다(기존 `01-3` 수집 때와 동일한 시차). `2008-03 ~ 2026-09` 구간에는 결측 월이 없다.
