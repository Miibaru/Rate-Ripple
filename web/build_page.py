"""
GitHub Pages 용 페이지 만들기: 대시보드 화면 1·2 의 내용을 서버 없이 볼 수 있는 HTML 한 장으로 만든다

입력: data/processed/ 의 CSV, web/template.html (글), web/style.css (모양)
출력: _site/ (커밋하지 않음. main 이 바뀌면 .github/workflows/pages.yml 이 만들어 올린다)

숫자는 대시보드와 같은 함수로 뽑고, 그림은 analysis/ 의 그림 함수를 그대로 쓴다. API 키는 필요 없다.

사용법:
    python web/build_page.py
"""

from pathlib import Path
from string import Template
import html
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parent.parent
for path in (ROOT, ROOT / "app"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import matplotlib.pyplot as plt
import pandas as pd

from analysis.plot_firm_risk import load_shares, plot_by_year, plot_variants
from analysis.plot_transmission import load_plot_data, load_rate_series, plot_cumulative, plot_rate_series
from screen_firm_risk import extract_latest
from screen_transmission import TIMING_PATH, extract_metrics

WEB_DIR = ROOT / "web"
OUT_DIR = ROOT / "_site"
PROFILE_PATH = ROOT / "data" / "processed" / "firm_risk_profile.csv"
REPO_URL = "https://github.com/Miibaru/Rate-Ripple"
DATE_PATTERN = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])$")
DATE_KEYS = ("sample_start", "sample_end", "crisis_start", "crisis_end")
TRUSTED_FIGURE_KEYS = ("fig_cumulative", "fig_rates", "fig_by_year", "fig_variants")


def validate_dates(values: dict) -> None:
    """표본·점검 기간이 정규 YYYY-MM 형식인지 확인한다."""
    for key in DATE_KEYS:
        text = str(values.get(key, ""))
        if not DATE_PATTERN.fullmatch(text):
            raise ValueError(f"{key} 값이 YYYY-MM 형식이 아닙니다: {text!r}")


def transmission_values(main_df: pd.DataFrame, crisis_df: pd.DataFrame) -> dict:
    """분석 ① 숫자를 페이지에 적을 글자로 바꾼다."""
    m = extract_metrics(main_df, pd.read_csv(TIMING_PATH))
    values = {key: f"{m[key]:.2f}" for key in ("b0", "b1", "b12", "b12_low", "b12_high")}
    values |= {"k_max": m["K"], "k90": m["k90"], "sample_start": m["sample_start"], "sample_end": m["sample_end"]}
    first = crisis_df.iloc[0]
    out = values | {"crisis_start": first["sample_start"], "crisis_end": first["sample_end"]}
    validate_dates(out)
    return out


def firm_risk_values(shares: pd.DataFrame) -> dict:
    """분석 ② 숫자를 페이지에 적을 글자로 바꾼다."""
    latest = extract_latest(shares)
    year = int(latest["year"].iloc[0])
    profile = pd.read_csv(PROFILE_PATH, encoding="utf-8-sig").set_index("year").loc[year]
    values = {
        "year": year, "first_year": int(shares["year"].min()),
        "n_firms": int(latest.loc[0, "n_firms"]), "loss_3y": int(profile["n_loss_3y"]),
    }
    for shock, row in latest.iterrows():
        values |= {f"share{shock}": f"{row['marginal_share']:.1f}", f"count{shock}": int(row["n_marginal"]),
                   f"up{shock}": f"{row['increase']:.1f}"}
    return values


def save_figure(name: str, alt: str, draw) -> str:
    """넓은 그림과 휴대폰용 좁은 그림을 저장하고, 화면 폭에 맞는 쪽을 고르는 HTML 을 돌려준다."""
    sizes = {}
    for kind, narrow in (("wide", False), ("narrow", True)):
        out_path = OUT_DIR / "figures" / f"{name}_{kind}.png"
        fig = draw(out_path, narrow)
        sizes[kind] = 'width="{:.0f}" height="{:.0f}"'.format(*(fig.get_size_inches() * fig.dpi))
        plt.close(fig)
    narrow_src = html.escape(f"figures/{name}_narrow.png", quote=True)
    wide_src = html.escape(f"figures/{name}_wide.png", quote=True)
    alt_attr = html.escape(str(alt), quote=True)
    return (
        f'<picture><source media="(max-width: 40rem)" srcset="{narrow_src}" {sizes["narrow"]}>'
        f'<img src="{wide_src}" {sizes["wide"]} alt="{alt_attr}"></picture>'
    )


def build() -> Path:
    """_site/ 를 비우고 페이지, 모양 파일, 그림을 새로 만든다."""
    main_df, crisis_df = load_plot_data()
    rates, shares = load_rate_series(), load_shares()
    values = {"repo": REPO_URL} | transmission_values(main_df, crisis_df) | firm_risk_values(shares)
    validate_dates(values)

    shutil.rmtree(OUT_DIR, ignore_errors=True)
    (OUT_DIR / "figures").mkdir(parents=True)
    values["fig_cumulative"] = save_figure(
        "cumulative", f"누적 전달률 선 그림. 같은 달 {values['b0']}, 1개월 {values['b1']}, {values['k_max']}개월 {values['b12']}",
        lambda path, narrow: plot_cumulative(main_df, crisis_df, path, narrow))
    values["fig_rates"] = save_figure(
        "rates", f"기준금리와 신규 대출금리의 월별 선 그림, {rates['date'].iloc[0]}부터 {rates['date'].iloc[-1]}까지",
        lambda path, narrow: plot_rate_series(rates, path, narrow))
    values["fig_by_year"] = save_figure(
        "by_year", f"연도별 한계기업 비중 선 그림. {values['year']}년 실제 {values['share0']}%, "
        f"금리 +1%p {values['share1']}%, 금리 +2%p {values['share2']}%",
        lambda path, narrow: plot_by_year(shares, path, narrow))
    values["fig_variants"] = save_figure(
        "variants", "조건을 바꿔 계산한 한계기업 비중 증가폭 비교 그림",
        lambda path, narrow: plot_variants(shares, path, narrow))

    # 그림 조각만 신뢰하고 나머지 치환값은 HTML 이스케이프해서 넣는다
    escaped = {
        key: value if key in TRUSTED_FIGURE_KEYS else html.escape(str(value), quote=True)
        for key, value in values.items()
    }
    # substitute 는 template.html 에 있는 이름이 values 에 없으면 오류를 내므로 빈칸이 남은 채 올라가지 않는다
    page = Template((WEB_DIR / "template.html").read_text(encoding="utf-8")).substitute(escaped)
    (OUT_DIR / "index.html").write_text(page, encoding="utf-8")
    shutil.copy(WEB_DIR / "style.css", OUT_DIR / "style.css")
    return OUT_DIR / "index.html"


if __name__ == "__main__":
    print(f"저장 완료: {build()}")
