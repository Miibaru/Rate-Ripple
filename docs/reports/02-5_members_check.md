# 02-5 · 1단계(`members`) Actions 수집 결과 동작 확인
- 날짜: 2026-11-21
- 담당: Gemini
- 커밋: (기준 커밋 9e9cdef 위에서 작성)

## 한 일
- `git pull` 로 GitHub Actions(`DART 수집`, `members`)가 커밋한 `data/processed/kospi_members.csv` 와 `data/processed/dart_review/last_members.txt` 를 내려받았다(시험 실행 `eee118e` 이후 전체 연도 `2015-2025` 실행 `9e9cdef` 까지 완료된 상태).
- `last_members.txt` 의 로그인·마스킹·수집 요약 출력과 `kospi_members.csv` 의 행 수·결측·중복·종목코드 형식·연도별 기준일·연도별 이탈 종목 수·특수 종목 후보를 코드로 검증했다.
- 코드 변경 없이 1단계 동작 확인 결과를 보고한다(다음 단계인 2단계 `crosscheck` 는 사용자 확인 후 진행).

## 실행 명령
### 1) 최신화 및 생성 파일 확인
```bash
git pull && git log -n 5 --oneline && ls -la data/processed/ data/processed/dart_review/ 2>&1 || true
```

### 2) `kospi_members.csv` 정합성·연도별 분포·이탈·특수 종목 개략 점검
```bash
python -c "
import pandas as pd
df = pd.read_csv('data/processed/kospi_members.csv', dtype={'stock_code': str, 'ref_date': str, 'name': str})
print('=== 기본 요약 ===')
print('shape:', df.shape)
print('columns:', list(df.columns))
print('null counts:', df.isna().sum().to_dict())
print('empty name count:', int((df['name'].fillna('').str.strip() == '').sum()))
print('unique stock_code:', df['stock_code'].nunique())
print('stock_code lengths:', df['stock_code'].str.len().value_counts().to_dict())
print('duplicate (year, stock_code):', int(df.duplicated(['year', 'stock_code']).sum()))

print('\n=== 연도별 기준일 및 종목 수 ===')
by_year = df.groupby(['year', 'ref_date']).agg(
    n_stocks=('stock_code', 'count'),
    n_empty_name=('name', lambda s: int((s.fillna('').str.strip() == '').sum())),
).reset_index()
print(by_year.to_string(index=False))

print('\n=== 보통주 vs 비보통주(우선주 등 끝자리 != 0) 개략 분포 ===')
df['last_char'] = df['stock_code'].str[-1]
print('끝자리 분포 (전체 행):', df['last_char'].value_counts().to_dict())
df['is_common_digit'] = df['last_char'] == '0'
by_common = df.groupby('year').agg(
    total=('stock_code', 'count'),
    ends_with_0=('is_common_digit', 'sum'),
    other=('is_common_digit', lambda s: int((~s).sum())),
).reset_index()
print(by_common.to_string(index=False))

print('\n=== 특수 종목 후보 개략 탐색 (고유 종목코드 기준, 이름 패턴) ===')
uniq = df.sort_values('year').drop_duplicates('stock_code', keep='last').copy()
patterns = {
    '리츠(REIT)': r'리츠|REIT',
    '선박투자/인프라/펀드/맵스': r'선박|인프라|맥쿼리|맵스|펀드|하이골드|바다로|코람코',
    '스팩(SPAC)': r'스팩|SPAC',
    '외국기업/DR(9xxxxx)': None,
}
for label, pat in patterns.items():
    if pat is None:
        sub = uniq[uniq['stock_code'].str.startswith('9')]
    else:
        sub = uniq[uniq['name'].str.contains(pat, case=False, na=False, regex=True)]
    print(f'- {label}: {len(sub)}개', list(zip(sub['stock_code'].head(10), sub['name'].head(10))))

print('\n=== 연도별 이탈 종목 수 (t년 말 존재 → t+1년 말 부재) ===')
years = sorted(df['year'].unique())
for y1, y2 in zip(years, years[1:]):
    s1 = set(df.loc[df['year'] == y1, 'stock_code'])
    s2 = set(df.loc[df['year'] == y2, 'stock_code'])
    left = s1 - s2
    entered = s2 - s1
    print(f'  {y1} -> {y2}: 이탈 {len(left)}개, 신규 {len(entered)}개')

print('\n=== 앞 5행 / 뒤 5행 ===')
print(df[['year', 'ref_date', 'stock_code', 'name']].head(5).to_string(index=False))
print('---')
print(df[['year', 'ref_date', 'stock_code', 'name']].tail(5).to_string(index=False))
"
```

