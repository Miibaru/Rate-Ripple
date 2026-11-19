# 작업 지시 00 · Antigravity 원격 환경에 인증키 연결

> **폐기됨 (2026-11-19)**: Antigravity 가 `.env` 업로드 파일을 막아(권한 000·크기 0) 이 방법을 쓰지 않는다. 키는 GitHub Actions Secrets 로만 쓴다 → `04_actions_collect.md`. 아래는 기록용.

담당: 사용자(업로드·설정 화면) + Gemini(경로 확인), 판단: 사용자
원칙: 키는 저장소에도, Setup Script(평문으로 저장됨)에도, 채팅에도 넣지 않는다.

## 방법: 키 파일을 '리소스'로 업로드하고, 저장소의 `.env` 를 그 파일로 연결
Antigravity 프로젝트 설정의 리소스는 "업로드한 파일이 클라우드 환경에 마운트"된다. git 에는 들어가지 않는다.
`collect_ecos.py` 는 저장소 루트의 `.env` 를 읽으므로, 루트에 업로드 파일을 가리키는 심볼릭 링크 `.env` 를 만들면 코드 변경 없이 동작한다.
`.env` 는 `.gitignore` 에 있어 링크도 커밋되지 않는다.

## 1. (사용자) 키 파일 만들어 업로드
- 컴퓨터에서 메모장으로 `rate-ripple.env` 파일을 만든다 (프로젝트 폴더가 아니어도 됨):
  ```
  ECOS_API_KEY=...
  DART_API_KEY=...
  KRX_ID=...
  KRX_PW=...
  ```
  지금 없는 키는 그 줄을 빼고, 발급받으면 파일을 다시 올린다.
- 프로젝트 설정 → 리소스 → `+ Resource 추가` 로 업로드.

## 2. (Gemini) 마운트 경로 확인 — 내용은 절대 출력하지 않는다
아래를 Gemini 에게 그대로 지시한다.
```
docs/tasks/00_env_setup.md 의 2단계만 해 줘.
업로드한 rate-ripple.env 가 마운트된 경로를 찾아 경로만 알려줘 (예: find / -name 'rate-ripple.env' 2>/dev/null).
파일 내용은 cat 등으로 절대 출력하지 마. 대신 각 변수 이름이 있는지만 확인해:
  grep -c '^ECOS_API_KEY=' <경로>  (DART_API_KEY, KRX_ID, KRX_PW 도 같은 방식, 결과는 0/1 숫자만)
저장소 루트의 절대경로도 알려줘 (pwd).
```

## 3. (사용자) Setup Script 저장
Environment Setup Script 전체를 아래로 바꾼다. 키 값은 들어가지 않는다. (2026-11-19 확정: 업로드 파일은 `/home/antigravity/upload/.env`)
```
ln -sf /home/antigravity/upload/.env /home/antigravity/Miibaru/Rate-Ripple/.env
cd /home/antigravity/Miibaru/Rate-Ripple
git remote set-branches --add origin claude/gifted-turing-2ir62z
git fetch origin claude/gifted-turing-2ir62z
git checkout claude/gifted-turing-2ir62z
pip install --user --break-system-packages -r requirements.txt
```
- 2~5행: 원격 환경은 `main` 하나만 받아 오는 방식(single-branch)으로 클론하므로, 작업 브랜치를 추적 목록에 추가한 뒤 받아서 전환한다.
- 6행: 새 세션마다 pandas·requests 가 없어서 설치한다 (00-4 보고서). 브랜치 전환 뒤에 설치해야 작업 브랜치의 requirements.txt 를 쓴다.
- 작업 브랜치를 main 에 합친 뒤에는 2~5행을 지운다.
- **수정 (2026-11-19, 01-1 보고서)**: 부팅 시점에는 GitHub 인증이 준비되지 않아 2~6행이 실패한다.
  Setup Script 에는 1행(`ln -sf ...`)만 남기고, 나머지는 `AGENTS.md` 의 "세션 시작 체크리스트"로 옮겼다.

## 4. (Gemini) 확인
```
새 세션에서 .env 가 링크로 연결됐는지 확인해 줘: ls -l .env, git check-ignore -v .env
그리고 python -c "import collect_ecos; print(bool(collect_ecos.load_api_key()))" 결과만 알려줘.
```
기대 결과: `.env -> ...rate-ripple.env`, `.gitignore:2:.env  .env`, `True`

## 알아둘 한계
- 업로드한 파일은 Antigravity(Google) 쪽 저장소에 보관된다. 이 위험은 다른 서비스의 비밀값 설정과 같은 종류다. 키가 새어 나갔다고 의심되면 ECOS·DART 에서 재발급하고 KRX 비밀번호를 바꾼다.
- 에이전트는 이 파일을 읽을 수 있다. 그래서 AGENTS.md 에 "값을 출력하지 말 것"을 두었다.
