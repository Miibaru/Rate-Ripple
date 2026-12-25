"""
대시보드 화면 2: 금리 상승과 한계기업 비중

커밋된 firm_risk_share.csv 만 읽어 핵심 수치 3개, 연도별 추이 그림, 조건을 바꾼 비교 그림을 표시한다.
기업 이름은 화면에 넣지 않는다 (어림한 차입금이 섞여 있어 특정 기업을 한계기업으로 표시하지 않기 위함).
"""

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from analysis.plot_firm_risk import SHARE_PATH, load_shares, plot_by_year, plot_variants, shock_name


@st.cache_data
def load_screen2_data() -> pd.DataFrame:
    """화면 2에 필요한 커밋 CSV 를 읽어 캐싱한다."""
    return load_shares(SHARE_PATH)


def extract_latest(shares: pd.DataFrame) -> pd.DataFrame:
    """기준 결과의 마지막 해 수치를 금리 상승 폭(shock_pp)별로 뽑고, 실제보다 늘어난 폭을 붙인다."""
    main_rows = shares[shares["variant"] == "main"]
    latest = main_rows[main_rows["year"] == main_rows["year"].max()].set_index("shock_pp").sort_index()
    return latest.assign(increase=latest["marginal_share"] - latest.loc[0, "marginal_share"])


def render_firm_risk_screen() -> None:
    """화면 2 전체를 위에서 아래 순서로 렌더링한다."""
    shares = load_screen2_data()
    latest = extract_latest(shares)
    year, first_year = int(latest["year"].iloc[0]), int(shares["year"].min())

    st.header("금리 상승과 한계기업 비중")
    st.markdown(
        "금리가 오르면 유가증권시장 비금융 기업 중 한계기업 비중이 얼마나 늘어나는지 계산했습니다. "
        "한계기업은 영업이익으로 이자를 다 내지 못한 해(이자보상배율 1 미만)가 3년 연속인 기업입니다. "
        f"아래는 {year}년 비중입니다."
    )

    # 1. 핵심 수치 3개
    for column, (shock, row) in zip(st.columns(3), latest.iterrows()):
        card = column.container(gap=None)
        card.metric(label=shock_name(shock), value=f"{row['marginal_share']:.1f}%")
        count = f"{int(row['n_marginal'])}개"
        card.caption(f"{count}, {row['increase']:.1f}%p 증가" if shock else f"{int(row['n_firms'])}개 중 {count}")

    # 2. 연도별 추이
    st.subheader("연도별 한계기업 비중")
    fig_year = plot_by_year(shares)
    st.pyplot(fig_year)
    plt.close(fig_year)
    st.caption(
        "금리가 3년 내내 그만큼 높았다고 가정했습니다. 고정금리 차입금에도 적용해 증가폭이 크게 나올 수 있고, "
        "금리가 올라 영업이익이 줄어드는 영향은 빠져 있습니다."
    )

    # 3. 조건을 하나씩 바꾼 비교
    st.subheader("조건을 바꿨을 때 늘어나는 폭")
    st.markdown(
        "조건을 하나씩만 바꿔 다시 계산했습니다. 점은 금리가 올랐을 때 비중이 늘어나는 폭, 점선은 기준값입니다. "
        f"{first_year}~{year}년 평균입니다."
    )
    fig_variants = plot_variants(shares)
    st.pyplot(fig_variants)
    plt.close(fig_variants)

    st.caption(
        "자료: 금융감독원 OpenDART. 계산: analysis/firm_risk.py, data/processed/firm_risk_share.csv. "
        "해석과 한계는 보고서 docs/report.md 3.4~3.5절에 있습니다."
    )
