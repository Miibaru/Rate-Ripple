# 02-9 · 3·4단계 `corps` 구현 및 키 없는 로컬 검증
- 날짜: 2026-11-21
- 담당: Gemini
- 커밋: (기준 커밋 e2bdb6b 위에서 작성)

## 한 일
- 사용자 승인(`02-8`, 선택지 1~3 모두 A)에 따라 `collect_dart.py` 에 OpenDART 공통 HTTP 도우미(`DartQuotaError`, `dart_request_bytes`, `dart_request_json`)와 3·4단계 `corps` 함수군(`download_corp_code_xml`, `parse_corp_code_xml`, `load_kind_delisted_optional`, `map_stock_codes`, `is_financial_induty`, `fetch_company_info`, `save_dart_corp_row`, `export_dart_corp_csv`, `detect_special_stocks`, `cmd_corps`)을 구현했다.
- 선택지 A 반영 세부:
  1. `dart_corp` 및 `data/processed/dart_corp.csv` 에는 비금융 기업만 저장하고, 금융·보험업(`64`·`65`·`66`) 제외 목록은 `data/processed/dart_review/corps_excluded_financial.csv` 로 별도 출력(`induty_code` 결측 기업은 임의로 버리지 않고 `dart_corp` 에 유지하며 목록을 보고).
  2. `corpCode.xml` 전체 매핑 및 `corp_map_fail.csv` 생성은 항상 S2 고유 종목 전체(1,074개)로 수행하고, `--limit N` 은 `company.json` 조회 대상(`stock_code` 오름차순 미조회 기업)에만 적용.
  3. 같은 `stock_code` 에 `corp_code` 가 2개 이상 매핑되면 `modify_date` 최신을 선택하고 중복 후보를 경고로 출력.
- 키 없이 수행 가능한 모든 로컬 검증(문법 검사, `--help`, 키 누락 시 `DART_API_KEY` 이름만 안내 후 종료, 모의 ZIP/XML·JSON 단위 검증, URL/예외 키 마스킹, `status=020` 한도 초과 부분 저장·비정상 종료)을 완료했다.

## 실행 명령
### 1) 문법 검사, `--help`, 키 누락 안전 종료 확인
```bash
python -m py_compile collect_dart.py && echo "py_compile: OK"
python collect_dart.py corps --help
env -u DART_API_KEY python collect_dart.py corps --limit 5 ; echo "exit_code=$?"
```

