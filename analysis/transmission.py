"""
분석 ①: 한국은행 기준금리 → 예금은행 신규취급액 대출금리 전달 분석

주 결과는 대출평균 금리로 낸다. 분석 ②의 비교에 쓰는 전달률은 기업대출 금리로 따로 추정한다(corporate).

추정식 (월별 차분 분포시차 회귀, 단위 %p):
    Δ loan_rate_t = α + Σ_{k=0..K} β_k · Δ base_rate_{t-k} + ε_t

사용법:
    python analysis/transmission.py
"""

import math
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.stats.stattools import durbin_watson

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "data" / "processed" / "ecos_monthly.csv"
COEFS_PATH = ROOT / "data" / "processed" / "transmission_coefs.csv"
TIMING_PATH = ROOT / "data" / "processed" / "transmission_timing.csv"

DEFAULT_START = "2008-03"
SPECS = [
    {"spec": "main", "loan_col": "loan_rate_avg", "sample_start": "2009-04", "k_list": (12, 6)},
    {"spec": "crisis_check", "loan_col": "loan_rate_avg", "sample_start": "2008-10", "k_list": (6,)},
    {"spec": "corporate", "loan_col": "loan_rate_corporate", "sample_start": "2009-04", "k_list": (12,)},
]


def load_series(loan_col: str, csv_path: Path = DATA_PATH, start_date: str = DEFAULT_START) -> pd.DataFrame:
    """ECOS 월별 CSV에서 기준금리와 신규 대출금리 한 열(loan_col)만 읽어 loan_rate 로 이름을 바꾸고 결측 행을 제거한다."""
    df = pd.read_csv(csv_path, usecols=["date", "base_rate", loan_col]).rename(columns={loan_col: "loan_rate"})
    df = df[df["date"] >= start_date].sort_values("date")
    df = df.dropna(subset=["base_rate", "loan_rate"]).reset_index(drop=True)

    dates = pd.to_datetime(df["date"], format="%Y-%m")
    expected = pd.date_range(dates.min(), dates.max(), freq="MS").strftime("%Y-%m").tolist()
    missing = sorted(set(expected) - set(df["date"]))
    if missing:
        raise ValueError(f"분석 시계열 중간에 빠진 월이 있습니다: {missing}")
    return df


def make_lagged(df: pd.DataFrame, K: int, sample_start: str | None = None) -> pd.DataFrame:
    """전월 대비 차분(Δ)과 기준금리 차분의 0..K 시차 열을 생성한 뒤 추정 시작일로 자른다."""
    out = pd.DataFrame({
        "date": df["date"],
        "d_loan": df["loan_rate"].diff(),
    })
    d_base = df["base_rate"].diff()
    for k in range(K + 1):
        out[f"d_base_lag{k}"] = d_base.shift(k)
    out = out.dropna().reset_index(drop=True)

    if sample_start is not None:
        first_avail = str(out["date"].iloc[0])
        if first_avail > sample_start:
            raise ValueError(
                f"K={K} 시차 구성 후 첫 유효 월({first_avail})이 "
                f"요청 추정 시작일({sample_start})보다 늦습니다."
            )
        out = out[out["date"] >= sample_start].reset_index(drop=True)
    return out


def fit_dl(df_lagged: pd.DataFrame, K: int, hac_lags: int):
    """분포시차 OLS 모형을 추정하고 Newey-West(HAC) 표준오차를 계산한다."""
    lag_cols = [f"d_base_lag{k}" for k in range(K + 1)]
    X = sm.add_constant(df_lagged[lag_cols], has_constant="add")
    y = df_lagged["d_loan"]
    return sm.OLS(y, X).fit(cov_type="HAC", cov_kwds={"maxlags": hac_lags})


