"""
분석 ① 그림: 기준금리 → 신규 대출금리 시차별 누적 전달률 (B_k)

입력: data/processed/transmission_coefs.csv (재추정 없이 CSV만 사용)
출력: docs/figures/transmission_cumulative.png

사용법:
    python analysis/plot_transmission.py
"""

from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
ECOS_PATH = ROOT / "data" / "processed" / "ecos_monthly.csv"
COEFS_PATH = ROOT / "data" / "processed" / "transmission_coefs.csv"
FIG_PATH = ROOT / "docs" / "figures" / "transmission_cumulative.png"

Z_95 = 1.96
# 휴대폰용 좁은 그림의 크기(인치). 글자 크기는 그대로 두어 작은 화면에서 상대적으로 크게 보이게 한다
NARROW_SIZE = (4.3, 4.3)
PREFERRED_FONTS = (
    "Noto Sans CJK KR",
    "NanumGothic",
    "Malgun Gothic",
    "AppleGothic",
)


def load_plot_data(csv_path: Path = COEFS_PATH) -> tuple[pd.DataFrame, pd.DataFrame]:
    """transmission_coefs.csv에서 관행식 HAC 시차의 주 결과(main, K=12)와 점검(crisis_check, K=6)을 읽는다."""
    df = pd.read_csv(csv_path)

    def _pick_rule_hac(spec: str, k_max: int) -> pd.DataFrame:
        sub = df[(df["spec"] == spec) & (df["K"] == k_max)].copy()
        if sub.empty:
            raise ValueError(f"CSV에 spec={spec}, K={k_max} 행이 없습니다.")
        rule_hac = int(sub["hac_lags"].min())
        sub = sub[sub["hac_lags"] == rule_hac].sort_values("k").reset_index(drop=True)
        sub["ci_low"] = sub["cum"] - Z_95 * sub["cum_se"]
        sub["ci_high"] = sub["cum"] + Z_95 * sub["cum_se"]
        return sub

    main_df = _pick_rule_hac("main", 12)
    crisis_df = _pick_rule_hac("crisis_check", 6)
    return main_df, crisis_df


def _configure_korean_font() -> str:
    """사용 가능한 한글 글꼴을 matplotlib 기본 글꼴로 설정한다."""
    available = {f.name for f in fm.fontManager.ttflist}
    chosen = next((name for name in PREFERRED_FONTS if name in available), None)
    if chosen is None:
        raise RuntimeError(f"한글 글꼴을 찾지 못했습니다. 후보: {PREFERRED_FONTS}")
    plt.rcParams["font.family"] = [chosen, "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    return chosen


def plot_cumulative(
    main_df: pd.DataFrame,
    crisis_df: pd.DataFrame,
    out_path: Path | None = FIG_PATH,
    narrow: bool = False,
) -> plt.Figure:
    """시차별 누적 전달률(주 결과 + 95% 신뢰구간, 금융위기 포함 점검) 그림을 생성하고 저장한다. narrow 는 휴대폰용이다."""
    _configure_korean_font()

    fig, ax = plt.subplots(figsize=NARROW_SIZE if narrow else (8, 4.5), dpi=200)

    # 기준선 y = 1 (완전 전달)
    ax.axhline(1.0, color="#6B7280", linestyle=":", linewidth=1.1, zorder=1)
    ax.text(
        12.0,
        1.025,
        "완전 전달",
        color="#4B5563",
        fontsize=9,
        ha="right",
        va="bottom",
    )

    # 주 결과: main, K=12 + 95% 신뢰구간 음영
    main_color = "#1B4F72"
    ax.fill_between(
        main_df["k"],
        main_df["ci_low"],
        main_df["ci_high"],
        color=main_color,
        alpha=0.16,
        linewidth=0,
        zorder=2,
    )
    ax.plot(
        main_df["k"],
        main_df["cum"],
        color=main_color,
        linewidth=2.2,
        marker="o",
        markersize=4.5,
        label="주 결과 (2009-04~, K=12)",
        zorder=4,
    )

    # 점검: crisis_check, K=6 (회색 점선, 음영 없음)
    ax.plot(
        crisis_df["k"],
        crisis_df["cum"],
        color="#6B7280",
        linestyle="--",
        linewidth=1.8,
        marker="s",
        markersize=4.0,
        label="금융위기 포함 (2008-10~, K=6)",
        zorder=3,
    )

    ax.set_xlim(-0.3, 12.3)
    ax.set_xticks(range(0, 13))
    ax.set_ylim(0.0, 1.25)
    ax.set_xlabel("기준금리 변화 후 경과 개월 k", fontsize=10.5, labelpad=6)
    ax.set_ylabel("누적 전달률 B_k (기준금리 1%p 당 %p)", fontsize=10.5, labelpad=6)

    ax.grid(axis="y", linestyle="-", color="#E5E7EB", linewidth=0.7, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="lower right", frameon=True, facecolor="white", edgecolor="#D1D5DB", fontsize=9.5)

    fig.text(
        0.01,
        0.01,
        "출처: 한국은행 ECOS, analysis/transmission.py",
        fontsize=8.5,
        color="#4B5563",
        ha="left",
        va="bottom",
    )
    fig.tight_layout(rect=(0, 0.04, 1, 1))

    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_path, dpi=200)
    return fig


