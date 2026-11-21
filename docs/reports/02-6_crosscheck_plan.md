# 02-6 · 2단계 `crosscheck` (KIND 파일 형식 확인 및 대조·분류 계획 제안)
- 날짜: 2026-11-21
- 담당: Gemini
- 커밋: (기준 커밋 da42065 위에서 작성)

## 한 일
- `git pull` 로 최신 `claude/gifted-turing-2ir62z` 브랜치를 받고 `docs/tasks/02_collect_dart_spec.md` 의 2단계(`crosscheck`) 요구사항을 확인했다.
- 지시서 절차에 따라 `inputs/kind_delisted.xls` 의 앞부분 바이트, 인코딩, 행 수, 열 이름, 결측, `종목코드` 6자리 유지 여부, 고유 `폐지사유` 12종과 실제 기업 예시를 코드로 확인했다.
- 코드 및 `requirements.txt` 수정 전에 구현 계획(5줄), `lxml` vs 표준 라이브러리 파싱 선택지, 폐지 사유 12종 → 3분류(`부실` / `합병·지주전환` / `자진·기타`) 규칙 초안 표를 정리해 사용자 확인을 기다린다.

## 실행 명령
### 1) 최신화 및 `inputs/kind_delisted.xls` 바이트·인코딩·`lxml` 환경 확인
```bash
git pull && git log -n 3 --oneline && python -c "
from pathlib import Path
import importlib.metadata as m
p = Path('inputs/kind_delisted.xls')
raw = p.read_bytes()
print('file size (bytes):', len(raw))
print('head 300 bytes:', raw[:300])
print('is OLE2 xls magic (D0CF11E0):', raw.startswith(b'\xd0\xcf\x11\xe0'))
print('is ZIP xlsx magic (504B0304):', raw.startswith(b'PK\x03\x04'))
for enc in ('utf-8', 'euc-kr', 'cp949'):
    try:
        txt = raw.decode(enc)
        print(f'decode {enc}: OK (len={len(txt)})')
    except UnicodeDecodeError as e:
        print(f'decode {enc}: FAIL ({e})')
print('lxml version:', m.version('lxml'), 'location:', __import__('lxml').__file__)
"
```

### 2) `pd.read_html(..., converters={'종목코드': str})` 표 구조 및 고유 `폐지사유` 집계
```bash
python -c "
from pathlib import Path
import pandas as pd

p = Path('inputs/kind_delisted.xls')
tables = pd.read_html(p, encoding='euc-kr', converters={'종목코드': str})
print('read_html tables count:', len(tables))
df = tables[0]
print('shape:', df.shape)
print('columns:', list(df.columns))
print('null counts:', df.isna().sum().to_dict())
df['종목코드'] = df['종목코드'].astype(str).str.strip()
print('종목코드 lengths:', df['종목코드'].str.len().value_counts().to_dict())
print('종목코드 leading-zero sample:', df[df['종목코드'].str.startswith('0')]['종목코드'].head(5).tolist())
print('폐지일자 min/max:', df['폐지일자'].min(), df['폐지일자'].max())
print('duplicate (종목코드, 폐지일자):', int(df.duplicated(['종목코드', '폐지일자']).sum()))
print('duplicate 종목코드:', int(df.duplicated(['종목코드']).sum()))
print('\n=== 앞 5행 ===')
print(df.head(5).to_string(index=False))
print('\n=== 폐지사유 고유값 및 건수 ===')
vc = df['폐지사유'].fillna('(결측)').value_counts()
for reason, cnt in vc.items():
    print(f'  [{cnt:2d}] {reason}')
print('고유 폐지사유 개수:', len(vc))
"
```

### 3) 해석 주의가 필요한 폐지사유별 실제 종목 목록 확인
```bash
python -c "
import pandas as pd
df = pd.read_html('inputs/kind_delisted.xls', encoding='euc-kr', converters={'종목코드': str})[0]
df['종목코드'] = df['종목코드'].astype(str).str.strip()
for reason in ['해산 사유 발생', '존속기간 만료', '기업의 계속성, 경영의 투명성 및 기타 공익과 투자자 보호 등을 종합적으로 고려하여 상장폐지 기준에 해당한다고 결정', 'SPAC 상장예비심사청구서 미제출 등', '시가총액 미달', '매출액 미달 2년 계속']:
    sub = df[df['폐지사유'] == reason]
    print(f'=== {reason} ({len(sub)}건) ===')
    for _, r in sub.iterrows():
        print(f'  {r[\"폐지일자\"]} | {r[\"종목코드\"]} | {r[\"회사명\"]}')
"
```

