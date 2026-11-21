# 02-2 · 워크플로·공통 기반·`members` 구현 (중단 보고: `pykrx` ↔ `pandas` 버전 충돌)
- 날짜: 2026-11-21
- 담당: Gemini
- 커밋: (기준 커밋 5d826f9 위에서 작성)

## 한 일
- 사용자 승인(`02-1`, 모두 선택지 A)을 받아 `02-2` 구현을 위해 `pykrx` 를 설치하고 기존 고정 패키지와의 의존성·내부 로그인 동작을 확인했다.
- 설치 결과 **2가지 중요한 문제**를 확인해 코드·워크플로·`requirements.txt` 를 임의로 바꾸지 않고 중단·보고한다:
  1. 최신 `pykrx==1.2.9` 가 `pandas<3.0,>=2.2.0` 을 요구해 기존 `requirements.txt` 의 `pandas==3.1.1` 과 `pip` 의존성 충돌(`ResolutionImpossible`)이 발생한다.
  2. `pykrx==1.2.9` 내부(`pykrx/website/comm/auth.py` 189행)가 로그인 시도 시 `print(f"  로그인 ID: {login_id}")` 로 `KRX_ID` 를 표준출력에 그대로 찍는다(워크플로의 `tee` + `비밀값 노출 검사` 단계에 걸려 커밋이 무조건 실패함 → `collect_dart.py` 에서 `pykrx` 의 stdout/stderr 를 가로채 마스킹해야 함).
- `pandas==2.3.3` 환경에서 기존 분석 ①(`analysis/transmission.py`)과 대시보드 화면 1(`app/app.py`)이 이상 없이 재현되는지 사전 확인해 선택지별 장단점과 함께 보고한다.

## 실행 명령
### 1) `pykrx` 설치 및 버전 확인
```bash
pip install --user --break-system-packages pykrx && python -c "import pykrx, pandas, requests, statsmodels, matplotlib, streamlit; print('pykrx:', pykrx.__version__, 'pandas:', pandas.__version__, 'requests:', requests.__version__, 'statsmodels:', statsmodels.__version__, 'matplotlib:', matplotlib.__version__, 'streamlit:', streamlit.__version__)"
```

### 2) `pandas==3.1.1` + `pykrx==1.2.9` 동시 설치 가능 여부 (`--dry-run`) 및 패키지별 `pandas` 조건 확인
```bash
pip install --user --break-system-packages --dry-run pandas==3.1.1 pykrx==1.2.9 2>&1 || true
python -c "
import importlib.metadata as m
for pkg in ('pykrx', 'pandas', 'requests', 'statsmodels', 'matplotlib', 'streamlit'):
    reqs = [r for r in (m.requires(pkg) or []) if 'pandas' in r.lower() and 'extra ==' not in r]
    print(f'{pkg} ({m.version(pkg)}): pandas reqs = {reqs}')
"
```

### 3) `pykrx/website/comm/auth.py` 로그인 출력 확인
```bash
python -c "
import pykrx, pathlib
p = pathlib.Path(pykrx.__file__).parent / 'website' / 'comm' / 'auth.py'
lines = p.read_text(encoding='utf-8').splitlines()
for i in range(170, len(lines)):
    print(f'{i+1}: {lines[i]}')
"
```

### 4) `pandas==2.3.3` 에서 기존 분석 ① 및 화면 1 호환성 확인
```bash
python -c "
import pandas as pd, statsmodels.api as sm, matplotlib, streamlit
from streamlit.testing.v1 import AppTest
print('versions:', pd.__version__, sm.__version__, matplotlib.__version__, streamlit.__version__)
at = AppTest.from_file('app/app.py').run(timeout=30)
print('AppTest exception:', len(at.exception), 'error:', len(at.error), 'warning:', len(at.warning))
for m in at.metric:
    print('  metric:', m.label, '=', m.value)
" && python -c "
import analysis.transmission as tr, pandas as pd
df = tr.load_series()
lagged = tr.make_lagged(df, 12, sample_start='2009-04')
res = tr.fit_dl(lagged, 12, 4)
cum = tr.cumulative(res, 12)
saved = pd.read_csv('data/processed/transmission_coefs.csv')
saved_m = saved[(saved['spec']=='main') & (saved['K']==12) & (saved['hac_lags']==4)].sort_values('k').reset_index(drop=True)
print('max beta diff vs saved CSV:', (cum['beta'] - saved_m['beta']).abs().max())
print('max cum_se diff vs saved CSV:', (cum['cum_se'] - saved_m['cum_se']).abs().max())
"
```