def cumulative(result, K: int) -> pd.DataFrame:
    """시차별 계수·표준오차·p값과 누적 전달률 B_k 및 표준오차 sqrt(1'V1)를 계산한다."""
    lag_cols = [f"d_base_lag{k}" for k in range(K + 1)]
    params = result.params[lag_cols].to_numpy(dtype=float)
    bse = result.bse[lag_cols].to_numpy(dtype=float)
    pvalues = result.pvalues[lag_cols].to_numpy(dtype=float)
    cov = result.cov_params().loc[lag_cols, lag_cols].to_numpy(dtype=float)

    rows = []
    for k in range(K + 1):
        cum = float(params[: k + 1].sum())
        ones = np.ones(k + 1)
        cum_var = float(ones @ cov[: k + 1, : k + 1] @ ones)
        cum_se = float(np.sqrt(max(cum_var, 0.0)))
        rows.append({
            "k": k,
            "beta": float(params[k]),
            "se": float(bse[k]),
            "pvalue": float(pvalues[k]),
            "cum": cum,
            "cum_se": cum_se,
        })
    return pd.DataFrame(rows)


def timing(result, K: int) -> dict:
    """누적 전달률 50%·90% 첫 도달 시차(a)와 마지막 5% 유의 시차(b)를 계산한다."""
    cum_df = cumulative(result, K)
    B_K = float(cum_df.loc[cum_df["k"] == K, "cum"].iloc[0])

    if B_K <= 0:
        k_50 = pd.NA
        k_90 = pd.NA
    else:
        hit_50 = cum_df.loc[cum_df["cum"] >= 0.5 * B_K, "k"]
        hit_90 = cum_df.loc[cum_df["cum"] >= 0.9 * B_K, "k"]
        k_50 = int(hit_50.iloc[0]) if not hit_50.empty else pd.NA
        k_90 = int(hit_90.iloc[0]) if not hit_90.empty else pd.NA

    sig_ks = cum_df.loc[cum_df["pvalue"] < 0.05, "k"]
    last_sig_k = int(sig_ks.max()) if not sig_ks.empty else pd.NA
    return {"B_K": B_K, "k_50": k_50, "k_90": k_90, "last_sig_k": last_sig_k}


def change_after_first_month(result, K: int) -> dict:
    """1개월 누적(B_1) 뒤로 최종 누적(B_K)이 달라졌는지 검정한다.

    두 값의 차이는 2~K개월 계수의 합이다. 이 합이 0이라는 가설을 HAC 표준오차로 검정한다.
    """
    weights = pd.Series(0.0, index=result.params.index)
    weights[[f"d_base_lag{k}" for k in range(2, K + 1)]] = 1.0
    test = result.t_test(weights.to_numpy())
    return {"change_after_1m": float(np.squeeze(test.effect)), "change_after_1m_p": float(np.squeeze(test.pvalue))}


def newey_west_rule_of_thumb(n_obs: int) -> int:
    """유효 관측치 수 T에 대한 Newey-West 관행 시차 수 floor(4*(T/100)^(2/9))를 계산한다."""
    return math.floor(4 * (n_obs / 100) ** (2 / 9))


