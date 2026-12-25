# 작업 지시 02 · collect_dart.py 구현 명세

담당: Gemini (코드·워크플로 파일), 사용자 (Secrets 등록·Actions 실행·판단), Claude (main 병합·확인)
먼저 `AGENTS.md` 세션 시작 체크리스트를 실행하고 `CLAUDE.md` 를 읽는다. `collect_ecos.py` 의 스타일(작은 함수, 한국어 주석·메시지, SQLite 저장)을 따른다. 단계마다 `docs/reports/02-N_*.md` 보고서를 올린다.

## 실행 환경: GitHub Actions (2026-11-21 갱신)
키가 필요한 수집은 GitHub Actions 에서만 한다 (지시서 04, AGENTS.md). Gemini 는 키를 다루지 않고, 코드를 쓴 뒤 Actions 가 커밋한 결과 파일로 보고한다.

사용자 결정 (2026-11-21):
| 항목 | 결정 |
|---|---|
| 원자료 보관 | "artifact 보관 (추천)" — `data/data.db` 는 커밋하지 않고 Actions artifact `dart-db`(90일 보관)로 남긴다. 다음 실행은 가장 최근 `dart-db` 를 내려받아 이어 쓴다. 커밋은 정리된 CSV 와 확인용 출력만 |
| 원자료 암호화 (2026-12-24) | 공개 저장소의 artifact 는 다른 사람도 내려받을 수 있어, `data.db` 를 gpg(AES-256)로 암호화한 `data.db.gpg` 만 올린다. 암호는 Secrets `DB_PASSPHRASE`(20자 이상). 암호를 잃어버리면 처음부터 다시 수집한다 |
| KRX 로그인 | "Secrets 에 바로 등록" — `KRX_ID`, `KRX_PW` 를 저장소 Secrets 에 등록하고 처음부터 로그인해서 실행 |

작업 흐름 (명령마다 반복):
1. Gemini 가 명령을 구현하고, 키 없이 할 수 있는 확인(`--help`, 키가 없을 때 안내 메시지로 멈추는지, 문법 오류 없음)만 하고 커밋·푸시한다.
2. 사용자가 Actions → "DART 수집" → Run workflow 에서 브랜치 `claude/sleepy-faraday-o2h798`, 명령, 추가 인자를 골라 실행한다.
3. 워크플로가 결과 CSV 와 실행 출력(`data/processed/dart_review/last_<명령>.txt`)을 작업 브랜치에 커밋한다.
4. Gemini 가 `git pull` 후 그 파일로 보고서를 쓴다. 판단할 것이 있으면 멈춘다.

키 읽기: `DART_API_KEY`, `KRX_ID`, `KRX_PW` 를 **환경변수에서 먼저** 읽고, 없을 때만 `.env` 를 읽는다 (`collect_ecos.py` 의 `.env` 읽기 방식 재사용, python-dotenv 는 추가하지 않음). 셋 다 출력·로그·예외 메시지·파일에 절대 쓰지 않는다. 필요한 키가 없으면 어떤 키가 없는지 이름만 말하고 종료한다.

### 워크플로 파일 `.github/workflows/collect_dart.yml`
아래 내용 **그대로** 만든다. 바꾸고 싶은 점은 바꾸지 말고 보고서에 제안으로 적는다. `.github/workflows/` 푸시가 `workflow scope` 문제로 거절되면 우회하지 말고 멈춘다.

