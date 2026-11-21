# 02-1 · `collect_dart.py` 및 Actions 수집 워크플로 구현 계획 제안
- 날짜: 2026-11-21
- 담당: Gemini
- 커밋: (기준 커밋 596fbd0 위에서 작성)

## 한 일
- `git pull` 로 최신 `claude/gifted-turing-2ir62z` 브랜치를 받고, GitHub Actions 수집 방식으로 갱신된 `docs/tasks/02_collect_dart_spec.md` 를 끝까지 확인했다.
- 현재 원격 환경의 관련 패키지 설치 여부(`pykrx: False`, `lxml: True`, `bs4: False`, `xlrd: False`)와 `collect_dart.py`·`.github/workflows/collect_dart.yml` 미생성 상태를 확인했다(패키지 설치·코드 작성은 미수행).
- 지시서 `02-1` 요구 항목(3~5줄 제안, `collect_dart.py` 함수 구성, 키 읽기 순서, `--max-minutes` 처리 방법, 키 없이 할 수 있는 확인 방법, `pykrx` 설명, 설계 선택지)을 정리해 사용자 확인을 기다린다.

## 실행 명령
```bash
git pull && git status -sb && git log -n 3 --oneline
python -c "import importlib.util; print({pkg: importlib.util.find_spec(pkg) is not None for pkg in ('pykrx', 'lxml', 'bs4', 'xlrd', 'requests', 'pandas')})" && ls -la collect_dart.py .github/workflows/ data/processed/ 2>&1 || true
```

## 출력
```text
From https://github.com/Miibaru/Rate-Ripple
   63ec0b4..596fbd0  claude/gifted-turing-2ir62z -> origin/claude/gifted-turing-2ir62z
   f879f4f..307dcff  main       -> origin/main
Updating 63ec0b4..596fbd0
Fast-forward
 docs/DEVLOG.md                     |  19 ++++
 docs/tasks/02_collect_dart_spec.md | 180 ++++++++++++++++++++++++++++++++++---
 2 files changed, 189 insertions(+), 10 deletions(-)
## claude/gifted-turing-2ir62z...origin/claude/gifted-turing-2ir62z
596fbd0 지시서 02 를 GitHub Actions 수집 방식으로 갱신
307dcff README 검수 반영 확인 기록
63ec0b4 README 검수 사항 반영 (수집 명령·표 단위·HAC 시차·구조·역할 정리)
{'pykrx': False, 'lxml': True, 'bs4': False, 'xlrd': False, 'requests': True, 'pandas': True}
ls: cannot access 'collect_dart.py': No such file or directory
.github/workflows/:
total 4
drwxr-xr-x 2 antigravity antigravity   30 Nov 21 01:18 .
drwxr-xr-x 2 antigravity antigravity   23 Nov 19 07:36 ..
-rw-r--r-- 1 antigravity antigravity 1643 Nov 21 01:18 collect_ecos.yml

data/processed/:
total 24
drwxr-xr-x 2 antigravity antigravity    91 Nov 21 01:18 .
drwxr-xr-x 2 antigravity antigravity   23 Nov 19 07:36 ..
-rw-r--r-- 1 antigravity antigravity 11400 Nov 21 01:18 ecos_monthly.csv
-rw-r--r-- 1 antigravity antigravity  7281 Nov 21 01:18 transmission_coefs.csv
-rw-r--r-- 1 antigravity antigravity   532 Nov 21 01:18 transmission_timing.csv
```

## 결과 정리