## 출력
### 1) 바이트·인코딩·`lxml` 환경 확인
```text
From https://github.com/Miibaru/Rate-Ripple
   a747c32..da42065  claude/gifted-turing-2ir62z -> origin/claude/gifted-turing-2ir62z
Updating a747c32..da42065
Fast-forward
 docs/DEVLOG.md | 8 +++++++-
 1 file changed, 7 insertions(+), 1 deletion(-)
da42065 02-5 members 전체 연도 결과·검산 기록
a747c32 02-5 1단계 members(2015-2025) Actions 수집 결과 확인 보고서 추가
9e9cdef DART 수집: members (GitHub Actions)
file size (bytes): 32097
head 300 bytes: b'\r\n\r\n\r\n\r\n\r\n\r\n\r\n<html>\r\n<head>\r\n<meta http-equiv="Content-Type" content="text/html; charset=EUC-KR" />\r\n<title>\xbb\xf3\xc0\xe5\xc6\xf3\xc1\xf6\xc7\xf6\xc8\xb2(EXCEL)</title>\r\n</head>\r\n<body>\r\n\t<table cellpadding="0" cellspacing="1" class="bbs_tb" border=1>\r\n\t\t\t\r\n\t<col width="5%" />\r\n\t<col width="20%" />\r\n\t<col width="10%" />\r\n\t<col wid'
is OLE2 xls magic (D0CF11E0): False
is ZIP xlsx magic (504B0304): False
decode utf-8: FAIL ('utf-8' codec can't decode byte 0xbb in position 109: invalid start byte)
decode euc-kr: OK (len=30234)
decode cp949: OK (len=30234)
lxml version: 4.9.2 location: /usr/lib/python3/dist-packages/lxml/__init__.py
```

### 2) 표 구조 및 고유 `폐지사유` 집계
```text
read_html tables count: 1
shape: (113, 6)
columns: ['번호', '회사명', '종목코드', '폐지일자', '폐지사유', '비고']
null counts: {'번호': 0, '회사명': 0, '종목코드': 0, '폐지일자': 0, '폐지사유': 0, '비고': 113}
종목코드 lengths: {6: 113}
종목코드 leading-zero sample: ['010620', '006390', '091090', '005390', '010420']
폐지일자 min/max: 2015-01-07 2025-12-15
duplicate (종목코드, 폐지일자): 0
duplicate 종목코드: 0

=== 앞 5행 ===
 번호     회사명   종목코드       폐지일자                                                             폐지사유  비고
113  HD현대미포 010620 2025-12-15                                                         해산 사유 발생 NaN
112     쌍방울 102280 2025-11-28 기업의 계속성, 경영의 투명성 및 기타 공익과 투자자 보호 등을 종합적으로 고려하여 상장폐지 기준에 해당한다고 결정 NaN
111 한일현대시멘트 006390 2025-11-21                                                         해산 사유 발생 NaN
110   세원이앤씨 091090 2025-10-27                                                  감사의견 의견거절 2년 계속 NaN
109    신성통상 005390 2025-09-30                                                      신청에 의한 상장폐지 NaN

=== 폐지사유 고유값 및 건수 ===
  [30] 해산 사유 발생
  [25] 지주회사(최대주주등)의 완전자회사화 등
  [21] 신청에 의한 상장폐지
  [ 8] 감사의견 의견거절
  [ 7] 존속기간 만료
  [ 6] 감사의견 의견거절 2년 계속
  [ 5] 기업의 계속성, 경영의 투명성 및 기타 공익과 투자자 보호 등을 종합적으로 고려하여 상장폐지 기준에 해당한다고 결정
  [ 5] 자본전액잠식
  [ 3] 감사의견 부적정
  [ 1] SPAC 상장예비심사청구서 미제출 등
  [ 1] 시가총액 미달
  [ 1] 매출액 미달 2년 계속
고유 폐지사유 개수: 12
```

