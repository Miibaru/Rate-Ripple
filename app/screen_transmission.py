"""
대시보드 화면 1: 기준금리 → 예금은행 신규 대출금리 전달

커밋된 CSV 3개(ecos_monthly.csv, transmission_coefs.csv, transmission_timing.csv)만 읽어
핵심 수치 카드, 시차별 누적 전달률 그림, 원자료 금리 시계열 그림을 표시한다.
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from analysis.plot_transmission import (
    COEFS_PATH,
    ECOS_PATH,
    load_plot_data,
    load_rate_series,
    plot_cumulative,
    plot_rate_series,
)

ROOT = Path(__file__).resolve().parent.parent
TIMING_PATH = ROOT / "data" / "processed" / "transmission_timing.csv"


@st.cache_data
def load_screen1_data() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """화면 1에 필요한 커밋 CSV 3개를 읽어 캐싱한다."""
    main_df, crisis_df = load_plot_data(COEFS_PATH)
    timing_df = pd.read_csv(TIMING_PATH)
    rates_df = load_rate_series(ECOS_PATH)
    return main_df, crisis_df, timing_df, rates_df


def extract_metrics(main_df: pd.DataFrame, timing_df: pd.DataFrame) -> dict:
    """주 결과(main, K=12, 관행식 HAC 시차)의 핵심 수치 4개와 표본 메타정보를 추출한다."""
    rule_hac = int(main_df["hac_lags"].iloc[0])
    k_max = int(main_df["K"].iloc[0])
    sample_start = str(main_df["sample_start"].iloc[0])
    sample_end = str(main_df["sample_end"].iloc[0])

    b0 = float(main_df.loc[main_df["k"] == 0, "cum"].iloc[0])
    b1 = float(main_df.loc[main_df["k"] == 1, "cum"].iloc[0])
    b12_row = main_df.loc[main_df["k"] == k_max].iloc[0]
    b12 = float(b12_row["cum"])
    b12_low = float(b12_row["ci_low"])
    b12_high = float(b12_row["ci_high"])

    t_row = timing_df[
        (timing_df["spec"] == "main")
        & (timing_df["K"] == k_max)
        & (timing_df["hac_lags"] == rule_hac)
    ].iloc[0]
    k90 = int(t_row["k_90"])

    return {
        "K": k_max,
        "hac_lags": rule_hac,
        "sample_start": sample_start,
        "sample_end": sample_end,
        "b0": b0,
        "b1": b1,
        "b12": b12,
        "b12_low": b12_low,
        "b12_high": b12_high,
        "k90": k90,
    }


def extract_rate_periods(rates_df: pd.DataFrame) -> dict:
    """원자료 시계열에서 기준금리와 신규 대출금리의 비결측 자료 기간을 구한다."""
    base_valid = rates_df.dropna(subset=["base_rate"])
    loan_valid = rates_df.dropna(subset=["loan_rate_avg"])
    return {
        "base_start": str(base_valid["date"].iloc[0]),
        "base_end": str(base_valid["date"].iloc[-1]),
        "base_count": len(base_valid),
        "loan_start": str(loan_valid["date"].iloc[0]),
        "loan_end": str(loan_valid["date"].iloc[-1]),
        "loan_count": len(loan_valid),
    }


def render_transmission_screen() -> None:
    """화면 1 전체를 위에서 아래 순서로 렌더링한다."""
    st.header("기준금리 → 신규 대출금리 전달")
    st.markdown("기준금리 변화가 몇 개월 뒤, 어느 크기로 예금은행 신규 대출금리에 반영되는지 분석했습니다.")

    main_df, crisis_df, timing_df, rates_df = load_screen1_data()
    m = extract_metrics(main_df, timing_df)
    p = extract_rate_periods(rates_df)

    # 1. 핵심 수치 카드 4개 (2행 × 2열 배치)
    row1_col1, row1_col2 = st.columns(2)
    row1_col1.metric(label="같은 달 반응 B_0 (기준금리 1%p 당)", value=f"{m['b0']:.2f}%p")
    row1_col2.metric(label="1개월 누적 B_1 (기준금리 1%p 당)", value=f"{m['b1']:.2f}%p")

    row2_col1, row2_col2 = st.columns(2)
    row2_col1.metric(
        label="12개월 누적 B_12 (기준금리 1%p 당)",
        value=f"{m['b12']:.2f}%p",
        help=(
            f"95% 신뢰구간 (B_12 ± 1.96·cum_se): "
            f"{m['b12_low']:.2f} ~ {m['b12_high']:.2f} (기준금리 1%p 당 %p)"
        ),
    )
    row2_col2.metric(label="최종값의 90% 도달", value=f"{m['k90']}개월")
    st.caption(
        f"단위: 기준금리 1%p 당 %p "
        f"(주 결과 {m['sample_start']} ~ {m['sample_end']}, K={m['K']}, HAC 시차 {m['hac_lags']}) · "
        f"출처: data/processed/transmission_coefs.csv, data/processed/transmission_timing.csv "
        f"(analysis/transmission.py)"
    )

    # 2. 시차별 누적 전달률 그림
    st.subheader("시차별 누적 전달률")
    fig_cum = plot_cumulative(main_df, crisis_df, out_path=None)
    st.pyplot(fig_cum)
    plt.close(fig_cum)

    crisis_start = str(crisis_df["sample_start"].iloc[0])
    crisis_end = str(crisis_df["sample_end"].iloc[0])
    crisis_k = int(crisis_df["K"].iloc[0])
    st.caption(
        f"기준금리 1%p 변화 후 k개월까지의 누적 전달률 B_k. "
        f"실선은 주 결과({m['sample_start']} ~ {m['sample_end']}, K={m['K']}), "
        f"음영은 그 95% 신뢰구간(HAC 시차 {m['hac_lags']}, B_k ± 1.96·누적 표준오차), "
        f"회색 점선은 금융위기 포함 점검({crisis_start} ~ {crisis_end}, K={crisis_k}), "
        f"가는 점선은 완전 전달(B_k = 1)입니다. "
        f"출처: data/processed/transmission_coefs.csv (analysis/transmission.py) → "
        f"analysis/plot_transmission.py 의 plot_cumulative()"
    )

    # 3. 원자료 시계열 그림
    st.subheader("기준금리 · 예금은행 신규 대출금리 추이")
    fig_rates = plot_rate_series(rates_df, out_path=None)
    st.pyplot(fig_rates)
    plt.close(fig_rates)
    st.caption(
        f"자료 기간: 한국은행 기준금리 {p['base_start']} ~ {p['base_end']} ({p['base_count']}개월), "
        f"예금은행 신규 대출금리(대출평균) {p['loan_start']} ~ {p['loan_end']} ({p['loan_count']}개월). "
        f"출처: data/processed/ecos_monthly.csv (collect_ecos.py) → "
        f"analysis/plot_transmission.py 의 plot_rate_series()"
    )

    # 4. 맺음 한 줄
    st.caption("해석과 한계(내생성, 표본 기간, 구조변화)는 보고서 docs/report.md 2.4~2.5절에 있습니다.")