### 1) 구현 계획 제안 (5줄)
1. **워크플로·공통 기반·1단계(`members`) 먼저 구현 (`02-2`)**: `.github/workflows/collect_dart.yml` 은 지시서 YAML 그대로 만들고, `collect_dart.py` 에 공통 모듈(키 읽기·마스킹, SQLite 스키마, CLI 파서)과 1단계 `members` 를 구현한 뒤 `pykrx` 실제 설치 버전을 `requirements.txt` 에 고정합니다.
2. **키 읽기 순서와 비밀값 보호**: `DART_API_KEY`, `KRX_ID`, `KRX_PW` 는 환경변수(`os.environ`)를 먼저 읽고 없을 때만 `.env` 를 직접 파싱(`python-dotenv` 미사용)합니다. `members` 는 `pykrx` 를 import 하기 전에 `KRX_ID`, `KRX_PW` 를 `os.environ` 에 주입하고, 모든 오류 메시지는 세 비밀값을 `***` 로 가린 뒤 `from None` 으로 트레이스백 노출을 차단합니다.
3. **명령별 작은 함수 분리 (`collect_ecos.py` 스타일 유지)**: 6개 명령(`members`, `crosscheck`, `corps`, `fs`, `dump`, `extract`)을 독립 함수군으로 구성하고, `02-2` 에서는 `members` 를 구현하며 나머지 5개는 단계별 순차 구현을 위해 미구현 안내 후 종료하도록 둡니다.
4. **`--max-minutes` 시간 상한 및 재개 처리 (`fs`)**: `time.monotonic()` 으로 마감 시각을 잡아 매 요청 직전 초과 여부를 확인하고, 초과 시 새 요청을 멈춘 뒤 받은 분량을 DB 와 `fs_progress.csv` 에 남기고 정상 종료(`exit 0`)해 다음 실행에서 `dart_fetch_log`(`000`/`013`) 기준으로 이어 받습니다(`020` 한도 초과는 저장 후 비정상 종료 `exit 1`).
5. **키 없는 로컬 검증 (`02-2`)**: 문법 검사(`py_compile`), `--help` 및 연도 파싱 확인, 키가 없을 때 누락 키 이름만 안내하고 멈추는지 확인, 임의 더미 비밀값 마스킹 단위 검증, 임시 DB 6개 테이블 생성 확인, 워크플로 YAML 바이트 대조까지 완료해 보고합니다.

### 2) `collect_dart.py` 함수 구성
- **공통 · 키 · 옵션**
  - `load_env_file(env_path)` — `.env` 파일에서 `KEY=VALUE` 파싱(표준 라이브러리만 사용, `collect_ecos.py` 방식 재사용)
  - `load_secrets(*names)` — 환경변수 우선 → `.env` 보조 조회, 누락 키가 있으면 누락 키 **이름만** 출력하고 `sys.exit(1)`
  - `mask_secrets(text, values)` — 전달된 비밀값 목록 중 비어 있지 않은 문자열을 모두 `***` 로 치환
  - `parse_years(spec)` — `"2015"` 또는 `"2015-2017"` 을 정수 연도 리스트로 변환(기본 `2015-2025`, 범위·형식 검증)
- **SQLite 스키마**
  - `connect_db(db_path)` / `init_db(con)` — `data/data.db` 연결 및 6개 테이블(`krx_kospi_members`, `kind_delisted`, `dart_corp`, `dart_fs_raw`, `dart_fetch_log`, `dart_firm_year`) 생성
- **1단계 · `members` (`02-2` 구현 대상)**
  - `prepare_krx_credentials()` — `KRX_ID`, `KRX_PW` 를 읽어 `pykrx` import **전**에 `os.environ` 에 주입
  - `get_year_end_trading_day(stock_mod, year)` — `year`년 12월 KOSPI 지수 일별 데이터의 마지막 거래일(`YYYYMMDD`) 조회(날짜 하드코딩 없음)
  - `fetch_kospi_members(stock_mod, year)` — 해당 거래일 `get_market_ticker_list(ref_date, market="KOSPI")` 및 `get_market_ticker_name` 으로 종목코드·이름 수집
  - `cmd_members(con, years)` — 연도별 수집 → `krx_kospi_members` 저장(`INSERT OR REPLACE`) → `data/processed/kospi_members.csv` 내보내기 및 연도별 종목 수 출력(빈 결과·로그인 실패·차단 시 `mask_secrets` 적용 후 즉시 비정상 종료)
- **2~6단계 명령 (각 단계에서 순차 구현)**
  - `cmd_crosscheck(con)` — `inputs/kind_delisted.xls` 읽기(`종목코드` 문자열 유지), `kind_delisted` 저장, S2 이탈 종목 대조 및 `dart_review/` 표 생성
  - `cmd_corps(con, limit)` — `corpCode.xml` 매핑 + `company.json` 업종 필터(64·65·66 제외) → `dart_corp`, `dart_corp.csv`, 실패/특수종목 확인 CSV
  - `cmd_fs(con, years, limit, max_minutes)` — `krx_kospi_members` 기반 대상 목록에서 `dart_fetch_log`(`000`/`013`) 기완료분 제외, 예상 호출 수 안내, `fnlttSinglAcntAll`(`CFS`, `11011`) 호출 및 재개·시간 상한 처리
  - `cmd_dump(con, corp_code, year)` — 계정 매핑 검증용 `dart_fs_raw` 출력 및 `dart_review/dump_<corp_code>_<year>.csv` 저장
  - `cmd_extract(con)` — 확정된 계정 매핑 규칙으로 `dart_fs_raw` → `dart_firm_year`, `data/processed/dart_firm_year.csv` 생성
