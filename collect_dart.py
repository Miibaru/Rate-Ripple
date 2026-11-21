"""
DART·KRX 상장사 재무 데이터 수집기 (분석 ②)

사용법
  python collect_dart.py members [--years 2015 | 2015-2025]   # 1단계: 연도별 KOSPI 구성
  python collect_dart.py crosscheck                            # 2단계: KIND 폐지 목록 대조
  python collect_dart.py corps [--limit N]                     # 3·4단계: 매핑 + 업종 필터
  python collect_dart.py fs [--years ...] [--limit N] [--max-minutes 120]  # 5단계: 재무제표 원자료
  python collect_dart.py dump <corp_code> <year>               # 계정 매핑 확인용 원자료 출력
  python collect_dart.py extract                               # 6단계: 계정 추출

인증키(DART_API_KEY, KRX_ID, KRX_PW)는 환경변수에서 먼저 읽고,
없을 때만 저장소 루트의 .env 파일에서 읽습니다.
"""

import argparse
import contextlib
import io
import os
import sqlite3
import sys
from pathlib import Path
from typing import Callable, Iterable, TypeVar

import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "data.db"
PROCESSED_DIR = DATA_DIR / "processed"
REVIEW_DIR = PROCESSED_DIR / "dart_review"
KOSPI_MEMBERS_CSV = PROCESSED_DIR / "kospi_members.csv"
KIND_DELISTED_PATH = ROOT / "inputs" / "kind_delisted.xls"
KIND_GROUPED_CSV = PROCESSED_DIR / "kind_delisted_grouped.csv"
DELIST_RULES_CSV = REVIEW_DIR / "delist_reason_rules.csv"
CROSSCHECK_MISMATCH_CSV = REVIEW_DIR / "crosscheck_mismatch.csv"

DEFAULT_YEARS = "2015-2025"
DEFAULT_MAX_MINUTES = 120
KOSPI_INDEX_CODE = "1001"

# 사용자 확정(02-6, 2026-11-21): 폐지사유 문자열 → 3분류 (부실 / 합병·지주전환 / 자진·기타)
# 참고: '해산 사유 발생' 30건에는 합병 외 파산(117930 한진해운)·펀드/리츠 해산이 일부 혼재하며 보고서 한계로 명시
DELIST_REASON_MAP: dict[str, str] = {
    "감사의견 의견거절": "부실",
    "감사의견 의견거절 2년 계속": "부실",
    "기업의 계속성, 경영의 투명성 및 기타 공익과 투자자 보호 등을 종합적으로 고려하여 상장폐지 기준에 해당한다고 결정": "부실",
    "자본전액잠식": "부실",
    "감사의견 부적정": "부실",
    "시가총액 미달": "부실",
    "매출액 미달 2년 계속": "부실",
    "해산 사유 발생": "합병·지주전환",
    "지주회사(최대주주등)의 완전자회사화 등": "합병·지주전환",
    "신청에 의한 상장폐지": "자진·기타",
    "존속기간 만료": "자진·기타",
    "SPAC 상장예비심사청구서 미제출 등": "자진·기타",
}

T = TypeVar("T")


class DartCollectError(Exception):
    """수집 과정의 오류(비밀값은 생성 전에 마스킹한다)."""


# ── 키 읽기 · 비밀값 마스킹 ──────────────────────────────────────
def load_env_file(env_path: Path = ROOT / ".env") -> dict[str, str]:
    """저장소 루트의 .env 파일에서 KEY=VALUE 쌍을 읽는다 (python-dotenv 미사용)."""
    values: dict[str, str] = {}
    if not env_path.exists():
        return values
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key:
            values[key] = val
    return values