## 출력
### 1) `pykrx` 설치 및 버전 확인
```text
Collecting pykrx
  Downloading pykrx-1.2.9-py3-none-any.whl (2.2 MB)
     ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 2.2/2.2 MB 55.3 MB/s eta 0:00:00
Requirement already satisfied: requests>=2.32.0 in /home/antigravity/.local/lib/python3.11/site-packages (from pykrx) (2.34.2)
Collecting pandas<3.0,>=2.2.0
  Downloading pandas-2.3.3-cp311-cp311-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl (12.8 MB)
     ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 12.8/12.8 MB 42.6 MB/s eta 0:00:00
Requirement already satisfied: numpy>=2.0 in /home/antigravity/.local/lib/python3.11/site-packages (from pykrx) (2.4.6)
Collecting deprecated>=1.2.14
  Downloading deprecated-1.3.1-py2.py3-none-any.whl (11 kB)
Collecting multipledispatch>=1.0.0
  Downloading multipledispatch-1.0.0-py3-none-any.whl (12 kB)
Requirement already satisfied: matplotlib>=3.8.0 in /home/antigravity/.local/lib/python3.11/site-packages (from pykrx) (3.11.2)
...
Installing collected packages: pytz, multipledispatch, deprecated, pandas, pykrx
  Attempting uninstall: pandas
    Found existing installation: pandas 3.1.1
    Uninstalling pandas-3.1.1:
      Successfully uninstalled pandas-3.1.1
Successfully installed deprecated-1.3.1 multipledispatch-1.0.0 pandas-2.3.3 pykrx-1.2.9 pytz-2026.6
KRX 로그인 실패: KRX_ID 또는 KRX_PW 환경 변수가 설정되지 않았습니다.
pykrx: 1.2.9 pandas: 2.3.3 requests: 2.34.2 statsmodels: 0.15.0 matplotlib: 3.11.2 streamlit: 1.67.0
```

### 2) `pandas==3.1.1` + `pykrx==1.2.9` 동시 설치 가능 여부 (`--dry-run`) 및 패키지별 `pandas` 조건 확인
```text
Collecting pandas==3.1.1
  Using cached pandas-3.1.1-cp311-cp311-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl (12.4 MB)
Requirement already satisfied: pykrx==1.2.9 in /home/antigravity/.local/lib/python3.11/site-packages (1.2.9)
Requirement already satisfied: numpy>=2.0.2 in /home/antigravity/.local/lib/python3.11/site-packages (from pandas==3.1.1) (2.4.6)
Requirement already satisfied: python-dateutil>=2.9.0 in /home/antigravity/.local/lib/python3.11/site-packages (from pandas==3.1.1) (4.0.0)
Requirement already satisfied: requests>=2.32.0 in /home/antigravity/.local/lib/python3.11/site-packages (from pykrx==1.2.9) (2.34.2)
INFO: pip is looking at multiple versions of <Python from Requires-Python> to determine which version is compatible with other requirements. This could take a while.
INFO: pip is looking at multiple versions of pandas to determine which version is compatible with other requirements. This could take a while.
ERROR: Cannot install pandas==3.1.1 and pykrx==1.2.9 because these package versions have conflicting dependencies.

The conflict is caused by:
    The user requested pandas==3.1.1
    pykrx 1.2.9 depends on pandas<3.0 and >=2.2.0

To fix this you could try to:
1. loosen the range of package versions you've specified
2. remove package versions to allow pip attempt to solve the dependency conflict

ERROR: ResolutionImpossible: for help visit https://pip.pypa.io/en/latest/topics/dependency-resolution/#dealing-with-dependency-conflicts

pykrx (1.2.9): pandas reqs = ['pandas<3.0,>=2.2.0']
pandas (2.3.3): pandas reqs = []
requests (2.34.2): pandas reqs = []
statsmodels (0.15.0): pandas reqs = ['pandas!=2.1.0,>=1.4']
matplotlib (3.11.2): pandas reqs = []
streamlit (1.67.0): pandas reqs = ['pandas<4,>=1.5.3']
```

