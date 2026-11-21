# 07-2 · 화면 1 수치 카드 단위 표기 수정 및 확인 (라벨 말줄임 발생으로 중단 보고)
- 날짜: 2026-11-21
- 담당: Gemini
- 커밋: (기준 커밋 3df9168 위에서 작성)

## 한 일
- `app/screen_transmission.py` 의 `render_transmission_screen()` 에서 카드 1~3의 `st.metric` `label` 3줄만 지시서 07 대로 수정했다(그 밖의 코드·값·`help`·캡션·그림·`analysis/` 파일은 미수정).
- `AppTest` 로 수정된 라벨·값·`help` 와 예외·오류·경고 없음을 확인했다.
- `06-2` 와 동일한 방법·크기(`1280×1800`, 2x, `/usr/bin/chromium`)로 `docs/figures/app_screen1.png` 를 재캡처해 육안 확인한 결과, 카드 1~3 라벨이 잘려(`...`) 지시서 규칙에 따라 레이아웃을 임의로 고치지 않고 멈춰 선택지를 보고한다.

## 실행 명령
### 1) `AppTest` 검증 및 diff 확인
```bash
python -c "
from streamlit.testing.v1 import AppTest

at = AppTest.from_file('app/app.py').run(timeout=30)
print('AppTest exceptions:', at.exception)
print('AppTest errors:', at.error)
print('AppTest warnings:', at.warning)
for i, m in enumerate(at.metric, 1):
    print(f'metric {i}: label={m.label!r}, value={m.value!r}, help={m.help!r}')
" && git diff app/screen_transmission.py
```

### 2) 헤드리스 Streamlit 실행 및 Chromium 재캡처
```bash
python -m streamlit run app/app.py --server.headless true --server.port 8501 --server.address 127.0.0.1
# (06-2 와 동일하게 /usr/bin/chromium --headless=new, 1280×1800, 2x 로 docs/figures/app_screen1.png 덮어쓰기)
```

## 출력
### 1) `AppTest` 검증 및 diff 확인
```text
2026-11-21 00:47:26.527 WARNING streamlit.runtime.scriptrunner_utils.script_run_context: Thread 'MainThread': missing ScriptRunContext! This warning can be ignored when running in bare mode.
AppTest exceptions: ElementList()
AppTest errors: ElementList()
AppTest warnings: ElementList()
metric 1: label='같은 달 반응 B_0 (기준금리 1%p 당)', value='0.44%p', help=''
metric 2: label='1개월 누적 B_1 (기준금리 1%p 당)', value='0.78%p', help=''
metric 3: label='12개월 누적 B_12 (기준금리 1%p 당)', value='0.68%p', help='95% 신뢰구간 (B_12 ± 1.96·cum_se): 0.38 ~ 0.99 (기준금리 1%p 당 %p)'
metric 4: label='최종값의 90% 도달', value='1개월', help=''
diff --git a/app/screen_transmission.py b/app/screen_transmission.py
index 5333543..74e8362 100644
--- a/app/screen_transmission.py
+++ b/app/screen_transmission.py
@@ -93,10 +93,10 @@ def render_transmission_screen() -> None:
 
     # 1. 핵심 수치 카드 4개
     col1, col2, col3, col4 = st.columns(4)
-    col1.metric(label="같은 달 반응 B_0", value=f"{m['b0']:.2f}%p")
-    col2.metric(label="1개월 누적 B_1", value=f"{m['b1']:.2f}%p")
+    col1.metric(label="같은 달 반응 B_0 (기준금리 1%p 당)", value=f"{m['b0']:.2f}%p")
+    col2.metric(label="1개월 누적 B_1 (기준금리 1%p 당)", value=f"{m['b1']:.2f}%p")
     col3.metric(
-        label="12개월 누적 B_12",
+        label="12개월 누적 B_12 (기준금리 1%p 당)",
         value=f"{m['b12']:.2f}%p",
         help=(
             f"95% 신뢰구간 (B_12 ± 1.96·cum_se): "
```

