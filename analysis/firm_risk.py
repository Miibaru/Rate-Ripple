"""
분석 ②: 금리 상승 → 상장사 한계기업 비중

정의 (사용자 확정, 2026-12-25):
    이자보상배율 = 영업이익 / (이자 + 연말 차입금 × 금리 상승 폭)
    한계기업     = 이자보상배율 1 미만이 3년 연속인 기업. 금리는 3년 모두 올랐다고 보고, 영업이익은 그대로 둔다
    비중의 분모  = 3년 자료가 모두 있는 기업
금융 자회사 이자가 섞인 보고서는 그해만 뺀다. 비교는 기준에서 조건을 하나씩만 바꾼다.

사용법:
    python analysis/firm_risk.py
"""

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data" / "processed"
FIRM_YEAR_PATH = PROCESSED / "dart_firm_year.csv"
CORP_PATH = PROCESSED / "dart_corp.csv"
FINANCIAL_ITEMS_PATH = PROCESSED / "dart_review" / "financial_items.csv"
TIMING_PATH = PROCESSED / "transmission_timing.csv"
SHARE_PATH = PROCESSED / "firm_risk_share.csv"
EXCLUDED_PATH = PROCESSED / "firm_risk_excluded.csv"
PROFILE_PATH = PROCESSED / "firm_risk_profile.csv"
NEW_BELOW_PATH = PROCESSED / "firm_risk_new_below.csv"
DELISTED_LIST_PATH = PROCESSED / "kind_delisted_grouped.csv"
DELISTED_PATH = PROCESSED / "firm_risk_delisted.csv"
CHECKS_PATH = PROCESSED / "firm_risk_checks.csv"

SHOCKS_PP = (0, 1, 2)  # 금리 상승 폭 (%p)
YEARS_IN_ROW = 3
HOLDING_INDUTY_CODES = ("649", "64992", "64999")  # collect_dart.py 와 같은 지주회사 업종코드

# 금융업 항목(예수부채, 금융업채권 등)이 자산총계에서 차지하는 비중이 이 값 이상이면 뺀다
FINANCIAL_SHARE = 0.03
# 재무상태표에 금융업 이름이 없어 원문·현금흐름표를 보고 더한 보고서 (고유번호, 기업, 연도, 근거)
FINANCIAL_EXTRA = [
    ("00176914", "(주)다우기술", 2015, "고객 돈이 '예수금'으로 적혀 있음"),
    ("00176914", "(주)다우기술", 2016, "고객 돈이 '예수금'으로 적혀 있음"),
    ("00176914", "(주)다우기술", 2017, "고객 돈이 '예수금'으로 적혀 있음"),
    ("00120526", "롯데쇼핑(주)", 2015, "현금흐름표에 금융업수익·금융업비용이 있음"),
    ("00120526", "롯데쇼핑(주)", 2016, "현금흐름표에 금융업수익·금융업비용이 있음"),
    ("00108977", "(주)대구백화점", 2019, "현금흐름표에 예수부채의 증가·감소가 있음"),
]
# 금융 자회사 이자가 섞였을 수 있지만 항목 이름으로 확인하지 못해 그대로 둔 보고서 (고유번호, 연도)
UNCLEAR_FINANCIAL = [("00164830", 2015), ("00164830", 2016), ("00164830", 2017), ("00120526", 2017), ("00120562", 2019)]

VARIANTS = {
    "main": "기준",
    "no_bonds": "사채 제외",
    "pass_through": "기업대출 전달률 적용",
    "paid_only": "현금으로 낸 이자만 사용",
    "cfs_only": "연결재무제표만 사용",
    "no_holding": "지주회사 제외",
    "with_financial": "금융 자회사 포함",
}


def load_firm_year(path: Path = FIRM_YEAR_PATH) -> pd.DataFrame:
    """영업이익이 있는 보고서만 읽는다. 금액은 원 단위다 (달러로 작성한 보고서는 달러)."""
    df = pd.read_csv(path, encoding="utf-8-sig", dtype={"corp_code": str, "stock_code": str})
    df = df[df["fs_div"].notna() & df["op_income"].notna()].reset_index(drop=True)
    if df.duplicated(["corp_code", "year"]).any():
        raise ValueError("같은 기업·연도의 보고서가 두 번 들어 있습니다")
    return df


