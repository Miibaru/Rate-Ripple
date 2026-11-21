# 05-2 · 시차별 누적 전달률 그림 생성 (`analysis/plot_transmission.py`)
- 날짜: 2026-11-21
- 담당: Gemini
- 커밋: (기준 커밋 95b911e 위에서 작성)

## 한 일
- `matplotlib` (`3.11.2`) 를 사용자 공간에 설치하고 `requirements.txt` 에 `matplotlib==3.11.2` 로 이유와 함께 고정 추가했다.
- `data/processed/transmission_coefs.csv` 만 읽어 관행식 HAC 시차(`hac_lags = 4`)의 주 결과(`main, K=12`)와 금융위기 포함 점검(`crisis_check, K=6`)을 그리는 `analysis/plot_transmission.py` (`load_plot_data`, `_configure_korean_font`, `plot_cumulative`, `main`) 를 작성했다.
- `python analysis/plot_transmission.py` 를 실행해 `docs/figures/transmission_cumulative.png` (1600×900px, 8×4.5인치, 200dpi) 를 생성하고, PNG 이미지 렌더링(한글 글꼴 `Noto Sans CJK KR`, 범례, 기준선, 출처 표기)과 CSV 값 일치를 검증했다.

## 실행 명령
### 1) 그림 생성, PNG 메타데이터 확인 및 CSV 대조
```bash
python analysis/plot_transmission.py && python -c "
from PIL import Image
im = Image.open('docs/figures/transmission_cumulative.png')
print('image size (px):', im.size, 'dpi:', im.info.get('dpi'))
" && ls -lh docs/figures/transmission_cumulative.png

python -c "
import pandas as pd
from analysis.plot_transmission import load_plot_data

csv_df = pd.read_csv('data/processed/transmission_coefs.csv')
main_df, crisis_df = load_plot_data()
csv_main = csv_df[(csv_df['spec']=='main') & (csv_df['K']==12) & (csv_df['hac_lags']==4)].sort_values('k').reset_index(drop=True)
csv_crisis = csv_df[(csv_df['spec']=='crisis_check') & (csv_df['K']==6) & (csv_df['hac_lags']==4)].sort_values('k').reset_index(drop=True)
print('main_exact_match:', main_df['cum'].equals(csv_main['cum']) and main_df['cum_se'].equals(csv_main['cum_se']))
print('crisis_exact_match:', crisis_df['cum'].equals(csv_crisis['cum']) and crisis_df['cum_se'].equals(csv_crisis['cum_se']))
"
```

## 출력
### 1) 그림 생성, PNG 메타데이터 확인 및 CSV 대조
```text
글꼴: Noto Sans CJK KR
저장 완료: /home/antigravity/Miibaru/Rate-Ripple/docs/figures/transmission_cumulative.png

=== 그림 사용 값 확인: main (K=12, k=0, 1, 6, 12) ===
spec  K  hac_lags  k      cum   cum_se   ci_low  ci_high
main 12         4  0 0.437159 0.097633 0.245798 0.628520
main 12         4  1 0.775425 0.129304 0.521989 1.028860
main 12         4  6 0.876160 0.150851 0.580493 1.171828
main 12         4 12 0.684536 0.153627 0.383427 0.985645

=== 그림 사용 값 확인: crisis_check (K=6, k=0, 1, 6) ===
        spec  K  hac_lags  k      cum   cum_se    ci_low  ci_high
crisis_check  6         4  0 0.228314 0.149354 -0.064420 0.521047
crisis_check  6         4  1 0.580595 0.145207  0.295989 0.865201
crisis_check  6         4  6 0.685962 0.106845  0.476546 0.895377
image size (px): (1600, 900) dpi: (199.9996, 199.9996)
-rw-rw-rw- 1 antigravity antigravity 113K Nov 21 00:21 docs/figures/transmission_cumulative.png
main_exact_match: True
crisis_exact_match: True
```

### 2) 커밋·푸시 후 최종 상태 확인
```bash
git status
```
```text
On branch claude/gifted-turing-2ir62z
Your branch is up to date with 'origin/claude/gifted-turing-2ir62z'.

nothing to commit, working tree clean
```

## 결과 정리
- **그림 경로**: `docs/figures/transmission_cumulative.png` (`1600 × 900 px`, `8 × 4.5 in`, `dpi 200`, `113K`)
- **패키지 고정**: `requirements.txt` 에 `matplotlib==3.11.2` 추가 (분석 ① 시차별 누적 전달률 그림 생성용)
- **한글 글꼴**: `Noto Sans CJK KR` 사용, 실제 PNG 이미지에서 한글 축 라벨·범례·`"완전 전달"`·하단 출처(`"출처: 한국은행 ECOS, analysis/transmission.py"`)가 깨짐 없이 표시됨을 확인
- **CSV 일치 검증**: `main_exact_match: True`, `crisis_exact_match: True` (`data/processed/transmission_coefs.csv` 값과 완전 일치)
- **그림 사용 값 확인 (`main`, `K=12`, `hac_lags=4`, `k = 0, 1, 6, 12`)**:

| `k` | `B_k` (`cum`) | `cum_se` | 95% 신뢰구간 하한 (`B_k - 1.96·cum_se`) | 95% 신뢰구간 상한 (`B_k + 1.96·cum_se`) |
| --- | --- | --- | --- | --- |
| 0 | 0.437159 | 0.097633 | 0.245798 | 0.628520 |
| 1 | 0.775425 | 0.129304 | 0.521989 | 1.028860 |
| 6 | 0.876160 | 0.150851 | 0.580493 | 1.171828 |
| 12 | 0.684536 | 0.153627 | 0.383427 | 0.985645 |

- **참고 (`crisis_check`, `K=6`, `hac_lags=4`, 점선 표시·음영 없음)**: `k=0` `0.228314`, `k=1` `0.580595`, `k=6` `0.685962`

## 사용자가 결정할 것
- 없음 (생성된 `docs/figures/transmission_cumulative.png` 시각적 확인 및 `docs/report.md` 삽입 여부는 기획 담당·사용자 진행)

## 문제 / 이상한 점
- 없음
