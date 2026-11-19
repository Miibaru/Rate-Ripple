# 작업 지시 02 · collect_dart.py 구현 명세

담당: Codex 또는 Gemini (구현), 판단: 사용자
먼저 `CLAUDE.md` 를 읽고, `collect_ecos.py` 의 스타일(작은 함수, 한국어 주석·메시지, `.env` 키 로딩, SQLite 저장)을 따른다.

## 사용자가 정한 설계 (2026-11-18)
| 항목 | 결정 | 의미 |
|---|---|---|
| 대상 범위 | A2 | KOSPI 상장사, 금융업 제외 |
| 연도 | B1 | 2015–2025 사업보고서 |
| 재무제표 | C1 | 연결재무제표(CFS) |
| 이자비용 | D3 | 손익계산서 '이자비용' 우선, 없으면 현금흐름표 '이자의 지급' |
| 한계기업 정의 | E2 | 이자보상배율 < 1 이 3년 연속 (→ 분석 단계 `analysis/firm_risk.py` 에서 계산) |
| 생존편향 | 폐지 기업 포함 | 2015–2025 사이 KOSPI 상장폐지 기업도 표본에 넣는다 |
| 폐지 기업 출처 | S2 + S1 | pykrx 연말 KOSPI 종목 목록으로 표본을 만들고, KRX KIND 상장폐지 현황으로 대조 |
| 연도별 포함 기준 | R1 | t년 12월 마지막 거래일에 KOSPI 상장이면 t년 표본 |

표본 정의(보고서에 이 문장 그대로 사용): **"t년 말 유가증권시장에 상장된 비금융 기업의 t년 연결재무제표"** — 연도마다 구성이 다른 불균형 패널.

이 스크립트는 **수집과 계정 추출까지만** 한다. 이자보상배율·한계기업 판정·금리 시나리오는 분석 단계에서 한다.

## 열린 질문 (해당 단계에서 사용자 확인)
1. **C1 의 표본 손실**: 종속회사가 없는 기업은 연결재무제표가 없어 `fs_div=CFS` 가 '데이터 없음'이 된다.
   C1 대로 수집하고 빠진 기업 수를 연도별로 보고한다. 처리 방법은 사용자가 다시 정한다.
2. **특수 종목**: 리츠, 외국기업(DR), 선박투자회사·인프라펀드 등이 KOSPI 종목에 섞일 수 있다. 개수와 목록을 보고하고 제외 여부는 사용자가 정한다.

## 처리 흐름
### 1단계 · 연도별 KOSPI 구성 (S2, pykrx)
- 2015–2025 각 연도의 12월 마지막 거래일을 구한다 (KOSPI 지수 일별 데이터의 마지막 날짜 사용, 날짜를 하드코딩하지 말 것).
- `pykrx.stock.get_market_ticker_list(<그날>, market="KOSPI")` 와 `get_market_ticker_name` 으로 종목코드·이름 → `krx_kospi_members`.
- 우선주 등 보통주가 아닌 종목은 3단계 매핑에서 걸러진다. 걸러진 개수를 보고한다.
- **KRX 로그인 필요**: pykrx 최신 README 에 따르면 KRX 로그인이 필요한 API 는 환경변수 `KRX_ID`, `KRX_PW` 가 있어야 한다.
  `.env` 에서 이 두 값을 읽어 `pykrx` 를 import 하기 **전에** `os.environ` 에 넣는다 (`collect_ecos.py` 의 `.env` 읽기 방식 재사용, python-dotenv 는 추가하지 않음).
  비밀번호이므로 출력·로그·예외 메시지에 절대 나오지 않게 한다.
- **먼저 동작 확인**: pykrx 가 2015년 날짜로 정상 목록을 주는지 1개 연도로 시험하고 종목 수를 보고한다.
  막히면(빈 결과, 로그인 요구 등) 즉시 멈추고 보고한다. 우회 방법은 사용자와 정한다.
- 동작이 확인되면 `requirements.txt` 에 `pykrx` 추가. 이유: "과거 시점의 KOSPI 상장 종목 목록(생존편향 방지)".