def find_financial_reports(firm_year: pd.DataFrame, path: Path = FINANCIAL_ITEMS_PATH) -> pd.DataFrame:
    """금융 자회사 이자가 섞인 보고서 목록을 만든다 (금융업 항목 비중 기준 + 원문을 보고 더한 보고서)."""
    cols = ["corp_code", "corp_name", "year", "share", "reason"]
    items = pd.read_csv(path, encoding="utf-8-sig", dtype={"corp_code": str})
    by_rule = items[items["share"] >= FINANCIAL_SHARE].assign(
        reason=f"금융업 항목이 자산총계의 {FINANCIAL_SHARE:.0%} 이상"
    )
    extra = pd.DataFrame(FINANCIAL_EXTRA, columns=["corp_code", "corp_name", "year", "reason"])
    known = pd.MultiIndex.from_frame(firm_year[["corp_code", "corp_name", "year"]])
    if not pd.MultiIndex.from_frame(extra[["corp_code", "corp_name", "year"]]).isin(known).all():
        raise ValueError("FINANCIAL_EXTRA 의 보고서를 dart_firm_year.csv 에서 찾지 못했습니다")
    both = pd.concat([by_rule[cols], extra.reindex(columns=cols)], ignore_index=True)
    return both.drop_duplicates(["corp_code", "year"]).sort_values(["corp_name", "year"]).reset_index(drop=True)


def load_pass_through(path: Path = TIMING_PATH) -> float:
    """분석 ①에서 기업대출 금리로 추정한(corporate, K=12) 12개월 누적 전달률을 읽는다."""
    timing = pd.read_csv(path)
    return float(timing.loc[(timing["spec"] == "corporate") & (timing["K"] == 12), "B_K"].iloc[0])


def is_below_one(df: pd.DataFrame, rate_up: float) -> pd.Series:
    """금리가 rate_up 만큼 오른 뒤 이자보상배율이 1 미만인지 판정한다. 오른 금리는 exposed 금액에 적용한다.

    차입금과 이자가 모두 없으면 1 미만으로 보지 않는다.
    차입금은 있는데 이자를 못 찾은 보고서는 영업손실일 때만 1 미만으로 본다.
    """
    below = df["op_income"] < df["interest"] + df["exposed"] * rate_up
    loss_with_debt = (df["borrowings"] > 0) & (df["op_income"] < 0)
    return below.where(df["interest"] > 0, loss_with_debt).astype(bool)


def judge_reports(df: pd.DataFrame, rate_up: float) -> pd.DataFrame:
    """보고서마다 그해 1 미만인지(below), 3년 자료가 모두 있는지(has_3y), 한계기업인지(marginal) 붙인다."""
    return mark_marginal(df, is_below_one(df, rate_up))


def mark_marginal(df: pd.DataFrame, below_one: pd.Series) -> pd.DataFrame:
    """그해 1 미만 여부(below_one)를 받아 3년 연속인지 판정한다."""
    out = df[["corp_code", "corp_name", "year"]].copy()
    out["below"] = below_one
    below = out.set_index(["corp_code", "year"])["below"]
    past = [
        below.reindex(pd.MultiIndex.from_arrays([out["corp_code"], out["year"] - k])).to_numpy(dtype=object)
        for k in range(YEARS_IN_ROW)
    ]
    out["has_3y"] = np.all([pd.notna(p) for p in past], axis=0)
    out["marginal"] = out["has_3y"] & np.all([p == True for p in past], axis=0)  # noqa: E712 (빈칸이 섞인 배열)
    return out


def apply_variant(
    firm_year: pd.DataFrame, variant: str, financial: pd.DataFrame, holding_codes: set[str], pass_through: float,
) -> tuple[pd.DataFrame, float]:
    """기준에서 조건을 하나만 바꾼 표와, 금리 상승 폭에 곱할 값을 반환한다."""
    df = firm_year.assign(interest=firm_year["interest_used"], exposed=firm_year["borrowings"])
    if variant != "with_financial":
        keys = pd.MultiIndex.from_frame(financial[["corp_code", "year"]])
        df = df[~pd.MultiIndex.from_frame(df[["corp_code", "year"]]).isin(keys)]
    if variant == "no_bonds":
        # 사채만 적힌 줄만 뺀다. 차입금과 섞인 줄은 나눌 수 없어 그대로 둔다
        df = df.assign(exposed=df["borrowings"] - df["bonds"].fillna(0))
    elif variant == "paid_only":
        # 이자가 있는 보고서인데 이자의 지급이 없으면 자료가 없는 것으로 본다
        df = df[df["interest_paid"].notna() | ~(df["interest_used"] > 0)]
        df = df.assign(interest=df["interest_paid"].where(df["interest_used"] > 0, df["interest_used"]))
    elif variant == "cfs_only":
        df = df[df["fs_div"] == "CFS"]
    elif variant == "no_holding":
        df = df[~df["corp_code"].isin(holding_codes)]
    return df.reset_index(drop=True), pass_through if variant == "pass_through" else 1.0