### 3) `pykrx/website/comm/auth.py` 로그인 출력 확인 (발췌)
```text
184:     if not (login_id and login_pw):
185:         print("KRX 로그인 실패: KRX_ID 또는 KRX_PW 환경 변수가 설정되지 않았습니다.")
186:         return None
187: 
188:     print("KRX 로그인 시도...")
189:     print(f"  로그인 ID: {login_id}")
190: 
191:     krxs = KRXSession()
192:     success = krxs.refresh(login_id, login_pw)
```

### 4) `pandas==2.3.3` 에서 기존 분석 ① 및 화면 1 호환성 확인
```text
2026-11-21 02:01:57.916 WARNING streamlit.runtime.scriptrunner_utils.script_run_context: Thread 'MainThread': missing ScriptRunContext! This warning can be ignored when running in bare mode.
versions: 2.3.3 0.15.0 3.11.2 1.67.0
AppTest exception: 0 error: 0 warning: 0
  metric: 같은 달 반응 B_0 (기준금리 1%p 당) = 0.44%p
  metric: 1개월 누적 B_1 (기준금리 1%p 당) = 0.78%p
  metric: 12개월 누적 B_12 (기준금리 1%p 당) = 0.68%p
  metric: 최종값의 90% 도달 = 1개월
max beta diff vs saved CSV: 8.326672684688674e-17
max cum_se diff vs saved CSV: 8.326672684688674e-17
```

## 결과 정리
- `pykrx==1.2.9` 는 `pandas<3.0,>=2.2.0` 을 요구하므로, 현재 `requirements.txt` 의 `pandas==3.1.1` 과 함께 적으면 GitHub Actions `pip install -r requirements.txt` 단계가 `ResolutionImpossible` 로 즉시 실패한다.
- 반면 `pandas==2.3.3` 에서는 기존 모든 고정 패키지(`requests==2.34.2`, `statsmodels==0.15.0`, `matplotlib==3.11.2`, `streamlit==1.67.0`)와 호환되며, 기존 분석 ① 회귀 결과(저장 CSV 대비 최대 오차 `8.33e-17`)와 화면 1(`AppTest` 예외·오류·경고 0건, 4개 수치 카드 동일) 모두 이상 없이 재현된다.
- 추가로 발견한 `pykrx/website/comm/auth.py` 189행의 `KRX_ID` 표준출력 노출(`print(f"  로그인 ID: {login_id}")`)은 `collect_dart.py` 에서 `pykrx` import 및 호출 구간의 stdout/stderr 를 `contextlib.redirect_stdout`/`redirect_stderr` 로 가로채 `mask_secrets()` 적용 후 출력하는 방식으로 차단할 수 있다(`pykrx` 를 사용하는 선택지 A·B 채택 시 기본 반영 예정).

## 사용자가 결정할 것
`pandas==3.1.1` (기존 사용자 고정 결정 및 `AGENTS.md` 체크리스트 기준)과 `pykrx==1.2.9` (`pandas<3.0`) 사이의 충돌 해결 방법을 선택해 주세요.

1. **(추천) 선택지 A — `requirements.txt` 의 `pandas` 를 `pandas==2.3.3` 으로 변경하고 `pykrx==1.2.9` 를 추가**
   - 장점: `.github/workflows/collect_dart.yml` 을 지시서 원문 그대로 수정 없이 사용할 수 있고(`pip install -r requirements.txt` 단일 파일 유지), 기존 분석 ①·화면 1 및 모든 고정 패키지(`statsmodels`, `matplotlib`, `streamlit`)와 완전히 호환됨(실측 검증 완료).
   - 단점: 기존에 고정했던 `pandas==3.1.1` 에서 `2.3.3` 으로 내려야 하며, `AGENTS.md` 세션 시작 체크리스트의 `3.1.1` 확인 문구도 함께 갱신 필요(Claude 갱신 대상).
2. **선택지 B — `requirements.txt` (`pandas==3.1.1`)는 그대로 두고, DART·KRX 수집 전용 `requirements-dart.txt` (`pandas==2.3.3`, `pykrx==1.2.9`, `requests==2.34.2`)를 별도 분리**
   - 장점: 기존 분석·대시보드 환경(`pandas==3.1.1`)과 `AGENTS.md` 체크리스트를 건드리지 않음.
   - 단점: 지시서 02 의 워크플로 파일(`.github/workflows/collect_dart.yml` 64행 `pip install -r requirements.txt`)을 수정해야 하고, 패키지 목록 파일이 2개로 늘어남.