### 2) 모의 ZIP/XML·JSON 단위 검증 (임시 디렉터리 격리, 실제 키·네트워크 미사용)
```bash
python -m py_compile collect_dart.py && python -c "
import io, os, secrets, sqlite3, tempfile, traceback, zipfile
from pathlib import Path
from unittest import mock
import pandas as pd
import requests
import collect_dart as cd

xml_text = '''<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<result>
  <list><corp_code>00100001</corp_code><corp_name>동화약품</corp_name><stock_code>000020</stock_code><modify_date>20250101</modify_date></list>
  <list><corp_code>00100002</corp_code><corp_name>구우리은행</corp_name><stock_code>000030</stock_code><modify_date>20180101</modify_date></list>
  <list><corp_code>00100003</corp_code><corp_name>우리은행</corp_name><stock_code>000030</stock_code><modify_date>20240101</modify_date></list>
  <list><corp_code>00100004</corp_code><corp_name>신한알파리츠</corp_name><stock_code>293940</stock_code><modify_date>20250101</modify_date></list>
  <list><corp_code>00100005</corp_code><corp_name>엘브이엠씨홀딩스</corp_name><stock_code>900140</stock_code><modify_date>20250101</modify_date></list>
  <list><corp_code>00100006</corp_code><corp_name>비상장법인</corp_name><stock_code> </stock_code><modify_date>20250101</modify_date></list>
</result>'''
zbuf = io.BytesIO()
with zipfile.ZipFile(zbuf, 'w') as zf:
    zf.writestr('CORPCODE.xml', xml_text.encode('utf-8'))
zip_bytes = zbuf.getvalue()

parsed = cd.parse_corp_code_xml(zip_bytes)
assert len(parsed) == 5
print('1) parse_corp_code_xml: OK, rows=', len(parsed))

members = pd.DataFrame([
    {'year': 2015, 'ref_date': '2015-12-30', 'stock_code': '000020', 'name': '동화약품'},
    {'year': 2015, 'ref_date': '2015-12-30', 'stock_code': '000030', 'name': '우리은행'},
    {'year': 2015, 'ref_date': '2015-12-30', 'stock_code': '000075', 'name': '삼양홀딩스우'},
    {'year': 2024, 'ref_date': '2024-12-30', 'stock_code': '293940', 'name': '신한알파리츠'},
    {'year': 2024, 'ref_date': '2024-12-30', 'stock_code': '900140', 'name': '엘브이엠씨홀딩스'},
])
kind = pd.DataFrame([
    {'stock_code': '000030', 'name': '우리은행', 'delist_date': '2019-02-13', 'reason': '지주', 'reason_group': '합병·지주전환'},
])
mapped, failed, dup = cd.map_stock_codes(members, parsed, kind)
assert mapped.loc[mapped['stock_code']=='000030', 'corp_code'].iloc[0] == '00100003'
assert len(mapped) == 4 and len(failed) == 1 and len(dup) == 2
print('2) map_stock_codes (dup newest + fail split): OK', {'mapped': len(mapped), 'failed': len(failed), 'dup_rows': len(dup)})

assert cd.is_financial_induty('64121') is True
assert cd.is_financial_induty('65110') is True
assert cd.is_financial_induty('66110') is True
assert cd.is_financial_induty('21210') is False
assert cd.is_financial_induty('') is False
print('3) is_financial_induty (64/65/66): OK')

dummy_key = secrets.token_hex(12)
with mock.patch('requests.get', side_effect=requests.HTTPError(f'404 for https://opendart.fss.or.kr/api/company.json?crtfc_key={dummy_key}')), mock.patch('time.sleep'):
    try:
        cd.dart_request_json('company.json', dummy_key, {'corp_code': '00100001'})
        assert False
    except cd.DartCollectError:
        tb = traceback.format_exc()
print('4) URL/traceback masking: key_in_traceback=', dummy_key in tb, 'masked_in_traceback=', '***' in tb)
assert (dummy_key not in tb) and ('***' in tb)

company_payloads = {
    '00100001': {'status': '000', 'corp_name': '동화약품', 'stock_code': '000020', 'corp_cls': 'Y', 'induty_code': '21210', 'acc_mt': '12'},
    '00100003': {'status': '000', 'corp_name': '우리은행', 'stock_code': '', 'corp_cls': 'E', 'induty_code': '64121', 'acc_mt': '12'},
    '00100004': {'status': '000', 'corp_name': '신한알파리츠', 'stock_code': '293940', 'corp_cls': 'Y', 'induty_code': '68112', 'acc_mt': '03'},
    '00100005': {'status': '000', 'corp_name': '엘브이엠씨홀딩스', 'stock_code': '900140', 'corp_cls': 'Y', 'induty_code': '', 'acc_mt': '12'},
}
def fake_get(url, params=None, timeout=30):
    r = mock.Mock()
    r.raise_for_status.return_value = None
    if url.endswith('corpCode.xml'):
        r.content = zip_bytes
    else:
        r.json.return_value = company_payloads[params['corp_code']]
    return r

with tempfile.TemporaryDirectory() as td:
    td_p = Path(td)
    db_p = td_p / 'test.db'
    with cd.connect_db(db_p) as con:
        cd.save_kospi_members(con, members)
        cd.save_kind_delisted(con, kind)
    with mock.patch.dict(os.environ, {'DART_API_KEY': dummy_key}), \
         mock.patch('requests.get', side_effect=fake_get), \
         mock.patch.object(cd, 'DART_CORP_CSV', td_p / 'dart_corp.csv'), \
         mock.patch.object(cd, 'CORP_MAP_FAIL_CSV', td_p / 'corp_map_fail.csv'), \
         mock.patch.object(cd, 'CORP_EXCLUDED_FIN_CSV', td_p / 'corps_excluded_financial.csv'), \
         mock.patch.object(cd, 'SPECIAL_STOCKS_CSV', td_p / 'special_stocks.csv'):
        cd.cmd_corps(limit=None, db_path=db_p, sleep_sec=0)
        corp_csv = pd.read_csv(td_p / 'dart_corp.csv', dtype=str)
        fin_csv = pd.read_csv(td_p / 'corps_excluded_financial.csv', dtype=str)
        spec_csv = pd.read_csv(td_p / 'special_stocks.csv', dtype=str)
        fail_csv = pd.read_csv(td_p / 'corp_map_fail.csv', dtype=str)
        assert len(corp_csv) == 3 and len(fin_csv) == 1 and len(spec_csv) == 2 and len(fail_csv) == 1
        print('5) cmd_corps e2e mock: OK', {
            'dart_corp': len(corp_csv),
            'excluded_fin': len(fin_csv),
            'special_stocks': list(zip(spec_csv['stock_code'], spec_csv['category'])),
            'map_fail': len(fail_csv),
        })

    db_q = td_p / 'quota.db'
    with cd.connect_db(db_q) as con:
        cd.save_kospi_members(con, members)
        cd.save_kind_delisted(con, kind)
    def fake_get_quota(url, params=None, timeout=30):
        r = mock.Mock()
        r.raise_for_status.return_value = None
        if url.endswith('corpCode.xml'):
            r.content = zip_bytes
        elif params['corp_code'] == '00100001':
            r.json.return_value = company_payloads['00100001']
        else:
            r.json.return_value = {'status': '020', 'message': f'quota limit {dummy_key}'}
        return r
    with mock.patch.dict(os.environ, {'DART_API_KEY': dummy_key}), \
         mock.patch('requests.get', side_effect=fake_get_quota), \
         mock.patch.object(cd, 'DART_CORP_CSV', td_p / 'q_corp.csv'), \
         mock.patch.object(cd, 'CORP_MAP_FAIL_CSV', td_p / 'q_fail.csv'), \
         mock.patch.object(cd, 'CORP_EXCLUDED_FIN_CSV', td_p / 'q_fin.csv'), \
         mock.patch.object(cd, 'SPECIAL_STOCKS_CSV', td_p / 'q_spec.csv'):
        try:
            cd.cmd_corps(limit=None, db_path=db_q, sleep_sec=0)
            assert False
        except SystemExit as e:
            assert e.code == 1
        with sqlite3.connect(db_q) as con:
            saved_cnt = con.execute('SELECT COUNT(*) FROM dart_corp').fetchone()[0]
        assert saved_cnt == 1
        print('6) status 020 partial save + exit(1): OK, saved_rows=', saved_cnt)
" && git status -sb
```