### 2단계 · 상장폐지 대조 (S1, KRX KIND)
- 사용자가 KIND(kind.krx.co.kr) → 상장폐지현황에서 시장=유가증권, 기간 2015-01-01~2025-12-31 로 내려받은 파일이
  **`inputs/kind_delisted.xls`** 에 커밋돼 있다. 조건과 날짜는 `inputs/README.md`.
- 기획 단계 확인 결과(Claude): 속은 HTML 표, 인코딩 EUC-KR, 113행, 열 = 번호·회사명·종목코드·폐지일자·폐지사유·비고.
  **`종목코드` 는 문자열로 읽을 것** (숫자로 읽으면 `010620` → `10620` 처럼 앞자리 0이 사라짐).
- **파일 형식 먼저 확인**: KIND 의 xls 다운로드는 확장자만 xls 이고 속은 HTML 표인 경우가 있다.
  파일 앞부분을 바이트로 확인해 진짜 엑셀이면 `pd.read_excel`(xls 는 `xlrd` 필요), HTML 이면 `pd.read_html` 로 읽는다.
  인코딩(utf-8 / euc-kr)도 확인한다. 어느 쪽인지, 행 수, 열 이름을 보고한 뒤 다음으로 넘어간다.
  새 패키지(`xlrd` 또는 `lxml`)가 필요하면 이유를 말하고 `requirements.txt` 에 추가한다.
- 스크립트는 이 파일을 읽어 `kind_delisted` 에 저장하고, 다음을 대조한다:
  - S2 에서 t년 말에 있다가 t+1년 말에 사라진 종목 ↔ KIND 폐지 목록
  - 어느 한쪽에만 있는 종목 목록 (이전상장·종목코드 변경·재상장 등 사유 추정은 사람이 판단)
- 폐지 사유를 `부실`(감사의견·자본잠식·영업정지 등) / `합병·지주전환` / `자진·기타` 로 분류한 집계표를 만든다.
  분류 규칙(사유 문자열 → 분류)은 표로 먼저 보여주고 사용자가 확정한다.

### 3단계 · 종목코드 → DART 고유번호 매핑
- OpenDART `corpCode.xml`(zip) 의 `stock_code` 로 매핑한다.
- **확인 필요**: 폐지 기업이 `corpCode.xml` 에 종목코드를 유지하는지 모른다. 매핑 실패 목록을 보고하고,
  보조 방법(회사명 일치 후 `company.json` 으로 확인)은 실패 개수를 보고 사용자와 정한다.

### 4단계 · 업종 필터
- 매핑된 기업마다 `company.json` → `induty_code`(표준산업분류) 앞 두 자리 64·65·66(금융 및 보험업)이면 제외 → `dart_corp`.
- 폐지 기업도 `company.json` 이 업종을 돌려주는지 확인하고, 안 주면 보고.

### 5단계 · 재무제표 원자료
- R1 에 따라 **`krx_kospi_members` 에 t년이 있는 (기업, t)만** 요청한다.
- `fnlttSinglAcntAll` — `corp_code`, `bsns_year=t`, `reprt_code=11011`(사업보고서), `fs_div=CFS` → `dart_fs_raw`.
- 결산월이 12월이 아닌 기업은 개수만 보고한다 (처리는 분석 단계에서).

### 6단계 · 계정 추출
- `dart_fs_raw` → `dart_firm_year` (아래 매핑).
- P2 결정: 분석에 쓰는 결과는 `data/processed/` 에 CSV 로도 내보내 커밋한다 —
  `dart_firm_year.csv`, `kospi_members.csv`, `kind_delisted_grouped.csv`. 원자료(`dart_fs_raw`)는 DB 에만 둔다.

## 계정 매핑 (먼저 확인하고 확정)
`account_id`(XBRL 태그)로 찾고, 없으면 `account_nm` 으로 찾는다. **아래 태그·이름은 후보이므로 확정 전에 검증한다.**
- 대표 기업 5곳(제조·지주·서비스, **폐지 기업 1곳 포함**) × 2개 연도의 `dart_fs_raw` 를 덤프해
  실제 `sj_div`, `account_id`, `account_nm` 을 사용자에게 보여주고 매핑 표를 확정한다.

