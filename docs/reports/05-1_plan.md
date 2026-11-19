# 05-1 · 시차별 누적 전달률 그림(`analysis/plot_transmission.py`) 구현 계획 제안
- 날짜: 2026-11-19
- 담당: Gemini
- 커밋: (기준 커밋 203ccf3 위에서 작성)

## 한 일
- `git pull` 로 최신 `claude/gifted-turing-2ir62z` 브랜치를 받고 `docs/tasks/05_transmission_figure.md` 지시사항을 확인했다.
- `fc-list :lang=ko` 로 시스템 한글 글꼴 존재 여부를 먼저 확인해 `Noto Sans CJK KR` 등 Noto CJK 글꼴이 이미 설치되어 있음을 확인했다.
- `matplotlib` 설치 여부를 확인한 뒤(`matplotlib_installed: False`), 코드 작성 전 5줄 구현 제안을 정리해 올린다. 코드·`requirements.txt` 수정과 패키지 설치는 사용자 확인 후 진행한다.

## 실행 명령
### 1) 최신화, 한글 글꼴(`fc-list :lang=ko`) 및 `matplotlib` 설치 여부 확인
```bash
git pull && git log -n 5 --oneline
fc-list :lang=ko; echo "--- fc-list exit: $? ---"; ls -la /usr/share/fonts ~/.local/share/fonts 2>&1 || true; python -c "import importlib.util; print('matplotlib_installed:', importlib.util.find_spec('matplotlib') is not None)"
```

### 2) 커밋·푸시 후 최종 상태 확인
```bash
git status
```

## 출력
### 1) 최신화, 한글 글꼴(`fc-list :lang=ko`) 및 `matplotlib` 설치 여부 확인
```text
From https://github.com/Miibaru/Rate-Ripple
   485232c..203ccf3  claude/gifted-turing-2ir62z -> origin/claude/gifted-turing-2ir62z
Updating 485232c..203ccf3
Fast-forward
 docs/DEVLOG.md                       | 17 ++++++++++
 docs/report.md                       | 62 ++++++++++++++++++++++++++++++++++++
 docs/tasks/05_transmission_figure.md | 26 +++++++++++++++
 3 files changed, 105 insertions(+)
 create mode 100644 docs/report.md
 create mode 100644 docs/tasks/05_transmission_figure.md
203ccf3 보고서 분석 ① 절 초안, 그림 지시서 05 추가
bd499df 03-4 결과·검산 기록
485232c 03-4 보고서에 푸시 후 최종 git status 출력 추가
4317573 03-4 공통 표본 재추정 반영, 결과 CSV 갱신 및 보고서 추가
aa75470 03-4 제안 검토 기록
/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc: Noto Serif CJK SC:style=Bold
/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc: Noto Serif CJK TC:style=Bold
/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc: Noto Serif CJK JP:style=Bold
/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc: Noto Serif CJK HK:style=Bold
/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc: Noto Serif CJK KR:style=Bold
/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc: Noto Sans CJK JP:style=Regular
/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc: Noto Sans CJK HK:style=Regular
/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc: Noto Sans CJK KR:style=Regular
/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc: Noto Sans CJK SC:style=Regular
/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc: Noto Sans CJK TC:style=Regular
/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc: Noto Serif CJK SC:style=Regular
/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc: Noto Serif CJK TC:style=Regular
/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc: Noto Serif CJK JP:style=Regular
/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc: Noto Serif CJK KR:style=Regular
/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc: Noto Serif CJK HK:style=Regular
/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc: Noto Sans Mono CJK TC:style=Bold
/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc: Noto Sans Mono CJK SC:style=Bold
/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc: Noto Sans Mono CJK KR:style=Bold
/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc: Noto Sans Mono CJK HK:style=Bold
/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc: Noto Sans Mono CJK JP:style=Bold
/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc: Noto Sans Mono CJK SC:style=Regular
/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc: Noto Sans Mono CJK TC:style=Regular
/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc: Noto Sans Mono CJK HK:style=Regular
/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc: Noto Sans Mono CJK KR:style=Regular
/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc: Noto Sans Mono CJK JP:style=Regular
/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc: Noto Sans CJK JP:style=Bold
/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc: Noto Sans CJK KR:style=Bold
/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc: Noto Sans CJK HK:style=Bold
/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc: Noto Sans CJK TC:style=Bold
/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc: Noto Sans CJK SC:style=Bold
--- fc-list exit: 0 ---
ls: cannot access '/home/antigravity/.local/share/fonts': No such file or directory
/usr/share/fonts:
total 24
drwxr-xr-x   6 nobody nogroup 4096 Nov 12 23:17 .
drwxr-xr-x 141 nobody nogroup 4096 Nov 12 19:07 ..
drwxr-xr-x   5 nobody nogroup 4096 Nov 12 19:03 X11
drwxr-xr-x   4 nobody nogroup 4096 Nov 12 23:17 opentype
drwxr-xr-x   6 nobody nogroup 4096 Nov 12 23:17 truetype
drwxr-xr-x   4 nobody nogroup 4096 Nov 12 19:05 type1
matplotlib_installed: False
```