### 3) 해석 주의가 필요한 폐지사유별 실제 종목 목록
```text
=== 해산 사유 발생 (30건) ===
  2025-12-15 | 010620 | HD현대미포
  2025-11-21 | 006390 | 한일현대시멘트
  2025-04-01 | 168490 | 한국패러랠
  2024-10-08 | 282690 | 동아타이어
  2023-02-02 | 096300 | 베트남개발1
  2022-07-20 | 002270 | 롯데푸드
  2022-01-18 | 101060 | SBS미디어홀딩스
  2021-04-16 | 005190 | 동성화학
  2020-12-18 | 152330 | 코리아오토글라스
  2020-07-21 | 004200 | 고려개발
  2020-07-13 | 002300 | 한국제지
  2019-06-26 | 079660 | 사조해표
  2019-05-07 | 140890 | 트러스제7호
  2018-12-19 | 004130 | 대덕GDS
  2017-08-25 | 005620 | 대성합동지주
  2017-03-15 | 007190 | 한솔아트원제지
  2017-03-07 | 117930 | 한진해운
  2017-01-20 | 037620 | 미래에셋증권
  2017-01-17 | 068870 | LG생명과학
  2017-01-02 | 104110 | 신성이엔지
  2017-01-02 | 104120 | 신성에프에이
  2016-05-17 | 008900 | 티이씨코
  2016-03-15 | 025850 | 한화화인케미칼
  2016-01-21 | 003940 | 삼양제넥스
  2015-09-15 | 000830 | 삼성물산
  2015-08-17 | 003600 | SK
  2015-07-15 | 010520 | 현대하이스코
  2015-01-20 | 016420 | NH농협증권
  2015-01-16 | 090540 | 코크렙8호
  2015-01-16 | 003640 | 유니온스틸
=== 존속기간 만료 (7건) ===
  2020-07-01 | 099350 | 하나니켈2호
  2020-07-01 | 099340 | 하나니켈1호
  2020-06-23 | 083370 | 동북아12호선박투자
  2020-05-04 | 083380 | 동북아13호선박투자
  2017-07-31 | 083620 | 아시아퍼시픽15호
  2015-01-20 | 081210 | 아시아4호
  2015-01-08 | 081940 | 아시아9호
=== 기업의 계속성, 경영의 투명성 및 기타 공익과 투자자 보호 등을 종합적으로 고려하여 상장폐지 기준에 해당한다고 결정 (5건) ===
  2025-11-28 | 102280 | 쌍방울
  2025-09-11 | 093230 | 이아이디
  2025-05-27 | 012600 | 청호ICT
  2017-07-05 | 004740 | 보루네오가구
  2015-09-16 | 138440 | 이코리아리츠
=== SPAC 상장예비심사청구서 미제출 등 (1건) ===
  2024-01-02 | 380440 | 엔에이치스팩19호
=== 시가총액 미달 (1건) ===
  2015-11-05 | 950010 | 평산차업
=== 매출액 미달 2년 계속 (1건) ===
  2015-10-16 | 121550 | 코크렙15호
```

## 결과 정리
### 1) `inputs/kind_delisted.xls` 형식 확인 결과
- **형식**: 확장자만 `.xls` 인 **HTML 표** (`<html>...<meta charset=EUC-KR>...<table class="bbs_tb">`, OLE2/ZIP 매직 바이트 모두 `False`, 크기 32,097바이트).
- **인코딩**: `utf-8` 디코딩 실패, `euc-kr`(및 `cp949`) 정상 디코딩.
- **규모·열**: **113행 × 6열** (`번호`, `회사명`, `종목코드`, `폐지일자`, `폐지사유`, `비고`). `비고` 는 전 행 결측(113), 나머지 5열 결측 0건.
- **종목코드·기간**: `pd.read_html(..., converters={"종목코드": str})` 로 113행 모두 6자리 문자열(`010620` 등 앞자리 `0` 보존), 중복 0건, 폐지일자 `2015-01-07 ~ 2025-12-15`, 고유 폐지사유 12종.
- **패키지 참고**: 현재 VM 에는 시스템 패키지 `/usr/lib/python3/dist-packages/lxml` (`4.9.2`)가 설치되어 있으나 `requirements.txt` 에는 없으므로, GitHub Actions 에서 `pd.read_html(..., flavor="lxml")` 을 쓰려면 `lxml` 을 설치·고정 추가해야 함.