| 변수 | 재무제표 | 후보 |
|---|---|---|
| op_income 영업이익 | IS/CIS | `dart_OperatingIncomeLoss`, '영업이익(손실)' |
| interest_expense 이자비용 | IS/CIS (본문 또는 금융원가 하위) | '이자비용' |
| interest_paid 이자의 지급 | CF | 'InterestPaid…' 계열 태그, '이자의 지급', '이자지급' |
| borrowings 차입금 | BS | 단기차입금 + 장기차입금 + 유동성장기부채 + 사채(+유동성사채) |

- D3 규칙: `interest_expense` 가 있으면 그것, 없으면 `interest_paid` 의 절댓값. 어느 쪽을 썼는지 `interest_source` 에 `IS`/`CF`/`NA` 로 남긴다.
- 금액 문자열은 쉼표 제거 후 정수 변환, 괄호·'-' 음수 처리. 단위는 원.

## SQLite 스키마 (`data/data.db`)
```
krx_kospi_members (year, ref_date, stock_code, name, PRIMARY KEY (year, stock_code))
kind_delisted     (stock_code, name, delist_date, reason, reason_group, PRIMARY KEY (stock_code, delist_date))
dart_corp         (corp_code PK, corp_name, stock_code, corp_cls, induty_code, fetched_at)
dart_fs_raw       (corp_code, bsns_year, fs_div, sj_div, account_id, account_nm, thstrm_amount, ord,
                   PRIMARY KEY (corp_code, bsns_year, fs_div, sj_div, account_id, account_nm, ord))
dart_fetch_log    (corp_code, bsns_year, fs_div, status, message, fetched_at,
                   PRIMARY KEY (corp_code, bsns_year, fs_div))
dart_firm_year    (corp_code, year, op_income, interest_expense, interest_paid, interest_used,
                   interest_source, borrowings, PRIMARY KEY (corp_code, year))
```

## API 운영 규칙
- 키는 `.env` 의 `DART_API_KEY`. 오류 메시지·로그에서 키를 `***` 로 가린다 (`collect_ecos.py` 와 같은 버그를 만들지 말 것).
- 응답 `status`: `000` 정상, `013` 데이터 없음(로그에 기록하고 넘어감), `020` 호출 한도 초과(즉시 중단하고 안내).
- **재개 가능**: `dart_fetch_log` 에 이미 `000`/`013` 으로 기록된 (기업, 연도)는 건너뛴다.
- 호출 간 짧은 대기(예: 0.1–0.2초). 실행 전에 예상 호출 수(`company.json` 기업 수 + 재무제표 기업-연도 수)를 출력하고,
  하루 한도(20,000건)를 넘으면 나눠 실행하도록 안내한다.

## 명령행
```
python collect_dart.py members                 # 1단계: 연도별 KOSPI 구성 → krx_kospi_members
python collect_dart.py crosscheck              # 2단계: KIND 폐지 목록 대조 (inputs/kind_delisted.xls 사용)
python collect_dart.py corps                   # 3·4단계: 매핑 + 업종 필터 → dart_corp
python collect_dart.py fs                      # 5단계: 재무제표 원자료 → dart_fs_raw (재개 가능)
python collect_dart.py dump <corp_code> <year> # 계정 매핑 확인용 원자료 출력
python collect_dart.py extract                 # 6단계: dart_fs_raw → dart_firm_year
```

## 검증 (결과는 숫자로 보고, DEVLOG 에 기록)
- 연도별 기업 수 흐름: KOSPI 종목 → 보통주 매핑 성공 → 금융 제외 → CFS 있음 → 영업이익·이자 둘 다 있음
- 폐지 기업: 연도별 이탈 수, KIND 와 일치/불일치 수, 사유 분류별 개수
- 연도별 `interest_source` 비율 (IS / CF / NA)
- 대조: 기업 3곳(폐지 기업 1곳 포함)의 영업이익·이자비용을 DART 웹사이트 사업보고서와 사용자가 직접 대조 (스크립트는 대조용 표만 출력)

## 완료 기준
- [ ] 1단계 pykrx 동작 확인 결과 보고 후 진행
- [ ] 폐지 사유 분류 규칙, 계정 매핑 표, 특수 종목 처리 — 사용자 확정
- [ ] 6개 명령 동작, 중단 후 재실행 시 이어서 수집
- [ ] 검증 수치 보고
- [ ] 단계별 작은 커밋, 한국어 한 줄 메시지