### 3) 영문자 포함 종목코드·이탈 고유 종목·재등장 여부 확인
```bash
python -c "
import pandas as pd
df = pd.read_csv('data/processed/kospi_members.csv', dtype={'stock_code': str, 'ref_date': str, 'name': str})

alpha_codes = df[~df['stock_code'].str.isdigit()].drop_duplicates('stock_code')[['stock_code', 'name']]
print('영문자 포함 고유 종목코드 수:', len(alpha_codes))
print('  끝자리 분포:', alpha_codes['stock_code'].str[-1].value_counts().to_dict())
non_pref_alpha = alpha_codes[~alpha_codes['stock_code'].str[-1].isin(['K', 'L'])]
print('  끝자리가 K/L 이 아닌 영문자 포함 코드:', list(zip(non_pref_alpha['stock_code'], non_pref_alpha['name'])))

years = sorted(df['year'].unique())
total_left = 0
all_left_pairs = []
for y1, y2 in zip(years, years[1:]):
    s1 = set(df.loc[df['year'] == y1, 'stock_code'])
    s2 = set(df.loc[df['year'] == y2, 'stock_code'])
    left = sorted(s1 - s2)
    total_left += len(left)
    all_left_pairs.extend((y1, c) for c in left)
print('연도 간 이탈 총 건수 (2015->2016 ~ 2024->2025):', total_left)
print('이탈 고유 종목 수:', len({c for _, c in all_left_pairs}))

reappeared = []
for y1, c in all_left_pairs:
    later_years = sorted(df.loc[(df['stock_code'] == c) & (df['year'] > y1), 'year'].tolist())
    if later_years:
        nm = df.loc[df['stock_code'] == c, 'name'].iloc[-1]
        reappeared.append((c, nm, y1, later_years))
print('이탈 후 재등장 종목:', reappeared)

yr_cnt = df.groupby('stock_code')['year'].nunique()
print('11년 전체 상장 유지 종목 수:', int((yr_cnt == 11).sum()), '/ 전체 고유 종목:', len(yr_cnt))
"
```

## 출력
### 1) 최신화 및 `last_members.txt` 원문
```text
From https://github.com/Miibaru/Rate-Ripple
   def8db6..9e9cdef  claude/gifted-turing-2ir62z -> origin/claude/gifted-turing-2ir62z
   307dcff..050e735  main       -> origin/main
Updating def8db6..9e9cdef
Fast-forward
 AGENTS.md                                   |     2 +-
 data/processed/dart_review/last_members.txt |    31 +
 data/processed/kospi_members.csv            | 10163 ++++++++++++++++++++++++++
 docs/DEVLOG.md                              |    26 +
 4 files changed, 10221 insertions(+), 1 deletion(-)
9e9cdef DART 수집: members (GitHub Actions)
82f1e55 02-4 members 시험 실행 결과 기록
eee118e DART 수집: members (GitHub Actions)
050e735 02-1·02-2 결과와 결정 기록
92e615f 세션 체크리스트의 pandas 확인 버전을 2.3.3 으로 갱신
```

`data/processed/dart_review/last_members.txt`:
```text
KRX 로그인 시도...
  로그인 ID: ***
KRX 로그인 완료.
  로그인 시간: 2026-11-21 02:56:08
  만료 시간: 2026-11-21 03:56:08
KOSPI 구성 종목 수집 시작: 연도 2015~2025 (11개 연도)
- 2015년 (기준일 2015-12-30): 887종목 저장 (종목명 빈 값 0건)
  앞 3종목: 095570 AJ네트웍스, 068400 SK렌터카, 006840 AK홀딩스
- 2016년 (기준일 2016-12-29): 896종목 저장 (종목명 빈 값 0건)
  앞 3종목: 095570 AJ네트웍스, 068400 SK렌터카, 006840 AK홀딩스
- 2017년 (기준일 2017-12-28): 887종목 저장 (종목명 빈 값 0건)
  앞 3종목: 095570 AJ네트웍스, 068400 SK렌터카, 006840 AK홀딩스
- 2018년 (기준일 2018-12-28): 901종목 저장 (종목명 빈 값 0건)
  앞 3종목: 095570 AJ네트웍스, 068400 SK렌터카, 006840 AK홀딩스
- 2019년 (기준일 2019-12-30): 916종목 저장 (종목명 빈 값 0건)
  앞 3종목: 095570 AJ네트웍스, 068400 SK렌터카, 006840 AK홀딩스
- 2020년 (기준일 2020-12-30): 917종목 저장 (종목명 빈 값 0건)
  앞 3종목: 095570 AJ네트웍스, 006840 AK홀딩스, 027410 BGF
- 2021년 (기준일 2021-12-30): 943종목 저장 (종목명 빈 값 0건)
  앞 3종목: 095570 AJ네트웍스, 006840 AK홀딩스, 027410 BGF
- 2022년 (기준일 2022-12-29): 943종목 저장 (종목명 빈 값 0건)
  앞 3종목: 095570 AJ네트웍스, 006840 AK홀딩스, 027410 BGF
- 2023년 (기준일 2023-12-28): 953종목 저장 (종목명 빈 값 0건)
  앞 3종목: 095570 AJ네트웍스, 006840 AK홀딩스, 027410 BGF
- 2024년 (기준일 2024-12-30): 961종목 저장 (종목명 빈 값 0건)
  앞 3종목: 095570 AJ네트웍스, 006840 AK홀딩스, 027410 BGF
- 2025년 (기준일 2025-12-30): 958종목 저장 (종목명 빈 값 0건)
  앞 3종목: 095570 AJ네트웍스, 006840 AK홀딩스, 027410 BGF

저장 완료: /home/runner/work/Rate-Ripple/Rate-Ripple/data/data.db, /home/runner/work/Rate-Ripple/Rate-Ripple/data/processed/kospi_members.csv (누적 10162행)
연도별 누적 종목 수: {2015: 887, 2016: 896, 2017: 887, 2018: 901, 2019: 916, 2020: 917, 2021: 943, 2022: 943, 2023: 953, 2024: 961, 2025: 958}
```

