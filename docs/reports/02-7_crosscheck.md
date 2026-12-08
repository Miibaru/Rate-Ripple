# 02-7 · 2단계 `crosscheck` 구현 및 S2 ↔ KIND 상장폐지 대조 결과
- 날짜: 2026-11-21
- 담당: Gemini
- 커밋: (기준 커밋 ac175cf 위에서 작성)

## 한 일
- 사용자 확정(`02-6`: 선택지 모두 A + 폐지 사유 12종 → 3분류 규칙 확정)에 따라 `lxml==6.1.3` 을 설치해 `requirements.txt` 에 고정 추가했다.
- `collect_dart.py` 에 2단계 `crosscheck` 함수군(`DELIST_REASON_MAP`, `classify_delist_reason`, `read_kind_delisted`, `save_kind_delisted`, `export_kind_delisted_csvs`, `load_kospi_members_for_crosscheck`, `find_s2_exits`, `crosscheck_delisted`, `cmd_crosscheck`)을 구현했다.
- API 키가 불필요한 `python collect_dart.py crosscheck` 를 실행해 `data/processed/kind_delisted_grouped.csv`, `data/processed/dart_review/delist_reason_rules.csv`, `data/processed/dart_review/crosscheck_mismatch.csv` 를 생성하고 대조 정합성을 검증했다(`data/data.db` 는 `.gitignore` 제외 확인).

## 실행 명령
### 1) `lxml` 설치 및 `requirements.txt` · 문법 · `crosscheck` 실행
```bash
pip install --user --break-system-packages --upgrade lxml && python -c "import lxml, pandas as pd; print('lxml:', lxml.__version__, lxml.__file__, 'pandas:', pd.__version__)"
pip install --user --break-system-packages -r requirements.txt > /dev/null && python -m py_compile collect_dart.py && python collect_dart.py crosscheck
```

### 2) 생성 CSV · DB 테이블 · `.gitignore` 확인 및 일치 91건 연도 정합성 검증
```bash
python -c "
import sqlite3, pandas as pd

for p in [
    'data/processed/kind_delisted_grouped.csv',
    'data/processed/dart_review/delist_reason_rules.csv',
    'data/processed/dart_review/crosscheck_mismatch.csv',
]:
    df = pd.read_csv(p, dtype={'stock_code': str})
    print(f'=== {p}: shape={df.shape}, cols={list(df.columns)} ===')
    if 'stock_code' in df.columns:
        print('  stock_code lengths:', df['stock_code'].str.len().value_counts().to_dict())

mis = pd.read_csv('data/processed/dart_review/crosscheck_mismatch.csv', dtype={'stock_code': str})
print('\n=== crosscheck_mismatch.csv breakdown ===')
print(mis.groupby(['side', 'ends_with_0', 'in_s2_any_year']).size())
print('\n--- only_s2 sample (first 5) ---')
print(mis[mis['side']=='only_s2'][['stock_code', 'name', 's2_last_year', 's2_exit_year']].head(5).to_string(index=False))
print('\n--- only_kind sample (first 5) ---')
print(mis[mis['side']=='only_kind'][['stock_code', 'name', 'kind_delist_date', 'kind_reason_group', 'in_s2_any_year']].head(5).to_string(index=False))

with sqlite3.connect('data/data.db') as con:
    for tbl in ('krx_kospi_members', 'kind_delisted'):
        cnt = con.execute(f'SELECT COUNT(*) FROM {tbl}').fetchone()[0]
        print(f'DB {tbl}: {cnt} rows')
" && git check-ignore -v data/data.db

python -c "
import pandas as pd
import collect_dart as cd
members = pd.read_csv('data/processed/kospi_members.csv', dtype={'stock_code': str, 'ref_date': str, 'name': str})
kind = pd.read_csv('data/processed/kind_delisted_grouped.csv', dtype={'stock_code': str})
exits = cd.find_s2_exits(members)
m = exits.merge(kind, on='stock_code', how='inner')
m['kind_year'] = m['delist_date'].str[:4].astype(int)
diff_yr = m[m['exit_year'] != m['kind_year']]
print('matched rows:', len(m), 'exit_year == kind_delist_year:', int((m['exit_year'] == m['kind_year']).sum()), 'year_diff_count:', len(diff_yr))
print('\n=== 일치 91건의 폐지 사유 분류별 집계 (2016~2025 실제 표본 이탈 기준) ===')
print(m['reason_group'].value_counts().to_dict())
"

env -u KRX_ID -u KRX_PW -u DART_API_KEY python collect_dart.py members --years 2015 ; echo "exit_code=$?"
```