3. **선택지 C — `pykrx` 를 쓰지 않고 KRX 로그인·KOSPI 구성 종목 조회를 `requests` 로 직접 구현**
   - 장점: `pandas==3.1.1` 과 워크플로 원문을 모두 그대로 유지 가능.
   - 단점: 지시서 02 의 1단계 설계(`pykrx` 사용)에서 벗어나며, KRX 로그인 세션·엔드포인트 변경 대응을 직접 유지보수해야 함.

## 문제 / 이상한 점
- **충돌 1 (중단 사유)**: `pykrx==1.2.9` 의 `pandas<3.0,>=2.2.0` 제약이 기존 `requirements.txt` 의 `pandas==3.1.1` 과 충돌하여 사용자 결정을 기다리며 중단함(저장소 코드·워크플로·`requirements.txt` 는 미변경 상태).
- **주의 2 (사전 발견·대응 가능)**: `pykrx==1.2.9` 가 로그인 시 `KRX_ID` 를 stdout 에 그대로 출력(`auth.py:189`)하므로, `collect_dart.py` 구현 시 `pykrx` 호출부 stdout/stderr 를 반드시 가로채 `mask_secrets()` 처리해야 워크플로의 `비밀값 노출 검사` 통과 및 비밀값 보호가 가능함.

---

## 재실행 2026-11-21 (선택지 A 채택 반영: 워크플로·공통 기반·`members` 구현 완료)
- 날짜: 2026-11-21
- 담당: Gemini
- 커밋: (기준 커밋 82acb3c 위에서 작성)

### 한 일
- 사용자 결정(**선택지 A**: `pandas==2.3.3` 조정 + `pykrx==1.2.9` 고정)에 따라 `requirements.txt` 를 갱신했다.
- 지시서 02 원문 YAML 그대로 `.github/workflows/collect_dart.yml` 을 생성했다(3,593바이트 바이트 단위 일치 확인).
- `collect_dart.py` 에 공통 부분(환경변수 우선 → `.env` 보조 키 읽기 `load_secrets`, 비밀값 마스킹 `mask_secrets`·`run_masked`, 연도 파서 `parse_years`, SQLite 6개 테이블 스키마 `init_db`, 6개 서브커맨드 CLI 파서)과 1단계 `members` (`prepare_krx_credentials`, `get_year_end_trading_day`, `fetch_kospi_members`, `save_kospi_members`, `export_kospi_members_csv`, `cmd_members`)를 구현했다.
- `pykrx` 로그인 출력의 `KRX_ID` 노출을 막기 위해 `pykrx` import 및 모든 호출을 `run_masked()` 로 감싸 stdout/stderr·예외 트레이스백 모두 마스킹했고, 폐지 종목에서 `get_market_ticker_name()` 이 빈 값이나 `DataFrame` 을 돌려줄 경우 기준일 시세 표(`get_market_ticker_and_name`)로 종목명을 보완하도록 처리했다.
- 키 없이 수행 가능한 모든 로컬 검증(`pip install -r requirements.txt`, `py_compile`, `--help`, 키 누락 시 안전 종료, 마스킹 단위 테스트, 6개 테이블 스키마, YAML 바이트 대조)을 완료했다.

### 실행 명령
#### 1) `requirements.txt` 설치 검증 및 문법 검사
```bash
pip install --user --break-system-packages -r requirements.txt && python -m py_compile collect_dart.py && echo "py_compile: OK"
```

#### 2) CLI 도움말, 키 누락 안전 종료, 미구현 명령 종료 확인
```bash
python collect_dart.py --help
echo "--- members --help ---"
python collect_dart.py members --help
echo "--- fs --help ---"
python collect_dart.py fs --help
echo "--- keyless members ---"
env -u KRX_ID -u KRX_PW -u DART_API_KEY python collect_dart.py members --years 2015 ; echo "exit_code=$?"
echo "data.db exists after keyless stop:" $(test -e data/data.db && echo True || echo False)
echo "--- unimplemented crosscheck ---"
python collect_dart.py crosscheck ; echo "exit_code=$?"
```