### 2) `kospi_members.csv` 정합성·연도별 분포·이탈·특수 종목 개략 점검
```text
=== 기본 요약 ===
shape: (10162, 4)
columns: ['year', 'ref_date', 'stock_code', 'name']
null counts: {'year': 0, 'ref_date': 0, 'stock_code': 0, 'name': 0}
empty name count: 0
unique stock_code: 1074
stock_code lengths: {6: 10162}
duplicate (year, stock_code): 0

=== 연도별 기준일 및 종목 수 ===
 year   ref_date  n_stocks  n_empty_name
 2015 2015-12-30       887             0
 2016 2016-12-29       896             0
 2017 2017-12-28       887             0
 2018 2018-12-28       901             0
 2019 2019-12-30       916             0
 2020 2020-12-30       917             0
 2021 2021-12-30       943             0
 2022 2022-12-29       943             0
 2023 2023-12-28       953             0
 2024 2024-12-30       961             0
 2025 2025-12-30       958             0

=== 보통주 vs 비보통주(우선주 등 끝자리 != 0) 개략 분포 ===
끝자리 분포 (전체 행): {'0': 8894, '5': 949, 'K': 152, '7': 118, '9': 31, 'L': 18}
 year  total  ends_with_0  other
 2015    887          770    117
 2016    896          779    117
 2017    887          774    113
 2018    901          788    113
 2019    916          799    117
 2020    917          800    117
 2021    943          824    119
 2022    943          826    117
 2023    953          839    114
 2024    961          848    113
 2025    958          847    111

=== 특수 종목 후보 개략 탐색 (고유 종목코드 기준, 이름 패턴) ===
- 리츠(REIT): 28개 [('000060', '메리츠화재'), ('008560', '메리츠증권'), ('0030R0', '대신밸류리츠'), ('088260', '이리츠코크렙'), ('138040', '메리츠금융지주'), ('140910', '에이리츠'), ('145270', '케이탑리츠'), ('204210', 'JK리버스톤리츠'), ('293940', '신한알파리츠'), ('330590', '롯데리츠')]
- 선박투자/인프라/펀드/맵스: 13개 [('092630', '바다로3호'), ('139200', '하이골드2호'), ('159650', '하이골드8호'), ('153360', '하이골드3호'), ('172580', '하이골드12호'), ('155900', '바다로19호'), ('042670', 'HD현대인프라코어'), ('088980', '맥쿼리인프라'), ('094800', '맵스리얼티'), ('357120', '코람코라이프인프라리츠')]
- 스팩(SPAC): 1개 [('380440', '엔에이치스팩19호')]
- 외국기업/DR(9xxxxx): 3개 [('900050', '중국원양자원'), ('900140', '엘브이엠씨홀딩스'), ('950210', '프레스티지바이오파마')]

=== 연도별 이탈 종목 수 (t년 말 존재 → t+1년 말 부재) ===
  2015 -> 2016: 이탈 10개, 신규 19개
  2016 -> 2017: 이탈 32개, 신규 23개
  2017 -> 2018: 이탈 8개, 신규 22개
  2018 -> 2019: 이탈 6개, 신규 21개
  2019 -> 2020: 이탈 15개, 신규 16개
  2020 -> 2021: 이탈 3개, 신규 29개
  2021 -> 2022: 이탈 10개, 신규 10개
  2022 -> 2023: 이탈 11개, 신규 21개
  2023 -> 2024: 이탈 8개, 신규 16개
  2024 -> 2025: 이탈 13개, 신규 10개

=== 앞 5행 / 뒤 5행 ===
 year   ref_date stock_code  name
 2015 2015-12-30     000020  동화약품
 2015 2015-12-30     000030  우리은행
 2015 2015-12-30     000040  다이나맥
 2015 2015-12-30     000050    경방
 2015 2015-12-30     000060 메리츠화재
---
 year   ref_date stock_code       name
 2025 2025-12-30     487570       HS효성
 2025 2025-12-30     489790       한화비전
 2025 2025-12-30     499790      GS피앤엘
 2025 2025-12-30     900140   엘브이엠씨홀딩스
 2025 2025-12-30     950210 프레스티지바이오파마
```

