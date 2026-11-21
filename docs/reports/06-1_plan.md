# 06-1 · 대시보드 화면 1 (`app/app.py`, `app/screen_transmission.py`) 구현 계획 제안
- 날짜: 2026-11-21
- 담당: Gemini
- 커밋: (기준 커밋 40ea1cb 위에서 작성)

## 한 일
- `git pull` 로 최신 `claude/gifted-turing-2ir62z` 브랜치를 받고 `docs/tasks/06_dashboard_screen1.md` 와 `docs/report.md` 의 그림 1 캡션을 확인했다.
- `streamlit` 현재 설치 여부(`streamlit_installed: False`)와 `app/` 디렉터리 존재 여부를 확인했다(설치 및 코드 작성은 미수행).
- 지시서 `06-1` 요구 항목(3~5줄 제안, 파일 구성, `analysis.plot_transmission` import 방법, 시계열 그림 함수 위치, Streamlit 설명)을 정리해 사용자 확인을 기다린다.

## 실행 명령
### 1) 최신화, `streamlit` 설치 여부 및 `app/` 디렉터리 확인
```bash
git pull && git log -n 5 --oneline
python -c "import importlib.util; print('streamlit_installed:', importlib.util.find_spec('streamlit') is not None)" && ls -la app 2>&1 || true
```

### 2) 커밋·푸시 후 최종 상태 확인
```bash
git status
```

## 출력
### 1) 최신화, `streamlit` 설치 여부 및 `app/` 디렉터리 확인
```text
From https://github.com/Miibaru/Rate-Ripple
   d308def..40ea1cb  claude/gifted-turing-2ir62z -> origin/claude/gifted-turing-2ir62z
Updating d308def..40ea1cb
Fast-forward
 docs/DEVLOG.md                     | 34 +++++++++++++++++++++++++
 docs/report.md                     |  5 +++-
 docs/tasks/06_dashboard_screen1.md | 51 ++++++++++++++++++++++++++++++++++++++
 3 files changed, 89 insertions(+), 1 deletion(-)
 create mode 100644 docs/tasks/06_dashboard_screen1.md
40ea1cb 대시보드 화면 1 지시서 06 추가
df76c7d 보고서 2.2 절에 누적 전달률 그림 1 삽입
3e5d282 05 그림 단계 결과·검산 기록
d308def 05-2 보고서에 푸시 후 최종 git status 출력 추가
89b904e 05-2 시차별 누적 전달률 그림 생성 스크립트, PNG 및 보고서 추가
streamlit_installed: False
ls: cannot access 'app': No such file or directory
```

### 2) 커밋·푸시 후 최종 상태 확인
```text
On branch claude/gifted-turing-2ir62z
Your branch is up to date with 'origin/claude/gifted-turing-2ir62z'.

nothing to commit, working tree clean
```

## 결과 정리
### 1) 구현 계획 제안 (5줄)
1. **진입점·화면 분리**: `app/app.py` 에 앱 제목(`rate-ripple`)과 추후 화면 2·3을 연결할 화면 목록 구조를 두고, 화면 1 렌더링은 `app/screen_transmission.py` 의 `render_transmission_screen()` 으로 분리합니다.
2. **CSV 전용 데이터 로딩**: 회귀를 재실행하지 않고 `data/processed/` 아래 CSV 3개(`ecos_monthly.csv`, `transmission_coefs.csv`, `transmission_timing.csv`)만 읽으며, 모든 화면 수치는 CSV 에서 코드로 계산·표시합니다.
3. **핵심 수치 카드 4개**: `main`, `K=12`, 관행식 HAC 시차(`min(hac_lags)=4`) 행에서 `B_0`, `B_1`, `B_12`(도움말에 95% 신뢰구간 `B_12 ± 1.96·cum_se`), `k_90`(`"N개월"`)을 `st.metric` 으로 소수 둘째 자리("기준금리 1%p 당 %p")로 표시하고 출처 캡션을 붙입니다.
4. **그림 2개 표시**: 누적 전달률 그림은 `analysis/plot_transmission.py` 의 `load_plot_data()` → `plot_cumulative(..., out_path=None)` 을 `st.pyplot` 으로 재사용하고, 원자료 시계열(`base_rate`, `loan_rate_avg`, 각 시리즈 자기 결측만 제외)은 05 그림과 같은 글꼴·크기 설정으로 그려 각 그림 아래 캡션(출처 및 자료 기간)을 붙입니다.
5. **맺음 및 검증 (`06-2`)**: 하단에 보고서 2.4~2.5 절 안내 `st.caption` 을 두고, 승인 후 `streamlit` 설치·`requirements.txt` 버전 고정 및 `streamlit run app/app.py --server.headless true` 구동·CSV 대조 검증을 수행합니다.