- **CLI 진입점**
  - `build_parser()` / `main()` — 서브커맨드 6개(`members`, `crosscheck`, `corps`, `fs`, `dump`, `extract`)와 공통 옵션(`--years`, `--limit`, `--max-minutes`) 파싱 및 실행

### 3) 키 읽기 순서
1. **1순위 — 환경변수(`os.environ`)**: GitHub Actions Secrets(`DART_API_KEY`, `KRX_ID`, `KRX_PW`)가 주입되는 경로. 공백만 있는 빈 문자열은 미설정으로 간주.
2. **2순위 — `.env` 파일**: 1순위에서 값이 비어 있는 키에 한해 저장소 루트 `.env` 에서 읽음(`python-dotenv` 미추가).
3. **명령별 필수 키**:
   - `members`: `KRX_ID`, `KRX_PW` (`pykrx` import 직전에 `os.environ` 에 반영)
   - `corps`, `fs`: `DART_API_KEY`
   - `crosscheck`, `dump`, `extract`: 키 불필요
4. **누락·보안 원칙**: 필수 키가 비어 있으면 없는 키 이름만 출력하고 즉시 종료(`exit 1`). 예외·로그에는 `mask_secrets()` 적용 및 `from None` 으로 원문 트레이스백 차단.

### 4) `--max-minutes` 처리 방법 (`fs`)
- 시작 시각 `start = time.monotonic()`, 마감 시각 `deadline = start + max_minutes * 60` (기본 120분, 워크플로 `timeout-minutes: 150` 대비 30분 여유).
- 매 `(corp_code, year)` 요청 직전 `time.monotonic() >= deadline` 이면 새 요청을 중단하고 루프를 종료.
- 직전 요청까지 DB 에 저장한 뒤 완료·남은 건수와 경과 시간을 출력하고 `data/processed/dart_review/fs_progress.csv` 를 갱신한 후 **정상 종료(`exit 0`)** → 워크플로가 DB artifact 업로드 및 `fs_progress.csv` 커밋 수행.
- DART 응답 `status == "020"`(일일 한도 초과) 발생 시에는 그때까지 받은 자료를 DB 에 저장하고 안내 출력 후 **비정상 종료(`exit 1`)** → 워크플로는 커밋 없이 `if: always()` 로 `dart-db` artifact 만 보관.
- 재실행 시 `dart_fetch_log` 에 `status IN ('000', '013')` 로 기록된 `(corp_code, bsns_year, 'CFS')` 는 건너뛰어 중단 지점부터 재개.

### 5) 키 없이 할 수 있는 확인 방법 (`02-2`)
1. `python -m py_compile collect_dart.py` — 문법 오류 없음 확인.
2. `python collect_dart.py --help` 및 각 하위 명령 `--help` — 옵션·사용법 출력 확인, `parse_years()` 단위 확인.
3. 키 미설정 상태에서 `python collect_dart.py members --years 2015` 실행 — 누락 키 이름(`KRX_ID, KRX_PW`)만 안내하고 `exit != 0` 으로 멈추는지 확인.
4. `secrets.token_hex(12)` 로 임의 더미 비밀값을 만들어 `mask_secrets()` 호출 — 원문 미노출(`False`), `***` 치환(`True`) 확인.
5. 임시 경로 SQLite DB 에 `init_db()` 실행 — 스키마 6개 테이블 생성 확인 후 임시 파일 삭제.
6. `.github/workflows/collect_dart.yml` 과 지시서 02 YAML 의 바이트 단위 일치 확인.