### 3) 영문자 포함 종목코드·이탈 고유 종목·재등장 여부
```text
영문자 포함 고유 종목코드 수: 26
  끝자리 분포: {'K': 20, 'L': 3, '0': 3}
  끝자리가 K/L 이 아닌 영문자 포함 코드: [('0030R0', '대신밸류리츠'), ('0120G0', '삼양바이오팜'), ('0126Z0', '삼성에피스홀딩스')]
연도 간 이탈 총 건수 (2015->2016 ~ 2024->2025): 116
이탈 고유 종목 수: 116
이탈 후 재등장 종목: []
11년 전체 상장 유지 종목 수: 774 / 전체 고유 종목: 1074
```

## 결과 정리
- **1단계 (`members`, 2015–2025 전체) 정상 완료**:
  - GitHub Actions 해외 러너에서 KRX 로그인 성공, `last_members.txt` 의 `로그인 ID: ***` 마스킹 및 `비밀값 노출 검사` 통과.
  - 총 **10,162행** (`2015` 887종목 ~ `2025` 958종목, 11개 연도 전부 수집), 고유 종목코드 **1,074개** (11년 연속 유지 774개).
  - 결측 0건, 종목명 빈 값 0건, `(year, stock_code)` 중복 0건, 모든 종목코드 6자리 유지.
  - 연도별 기준일은 모두 해당 연도 12월 마지막 거래일(`12-28`, `12-29`, `12-30`).
- **후속 단계(2~4단계) 참고 관찰**:
  - **비보통주(우선주 등)**: 끝자리가 `'0'` 이 아닌 행이 연도별 111~119개(전체 1,268행, 끝자리 `5`/`7`/`9`/`K`/`L`) → 3단계 DART `corpCode.xml` 매핑에서 자연 필터링 및 개수 보고 대상.
  - **영문자 포함 보통주 코드 3건**: `0030R0`(대신밸류리츠), `0120G0`(삼양바이오팜), `0126Z0`(삼성에피스홀딩스) — 최근 KRX 영문 혼합 코드 체계 종목이므로 후속 단계에서 `stock_code` 를 숫자가 아닌 **6자리 문자열**로 유지해야 함(`02-2` 구현에서도 문자열 처리 완료).
  - **연도 간 이탈 종목**: 2015→2016 ~ 2024→2025 누적 **116개**(모두 고유 종목, 재등장 0건) → 2단계(`crosscheck`)에서 `inputs/kind_delisted.xls`(113행)와 대조 예정.
  - **특수 종목 후보**: 리츠(메리츠 3개 금융사 제외 시 약 25개), 선박투자/인프라/맵스(HD현대인프라코어 제외 시 약 12개), 스팩 1개(`380440`), 외국기업/DR 3개(`900050`, `900140`, `950210`)가 확인됨 → 3·4단계에서 `special_stocks.csv` 로 정확히 집계해 제외 여부를 사용자에게 확인받을 예정.

## 사용자가 결정할 것
- 1단계(`members`, 2015–2025 전체) 동작 확인이 끝났습니다. 다음 단계인 **2단계 `crosscheck` (KIND 상장폐지 파일 형식 확인 + S2 이탈 종목 대조 + 폐지 사유 분류 초안)** 계획 제안 및 구현으로 진행할지 확인해 주세요.

## 문제 / 이상한 점
- 없음 (단, `pykrx` 의 `get_market_ticker_name` 특성상 종목명은 현재 기준 이름이 저장되므로 `068400 SK렌터카` 처럼 당시 사명과 다를 수 있으며, 모든 매칭·대조는 종목코드 6자리 문자열 기준으로 처리함. 또한 최근 상장 종목 3건 `0030R0`, `0120G0`, `0126Z0` 은 영문자를 포함한 6자리 코드이므로 이후 단계에서도 숫자 변환을 금지하고 문자열로 다뤄야 함).