```yaml
# DART·KRX 수집 → 정리 CSV 커밋, 원자료 DB(data/data.db)는 암호화해서 artifact 로 보관
# (공개 저장소의 artifact 는 다른 사람도 내려받을 수 있어 암호화한 파일만 올린다)
# 수동 실행 전용 (Actions 탭 → Run workflow). push 때 자동 실행하지 않는다.
name: DART 수집

on:
  workflow_dispatch:
    inputs:
      command:
        description: "실행할 명령"
        required: true
        type: choice
        options: [members, crosscheck, corps, fs, dump, extract]
      args:
        description: "추가 인자 (예: --years 2015 / --limit 5 / dump 는 corp_code 연도)"
        required: false
        default: ""

permissions:
  contents: write
  actions: read

concurrency:
  group: collect-dart
  cancel-in-progress: false

jobs:
  collect:
    runs-on: ubuntu-latest
    timeout-minutes: 150
    steps:
      - uses: actions/checkout@v6

      - uses: actions/setup-python@v6
        with:
          python-version: "3.11"

      - name: 패키지 설치
        run: pip install -r requirements.txt

      - name: 추가 인자 형식 확인
        env:
          ARGS: ${{ inputs.args }}
        run: |
          PATTERN='^[A-Za-z0-9_ -]*$'
          [[ "$ARGS" =~ $PATTERN ]] || { echo "추가 인자에는 영문·숫자·공백·-·_ 만 쓸 수 있습니다"; exit 1; }

      - name: DB 암호 확인
        env:
          DB_PASSPHRASE: ${{ secrets.DB_PASSPHRASE }}
        run: |
          if [ "${#DB_PASSPHRASE}" -lt 20 ]; then
            echo "저장소 Secrets 의 DB_PASSPHRASE 가 없거나 20자보다 짧습니다."; exit 1
          fi

      - name: 이전 원자료 DB 내려받기
        env:
          GH_TOKEN: ${{ github.token }}
          DB_PASSPHRASE: ${{ secrets.DB_PASSPHRASE }}
        run: |
          set -o pipefail
          mkdir -p data
          RUN_ID=$(gh api "repos/$GITHUB_REPOSITORY/actions/artifacts?name=dart-db&per_page=100" \
            --jq '[.artifacts[] | select(.expired | not)] | sort_by(.created_at) | last | .workflow_run.id // empty')
          if [ -n "$RUN_ID" ]; then
            gh run download "$RUN_ID" -n dart-db -D data
            # 암호화하기 전(2026-12-24 이전)에 올린 artifact 는 data.db 가 그대로 들어 있다
            if [ -f data/data.db.gpg ]; then
              printf '%s' "$DB_PASSPHRASE" | gpg --batch --yes --quiet --pinentry-mode loopback \
                --passphrase-fd 0 --output data/data.db.tmp --decrypt data/data.db.gpg
              mv data/data.db.tmp data/data.db
              rm data/data.db.gpg
            fi
            echo "이전 실행($RUN_ID)의 data.db 를 이어서 씁니다."
          else
            echo "보관된 data.db 가 없어 새로 시작합니다."
          fi

      - name: 수집 실행
        env:
          DART_API_KEY: ${{ secrets.DART_API_KEY }}
          KRX_ID: ${{ secrets.KRX_ID }}
          KRX_PW: ${{ secrets.KRX_PW }}
          COMMAND: ${{ inputs.command }}
          ARGS: ${{ inputs.args }}
        run: |
          set -o pipefail
          mkdir -p data/processed/dart_review
          python -u collect_dart.py "$COMMAND" $ARGS 2>&1 | tee "data/processed/dart_review/last_${COMMAND}.txt"

      - name: 원자료 DB 암호화
        if: always()
        env:
          DB_PASSPHRASE: ${{ secrets.DB_PASSPHRASE }}
        run: |
          set -o pipefail
          [ -f data/data.db ] || { echo "보관할 data.db 가 없습니다."; exit 0; }
          printf '%s' "$DB_PASSPHRASE" | gpg --batch --yes --quiet --pinentry-mode loopback \
            --passphrase-fd 0 --cipher-algo AES256 --output data/data.db.gpg.tmp --symmetric data/data.db
          mv data/data.db.gpg.tmp data/data.db.gpg

      - name: 원자료 DB 보관 (암호화한 artifact)
        if: always()
        uses: actions/upload-artifact@v7
        with:
          name: dart-db
          path: data/data.db.gpg
          retention-days: 90
          if-no-files-found: ignore

      - name: 비밀값 노출 검사
        env:
          DART_API_KEY: ${{ secrets.DART_API_KEY }}
          KRX_ID: ${{ secrets.KRX_ID }}
          KRX_PW: ${{ secrets.KRX_PW }}
          DB_PASSPHRASE: ${{ secrets.DB_PASSPHRASE }}
        run: |
          for v in "$DART_API_KEY" "$KRX_ID" "$KRX_PW" "$DB_PASSPHRASE"; do
            [ -z "$v" ] && continue
            if grep -rqF -- "$v" data/processed; then
              echo "커밋할 파일에 비밀값이 들어 있어 중단합니다."; exit 1
            fi
          done

      - name: 결과 커밋
        env:
          COMMAND: ${{ inputs.command }}
        run: |
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git add data/processed/
          if git diff --cached --quiet; then
            echo "변경 없음 — 커밋하지 않습니다."
          else
            git commit -m "DART 수집: $COMMAND (GitHub Actions)"
            git pull --rebase origin "$GITHUB_REF_NAME"
            git push
          fi
```