def main() -> None:
    coef_frames = []
    timing_rows = []
    hac_options_shown = False

    for spec_cfg in SPECS:
        spec_name = spec_cfg["spec"]
        req_start = spec_cfg["sample_start"]
        df = load_series(spec_cfg["loan_col"])
        print(f"\n[{spec_name}] {spec_cfg['loan_col']} (결측 제거 후): {len(df)}개월 ({df['date'].iloc[0]} ~ {df['date'].iloc[-1]})")
        for K in spec_cfg["k_list"]:
            lagged = make_lagged(df, K, sample_start=req_start)
            n_obs = len(lagged)
            sample_start = str(lagged["date"].iloc[0])
            sample_end = str(lagged["date"].iloc[-1])
            rule_lags = newey_west_rule_of_thumb(n_obs)

            for hac_lags in (rule_lags, 12):
                result = fit_dl(lagged, K, hac_lags)
                if not hac_options_shown:
                    print(f"statsmodels 버전: {sm.__version__}, HAC 옵션: {result.cov_kwds}")
                    hac_options_shown = True

                cum_df = cumulative(result, K)
                t_info = timing(result, K)
                r2 = float(result.rsquared)
                dw = float(durbin_watson(result.resid))

                cum_df.insert(0, "K", K)
                cum_df.insert(0, "spec", spec_name)
                cum_df["hac_lags"] = hac_lags
                cum_df["n_obs"] = n_obs
                cum_df["sample_start"] = sample_start
                cum_df["sample_end"] = sample_end
                coef_frames.append(cum_df)

                timing_rows.append({
                    "spec": spec_name,
                    "K": K,
                    "hac_lags": hac_lags,
                    "n_obs": n_obs,
                    "B_K": t_info["B_K"],
                    "k_50": t_info["k_50"],
                    "k_90": t_info["k_90"],
                    "last_sig_k": t_info["last_sig_k"],
                    "r2": r2,
                    "dw": dw,
                    **change_after_first_month(result, K),
                    # 표본에서 기준금리가 오른 달·내린 달 수. 추정에 쓰이는 정보는 이 달들에서 나온다
                    "n_base_up": int((lagged["d_base_lag0"] > 0).sum()),
                    "n_base_down": int((lagged["d_base_lag0"] < 0).sum()),
                })

                print(
                    f"\n[{spec_name} | K={K}, hac_lags={hac_lags}] 표본 {sample_start}~{sample_end} (T={n_obs}), "
                    f"R2={r2:.4f}, DW={dw:.4f}, B_K={t_info['B_K']:.4f}, "
                    f"k_50={t_info['k_50']}, k_90={t_info['k_90']}, last_sig_k={t_info['last_sig_k']}"
                )
                print(cum_df[["k", "beta", "se", "pvalue", "cum", "cum_se"]].to_string(index=False))

    coefs_out = pd.concat(coef_frames, ignore_index=True)
    coefs_out = coefs_out[[
        "spec", "K", "k", "beta", "se", "pvalue", "cum", "cum_se",
        "hac_lags", "n_obs", "sample_start", "sample_end",
    ]]
    timing_out = pd.DataFrame(timing_rows)
    timing_out = timing_out[[
        "spec", "K", "hac_lags", "n_obs", "B_K", "k_50", "k_90", "last_sig_k", "r2", "dw",
        "change_after_1m", "change_after_1m_p", "n_base_up", "n_base_down",
    ]]
    for col in ("k_50", "k_90", "last_sig_k"):
        timing_out[col] = timing_out[col].astype("Int64")

    COEFS_PATH.parent.mkdir(parents=True, exist_ok=True)
    coefs_out.to_csv(COEFS_PATH, index=False, encoding="utf-8")
    timing_out.to_csv(TIMING_PATH, index=False, encoding="utf-8")

    print("\n=== 전달 시점 요약 (transmission_timing.csv) ===")
    print(timing_out.to_string(index=False))

    main_meta = coefs_out[coefs_out["spec"] == "main"][["K", "n_obs", "sample_start", "sample_end"]].drop_duplicates()
    same_n = main_meta["n_obs"].nunique() == 1
    same_period = main_meta[["sample_start", "sample_end"]].drop_duplicates().shape[0] == 1
    print(f"\n=== main 공통 표본 확인 (same_n_obs={same_n}, same_period={same_period}) ===")
    print(main_meta.to_string(index=False))

    k6_beta0 = coefs_out[(coefs_out["K"] == 6) & (coefs_out["k"] == 0)][
        ["spec", "hac_lags", "sample_start", "sample_end", "beta"]
    ].rename(columns={"beta": "beta_0"})
    k6_cmp = k6_beta0.merge(
        timing_out[timing_out["K"] == 6][["spec", "hac_lags", "n_obs", "B_K", "k_50", "k_90", "last_sig_k", "r2", "dw"]],
        on=["spec", "hac_lags"],
    )
    print("\n=== main (K=6) vs crisis_check (K=6) 비교 ===")
    print(k6_cmp.to_string(index=False))
    print(f"\n저장 완료: {COEFS_PATH}, {TIMING_PATH}")


if __name__ == "__main__":
    main()
