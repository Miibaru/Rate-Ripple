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