def load_rate_series(csv_path: Path = ECOS_PATH) -> pd.DataFrame:
    """ecos_monthly.csv에서 기준금리와 신규 대출금리(대출평균) 원자료 시계열을 읽는다."""
    df = pd.read_csv(csv_path, usecols=["date", "base_rate", "loan_rate_avg"])
    df = df.sort_values("date").reset_index(drop=True)
    df["date_dt"] = pd.to_datetime(df["date"], format="%Y-%m")
    return df


def plot_rate_series(
    df: pd.DataFrame,
    out_path: Path | None = None,
    narrow: bool = False,
) -> plt.Figure:
    """기준금리와 예금은행 신규 대출금리(대출평균) 월별 원자료 시계열을 한 그림에 그린다. narrow 는 휴대폰용이다."""
    _configure_korean_font()

    fig, ax = plt.subplots(figsize=NARROW_SIZE if narrow else (8, 4.5), dpi=200)

    base_df = df.dropna(subset=["base_rate"])
    loan_df = df.dropna(subset=["loan_rate_avg"])

    ax.plot(
        loan_df["date_dt"],
        loan_df["loan_rate_avg"],
        color="#1B4F72",
        linewidth=2.0,
        label="예금은행 신규 대출금리 (대출평균)",
        zorder=3,
    )
    ax.plot(
        base_df["date_dt"],
        base_df["base_rate"],
        color="#6B7280",
        linestyle="--",
        linewidth=1.8,
        label="한국은행 기준금리",
        zorder=2,
    )

    ax.xaxis.set_major_locator(mdates.YearLocator(4 if narrow else 2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.set_xlabel("월", fontsize=10.5, labelpad=6)
    ax.set_ylabel("금리 (%)", fontsize=10.5, labelpad=6)
    ax.set_ylim(bottom=0.0)

    ax.grid(axis="y", linestyle="-", color="#E5E7EB", linewidth=0.7, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper right", frameon=True, facecolor="white", edgecolor="#D1D5DB", fontsize=9.5)

    fig.text(
        0.01,
        0.01,
        "출처: 한국은행 ECOS (data/processed/ecos_monthly.csv)",
        fontsize=8.5,
        color="#4B5563",
        ha="left",
        va="bottom",
    )
    fig.autofmt_xdate(rotation=0, ha="center")
    fig.tight_layout(rect=(0, 0.04, 1, 1))

    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_path, dpi=200)
    return fig


def main() -> None:
    main_df, crisis_df = load_plot_data()
    font_name = _configure_korean_font()
    fig = plot_cumulative(main_df, crisis_df, FIG_PATH)
    plt.close(fig)

    check_ks = [0, 1, 6, 12]
    main_check = main_df[main_df["k"].isin(check_ks)][
        ["spec", "K", "hac_lags", "k", "cum", "cum_se", "ci_low", "ci_high"]
    ]
    crisis_check = crisis_df[crisis_df["k"].isin([0, 1, 6])][
        ["spec", "K", "hac_lags", "k", "cum", "cum_se", "ci_low", "ci_high"]
    ]

    print(f"글꼴: {font_name}")
    print(f"저장 완료: {FIG_PATH}")
    print("\n=== 그림 사용 값 확인: main (K=12, k=0, 1, 6, 12) ===")
    print(main_check.to_string(index=False))
    print("\n=== 그림 사용 값 확인: crisis_check (K=6, k=0, 1, 6) ===")
    print(crisis_check.to_string(index=False))


if __name__ == "__main__":
    main()
