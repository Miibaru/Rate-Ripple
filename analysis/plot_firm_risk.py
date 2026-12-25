"""
분석 ② 그림: 금리 상승에 따른 한계기업 비중 (연도별 추이, 조건을 바꾼 비교)

입력: data/processed/firm_risk_share.csv (다시 계산하지 않고 CSV만 사용)
출력: docs/figures/firm_risk_by_year.png, docs/figures/firm_risk_variants.png

사용법:
    python analysis/plot_firm_risk.py
"""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib.pyplot as plt
import pandas as pd

from analysis.plot_transmission import NARROW_SIZE, _configure_korean_font

SHARE_PATH = ROOT / "data" / "processed" / "firm_risk_share.csv"
BY_YEAR_FIG_PATH = ROOT / "docs" / "figures" / "firm_risk_by_year.png"
VARIANTS_FIG_PATH = ROOT / "docs" / "figures" / "firm_risk_variants.png"

# 금리가 많이 오를수록 진한 파란색 (0, +1, +2%p). 두 그림에서 같은 색을 쓴다
SHOCK_COLORS = {0: "#72A5C6", 1: "#3A78A5", 2: "#143D5C"}
INK, MUTED, HAIRLINE = "#1E293B", "#64748B", "#E2E8F0"


def load_shares(csv_path: Path = SHARE_PATH) -> pd.DataFrame:
    """firm_risk_share.csv 에서 3년 판정을 할 수 있는 해만 읽는다."""
    df = pd.read_csv(csv_path, encoding="utf-8-sig")
    return df.dropna(subset=["marginal_share"]).reset_index(drop=True)


def shock_name(shock: int) -> str:
    return f"금리 +{shock}%p" if shock else "실제"


def average_increase(shares: pd.DataFrame) -> pd.DataFrame:
    """조건마다 한계기업 비중이 실제보다 늘어나는 폭(%p)의 연평균을 구한다. 기준을 맨 위에, 나머지는 큰 순서로 둔다."""
    wide = shares.pivot(index=["variant", "label", "year"], columns="shock_pp", values="marginal_share")
    increase = wide.sub(wide[0], axis=0).drop(columns=0).groupby(["variant", "label"]).mean().reset_index()
    increase["is_main"] = increase["variant"] == "main"
    return increase.sort_values(["is_main", 2], ascending=False).reset_index(drop=True)


def _clean_axes(ax: plt.Axes) -> None:
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#94A3B8")
    ax.tick_params(length=0, labelsize=10, labelcolor=MUTED, pad=6)
    ax.set_axisbelow(True)


def plot_by_year(shares: pd.DataFrame, out_path: Path | None = None, narrow: bool = False) -> plt.Figure:
    """기준 결과의 연도별 한계기업 비중을 실제, +1%p, +2%p 세 줄로 그린다. narrow 는 휴대폰용이다."""
    _configure_korean_font()
    main_rows = shares[shares["variant"] == "main"]
    fig, ax = plt.subplots(figsize=NARROW_SIZE if narrow else (8, 4.2), dpi=200)

    for shock, color in SHOCK_COLORS.items():
        line = main_rows[main_rows["shock_pp"] == shock].sort_values("year")
        last = line.iloc[-1]
        ax.plot(line["year"], line["marginal_share"], color=color, linewidth=2,
                solid_joinstyle="round", solid_capstyle="round", zorder=3 + shock)
        ax.plot(last["year"], last["marginal_share"], "o", color=color, markersize=7,
                markeredgecolor="white", markeredgewidth=1.5, zorder=6)
        ax.annotate(f"{last['marginal_share']:.1f}%", (last["year"], last["marginal_share"]), xytext=(11, 0),
                    textcoords="offset points", va="center", fontsize=11, fontweight="bold", color=INK)
        ax.annotate(shock_name(shock), (last["year"], last["marginal_share"]), xytext=(53, 0),
                    textcoords="offset points", va="center", fontsize=10, color=MUTED)

    years = sorted(main_rows["year"].unique())
    ax.set_xlim(years[0] - 0.15, years[-1] + 0.1)
    ax.set_xticks(years[::2] if narrow else years)
    ax.set_ylim(0, 21.5)
    ax.set_yticks(range(0, 21, 5), [f"{v}%" for v in range(0, 21, 5)])
    ax.grid(axis="y", color=HAIRLINE, linewidth=0.8)
    _clean_axes(ax)
    if narrow:
        fig.subplots_adjust(left=0.09, right=0.66, top=0.97, bottom=0.09)
    else:
        fig.subplots_adjust(left=0.045, right=0.81, top=0.97, bottom=0.09)

    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_path, dpi=200)
    return fig