#### 3) 단위 검증 (`parse_years`, `load_secrets` 우선순위, `run_masked`, 6개 테이블 스키마, 워크플로 YAML 바이트 대조)
```bash
python -c "
import io, os, re, secrets, sqlite3, tempfile, contextlib, traceback
from pathlib import Path
import collect_dart as cd

assert cd.parse_years('2015') == [2015]
assert cd.parse_years('2015-2017') == [2015, 2016, 2017]
print('parse_years: OK', cd.parse_years('2015'), cd.parse_years('2015-2017'))

with tempfile.TemporaryDirectory() as td:
    env_p = Path(td) / '.env'
    env_p.write_text('KRX_ID=from_file_id\nKRX_PW=\"from_file_pw\"\n', encoding='utf-8')
    os.environ['KRX_ID'] = 'from_env_id'
    os.environ.pop('KRX_PW', None)
    got = cd.load_secrets('KRX_ID', 'KRX_PW', env_path=env_p)
    assert got == {'KRX_ID': 'from_env_id', 'KRX_PW': 'from_file_pw'}
    os.environ.pop('KRX_ID', None)
print('load_secrets priority (env > .env): OK')

dummy_id = secrets.token_hex(12)
dummy_pw = secrets.token_hex(12)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    try:
        def _fake_pykrx():
            print(f'  로그인 ID: {dummy_id}')
            raise RuntimeError(f'login failed id={dummy_id} pw={dummy_pw}')
        cd.run_masked(_fake_pykrx, (dummy_id, dummy_pw))
    except cd.DartCollectError:
        tb = traceback.format_exc()
stdout_out = buf.getvalue()
print('stdout_masked:', repr(stdout_out.strip()))
print('secret_in_stdout:', (dummy_id in stdout_out) or (dummy_pw in stdout_out))
print('secret_in_traceback:', (dummy_id in tb) or (dummy_pw in tb))
print('masked_in_traceback:', '***' in tb)

with tempfile.TemporaryDirectory() as td:
    db_p = Path(td) / 'test.db'
    with cd.connect_db(db_p) as con:
        tables = sorted(r[0] for r in con.execute(\"SELECT name FROM sqlite_master WHERE type='table'\").fetchall())
        print('db_tables:', len(tables), tables)
        for t in tables:
            cols = con.execute(f'PRAGMA table_info({t})').fetchall()
            pks = [c[1] for c in sorted((c for c in cols if c[5] > 0), key=lambda x: x[5])]
            print(f'  {t}: cols={len(cols)}, pk={pks}')

spec = Path('docs/tasks/02_collect_dart_spec.md').read_text(encoding='utf-8')
m = re.search(r'\`\`\`yaml\n(.*?)\n\`\`\`', spec, re.S)
spec_yaml = (m.group(1) + '\n').encode('utf-8')
wf_yaml = Path('.github/workflows/collect_dart.yml').read_bytes()
print('workflow_bytes:', len(wf_yaml), 'spec_bytes:', len(spec_yaml), 'exact_match:', wf_yaml == spec_yaml)
"
```

### 출력
#### 1) `requirements.txt` 설치 검증 및 문법 검사 (발췌)
```text
Requirement already satisfied: streamlit==1.67.0 in /home/antigravity/.local/lib/python3.11/site-packages (from -r requirements.txt (line 9)) (1.67.0)
Requirement already satisfied: pykrx==1.2.9 in /home/antigravity/.local/lib/python3.11/site-packages (from -r requirements.txt (line 11)) (1.2.9)
...
py_compile: OK
```