### 2) 현재 설치 여부
- `streamlit`: 미설치 (`streamlit_installed: False`) — 승인 후 `06-2` 에서 설치하고 실제 버전을 `requirements.txt` 에 `==` 고정 추가 예정.
- `app/` 디렉터리: 아직 없음.

### 3) Streamlit 설명 (한 문단)
Streamlit은 HTML·CSS·JavaScript 를 따로 작성하지 않고 순수 파이썬 스크립트만으로 데이터 분석용 웹 대시보드를 구성하는 프레임워크입니다. 사용자가 화면을 열거나 위젯을 조작할 때마다 스크립트 전체가 위에서 아래로 다시 실행(rerun)되는 방식으로 동작하므로, 매 실행마다 CSV 파일을 디스크에서 반복해 읽지 않도록 `@st.cache_data` 데코레이터로 데이터 로딩 함수의 반환값을 메모리에 캐싱할 수 있습니다. 화면 1은 현재 인터랙티브 위젯이 없고 CSV 3개의 크기도 작지만, 추후 화면 2·3(상장사 재무 데이터)이 추가될 때를 대비해 CSV 읽기 함수에 `@st.cache_data` 를 적용해 두는 편이 일관적이고 효율적입니다.

## 사용자가 결정할 것
아래 4가지 설계 항목을 확인·선택해 주세요.

1. **파일 구성**
   - **(추천) 기본안 (`app/app.py` + `app/screen_transmission.py`)**: `app/app.py` 가 진입점·앱 제목(`rate-ripple`)·화면 호출을 담당하고, 화면 1은 `app/screen_transmission.py` 에 작성. 나중에 화면 2·3이 생기면 `app/app.py` 에서 화면 전환(사이드바 등)만 붙이면 됨.
   - **대안 (Streamlit 멀티페이지 `app/pages/1_transmission.py`)**: `pages/` 폴더 규칙으로 메뉴가 자동 생성되지만, 파일마다 `sys.path` 보정과 공통 설정을 반복해야 하고 화면 1 하나뿐인 현재 단계에서는 사이드바 항목이 불필요하게 생김.

2. **`streamlit run app/app.py` 실행 시 `analysis.plot_transmission` import 방법**
   - **(추천) 선택지 A — `app/app.py` 상단에서 저장소 루트를 `sys.path` 에 추가 (`ROOT = Path(__file__).resolve().parent.parent`)**:
     - 장점: 환경변수 없이 `streamlit run app/app.py` 만 실행해도 로컬(Linux/macOS/Windows)과 추후 배포 환경 모두에서 동일하게 동작.
     - 단점: 진입점 상단에 2~3줄의 `sys.path` 보정 코드가 들어감.
   - **선택지 B — 실행 시 `PYTHONPATH=. streamlit run app/app.py` 지정**:
     - 장점: 코드 안에 `sys.path` 조작이 없음.
     - 단점: 실행할 때마다 `PYTHONPATH=.` 를 붙여야 하며, OS 별 명령 형식이 다르고 배포 환경에서 누락 시 `ModuleNotFoundError` 발생 위험.
   - **선택지 C — `pyproject.toml` 작성 후 `pip install -e .`**:
     - 장점: 표준 패키징 방식으로 어디서든 import 가능.
     - 단점: 현재 저장소 규모 대비 설정 파일과 편집 설치 단계가 늘어남.

3. **원자료 시계열 그림 함수 배치 위치**
   - **(추천) 선택지 A — `analysis/plot_transmission.py` 에 `load_rate_series()`, `plot_rate_series()` 추가** (기존 `load_plot_data()`, `plot_cumulative()`, `main()` 동작은 변경하지 않음):
     - 장점: 05 그림과 동일한 한글 글꼴(`_configure_korean_font`)·크기(`8×4.5`, `dpi=200`)·스타일 규칙을 한 곳에서 유지하고, 대시보드 파일은 화면 배치에만 집중 가능. 추후 보고서 PNG 저장에도 재사용 가능.
     - 단점: 기존 파일 `analysis/plot_transmission.py` 에 함수가 추가됨(기존 동작 불변 확인 필요).
   - **선택지 B — `app/screen_transmission.py` 안에 직접 작성**:
     - 장점: `analysis/plot_transmission.py` 를 전혀 수정하지 않음.
     - 단점: 글꼴 설정 로직이 중복되거나 내부 함수를 외부에서 불러야 하며, 차트 코드와 UI 코드가 섞임.

4. **`@st.cache_data` 사용 여부**
   - **(추천) 선택지 A — CSV 읽기 함수에 `@st.cache_data` 적용**: Streamlit 의 rerun 구조에서 불필요한 디스크 I/O 를 방지하고 화면 2·3 확장 시 일관된 패턴 유지.
   - **선택지 B — 적용하지 않음**: 현재 CSV 크기가 작아 체감 차이는 없고 코드가 한 줄 더 단순함.

## 문제 / 이상한 점
- 없음
