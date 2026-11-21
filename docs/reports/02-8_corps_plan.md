# 02-8 · 3·4단계 `corps` (DART 고유번호 매핑·업종 필터·특수 종목 집계) 구현 계획 제안
- 날짜: 2026-11-21
- 담당: Gemini
- 커밋: (기준 커밋 569e8dc 위에서 작성)

## 한 일
- `git pull` 로 최신 `claude/gifted-turing-2ir62z` 브랜치를 받고 `docs/tasks/02_collect_dart_spec.md` 의 3·4단계(`corps`) 명세와 API 운영 규칙을 확인했다.
- `data/processed/kospi_members.csv` 와 `data/processed/kind_delisted_grouped.csv` 에서 3·4단계 대상 규모(S2 고유 종목 **1,074개**: 끝자리 `0` **938개**, 끝자리 `!= 0` **136개**, KIND 폐지 포함 **91개**) 및 `stock_code` 오름차순 앞 10개 구성을 확인했다.
- 코드 작성 전에 5줄 구현 계획, 함수 구성, OpenDART API 처리 설명, 설계 선택지 3가지를 정리해 사용자 확인을 기다린다(새 패키지 추가 없음).

## 실행 명령
```bash
git pull && git log -n 3 --oneline && python -c "
import pandas as pd
m = pd.read_csv('data/processed/kospi_members.csv', dtype={'stock_code': str, 'ref_date': str, 'name': str})
k = pd.read_csv('data/processed/kind_delisted_grouped.csv', dtype={'stock_code': str})
uniq = m.sort_values('year').drop_duplicates('stock_code', keep='last')
print('S2 고유 종목 수:', len(uniq))
print('  끝자리 0:', int(uniq['stock_code'].str.endswith('0').sum()))
print('  끝자리 != 0 (우선주 등):', int((~uniq['stock_code'].str.endswith('0')).sum()))
s2_delisted = set(uniq['stock_code']) & set(k['stock_code'])
print('S2 고유 종목 중 KIND 폐지 포함 종목 수:', len(s2_delisted))
"
python -c "
import pandas as pd
m = pd.read_csv('data/processed/kospi_members.csv', dtype={'stock_code': str, 'ref_date': str, 'name': str})
k = pd.read_csv('data/processed/kind_delisted_grouped.csv', dtype={'stock_code': str})
k_map = k.set_index('stock_code')[['delist_date', 'reason_group']].to_dict('index')
uniq = m.sort_values('year').drop_duplicates('stock_code', keep='last').sort_values('stock_code')
uniq_0 = uniq[uniq['stock_code'].str.endswith('0')].head(10)
for _, r in uniq_0.iterrows():
    info = k_map.get(r['stock_code'])
    print(r['stock_code'], r['name'], 'DELISTED:' + str(info) if info else 'ACTIVE')
"
```

## 출력
```text
From https://github.com/Miibaru/Rate-Ripple
   599aedb..569e8dc  claude/gifted-turing-2ir62z -> origin/claude/gifted-turing-2ir62z
Updating 599aedb..569e8dc
Fast-forward
 docs/DEVLOG.md | 20 ++++++++++++++++++++
 1 file changed, 20 insertions(+)
569e8dc 02-6·02-7 crosscheck 결정과 결과 기록
599aedb 02-7 2단계 crosscheck 구현, KIND 대조 결과 CSV 및 보고서 추가
ac175cf 02-6 KIND 파일 형식 확인 및 2단계 crosscheck 구현·분류 규칙 제안 보고서 추가
S2 고유 종목 수: 1074
  끝자리 0: 938
  끝자리 != 0 (우선주 등): 136
S2 고유 종목 중 KIND 폐지 포함 종목 수: 91
000020 동화약품 ACTIVE
000030 우리은행 DELISTED:{'delist_date': '2019-02-13', 'reason_group': '합병·지주전환'}
000040 다이나맥 ACTIVE
000050 경방 ACTIVE
000060 메리츠화재 DELISTED:{'delist_date': '2023-02-21', 'reason_group': '합병·지주전환'}
000070 삼양홀딩스 ACTIVE
000080 하이트진로 ACTIVE
000100 유한양행 ACTIVE
000120 CJ대한통운 ACTIVE
000140 하이트진로홀딩스 ACTIVE
```

## 결과 정리