설계 메모 (보고서에 옮길 필요 없음)
- 입력값은 `run:` 안에 `${{ }}` 로 직접 넣지 않고 환경변수로 넘긴다. `args` 는 여러 단어로 나뉘어야 해서 따옴표 없이 쓰므로, 앞 단계에서 쓸 수 있는 문자를 제한한다.
- `이전 원자료 DB 내려받기`: 이름이 `dart-db` 인 만료되지 않은 artifact 중 가장 최근 것을 고른다. 실패한 실행의 artifact 도 대상이다 (중간까지 받은 자료를 잃지 않기 위해). 90일 동안 실행이 없으면 만료되어 처음부터 다시 수집한다.
- `원자료 DB 보관` 은 `if: always()` — 수집이 오류(예: 호출 한도 `020`)로 멈춰도 그때까지 받은 자료를 남긴다.
- `tee` 로 남기는 실행 출력은 Actions 로그와 달리 비밀값이 자동으로 가려지지 않는다. 그래서 커밋 전에 비밀값이 파일에 있는지 검사한다.
- 실행 시간이 길어 그 사이 작업 브랜치에 다른 커밋이 생길 수 있으므로 푸시 전에 `pull --rebase` 한다.
- `upload-artifact@v7` 은 2026-11-21 기획 단계에서 `action.yml` 이 `node24` 임을 확인했다 (v4·v5 는 node20).
- `timeout-minutes: 150` 은 안전장치다. 오래 걸리는 `fs` 는 스크립트가 `--max-minutes`(기본 120) 안에서 스스로 멈추고 정상 종료해야 한다 (아래 명령행).

## 사용자가 정한 설계 (2026-11-18)
| 항목 | 결정 | 의미 |
|---|---|---|
| 대상 범위 | A2 | KOSPI 상장사, 금융업 제외 |
| 연도 | B1 | 2015–2025 사업보고서 |
| 재무제표 | C1 | 연결재무제표(CFS). 없는 (기업, 연도)는 개별재무제표(OFS)로 보완 (2026-12-25 결정) |
| 이자비용 | D3 | 손익계산서 '이자비용' 우선, 없으면 현금흐름표 '이자의 지급' |
| 한계기업 정의 | E2 | 이자보상배율 < 1 이 3년 연속 (→ 분석 단계 `analysis/firm_risk.py` 에서 계산) |
| 생존편향 | 폐지 기업 포함 | 2015–2025 사이 KOSPI 상장폐지 기업도 표본에 넣는다 |
| 폐지 기업 출처 | S2 + S1 | pykrx 연말 KOSPI 종목 목록으로 표본을 만들고, KRX KIND 상장폐지 현황으로 대조 |
| 연도별 포함 기준 | R1 | t년 12월 마지막 거래일에 KOSPI 상장이면 t년 표본 |

표본 정의(보고서에 이 문장 그대로 사용): **"t년 말 유가증권시장에 상장된 비금융 국내 기업의 t년 연결재무제표(없으면 개별재무제표)"** — 연도마다 구성이 다른 불균형 패널.

이 스크립트는 **수집과 계정 추출까지만** 한다. 이자보상배율·한계기업 판정·금리 시나리오는 분석 단계에서 한다.