#### 2) CLI 도움말, 키 누락 안전 종료, 미구현 명령 종료 확인
```text
usage: collect_dart.py [-h] {members,crosscheck,corps,fs,dump,extract} ...

DART·KRX 상장사 재무 데이터 수집기 (분석 ②)

positional arguments:
  {members,crosscheck,corps,fs,dump,extract}
    members             1단계: 연도별 KOSPI 구성 → krx_kospi_members
    crosscheck          2단계: KIND 폐지 목록 대조 (inputs/kind_delisted.xls)
    corps               3·4단계: 종목코드 매핑 + 업종 필터 → dart_corp
    fs                  5단계: 재무제표 원자료 → dart_fs_raw (재개 가능)
    dump                계정 매핑 확인용 원자료 출력
    extract             6단계: dart_fs_raw → dart_firm_year

options:
  -h, --help            show this help message and exit
--- members --help ---
usage: collect_dart.py members [-h] [--years YEARS]

options:
  -h, --help     show this help message and exit
  --years YEARS  수집 연도 (예: 2015 또는 2015-2025, 기본 2015-2025)
--- fs --help ---
usage: collect_dart.py fs [-h] [--years YEARS] [--limit LIMIT]
                          [--max-minutes MAX_MINUTES]

options:
  -h, --help            show this help message and exit
  --years YEARS         수집 연도 (예: 2015 또는 2015-2025, 기본 2015-2025)
  --limit LIMIT         앞의 N개 기업만 시험 실행
  --max-minutes MAX_MINUTES
                        실행 시간 상한(분, 기본 120)
--- keyless members ---
필요한 인증키가 없습니다: KRX_ID, KRX_PW. 환경변수(GitHub Actions Secrets) 또는 .env 파일에 설정해 주세요.
exit_code=1
data.db exists after keyless stop: False
--- unimplemented crosscheck ---
'crosscheck' 명령은 아직 구현 전입니다 (다음 단계에서 순차 구현 예정).
exit_code=1
```

#### 3) 단위 검증 출력
```text
parse_years: OK [2015] [2015, 2016, 2017]
load_secrets priority (env > .env): OK
stdout_masked: '로그인 ID: ***'
secret_in_stdout: False
secret_in_traceback: False
masked_in_traceback: True
db_tables: 6 ['dart_corp', 'dart_fetch_log', 'dart_firm_year', 'dart_fs_raw', 'kind_delisted', 'krx_kospi_members']
  dart_corp: cols=6, pk=['corp_code']
  dart_fetch_log: cols=6, pk=['corp_code', 'bsns_year', 'fs_div']
  dart_firm_year: cols=8, pk=['corp_code', 'year']
  dart_fs_raw: cols=8, pk=['corp_code', 'bsns_year', 'fs_div', 'sj_div', 'account_id', 'account_nm', 'ord']
  kind_delisted: cols=5, pk=['stock_code', 'delist_date']
  krx_kospi_members: cols=4, pk=['year', 'stock_code']
workflow_bytes: 3593 spec_bytes: 3593 exact_match: True
```

### 결과 정리
- **파일 변경**: `.github/workflows/collect_dart.yml` (3,593B, 지시서 YAML 바이트 일치), `collect_dart.py` (공통 기반 + `members`), `requirements.txt` (`pandas==2.3.3`, `pykrx==1.2.9`).
- **키 누락 안전성**: 키 없이 `members --years 2015` 실행 시 누락 키 이름(`KRX_ID, KRX_PW`)만 안내하고 `exit_code=1` 로 종료하며, 빈 `data/data.db` 도 만들지 않음.
- **비밀값 마스킹**: `pykrx` 로그인 시 stdout 에 찍히는 `KRX_ID` 와 예외 트레이스백의 비밀값이 모두 `***` 로 치환되고 원문이 남지 않음을 검증(`secret_in_stdout: False`, `secret_in_traceback: False`).
- **다음 단계 안내**:
  - `02-3` (Claude): 사용자 확인 후 `.github/workflows/collect_dart.yml` 이 포함된 작업 브랜치를 `main` 에 병합 (`AGENTS.md` 체크리스트의 `pandas` 확인 버전도 `2.3.3` 으로 함께 갱신 권장).
  - `02-4` (사용자): 저장소 Secrets 에 `DART_API_KEY`, `KRX_ID`, `KRX_PW` 등록 → Actions → `DART 수집` → Run workflow (`claude/gifted-turing-2ir62z`, `members`, `--years 2015`) 실행 및 소요 시간 메모.

### 사용자가 결정할 것
- 없음 (`02-3` main 병합 허가 및 `02-4` Secrets 등록·Actions 시험 실행 진행)

### 문제 / 이상한 점
- 없음 (단, `AGENTS.md` 세션 시작 체크리스트 23행의 `3.1.1` 확인 기준은 `pandas==2.3.3` 조정에 맞춰 Claude 가 함께 갱신해 두어야 다음 새 세션에서 오해가 생기지 않음)
