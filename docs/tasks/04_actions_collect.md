# 작업 지시 04 · ECOS 수집을 GitHub Actions 로 옮기기

담당: Gemini(워크플로 파일), 사용자(Secrets 등록·실행), Claude(main 병합·확인)
결정 (2026-11-19, 사용자 "3으로 할게"): 키가 필요한 데이터 수집은 GitHub Actions 에서만 한다. Gemini 는 키를 다루지 않고, 커밋된 `data/processed/*.csv` 로 분석만 한다.

## 왜
Antigravity 원격 환경이 `.env` 이름의 업로드 파일을 권한 000·크기 0 으로 막는다 (03-1 시도 중 확인). 키를 GitHub 저장소 Secrets 한 곳에 두면 실행 환경 정책이 바뀌어도 막히지 않고, Actions 로그에서 키는 자동으로 `***` 로 가려진다.

## 04-1 · (Gemini) 워크플로 파일 추가
아래 내용 **그대로** `.github/workflows/collect_ecos.yml` 을 만들고 커밋·푸시한다. 바꾸고 싶은 점이 있으면 바꾸지 말고 보고서에 제안으로 적는다.

```yaml
# ECOS 월별 데이터 수집 → data/processed/ecos_monthly.csv 커밋
# 수동 실행 전용 (Actions 탭 → Run workflow). push 때 자동 실행하지 않는다.
name: ECOS 수집

on:
  workflow_dispatch:
    inputs:
      start:
        description: "시작 월 YYYYMM"
        required: true
        default: "200803"

permissions:
  contents: write

concurrency:
  group: collect-ecos
  cancel-in-progress: false

jobs:
  collect:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v6

      - uses: actions/setup-python@v6
        with:
          python-version: "3.11"

      - name: 패키지 설치
        run: pip install -r requirements.txt

      - name: 시작 월 형식 확인
        env:
          START: ${{ inputs.start }}
        run: |
          [[ "$START" =~ ^[0-9]{6}$ ]] || { echo "시작 월은 YYYYMM 6자리 숫자여야 합니다: $START"; exit 1; }

      - name: ECOS 수집
        env:
          ECOS_API_KEY: ${{ secrets.ECOS_API_KEY }}
          START: ${{ inputs.start }}
        run: python collect_ecos.py --start "$START"

      - name: 결과 CSV 커밋
        env:
          START: ${{ inputs.start }}
        run: |
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git add data/processed/ecos_monthly.csv
          if git diff --cached --quiet; then
            echo "변경 없음 — 커밋하지 않습니다."
          else
            git commit -m "ECOS 데이터 수집 (시작 월 $START, GitHub Actions)"
            git push
          fi
```

설계 메모 (보고서에 그대로 옮길 필요 없음)
- 입력값(`start`)은 `run:` 안에 `${{ }}` 로 직접 넣지 않고 환경변수로 넘긴다 — 입력 문자열이 셸 명령으로 해석되는 것을 막는 GitHub 권장 방식.
- `timeout-minutes: 10` — 무언가 멈춰도 사용량을 10분 이상 쓰지 않는다.
- `concurrency` — 버튼을 두 번 눌러도 동시에 두 번 돌지 않는다.

**푸시가 거절될 수 있다**: GitHub 은 `.github/workflows/` 파일을 바꾸려면 토큰에 `workflow` 권한을 요구한다. `refusing to allow ... without workflow scope` 같은 메시지가 나오면 우회하지 말고 멈춰서 보고한다 (사용자가 GitHub 웹에서 같은 내용으로 파일을 만든다).

보고서: `docs/reports/04-1_workflow.md`

## 04-5 · (Gemini) 액션 버전 올리기 (2026-11-19 추가)
첫 실행에서 경고: `Node.js 20 is deprecated ... actions/checkout@v4, actions/setup-python@v5` (실행은 성공, Node 24 로 강제 실행됨).
- `.github/workflows/collect_ecos.yml` 에서 `actions/checkout@v4` → `@v6`, `actions/setup-python@v5` → `@v6` 두 줄만 바꾼다. 두 버전 모두 `action.yml` 이 `node24` 임을 기획 측에서 확인함.
- 바꾼 뒤 파일이 위 YAML 블록과 바이트 단위로 같은지 다시 대조하고, 보고서 `docs/reports/04-5_action_versions.md` 를 올린다.
- 사용자가 Actions 를 다시 한 번 실행(브랜치 `claude/gifted-turing-2ir62z`, 시작 월 200803)해 경고가 사라졌는지 확인한다. 수동 실행은 고른 브랜치의 워크플로 파일을 쓰므로 main 병합 없이 확인할 수 있다.

## 04-2 · (Claude) main 병합
`workflow_dispatch` 의 실행 버튼은 워크플로 파일이 **기본 브랜치(main)에 있어야** Actions 탭에 나타난다. 04-1 이 끝나면 사용자 확인을 받아 작업 브랜치를 main 에 병합한다.

## 04-3 · (사용자) Secrets 등록과 실행
1. GitHub 저장소 → Settings → Secrets and variables → Actions → **New repository secret**
   - Name: `ECOS_API_KEY`, Secret: 발급받은 키 → Add secret
2. Settings → Billing(계정 설정)에서 Actions 지출 한도(spending limit)가 $0 인지 확인
   - **시작 월은 항상 `200803`** 으로 실행한다. `save()` 는 그 실행에서 받은 자료만으로 CSV 를 덮어쓰고, Actions 의 data.db 는 매번 새로 만들어지므로 늦은 월을 넣으면 CSV 앞 기간이 사라진다 (04-1 보고서 지적).
3. Actions 탭 → 왼쪽 "ECOS 수집" → **Run workflow** → Branch: `claude/gifted-turing-2ir62z`, 시작 월 `200803` → Run
4. 끝나면 실행 화면의 "ECOS 수집" 단계 로그(시리즈별 개월 수·기간)를 확인. 작업 브랜치에 "ECOS 데이터 수집 (시작 월 200803, GitHub Actions)" 커밋이 생기면 성공.

## 04-4 · (Gemini) 결과 확인 = 지시서 03 의 03-1
- `git pull` 후 커밋된 `data/processed/ecos_monthly.csv` 로 지시서 03 의 03-1 보고 항목(시리즈별 행 수·기간, `base_rate`·`loan_rate_avg` 2008-03 첫 값, 결측 월)을 계산해 `docs/reports/03-1_recollect.md` 로 올린다. 수집은 다시 하지 않는다.
- 보고서에 Actions 실행 시간(분)을 사용자에게 받아 적는다 (사용량 추적).

## 완료 기준
- [ ] 워크플로 파일이 main 과 작업 브랜치에 있음
- [ ] Secrets 에 `ECOS_API_KEY` 등록, 지출 한도 $0 확인
- [ ] Actions 실행 성공, CSV 커밋이 bot 이름으로 생김
- [ ] 03-1 보고서
- [ ] Antigravity 의 키 파일 리소스 삭제, Setup Script 의 `ln -sf` 줄 삭제 (사용자)
