# AGENTS.md — rate-ripple (Codex·Antigravity 공용 에이전트 지침)

**작업을 시작하기 전에 `CLAUDE.md` 를 끝까지 읽어라.** 그 파일이 이 프로젝트의 규칙 전체이며, 아래 내용과 충돌하면 `CLAUDE.md` 가 우선한다.
이 파일은 내용을 복사하지 않고 역할과 꼭 지킬 규칙만 적는다 (규칙이 두 군데서 따로 바뀌지 않도록).

## 역할 분담
- 기획·작업 지시서 작성: Claude (`docs/tasks/` 아래 파일)
- 실행·구현: Codex, Gemini
- 분석 방법과 설계 결정: 사용자(저자)

## 세션 시작 체크리스트 (Antigravity 원격 환경)
원격 환경은 부팅 때 GitHub 인증이 아직 없어 Setup Script 의 git 명령이 실패한다 (docs/reports/01-1). 그래서 세션마다 처음에 직접 실행한다.
```bash
cd /home/antigravity/Miibaru/Rate-Ripple
git remote set-branches --add origin claude/sleepy-faraday-o2h798
git fetch origin claude/sleepy-faraday-o2h798
git checkout claude/sleepy-faraday-o2h798
git branch -u origin/claude/sleepy-faraday-o2h798   # upstream 추적 설정 (01-2 보고서: 없으면 pull 실패)
git pull
pip install --user --break-system-packages -r requirements.txt
git branch --show-current && python -c "import pandas; print(pandas.__version__)"
```
마지막 줄이 `claude/sleepy-faraday-o2h798` 와 `2.3.3` 이 아니면 작업을 시작하지 말고 보고한다. (pandas 는 2026-11-21 pykrx 제약으로 3.1.1 → 2.3.3, docs/reports/02-2_workflow_and_members.md)

## 작업 방식
1. 지시받은 `docs/tasks/NN_*.md` 하나만 진행한다. 지시서의 단계를 순서대로, 한 번에 한 단계씩.
2. 코드를 쓰기 전에 무엇을, 왜 할지 3~5줄로 제안하고 사용자 확인을 받는다.
3. 지시서에 "사용자가 고른다", "확인 필요", "열린 질문"이 있으면 **멈추고** 선택지와 장단점을 보여준다. 스스로 정하지 않는다.
4. 단계가 끝나면 실행 명령과 결과(행 수, 기간, 개수 등 실제 출력 수치)를 보고한다.
5. **보고서를 GitHub 에 올린다.** 단계마다 `docs/reports/` 에 보고서 파일 하나를 만들어 코드와 함께 커밋·푸시한다.
   이름·양식은 `docs/reports/README.md` 를 따른다. 기획 담당(Claude)은 채팅이 아니라 이 파일을 읽고 다음 지시를 쓴다.
   채팅에 보여준 출력과 보고서의 출력은 같아야 한다 (요약하거나 고치지 말고 그대로 붙인다).
6. `docs/DEVLOG.md` 는 수정하지 않는다. DEVLOG 는 보고서와 사용자의 말을 바탕으로 Claude 가 쓴다.
7. 작업 시작 전 `git pull`, 커밋 후 `git push`. 푸시가 거절되면 rebase 후 다시 푸시하고 보고서에 적는다.

## 절대 규칙 (CLAUDE.md 요약)
- `.env` 의 `ECOS_API_KEY`, `DART_API_KEY`, `KRX_ID`, `KRX_PW` 를 코드·로그·오류 메시지·커밋에 넣지 않는다. 예외 메시지에 URL 이 들어가면 키를 `***` 로 가린다.
- `.env` 와 `data/data.db` 는 커밋하지 않는다. 커밋하는 데이터는 `data/processed/*.csv`(정리된 표)와 `inputs/README.md`(원본 내려받는 방법)뿐이다. 손으로 받은 원본 파일은 커밋하지 않는다.
- **키가 필요한 데이터 수집은 GitHub Actions 에서만 한다** (docs/tasks/04_actions_collect.md). Antigravity 환경에서는 키를 찾거나 읽으려 하지 말고, 커밋된 `data/processed/*.csv` 로 작업한다. 수집이 필요하면 멈추고 사용자에게 Actions 실행을 요청한다.
- 숫자를 지어내지 않는다. 통계표 코드, XBRL 계정 태그, 결과 수치는 API 응답이나 코드 실행으로만 확정한다.
- 주석·메시지·커밋 메시지는 한국어. 커밋은 단계마다 작게, 한국어 한 줄.
- `collect_ecos.py` 의 기존 스타일(작은 함수, `.env` 로딩, SQLite 저장)을 따른다.
- 새 패키지는 이유를 말하고 `requirements.txt` 에 추가한다.
- `docs/DEVLOG.md` 의 "내가 내린 결정" 칸에는 사용자의 말만 그대로 옮긴다. 에이전트의 판단을 사용자 결정처럼 쓰지 않는다.