def load_secrets(*names: str, env_path: Path = ROOT / ".env") -> dict[str, str]:
    """환경변수를 먼저 읽고, 없을 때만 .env 에서 읽는다. 누락 시 키 이름만 말하고 종료."""
    file_env: dict[str, str] | None = None
    found: dict[str, str] = {}
    missing: list[str] = []

    for name in names:
        val = os.environ.get(name, "").strip()
        if not val:
            if file_env is None:
                file_env = load_env_file(env_path)
            val = file_env.get(name, "").strip()
        if not val:
            missing.append(name)
        else:
            found[name] = val

    if missing:
        names_text = ", ".join(missing)
        sys.exit(
            f"필요한 인증키가 없습니다: {names_text}. "
            f"환경변수(GitHub Actions Secrets) 또는 .env 파일에 설정해 주세요."
        )
    return found


def mask_secrets(text: object, secret_values: Iterable[str]) -> str:
    """문자열에 포함된 비밀값을 모두 *** 로 가린다."""
    result = str(text)
    for secret in secret_values:
        if secret:
            result = result.replace(secret, "***")
    return result


def run_masked(fn: Callable[[], T], secret_values: Iterable[str]) -> T:
    """외부 라이브러리 호출 중 stdout/stderr 에 출력되는 비밀값을 마스킹해 전달한다."""
    secrets_tuple = tuple(s for s in secret_values if s)
    out_buf = io.StringIO()
    err_buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
            return fn()
    except Exception as exc:
        raise DartCollectError(mask_secrets(exc, secrets_tuple)) from None
    finally:
        captured_out = out_buf.getvalue()
        if captured_out:
            sys.stdout.write(mask_secrets(captured_out, secrets_tuple))
            sys.stdout.flush()
        captured_err = err_buf.getvalue()
        if captured_err:
            sys.stderr.write(mask_secrets(captured_err, secrets_tuple))
            sys.stderr.flush()


# ── 옵션 파싱 ────────────────────────────────────────────────────
def parse_years(spec: str) -> list[int]:
    """'2015' 또는 '2015-2025' 형식의 연도 인자를 정렬된 정수 목록으로 변환한다."""
    text = spec.strip()
    if "-" in text:
        parts = text.split("-")
        if len(parts) != 2 or not all(p.isdigit() and len(p) == 4 for p in parts):
            raise ValueError(f"연도 형식이 올바르지 않습니다: {spec} (예: 2015 또는 2015-2025)")
        start, end = int(parts[0]), int(parts[1])
        if start > end:
            raise ValueError(f"시작 연도가 끝 연도보다 큽니다: {spec}")
        return list(range(start, end + 1))

    if not (text.isdigit() and len(text) == 4):
        raise ValueError(f"연도 형식이 올바르지 않습니다: {spec} (예: 2015 또는 2015-2025)")
    return [int(text)]


# ── SQLite DB ────────────────────────────────────────────────────
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS krx_kospi_members (
    year INTEGER,
    ref_date TEXT,
    stock_code TEXT,
    name TEXT,
    PRIMARY KEY (year, stock_code)
);

CREATE TABLE IF NOT EXISTS kind_delisted (
    stock_code TEXT,
    name TEXT,
    delist_date TEXT,
    reason TEXT,
    reason_group TEXT,
    PRIMARY KEY (stock_code, delist_date)
);

CREATE TABLE IF NOT EXISTS dart_corp (
    corp_code TEXT PRIMARY KEY,
    corp_name TEXT,
    stock_code TEXT,
    corp_cls TEXT,
    induty_code TEXT,
    fetched_at TEXT
);

CREATE TABLE IF NOT EXISTS dart_fs_raw (
    corp_code TEXT,
    bsns_year INTEGER,
    fs_div TEXT,
    sj_div TEXT,
    account_id TEXT,
    account_nm TEXT,
    thstrm_amount TEXT,
    ord INTEGER,
    PRIMARY KEY (corp_code, bsns_year, fs_div, sj_div, account_id, account_nm, ord)
);

CREATE TABLE IF NOT EXISTS dart_fetch_log (
    corp_code TEXT,
    bsns_year INTEGER,
    fs_div TEXT,
    status TEXT,
    message TEXT,
    fetched_at TEXT,
    PRIMARY KEY (corp_code, bsns_year, fs_div)
);