## 출력
### 1) 문법 검사, `--help`, 키 누락 안전 종료
```text
py_compile: OK
usage: collect_dart.py corps [-h] [--limit LIMIT]

options:
  -h, --help     show this help message and exit
  --limit LIMIT  앞의 N개 기업만 시험 실행
필요한 인증키가 없습니다: DART_API_KEY. 환경변수(GitHub Actions Secrets) 또는 .env 파일에 설정해 주세요.
exit_code=1
```

### 2) 모의 ZIP/XML·JSON 단위 검증
```text
1) parse_corp_code_xml: OK, rows= 5
2) map_stock_codes (dup newest + fail split): OK {'mapped': 4, 'failed': 1, 'dup_rows': 2}
3) is_financial_induty (64/65/66): OK
4) URL/traceback masking: key_in_traceback= False masked_in_traceback= True
3단계: OpenDART corpCode.xml 다운로드 및 종목코드 매핑 시작...
  corpCode.xml 종목코드 보유 법인: 5건 | S2 고유 종목 5개 → 매핑 성공 4개 (폐지 1개), 매핑 실패 1개 (끝자리 0: 0개, 비보통주 등: 1개, 폐지: 0개)
  ! 경고: corpCode.xml 중복 stock_code 1건 (modify_date 최신 선택): ['000030']
stock_code corp_code corp_name modify_date
    000030  00100003      우리은행    20240101
    000030  00100002     구우리은행    20180101

4단계: company.json 업종 조회 시작 — 대상 4개 (기존 dart_corp 건너뜀 0개, 예상 총 호출 5건 / 일일 한도 20000건)

=== 4단계 업종 필터 요약 ===
  company.json 조회: 4건 (013 데이터 없음: 0건)
  금융·보험업(64·65·66) 제외: 1건
  비금융 저장(dart_corp 누적): 3건
  폐지 기업 company.json 업종 보유: 1/1건
  induty_code 결측(비금융 유지): 1건
  결산월이 12월이 아닌 기업(참고): 1건
  ! induty_code 결측 목록: [{'corp_code': '00100005', 'stock_code': '900140', 'corp_name': '엘브이엠씨홀딩스', 'is_delisted': False}]

=== 특수 종목 후보 집계 (special_stocks.csv, 임의 제외 없음) ===
  리츠(REIT): 1건
  외국기업/DR: 1건
  합계: 2건

=== 연도별 기업 수 흐름 (현재 dart_corp 기준) ===
 year  kospi_total  mapped_dart  non_financial_dart_corp
 2015            3            2                        1
 2024            2            2                        2

저장 완료: /tmp/tmptgl9rr63/test.db, /tmp/tmptgl9rr63/dart_corp.csv, /tmp/tmptgl9rr63/corp_map_fail.csv, /tmp/tmptgl9rr63/corps_excluded_financial.csv, /tmp/tmptgl9rr63/special_stocks.csv
5) cmd_corps e2e mock: OK {'dart_corp': 3, 'excluded_fin': 1, 'special_stocks': [('293940', '리츠(REIT)'), ('900140', '외국기업/DR')], 'map_fail': 1}
3단계: OpenDART corpCode.xml 다운로드 및 종목코드 매핑 시작...
  corpCode.xml 종목코드 보유 법인: 5건 | S2 고유 종목 5개 → 매핑 성공 4개 (폐지 1개), 매핑 실패 1개 (끝자리 0: 0개, 비보통주 등: 1개, 폐지: 0개)
  ! 경고: corpCode.xml 중복 stock_code 1건 (modify_date 최신 선택): ['000030']
stock_code corp_code corp_name modify_date
    000030  00100003      우리은행    20240101
    000030  00100002     구우리은행    20180101

4단계: company.json 업종 조회 시작 — 대상 4개 (기존 dart_corp 건너뜀 0개, 예상 총 호출 5건 / 일일 한도 20000건)
  ! OpenDART 호출 한도 초과(020): quota limit ***
  받은 데까지 저장했습니다 (조회 1건, 남은 3건). 내일 다시 실행하면 이어서 진행합니다.
6) status 020 partial save + exit(1): OK, saved_rows= 1
## claude/gifted-turing-2ir62z...origin/claude/gifted-turing-2ir62z
 M collect_dart.py
```