### 2) 헤드리스 Streamlit 실행 로그 및 재캡처 결과
```text
render ready: {'hasEnd': True, 'loaded': 2, 'totalImgs': 2, 'h': 1800}
saved screenshot: docs/figures/app_screen1.png 538937 bytes
=== streamlit log ===

Collecting usage statistics. To deactivate, set browser.gatherUsageStats to false.

2026-11-21 00:47:29.223 Uvicorn server started on 127.0.0.1:8501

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
- **바뀌기 전·후 라벨 표** (`app/screen_transmission.py` 의 `render_transmission_screen()`):

| 카드 | 바뀌기 전 라벨 | 바뀐 라벨 | 값 | 화면 렌더링 상태 |
| --- | --- | --- | --- | --- |
| 1 | `같은 달 반응 B_0` | `같은 달 반응 B_0 (기준금리 1%p 당)` | `0.44%p` | 잘림: `같은 달 반응 B_0 (기준금...` |
| 2 | `1개월 누적 B_1` | `1개월 누적 B_1 (기준금리 1%p 당)` | `0.78%p` | 잘림: `1개월 누적 B_1 (기준금리 ...` |
| 3 | `12개월 누적 B_12` | `12개월 누적 B_12 (기준금리 1%p 당)` | `0.68%p` (`help` 유지) | 잘림: `12개월 누적 B_12 (기...` |
| 4 | `최종값의 90% 도달` | `최종값의 90% 도달` (유지) | `1개월` | 정상 표시 |

- **캡처 경로**: `docs/figures/app_screen1.png` (`538,937 bytes`)
- **카드 줄 깨짐 여부 한 줄 확인**: 카드 4개 값 자체는 겹치지 않으나, `st.metric` 의 한 줄 말줄임 처리로 카드 1~3 라벨의 `(기준금리 1%p 당)` 부분이 모두 잘려(`...`) 표시된다.

## 사용자가 결정할 것
라벨 잘림을 해결할 방식을 골라 주세요 (임의로 수정하지 않고 멈춘 상태입니다):

1. **(추천) 선택지 1 — 카드 2행 × 2열 배치 (`st.columns(2)` 두 행)**
   - 장점: 표준 `st.metric` 과 `layout="centered"` 를 그대로 쓰면서(커스텀 CSS 없음) 각 카드 가로 폭이 2배로 넓어져 `(기준금리 1%p 당)` 전체가 한 줄에 잘림 없이 표시됨.
   - 단점: 핵심 수치 카드 영역의 세로 높이가 1행 늘어남.
2. **선택지 2 — 카드 4개 1행 유지 + `st.metric` 의 `delta` 에 단위 병기 (`delta="기준금리 1%p 당"`, `delta_color="off"`)**
   - 장점: 4개 카드 1행 배치를 유지하면서 값 바로 아래에 `"기준금리 1%p 당"` 이 잘림 없이 표시되고, 커스텀 CSS 도 불필요함.
   - 단점: Streamlit `delta` 배지 스타일(회색 칩 형태)이 적용되어 일반 보조 문구보다 다소 강조되어 보일 수 있음.
3. **선택지 3 — 카드 4개 1행 유지 + 커스텀 CSS 로 라벨 두 줄 허용 (`white-space: normal`)**
   - 장점: 1행 배치와 라벨 문자열을 그대로 유지하면서 잘림을 없앨 수 있음.
   - 단점: Streamlit 내부 DOM 속성(`[data-testid="stMetricLabel"]`)에 의존하는 CSS 가 들어가 추후 Streamlit 버전 변경 시 깨질 수 있고, 카드 4(1줄)와 카드 1~3(2줄)의 상단 높이가 달라질 수 있음.
4. **선택지 4 — `app/app.py` 를 `layout="wide"` 로 변경**
   - 장점: 넓은 화면에서 4개 카드가 1행에 넓게 배치됨.
   - 단점: 아래 두 그림과 텍스트 폭이 화면 전체로 넓어져 보고서형 화면 가독성이 떨어지고, 좁은 브라우저 창에서는 여전히 잘릴 수 있음.

## 문제 / 이상한 점
- `layout="centered"` 의 본문 폭 안에 `st.columns(4)` 로 4개 카드를 나란히 둔 상태에서 `(기준금리 1%p 당)` 을 라벨에 붙이자 Streamlit `st.metric` 기본 스타일(`white-space: nowrap; text-overflow: ellipsis`)에 의해 카드 1~3 라벨이 모두 말줄임(`...`)으로 잘렸다. 지시서 `07_card_units.md` 규칙에 따라 추가 수정을 하지 않고 캡처와 선택지를 보고한다.

## 재실행 2026-11-21
- 사용자 결정: 선택지 1 (카드 2행 × 2열 배치, `st.columns(2)` 두 행)

### 한 일
- `app/screen_transmission.py` 의 `render_transmission_screen()` 에서 수치 카드 배치를 `st.columns(4)` 에서 `st.columns(2)` 두 행(2행 × 2열)으로 변경했다.
- `AppTest` 로 4개 카드 라벨·값·`help` 및 예외·오류·경고 없음을 확인했다.
- 헤드리스 Chromium(`1280×1892`, 2x)으로 `docs/figures/app_screen1.png` 를 재캡처하고 육안 확인했다.

### 실행 명령
```bash
python -c "
from streamlit.testing.v1 import AppTest

at = AppTest.from_file('app/app.py').run(timeout=30)
print('AppTest exceptions:', at.exception)
print('AppTest errors:', at.error)
print('AppTest warnings:', at.warning)
for i, m in enumerate(at.metric, 1):
    print(f'metric {i}: label={m.label!r}, value={m.value!r}, help={m.help!r}')
" && git diff app/screen_transmission.py
```

### 출력
#### 1) `AppTest` 검증 및 diff 확인
```text
2026-11-21 00:53:11.290 WARNING streamlit.runtime.scriptrunner_utils.script_run_context: Thread 'MainThread': missing ScriptRunContext! This warning can be ignored when running in bare mode.
AppTest exceptions: ElementList()
AppTest errors: ElementList()
AppTest warnings: ElementList()
metric 1: label='같은 달 반응 B_0 (기준금리 1%p 당)', value='0.44%p', help=''
metric 2: label='1개월 누적 B_1 (기준금리 1%p 당)', value='0.78%p', help=''
metric 3: label='12개월 누적 B_12 (기준금리 1%p 당)', value='0.68%p', help='95% 신뢰구간 (B_12 ± 1.96·cum_se): 0.38 ~ 0.99 (기준금리 1%p 당 %p)'
metric 4: label='최종값의 90% 도달', value='1개월', help=''
diff --git a/app/screen_transmission.py b/app/screen_transmission.py
index 74e8362..cb27912 100644
--- a/app/screen_transmission.py
+++ b/app/screen_transmission.py
@@ -91,11 +91,13 @@ def render_transmission_screen() -> None:
     m = extract_metrics(main_df, timing_df)
     p = extract_rate_periods(rates_df)
 
-    # 1. 핵심 수치 카드 4개
-    col1, col2, col3, col4 = st.columns(4)
-    col1.metric(label="같은 달 반응 B_0 (기준금리 1%p 당)", value=f"{m['b0']:.2f}%p")
-    col2.metric(label="1개월 누적 B_1 (기준금리 1%p 당)", value=f"{m['b1']:.2f}%p")
-    col3.metric(
+    # 1. 핵심 수치 카드 4개 (2행 × 2열 배치)
+    row1_col1, row1_col2 = st.columns(2)
+    row1_col1.metric(label="같은 달 반응 B_0 (기준금리 1%p 당)", value=f"{m['b0']:.2f}%p")
+    row1_col2.metric(label="1개월 누적 B_1 (기준금리 1%p 당)", value=f"{m['b1']:.2f}%p")
+
+    row2_col1, row2_col2 = st.columns(2)
+    row2_col1.metric(
         label="12개월 누적 B_12 (기준금리 1%p 당)",
         value=f"{m['b12']:.2f}%p",
         help=(
@@ -103,7 +105,7 @@ def render_transmission_screen() -> None:
             f"{m['b12_low']:.2f} ~ {m['b12_high']:.2f} (기준금리 1%p 당 %p)"
         ),
     )
-    col4.metric(label="최종값의 90% 도달", value=f"{m['k90']}개월")
+    row2_col2.metric(label="최종값의 90% 도달", value=f"{m['k90']}개월")
     st.caption(
         f"단위: 기준금리 1%p 당 %p "
         f"(주 결과 {m['sample_start']} ~ {m['sample_end']}, K={m['K']}, HAC 시차 {m['hac_lags']}) · "
```

#### 2) 헤드리스 Streamlit 실행 로그 및 재캡처 결과
```text
render ready: {'hasEnd': True, 'loaded': 2, 'totalImgs': 2, 'h': 1892}
saved screenshot: docs/figures/app_screen1.png 558023 bytes
=== streamlit log ===

Collecting usage statistics. To deactivate, set browser.gatherUsageStats to false.

2026-11-21 00:53:13.905 Uvicorn server started on 127.0.0.1:8501

  You can now view your Streamlit app in your browser.

  URL: http://127.0.0.1:8501

  Stopping...
```

### 결과 정리
- **캡처 경로**: `docs/figures/app_screen1.png` (`558,023 bytes`)
- **카드 줄 깨짐 여부 한 줄 확인**: 2행 × 2열 배치로 카드 1~4의 모든 라벨(`(기준금리 1%p 당)` 포함)·값·`help` 아이콘이 잘림이나 겹침 없이 한 줄씩 정상 표시된다.
- **사용자가 결정할 것**: 없음 (`docs/tasks/07_card_units.md` 완료)
- **문제 / 이상한 점**: 없음

#### 3) 커밋·푸시 후 최종 상태 확인
```bash
git status
```
```text
On branch claude/gifted-turing-2ir62z
Your branch is up to date with 'origin/claude/gifted-turing-2ir62z'.

nothing to commit, working tree clean
```