### 2) `crosscheck` 구현 계획 제안 (5줄)
1. **KIND 파일 읽기 (`read_kind_delisted`)**: `inputs/kind_delisted.xls` 의 앞부분 바이트를 확인해 HTML 표(EUC-KR)로 읽고 `종목코드` 를 6자리 문자열로 정규화합니다(파싱 백엔드는 아래 결정 1 반영).
2. **폐지 사유 분류 및 저장 (`classify_delist_reason`, `save_kind_delisted`)**: 사용자가 확정한 12개 사유 문자열 → 3개 분류(`부실` / `합병·지주전환` / `자진·기타`) 규칙을 적용해 `kind_delisted` 테이블에 저장하고 `data/processed/kind_delisted_grouped.csv` 와 `data/processed/dart_review/delist_reason_rules.csv` 를 출력합니다.
3. **S2 이탈 종목 추출 (`load_kospi_members_for_crosscheck`, `find_s2_exits`)**: DB 의 `krx_kospi_members` (비어 있으면 커밋된 `data/processed/kospi_members.csv` 를 읽어 DB 에 적재)에서 `t`년 말 상장 → `t+1`년 말 부재(`2015→2016` ~ `2024→2025`) 종목을 구합니다.
4. **S2 ↔ KIND 대조 (`crosscheck_delisted`)**: `stock_code` 기준으로 양쪽 일치 수와 한쪽에만 있는 종목 목록(마지막 상장연도·폐지일자·폐지사유·`ends_with_0` 여부 포함)을 `data/processed/dart_review/crosscheck_mismatch.csv` 에 저장하고 연도별·분류별 집계표를 출력합니다.
5. **실행 및 검증 (`02-7`)**: `crosscheck` 는 API 키가 불필요하므로 로컬에서 실행·검증해 보고하고, 원자료 DB(`dart-db` artifact)에도 `kind_delisted` 를 동기화할 수 있도록 GitHub Actions `crosscheck` 실행 안내를 남깁니다.

### 3) 새로 쓰는 라이브러리 설명 (`lxml`)
`lxml` 은 C 기반 XML·HTML 파서(`libxml2`)를 파이썬에 연결한 라이브러리로, `pandas.read_html()` 이 HTML 문서에서 `<table>` 태그를 DataFrame 으로 변환할 때 사용하는 기본 백엔드(`flavor="lxml"`)입니다. 한국거래소 KIND 의 상장폐지현황 `.xls` 파일처럼 겉은 엑셀 확장자지만 속은 EUC-KR HTML 표인 공공 데이터를 `pd.read_html()` 로 안정적으로 읽기 위해 사용하며, GitHub Actions(`ubuntu-latest`)에서도 동일하게 동작하려면 `requirements.txt` 에 버전을 고정해 두어야 합니다.

## 사용자가 결정할 것
아래 3가지 항목을 확인·선택해 주세요.

### 1. HTML 표 파싱 방식 (`lxml` 패키지 추가 여부)
- **(추천) 선택지 A — `pd.read_html(..., encoding="euc-kr", flavor="lxml", converters={"종목코드": str})` 사용 + `requirements.txt` 에 `lxml` 고정 추가**
  - 장점: 지시서 02 명세(`HTML 이면 pd.read_html`, 필요 시 `lxml` 추가) 및 `inputs/README.md` 와 일치하며 코드가 간결함.
  - 단점: `requirements.txt` 에 `lxml` 의존성 1개가 추가됨.
- **선택지 B — 파이썬 표준 라이브러리 `html.parser.HTMLParser` 로 직접 `<table>` 파싱**
  - 장점: `requirements.txt` 에 새 패키지를 추가하지 않아 가장 가벼움.
  - 단점: 지시서의 `pd.read_html` 방식과 다르고 파서 코드가 20~30줄 늘어남.

### 2. 폐지 사유 12종 → 3분류(`부실` / `합병·지주전환` / `자진·기타`) 규칙 확정