## 결과 정리
- `collect_dart.py` 에 OpenDART 공통 HTTP 도우미 및 3·4단계 `corps` 구현 완료(새 패키지 없음).
- 키 누락 시 `DART_API_KEY` 이름만 안내하고 `exit_code=1` 로 종료, URL·예외 트레이스백 키 마스킹(`key_in_traceback=False`, `masked_in_traceback=True`), 중복 `stock_code` 의 `modify_date` 최신 선택, 금융업(`64`·`65`·`66`) 제외, `020` 한도 초과 시 부분 저장 + `exit(1)` 모두 단위 검증 통과.
- **다음 단계 (사용자 GitHub Actions 실행)**:
  1. 먼저 시험 실행: GitHub Actions → `DART 수집` → Run workflow → 브랜치 `claude/gifted-turing-2ir62z`, 명령 `corps`, 추가 인자 `--limit 5` (총 6회 호출, 약 30초 소요).
  2. 시험 실행 성공 확인 후 전체 실행: 명령 `corps`, 추가 인자 비움 (최대 약 939회 호출, 약 3~4분 소요).
  3. 실행 완료 후 `02-10` 을 지시해 주시면 `git pull` 후 `dart_corp.csv`, `corp_map_fail.csv`, `corps_excluded_financial.csv`, `special_stocks.csv`, `last_corps.txt` 로 매핑 실패(특히 폐지 기업)·폐지 기업 업종·특수 종목 후보를 보고하겠습니다.

## 사용자가 결정할 것
- 없음 (Actions 에서 `corps --limit 5` 시험 실행 → 전체 `corps` 실행 후 `02-10` 결과 보고 진행)

## 문제 / 이상한 점
- 없음