def summarize(judged: pd.DataFrame) -> pd.DataFrame:
    """연도마다 한계기업 비중(3년 연속)과 그해 1 미만 비중을 센다 (비중은 %)."""
    by_year = judged.groupby("year").agg(
        n_firms=("has_3y", "sum"), n_marginal=("marginal", "sum"),
        n_reports=("below", "size"), n_below=("below", "sum"),
    )
    by_year["marginal_share"] = by_year["n_marginal"] / by_year["n_firms"].where(by_year["n_firms"] > 0) * 100
    by_year["below_share"] = by_year["n_below"] / by_year["n_reports"] * 100
    return by_year.reset_index()


def run_variants(firm_year: pd.DataFrame, financial: pd.DataFrame, holding_codes: set[str], pass_through: float) -> pd.DataFrame:
    """기준과 비교 6가지를 금리 상승 폭마다 계산해 한 표로 합친다."""
    frames = []
    for variant, label in VARIANTS.items():
        df, scale = apply_variant(firm_year, variant, financial, holding_codes, pass_through)
        for shock in SHOCKS_PP:
            table = summarize(judge_reports(df, shock / 100 * scale))
            table.insert(0, "shock_pp", shock)
            table.insert(0, "label", label)
            table.insert(0, "variant", variant)
            frames.append(table)
    cols = ["variant", "label", "shock_pp", "year", "n_firms", "n_marginal", "marginal_share",
            "n_reports", "n_below", "below_share"]
    return pd.concat(frames, ignore_index=True)[cols]


def profile_marginal(df: pd.DataFrame) -> pd.DataFrame:
    """기준 결과의 한계기업이 해마다 어떤 기업인지 센다 (해석용).

    n_stayed·n_entered·n_left 는 전년과 비교해 남은·들어온·빠진 기업이다(첫해는 빈칸). n_left_no_data 는
    빠진 기업 중 그해 자료가 없는 기업이고, 나머지는 배율이 1 이상으로 올라왔다. n_loss_3y 는 3년 모두 영업손실인 기업이다.
    n_added_1pp 는 금리 +1%p 에서 새로 한계기업이 되는 기업, n_added_near 는 그중 3년 가운데 한 해만 1 이상이던 기업이다.
    """
    keys = pd.MultiIndex.from_frame(df[["corp_code", "year"]])
    now, up = (judge_reports(df, shock / 100).set_index(keys) for shock in (0, 1))
    loss = pd.Series((df["op_income"] < 0).to_numpy(), index=keys)

    def count_3y(flags: pd.Series, codes: set[str], year: int) -> pd.Series:
        """기업마다 최근 3년 중 flags 가 참인 해를 센다."""
        return pd.Series({c: sum(bool(flags[(c, year - k)]) for k in range(YEARS_IN_ROW)) for c in codes}, dtype="int64")

    def marginal_codes(table: pd.DataFrame, year: int) -> set[str]:
        return set(table.loc[table["marginal"] & (table["year"] == year), "corp_code"])

    rows = []
    for year in sorted(now.loc[now["has_3y"], "year"].unique()):
        codes, before = marginal_codes(now, year), marginal_codes(now, year - 1)
        added = marginal_codes(up, year) - codes
        rows.append({
            "year": year, "n_marginal": len(codes), "n_stayed": len(codes & before),
            "n_entered": len(codes - before), "n_left": len(before - codes),
            "n_left_no_data": sum((code, year) not in now.index for code in before - codes),
            "n_loss_3y": int((count_3y(loss, codes, year) == YEARS_IN_ROW).sum()),
            "n_added_1pp": len(added),
            "n_added_near": int((count_3y(now["below"], added, year) == YEARS_IN_ROW - 1).sum()),
        })
    out = pd.DataFrame(rows)
    moves = ["n_stayed", "n_entered", "n_left", "n_left_no_data"]
    out[moves] = out[moves].astype("Int64").where(out["year"] > out["year"].min())
    return out


def count_new_below(judged: pd.DataFrame) -> pd.DataFrame:
    """해마다 이자보상배율이 새로 1 미만이 된 기업(전년은 1 이상)과, 그중 2년 뒤까지 이어져 한계기업이 된 기업을 센다."""
    below = judged.pivot(index="corp_code", columns="year", values="below")
    last_year = below.columns.max()
    rows = []
    for year in below.columns[1:]:
        new = (below[year] == True) & (below[year - 1] == False)  # noqa: E712 (자료가 없는 해는 빈칸)
        lasted = pd.NA
        if year + 2 <= last_year:
            lasted = int((new & (below[year + 1] == True) & (below[year + 2] == True)).sum())  # noqa: E712
        rows.append({"year": year, "n_new_below": int(new.sum()), "n_lasted_3y": lasted})
    return pd.DataFrame(rows).astype({"n_lasted_3y": "Int64"})