CREATE TABLE IF NOT EXISTS dart_firm_year (
    corp_code TEXT,
    year INTEGER,
    op_income INTEGER,
    interest_expense INTEGER,
    interest_paid INTEGER,
    interest_used INTEGER,
    interest_source TEXT,
    borrowings INTEGER,
    PRIMARY KEY (corp_code, year)
);
"""


def connect_db(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """SQLite DB 를 열고 스키마를 초기화한다."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db_path)
    init_db(con)
    return con


def init_db(con: sqlite3.Connection) -> None:
    """지시서 02 의 6개 테이블을 생성한다."""
    con.executescript(SCHEMA_SQL)
    con.commit()


# ── 1단계: 연도별 KOSPI 구성 (pykrx) ─────────────────────────────
def prepare_krx_credentials() -> tuple[object, object, tuple[str, ...]]:
    """KRX_ID, KRX_PW 를 환경변수에 넣은 뒤 pykrx 를 import 한다."""
    creds = load_secrets("KRX_ID", "KRX_PW")
    secret_values = (creds["KRX_ID"], creds["KRX_PW"])
    os.environ["KRX_ID"] = creds["KRX_ID"]
    os.environ["KRX_PW"] = creds["KRX_PW"]

    def _import_pykrx():
        from pykrx import stock
        from pykrx.website import krx as krx_web
        return stock, krx_web

    stock_mod, krx_web = run_masked(_import_pykrx, secret_values)
    return stock_mod, krx_web, secret_values


def get_year_end_trading_day(stock_mod, year: int, secret_values: tuple[str, ...]) -> str:
    """해당 연도 12월 KOSPI 지수 일별 데이터의 마지막 거래일(YYYYMMDD)을 구한다."""
    start = f"{year}1201"
    end = f"{year}1231"
    df = run_masked(
        lambda: stock_mod.get_index_ohlcv_by_date(start, end, KOSPI_INDEX_CODE),
        secret_values,
    )
    if df is None or df.empty:
        raise DartCollectError(
            f"{year}년 12월 KOSPI 지수 일별 데이터가 비어 있습니다 "
            "(KRX 로그인 실패, 해외 IP 차단, 또는 API 응답 오류 가능)."
        )
    last_dt = pd.to_datetime(df.index).max()
    return last_dt.strftime("%Y%m%d")


def fetch_kospi_members(
    stock_mod,
    krx_web,
    year: int,
    secret_values: tuple[str, ...],
) -> tuple[str, pd.DataFrame]:
    """연도 말 마지막 거래일의 KOSPI 종목코드·이름을 수집한다."""
    ref_yyyymmdd = get_year_end_trading_day(stock_mod, year, secret_values)
    ref_iso = f"{ref_yyyymmdd[:4]}-{ref_yyyymmdd[4:6]}-{ref_yyyymmdd[6:8]}"

    tickers = run_masked(
        lambda: stock_mod.get_market_ticker_list(ref_yyyymmdd, market="KOSPI"),
        secret_values,
    )
    if not tickers:
        raise DartCollectError(
            f"{year}년({ref_iso}) KOSPI 종목 목록이 비어 있습니다 "
            "(KRX 로그인 실패 또는 응답 차단 가능)."
        )

    historical_names: pd.Series | None = None
    rows: list[dict[str, object]] = []
    fallback_count = 0

    for code in tickers:
        code_str = str(code).strip()
        raw_name = run_masked(
            lambda c=code_str: stock_mod.get_market_ticker_name(c),
            secret_values,
        )
        name = raw_name.strip() if isinstance(raw_name, str) else ""

        # 폐지 종목 등으로 get_market_ticker_name 이 빈 값/DataFrame 을 돌려주면 기준일 시세 표에서 보완
        if not name:
            if historical_names is None:
                series = run_masked(
                    lambda: krx_web.get_market_ticker_and_name(ref_yyyymmdd, market="KOSPI"),
                    secret_values,
                )
                historical_names = series if isinstance(series, pd.Series) else pd.Series(dtype=str)
            if code_str in historical_names.index:
                val = historical_names.loc[code_str]
                name = str(val).strip() if pd.notna(val) else ""
                if name:
                    fallback_count += 1

        rows.append({
            "year": year,
            "ref_date": ref_iso,
            "stock_code": code_str,
            "name": name,
        })

    if fallback_count:
        print(f"  (참고: 기준일 시세 표로 종목명 보완 {fallback_count}건 — 폐지 종목 등)")
    return ref_iso, pd.DataFrame(rows)