### 6) 새로 쓰는 라이브러리 설명 (`pykrx`)
`pykrx` 는 한국거래소(KRX) 정보데이터시스템과 네이버 금융에서 국내 주식시장의 과거 시점별 상장 종목 목록, 주가(OHLCV), 지수 일별 데이터를 파이썬으로 조회하는 비공식 래퍼 라이브러리입니다. 현재 상장 종목만 조회하면 분석 기간(2015–2025) 중 상장폐지된 기업이 빠져 생존편향(survivorship bias)이 생기므로, `pykrx` 로 각 연도 12월 마지막 거래일 시점의 KOSPI 상장 종목을 복원하는 데 사용합니다. 최신 `pykrx` 는 KRX 정책 변경으로 일부 API 호출에 KRX 계정 로그인(`KRX_ID`, `KRX_PW` 환경변수)이 필요하므로, GitHub Actions Secrets 로 자격 증명을 주입해 먼저 2015년 1개 연도로 동작 여부를 시험합니다.

## 사용자가 결정할 것
위 구현 계획 승인과 함께 아래 3가지 세부 사항을 확인·선택해 주세요.

1. **12월 마지막 거래일 조회 방식 (`get_year_end_trading_day`)**
   - **(추천) 선택지 A — `stock.get_index_ohlcv_by_date(f"{year}1201", f"{year}1231", "1001")` 의 마지막 인덱스 날짜 사용** (`"1001"` = KRX 코스피 지수):
     - 장점: 지시서 명세("KOSPI 지수 일별 데이터의 마지막 날짜 사용")에 정확히 일치하며 날짜 하드코딩이 없음.
     - 단점: KRX 지수 API 가 비어 있거나 로그인 차단이 걸리면 `02-4` 시험에서 바로 확인·대응 필요.
   - **선택지 B — `stock.get_nearest_business_day_in_a_week(f"{year}1231", prev=True)` 사용**:
     - 장점: 호출이 가볍고 단순함.
     - 단점: 지시서의 지수 일별 데이터 기준과 함수가 다르며, 12월 말 휴장일 패턴 예외를 따로 확인해야 함.

2. **`02-2` 에서 미구현 5개 명령(`crosscheck`, `corps`, `fs`, `dump`, `extract`)의 CLI 등록 방식**
   - **(추천) 선택지 A — 6개 서브커맨드와 공통 옵션을 처음부터 모두 등록하고, 미구현 5개는 안내 메시지 후 `exit 1` 로 종료**:
     - 장점: 워크플로 `options` 6개와 CLI `--help` 가 처음부터 일치하고, 실수로 실행해도 빈 CSV 를 커밋하지 않음.
     - 단점: `02-2` 단계에서 파서 코드가 소폭 늘어남.
   - **선택지 B — `02-2` 에서는 `members` 만 파서에 등록하고 단계마다 추가**:
     - 장점: `02-2` 코드가 최소화됨.
     - 단점: 워크플로 드롭다운과 CLI 가 단계 완료 전까지 불일치함.

3. **`fs` 단계 DB 커밋 단위 (추후 5단계 대비)**
   - **(추천) 선택지 A — `(corp_code, year)` 1건 수집·로그 기록 직후 매번 `con.commit()`**:
     - 장점: 시간 상한(`--max-minutes`), `020` 한도 초과, 네트워크 끊김 등 어느 시점에 중단돼도 직전 요청까지 유실이 없음(호출 간 0.1~0.2초 대기 대비 커밋 비용 미미).
     - 단점: 디스크 동기화 횟수가 요청 수만큼 발생.
   - **선택지 B — 20건 단위 배치 커밋 + `finally` 커밋**:
     - 장점: 디스크 I/O 횟수 감소.
     - 단점: 강제 종료(`SIGKILL`/러너 타임아웃) 시 최대 20건 유실 가능.

## 문제 / 이상한 점
- 없음 (`pykrx` 는 아직 미설치 상태이며, 승인 후 `02-2` 에서 설치하고 실제 설치 버전을 `requirements.txt` 에 고정할 예정).
- 워크플로 YAML 참고 메모(지시서 원문 그대로 생성 예정): `비밀값 노출 검사` 단계(117줄)의 `grep -rqF -- "$v" data/processed` 는 `KRX_ID` 가 우연히 종목명·출력 문자열과 겹치는 짧은 문자열일 경우 오탐으로 커밋을 막을 여지가 있습니다. 보안 안전장치로 유효하므로 그대로 두고, 실제 `02-4` 실행에서 오탐이 생길 때만 조정 여부를 검토하면 됩니다.
