# 06-2 · 대시보드 화면 1 구현·실행 및 캡처 (`app/app.py`, `app/screen_transmission.py`)
- 날짜: 2026-11-21
- 담당: Gemini
- 커밋: (기준 커밋 67893a2 위에서 작성)

## 한 일
- `streamlit` (`1.67.0`) 을 사용자 공간에 설치하고 `requirements.txt` 에 `streamlit==1.67.0` 으로 이유와 함께 고정 추가했다.
- 사용자 선택(모두 선택지 A)에 따라 아래 파일을 작성·수정했다:
  - `analysis/plot_transmission.py`: 기존 `load_plot_data()`, `plot_cumulative()`, `main()` 동작은 변경하지 않고 `load_rate_series()`, `plot_rate_series()` 만 추가 (`python analysis/plot_transmission.py` 재실행으로 기존 그림 파일 변경 없음 확인).
  - `app/screen_transmission.py`: `@st.cache_data` 로 커밋된 CSV 3개(`ecos_monthly.csv`, `transmission_coefs.csv`, `transmission_timing.csv`)만 읽고 핵심 수치 카드 4개, 누적 전달률 그림(`plot_cumulative`), 원자료 금리 시계열 그림(`plot_rate_series`), 각 출처·기간 캡션과 맺음 한 줄을 렌더링.
  - `app/app.py`: 저장소 루트(`ROOT`)와 `app/`(`APP_DIR`)를 `sys.path` 에 추가하고 앱 제목 `rate-ripple` 및 화면 1 진입점을 구성.
- `python -m streamlit run app/app.py --server.headless true` 로 서버를 띄워 오류 없이 렌더링됨을 확인하고, 환경에 설치된 `/usr/bin/chromium` 으로 전체 화면을 캡처해 `docs/figures/app_screen1.png` 로 저장했다.

## 실행 명령
### 1) Streamlit 버전 확인, `AppTest` 검증 및 CSV 직접 대조
```bash
python -m streamlit --version && python -c "
import pandas as pd
from streamlit.testing.v1 import AppTest

at = AppTest.from_file('app/app.py').run(timeout=30)
print('AppTest exceptions:', at.exception)
print('AppTest errors:', at.error)
print('AppTest warnings:', at.warning)
print('AppTest metrics:', [(m.label, m.value, m.help) for m in at.metric])
print('AppTest captions:', [c.value for c in at.caption])

c = pd.read_csv('data/processed/transmission_coefs.csv')
t = pd.read_csv('data/processed/transmission_timing.csv')
e = pd.read_csv('data/processed/ecos_monthly.csv')
c_sub = c[(c['spec']=='main') & (c['K']==12) & (c['hac_lags']==4)]
t_sub = t[(t['spec']=='main') & (t['K']==12) & (t['hac_lags']==4)].iloc[0]
b0 = float(c_sub.loc[c_sub['k']==0, 'cum'].iloc[0])
b1 = float(c_sub.loc[c_sub['k']==1, 'cum'].iloc[0])
b12 = float(c_sub.loc[c_sub['k']==12, 'cum'].iloc[0])
b12_se = float(c_sub.loc[c_sub['k']==12, 'cum_se'].iloc[0])
k90 = int(t_sub['k_90'])
print(f'CSV B_0={b0:.10f}, B_1={b1:.10f}, B_12={b12:.10f}, B_12_CI=[{b12-1.96*b12_se:.10f}, {b12+1.96*b12_se:.10f}], k_90={k90}')
eb = e.dropna(subset=['base_rate'])['date']
el = e.dropna(subset=['loan_rate_avg'])['date']
print(f'ECOS base_rate: {eb.iloc[0]} ~ {eb.iloc[-1]} ({len(eb)}개월)')
print(f'ECOS loan_rate_avg: {el.iloc[0]} ~ {el.iloc[-1]} ({len(el)}개월)')
" && python analysis/plot_transmission.py >/dev/null && git status --short docs/figures/transmission_cumulative.png
```

### 2) 헤드리스 Streamlit 서버 실행 및 Chromium 전체 화면 캡처
```bash
python -m streamlit run app/app.py --server.headless true --server.port 8501 --server.address 127.0.0.1
# (로컬 127.0.0.1:8501/_stcore/health 확인 후 /usr/bin/chromium --headless=new 로 전체 페이지 렌더링 완료 시점 캡처 → docs/figures/app_screen1.png)
```