### 1) 구현 계획 제안 (5줄)
1. **OpenDART 공통 HTTP 도우미 (`dart_request`, `download_corp_code_xml`)**: `DART_API_KEY` 를 환경변수 우선 → `.env` 보조로 읽고, 요청 재시도(최대 3회)·오류 메시지에 `mask_secrets()` + `from None` 을 적용하며, 응답 `status` (`000` 정상 / `013` 데이터 없음 / `020` 한도 초과 시 저장 후 `exit 1`)를 공통 처리합니다(표준 라이브러리 `zipfile`·`xml.etree.ElementTree` 사용, 새 패키지 없음).
2. **3단계 종목코드 매핑 (`parse_corp_code_xml`, `map_stock_codes`)**: `krx_kospi_members`(비어 있으면 `kospi_members.csv` 적재)의 고유 종목 **1,074개**를 `corpCode.xml` 의 `stock_code` 로 매핑하고, 매핑 실패 목록(끝자리 `0` 여부·KIND 폐지 여부 포함)을 `data/processed/dart_review/corp_map_fail.csv` 로 저장·보고합니다(폐지 기업 실패 시 보조 매핑은 결과를 본 뒤 사용자와 결정).
3. **4단계 업종 필터 (`fetch_company_info`, `cmd_corps`)**: 매핑 성공 기업 중 아직 `dart_corp` 에 없는 기업에 대해 예상 호출 수(최대 약 939건, 하루 한도 20,000건 대비 약 4.7%)를 출력한 뒤 `company.json` 을 0.15초 간격으로 호출해 `induty_code` 앞 두 자리 `64`·`65`·`66`(금융 및 보험업)을 제외하고 `dart_corp` 테이블 및 `data/processed/dart_corp.csv` 로 저장합니다.
4. **폐지 기업 업종 확인 및 특수 종목 후보 집계 (`detect_special_stocks`)**: `company.json` 에서 `induty_code` 가 비어 있는 기업(특히 폐지 기업) 개수·목록을 출력하고, 리츠·선박/인프라펀드·스팩·외국기업(DR) 후보를 **임의로 제외하지 않고** `data/processed/dart_review/special_stocks.csv` 로 집계·보고해 제외 여부를 사용자가 결정하도록 합니다.
5. **키 없는 로컬 검증 (`02-9`)**: `py_compile`, `--help`, 키 미설정 시 `DART_API_KEY` 이름만 안내하고 멈추는지 확인, 가짜 ZIP/XML·JSON 을 이용한 매핑·금융업 필터(`64`/`65`/`66`)·`020` 한도 초과 종료·URL 키 마스킹 단위 검증을 마친 뒤 GitHub Actions(`corps --limit 5` 시험 → 전체 `corps`) 실행으로 넘깁니다.

### 2) 함수 구성 (`collect_dart.py` 추가)
- `dart_get(endpoint, api_key, params)` — OpenDART API 호출(재시도 3회, 타임아웃 30초, 예외 시 `mask_secrets` + `from None`), `020` 한도 초과 시 전용 예외(`DartQuotaError`) 발생
- `download_corp_code_xml(api_key)` / `parse_corp_code_xml(zip_bytes)` — `corpCode.xml` ZIP 을 메모리에서 해제해 `stock_code` 가 비어 있지 않은 법인의 `(corp_code, corp_name, stock_code, modify_date)` 파싱
- `map_stock_codes(members_df, corp_map_df, kind_df)` — S2 고유 종목 1,074개 ↔ `corpCode.xml` 대조, 성공 DataFrame 및 실패 목록(`corp_map_fail.csv`) 반환
- `fetch_company_info(corp_code, api_key)` — `company.json` 호출 후 `(status, corp_name, stock_code, corp_cls, induty_code, acc_mt, message)` 반환
- `is_financial_induty(induty_code)` — 앞 두 자리가 `("64", "65", "66")` 이면 `True`
- `detect_special_stocks(corp_df)` — 이름·코드·`corp_cls` 기준 리츠·선박/인프라/맵스·스팩·외국기업(DR, `9xxxxx`) 후보 탐지 → `data/processed/dart_review/special_stocks.csv`
- `save_dart_corp(con, row)` / `export_dart_corp_csv(con)` — 건별 `INSERT OR REPLACE` + `con.commit()`, 전체 `dart_corp` 를 `data/processed/dart_corp.csv` 로 내보내기
- `cmd_corps(limit, db_path)` — 3·4단계 오케스트레이션, 예상 호출 수 안내, 연도별 보통주 매핑/금융 제외 흐름 및 요약 출력