## 열린 질문 (해당 단계에서 사용자 확인)
1. **C1 의 표본 손실**: 종속회사가 없는 기업은 연결재무제표가 없어 `fs_div=CFS` 가 '데이터 없음'이 된다.
   C1 대로 수집하고 빠진 기업 수를 연도별로 보고한다. 처리 방법은 사용자가 다시 정한다.
   → 2026-12-25 결정: 연결재무제표가 없는 1,189건은 개별재무제표로 보완한다. 어느 쪽 자료인지 표시하고, 분석 단계에서 연결재무제표만 쓴 결과와 비교한다.
2. **특수 종목**: 리츠, 외국기업(DR), 선박투자회사·인프라펀드 등이 KOSPI 종목에 섞일 수 있다. 개수와 목록을 보고하고 제외 여부는 사용자가 정한다.
   → 2026-12-24 결정: 리츠·선박투자회사 제외. 외국기업은 우선 두고 5단계에서 재무제표 통화를 확인한 뒤 다시 정한다.
   → 2026-12-25 결정: 외국기업 3곳(종목코드가 9로 시작)도 제외. 일부 연도를 달러로 보고한 아남전자·두산밥캣은 국내 기업이라 제외 대상이 아니다.

## 처리 흐름
### 1단계 · 연도별 KOSPI 구성 (S2, pykrx)
- 2015–2025 각 연도의 12월 마지막 거래일을 구한다 (KOSPI 지수 일별 데이터의 마지막 날짜 사용, 날짜를 하드코딩하지 말 것).
- `pykrx.stock.get_market_ticker_list(<그날>, market="KOSPI")` 와 `get_market_ticker_name` 으로 종목코드·이름 → `krx_kospi_members`.
- 우선주 등 보통주가 아닌 종목은 3단계 매핑에서 걸러진다. 걸러진 개수를 보고한다.
- **KRX 로그인 필요**: pykrx 최신 README 에 따르면 KRX 로그인이 필요한 API 는 환경변수 `KRX_ID`, `KRX_PW` 가 있어야 한다.
  Actions 에서는 Secrets 가 환경변수로 들어온다. `.env` 로 실행할 때는 `pykrx` 를 import 하기 **전에** 두 값을 `os.environ` 에 넣는다.
  비밀번호이므로 출력·로그·예외 메시지·파일에 절대 나오지 않게 한다.
- **먼저 동작 확인**: Actions 에서 `members --years 2015` 로 1개 연도만 시험하고 종목 수를 보고한다.
  막히면(빈 결과, 로그인 실패, 해외 IP 차단 등) 즉시 멈추고 보고한다. 우회 방법은 사용자와 정한다.
- `pykrx` 는 Actions 가 설치할 수 있도록 **처음부터** `requirements.txt` 에 넣는다. 버전은 코드 작성 시 설치한 실제 버전으로 `==` 고정. 이유: "과거 시점의 KOSPI 상장 종목 목록(생존편향 방지)". 시험에서 막혀 다른 방법으로 바꾸면 그때 뺀다.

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
- 2026-12-24 사용자 결정(02-10) 반영:
  - 지주회사 코드(649·64992·64999)는 회사명에 "금융지주"가 있을 때만 제외하고, 나머지 비금융 지주회사는 표본에 둔다.
  - 회사명에 "부동산투자회사"(리츠)나 "선박투자회사"가 있으면 제외하고 `dart_review/corps_excluded_special.csv` 에 남긴다.
  - 종목코드가 9로 시작하는 외국기업도 제외하고 같은 파일에 남긴다(2026-12-25 결정). `fs` 도 기업 목록을 읽을 때 같은 규칙으로 거른다.
- 폐지 기업도 `company.json` 이 업종을 돌려주는지 확인하고, 안 주면 보고.