def plot_variants(shares: pd.DataFrame, out_path: Path | None = None, narrow: bool = False) -> plt.Figure:
    """기준과 비교 6가지의 평균 증가폭을 점으로 찍고, 오른쪽에 값을 적는다. narrow 는 휴대폰용이다."""
    _configure_korean_font()
    table = average_increase(shares)
    shocks = [s for s in SHOCK_COLORS if s]
    rows = range(len(table))
    fig, ax = plt.subplots(figsize=NARROW_SIZE if narrow else (8, 3.9), dpi=200)

    ax.hlines(rows, 0, 3.2, color=HAIRLINE, linewidth=0.8, zorder=1)
    for i, shock in enumerate(shocks):
        color = SHOCK_COLORS[shock]
        # 기준값을 세로 점선으로 내려, 다른 조건이 얼마나 벗어나는지 보이게 한다
        ax.vlines(table.loc[0, shock], 0, len(table) - 0.6, color=MUTED, linewidth=1, linestyle=(0, (4, 3)), zorder=2)
        ax.plot(table[shock], rows, "o", color=color, markersize=9, markeredgecolor="white", markeredgewidth=1.5, zorder=3)
        ax.text(table.loc[0, shock], -0.42, shock_name(shock), ha="center", va="bottom", fontsize=10, color=MUTED)
        if narrow:  # 오른쪽 숫자 칸을 둘 자리가 없어 값을 점 옆에 적는다
            for row in rows:
                ax.annotate(f"{table.loc[row, shock]:.1f}", (table.loc[row, shock], row), xytext=(8, 0),
                            textcoords="offset points", va="center", fontsize=10.5, color=INK,
                            fontweight="bold" if table.loc[row, "is_main"] else "normal",
                            bbox={"facecolor": "white", "edgecolor": "none", "pad": 1})
            continue
        x, to_axes = 1.145 + i * 0.125, ax.get_yaxis_transform()
        ax.text(x, -0.42, f"+{shock}%p", transform=to_axes, ha="right", va="bottom", fontsize=10, color=MUTED)
        for row in rows:
            ax.text(x, row, f"{table.loc[row, shock]:.1f}", transform=to_axes, ha="right", va="center",
                    fontsize=10.5, color=INK, fontweight="bold" if table.loc[row, "is_main"] else "normal")

    ax.set_yticks([])
    ax.set_ylim(len(table) - 0.4, -0.6)
    ax.set_xlim(0, 3.2)
    ax.set_xticks(range(0, 4), [f"{v}%p" if v else "0" for v in range(0, 4)])
    ax.set_xlabel("한계기업 비중이 늘어나는 폭", fontsize=10, color=MUTED, labelpad=6)
    _clean_axes(ax)
    for row in rows:
        ax.annotate(table.loc[row, "label"], (0.0, row), xycoords=("figure fraction", "data"), va="center",
                    fontsize=10.5, color=INK, fontweight="bold" if table.loc[row, "is_main"] else "normal")
    if narrow:
        fig.subplots_adjust(left=0.41, right=0.93, top=0.93, bottom=0.14)
    else:
        fig.subplots_adjust(left=0.275, right=0.84, top=0.93, bottom=0.14)

    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_path, dpi=200)
    return fig


def main() -> None:
    shares = load_shares()
    for fig in (plot_by_year(shares, BY_YEAR_FIG_PATH), plot_variants(shares, VARIANTS_FIG_PATH)):
        plt.close(fig)
    main_rows = shares[shares["variant"] == "main"]
    print("=== 그림 사용 값 확인: 연도별 한계기업 비중 (%) ===")
    print(main_rows.pivot(index="year", columns="shock_pp", values="marginal_share").round(2).to_string())
    print("\n=== 그림 사용 값 확인: 평균 증가폭 (%p) ===")
    print(average_increase(shares)[["label", 1, 2]].round(2).to_string(index=False))
    print(f"\n저장 완료: {BY_YEAR_FIG_PATH}, {VARIANTS_FIG_PATH}")


if __name__ == "__main__":
    main()