### 3) 새로 쓰는 기법 설명 (OpenDART `corpCode.xml` · `company.json` · 표준산업분류 필터)
OpenDART 의 `corpCode.xml` 엔드포인트는 전체 공시대상 법인의 8자리 고유번호(`corp_code`)와 6자리 종목코드(`stock_code`) 대응표를 ZIP 으로 압축된 XML 파일 한 개로 제공하므로, 파이썬 표준 라이브러리 `zipfile` 과 `xml.etree.ElementTree` 만으로 추가 패키지 없이 메모리에서 바로 읽을 수 있습니다. 각 기업의 업종(`induty_code`, 한국표준산업분류코드)은 `company.json` 을 기업별로 1건씩 조회해 얻으며, 한국표준산업분류 대분류 K(금융 및 보험업)에 해당하는 앞 두 자리 `64`(금융업)·`65`(보험 및 연금업)·`66`(금융 및 보험 관련 서비스업)를 제외해 비금융 상장사 표본을 구성합니다.

## 사용자가 결정할 것
아래 3가지 세부 사항을 확인·선택해 주세요.

1. **`dart_corp` 테이블 저장 범위 (금융업 제외 및 `induty_code` 결측 처리)**
   - **(추천) 선택지 A — 지시서 스키마(6열) 그대로 `dart_corp` 와 `dart_corp.csv` 에는 비금융 기업만 저장하고, 제외된 금융사는 `dart_review/corps_excluded_financial.csv` 로 별도 기록(`induty_code` 결측 기업은 임의로 버리지 않고 `dart_corp` 에 남긴 채 목록을 보고)**
     - 장점: 지시서 02 스키마(`dart_corp` 6열)와 명세("64·65·66이면 제외 → `dart_corp`")에 정확히 일치하며 5단계 `fs` 가 `dart_corp` 를 그대로 사용 가능. 제외된 금융사도 CSV 로 검산 가능.
     - 단점: 전체 `corps` 를 나중에 다시 실행하면 제외됐던 금융사(~50개 내외)만 `company.json` 을 다시 조회함(약 8초 소요).
   - **선택지 B — `dart_corp` 에 금융사까지 모두 저장하고, `dart_corp.csv` 내보내기 및 5단계 `fs` 조회 시마다 `64·65·66` 제외 조건 적용**
     - 장점: 재실행 시 금융사 재조회 0건.
     - 단점: DB 테이블 내용이 지시서 문구와 달라지고 후속 단계마다 필터 조건을 중복 관리해야 함.

2. **`--limit N` 지정 시 적용 범위**
   - **(추천) 선택지 A — `corpCode.xml` 전체 매핑(1회 호출)과 `corp_map_fail.csv` 생성은 항상 1,074개 전체로 수행하고, `--limit N` 은 `company.json` 호출 대상(`stock_code` 오름차순 미조회 기업)에만 적용**
     - 장점: `corps --limit 5` 시험 실행(총 6회 호출, 약 2초)만으로 1,074개 전체(특히 폐지 기업 91개)의 `corpCode.xml` 매핑 성공·실패 여부를 바로 확인할 수 있고, `stock_code` 앞 5개(`000020 동화약품`, `000030 우리은행`(폐지·은행), `000040 다이나맥`, `000050 경방`, `000060 메리츠화재`(폐지·보험))에 활성 비금융과 폐지 금융이 모두 포함돼 3·4단계 핵심 동작을 한 번에 검증 가능.
     - 단점: `--limit 5` 직후 `dart_corp.csv` 는 시험 5개 중 비금융 기업만 담긴 중간 상태가 됨(이어서 전체 `corps` 실행으로 전체 반영).
   - **선택지 B — `--limit N` 을 `corpCode.xml` 매핑 이전(S2 앞 N개 종목)부터 제한**
     - 장점: 시험 실행 범위가 N개로 완전히 국한됨.
     - 단점: 전체 폐지 기업 91개의 매핑 실패 여부를 전체 실행 전까지 확인할 수 없음.

3. **`corpCode.xml` 에서 같은 `stock_code` 에 `corp_code` 가 2개 이상 매핑될 때 처리**
   - **(추천) 선택지 A — `modify_date` 가 가장 최신인 `corp_code` 를 선택하고, 중복 종목코드와 후보 목록을 경고로 출력**
     - 장점: 합병·코드 승계 등으로 구 법인이 남아 있더라도 최신 법인을 일관되게 선택하며, 중복 사례를 출력으로 즉시 확인 가능.
     - 단점: 구 법인의 과거 재무제표가 필요한 특이 사례가 있다면 경고를 보고 수동 검토 필요.
   - **선택지 B — 중복 발견 시 즉시 오류로 중단**
     - 장점: 1:1 매핑이 아닌 경우를 강제로 멈춰 확인.
     - 단점: 단 1건의 중복으로도 전체 수집이 중단됨.

## 문제 / 이상한 점
- 없음 (새 패키지 추가 불필요; 전체 `corps` 실행 예상 호출 수는 최대 약 939건으로 DART 일일 한도 20,000건의 5% 미만이며 0.15초 간격 기준 약 2~3분 소요 예상).