### 5단계 · 재무제표 원자료
- R1 에 따라 **`krx_kospi_members` 에 t년이 있는 (기업, t)만** 요청한다.
- `fnlttSinglAcntAll` — `corp_code`, `bsns_year=t`, `reprt_code=11011`(사업보고서), `fs_div=CFS` → `dart_fs_raw`.
- `CFS` 가 `013`(데이터 없음)인 (기업, t)만 같은 실행에서 이어서 `fs_div=OFS` 로 요청한다(2026-12-25 결정). 목록과 개별재무제표 유무는 `dart_review/fs_no_cfs.csv` 에 남긴다.
- 2026-12-24 사용자 결정 반영: 자본변동표(`SCE`)는 저장하지 않고, 통화(`currency`)와 접수번호(`rcept_no`)는 보고서마다 하나이므로 `dart_fetch_log` 에 남긴다.
- 일시 오류는 `dart_fetch_log` 에 `ERR` 로 적고 넘어가 다음 실행에서 다시 요청한다. 5건 연속 실패하면 0이 아닌 종료 코드로 멈춘다.
- 1건 응답이 평균 8.53초로 느려 최대 4건씩 동시에 요청한다(2026-12-24 사용자 결정). 저장은 한 곳에서 차례로 하고, 멈출 때는 새 요청만 끊고 보낸 요청의 결과는 저장한다.
- 결산월이 12월이 아닌 기업은 개수만 보고한다 (처리는 분석 단계에서).

### 6단계 · 계정 추출
- `dart_fs_raw` → `dart_firm_year` (아래 매핑). 연결·개별 중 어느 쪽에서 뽑았는지 `fs_div` 에 남긴다.
- P2 결정: 분석에 쓰는 결과는 `data/processed/` 에 CSV 로도 내보내 커밋한다 —
  `dart_firm_year.csv`, `kospi_members.csv`, `kind_delisted_grouped.csv`, `dart_corp.csv`. 원자료(`dart_fs_raw`)는 DB 에만 둔다 (DB 는 artifact).

### 확인용 출력 (`data/processed/dart_review/`, 커밋)
Gemini 와 사용자가 Actions 로그를 보지 않고 판단할 수 있도록, 사람이 확인할 표는 이 폴더에 CSV 로 쓴다. 예:
`crosscheck_mismatch.csv`(한쪽에만 있는 종목), `delist_reason_rules.csv`(사유 문자열 → 분류 초안), `special_stocks.csv`(리츠·DR 등 후보),
`corp_map_fail.csv`(매핑 실패), `fs_progress.csv`(연도별 연결·개별·둘 다 없음·오류·남은 건수), `dump_<corp_code>_<year>.csv`(계정 매핑 확인용),
`account_candidates.csv`(후보 계정 이름·태그별 보고서 수), `account_missing.csv`(영업이익이나 이자를 찾지 못한 보고서), `extract_review.csv`(추출한 뒤 확인할 계정 줄).
각 명령의 화면 출력은 워크플로가 `last_<명령>.txt` 로 남긴다.

## 계정 매핑 (먼저 확인하고 확정)
`account_id`(XBRL 태그)로 찾고, 없으면 `account_nm` 으로 찾는다. **아래 태그·이름은 후보이므로 확정 전에 검증한다.**
- 대표 기업 5곳(제조·지주·서비스, **폐지 기업 1곳 포함**) × 2개 연도의 `dart_fs_raw` 를 덤프해
  실제 `sj_div`, `account_id`, `account_nm` 을 사용자에게 보여주고 매핑 표를 확정한다.
- 2026-12-25 결정: 대표 기업은 삼성전자·LG·대한항공·쌍방울(폐지)·영진약품(개별재무제표만), 연도는 2016·2024.
  5곳만으로는 다른 기업의 계정 이름을 놓칠 수 있어, `dump` 가 재무제표를 받은 보고서 전체에서 후보 계정이 몇 건에 있는지도 센다.
- 연결·개별재무제표가 둘 다 없는 19건은 채우지 않고 비워 둔다(2026-12-25 결정).

