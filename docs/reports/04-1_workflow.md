# 04-1 · ECOS 수집 GitHub Actions 워크플로 추가
- 날짜: 2026-11-19
- 담당: Gemini
- 커밋: (기준 커밋 b8b4ff9 위에서 작성)

## 한 일
- `docs/tasks/04_actions_collect.md` 04-1 단계의 YAML 블록을 수정 없이 그대로 `.github/workflows/collect_ecos.yml` 에 생성했다.
- 지시서 원문 YAML 블록과 생성된 파일이 바이트 단위로 완전히 일치하는지 검증했다(`exact_match: True`, 58줄, 1643바이트).
- `.github/workflows/collect_ecos.yml` 과 이 보고서를 함께 커밋·푸시한다.

## 실행 명령
```bash
python -c "
from pathlib import Path
task_lines = Path('docs/tasks/04_actions_collect.md').read_text(encoding='utf-8').splitlines()
s = task_lines.index('\`\`\`yaml') + 1
e = task_lines.index('\`\`\`', s)
expected = '\n'.join(task_lines[s:e]) + '\n'
actual = Path('.github/workflows/collect_ecos.yml').read_text(encoding='utf-8')
print('exact_match:', expected == actual, 'lines:', len(actual.splitlines()), 'bytes:', len(actual.encode('utf-8')))
" && git status -u
```

## 출력
```text
exact_match: True lines: 58 bytes: 1643
On branch claude/gifted-turing-2ir62z
Your branch is up to date with 'origin/claude/gifted-turing-2ir62z'.

Untracked files:
  (use "git add <file>..." to include in what will be committed)
	.github/workflows/collect_ecos.yml

nothing added to commit but untracked files present (use "git add" to track)
```

## 결과 정리
- 생성 파일: `.github/workflows/collect_ecos.yml` (58줄, 1643바이트, 지시서 YAML 원문과 바이트 단위 일치)
- 워크플로 설정 요약:
  - 트리거: `workflow_dispatch` 수동 실행 전용 (`start` 입력, 기본값 `"200803"`, `^[0-9]{6}$` 형식 검증)
  - 권한 및 실행 제어: `permissions: contents: write`, `concurrency: collect-ecos` (`cancel-in-progress: false`), `timeout-minutes: 10`
  - 실행 단계: `actions/checkout@v4` → `actions/setup-python@v5` (`3.11`) → `pip install -r requirements.txt` → `python collect_ecos.py --start "$START"` (`secrets.ECOS_API_KEY`) → `data/processed/ecos_monthly.csv` 변경 시 `github-actions[bot]` 으로 커밋·푸시

## 사용자가 결정할 것
- 없음 (04-1 완료 후 `04-2` 에서 `main` 병합 확인 예정)

## 문제 / 이상한 점
- 없음 (향후 참고 제안: `collect_ecos.py` 의 `save()` 는 해당 실행에서 수집한 `df` 만 `pivot` 하여 `data/processed/ecos_monthly.csv` 를 덮어쓰므로, 워크플로 실행 시 `start` 를 기본값 `"200803"` 보다 늦은 월로 지정하면 CSV 앞부분 기간이 줄어들 수 있음. 기본값 `"200803"` 으로 실행하면 문제없으며, 추후 필요 시 `collect_ecos.py` 의 `save()` 가 DB 전체를 읽어 CSV 로 내보내도록 개선하는 것을 고려할 수 있음.)