## 출력
### 1) Streamlit 버전, `AppTest` 및 CSV 직접 대조
```text
Streamlit, version 1.67.0
2026-11-21 00:38:23.434 WARNING streamlit.runtime.scriptrunner_utils.script_run_context: Thread 'MainThread': missing ScriptRunContext! This warning can be ignored when running in bare mode.
AppTest exceptions: ElementList()
AppTest errors: ElementList()
AppTest warnings: ElementList()
AppTest metrics: [('같은 달 반응 B_0', '0.44%p', ''), ('1개월 누적 B_1', '0.78%p', ''), ('12개월 누적 B_12', '0.68%p', '95% 신뢰구간 (B_12 ± 1.96·cum_se): 0.38 ~ 0.99 (기준금리 1%p 당 %p)'), ('최종값의 90% 도달', '1개월', '')]
AppTest captions: ['단위: 기준금리 1%p 당 %p (주 결과 2009-04 ~ 2026-09, K=12, HAC 시차 4) · 출처: data/processed/transmission_coefs.csv, data/processed/transmission_timing.csv (analysis/transmission.py)', '기준금리 1%p 변화 후 k개월까지의 누적 전달률 B_k. 실선은 주 결과(2009-04 ~ 2026-09, K=12), 음영은 그 95% 신뢰구간(HAC 시차 4, B_k ± 1.96·누적 표준오차), 회색 점선은 금융위기 포함 점검(2008-10 ~ 2026-09, K=6), 가는 점선은 완전 전달(B_k = 1)이다. 출처: data/processed/transmission_coefs.csv (analysis/transmission.py) → analysis/plot_transmission.py 의 plot_cumulative()', '자료 기간: 한국은행 기준금리 2008-03 ~ 2026-10 (224개월), 예금은행 신규 대출금리(대출평균) 2008-03 ~ 2026-09 (223개월). 출처: data/processed/ecos_monthly.csv (collect_ecos.py) → analysis/plot_transmission.py 의 plot_rate_series()', '해석과 한계(내생성, 표본 기간, 구조변화)는 보고서 docs/report.md 2.4~2.5 절 참고']
CSV B_0=0.4371592990, B_1=0.7754246786, B_12=0.6845358838, B_12_CI=[0.3834266593, 0.9856451084], k_90=1
ECOS base_rate: 2008-03 ~ 2026-10 (224개월)
ECOS loan_rate_avg: 2008-03 ~ 2026-09 (223개월)
```

### 2) 헤드리스 Streamlit 서버 실행 로그 및 캡처 결과
```text
render ready: {'hasEnd': True, 'loaded': 2, 'totalImgs': 2, 'h': 1800}
saved screenshot: docs/figures/app_screen1.png 536114 bytes
=== streamlit log ===

Collecting usage statistics. To deactivate, set browser.gatherUsageStats to false.

2026-11-21 00:37:50.590 Uvicorn server started on 127.0.0.1:8501

  You can now view your Streamlit app in your browser.

  URL: http://127.0.0.1:8501

  Stopping...
```

### 3) 커밋·푸시 후 최종 상태 확인
```bash
git status
```
```text
On branch claude/gifted-turing-2ir62z
Your branch is up to date with 'origin/claude/gifted-turing-2ir62z'.

nothing to commit, working tree clean
```

## 결과 정리
- **Streamlit 버전**: `1.67.0` (`requirements.txt` 에 `streamlit==1.67.0` 고정 추가)
- **화면 캡처 파일**: `docs/figures/app_screen1.png` (`536,114 bytes`, `/usr/bin/chromium` 헤드리스 전체 페이지 캡처, 이미지 2개 및 한글 텍스트 정상 렌더링 확인)
- **핵심 수치 카드 4개 vs CSV 직접 읽기 대조표** (`main`, `K=12`, `hac_lags=4`):

| 항목 | 화면 표시 값 | CSV 직접 읽기 (반올림 전) | 출처 파일·열 |
| --- | --- | --- | --- |
| 같은 달 반응 `B_0` | `0.44%p` | `0.4371592990` | `transmission_coefs.csv` (`k=0`, `cum`) |
| 1개월 누적 `B_1` | `0.78%p` | `0.7754246786` | `transmission_coefs.csv` (`k=1`, `cum`) |
| 12개월 누적 `B_12` | `0.68%p` | `0.6845358838` | `transmission_coefs.csv` (`k=12`, `cum`) |
| `B_12` 95% 신뢰구간 (`help`) | `0.38 ~ 0.99` | `0.3834266593 ~ 0.9856451084` | `transmission_coefs.csv` (`k=12`, `cum ± 1.96·cum_se`) |
| 최종값의 90% 도달 | `1개월` | `1` | `transmission_timing.csv` (`k_90`) |

- **원자료 시계열 캡션 자료 기간** (`data/processed/ecos_monthly.csv`):
  - 한국은행 기준금리 (`base_rate`): `2008-03 ~ 2026-10` (`224`개월)
  - 예금은행 신규 대출금리(대출평균) (`loan_rate_avg`): `2008-03 ~ 2026-09` (`223`개월)
- **기존 스크립트 불변 확인**: `python analysis/plot_transmission.py` 재실행 후 `docs/figures/transmission_cumulative.png` 변경 없음.

## 사용자가 결정할 것
- 없음 (`docs/figures/app_screen1.png` 시각 확인 후 다음 지시서 진행)

## 문제 / 이상한 점
- `pip install --user` 시 `streamlit` 실행 파일이 `/home/antigravity/.local/bin` 에 설치되어 기본 `PATH` 에 없으므로 `python -m streamlit run app/app.py` 로 실행했다.
- `pip install` 과정에서 환경 기본 설치 패키지 `fastapi 0.92.0` 과 `starlette 1.10.0` 간 버전 불일치 경고가 출력되었으나, 본 저장소는 `fastapi` 를 사용하지 않으며 Streamlit 구동과 `AppTest` 모두 오류 없이 완료되었다.
- 첫 서버 구동 시도에서 `app/app.py` 가 `from app.screen_transmission import ...` 를 호출할 때 `app/app.py` 모듈 이름이 `app` 패키지를 가려 `ModuleNotFoundError: 'app' is not a package` 가 발생했다. `app/app.py` 에서 `ROOT` 와 `APP_DIR` 를 `sys.path` 에 추가한 뒤 `from screen_transmission import render_transmission_screen` 으로 변경해 해결했다.