| 변수 | 재무제표 | 후보 |
|---|---|---|
| op_income 영업이익 | IS/CIS | `dart_OperatingIncomeLoss`, '영업이익(손실)' |
| interest_expense 이자비용 | IS/CIS (본문 또는 금융원가 하위) | '이자비용' |
| interest_paid 이자의 지급 | CF | 'InterestPaid…' 계열 태그, '이자의 지급', '이자지급' |
| borrowings 차입금 | BS | 단기차입금 + 장기차입금 + 유동성장기부채 + 사채(+유동성사채) |

- 이자비용 찾는 순서 (D3 를 2026-12-25 에 보완, 사용자 결정): 금액이 0보다 큰 첫 번째를 `interest_used` 로 쓰고 출처를 `interest_source` 에 남긴다.
  1. `IS` 손익계산서 이자비용
  2. `CF_ADJ` 현금흐름표 조정 항목의 이자비용 (비용으로 잡은 금액)
  3. `CF_PAID` 현금흐름표 이자의 지급 (현금으로 낸 금액, 절댓값)
  - 못 찾으면 `NONE` 이고 금액은 비워 둔다. 모두 0으로 적혀 있으면 0이다.
- 빼는 계정: 신종자본증권 이자, 금융업 부문 이자, 자산 취득 관련 이자, 이름과 태그가 맞지 않는 계정, 따로 적힌 리스 이자(2026-12-25 사용자 결정).
- 이자의 지급이 여러 줄이면 합친다(같은 금액이 반복되면 한 번만). 투자활동으로 분류된 이자는 다른 이자 지급 줄이 있으면 뺀다.
- 영업이익은 `dart_OperatingIncomeLoss` 태그가 붙은 줄을 먼저 쓴다. 계속·중단영업이익은 쓰지 않는다.
- 금액이 여러 개인 보고서와 이름이 '영업손실'인데 금액이 양수인 보고서는 `extract_review.csv` 에 남겨 확인한다.
- 원문 오류 정정 (2026-12-25 사용자 결정): 원문에서 줄 이름이나 부호가 잘못된 값은 `data/processed/dart_corrections.csv`(정정표)로 고친다. 원래 값, 고친 값, 접수번호, 근거, 추정 여부(`estimated`)를 적는다. 추출한 값이 정정표의 원래 값과 다르면 고치지 않고 경고한다. 새 정정은 원문을 확인하고 사용자 승인을 받은 뒤 더한다.
- 원문 오류 점검: `extract` 가 전체 보고서를 살펴 의심되는 것을 `dart_review/extract_checks.csv` 에 남긴다. 점검은 값을 바꾸지 않는다. `changes_result` 는 이자보상배율 1 미만 판정이 바뀔 수 있는지다.
  - 이자·배당 수취가 음수 (OpenDART 는 이자의 지급을 보통 양수로 주고, 이름과 돈의 방향이 반대일 때 음수로 준다)
  - 이자가 없거나 0인데 차입·발행이 음수
  - 이자가 금융비용의 3배보다 크거나 1%보다 작음
  - 영업이익과 '매출총이익 - 판관비'(없으면 '영업수익 - 영업비용')의 부호가 다름