| 폐지사유 원문 | 건수 | 분류 초안 | 비고 / 실제 종목 예시 |
|---|---:|---|---|
| 감사의견 의견거절 | 8 | `부실` | 외부감사 의견거절 |
| 감사의견 의견거절 2년 계속 | 6 | `부실` | 세원이앤씨 등 |
| 기업의 계속성, 경영의 투명성 및 기타 공익과 투자자 보호 등을 종합적으로 고려하여 상장폐지 기준에 해당한다고 결정 | 5 | `부실` | 쌍방울, 이아이디, 청호ICT, 보루네오가구, 이코리아리츠 (실질심사 퇴출) |
| 자본전액잠식 | 5 | `부실` | 자본전액잠식 |
| 감사의견 부적정 | 3 | `부실` | 외부감사 부적정 |
| 시가총액 미달 | 1 | `부실` | 평산차업 (형식적 상폐 요건 미달) |
| 매출액 미달 2년 계속 | 1 | `부실` | 코크렙15호 (형식적 상폐 요건 미달, 리츠) |
| 해산 사유 발생 | 30 | `합병·지주전환` | 대다수 합병 해산(HD현대미포·롯데푸드·삼성물산 등)이나 **한진해운(117930, 파산)** 및 펀드/리츠 4건 포함 |
| 지주회사(최대주주등)의 완전자회사화 등 | 25 | `합병·지주전환` | 지주전환·포괄적 주식교환 등 |
| 신청에 의한 상장폐지 | 21 | `자진·기타` | 신성통상 등 자진 상장폐지 |
| 존속기간 만료 | 7 | `자진·기타` | 하나니켈1·2호, 동북아12·13호선박투자, 아시아4·9호·아시아퍼시픽15호 (전부 선박·자원 펀드) |
| SPAC 상장예비심사청구서 미제출 등 | 1 | `자진·기타` | 엔에이치스팩19호 |

*(초안 합계: `부실` 29건 / `합병·지주전환` 55건 / `자진·기타` 29건 = 총 113건)*

- 위 12개 매핑 중 바꿀 항목이 있는지 확인해 주세요.
- 특히 **`해산 사유 발생` (30건)** 처리 방식:
  - **(추천) 선택지 A — 사유 문자열만으로 일괄 분류(`해산 사유 발생` → `합병·지주전환`)하고, 한진해운(117930) 등 파산·펀드 혼재는 보고서 한계·주석에 명시**: 규칙이 100% 일관·재현 가능하며 임의 개입이 없음.
  - **선택지 B — 문자열 규칙 + 종목코드 예외표(예: `117930` 한진해운 → `부실`) 적용**: 대표적 파산 사례를 경제학적으로 정확히 반영할 수 있으나, 30건 전수 확인 없이 일부만 예외를 두면 분류 기준 일관성을 따로 설명해야 함.

### 3. S2 이탈 종목 대조 대상 범위
- **(추천) 선택지 A — `krx_kospi_members` 전체(우선주 포함)로 대조하되 `crosscheck_mismatch.csv` 에 `ends_with_0`(보통주 코드 여부) 열을 추가**
  - 장점: 원자료에서 임의 사전 필터링 없이 전체 불일치를 투명하게 보고하며, 우선주 이탈과 보통주 이탈을 열 하나로 바로 구분 가능.
  - 단점: 불일치 파일에 우선주 이탈 행이 함께 표시됨.
- **선택지 B — `stock_code` 끝자리가 `'0'` 인 종목만 S2 이탈 대상으로 대조**
  - 장점: 불일치 표가 간결함.
  - 단점: 3단계 DART 매핑 전에 코드 끝자리 휴리스틱을 선적용함.

## 문제 / 이상한 점
- `pandas.read_html()` 은 `dtype=` 인자를 받지 않고 `converters={'종목코드': str}` 를 사용해야 함(사전 확인 완료).
- `해산 사유 발생`(30건)에 합병 외에 파산(`117930 한진해운`)과 펀드/리츠 해산(`한국패러랠`, `베트남개발1`, `트러스제7호`, `코크렙8호`)이 섞여 있어 위 결정 2에 명시함.