### 2) 커밋·푸시 후 최종 상태 확인
```text
On branch claude/gifted-turing-2ir62z
Your branch is up to date with 'origin/claude/gifted-turing-2ir62z'.

nothing to commit, working tree clean
```

## 결과 정리
### 1) 한글 글꼴 확인 결과
- `/usr/share/fonts/opentype/noto/` 에 `Noto Sans CJK KR` (`NotoSansCJK-Regular.ttc`, `NotoSansCJK-Bold.ttc`), `Noto Serif CJK KR`, `Noto Sans Mono CJK KR` 이 이미 설치되어 있어 별도 글꼴 설치 없이 한글 라벨을 그대로 렌더링할 수 있습니다. (단, `.ttc` 글꼴 모음 파일에서 `matplotlib` 가 `KR` 패밀리를 정확히 선택하는지는 설치 후 실제 PNG 생성 시 확인합니다.)

### 2) `analysis/plot_transmission.py` 구현 제안 (5줄)
1. `load_plot_data(csv_path)` — `data/processed/transmission_coefs.csv` 만 읽어 `(spec, K)` 별 관행식 `hac_lags`(`min(hac_lags)` = `4`) 행만 고른 뒤, `main (K=12)` 과 `crisis_check (K=6)` 두 시리즈를 분리하고 `B_k ± 1.96·cum_se` 95% 신뢰구간을 계산합니다.
2. `configure_korean_font()` — `Noto Sans CJK KR` 글꼴을 찾아 `matplotlib` 기본 글꼴로 지정하고 마이너스 기호 깨짐 방지(`axes.unicode_minus = False`)를 설정합니다.
3. `plot_cumulative(main_df, crisis_df, out_path)` — 가로 8인치 × 세로 4.5인치(`dpi=200`) 그래프에 `main (K=12)` 진한 단색 실선 + 95% 신뢰구간 옅은 음영, `crisis_check (K=6)` 회색 점선, `y = 1` 가는 점선(`"완전 전달"` 라벨)을 그립니다.
4. 축·범례·출처 표기 — 제목은 두지 않고 x축("기준금리 변화 후 경과 개월 k", `0~12`), y축("누적 전달률 B_k (기준금리 1%p 당 %p)"), 범례("주 결과 (2009-04~, K=12)", "금융위기 포함 (2008-10~, K=6)"), 하단 출처("출처: 한국은행 ECOS, analysis/transmission.py")를 배치해 `docs/figures/transmission_cumulative.png` 로 저장합니다.
5. `main()` 및 패키지 고정 — 사용자 승인 후 `matplotlib` 를 설치해 실제 버전을 `requirements.txt` 에 `==` 고정 추가하고, 스크립트를 실행해 그림 저장 및 `k=0, 1, 6, 12` 의 `B_k`·신뢰구간 확인값을 출력합니다.

### 3) 새로 쓰는 라이브러리 설명 (`matplotlib`)
`matplotlib` 은 파이썬의 표준 2D 정적 시각화 라이브러리로, 선 그래프(`plot`), 신뢰구간 음영(`fill_between`), 기준선(`axhline`), 고해상도 PNG 저장(`savefig`)을 정밀한 크기(인치·DPI)와 글꼴 제어 아래 생성할 수 있습니다. 보고서용 PNG(`docs/figures/transmission_cumulative.png`) 생성뿐 아니라 추후 Streamlit 대시보드 화면 1에서도 동일한 그래프 함수를 그대로 재사용하기 적합합니다.

## 사용자가 결정할 것
- 위 `analysis/plot_transmission.py` 구현 계획과 `matplotlib` 설치 및 `requirements.txt` 버전 고정 추가를 승인해 주시면 바로 구현·실행하겠습니다.

## 문제 / 이상한 점
- 없음 (`Noto Sans CJK KR` 글꼴이 이미 존재하므로 글꼴 설치나 영문 라벨 대체 없이 지시서 명세 그대로 진행 가능)