- 차입금(`borrowings`) 규칙 (2026-12-25 사용자 결정): 재무상태표에서 차입금·사채 줄을 더한다. 리스부채와 신종자본증권은 넣지 않는다. 유동화채무처럼 이름만 다른 빚은 넣는다.
  - `DEBT` 차입금·사채 줄. 줄은 있는데 금액이 빈칸이면 0
  - `FIN_LIAB` 차입금·사채 줄이 하나도 없을 때만 '금융부채' 줄을 쓴다(기타·파생금융부채는 쓰지 않음)
  - `ZERO` 줄이 없고 이자도 없거나 0이면 차입금을 0으로 둔다
  - `EST` 줄이 없는데 이자가 있으면 `이자 ÷ 그해 중앙값 이자율`로 어림한다. 중앙값 이자율은 차입금과 이자가 모두 있는 보고서의 `이자 ÷ 연말 차입금` 중앙값이다. 사채는 어림하지 않고 비워 둔다
    - 상한: 차입금이 섞여 있을 수 있는 줄(이름에 금융부채·채무가 있는 줄)의 합을 넘지 않게 한다. 리스·파생·보증·비금융·급여·계약 부채와 매입채무만 적힌 줄은 뺀다. 그런 줄이 없으면 추정 차입금은 0이다
  - `NOTE` 재무상태표로는 나눌 수 없어 주석에서 확인한 금액. 정정표에 원래 값을 빈칸으로 두고 적는다. `bonds` 는 비워 둔다
  - `NONE` 재무제표가 없음
  - 차입금이 0이고 이자를 찾지 못한 보고서는 이자를 0으로 두고 `interest_source` 를 `NO_DEBT` 로 적는다
  - 합계와 세부 항목이 함께 적혀 있으면 합계만 쓴다. 할인발행차금·전환권조정 같은 조정 줄까지 더해 합계와 원 단위로 같은지 본다
  - 합계와 세부가 겹치지 않으면 조정 줄은 반영하지 않는다(액면 금액을 씀)
  - `bonds` 는 사채만 적힌 줄의 합, `debt_mixed` 는 차입금과 사채가 한 줄에 섞인 보고서인지다(사채를 뺀 비교용)
  - 확인할 보고서는 `dart_review/borrowings_review.csv` 에 남긴다
- 금융업 항목(예수부채, 금융업 채권·부채, 보험계약부채, 대출채권 등)이 있는 보고서를 `dart_review/financial_items.csv` 에 남긴다. 분석 단계에서 금융 자회사 이자가 섞인 보고서를 뺄 때 쓴다. 이 단계에서는 값을 바꾸지 않는다
  - 원문이나 OpenDART 값이 잘못된 차입금은 정정표에서 `variable` 을 `borrowings`·`bonds` 로 적어 고친다. 추정하기 전에 적용한다
- 금액 문자열은 쉼표 제거 후 정수 변환, 괄호·'-' 음수 처리. 단위는 원.

## SQLite 스키마 (`data/data.db`, Actions artifact `dart-db` 로 보관)
```
krx_kospi_members (year, ref_date, stock_code, name, PRIMARY KEY (year, stock_code))
kind_delisted     (stock_code, name, delist_date, reason, reason_group, PRIMARY KEY (stock_code, delist_date))
dart_corp         (corp_code PK, corp_name, stock_code, corp_cls, induty_code, fetched_at)
dart_fs_raw       (corp_code, bsns_year, fs_div, sj_div, account_id, account_nm, thstrm_amount, ord,
                   PRIMARY KEY (corp_code, bsns_year, fs_div, sj_div, account_id, account_nm, ord))
dart_fetch_log    (corp_code, bsns_year, fs_div, status, message, fetched_at, rcept_no, currency,
                   elapsed_sec, retries,
                   PRIMARY KEY (corp_code, bsns_year, fs_div))
dart_firm_year    (corp_code, year, fs_div, currency, op_income, interest_expense, interest_expense_cf,
                   interest_paid, interest_used, interest_source, borrowings, bonds, debt_mixed,
                   borrowings_source, PRIMARY KEY (corp_code, year))
```

## API 운영 규칙
- 키는 환경변수(Actions Secrets) `DART_API_KEY`, 없으면 `.env`. 오류 메시지·로그에서 키를 `***` 로 가린다 (`collect_ecos.py` 와 같은 버그를 만들지 말 것).
- 응답 `status`: `000` 정상, `013` 데이터 없음(로그에 기록하고 넘어감), `020` 호출 한도 초과(즉시 중단하고 안내).
- **재개 가능**: `dart_fetch_log` 에 이미 `000`/`013` 으로 기록된 (기업, 연도)는 건너뛴다.
- 호출 간 짧은 대기(예: 0.1–0.2초). 실행 전에 예상 호출 수(`company.json` 기업 수 + 재무제표 기업-연도 수)를 출력하고,
  하루 한도(20,000건)를 넘으면 나눠 실행하도록 안내한다.
