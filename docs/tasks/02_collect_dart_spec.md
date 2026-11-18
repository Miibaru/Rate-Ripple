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

이 스크립트는 **수집과 계정 추출까지만** 한다. 이자보상배율·한계기업 판정·금리 시나리오는 분석 단계에서 한다.

## 열린 질문 (구현 전에 사용자 확인 필요)
1. **C1 의 표본 손실**: 종속회사가 없는 KOSPI 기업은 연결재무제표가 없어 `fs_div=CFS` 요청이 '데이터 없음'이 된다.
   C1 을 그대로 지키면 이 기업들은 빠진다. 수집 후 빠진 기업 수를 보고하고, 처리 방법은 사용자가 다시 정한다.
2. ~~생존편향~~ → **결정됨 (2026-11-18): "폐지 기업까지 찾자"**. 2015–2025 사이 KOSPI 에서 상장폐지된 기업도 표본에 넣는다.
   남은 선택: 폐지 기업 목록의 **출처**(S1/S2/S3)와 **연도별 포함 기준**(R1/R2). 사용자가 고르기 전에는 1단계를 구현하지 않는다.

## 처리 흐름
1. **기업 목록**: OpenDART `corpCode.xml`(zip) → `stock_code` 가 있는 기업만.
2. **시장·업종 필터**: 기업마다 `company.json` 호출 → `corp_cls == "Y"`(유가증권시장)만 남기고,
   `induty_code`(표준산업분류) 앞 두 자리가 64·65·66(금융 및 보험업)이면 제외. 결과를 `dart_corp` 테이블에 저장.
3. **재무제표**: `fnlttSinglAcntAll` — `corp_code`, `bsns_year`(2015–2025), `reprt_code=11011`(사업보고서), `fs_div=CFS`.
   응답 전체 행을 `dart_fs_raw` 에 저장한다(계정 추출이 틀려도 다시 호출하지 않도록).
4. **계정 추출**: `dart_fs_raw` → `dart_firm_year` (아래 스키마).

## 계정 매핑 (먼저 확인하고 확정)
`account_id`(XBRL 태그)로 찾고, 없으면 `account_nm` 으로 찾는다. **아래 태그·이름은 후보이므로 확정 전에 검증한다.**
- 대표 기업 5곳(제조·지주·서비스 섞어서) × 2개 연도(2015, 2025)의 `dart_fs_raw` 를 덤프해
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
dart_corp      (corp_code PK, corp_name, stock_code, corp_cls, induty_code, fetched_at)
dart_fs_raw    (corp_code, bsns_year, fs_div, sj_div, account_id, account_nm, thstrm_amount, ord,
                PRIMARY KEY (corp_code, bsns_year, fs_div, sj_div, account_id, account_nm, ord))
dart_fetch_log (corp_code, bsns_year, fs_div, status, message, fetched_at,
                PRIMARY KEY (corp_code, bsns_year, fs_div))
dart_firm_year (corp_code, year, op_income, interest_expense, interest_paid, interest_used,
                interest_source, borrowings, PRIMARY KEY (corp_code, year))
```

## API 운영 규칙
- 키는 `.env` 의 `DART_API_KEY`. 오류 메시지·로그에서 키를 `***` 로 가린다 (`collect_ecos.py` 와 같은 버그를 만들지 말 것).
- 응답 `status`: `000` 정상, `013` 데이터 없음(로그에 기록하고 넘어감), `020` 호출 한도 초과(즉시 중단하고 안내).
- **재개 가능**: `dart_fetch_log` 에 이미 `000`/`013` 으로 기록된 (기업, 연도)는 건너뛴다.
- 호출 간 짧은 대기(예: 0.1–0.2초). 예상 호출 수: 기업 목록 필터 수천 건 + 재무제표 (KOSPI 비금융 기업 수 × 11).
  실행 전에 예상 호출 수를 출력한다. 하루 한도(20,000건) 안에 들어가는지 확인한다.

## 명령행
```
python collect_dart.py corps              # 기업 목록 + 필터 → dart_corp
python collect_dart.py fs --years 2015-2025   # 재무제표 원자료 → dart_fs_raw (재개 가능)
python collect_dart.py dump <corp_code> <year> # 계정 매핑 확인용 원자료 출력
python collect_dart.py extract            # dart_fs_raw → dart_firm_year
```

## 검증 (결과는 숫자로 보고, DEVLOG 에 기록)
- 기업 수: 전체 상장 → KOSPI → 금융 제외 → CFS 있는 기업 (단계별 개수)
- 연도별 `interest_source` 비율 (IS / CF / NA)
- 결측: 연도별 `op_income`, `interest_used`, `borrowings` 결측 개수
- 대조: 기업 3곳을 골라 DART 웹사이트 사업보고서의 영업이익·이자비용과 사용자가 직접 대조 (스크립트는 대조용 표만 출력)

## 완료 기준
- [ ] 열린 질문 1·2 사용자 답변 반영
- [ ] 계정 매핑 표 확정 (사용자 확인)
- [ ] 4개 명령 동작, 중단 후 재실행 시 이어서 수집
- [ ] 검증 수치 보고
- [ ] requirements.txt 변경 없으면 그대로 (requests, pandas 만 사용 예상)
- [ ] 단계별 작은 커밋, 한국어 한 줄 메시지