def save_kospi_members(con: sqlite3.Connection, df: pd.DataFrame) -> None:
    """수집한 연도별 KOSPI 구성 종목을 krx_kospi_members 테이블에 저장한다."""
    con.executemany(
        "INSERT OR REPLACE INTO krx_kospi_members (year, ref_date, stock_code, name) "
        "VALUES (?, ?, ?, ?)",
        df[["year", "ref_date", "stock_code", "name"]].itertuples(index=False, name=None),
    )
    con.commit()


def export_kospi_members_csv(
    con: sqlite3.Connection,
    out_path: Path = KOSPI_MEMBERS_CSV,
) -> pd.DataFrame:
    """DB 의 krx_kospi_members 전체를 정렬해 CSV 로 내보낸다."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    all_df = pd.read_sql_query(
        "SELECT year, ref_date, stock_code, name "
        "FROM krx_kospi_members ORDER BY year, stock_code",
        con,
        dtype={"stock_code": str, "ref_date": str, "name": str},
    )
    all_df.to_csv(out_path, index=False, encoding="utf-8-sig")
    return all_df


def cmd_members(years: list[int], db_path: Path = DB_PATH) -> None:
    """1단계: 연도별 KOSPI 구성 종목을 수집해 DB 와 CSV 에 저장한다."""
    stock_mod, krx_web, secret_values = prepare_krx_credentials()
    print(f"KOSPI 구성 종목 수집 시작: 연도 {years[0]}~{years[-1]} ({len(years)}개 연도)")

    with connect_db(db_path) as con:
        for year in years:
            ref_iso, df = fetch_kospi_members(stock_mod, krx_web, year, secret_values)
            save_kospi_members(con, df)
            empty_names = int((df["name"] == "").sum())
            print(
                f"- {year}년 (기준일 {ref_iso}): {len(df)}종목 저장 "
                f"(종목명 빈 값 {empty_names}건)"
            )
            sample = df.head(3).to_dict("records")
            sample_text = ", ".join(f"{r['stock_code']} {r['name']}" for r in sample)
            print(f"  앞 3종목: {sample_text}")

        exported = export_kospi_members_csv(con)
    counts = exported.groupby("year")["stock_code"].count().to_dict()
    print(f"\n저장 완료: {db_path}, {KOSPI_MEMBERS_CSV} (누적 {len(exported)}행)")
    print(f"연도별 누적 종목 수: {counts}")


# ── 2단계: 상장폐지 대조 (S1, KRX KIND) ──────────────────────────
def classify_delist_reason(reason: str) -> str:
    """확정된 사유 문자열 규칙으로 폐지사유를 3분류로 매핑한다."""
    return DELIST_REASON_MAP.get(reason.strip(), "미분류")


def read_kind_delisted(xls_path: Path = KIND_DELISTED_PATH) -> pd.DataFrame:
    """KIND 상장폐지현황 파일(HTML 표, EUC-KR)을 읽어 정규화된 DataFrame 으로 반환한다."""
    if not xls_path.exists():
        raise DartCollectError(f"KIND 상장폐지 파일이 없습니다: {xls_path}")

    raw_head = xls_path.read_bytes()[:512]
    if raw_head.startswith(b"\xd0\xcf\x11\xe0") or raw_head.startswith(b"PK\x03\x04"):
        raise DartCollectError(
            f"{xls_path} 은 바이너리 엑셀 파일입니다. HTML 표 기준 파서와 형식이 다릅니다."
        )

    tables = pd.read_html(
        xls_path,
        encoding="euc-kr",
        flavor="lxml",
        converters={"종목코드": str},
    )
    if not tables:
        raise DartCollectError(f"KIND 파일에서 HTML 표를 찾지 못했습니다: {xls_path}")

    raw = tables[0]
    required = {"회사명", "종목코드", "폐지일자", "폐지사유"}
    missing_cols = sorted(required - set(raw.columns))
    if missing_cols:
        raise DartCollectError(f"KIND 표에 필수 열이 없습니다: {missing_cols}")

    out = pd.DataFrame({
        "stock_code": raw["종목코드"].astype(str).str.strip(),
        "name": raw["회사명"].astype(str).str.strip(),
        "delist_date": raw["폐지일자"].astype(str).str.strip(),
        "reason": raw["폐지사유"].astype(str).str.strip(),
    })
    out["reason_group"] = out["reason"].map(classify_delist_reason)

    bad_codes = out[out["stock_code"].str.len() != 6]
    if not bad_codes.empty:
        raise DartCollectError(f"6자리가 아닌 종목코드가 있습니다: {bad_codes['stock_code'].tolist()[:5]}")

    unknown = out[out["reason_group"] == "미분류"]["reason"].unique().tolist()
    if unknown:
        print(f"  ! 경고: 분류 규칙에 없는 폐지사유 {len(unknown)}종이 있습니다: {unknown}")

    return out.sort_values(["delist_date", "stock_code"]).reset_index(drop=True)


def save_kind_delisted(con: sqlite3.Connection, df: pd.DataFrame) -> None:
    """KIND 상장폐지 목록을 kind_delisted 테이블에 저장한다."""
    con.execute("DELETE FROM kind_delisted")
    con.executemany(
        "INSERT OR REPLACE INTO kind_delisted "
        "(stock_code, name, delist_date, reason, reason_group) "
        "VALUES (?, ?, ?, ?, ?)",
        df[["stock_code", "name", "delist_date", "reason", "reason_group"]].itertuples(
            index=False, name=None
        ),
    )
    con.commit()


def export_kind_delisted_csvs(
    df: pd.DataFrame,
    grouped_path: Path = KIND_GROUPED_CSV,
    rules_path: Path = DELIST_RULES_CSV,
) -> pd.DataFrame:
    """분류된 KIND 폐지 목록과 사유별 분류 규칙 집계표를 CSV 로 내보낸다."""
    grouped_path.parent.mkdir(parents=True, exist_ok=True)
    rules_path.parent.mkdir(parents=True, exist_ok=True)

    df.to_csv(grouped_path, index=False, encoding="utf-8-sig")

    group_order = {"부실": 0, "합병·지주전환": 1, "자진·기타": 2, "미분류": 3}
    rules = (
        df.groupby(["reason", "reason_group"], as_index=False)
        .size()
        .rename(columns={"size": "count"})
    )
    rules["_ord"] = rules["reason_group"].map(lambda g: group_order.get(g, 99))
    rules = (
        rules.sort_values(["_ord", "count", "reason"], ascending=[True, False, True])
        .drop(columns=["_ord"])
        .reset_index(drop=True)
    )
    rules.to_csv(rules_path, index=False, encoding="utf-8-sig")
    return rules


def load_kospi_members_for_crosscheck(
    con: sqlite3.Connection,
    csv_path: Path = KOSPI_MEMBERS_CSV,
) -> pd.DataFrame:
    """DB 의 krx_kospi_members 를 읽고, 비어 있으면 커밋된 kospi_members.csv 로 채운다."""
    df = pd.read_sql_query(
        "SELECT year, ref_date, stock_code, name "
        "FROM krx_kospi_members ORDER BY year, stock_code",
        con,
        dtype={"stock_code": str, "ref_date": str, "name": str},
    )
    if not df.empty:
        return df

    if not csv_path.exists():
        raise DartCollectError(
            f"krx_kospi_members 가 비어 있고 {csv_path} 도 없습니다. 먼저 members 를 실행하세요."
        )
    df = pd.read_csv(csv_path, dtype={"stock_code": str, "ref_date": str, "name": str})
    save_kospi_members(con, df)
    print(f"참고: DB 의 krx_kospi_members 가 비어 있어 {csv_path} ({len(df)}행)을 적재했습니다.")
    return df


def find_s2_exits(members_df: pd.DataFrame) -> pd.DataFrame:
    """S2(연도별 KOSPI 구성)에서 t년 말 존재 → t+1년 말 부재 종목을 추출한다."""
    years = sorted(members_df["year"].unique().tolist())
    rows: list[dict[str, object]] = []
    for y1, y2 in zip(years, years[1:]):
        sub1 = members_df[members_df["year"] == y1].set_index("stock_code")
        s2_codes = set(members_df.loc[members_df["year"] == y2, "stock_code"])
        left_codes = sorted(set(sub1.index) - s2_codes)
        for code in left_codes:
            rows.append({
                "stock_code": code,
                "s2_name": str(sub1.loc[code, "name"]),
                "last_year": int(y1),
                "exit_year": int(y2),
                "ends_with_0": code.endswith("0"),
            })
    return pd.DataFrame(
        rows, columns=["stock_code", "s2_name", "last_year", "exit_year", "ends_with_0"]
    )


def crosscheck_delisted(
    members_df: pd.DataFrame,
    exits_df: pd.DataFrame,
    kind_df: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """S2 이탈 종목과 KIND 폐지 목록을 종목코드로 대조해 일치·불일치 표를 만든다."""
    all_s2_codes = set(members_df["stock_code"])
    s2_exit_codes = set(exits_df["stock_code"])
    kind_codes = set(kind_df["stock_code"])

    both_codes = s2_exit_codes & kind_codes
    only_s2_codes = sorted(s2_exit_codes - kind_codes)
    only_kind_codes = sorted(kind_codes - s2_exit_codes)

    exits_by_code = exits_df.set_index("stock_code")
    kind_by_code = kind_df.set_index("stock_code")

    mismatch_rows: list[dict[str, object]] = []
    for code in only_s2_codes:
        r = exits_by_code.loc[code]
        mismatch_rows.append({
            "side": "only_s2",
            "stock_code": code,
            "name": r["s2_name"],
            "ends_with_0": bool(r["ends_with_0"]),
            "s2_last_year": int(r["last_year"]),
            "s2_exit_year": int(r["exit_year"]),
            "kind_delist_date": "",
            "kind_reason": "",
            "kind_reason_group": "",
            "in_s2_any_year": True,
        })

    for code in only_kind_codes:
        r = kind_by_code.loc[code]
        mismatch_rows.append({
            "side": "only_kind",
            "stock_code": code,
            "name": r["name"],
            "ends_with_0": code.endswith("0"),
            "s2_last_year": pd.NA,
            "s2_exit_year": pd.NA,
            "kind_delist_date": r["delist_date"],
            "kind_reason": r["reason"],
            "kind_reason_group": r["reason_group"],
            "in_s2_any_year": code in all_s2_codes,
        })

    mismatch_df = pd.DataFrame(
        mismatch_rows,
        columns=[
            "side",
            "stock_code",
            "name",
            "ends_with_0",
            "s2_last_year",
            "s2_exit_year",
            "kind_delist_date",
            "kind_reason",
            "kind_reason_group",
            "in_s2_any_year",
        ],
    )
    for col in ("s2_last_year", "s2_exit_year"):
        mismatch_df[col] = mismatch_df[col].astype("Int64")

    summary = {
        "s2_exits_total": len(s2_exit_codes),
        "s2_exits_common": int(exits_df["ends_with_0"].sum()),
        "s2_exits_other": int((~exits_df["ends_with_0"]).sum()),
        "kind_total": len(kind_codes),
        "matched": len(both_codes),
        "only_s2": len(only_s2_codes),
        "only_s2_common": int(
            mismatch_df[(mismatch_df["side"] == "only_s2") & (mismatch_df["ends_with_0"])].shape[0]
        ),
        "only_s2_other": int(
            mismatch_df[(mismatch_df["side"] == "only_s2") & (~mismatch_df["ends_with_0"])].shape[0]
        ),
        "only_kind": len(only_kind_codes),
        "only_kind_2015": int(
            mismatch_df[
                (mismatch_df["side"] == "only_kind")
                & (mismatch_df["kind_delist_date"].str.startswith("2015-"))
            ].shape[0]
        ),
        "only_kind_2016_plus": int(
            mismatch_df[
                (mismatch_df["side"] == "only_kind")
                & (~mismatch_df["kind_delist_date"].str.startswith("2015-"))
            ].shape[0]
        ),
    }
    return mismatch_df, summary


def cmd_crosscheck(
    db_path: Path = DB_PATH,
    kind_path: Path = KIND_DELISTED_PATH,
) -> None:
    """2단계: KIND 상장폐지 목록을 분류·저장하고 S2 연도별 이탈 종목과 대조한다."""
    kind_df = read_kind_delisted(kind_path)
    rules_df = export_kind_delisted_csvs(kind_df)

    with connect_db(db_path) as con:
        save_kind_delisted(con, kind_df)
        members_df = load_kospi_members_for_crosscheck(con)

    exits_df = find_s2_exits(members_df)
    mismatch_df, summary = crosscheck_delisted(members_df, exits_df, kind_df)

    CROSSCHECK_MISMATCH_CSV.parent.mkdir(parents=True, exist_ok=True)
    mismatch_df.to_csv(CROSSCHECK_MISMATCH_CSV, index=False, encoding="utf-8-sig")

    print(
        f"KIND 상장폐지 목록: {len(kind_df)}건 "
        f"({kind_df['delist_date'].min()} ~ {kind_df['delist_date'].max()})"
    )
    print("\n=== 폐지 사유 분류별 집계 ===")
    group_counts = kind_df["reason_group"].value_counts()
    for g in ("부실", "합병·지주전환", "자진·기타", "미분류"):
        if g in group_counts:
            print(f"  {g}: {int(group_counts[g])}건")

    print("\n=== 폐지 사유 문자열별 분류 규칙 (delist_reason_rules.csv) ===")
    print(rules_df.to_string(index=False))

    print("\n=== S2 연도별 이탈 종목 수 (t년 말 존재 → t+1년 말 부재) ===")
    exit_by_yr = (
        exits_df.groupby(["last_year", "exit_year"])
        .agg(
            total=("stock_code", "count"),
            ends_with_0=("ends_with_0", "sum"),
            other=("ends_with_0", lambda s: int((~s).sum())),
        )
        .reset_index()
    )
    print(exit_by_yr.to_string(index=False))

    print("\n=== S2 이탈 ↔ KIND 폐지 대조 요약 ===")
    print(
        f"  S2 이탈 합계: {summary['s2_exits_total']}개 "
        f"(끝자리 0: {summary['s2_exits_common']}개, 비보통주 등 기타: {summary['s2_exits_other']}개)"
    )
    print(f"  KIND 폐지 합계: {summary['kind_total']}개")
    print(f"  양쪽 일치: {summary['matched']}개")
    print(
        f"  S2 에만 있음 (only_s2): {summary['only_s2']}개 "
        f"(끝자리 0: {summary['only_s2_common']}개, 기타: {summary['only_s2_other']}개)"
    )
    print(
        f"  KIND 에만 있음 (only_kind): {summary['only_kind']}개 "
        f"(2015년 폐지: {summary['only_kind_2015']}개, 2016~2025년 폐지: {summary['only_kind_2016_plus']}개)"
    )

    print("\n=== 불일치 목록: only_s2 (끝자리 0 종목) ===")
    s2_common_mis = mismatch_df[(mismatch_df["side"] == "only_s2") & (mismatch_df["ends_with_0"])]
    if s2_common_mis.empty:
        print("  (없음)")
    else:
        print(
            s2_common_mis[["stock_code", "name", "s2_last_year", "s2_exit_year"]].to_string(
                index=False
            )
        )

    print("\n=== 불일치 목록: only_kind (2016~2025년 폐지) ===")
    kind_post2015 = mismatch_df[
        (mismatch_df["side"] == "only_kind")
        & (~mismatch_df["kind_delist_date"].str.startswith("2015-"))
    ]
    if kind_post2015.empty:
        print("  (없음)")
    else:
        print(
            kind_post2015[
                ["stock_code", "name", "kind_delist_date", "kind_reason_group", "in_s2_any_year"]
            ].to_string(index=False)
        )

    print(
        f"\n저장 완료: {db_path}, {KIND_GROUPED_CSV}, {DELIST_RULES_CSV}, {CROSSCHECK_MISMATCH_CSV}"
    )


# ── 3~6단계: 순차 구현 예정 ──────────────────────────────────────
def _not_implemented(command: str) -> None:
    sys.exit(f"'{command}' 명령은 아직 구현 전입니다 (다음 단계에서 순차 구현 예정).")


def cmd_corps(limit: int | None) -> None:
    _not_implemented("corps")


def cmd_fs(years: list[int], limit: int | None, max_minutes: int) -> None:
    _not_implemented("fs")


def cmd_dump(corp_code: str, year: int) -> None:
    _not_implemented("dump")


def cmd_extract() -> None:
    _not_implemented("extract")


# ── CLI 진입점 ───────────────────────────────────────────────────
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="DART·KRX 상장사 재무 데이터 수집기 (분석 ②)"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_members = sub.add_parser("members", help="1단계: 연도별 KOSPI 구성 → krx_kospi_members")
    p_members.add_argument(
        "--years",
        default=DEFAULT_YEARS,
        help=f"수집 연도 (예: 2015 또는 2015-2025, 기본 {DEFAULT_YEARS})",
    )

    sub.add_parser("crosscheck", help="2단계: KIND 폐지 목록 대조 (inputs/kind_delisted.xls)")

    p_corps = sub.add_parser("corps", help="3·4단계: 종목코드 매핑 + 업종 필터 → dart_corp")
    p_corps.add_argument("--limit", type=int, default=None, help="앞의 N개 기업만 시험 실행")

    p_fs = sub.add_parser("fs", help="5단계: 재무제표 원자료 → dart_fs_raw (재개 가능)")
    p_fs.add_argument(
        "--years",
        default=DEFAULT_YEARS,
        help=f"수집 연도 (예: 2015 또는 2015-2025, 기본 {DEFAULT_YEARS})",
    )
    p_fs.add_argument("--limit", type=int, default=None, help="앞의 N개 기업만 시험 실행")
    p_fs.add_argument(
        "--max-minutes",
        type=int,
        default=DEFAULT_MAX_MINUTES,
        help=f"실행 시간 상한(분, 기본 {DEFAULT_MAX_MINUTES})",
    )

    p_dump = sub.add_parser("dump", help="계정 매핑 확인용 원자료 출력")
    p_dump.add_argument("corp_code", help="DART 고유번호 8자리")
    p_dump.add_argument("year", type=int, help="사업연도 YYYY")

    sub.add_parser("extract", help="6단계: dart_fs_raw → dart_firm_year")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    try:
        if args.command == "members":
            years = parse_years(args.years)
            cmd_members(years)
        elif args.command == "crosscheck":
            cmd_crosscheck()
        elif args.command == "corps":
            cmd_corps(args.limit)
        elif args.command == "fs":
            years = parse_years(args.years)
            cmd_fs(years, args.limit, args.max_minutes)
        elif args.command == "dump":
            cmd_dump(args.corp_code, args.year)
        elif args.command == "extract":
            cmd_extract()
    except (ValueError, DartCollectError) as exc:
        sys.exit(f"오류 — {exc}")


if __name__ == "__main__":
    main()