- **시간 상한**: `fs` 는 `--max-minutes`(기본 120)를 넘기 전에 새 요청을 멈추고, 받은 데까지 저장한 뒤 남은 건수를 출력하고 **정상 종료**한다. 다시 실행하면 이어서 받는다.
- `020`(한도 초과)이면 그때까지 저장하고 **0이 아닌 종료 코드**로 끝낸다 (이 경우 워크플로는 커밋하지 않지만 DB 는 artifact 로 남는다).

## 명령행
```
python collect_dart.py members                 # 1단계: 연도별 KOSPI 구성 → krx_kospi_members
python collect_dart.py crosscheck              # 2단계: KIND 폐지 목록 대조 (inputs/kind_delisted.xls 사용)
python collect_dart.py corps                   # 3·4단계: 매핑 + 업종 필터 → dart_corp
python collect_dart.py fs                      # 5단계: 재무제표 원자료 → dart_fs_raw (재개 가능)
python collect_dart.py dump                    # 계정 매핑 확인용: 대표 기업 5곳×2개 연도 + 전체 집계
python collect_dart.py dump <corp_code> <year> # 보고서 1건만 출력
python collect_dart.py extract                 # 6단계: dart_fs_raw → dart_firm_year
```
공통 옵션 (Actions 의 "추가 인자" 칸에 넣는다)
- `--years 2015` 또는 `--years 2015-2017` — 연도 제한 (기본 2015–2025). `members`, `fs` 에서 사용
- `--limit N` — 앞의 N개 기업만 (시험 실행용). `corps`, `fs` 에서 사용
- `--max-minutes M` — `fs` 시간 상한 (기본 120)

## 검증 (결과는 숫자로 보고, DEVLOG 에 기록)
- 연도별 기업 수 흐름: KOSPI 종목 → 보통주 매핑 성공 → 금융 제외 → 연결 또는 개별재무제표 있음 → 영업이익·이자 둘 다 있음
- 폐지 기업: 연도별 이탈 수, KIND 와 일치/불일치 수, 사유 분류별 개수
- 연도별 `interest_source` 비율 (IS / CF_ADJ / CF_PAID / NO_DEBT / NONE)
- 대조: 기업 3곳(폐지 기업 1곳 포함)의 영업이익·이자비용을 DART 웹사이트 사업보고서와 사용자가 직접 대조 (스크립트는 대조용 표만 출력)

## 진행 순서 (보고서 02-N)
- **02-1 (Gemini)**: 코드 전에 3~5줄 제안 → `docs/reports/02-1_plan.md` → 사용자 확인. `collect_dart.py` 의 함수 구성, 키 읽기 순서, `--max-minutes` 처리 방법, 키 없이 할 수 있는 확인 방법을 적는다.
- **02-2 (Gemini)**: 워크플로 파일(위 YAML 그대로) + 공통 부분(키 읽기, DB, 옵션, 키 가리기) + `members` 구현. `requirements.txt` 에 `pykrx` 고정. 키 없이 실행했을 때 키 이름만 말하고 멈추는지 보고.
- **02-3 (Claude)**: 워크플로 파일을 main 에 병합 (실행 버튼은 main 에 파일이 있어야 나타난다). 사용자 확인 후.
- **02-4 (사용자)**: Secrets 에 `DART_API_KEY`, `KRX_ID`, `KRX_PW` 등록 → Actions 에서 `members`, 추가 인자 `--years 2015` 실행 → 실행 시간(분) 메모.
- **02-5 (Gemini)**: `kospi_members.csv`, `last_members.txt` 로 1단계 동작 확인 보고. 이후 2~6단계도 같은 흐름(구현 → 사용자 실행 → 보고)으로 한 단계씩, 보고서 번호를 이어서 붙인다.

## 완료 기준
- [ ] 1단계 pykrx 동작 확인 결과 보고 후 진행
- [ ] 폐지 사유 분류 규칙, 계정 매핑 표, 특수 종목 처리 — 사용자 확정
- [ ] 6개 명령 동작, 중단 후 재실행 시 이어서 수집
- [ ] 검증 수치 보고
- [ ] 단계별 작은 커밋, 한국어 한 줄 메시지
