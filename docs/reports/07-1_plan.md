# 07-1 · 화면 1 수치 카드 단위 표기 수정 계획 제안
- 날짜: 2026-11-21
- 담당: Gemini
- 커밋: (기준 커밋 6113f5e 위에서 작성)

## 한 일
- `git pull` 로 최신 `claude/gifted-turing-2ir62z` 브랜치를 받고 `docs/tasks/07_card_units.md` 와 `app/screen_transmission.py` 의 `render_transmission_screen()` (95~106행)을 확인했다.
- 지시서 `07-1` 절차("코드 전에 2~3줄 제안 → 사용자 확인")에 따라 바꿀 줄과 확인 방법을 정리해 올린다. 코드는 사용자 확인 후 수정한다.

## 실행 명령
### 1) 최신화 확인
```bash
git pull && git log -n 5 --oneline
```

### 2) 커밋·푸시 후 최종 상태 확인
```bash
git status
```

## 출력
### 1) 최신화 확인
```text
From https://github.com/Miibaru/Rate-Ripple
   ec67290..6113f5e  claude/gifted-turing-2ir62z -> origin/claude/gifted-turing-2ir62z
Updating ec67290..6113f5e
Fast-forward
 docs/DEVLOG.md              | 25 +++++++++++++++++++++++--
 docs/tasks/07_card_units.md | 31 +++++++++++++++++++++++++++++++
 2 files changed, 54 insertions(+), 2 deletions(-)
 create mode 100644 docs/tasks/07_card_units.md
6113f5e 수치 카드 단위 표기 지시서 07 추가
1a43cb1 06 대시보드 화면 1 결과·검산 기록
ec67290 06-2 보고서에 푸시 후 최종 git status 출력 추가
247bf5a 06-2 대시보드 화면 1 구현, 캡처 및 보고서 추가
67893a2 06-1 제안 보고서에 푸시 후 최종 git status 출력 추가
```

### 2) 커밋·푸시 후 최종 상태 확인
```text
On branch claude/gifted-turing-2ir62z
Your branch is up to date with 'origin/claude/gifted-turing-2ir62z'.

nothing to commit, working tree clean
```

## 결과 정리
### 수정 계획 제안 (3줄)
1. **수정 대상 (`app/screen_transmission.py` 의 `render_transmission_screen()` 96, 97, 99행만 변경)**: 카드 1~3의 `st.metric` `label` 문자열 끝에 `" (기준금리 1%p 당)"` 을 붙이고, 카드 4(`"최종값의 90% 도달"`)·모든 카드 값·`help`·캡션·그림·`analysis/` 파일은 그대로 둡니다.
   - 96행: `"같은 달 반응 B_0"` → `"같은 달 반응 B_0 (기준금리 1%p 당)"`
   - 97행: `"1개월 누적 B_1"` → `"1개월 누적 B_1 (기준금리 1%p 당)"`
   - 99행: `"12개월 누적 B_12"` → `"12개월 누적 B_12 (기준금리 1%p 당)"`
2. **검증 및 재캡처 (`07-2`)**: `06-2` 와 동일하게 `AppTest` 로 `metric` 라벨·값·`help` 및 예외·오류·경고 없음을 확인하고, 헤드리스 Chromium(`1280×1800`, 2x)으로 `docs/figures/app_screen1.png` 를 다시 캡처해 덮어씁니다.
3. **레이아웃 이상 시 중단**: 재캡처 이미지에서 긴 라벨 때문에 카드 4개 줄이 깨지거나 잘림·겹침이 생기면 임의로 레이아웃을 바꾸지 않고 멈춰서 캡처와 함께 선택지(두 줄 허용, 2행 배치 등)를 보고합니다.

## 사용자가 결정할 것
- 위 수정 계획을 승인해 주시면 `07-2` 수정·`AppTest` 검증·재캡처 및 `docs/reports/07-2_card_units.md` 보고를 진행하겠습니다.

## 문제 / 이상한 점
- 없음