## 출력
### 1) `lxml` 설치 및 `crosscheck` 실행 출력
```text
lxml: 6.1.3 /home/antigravity/.local/lib/python3.11/site-packages/lxml/__init__.py pandas: 2.3.3
참고: DB 의 krx_kospi_members 가 비어 있어 /home/antigravity/Miibaru/Rate-Ripple/data/processed/kospi_members.csv (10162행)을 적재했습니다.
KIND 상장폐지 목록: 113건 (2015-01-07 ~ 2025-12-15)

=== 폐지 사유 분류별 집계 ===
  부실: 29건
  합병·지주전환: 55건
  자진·기타: 29건

=== 폐지 사유 문자열별 분류 규칙 (delist_reason_rules.csv) ===
                                                          reason reason_group  count
                                                       감사의견 의견거절           부실      8
                                                 감사의견 의견거절 2년 계속           부실      6
기업의 계속성, 경영의 투명성 및 기타 공익과 투자자 보호 등을 종합적으로 고려하여 상장폐지 기준에 해당한다고 결정           부실      5
                                                          자본전액잠식           부실      5
                                                        감사의견 부적정           부실      3
                                                    매출액 미달 2년 계속           부실      1
                                                         시가총액 미달           부실      1
                                                        해산 사유 발생      합병·지주전환     30
                                           지주회사(최대주주등)의 완전자회사화 등      합병·지주전환     25
                                                     신청에 의한 상장폐지        자진·기타     21
                                                         존속기간 만료        자진·기타      7
                                            SPAC 상장예비심사청구서 미제출 등        자진·기타      1

=== S2 연도별 이탈 종목 수 (t년 말 존재 → t+1년 말 부재) ===
 last_year  exit_year  total  ends_with_0  other
      2015       2016     10            9      1
      2016       2017     32           26      6
      2017       2018      8            5      3
      2018       2019      6            4      2
      2019       2020     15           13      2
      2020       2021      3            3      0
      2021       2022     10            7      3
      2022       2023     11            6      5
      2023       2024      8            7      1
      2024       2025     13           11      2

=== S2 이탈 ↔ KIND 폐지 대조 요약 ===
  S2 이탈 합계: 116개 (끝자리 0: 91개, 비보통주 등 기타: 25개)
  KIND 폐지 합계: 113개
  양쪽 일치: 91개
  S2 에만 있음 (only_s2): 25개 (끝자리 0: 0개, 기타: 25개)
  KIND 에만 있음 (only_kind): 22개 (2015년 폐지: 22개, 2016~2025년 폐지: 0개)

=== 불일치 목록: only_s2 (끝자리 0 종목) ===
  (없음)

=== 불일치 목록: only_kind (2016~2025년 폐지) ===
  (없음)

저장 완료: /home/antigravity/Miibaru/Rate-Ripple/data/data.db, /home/antigravity/Miibaru/Rate-Ripple/data/processed/kind_delisted_grouped.csv, /home/antigravity/Miibaru/Rate-Ripple/data/processed/dart_review/delist_reason_rules.csv, /home/antigravity/Miibaru/Rate-Ripple/data/processed/dart_review/crosscheck_mismatch.csv
```

