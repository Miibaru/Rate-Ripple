# 04-5 · GitHub Actions 액션 버전 올리기 (`checkout@v6`, `setup-python@v6`)
- 날짜: 2026-11-19
- 담당: Gemini
- 커밋: (기준 커밋 927850c 위에서 작성)

## 한 일
- `.github/workflows/collect_ecos.yml` 에서 Node.js 20 deprecated 경고를 없애기 위해 `actions/checkout@v4` → `actions/checkout@v6`, `actions/setup-python@v5` → `actions/setup-python@v6` 두 줄만 수정했다.
- 수정된 `.github/workflows/collect_ecos.yml` 이 `docs/tasks/04_actions_collect.md` 의 YAML 블록과 바이트 단위로 완전히 일치하는지 검증했다(`exact_byte_match: True`, 58줄, 1643바이트).
- `.github/workflows/collect_ecos.yml` 과 이 보고서를 함께 커밋·푸시한다.

## 실행 명령
### 1) 지시서 YAML 바이트 대조 및 diff 확인
```bash
python -c "
from pathlib import Path
task_lines = Path('docs/tasks/04_actions_collect.md').read_text(encoding='utf-8').splitlines()
s = task_lines.index('\`\`\`yaml') + 1
e = task_lines.index('\`\`\`', s)
expected = ('\n'.join(task_lines[s:e]) + '\n').encode('utf-8')
actual = Path('.github/workflows/collect_ecos.yml').read_bytes()
print('exact_byte_match:', expected == actual, 'lines:', len(actual.decode('utf-8').splitlines()), 'bytes:', len(actual))
" && git diff .github/workflows/collect_ecos.yml
```

### 2) 커밋·푸시 후 최종 상태 확인
```bash
git status
```

## 출력
### 1) 지시서 YAML 바이트 대조 및 diff 확인
```text
exact_byte_match: True lines: 58 bytes: 1643
diff --git a/.github/workflows/collect_ecos.yml b/.github/workflows/collect_ecos.yml
index b3168d4..0126f8a 100644
--- a/.github/workflows/collect_ecos.yml
+++ b/.github/workflows/collect_ecos.yml
@@ -22,9 +22,9 @@ jobs:
     runs-on: ubuntu-latest
     timeout-minutes: 10
     steps:
-      - uses: actions/checkout@v4
+      - uses: actions/checkout@v6
 
-      - uses: actions/setup-python@v5
+      - uses: actions/setup-python@v6
         with:
           python-version: "3.11"
 
```

### 2) 커밋·푸시 후 최종 상태 확인
```text
On branch claude/gifted-turing-2ir62z
Your branch is up to date with 'origin/claude/gifted-turing-2ir62z'.

nothing to commit, working tree clean
```

## 결과 정리
- 수정 파일: `.github/workflows/collect_ecos.yml` (58줄, 1643바이트, `docs/tasks/04_actions_collect.md` YAML 블록과 바이트 단위 일치)
- 변경 내역: `actions/checkout@v4` → `actions/checkout@v6`, `actions/setup-python@v5` → `actions/setup-python@v6` (정확히 2줄 변경)

## 사용자가 결정할 것
- 없음 (사용자 확인 사항: GitHub Actions 탭에서 `claude/gifted-turing-2ir62z` 브랜치, 시작 월 `200803` 으로 워크플로 재실행 후 Node.js 20 deprecated 경고가 사라졌는지 확인)

## 문제 / 이상한 점
- 없음