def compare_without_delisted(judged: pd.DataFrame, delisted_codes: set[str]) -> pd.DataFrame:
    """나중에 상장폐지된 기업을 빼면 한계기업 비중이 얼마나 달라지는지 해마다 비교한다 (생존편향 확인용)."""
    valid = judged[judged["has_3y"]]
    is_delisted = valid["corp_code"].isin(delisted_codes)
    out = pd.DataFrame({
        "n_firms": valid.groupby("year").size(),
        "marginal_share": valid.groupby("year")["marginal"].mean() * 100,
        "n_delisted": is_delisted.groupby(valid["year"]).sum(),
        "n_delisted_marginal": (is_delisted & valid["marginal"]).groupby(valid["year"]).sum(),
        "share_without_delisted": valid[~is_delisted].groupby("year")["marginal"].mean() * 100,
    })
    return out.reset_index()


def check_debt_free_loss(df: pd.DataFrame) -> dict:
    """이자도 차입금도 없는 적자 보고서를 세고, 이들도 1 미만으로 보면 마지막 해 비중이 얼마가 되는지 계산한다."""
    debt_free_loss = (df["op_income"] < 0) & ~(df["interest"] > 0) & ~(df["borrowings"] > 0)
    last = summarize(mark_marginal(df, is_below_one(df, 0) | debt_free_loss)).iloc[-1]
    return {"debt_free_loss_reports": int(debt_free_loss.sum()), "share_if_debt_free_loss_counted": last["marginal_share"]}


def check_interest_basis(df: pd.DataFrame) -> dict:
    """이자비용과 이자의 지급이 모두 있는 보고서에서, 어느 쪽을 써도 1 미만 판정이 같은 비율(%)을 계산한다."""
    expense = df["interest_expense"].where(df["interest_expense"] > 0, df["interest_expense_cf"])
    both = (expense > 0) & (df["interest_paid"] > 0)
    same = (df["op_income"] < expense) == (df["op_income"] < df["interest_paid"])
    return {"both_interest_reports": int(both.sum()), "same_judgement_share": same[both].mean() * 100}


def check_unclear_financial(df: pd.DataFrame) -> dict:
    """UNCLEAR_FINANCIAL 을 뺐을 때 한계기업 비중이 가장 크게 바뀌는 폭(%p)을 금리 상승 폭마다 계산한다."""
    unclear = pd.MultiIndex.from_frame(df[["corp_code", "year"]]).isin(UNCLEAR_FINANCIAL)
    if unclear.sum() != len(UNCLEAR_FINANCIAL):
        raise ValueError("UNCLEAR_FINANCIAL 의 보고서를 모두 찾지 못했습니다")
    out = {"unclear_financial_reports": int(unclear.sum())}
    for shock in SHOCKS_PP:
        with_, without = (summarize(judge_reports(d, shock / 100)).set_index("year")["marginal_share"] for d in (df, df[~unclear]))
        out[f"max_change_without_unclear_{shock}pp"] = (with_ - without).abs().max()
    return out


def check_estimated_borrowings(df: pd.DataFrame) -> dict:
    """어림한 차입금에는 금리 상승을 적용하지 않고 다시 판정해, 한계기업 판정이 달라지는 보고서를 센다."""
    estimated = df["borrowings_source"] == "EST"
    fixed = df.assign(exposed=df["exposed"].where(~estimated, 0.0))
    out = {"estimated_borrowings_reports": int(estimated.sum())}
    for shock in SHOCKS_PP[1:]:
        before, after = (judge_reports(d, shock / 100)["marginal"] for d in (df, fixed))
        out[f"changed_without_estimated_{shock}pp"] = int((before != after).sum())
    return out


def check_never_judged(judged: pd.DataFrame, path: Path = FIRM_YEAR_PATH) -> dict:
    """표본에 있지만 3년 자료를 채우지 못하고 상장폐지돼 한 번도 판정되지 않은 기업을 센다."""
    sample = pd.read_csv(path, encoding="utf-8-sig", dtype=str, usecols=["corp_code", "stock_code"]).drop_duplicates()
    delisted = pd.read_csv(DELISTED_LIST_PATH, encoding="utf-8-sig", dtype=str)["stock_code"]
    never = sample[~sample["corp_code"].isin(judged.loc[judged["has_3y"], "corp_code"])]
    return {"delisted_before_3y_firms": never.loc[never["stock_code"].isin(delisted), "corp_code"].nunique()}