### 2) 생성 CSV · DB · 연도 정합성 · 회귀 검증 출력
```text
=== data/processed/kind_delisted_grouped.csv: shape=(113, 5), cols=['stock_code', 'name', 'delist_date', 'reason', 'reason_group'] ===
  stock_code lengths: {6: 113}
=== data/processed/dart_review/delist_reason_rules.csv: shape=(12, 3), cols=['reason', 'reason_group', 'count'] ===
=== data/processed/dart_review/crosscheck_mismatch.csv: shape=(47, 10), cols=['side', 'stock_code', 'name', 'ends_with_0', 's2_last_year', 's2_exit_year', 'kind_delist_date', 'kind_reason', 'kind_reason_group', 'in_s2_any_year'] ===
  stock_code lengths: {6: 47}

=== crosscheck_mismatch.csv breakdown ===
side       ends_with_0  in_s2_any_year
only_kind  True         False             22
only_s2    False        True              25
dtype: int64

--- only_s2 sample (first 5) ---
stock_code     name  s2_last_year  s2_exit_year
    000075   삼양홀딩스우        2024.0        2025.0
    000327 노루홀딩스2우B        2016.0        2017.0
    000547  흥국화재2우B        2022.0        2023.0
    000885      한화우        2024.0        2025.0
    000995  DB하이텍1우        2022.0        2023.0

--- only_kind sample (first 5) ---
stock_code  name kind_delist_date kind_reason_group  in_s2_any_year
    000360  삼환기업       2015-04-15                부실           False
    000420 로케트전기       2015-02-24                부실           False
    000800  경남기업       2015-04-15                부실           False
    000830  삼성물산       2015-09-15           합병·지주전환           False
    003600    SK       2015-08-17           합병·지주전환           False
DB krx_kospi_members: 10162 rows
DB kind_delisted: 113 rows
.gitignore:4:data/*	data/data.db
matched rows: 91 exit_year == kind_delist_year: 91 year_diff_count: 0

=== 일치 91건의 폐지 사유 분류별 집계 (2016~2025 실제 표본 이탈 기준) ===
{'합병·지주전환': 48, '자진·기타': 22, '부실': 21}
필요한 인증키가 없습니다: KRX_ID, KRX_PW. 환경변수(GitHub Actions Secrets) 또는 .env 파일에 설정해 주세요.
exit_code=1
```

## 결과 정리
- **KIND 상장폐지 분류 (113건, `2015-01-07 ~ 2025-12-15`)**: `부실` **29건**, `합병·지주전환` **55건**, `자진·기타` **29건** (미분류 0건, 전 행 종목코드 6자리 유지).
- **S2 이탈 ↔ KIND 대조 정합성 (원인 불명 불일치 0건)**:
  - S2 연도별 이탈(2015→2016 ~ 2024→2025): 총 **116개** (`끝자리 0` 보통주 **91개**, 우선주 등 기타 **25개**).
  - **양쪽 일치**: **91개** — 91건 **전원** S2 이탈연도(`exit_year`)와 KIND 폐지연도(`delist_date[:4]`)가 일치(`year_diff_count: 0`). 이 91건의 분류는 `합병·지주전환` 48건, `자진·기타` 22건, `부실` 21건.
  - **`only_s2` 25건**: 전부 우선주 등 비보통주(`ends_with_0=False`, `삼양홀딩스우`, `노루홀딩스2우B` 등). 보통주 누락 **0건**.
  - **`only_kind` 22건**: 전부 2015년 중(`2015-12-30` 기준일 이전) 폐지된 종목(`in_s2_any_year=False`). 2016~2025년 KIND 폐지 종목 중 S2 이탈에서 빠진 건 **0건**.
- **커밋된 출력 파일**:
  - `data/processed/kind_delisted_grouped.csv` (113행 × 5열)
  - `data/processed/dart_review/delist_reason_rules.csv` (12행 × 3열)
  - `data/processed/dart_review/crosscheck_mismatch.csv` (47행 × 10열)
- **참고(Actions DB 동기화)**: 이번 결과 CSV 는 이미 커밋되었으며, GitHub Actions `dart-db` artifact 안에도 `kind_delisted` 테이블을 함께 넣어 두려면 원하실 때 Actions → `DART 수집` → `crosscheck` 를 1회 실행하시면 됩니다(필수는 아님).

## 사용자가 결정할 것
- 2단계(`crosscheck`) 대조에서 원인 불명 불일치가 0건으로 완전히 검증되었습니다. 다음 단계인 **3·4단계 `corps` (OpenDART `corpCode.xml` 종목코드 매핑 + `company.json` 금융업 64·65·66 제외 + 특수 종목 집계)** 계획 제안(`02-8`)으로 진행할지 확인해 주세요.

## 문제 / 이상한 점
- 없음 (`data/data.db` 는 `.gitignore` 로 제외 확인, 1단계 `members` 키 누락 가드 회귀 없음 확인).