def print_results(shares: pd.DataFrame) -> None:
    """기준 결과의 연도별 비중과, 비교 6가지의 마지막 해·기간 평균 비중을 출력한다."""
    main_rows = shares[shares["variant"] == "main"]
    for value, title in (("marginal_share", "한계기업 비중 (3년 연속 1 미만, %)"), ("below_share", "그해 1 미만 비중 (%)")):
        table = main_rows.pivot(index="year", columns="shock_pp", values=value).dropna()
        table.columns = [f"+{c}%p" if c else "실제" for c in table.columns]
        print(f"\n=== 기준: {title} ===")
        print(table.round(1).to_string())

    valid = shares.dropna(subset=["marginal_share"])
    last = valid[valid["year"] == valid["year"].max()]
    print("\n=== 비교: 한계기업 비중 (%) — 마지막 해 / 기간 평균 ===")
    order = list(VARIANTS.values())
    table = pd.concat({
        f"{last['year'].iloc[0]}년": last.pivot(index="label", columns="shock_pp", values="marginal_share"),
        "평균": valid.pivot_table(index="label", columns="shock_pp", values="marginal_share", aggfunc="mean"),
    }, axis=1).loc[order]
    print(table.round(1).to_string())


def main() -> None:
    firm_year = load_firm_year()
    financial = find_financial_reports(firm_year)
    corp = pd.read_csv(CORP_PATH, encoding="utf-8-sig", dtype=str)
    holding_codes = set(corp.loc[corp["induty_code"].isin(HOLDING_INDUTY_CODES), "corp_code"])
    pass_through = load_pass_through()

    print(f"보고서 {len(firm_year)}건, 금융 자회사가 있어 빼는 보고서 {len(financial)}건({financial['corp_code'].nunique()}개 기업)")
    print(f"지주회사 {len(holding_codes)}개, 기업대출 전달률 {pass_through:.3f}")

    shares = run_variants(firm_year, financial, holding_codes, pass_through)
    financial.to_csv(EXCLUDED_PATH, index=False, encoding="utf-8-sig")
    shares.to_csv(SHARE_PATH, index=False, encoding="utf-8-sig")
    print_results(shares)

    base, _ = apply_variant(firm_year, "main", financial, holding_codes, pass_through)
    profile = profile_marginal(base)
    profile.to_csv(PROFILE_PATH, index=False, encoding="utf-8-sig")
    print("\n=== 기준: 한계기업의 구성 (개) ===")
    print(profile.to_string(index=False))

    judged = judge_reports(base, 0)
    new_below = count_new_below(judged)
    new_below.to_csv(NEW_BELOW_PATH, index=False, encoding="utf-8-sig")
    print("\n=== 기준: 새로 1 미만이 된 기업과 3년 이어진 기업 (개) ===")
    print(new_below.to_string(index=False))

    delisted_stocks = set(pd.read_csv(DELISTED_LIST_PATH, encoding="utf-8-sig", dtype=str)["stock_code"])
    delisted_codes = set(firm_year.loc[firm_year["stock_code"].isin(delisted_stocks), "corp_code"])
    without = compare_without_delisted(judged, delisted_codes)
    without.to_csv(DELISTED_PATH, index=False, encoding="utf-8-sig")
    print("\n=== 기준: 상장폐지된 기업을 뺀 한계기업 비중 (%) ===")
    print(without.round(1).to_string(index=False))
    drop = (without["marginal_share"] - without["share_without_delisted"]).mean()
    print(f"평균 차이 {drop:.2f}%p")

    checks = (check_debt_free_loss(base) | check_interest_basis(base) | check_unclear_financial(base)
              | check_estimated_borrowings(base) | check_never_judged(judged))
    pd.Series(checks, name="value").rename_axis("check").to_csv(CHECKS_PATH, encoding="utf-8-sig")
    print("\n=== 기준: 방법을 확인한 값 ===")
    for name, value in checks.items():
        print(f"{name}: {value:.3f}" if isinstance(value, float) else f"{name}: {value}")
    print(f"\n저장 완료: {SHARE_PATH}, {EXCLUDED_PATH}, {PROFILE_PATH}, {NEW_BELOW_PATH}, {DELISTED_PATH}, {CHECKS_PATH}")


if __name__ == "__main__":
    main()
