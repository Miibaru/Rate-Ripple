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
import json
import os
import re
import sqlite3
import sys
import threading
import time
import xml.etree.ElementTree as ET
import zipfile
import zlib
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable, NamedTuple, TypeVar
from urllib.parse import quote, quote_plus
from xml.parsers import expat

import pandas as pd
import requests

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
DART_CORP_CSV = PROCESSED_DIR / "dart_corp.csv"
CORP_MAP_FAIL_CSV = REVIEW_DIR / "corp_map_fail.csv"
CORP_EXCLUDED_FIN_CSV = REVIEW_DIR / "corps_excluded_financial.csv"
CORP_EXCLUDED_SPECIAL_CSV = REVIEW_DIR / "corps_excluded_special.csv"
SPECIAL_STOCKS_CSV = REVIEW_DIR / "special_stocks.csv"
FS_PROGRESS_CSV = REVIEW_DIR / "fs_progress.csv"
FS_NO_CFS_CSV = REVIEW_DIR / "fs_no_cfs.csv"
ACCOUNT_CANDIDATES_CSV = REVIEW_DIR / "account_candidates.csv"
ACCOUNT_MISSING_CSV = REVIEW_DIR / "account_missing.csv"
FIRM_YEAR_CSV = PROCESSED_DIR / "dart_firm_year.csv"
EXTRACT_REVIEW_CSV = REVIEW_DIR / "extract_review.csv"
CORRECTIONS_CSV = PROCESSED_DIR / "dart_corrections.csv"  # 원문의 잘못을 사람이 확인해 고친 값 (손으로 관리)
EXTRACT_CHECKS_CSV = REVIEW_DIR / "extract_checks.csv"
BORROWINGS_REVIEW_CSV = REVIEW_DIR / "borrowings_review.csv"
FINANCIAL_ITEMS_CSV = REVIEW_DIR / "financial_items.csv"

DEFAULT_YEARS = "2015-2025"
DEFAULT_MAX_MINUTES = 120
KOSPI_INDEX_CODE = "1001"

DART_BASE_URL = "https://opendart.fss.or.kr/api"
DART_DAILY_LIMIT = 20000
DART_SLEEP_SEC = 0.15
ANNUAL_REPORT_CODE = "11011"  # 사업보고서
CFS = "CFS"  # 연결재무제표 (C1)
OFS = "OFS"  # 개별재무제표 — 연결재무제표가 없는 (기업, 연도)만 보완 (사용자 확정, 2026-12-25)
FS_DIV_NAMES = {CFS: "연결재무제표", OFS: "개별재무제표"}
NO_DATA_STATUS = "013"
SKIPPED_SJ_DIV = ("SCE",)  # 자본변동표는 쓰지 않아 저장하지 않음 (사용자 확정, 2026-12-24)
FETCH_DONE_STATUS = ("000", "013")  # 다시 요청하지 않는 상태 (정상 / 데이터 없음)
FETCH_ERROR_STATUS = "ERR"  # 다음 실행에서 다시 요청하는 상태
MAX_CONSECUTIVE_ERRORS = 5
FS_WORKERS = 4  # 재무제표 동시 요청 수 (사용자 확정, 2026-12-24)
MAX_CORP_ZIP_BYTES = 50 * 1024 * 1024
MAX_CORP_XML_BYTES = 200 * 1024 * 1024
MAX_KIND_FILE_BYTES = 50 * 1024 * 1024
MAX_ZIP_MEMBERS = 10
MIN_YEAR = 1990
MAX_YEAR = 2100
MAX_YEAR_SPAN = 50
MIN_LIMIT = 1
MAX_LIMIT = 10000
MIN_MAX_MINUTES = 1
MAX_MAX_MINUTES = 145
FINANCIAL_INDUTY_PREFIXES = ("64", "65", "66")

# 사용자 확정(02-10, 2026-12-24): 비금융 지주회사는 표본에 두고, 리츠·선박투자회사는 뺀다
# 사용자 확정(2026-12-25): 외국기업도 뺀다
# 지주회사 코드는 금융·비금융 지주를 구분하지 않아 회사명의 "금융지주" 로 나눈다
HOLDING_INDUTY_CODES = ("649", "64992", "64999")
FINANCIAL_HOLDING_KEYWORD = "금융지주"
# 회사명에 들어 있는 법정 명칭 → 제외 분류
EXCLUDED_SPECIAL_KEYWORDS = {"부동산투자회사": "리츠", "선박투자회사": "선박투자회사"}
FOREIGN_STOCK_PREFIX = "9"  # 외국기업·DR 종목코드는 9로 시작한다

# 사용자 확정(2026-12-25): 계정 이름을 확인할 대표 기업 5곳(종목코드)과 2개 연도
DUMP_STOCK_CODES = ("005930", "003550", "003490", "102280", "003520")  # 삼성전자·LG·대한항공·쌍방울·영진약품
DUMP_YEARS = (2016, 2024)


class AccountRule(NamedTuple):
    """계정을 찾는 규칙.

    태그나 이름이 맞으면 관련 계정이고, 그중 이름이 맞고 제외 낱말이 없는 것만 후보(추출 대상)다.
    태그는 '이자의 지급' 태그가 붙은 '수입보증금의 증가'처럼 잘못 붙은 경우가 있어 이름을 기준으로 삼는다.
    """

    variable: str
    label: str
    sj_divs: tuple[str, ...]
    id_pattern: str
    name_pattern: str
    exclude_pattern: str


# 사용자 확정(2026-12-25): 이자비용은 손익계산서 → 현금흐름표 조정 항목 → 이자의 지급 순서로 찾는다.
# 신종자본증권·금융업 이자, 자산 취득 관련 이자, 이름과 태그가 맞지 않는 계정은 뺀다.
# 리스 이자가 따로 적힌 줄은 빼고, "이자비용(리스부채 포함)" 처럼 합쳐 적은 줄은 쓴다.
SEPARATE_LEASE = r"리스(?!부채포함)"
ACCOUNT_RULES = (
    AccountRule("op_income", "영업이익", ("IS", "CIS"),
                r"^dart_OperatingIncomeLoss$", r"영업(?:이익|손실|손익)", r"계속|중단|영업외|조정|기타|주당|매출총이익"),
    AccountRule("interest_expense", "손익계산서 이자비용", ("IS", "CIS"),
                r"_InterestExpense", r"이자비용|지급이자", rf"{SEPARATE_LEASE}|수익|순이자"),
    AccountRule("interest_expense_cf", "현금흐름표 조정 항목의 이자비용", ("CF",),
                r"_AdjustmentsFor\w*InterestExpense", r"이자비용",
                rf"{SEPARATE_LEASE}|지급|납부|지출|지금액|수익|순이자|취득|신종자본증권|할인발행차금"),
    AccountRule("interest_paid", "현금흐름표 이자의 지급", ("CF",),
                r"_InterestPaid", r"이자.*(?:지급|납부|지출|지금액)|지급이자|이지의지급",  # '이지의 지급'은 두산건설 원문의 오타
                rf"{SEPARATE_LEASE}|미지급|배당|수취|수익|수입|취득|신종자본증권|금융업"),
    AccountRule("finance_cost", "참고: 금융비용(이자 외 항목 포함)", ("IS", "CIS"),
                r"_FinanceCosts$", r"금융(?:비용|원가)", r"이자비용|순금융|수익"),
    AccountRule("borrowings", "차입금·사채", ("BS",),
                r"Borrowings|Bonds|Debentures",
                r"차입금|차입부채|차입채무|사채|유동성?장기(?:부채|채무|금융부채)|유동화(?:채무|부채)",
                r"할인발행|할인차금|할증금|발행차|사채권|공사채|대여|신종자본|^[^가-힣]*(?:유동성?|비유동성?|단기|장기|금융)*리스"),
    AccountRule("fin_liabilities", "금융부채 (차입금·사채 줄이 없을 때만 차입금으로 봄)", ("BS",),
                r"^$", r"^[^가-힣]*(?:단기|장기|당기|유동성?|비유동성?)?금융(?:상품)?부채(?:\((?:비?유동|주[^가-힣]*)\))?$", r"^$"),
)
OP_INCOME_TAG = "dart_OperatingIncomeLoss"
# 이자 출처를 찾는 순서: (출처 이름, 변수)
INTEREST_SOURCES = (("IS", "interest_expense"), ("CF_ADJ", "interest_expense_cf"), ("CF_PAID", "interest_paid"))
NO_INTEREST = "NONE"  # 이자를 찾지 못함 ("NA" 는 CSV 를 읽을 때 빈칸으로 바뀌어 쓰지 않는다)
MAX_DEBT_DETAILS = 12  # 합계 한 줄에 딸린 세부 줄은 많아도 이만큼만 더해 본다
DEBT_ADJUSTMENT_PATTERN = "할인|할증|조정|차금"  # 차입금·사채 금액을 조정하는 줄 (사채할인발행차금, 전환권조정 등)
NO_DEBT = "NO_DEBT"  # 차입금도 이자도 없어 이자를 0으로 둠
# 차입금 출처: 차입금·사채 줄 / '금융부채'로 적은 줄 / 줄도 이자도 없어 0으로 둠. 찾지 못하면 NONE 이다.
DEBT_LINES, DEBT_FIN_LIABILITIES, DEBT_ZERO, DEBT_NONE = "DEBT", "FIN_LIAB", "ZERO", "NONE"
DEBT_ESTIMATED = "EST"  # 줄은 없는데 이자가 있어, 이자 ÷ 그해 중앙값 이자율로 어림함
DEBT_NOTE = "NOTE"  # 재무상태표에 줄이 없어 주석에서 확인한 금액을 정정표로 넣음
# 금융 자회사가 있는 보고서를 찾는 줄 이름 (공백 제거 후 비교). 확인 목록을 넓게 뽑는 용도다
FINANCIAL_ITEM_PATTERNS = {
    "예금": "예수부채|고객예수|고객예탁|투자자예수|투자자예탁|발행어음|종금계정",
    "금융업": "(?<!비)금융업|금융사업|금융부문|금융서비스",
    "보험": "보험계약부채|보험계약자산|책임준비금|투자계약부채|보험료수익",
    "대출·카드": "대출채권|대출금|신용공여|카드자산|카드채권|할부금융",
    "증권": "콜머니|환매조건부채권매도|환매조건부매도|매도유가증권|증권업",
}
# 차입금이 섞여 있을 수 있는 줄 (기타금융부채, 매입채무및기타채무 등). 추정 차입금의 상한을 구할 때 쓴다
MIXED_DEBT_PATTERN = "금융부채|금융상품부채|채무"
NOT_MIXED_DEBT_PATTERN = (
    r"리스|파생|보증|비금융|급여|계약|공사|충당|^[^가-힣]*(?:단기|장기성?|비?유동)*매입채무[^가-힣]*$"
)
# 이자 ÷ 차입금이 이 범위를 벗어나면 확인한다 (점검용 기준이며 값을 바꾸지는 않는다)
INTEREST_RATE_RANGE = (0.005, 0.2)
BLANK_AMOUNTS = ("", "-")
# 원문의 줄 이름·부호가 잘못됐는지 점검할 때 함께 보는 계정: 변수 → (재무제표, 이름 규칙, 제외 규칙)
CHECK_ACCOUNTS = {
    "dividends_received": (("CF",), r"배당금?의?(?:수취|수입|수령)", r"지급|이자|법인세"),
    "interest_received": (("CF",), r"이자의?(?:수취|수입|수령)", r"지급|납부|배당|법인세"),
    "tax_paid": (("CF",), r"법인세.*(?:납부|지급|환급)", r"이자|배당"),
    "gross_profit": (("IS", "CIS"), r"매출총(?:이익|손실|손익)", r"금융업|률"),
    "sga": (("IS", "CIS"), r"판매비[와및]?일?반?관리비", r"기타"),
    "revenue": (("IS", "CIS"), r"^[^가-힣]*(?:영업수익|매출액|매출|수익\(매출액\))(?:\(.*\))?$", r"원가|총"),
    "operating_cost": (("IS", "CIS"), r"^[^가-힣]*영업비용(?:\(.*\))?$", r"기타"),
}
# 이자가 금융비용의 이 배수보다 크거나 작으면 확인한다 (점검용 기준이며 값을 바꾸지는 않는다)
INTEREST_TO_COST_RANGE = (0.01, 3)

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


class DartQuotaError(DartCollectError):
    """OpenDART 일일 호출 한도 초과(status=020) 오류."""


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


def _percent_encoding_pattern(encoded: str) -> re.Pattern[str]:
    """%XY 16진수만 대소문자를 무시하고, 나머지 문자는 정확히 일치하는 정규식을 만든다."""
    parts: list[str] = []
    i = 0
    while i < len(encoded):
        if (
            encoded[i] == "%"
            and i + 2 < len(encoded)
            and re.fullmatch(r"[0-9A-Fa-f]{2}", encoded[i + 1:i + 3])
        ):
            digits = []
            for ch in encoded[i + 1:i + 3]:
                digits.append(ch if ch.isdigit() else f"[{ch.lower()}{ch.upper()}]")
            parts.append("%" + "".join(digits))
            i += 3
        else:
            parts.append(re.escape(encoded[i]))
            i += 1
    return re.compile("".join(parts))


def _secret_patterns(secret_values: Iterable[str]) -> list[re.Pattern[str]]:
    """비밀값 원문과 URL 인코딩 변형의 마스킹 정규식을 긴 것부터 만든다."""
    patterns: dict[str, re.Pattern[str]] = {}
    for secret in secret_values:
        if not secret:
            continue
        value = str(secret)
        patterns.setdefault(value, re.compile(re.escape(value)))
        for encoded in (quote(value, safe=""), quote(value, safe="/"), quote_plus(value)):
            if encoded and encoded not in patterns:
                patterns[encoded] = _percent_encoding_pattern(encoded)
    return [patterns[v] for v in sorted(patterns, key=len, reverse=True)]


def mask_secrets(text: object, secret_values: Iterable[str]) -> str:
    """문자열에 포함된 비밀값을 원문·URL 인코딩 형태 모두 *** 로 가린다."""
    result = str(text)
    for pattern in _secret_patterns(secret_values):
        result = pattern.sub("***", result)
    return result


_RUN_MASKED_LOCK = threading.Lock()


def run_masked(fn: Callable[[], T], secret_values: Iterable[str]) -> T:
    """외부 라이브러리 호출 중 stdout/stderr 에 출력되는 비밀값을 마스킹해 전달한다."""
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("run_masked 는 메인 스레드에서만 호출할 수 있습니다.")
    secrets_tuple = tuple(s for s in secret_values if s)
    out_buf = io.StringIO()
    err_buf = io.StringIO()
    with _RUN_MASKED_LOCK:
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
        if not (MIN_YEAR <= start <= MAX_YEAR and MIN_YEAR <= end <= MAX_YEAR):
            raise ValueError(f"연도는 {MIN_YEAR}~{MAX_YEAR} 범위여야 합니다: {spec}")
        if end - start > MAX_YEAR_SPAN:
            raise ValueError(f"연도 범위는 {MAX_YEAR_SPAN}년을 넘을 수 없습니다: {spec}")
        return list(range(start, end + 1))

    if not (text.isdigit() and len(text) == 4):
        raise ValueError(f"연도 형식이 올바르지 않습니다: {spec} (예: 2015 또는 2015-2025)")
    year = int(text)
    if not (MIN_YEAR <= year <= MAX_YEAR):
        raise ValueError(f"연도는 {MIN_YEAR}~{MAX_YEAR} 범위여야 합니다: {spec}")
    return [year]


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
    rcept_no TEXT,
    currency TEXT,
    elapsed_sec REAL,
    retries INTEGER,
    PRIMARY KEY (corp_code, bsns_year, fs_div)
);

CREATE TABLE IF NOT EXISTS dart_firm_year (
    corp_code TEXT,
    year INTEGER,
    fs_div TEXT,
    currency TEXT,
    op_income INTEGER,
    interest_expense INTEGER,
    interest_expense_cf INTEGER,
    interest_paid INTEGER,
    interest_used INTEGER,
    interest_source TEXT,
    borrowings INTEGER,
    bonds INTEGER,
    debt_mixed INTEGER,
    borrowings_source TEXT,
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
    # 예전에 만든 DB 에는 없는 열(접수번호·통화·소요 시간·재요청 횟수)을 추가한다
    log_cols = {r[1] for r in con.execute("PRAGMA table_info(dart_fetch_log)").fetchall()}
    for col, col_type in (("rcept_no", "TEXT"), ("currency", "TEXT"), ("elapsed_sec", "REAL"), ("retries", "INTEGER")):
        if col not in log_cols:
            con.execute(f"ALTER TABLE dart_fetch_log ADD COLUMN {col} {col_type}")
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

    if xls_path.stat().st_size > MAX_KIND_FILE_BYTES:
        raise DartCollectError(
            f"KIND 파일 크기가 제한({MAX_KIND_FILE_BYTES // (1024 * 1024)}MB)을 넘습니다: {xls_path}"
        )
    with xls_path.open("rb") as f:
        raw_head = f.read(512)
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


# ── OpenDART 공통 HTTP 도우미 ────────────────────────────────────
def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _raise_dart_status(status: str, message: str, api_key: str) -> None:
    masked_status = mask_secrets(status, (api_key,))
    masked = mask_secrets(message, (api_key,))
    if status == "020":
        raise DartQuotaError(f"OpenDART 호출 한도 초과({masked_status}): {masked}")
    raise DartCollectError(f"OpenDART 오류({masked_status}): {masked}")


def dart_request_bytes(
    endpoint: str,
    api_key: str,
    params: dict[str, object] | None = None,
) -> bytes:
    """OpenDART 바이너리 응답(corpCode.xml ZIP 등)을 받아온다. 오류 시 키를 가린다."""
    url = f"{DART_BASE_URL}/{endpoint}"
    full_params = {"crtfc_key": api_key, **(params or {})}
    for attempt in range(3):
        try:
            with requests.get(url, params=full_params, timeout=30, stream=True) as res:
                res.raise_for_status()
                headers = getattr(res, "headers", None) or {}
                content_length = None
                if hasattr(headers, "items"):
                    for header_name, header_value in headers.items():
                        if str(header_name).lower() == "content-length":
                            content_length = header_value
                            break
                elif hasattr(headers, "get"):
                    content_length = headers.get("Content-Length")
                    if content_length is None:
                        content_length = headers.get("content-length")
                if content_length is not None:
                    try:
                        declared = int(content_length)
                    except (TypeError, ValueError):
                        declared = None
                    if declared is not None and declared > MAX_CORP_ZIP_BYTES:
                        raise DartCollectError(
                            f"{endpoint} 응답 크기가 제한({MAX_CORP_ZIP_BYTES // (1024 * 1024)}MB)을 넘습니다."
                        )
                chunks: list[bytes] = []
                total = 0
                for chunk in res.iter_content(chunk_size=65536):
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > MAX_CORP_ZIP_BYTES:
                        raise DartCollectError(
                            f"{endpoint} 응답 크기가 제한({MAX_CORP_ZIP_BYTES // (1024 * 1024)}MB)을 넘습니다."
                        )
                    chunks.append(chunk)
                raw = b"".join(chunks)
            break
        except requests.RequestException as exc:
            if attempt == 2:
                raise DartCollectError(f"OpenDART 요청 실패: {mask_secrets(exc, (api_key,))}") from None
            time.sleep(2 ** attempt)

    # OpenDART 바이너리 엔드포인트는 구조와 페이로드 무결성이 검증된 ZIP(PK\x03\x04) 만 허용한다.
    if raw.startswith(b"PK\x03\x04"):
        try:
            entries, boundaries = _validate_and_parse_zip_directory(raw)
            if not entries:
                raise DartCollectError("빈 ZIP 아카이브입니다.")
            total_uncompressed = 0
            for entry in entries:
                member_data = _read_zip_member_bounded(
                    raw,
                    entry,
                    next_boundary=boundaries[entry.header_offset],
                )
                total_uncompressed += len(member_data)
                if total_uncompressed > MAX_CORP_XML_BYTES:
                    raise DartCollectError("ZIP 전체 압축 해제 크기가 제한을 넘습니다.")
        except DartCollectError:
            raise DartCollectError(f"{endpoint} 응답이 유효한 ZIP 형식이 아닙니다.") from None
        return raw

    # OpenDART 가 ZIP 대신 XML/JSON 또는 기타 비ZIP 응답을 돌려준 경우 원문을 반환하지 않는다.
    stripped = raw.lstrip().removeprefix(b"\xef\xbb\xbf").lstrip()
    if stripped.startswith(b"{"):
        try:
            body = json.loads(raw)
        except ValueError as exc:
            raise DartCollectError(f"OpenDART 응답 해석 실패: {mask_secrets(exc, (api_key,))}") from None
        if not isinstance(body, dict):
            raise DartCollectError(f"{endpoint} 가 ZIP 대신 비정상 JSON 응답을 돌려주었습니다.")
        raw_status = str(body.get("status", "")).strip()
        raw_message = str(body.get("message", "")).strip()
        if raw_status and raw_status != "000":
            _raise_dart_status(raw_status, raw_message, api_key)
        masked_status = mask_secrets(raw_status or "UNKNOWN", (api_key,))
        masked_message = mask_secrets(raw_message, (api_key,))
        raise DartCollectError(
            f"{endpoint} 가 ZIP 대신 JSON 응답을 돌려주었습니다({masked_status}): {masked_message}"
        )
    if stripped.startswith(b"<") and b"<result>" in stripped[:512]:
        try:
            root = _parse_xml_bytes(raw, "OpenDART XML 오류 응답")
            raw_status = (root.findtext("status") or "").strip()
            raw_message = (root.findtext("message") or "").strip()
        except DartCollectError as exc:
            raise DartCollectError(
                f"OpenDART XML 오류 응답 해석 실패: {mask_secrets(exc, (api_key,))}"
            ) from None
        if raw_status and raw_status != "000":
            _raise_dart_status(raw_status, raw_message, api_key)
        masked_status = mask_secrets(raw_status or "UNKNOWN", (api_key,))
        masked_message = mask_secrets(raw_message, (api_key,))
        raise DartCollectError(
            f"{endpoint} 가 ZIP 대신 XML 응답을 돌려주었습니다({masked_status}): {masked_message}"
        )
    raise DartCollectError(f"{endpoint} 응답이 올바른 ZIP 형식이 아닙니다.")


def dart_request_json(
    endpoint: str,
    api_key: str,
    params: dict[str, object] | None = None,
    retry_log: list[int] | None = None,
) -> dict[str, object]:
    """OpenDART JSON 응답을 받아온다. status 000·013 반환, 020 은 DartQuotaError.

    retry_log 를 넘기면 재요청할 때마다 시도 번호를 덧붙인다 (속도 진단용).
    """
    url = f"{DART_BASE_URL}/{endpoint}"
    full_params = {"crtfc_key": api_key, **(params or {})}
    for attempt in range(3):
        try:
            res = requests.get(url, params=full_params, timeout=30)
            res.raise_for_status()
            body = res.json()
            break
        except (requests.RequestException, ValueError) as exc:
            if attempt == 2:
                raise DartCollectError(f"OpenDART 요청 실패: {mask_secrets(exc, (api_key,))}") from None
            if retry_log is not None:
                retry_log.append(attempt + 1)
            time.sleep(2 ** attempt)

    raw_status = str(body.get("status", "")).strip()
    raw_message = str(body.get("message", "")).strip()
    body["status"] = mask_secrets(raw_status, (api_key,))
    if "message" in body or raw_message:
        body["message"] = mask_secrets(raw_message, (api_key,))
    if raw_status in ("000", "013"):
        return body
    _raise_dart_status(raw_status or "UNKNOWN", raw_message, api_key)
    return body  # pragma: no cover


# ── 3·4단계: 종목코드 매핑 + 업종 필터 (OpenDART) ────────────────
def download_corp_code_xml(api_key: str) -> bytes:
    """OpenDART corpCode.xml(ZIP) 을 내려받는다."""
    return dart_request_bytes("corpCode.xml", api_key)


class _XmlDeclRejected(Exception):
    """XML DTD/ENTITY 선언을 만났을 때 내부적으로 사용하는 예외."""


def _forbid_xml_decl(*_args: object, **_kwargs: object) -> None:
    raise _XmlDeclRejected()


def _attach_xml_decl_guards(parser: object) -> None:
    """Expat 파서에 DTD/ENTITY 선언 금지 핸들러를 붙인다."""
    parser.StartDoctypeDeclHandler = _forbid_xml_decl
    parser.EntityDeclHandler = _forbid_xml_decl
    parser.UnparsedEntityDeclHandler = _forbid_xml_decl
    parser.NotationDeclHandler = _forbid_xml_decl
    parser.ExternalEntityRefHandler = _forbid_xml_decl


def _parse_xml_bytes(xml_bytes: bytes, label: str = "XML") -> ET.Element:
    """DTD/ENTITY 선언을 인코딩과 무관하게 거부하고 크기 제한을 지켜 XML 을 파싱한다."""
    if len(xml_bytes) > MAX_CORP_XML_BYTES:
        raise DartCollectError(f"{label} 크기가 제한({MAX_CORP_XML_BYTES // (1024 * 1024)}MB)을 넘습니다.")
    parser = ET.XMLParser()
    expat_parser = getattr(parser, "parser", None)
    if expat_parser is not None:
        _attach_xml_decl_guards(expat_parser)
        try:
            parser.feed(xml_bytes)
            return parser.close()
        except _XmlDeclRejected:
            raise DartCollectError(f"{label} 에 DOCTYPE/ENTITY 선언이 있어 거부합니다.") from None
        except ET.ParseError as exc:
            raise DartCollectError(f"{label} 해석 실패: {exc}") from None

    # 일부 Python 구현은 ET.XMLParser 내부 Expat 파서를 노출하지 않으므로 직접 구성한다
    builder = ET.TreeBuilder()
    direct_parser = expat.ParserCreate()
    direct_parser.StartElementHandler = builder.start
    direct_parser.EndElementHandler = builder.end
    direct_parser.CharacterDataHandler = builder.data
    _attach_xml_decl_guards(direct_parser)
    try:
        direct_parser.Parse(xml_bytes, True)
        return builder.close()
    except _XmlDeclRejected:
        raise DartCollectError(f"{label} 에 DOCTYPE/ENTITY 선언이 있어 거부합니다.") from None
    except expat.ExpatError as exc:
        raise DartCollectError(f"{label} 해석 실패: {exc}") from None


def _validate_corp_code(code: str) -> str:
    """DART 고유번호가 8자리 ASCII 숫자인지 확인한다."""
    text = str(code)
    if not re.fullmatch(r"[0-9]{8}", text):
        raise ValueError(f"DART 고유번호는 8자리 숫자여야 합니다: {code!r}")
    return text


class _ZipEntry(NamedTuple):
    """중앙 디렉터리에서 직접 파싱한 ZIP 엔트리 메타데이터."""

    filename: str
    flag_bits: int
    compress_type: int
    CRC: int
    compress_size: int
    file_size: int
    header_offset: int


def _find_eocd_offset(zip_bytes: bytes) -> int:
    """ZIP 끝부분 65,557바이트 창에서 유일하고 모호하지 않은 EOCD(PK\x05\x06) 위치를 찾는다."""
    search_len = min(len(zip_bytes), 65557)
    start = len(zip_bytes) - search_len
    matches: list[int] = []
    search_pos = start
    while True:
        pos = zip_bytes.find(b"PK\x05\x06", search_pos)
        if pos < 0:
            break
        if pos + 22 <= len(zip_bytes):
            comment_len = int.from_bytes(zip_bytes[pos + 20:pos + 22], "little")
            if pos + 22 + comment_len == len(zip_bytes):
                matches.append(pos)
        search_pos = pos + 1
    if not matches:
        raise DartCollectError("corpCode.xml ZIP EOCD 를 찾지 못했습니다.")
    if len(matches) > 1:
        raise DartCollectError("corpCode.xml ZIP EOCD 후보가 여러 개여서 거부합니다.")
    return matches[0]


def _parse_cd_zip64_extra(
    extra: bytes,
    uncomp_size: int,
    comp_size: int,
    header_offset: int,
    disk_start: int,
) -> tuple[int, int, int, int]:
    """중앙 디렉터리 extra 필드에서 ZIP64(0x0001) 센티널 값을 복원한다."""
    need_uncomp = uncomp_size == 0xFFFFFFFF
    need_comp = comp_size == 0xFFFFFFFF
    need_offset = header_offset == 0xFFFFFFFF
    need_disk = disk_start == 0xFFFF
    if not (need_uncomp or need_comp or need_offset or need_disk):
        return uncomp_size, comp_size, header_offset, disk_start

    pos = 0
    z64_payload: bytes | None = None
    while pos < len(extra):
        if pos + 4 > len(extra):
            raise DartCollectError("corpCode.xml ZIP 중앙 디렉터리 확장 필드가 손상되었습니다.")
        header_id = int.from_bytes(extra[pos:pos + 2], "little")
        data_size = int.from_bytes(extra[pos + 2:pos + 4], "little")
        pos += 4
        if pos + data_size > len(extra):
            raise DartCollectError("corpCode.xml ZIP 중앙 디렉터리 확장 필드 길이가 손상되었습니다.")
        if header_id == 0x0001:
            if z64_payload is not None:
                raise DartCollectError("corpCode.xml ZIP 중앙 디렉터리 ZIP64 확장 필드가 중복됩니다.")
            z64_payload = extra[pos:pos + data_size]
        pos += data_size

    if z64_payload is None:
        raise DartCollectError("corpCode.xml ZIP 중앙 디렉터리 ZIP64 확장 필드가 없습니다.")

    cursor = 0
    if need_uncomp:
        if cursor + 8 > len(z64_payload):
            raise DartCollectError("corpCode.xml ZIP 중앙 디렉터리 ZIP64 크기가 손상되었습니다.")
        uncomp_size = int.from_bytes(z64_payload[cursor:cursor + 8], "little")
        cursor += 8
    if need_comp:
        if cursor + 8 > len(z64_payload):
            raise DartCollectError("corpCode.xml ZIP 중앙 디렉터리 ZIP64 압축 크기가 손상되었습니다.")
        comp_size = int.from_bytes(z64_payload[cursor:cursor + 8], "little")
        cursor += 8
    if need_offset:
        if cursor + 8 > len(z64_payload):
            raise DartCollectError("corpCode.xml ZIP 중앙 디렉터리 ZIP64 오프셋이 손상되었습니다.")
        header_offset = int.from_bytes(z64_payload[cursor:cursor + 8], "little")
        cursor += 8
    if need_disk:
        if cursor + 4 > len(z64_payload):
            raise DartCollectError("corpCode.xml ZIP 중앙 디렉터리 ZIP64 디스크 번호가 손상되었습니다.")
        disk_start = int.from_bytes(z64_payload[cursor:cursor + 4], "little")
        cursor += 4
    return uncomp_size, comp_size, header_offset, disk_start


def _parse_zip_central_directory(zip_bytes: bytes) -> tuple[int, list[_ZipEntry]]:
    """EOCD/ZIP64 EOCD 와 중앙 디렉터리를 직접 검증·파싱해 엔트리 목록을 반환한다."""
    eocd = _find_eocd_offset(zip_bytes)
    disk_num = int.from_bytes(zip_bytes[eocd + 4:eocd + 6], "little")
    cd_start_disk = int.from_bytes(zip_bytes[eocd + 6:eocd + 8], "little")
    entries_disk = int.from_bytes(zip_bytes[eocd + 8:eocd + 10], "little")
    cd_entries = int.from_bytes(zip_bytes[eocd + 10:eocd + 12], "little")
    cd_size = int.from_bytes(zip_bytes[eocd + 12:eocd + 16], "little")
    cd_offset = int.from_bytes(zip_bytes[eocd + 16:eocd + 20], "little")
    footer_start = eocd

    locator = eocd - 20
    has_zip64_locator = locator >= 0 and zip_bytes[locator:locator + 4] == b"PK\x06\x07"
    needs_zip64 = (
        disk_num == 0xFFFF
        or cd_start_disk == 0xFFFF
        or entries_disk == 0xFFFF
        or cd_entries == 0xFFFF
        or cd_size == 0xFFFFFFFF
        or cd_offset == 0xFFFFFFFF
    )
    if has_zip64_locator:
        eocd64_disk = int.from_bytes(zip_bytes[locator + 4:locator + 8], "little")
        zip64_offset = int.from_bytes(zip_bytes[locator + 8:locator + 16], "little")
        total_disks = int.from_bytes(zip_bytes[locator + 16:locator + 20], "little")
        if eocd64_disk != 0 or total_disks != 1:
            raise DartCollectError("corpCode.xml ZIP64 분할 압축 아카이브는 지원하지 않습니다.")
        if (
            zip64_offset < 0
            or zip64_offset + 56 > locator
            or zip_bytes[zip64_offset:zip64_offset + 4] != b"PK\x06\x06"
        ):
            raise DartCollectError("corpCode.xml ZIP64 EOCD 가 손상되었습니다.")
        rec_size = int.from_bytes(zip_bytes[zip64_offset + 4:zip64_offset + 12], "little")
        if rec_size < 44 or zip64_offset + 12 + rec_size != locator:
            raise DartCollectError("corpCode.xml ZIP64 EOCD 크기가 올바르지 않습니다.")
        if (disk_num not in (0, 0xFFFF)) or (cd_start_disk not in (0, 0xFFFF)):
            raise DartCollectError("corpCode.xml ZIP 분할 압축 아카이브는 지원하지 않습니다.")
        if entries_disk != 0xFFFF and cd_entries != 0xFFFF and entries_disk != cd_entries:
            raise DartCollectError("corpCode.xml ZIP 디스크별 중앙 디렉터리 레코드 수가 일치하지 않습니다.")
        disk_num = int.from_bytes(zip_bytes[zip64_offset + 16:zip64_offset + 20], "little")
        cd_start_disk = int.from_bytes(zip_bytes[zip64_offset + 20:zip64_offset + 24], "little")
        entries_disk = int.from_bytes(zip_bytes[zip64_offset + 24:zip64_offset + 32], "little")
        cd_entries = int.from_bytes(zip_bytes[zip64_offset + 32:zip64_offset + 40], "little")
        cd_size = int.from_bytes(zip_bytes[zip64_offset + 40:zip64_offset + 48], "little")
        cd_offset = int.from_bytes(zip_bytes[zip64_offset + 48:zip64_offset + 56], "little")
        footer_start = zip64_offset
    elif needs_zip64:
        raise DartCollectError("corpCode.xml ZIP64 EOCD locator 가 없습니다.")

    if disk_num != 0 or cd_start_disk != 0:
        raise DartCollectError("corpCode.xml ZIP 분할 압축 아카이브는 지원하지 않습니다.")
    if entries_disk != cd_entries:
        raise DartCollectError("corpCode.xml ZIP 디스크별 중앙 디렉터리 레코드 수가 일치하지 않습니다.")
    if cd_entries > MAX_ZIP_MEMBERS:
        raise DartCollectError(f"corpCode.xml ZIP 구성원이 너무 많습니다: {cd_entries}개")
    cd_end = cd_offset + cd_size
    if cd_offset < 0 or cd_size < 0 or cd_end > len(zip_bytes) or cd_end != footer_start:
        raise DartCollectError("corpCode.xml ZIP 중앙 디렉터리 범위가 손상되었습니다.")

    pos = cd_offset
    entries: list[_ZipEntry] = []
    while pos < cd_end:
        if pos + 46 > cd_end or zip_bytes[pos:pos + 4] != b"PK\x01\x02":
            raise DartCollectError("corpCode.xml ZIP 중앙 디렉터리 레코드가 손상되었습니다.")
        flag_bits = int.from_bytes(zip_bytes[pos + 8:pos + 10], "little")
        compress_type = int.from_bytes(zip_bytes[pos + 10:pos + 12], "little")
        crc = int.from_bytes(zip_bytes[pos + 16:pos + 20], "little")
        comp_size = int.from_bytes(zip_bytes[pos + 20:pos + 24], "little")
        uncomp_size = int.from_bytes(zip_bytes[pos + 24:pos + 28], "little")
        fname_len = int.from_bytes(zip_bytes[pos + 28:pos + 30], "little")
        extra_len = int.from_bytes(zip_bytes[pos + 30:pos + 32], "little")
        comment_len = int.from_bytes(zip_bytes[pos + 32:pos + 34], "little")
        disk_start = int.from_bytes(zip_bytes[pos + 34:pos + 36], "little")
        header_offset = int.from_bytes(zip_bytes[pos + 42:pos + 46], "little")

        fname_start = pos + 46
        fname_end = fname_start + fname_len
        extra_end = fname_end + extra_len
        rec_end = extra_end + comment_len
        if rec_end > cd_end:
            raise DartCollectError("corpCode.xml ZIP 중앙 디렉터리 레코드 길이가 손상되었습니다.")

        encoding = "utf-8" if (flag_bits & 0x800) else "cp437"
        try:
            filename = zip_bytes[fname_start:fname_end].decode(encoding, errors="strict")
        except UnicodeDecodeError:
            raise DartCollectError("corpCode.xml ZIP 중앙 디렉터리 파일명을 해석할 수 없습니다.") from None

        uncomp_size, comp_size, header_offset, disk_start = _parse_cd_zip64_extra(
            zip_bytes[fname_end:extra_end],
            uncomp_size,
            comp_size,
            header_offset,
            disk_start,
        )
        if disk_start != 0:
            raise DartCollectError("corpCode.xml ZIP 분할 압축 아카이브는 지원하지 않습니다.")

        entries.append(
            _ZipEntry(
                filename=filename,
                flag_bits=flag_bits,
                compress_type=compress_type,
                CRC=crc,
                compress_size=comp_size,
                file_size=uncomp_size,
                header_offset=header_offset,
            )
        )
        if len(entries) > MAX_ZIP_MEMBERS:
            raise DartCollectError(f"corpCode.xml ZIP 구성원이 너무 많습니다: {len(entries)}개 이상")
        pos = rec_end

    if pos != cd_end:
        raise DartCollectError("corpCode.xml ZIP 중앙 디렉터리에 해석되지 않은 바이트가 남아 있습니다.")
    if len(entries) != cd_entries:
        raise DartCollectError(
            f"corpCode.xml ZIP 중앙 디렉터리 레코드 수가 선언값과 다릅니다: {len(entries)} != {cd_entries}"
        )
    if not entries and cd_offset != 0:
        raise DartCollectError("corpCode.xml ZIP 중앙 디렉터리 오프셋이 손상되었습니다.")
    return cd_offset, entries


def _validate_and_parse_zip_directory(zip_bytes: bytes) -> tuple[list[_ZipEntry], dict[int, int]]:
    """ZIP 크기·EOCD·중앙 디렉터리·로컬 헤더 레이아웃을 단일 파서로 검증하고 엔트리를 반환한다."""
    if len(zip_bytes) > MAX_CORP_ZIP_BYTES:
        raise DartCollectError(
            f"corpCode.xml ZIP 크기가 제한({MAX_CORP_ZIP_BYTES // (1024 * 1024)}MB)을 넘습니다."
        )
    cd_offset, entries = _parse_zip_central_directory(zip_bytes)
    boundaries = _validate_zip_layout(zip_bytes, entries, cd_offset)
    return entries, boundaries


def _parse_zip64_extra_sizes(extra: bytes) -> tuple[int, int] | None:
    """로컬 파일 헤더 extra 필드에서 ZIP64(0x0001) (uncompressed, compressed) 크기를 읽는다."""
    pos = 0
    found: tuple[int, int] | None = None
    while pos < len(extra):
        if pos + 4 > len(extra):
            return None
        header_id = int.from_bytes(extra[pos:pos + 2], "little")
        data_size = int.from_bytes(extra[pos + 2:pos + 4], "little")
        pos += 4
        if pos + data_size > len(extra):
            return None
        if header_id == 0x0001:
            if found is not None or data_size < 16:
                return None
            uncomp_size = int.from_bytes(extra[pos:pos + 8], "little")
            comp_size = int.from_bytes(extra[pos + 8:pos + 16], "little")
            found = (uncomp_size, comp_size)
        pos += data_size
    return found


def _validate_data_descriptor(
    zip_bytes: bytes,
    data_end: int,
    next_boundary: int,
    info: _ZipEntry,
) -> None:
    """data descriptor 가 다음 레코드와 겹치지 않고 CRC·크기가 일치하는지 검증한다."""
    tail = zip_bytes[data_end:next_boundary]
    expected_crc = info.CRC & 0xFFFFFFFF
    expected_comp = info.compress_size
    expected_uncomp = info.file_size

    def _matches_32(offset: int) -> bool:
        if expected_comp > 0xFFFFFFFF or expected_uncomp > 0xFFFFFFFF:
            return False
        if len(tail) < offset + 12:
            return False
        crc = int.from_bytes(tail[offset:offset + 4], "little")
        comp = int.from_bytes(tail[offset + 4:offset + 8], "little")
        uncomp = int.from_bytes(tail[offset + 8:offset + 12], "little")
        return crc == expected_crc and comp == expected_comp and uncomp == expected_uncomp

    def _matches_64(offset: int) -> bool:
        if len(tail) < offset + 20:
            return False
        crc = int.from_bytes(tail[offset:offset + 4], "little")
        comp = int.from_bytes(tail[offset + 4:offset + 12], "little")
        uncomp = int.from_bytes(tail[offset + 12:offset + 20], "little")
        return crc == expected_crc and comp == expected_comp and uncomp == expected_uncomp

    if tail.startswith(b"PK\x07\x08"):
        if _matches_32(4) or _matches_64(4):
            return
    elif _matches_32(0) or _matches_64(0):
        return
    raise DartCollectError("corpCode.xml ZIP data descriptor 가 손상되었거나 헤더와 일치하지 않습니다.")


def _zip_member_payload(
    zip_bytes: bytes,
    info: _ZipEntry,
    next_boundary: int | None = None,
) -> bytes:
    """중앙 디렉터리 정보로 로컬 파일 헤더를 검증하고 실제 압축 데이터 바이트를 꺼낸다."""
    offset = info.header_offset
    bound = len(zip_bytes) if next_boundary is None else next_boundary
    if offset < 0 or bound > len(zip_bytes) or offset + 30 > bound:
        raise DartCollectError("corpCode.xml ZIP 로컬 파일 헤더가 손상되었습니다.")
    header = zip_bytes[offset:offset + 30]
    if header[:4] != b"PK\x03\x04":
        raise DartCollectError("corpCode.xml ZIP 로컬 파일 헤더 서명이 올바르지 않습니다.")
    local_flags = int.from_bytes(header[6:8], "little")
    local_method = int.from_bytes(header[8:10], "little")
    local_crc = int.from_bytes(header[14:18], "little")
    local_comp_size = int.from_bytes(header[18:22], "little")
    local_uncomp_size = int.from_bytes(header[22:26], "little")
    name_len = int.from_bytes(header[26:28], "little")
    extra_len = int.from_bytes(header[28:30], "little")

    if bool(local_flags & 0x08) != bool(info.flag_bits & 0x08):
        raise DartCollectError("corpCode.xml ZIP 로컬/중앙 헤더의 data descriptor 플래그가 일치하지 않습니다.")
    if bool(local_flags & 0x800) != bool(info.flag_bits & 0x800):
        raise DartCollectError("corpCode.xml ZIP 로컬/중앙 헤더의 UTF-8 파일명 플래그가 일치하지 않습니다.")

    name_start = offset + 30
    name_end = name_start + name_len
    extra_end = name_end + extra_len
    if extra_end > bound:
        raise DartCollectError("corpCode.xml ZIP 로컬 파일 헤더 길이가 손상되었습니다.")

    local_fname_bytes = zip_bytes[name_start:name_end]
    encoding = "utf-8" if (local_flags & 0x800) else "cp437"
    try:
        local_fname = local_fname_bytes.decode(encoding, errors="strict")
    except UnicodeDecodeError:
        raise DartCollectError("corpCode.xml ZIP 로컬 파일명을 해석할 수 없습니다.") from None
    if local_fname != info.filename:
        raise DartCollectError("corpCode.xml ZIP 로컬 파일명이 중앙 디렉터리와 다릅니다.")
    if local_method != info.compress_type:
        raise DartCollectError("corpCode.xml ZIP 로컬 압축 방식이 중앙 디렉터리와 다릅니다.")
    if info.compress_size < 0 or info.file_size < 0:
        raise DartCollectError("corpCode.xml ZIP 크기 정보가 올바르지 않습니다.")

    if (local_flags & 0x08) == 0:
        if local_crc != (info.CRC & 0xFFFFFFFF):
            raise DartCollectError("corpCode.xml ZIP 로컬 CRC 가 중앙 디렉터리와 다릅니다.")
        if local_comp_size == 0xFFFFFFFF or local_uncomp_size == 0xFFFFFFFF:
            if local_comp_size != 0xFFFFFFFF or local_uncomp_size != 0xFFFFFFFF:
                raise DartCollectError("corpCode.xml ZIP 로컬 ZIP64 크기 센티널이 올바르지 않습니다.")
            z64_sizes = _parse_zip64_extra_sizes(zip_bytes[name_end:extra_end])
            if z64_sizes is None:
                raise DartCollectError("corpCode.xml ZIP 로컬 ZIP64 확장 필드가 손상되었습니다.")
            z64_uncomp, z64_comp = z64_sizes
            if z64_uncomp != info.file_size or z64_comp != info.compress_size:
                raise DartCollectError("corpCode.xml ZIP 로컬 ZIP64 크기가 중앙 디렉터리와 다릅니다.")
        elif local_uncomp_size != info.file_size or local_comp_size != info.compress_size:
            raise DartCollectError("corpCode.xml ZIP 로컬 파일 크기가 중앙 디렉터리와 다릅니다.")

    start = extra_end
    end = start + info.compress_size
    if start < offset or end < start or end > bound:
        raise DartCollectError("corpCode.xml ZIP 압축 데이터 범위가 손상되었습니다.")
    if (local_flags & 0x08) != 0:
        _validate_data_descriptor(zip_bytes, end, bound, info)
    return zip_bytes[start:end]


def _validate_zip_layout(
    zip_bytes: bytes,
    infos: list[_ZipEntry],
    cd_offset: int,
) -> dict[int, int]:
    """모든 ZIP 엔트리의 로컬 헤더와 데이터 범위가 중앙 디렉터리 이전에 겹치지 않는지 확인한다."""
    if not infos:
        return {}
    seen_offsets: set[int] = set()
    for info in infos:
        if info.header_offset < 0 or info.header_offset >= cd_offset:
            raise DartCollectError("corpCode.xml ZIP 로컬 파일 헤더 위치가 올바르지 않습니다.")
        if info.header_offset in seen_offsets:
            raise DartCollectError("corpCode.xml ZIP 로컬 파일 헤더 위치가 중복됩니다.")
        seen_offsets.add(info.header_offset)

    sorted_infos = sorted(infos, key=lambda item: item.header_offset)
    boundaries: dict[int, int] = {}
    for idx, info in enumerate(sorted_infos):
        next_boundary = sorted_infos[idx + 1].header_offset if idx + 1 < len(sorted_infos) else cd_offset
        _zip_member_payload(zip_bytes, info, next_boundary=next_boundary)
        boundaries[info.header_offset] = next_boundary
    return boundaries


def _read_zip_member_bounded(
    zip_bytes: bytes,
    info: _ZipEntry,
    next_boundary: int | None = None,
) -> bytes:
    """중앙 디렉터리·로컬 헤더가 검증된 엔트리의 원시 압축 데이터를 직접 해제한다."""
    if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise DartCollectError(f"지원하지 않는 ZIP 압축 방식입니다: {info.compress_type}")
    if info.file_size > MAX_CORP_XML_BYTES:
        raise DartCollectError(
            f"corpCode.xml 압축 해제 크기가 제한({MAX_CORP_XML_BYTES // (1024 * 1024)}MB)을 넘습니다."
        )
    payload = _zip_member_payload(zip_bytes, info, next_boundary=next_boundary)
    if info.compress_type == zipfile.ZIP_STORED:
        data = payload
        if len(data) > MAX_CORP_XML_BYTES:
            raise DartCollectError(
                f"corpCode.xml 압축 해제 크기가 제한({MAX_CORP_XML_BYTES // (1024 * 1024)}MB)을 넘습니다."
            )
        if len(data) != info.file_size:
            raise DartCollectError("corpCode.xml 압축 해제 크기가 헤더와 다릅니다.")
    else:
        decomp = zlib.decompressobj(-zlib.MAX_WBITS)
        try:
            data = decomp.decompress(payload, MAX_CORP_XML_BYTES + 1)
        except zlib.error as exc:
            raise DartCollectError(f"corpCode.xml 압축 해제 실패: {exc}") from None
        if len(data) > MAX_CORP_XML_BYTES:
            raise DartCollectError(
                f"corpCode.xml 압축 해제 크기가 제한({MAX_CORP_XML_BYTES // (1024 * 1024)}MB)을 넘습니다."
            )
        if not decomp.eof or decomp.unconsumed_tail or decomp.unused_data:
            raise DartCollectError("corpCode.xml 압축 스트림이 완전하지 않습니다.")
        if len(data) != info.file_size:
            raise DartCollectError("corpCode.xml 압축 해제 크기가 헤더와 다릅니다.")
    if (zlib.crc32(data) & 0xFFFFFFFF) != (info.CRC & 0xFFFFFFFF):
        raise DartCollectError("corpCode.xml CRC 검증에 실패했습니다.")
    return data


def parse_corp_code_xml(zip_bytes: bytes) -> pd.DataFrame:
    """corpCode.xml ZIP 에서 종목코드가 있는 법인 대응표를 파싱한다."""
    entries, boundaries = _validate_and_parse_zip_directory(zip_bytes)
    xml_entries = [entry for entry in entries if entry.filename.lower().endswith(".xml")]
    if not xml_entries:
        raise DartCollectError("corpCode.xml ZIP 안에 XML 파일이 없습니다.")
    entry = xml_entries[0]

    xml_bytes = _read_zip_member_bounded(
        zip_bytes,
        entry,
        next_boundary=boundaries[entry.header_offset],
    )
    root = _parse_xml_bytes(xml_bytes, "corpCode.xml")
    rows: list[dict[str, str]] = []
    for item in root.findall("list"):
        stock_code = (item.findtext("stock_code") or "").strip()
        if not stock_code:
            continue
        try:
            corp_code = _validate_corp_code((item.findtext("corp_code") or "").strip())
        except ValueError:
            continue
        rows.append({
            "corp_code": corp_code,
            "corp_name": (item.findtext("corp_name") or "").strip(),
            "stock_code": stock_code,
            "modify_date": (item.findtext("modify_date") or "").strip(),
        })
    return pd.DataFrame(rows, columns=["corp_code", "corp_name", "stock_code", "modify_date"])


def load_kind_delisted_optional(
    con: sqlite3.Connection,
    csv_path: Path = KIND_GROUPED_CSV,
) -> pd.DataFrame:
    """폐지 여부 대조용 KIND 목록을 DB 또는 커밋 CSV 에서 읽는다 (없으면 빈 표)."""
    df = pd.read_sql_query(
        "SELECT stock_code, name, delist_date, reason, reason_group FROM kind_delisted",
        con,
        dtype={"stock_code": str, "name": str, "delist_date": str, "reason": str, "reason_group": str},
    )
    if not df.empty:
        return df
    if csv_path.exists():
        return pd.read_csv(csv_path, dtype={"stock_code": str, "delist_date": str})
    return pd.DataFrame(columns=["stock_code", "name", "delist_date", "reason", "reason_group"])


def map_stock_codes(
    members_df: pd.DataFrame,
    corp_xml_df: pd.DataFrame,
    kind_df: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """S2 고유 종목코드를 corpCode.xml 로 매핑해 (성공, 실패, 중복경고) 표를 반환한다."""
    s2_sorted = members_df.sort_values(["stock_code", "year"])
    s2_uniq = (
        s2_sorted.groupby("stock_code", as_index=False)
        .agg(
            s2_name=("name", "last"),
            s2_first_year=("year", "min"),
            s2_last_year=("year", "max"),
            n_years=("year", "nunique"),
        )
        .sort_values("stock_code")
        .reset_index(drop=True)
    )
    s2_uniq["ends_with_0"] = s2_uniq["stock_code"].str.endswith("0")

    if kind_df is not None and not kind_df.empty:
        k_sub = (
            kind_df.sort_values("delist_date")
            .drop_duplicates("stock_code", keep="last")[["stock_code", "delist_date", "reason_group"]]
        )
        s2_uniq = s2_uniq.merge(k_sub, on="stock_code", how="left")
        s2_uniq["is_delisted"] = s2_uniq["delist_date"].notna()
        s2_uniq["delist_date"] = s2_uniq["delist_date"].fillna("")
        s2_uniq["reason_group"] = s2_uniq["reason_group"].fillna("")
    else:
        s2_uniq["is_delisted"] = False
        s2_uniq["delist_date"] = ""
        s2_uniq["reason_group"] = ""

    target_codes = set(s2_uniq["stock_code"])
    xml_sub = corp_xml_df[corp_xml_df["stock_code"].isin(target_codes)].copy()

    # 선택지 A: 같은 stock_code 에 corp_code 가 2개 이상이면 modify_date 최신 선택 + 중복 목록 반환
    dup_mask = xml_sub.duplicated("stock_code", keep=False)
    dup_df = (
        xml_sub[dup_mask]
        .sort_values(["stock_code", "modify_date", "corp_code"], ascending=[True, False, False])
        .reset_index(drop=True)
    )
    xml_dedup = (
        xml_sub.sort_values(["stock_code", "modify_date", "corp_code"], ascending=[True, False, False])
        .drop_duplicates("stock_code", keep="first")
        .reset_index(drop=True)
    )

    merged = s2_uniq.merge(xml_dedup, on="stock_code", how="left")
    mapped = merged[merged["corp_code"].notna()].copy()
    mapped = mapped[
        [
            "stock_code",
            "corp_code",
            "corp_name",
            "s2_name",
            "modify_date",
            "ends_with_0",
            "is_delisted",
            "delist_date",
            "reason_group",
        ]
    ].sort_values("stock_code").reset_index(drop=True)

    failed = merged[merged["corp_code"].isna()].copy()
    failed = failed[
        [
            "stock_code",
            "s2_name",
            "ends_with_0",
            "s2_first_year",
            "s2_last_year",
            "n_years",
            "is_delisted",
            "delist_date",
            "reason_group",
        ]
    ].sort_values(["ends_with_0", "stock_code"], ascending=[False, True]).reset_index(drop=True)
    return mapped, failed, dup_df


def is_financial_induty(induty_code: str) -> bool:
    """표준산업분류코드 앞 두 자리가 64·65·66(금융 및 보험업)인지 판별한다."""
    code = str(induty_code or "").strip()
    return len(code) >= 2 and code[:2] in FINANCIAL_INDUTY_PREFIXES


def is_nonfinancial_holding(induty_code: str, corp_name: str) -> bool:
    """지주회사 코드(649·64992·64999)이면서 회사명에 '금융지주' 가 없는 비금융 지주회사인지 판별한다."""
    code = str(induty_code or "").strip()
    return code in HOLDING_INDUTY_CODES and FINANCIAL_HOLDING_KEYWORD not in str(corp_name)


def excluded_special_category(corp_name: str, stock_code: str) -> str:
    """표본에서 뺄 리츠·선박투자회사·외국기업이면 분류 이름을, 아니면 빈 문자열을 반환한다."""
    for keyword, category in EXCLUDED_SPECIAL_KEYWORDS.items():
        if keyword in str(corp_name):
            return category
    if str(stock_code).startswith(FOREIGN_STOCK_PREFIX):
        return "외국기업"
    return ""


def excluded_special_categories(corp_df: pd.DataFrame) -> list[str]:
    """기업 표의 행마다 excluded_special_category 를 구한다."""
    return [excluded_special_category(n, c) for n, c in zip(corp_df["corp_name"], corp_df["stock_code"])]


def fetch_company_info(corp_code: str, api_key: str) -> dict[str, str]:
    """OpenDART company.json 으로 기업 개황·업종코드를 조회한다."""
    body = dart_request_json("company.json", api_key, {"corp_code": corp_code})
    return {
        "status": mask_secrets(str(body.get("status", "")).strip(), (api_key,)),
        "message": mask_secrets(str(body.get("message", "")).strip(), (api_key,)),
        "corp_code": corp_code,
        "corp_name": str(body.get("corp_name", "")).strip(),
        "stock_code": str(body.get("stock_code", "")).strip(),
        "corp_cls": str(body.get("corp_cls", "")).strip(),
        "induty_code": str(body.get("induty_code", "")).strip(),
        "acc_mt": str(body.get("acc_mt", "")).strip(),
    }


def save_dart_corp_row(con: sqlite3.Connection, row: dict[str, str]) -> None:
    """비금융 기업 1건을 dart_corp 테이블에 저장하고 즉시 커밋한다."""
    con.execute(
        "INSERT OR REPLACE INTO dart_corp "
        "(corp_code, corp_name, stock_code, corp_cls, induty_code, fetched_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            row["corp_code"],
            row["corp_name"],
            row["stock_code"],
            row["corp_cls"],
            row["induty_code"],
            row["fetched_at"],
        ),
    )
    con.commit()


def export_dart_corp_csv(
    con: sqlite3.Connection,
    out_path: Path = DART_CORP_CSV,
) -> pd.DataFrame:
    """DB 의 dart_corp 전체를 정렬해 CSV 로 내보낸다."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df = pd.read_sql_query(
        "SELECT corp_code, corp_name, stock_code, corp_cls, induty_code, fetched_at "
        "FROM dart_corp ORDER BY stock_code, corp_code",
        con,
        dtype={
            "corp_code": str,
            "corp_name": str,
            "stock_code": str,
            "corp_cls": str,
            "induty_code": str,
            "fetched_at": str,
        },
    )
    df.to_csv(out_path, index=False, encoding="utf-8-sig")
    return df


def detect_special_stocks(
    corp_df: pd.DataFrame,
    kind_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """dart_corp 에서 리츠·외국기업(DR)·스팩·선박/인프라펀드 등 특수 종목 후보를 탐지한다."""
    delisted_codes = set(kind_df["stock_code"]) if (kind_df is not None and not kind_df.empty) else set()
    reit_pat = re.compile(r"리츠|REIT|부동산투자회사", re.IGNORECASE)
    spac_pat = re.compile(r"스팩|SPAC|기업인수목적", re.IGNORECASE)
    fund_pat = re.compile(
        r"선박투자|선박|맥쿼리|맵스|하이골드|바다로|하나니켈|베트남개발|한국패러랠|트러스제|코크렙|펀드|투자회사",
        re.IGNORECASE,
    )
    infra_pat = re.compile(r"인프라", re.IGNORECASE)
    infra_exclude = re.compile(r"현대인프라코어|두산인프라코어", re.IGNORECASE)

    rows: list[dict[str, object]] = []
    for _, r in corp_df.iterrows():
        code = str(r["stock_code"]).strip()
        name = str(r["corp_name"]).strip()
        induty = str(r["induty_code"]).strip()
        tags: list[str] = []

        if code.startswith(FOREIGN_STOCK_PREFIX):
            tags.append("외국기업/DR")
        if spac_pat.search(name):
            tags.append("스팩(SPAC)")
        if reit_pat.search(name) and "메리츠" not in name:
            tags.append("리츠(REIT)")
        if fund_pat.search(name) or (infra_pat.search(name) and not infra_exclude.search(name)):
            tags.append("선박·인프라·펀드")

        if tags:
            rows.append({
                "category": "|".join(tags),
                "corp_code": str(r["corp_code"]).strip(),
                "stock_code": code,
                "corp_name": name,
                "corp_cls": str(r["corp_cls"]).strip(),
                "induty_code": induty,
                "is_delisted": code in delisted_codes,
            })

    cols = ["category", "corp_code", "stock_code", "corp_name", "corp_cls", "induty_code", "is_delisted"]
    if not rows:
        return pd.DataFrame(columns=cols)
    return pd.DataFrame(rows, columns=cols).sort_values(["category", "stock_code"]).reset_index(drop=True)


def remove_excluded_special(con: sqlite3.Connection, kind_df: pd.DataFrame) -> pd.DataFrame:
    """dart_corp 에서 리츠·선박투자회사·외국기업을 지우고, 지운 기업 목록을 반환한다."""
    df = pd.read_sql_query(
        "SELECT corp_code, stock_code, corp_name, corp_cls, induty_code FROM dart_corp ORDER BY stock_code",
        con,
        dtype=str,
    )
    df.insert(0, "category", excluded_special_categories(df))
    removed = df[df["category"] != ""].reset_index(drop=True)
    delist_dates = {} if kind_df.empty else dict(zip(kind_df["stock_code"], kind_df["delist_date"]))
    removed["is_delisted"] = removed["stock_code"].isin(delist_dates)
    removed["delist_date"] = removed["stock_code"].map(delist_dates).fillna("")
    con.executemany("DELETE FROM dart_corp WHERE corp_code = ?", [(c,) for c in removed["corp_code"]])
    con.commit()
    return removed.sort_values(["category", "stock_code"]).reset_index(drop=True)


def _export_corps_review_outputs(
    con: sqlite3.Connection,
    kind_df: pd.DataFrame,
    excluded_fin: list[dict[str, object]],
    dart_corp_csv: Path | None = None,
    excluded_csv: Path | None = None,
    special_csv: Path | None = None,
    excluded_special_csv: Path | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    dart_corp_csv = dart_corp_csv or DART_CORP_CSV
    excluded_csv = excluded_csv or CORP_EXCLUDED_FIN_CSV
    special_csv = special_csv or SPECIAL_STOCKS_CSV
    excluded_special_csv = excluded_special_csv or CORP_EXCLUDED_SPECIAL_CSV

    removed_df = remove_excluded_special(con, kind_df)
    excluded_special_csv.parent.mkdir(parents=True, exist_ok=True)
    removed_df.to_csv(excluded_special_csv, index=False, encoding="utf-8-sig")

    corp_df = export_dart_corp_csv(con, dart_corp_csv)

    fin_cols = [
        "corp_code",
        "stock_code",
        "corp_name",
        "corp_cls",
        "induty_code",
        "is_delisted",
        "delist_date",
    ]
    fin_df = (
        pd.DataFrame(excluded_fin, columns=fin_cols).sort_values("stock_code").reset_index(drop=True)
        if excluded_fin
        else pd.DataFrame(columns=fin_cols)
    )
    excluded_csv.parent.mkdir(parents=True, exist_ok=True)
    fin_df.to_csv(excluded_csv, index=False, encoding="utf-8-sig")

    special_df = detect_special_stocks(corp_df, kind_df)
    special_csv.parent.mkdir(parents=True, exist_ok=True)
    special_df.to_csv(special_csv, index=False, encoding="utf-8-sig")
    return corp_df, fin_df, special_df, removed_df


def cmd_corps(
    limit: int | None,
    db_path: Path = DB_PATH,
    sleep_sec: float = DART_SLEEP_SEC,
) -> None:
    """3·4단계: corpCode.xml 매핑 + company.json 업종 필터(금융업·리츠·선박투자회사 제외, 비금융 지주 포함)."""
    if limit is not None and not (MIN_LIMIT <= limit <= MAX_LIMIT):
        raise ValueError(f"--limit 는 {MIN_LIMIT} 이상 {MAX_LIMIT} 이하의 정수여야 합니다.")

    api_key = load_secrets("DART_API_KEY")["DART_API_KEY"]

    with connect_db(db_path) as con:
        members_df = load_kospi_members_for_crosscheck(con)
        kind_df = load_kind_delisted_optional(con)

        print("3단계: OpenDART corpCode.xml 다운로드 및 종목코드 매핑 시작...")
        zip_bytes = download_corp_code_xml(api_key)
        corp_xml_df = parse_corp_code_xml(zip_bytes)
        mapped_df, fail_df, dup_df = map_stock_codes(members_df, corp_xml_df, kind_df)

        CORP_MAP_FAIL_CSV.parent.mkdir(parents=True, exist_ok=True)
        fail_df.to_csv(CORP_MAP_FAIL_CSV, index=False, encoding="utf-8-sig")

        fail_common = int(fail_df["ends_with_0"].sum())
        fail_other = int((~fail_df["ends_with_0"]).sum())
        fail_delisted = int(fail_df["is_delisted"].sum())
        mapped_delisted = int(mapped_df["is_delisted"].sum())
        print(
            f"  corpCode.xml 종목코드 보유 법인: {len(corp_xml_df)}건 | "
            f"S2 고유 종목 {len(mapped_df) + len(fail_df)}개 → "
            f"매핑 성공 {len(mapped_df)}개 (폐지 {mapped_delisted}개), "
            f"매핑 실패 {len(fail_df)}개 (끝자리 0: {fail_common}개, 비보통주 등: {fail_other}개, 폐지: {fail_delisted}개)"
        )
        if not dup_df.empty:
            dup_codes = dup_df["stock_code"].unique().tolist()
            print(f"  ! 경고: corpCode.xml 중복 stock_code {len(dup_codes)}건 (modify_date 최신 선택): {dup_codes}")
            print(dup_df[["stock_code", "corp_code", "corp_name", "modify_date"]].to_string(index=False))
        if fail_common > 0:
            print("  ! 끝자리 0 종목 중 매핑 실패 목록 (상위 20건):")
            print(
                fail_df[fail_df["ends_with_0"]][
                    ["stock_code", "s2_name", "s2_first_year", "s2_last_year", "is_delisted", "delist_date"]
                ]
                .head(20)
                .to_string(index=False)
            )

        existing_codes = {
            r[0] for r in con.execute("SELECT corp_code FROM dart_corp").fetchall()
        }
        pending_df = mapped_df[~mapped_df["corp_code"].isin(existing_codes)].reset_index(drop=True)
        skipped_existing = len(mapped_df) - len(pending_df)
        if limit is not None:
            pending_df = pending_df.head(limit).reset_index(drop=True)

        expected_calls = 1 + len(pending_df)
        print(
            f"\n4단계: company.json 업종 조회 시작 — 대상 {len(pending_df)}개 "
            f"(기존 dart_corp 건너뜀 {skipped_existing}개, 예상 총 호출 {expected_calls}건 / 일일 한도 {DART_DAILY_LIMIT}건)"
        )
        if expected_calls > DART_DAILY_LIMIT:
            print(
                f"  ! 경고: 예상 호출 수({expected_calls}건)가 일일 한도({DART_DAILY_LIMIT}건)를 넘습니다. "
                "--limit 옵션으로 나눠 실행하세요."
            )

        excluded_fin: list[dict[str, object]] = []
        status_013: list[dict[str, object]] = []
        missing_induty: list[dict[str, object]] = []
        non_dec_acc: list[dict[str, object]] = []
        delisted_checked = 0
        delisted_with_induty = 0
        queried = 0

        try:
            for idx, row in pending_df.iterrows():
                if idx > 0 and sleep_sec > 0:
                    time.sleep(sleep_sec)
                info = fetch_company_info(str(row["corp_code"]), api_key)
                queried += 1

                if info["status"] == "013":
                    status_013.append({
                        "corp_code": row["corp_code"],
                        "stock_code": row["stock_code"],
                        "corp_name": row["corp_name"],
                        "is_delisted": bool(row["is_delisted"]),
                    })
                    continue

                corp_name = info["corp_name"] or str(row["corp_name"])
                # 폐지 기업은 company.json 의 stock_code 가 비어 있을 수 있어 S2 종목코드를 보존
                stock_code = info["stock_code"] or str(row["stock_code"])
                induty_code = info["induty_code"]
                is_delisted = bool(row["is_delisted"])

                if is_delisted:
                    delisted_checked += 1
                    if induty_code:
                        delisted_with_induty += 1

                if info["acc_mt"] and info["acc_mt"] != "12":
                    non_dec_acc.append({
                        "corp_code": row["corp_code"],
                        "stock_code": stock_code,
                        "corp_name": corp_name,
                        "acc_mt": info["acc_mt"],
                    })

                if is_financial_induty(induty_code) and not is_nonfinancial_holding(induty_code, corp_name):
                    excluded_fin.append({
                        "corp_code": row["corp_code"],
                        "stock_code": stock_code,
                        "corp_name": corp_name,
                        "corp_cls": info["corp_cls"],
                        "induty_code": induty_code,
                        "is_delisted": is_delisted,
                        "delist_date": str(row["delist_date"]),
                    })
                    continue

                if not induty_code:
                    missing_induty.append({
                        "corp_code": row["corp_code"],
                        "stock_code": stock_code,
                        "corp_name": corp_name,
                        "is_delisted": is_delisted,
                    })

                save_dart_corp_row(
                    con,
                    {
                        "corp_code": str(row["corp_code"]),
                        "corp_name": corp_name,
                        "stock_code": stock_code,
                        "corp_cls": info["corp_cls"],
                        "induty_code": induty_code,
                        "fetched_at": _utc_now_iso(),
                    },
                )

                if queried % 100 == 0:
                    print(f"  진행: {queried}/{len(pending_df)}건 조회 완료...")
        except DartQuotaError as exc:
            _export_corps_review_outputs(con, kind_df, excluded_fin)
            remaining = len(pending_df) - queried
            print(f"  ! {exc}")
            print(f"  받은 데까지 저장했습니다 (조회 {queried}건, 남은 {remaining}건). 내일 다시 실행하면 이어서 진행합니다.")
            sys.exit(1)

        corp_df, fin_df, special_df, removed_df = _export_corps_review_outputs(con, kind_df, excluded_fin)

    print("\n=== 4단계 업종 필터 요약 ===")
    print(f"  company.json 조회: {queried}건 (013 데이터 없음: {len(status_013)}건)")
    print(f"  금융·보험업(64·65·66) 제외: {len(fin_df)}건")
    removed_counts = {cat: int(cnt) for cat, cnt in removed_df["category"].value_counts().items()}
    print(f"  리츠·선박투자회사·외국기업 제외: {len(removed_df)}건 {removed_counts}")
    holding_cnt = sum(is_nonfinancial_holding(c, n) for c, n in zip(corp_df["induty_code"], corp_df["corp_name"]))
    print(f"  비금융 저장(dart_corp 누적): {len(corp_df)}건 (지주회사 코드 {holding_cnt}건 포함)")
    print(f"  폐지 기업 company.json 업종 보유: {delisted_with_induty}/{delisted_checked}건")
    print(f"  induty_code 결측(비금융 유지): {len(missing_induty)}건")
    print(f"  결산월이 12월이 아닌 기업(참고): {len(non_dec_acc)}건")
    if status_013:
        print("  ! company.json 013 목록:", status_013[:10])
    if missing_induty:
        print("  ! induty_code 결측 목록:", missing_induty[:10])

    print("\n=== 표본에 남은 특수 종목 후보 (special_stocks.csv) ===")
    if special_df.empty:
        print("  (후보 없음)")
    else:
        for cat, cnt in special_df["category"].value_counts().items():
            print(f"  {cat}: {int(cnt)}건")
        print(f"  합계: {len(special_df)}건")

    # 연도별 흐름 요약 (S2 전체 → corpCode 매핑 성공 → dart_corp 비금융)
    mapped_set = set(mapped_df["stock_code"])
    nonfin_set = set(corp_df["stock_code"])
    flow_rows = []
    for yr, grp in members_df.groupby("year"):
        codes = set(grp["stock_code"])
        flow_rows.append({
            "year": int(yr),
            "kospi_total": len(codes),
            "mapped_dart": len(codes & mapped_set),
            "non_financial_dart_corp": len(codes & nonfin_set),
        })
    print("\n=== 연도별 기업 수 흐름 (현재 dart_corp 기준) ===")
    print(pd.DataFrame(flow_rows).to_string(index=False))

    print(
        f"\n저장 완료: {db_path}, {DART_CORP_CSV}, "
        f"{CORP_MAP_FAIL_CSV}, {CORP_EXCLUDED_FIN_CSV}, {CORP_EXCLUDED_SPECIAL_CSV}, {SPECIAL_STOCKS_CSV}"
    )


# ── 5단계: 재무제표 원자료 (OpenDART fnlttSinglAcntAll) ──────────
def load_dart_corp(con: sqlite3.Connection, csv_path: Path | None = None) -> pd.DataFrame:
    """DB 의 dart_corp 를 읽고(비어 있으면 커밋된 dart_corp.csv 로 채움), 표본에서 뺄 기업은 거른다.

    제외 규칙이 바뀌어도 corps 를 다시 실행하지 않도록 읽을 때 한 번 더 거른다.
    """
    csv_path = csv_path or DART_CORP_CSV
    cols = ["corp_code", "corp_name", "stock_code", "corp_cls", "induty_code", "fetched_at"]
    sql = f"SELECT {', '.join(cols)} FROM dart_corp ORDER BY stock_code"
    df = pd.read_sql_query(sql, con, dtype=str)
    if df.empty:
        if not csv_path.exists():
            raise DartCollectError(f"dart_corp 가 비어 있고 {csv_path} 도 없습니다. 먼저 corps 를 실행하세요.")
        csv_df = pd.read_csv(csv_path, dtype=str, encoding="utf-8-sig", keep_default_na=False)
        for row in csv_df[cols].to_dict("records"):
            save_dart_corp_row(con, row)
        print(f"참고: DB 의 dart_corp 가 비어 있어 {csv_path} ({len(csv_df)}행)을 적재했습니다.")
        df = pd.read_sql_query(sql, con, dtype=str)
    keep = [category == "" for category in excluded_special_categories(df)]
    return df[keep].reset_index(drop=True)


def build_fs_targets(members_df: pd.DataFrame, corp_df: pd.DataFrame) -> pd.DataFrame:
    """t년 말에 상장돼 있던 (기업, t년) 조합만 만든다 (R1). 종목코드·연도 순으로 정렬한다."""
    return (
        members_df[["year", "stock_code"]]
        .merge(corp_df[["corp_code", "stock_code", "corp_name"]], on="stock_code", how="inner")
        .sort_values(["stock_code", "year"])
        .reset_index(drop=True)
    )


def attach_fetch_status(con: sqlite3.Connection, targets: pd.DataFrame) -> pd.DataFrame:
    """대상마다 연결(CFS)·개별(OFS) 요청의 응답 상태를 붙인다 (요청한 적 없으면 빈 문자열)."""
    rows = con.execute("SELECT corp_code, bsns_year, fs_div, status FROM dart_fetch_log").fetchall()
    done = {(r[0], int(r[1]), r[2]): r[3] for r in rows}
    out = targets.copy()
    for fs_div in (CFS, OFS):
        out[fs_div] = [done.get((c, int(y), fs_div), "") for c, y in zip(targets["corp_code"], targets["year"])]
    return out


def select_fs_candidates(status_df: pd.DataFrame, fs_div: str) -> pd.DataFrame:
    """fs_div 로 요청할 대상을 고른다. 개별재무제표는 연결재무제표가 없는 (기업, 연도)만 해당한다."""
    if fs_div == OFS:
        return status_df[status_df[CFS] == NO_DATA_STATUS]
    return status_df


def fetch_fs(
    corp_code: str, year: int, fs_div: str, api_key: str, retry_log: list[int] | None = None
) -> dict[str, object]:
    """사업보고서 재무제표(연결 또는 개별) 전체 계정을 조회한다."""
    return dart_request_json(
        "fnlttSinglAcntAll.json",
        api_key,
        {"corp_code": corp_code, "bsns_year": year, "reprt_code": ANNUAL_REPORT_CODE, "fs_div": fs_div},
        retry_log,
    )


def timed_fetch_fs(
    corp_code: str, year: int, fs_div: str, api_key: str
) -> tuple[dict[str, object], DartCollectError | None, float, int]:
    """fetch_fs 를 실행하고 (응답, 오류, 걸린 초, 재요청 횟수)를 반환한다 (작업 스레드에서 실행)."""
    retry_log: list[int] = []
    started = time.monotonic()
    body: dict[str, object] = {}
    error = None
    try:
        body = fetch_fs(corp_code, year, fs_div, api_key, retry_log)
    except DartCollectError as exc:
        error = exc
    return body, error, time.monotonic() - started, len(retry_log)


def _join_unique(items: list[dict[str, object]], key: str) -> str:
    """항목들의 값을 중복 없이 쉼표로 잇는다 (접수번호·통화는 보고서마다 하나여야 정상)."""
    return ",".join(sorted({str(it.get(key) or "").strip() for it in items} - {""}))


def save_fs_result(
    con: sqlite3.Connection,
    corp_code: str,
    year: int,
    fs_div: str,
    status: str,
    message: str,
    items: list[dict[str, object]],
    elapsed_sec: float = 0.0,
    retries: int = 0,
) -> tuple[int, int]:
    """(기업, 연도) 1건의 계정과 요청 기록을 함께 저장하고 (저장 행 수, 키가 겹친 행 수)를 반환한다."""
    rows = [
        (
            corp_code,
            year,
            fs_div,
            str(it.get("sj_div") or "").strip(),
            str(it.get("account_id") or "").strip(),
            str(it.get("account_nm") or "").strip(),
            str(it.get("thstrm_amount") or "").strip(),
            int(str(it.get("ord") or "0").strip() or 0),
        )
        for it in items
        if str(it.get("sj_div") or "").strip() not in SKIPPED_SJ_DIV
    ]
    unique_keys = {(r[3], r[4], r[5], r[7]) for r in rows}
    with con:  # 계정과 기록이 따로 저장되지 않도록 한 번에 커밋
        con.execute(
            "DELETE FROM dart_fs_raw WHERE corp_code = ? AND bsns_year = ? AND fs_div = ?",
            (corp_code, year, fs_div),
        )
        con.executemany(
            "INSERT OR REPLACE INTO dart_fs_raw "
            "(corp_code, bsns_year, fs_div, sj_div, account_id, account_nm, thstrm_amount, ord) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
        con.execute(
            "INSERT OR REPLACE INTO dart_fetch_log "
            "(corp_code, bsns_year, fs_div, status, message, fetched_at, rcept_no, currency, elapsed_sec, retries) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                corp_code,
                year,
                fs_div,
                status,
                message,
                _utc_now_iso(),
                _join_unique(items, "rcept_no"),
                _join_unique(items, "currency"),
                round(elapsed_sec, 2),
                retries,
            ),
        )
    return len(unique_keys), len(rows) - len(unique_keys)


def export_fs_progress(con: sqlite3.Connection, all_targets: pd.DataFrame, out_path: Path | None = None) -> pd.DataFrame:
    """전체 대상을 연도별로 연결 / 개별로 보완 / 둘 다 없음 / 오류 / 남음 으로 나눠 CSV 로 내보낸다."""
    out_path = out_path or FS_PROGRESS_CSV
    df = attach_fetch_status(con, all_targets)
    # 연결재무제표가 없으면 개별재무제표의 상태가 그 (기업, 연도)의 상태다
    no_cfs = df[CFS] == NO_DATA_STATUS
    final = df[CFS].where(~no_cfs, df[OFS])
    progress = (
        pd.DataFrame({
            "year": df["year"].astype(int),
            "targets": 1,
            "cfs_ok": (~no_cfs & (final == "000")).astype(int),
            "ofs_ok": (no_cfs & (final == "000")).astype(int),
            "none_013": (final == NO_DATA_STATUS).astype(int),
            "error": (final == FETCH_ERROR_STATUS).astype(int),
            "not_requested": (final == "").astype(int),
        })
        .groupby("year", as_index=False)
        .sum()
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    progress.to_csv(out_path, index=False, encoding="utf-8-sig")
    return progress


def export_fs_no_cfs(con: sqlite3.Connection, all_targets: pd.DataFrame, out_path: Path | None = None) -> pd.DataFrame:
    """연결재무제표가 없는 (기업, 연도) 목록과 개별재무제표 유무를 CSV 로 내보낸다."""
    out_path = out_path or FS_NO_CFS_CSV
    df = select_fs_candidates(attach_fetch_status(con, all_targets), OFS)
    labels = {"000": "있음", NO_DATA_STATUS: "없음", FETCH_ERROR_STATUS: "오류", "": "요청 전"}
    df = df.assign(ofs_result=df[OFS].map(labels))[["year", "stock_code", "corp_code", "corp_name", "ofs_result"]]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_path, index=False, encoding="utf-8-sig")
    return df


def _print_fs_summary(con: sqlite3.Connection, all_targets: pd.DataFrame, db_path: Path) -> None:
    """표본에 있는 기업만 대상으로 진행 상황·계정 행 수·통화를 출력한다."""
    progress = export_fs_progress(con, all_targets)
    print("\n=== 연도별 진행 상황 (전체 대상 기준, fs_progress.csv) ===")
    print("cfs_ok 연결 / ofs_ok 개별로 보완 / none_013 둘 다 없음 / error 오류 / not_requested 남음")
    print(progress.to_string(index=False))
    export_fs_no_cfs(con, all_targets)

    names = dict(zip(all_targets["corp_code"], all_targets["corp_name"]))
    rows = pd.read_sql_query(
        "SELECT corp_code, fs_div, sj_div, COUNT(*) AS n FROM dart_fs_raw GROUP BY corp_code, fs_div, sj_div", con
    )
    rows = rows[rows["corp_code"].isin(names)]
    print(f"\n저장된 계정 행: {int(rows['n'].sum())}행 | DB {db_path.stat().st_size / 1e6:.1f}MB")
    for fs_div, grp in rows.groupby("fs_div"):
        print(f"  {FS_DIV_NAMES.get(fs_div, fs_div)}: {grp.groupby('sj_div')['n'].sum().to_dict()}")

    log = pd.read_sql_query(
        "SELECT corp_code, bsns_year, COALESCE(currency, '') AS currency FROM dart_fetch_log WHERE status = '000'", con
    )
    log = log[log["corp_code"].isin(names)]
    print(f"통화별 건수: {log['currency'].value_counts().to_dict()}")
    for (corp_code, cur), grp in log[log["currency"] != "KRW"].groupby(["corp_code", "currency"]):
        years = grp["bsns_year"]
        print(
            f"  ! 원화(KRW)가 아닌 보고서: {names[corp_code]} {cur or '(통화 없음)'} "
            f"{years.min()}~{years.max()} {len(grp)}건"
        )


def _print_response_fields(items: list[dict[str, object]]) -> None:
    fields = sorted(items[0])
    print(f"  응답 항목: {fields}")
    expected = ("rcept_no", "currency", "sj_div", "account_id", "account_nm", "thstrm_amount", "ord")
    missing = [k for k in expected if k not in fields]
    if missing:
        print(f"  ! 경고: 예상한 항목이 응답에 없습니다: {missing}")


def collect_fs(
    con: sqlite3.Connection,
    pending: pd.DataFrame,
    fs_div: str,
    api_key: str,
    deadline: float,
    sleep_sec: float,
) -> dict[str, object]:
    """대기 중인 (기업, 연도)를 최대 FS_WORKERS 건씩 동시에 요청하고, 저장은 이 함수에서 차례로 한다.

    멈출 때는 새 요청만 끊고 이미 보낸 요청의 결과는 받아서 저장한다.
    """
    run: dict[str, object] = {
        "counts": {"000": 0, "013": 0, FETCH_ERROR_STATUS: 0},
        "seconds": [], "retries": [], "dup_rows": 0,
        "stop_reason": "", "timed_out": False, "failed": False,
    }
    counts = run["counts"]
    consecutive_errors = 0
    fields_shown = False
    began = time.monotonic()
    queue = pending.itertuples(index=False)
    in_flight: dict[Future, object] = {}
    accepting = True

    with ThreadPoolExecutor(max_workers=FS_WORKERS) as pool:
        while True:
            while accepting and len(in_flight) < FS_WORKERS:
                row = next(queue, None)
                if row is None:
                    accepting = False
                elif time.monotonic() >= deadline:
                    accepting, run["timed_out"] = False, True
                else:
                    in_flight[pool.submit(timed_fetch_fs, str(row.corp_code), int(row.year), fs_div, api_key)] = row
                    if sleep_sec > 0:
                        time.sleep(sleep_sec)
            if not in_flight:
                return run

            finished, _ = wait(in_flight, return_when=FIRST_COMPLETED)
            for future in finished:
                row = in_flight.pop(future)
                body, error, seconds, retries = future.result()
                if isinstance(error, DartQuotaError):
                    accepting, run["failed"] = False, True
                    run["stop_reason"] = f"{error} 내일 다시 실행하세요."
                    continue

                run["seconds"].append(seconds)
                run["retries"].append(retries)
                corp_code, year = str(row.corp_code), int(row.year)
                if error is not None:
                    # 일시 오류는 기록만 하고 넘어간다 (다음 실행에서 다시 요청)
                    error_text = mask_secrets(str(error), (api_key,))
                    save_fs_result(con, corp_code, year, fs_div, FETCH_ERROR_STATUS, error_text, [], seconds, retries)
                    counts[FETCH_ERROR_STATUS] += 1
                    consecutive_errors += 1
                    print(f"  ! {row.corp_name} {year}: {error_text}")
                    if consecutive_errors >= MAX_CONSECUTIVE_ERRORS and not run["failed"]:
                        accepting, run["failed"] = False, True
                        run["stop_reason"] = f"{MAX_CONSECUTIVE_ERRORS}건 연속으로 실패해 멈췄습니다."
                    continue

                consecutive_errors = 0
                items = list(body.get("list") or [])
                if items and not fields_shown:
                    _print_response_fields(items)
                    fields_shown = True
                status = mask_secrets(str(body.get("status", "")).strip(), (api_key,))
                message = mask_secrets(str(body.get("message", "")).strip(), (api_key,))
                _, dup = save_fs_result(con, corp_code, year, fs_div, status, message, items, seconds, retries)
                run["dup_rows"] += dup
                counts[status] += 1
                requested = sum(counts.values())
                if requested % 200 == 0:
                    print(f"  진행: {requested}/{len(pending)}건 ({(time.monotonic() - began) / 60:.1f}분)")


def _print_fs_run(run: dict[str, object], fs_div: str, pending_cnt: int, elapsed: float) -> None:
    """이번 실행의 건수·속도·멈춘 이유를 출력한다."""
    counts = run["counts"]
    requested = sum(counts.values())
    remaining = pending_cnt - counts["000"] - counts["013"]
    print(f"\n=== 5단계 수집 요약: {FS_DIV_NAMES[fs_div]} ===")
    print(
        f"  요청 {requested}건: 정상 {counts['000']}건, 데이터 없음(013) {counts['013']}건, "
        f"오류 {counts[FETCH_ERROR_STATUS]}건"
    )
    if requested:
        sec, retries = pd.Series(run["seconds"]), pd.Series(run["retries"])
        print(f"  소요 {elapsed / 60:.1f}분 (전체 시간을 건수로 나누면 1건당 {elapsed / requested:.2f}초)")
        print(
            f"  요청 1건의 응답 시간: 중앙값 {sec.median():.1f}초, 평균 {sec.mean():.1f}초, "
            f"상위 10% {sec.quantile(0.9):.1f}초, 최대 {sec.max():.1f}초"
        )
        print(f"  재요청: {int((retries > 0).sum())}건에서 모두 {int(retries.sum())}회")
    if run["dup_rows"]:
        print(f"  ! 경고: 기본키가 겹쳐 합쳐진 계정 행 {run['dup_rows']}개")
    if run["stop_reason"]:
        print(f"  ! {run['stop_reason']}")
    if remaining:
        print(f"  받은 데까지 저장했습니다. 남은 {remaining}건은 같은 설정으로 다시 실행하면 이어서 받습니다.")


def _collect_fs_div(
    con: sqlite3.Connection,
    selected: pd.DataFrame,
    fs_div: str,
    api_key: str,
    started: float,
    max_minutes: int,
    sleep_sec: float,
) -> dict[str, object]:
    """연결 또는 개별재무제표 한 종류를 받고 요약을 출력한다."""
    candidates = select_fs_candidates(attach_fetch_status(con, selected), fs_div)
    pending = candidates[~candidates[fs_div].isin(FETCH_DONE_STATUS)].reset_index(drop=True)
    print(
        f"\n[{FS_DIV_NAMES[fs_div]}] 대상 {len(candidates)}건 (이미 받음 {len(candidates) - len(pending)}건, "
        f"예상 호출 {len(pending)}건 / 일일 한도 {DART_DAILY_LIMIT}건)"
    )
    if len(pending) > DART_DAILY_LIMIT:
        print("  ! 경고: 예상 호출 수가 일일 한도를 넘습니다. --years 나 --limit 로 나눠 실행하세요.")

    began = time.monotonic()
    run = collect_fs(con, pending, fs_div, api_key, started + max_minutes * 60, sleep_sec)
    if run["timed_out"]:
        run["stop_reason"] = f"시간 상한 {max_minutes}분에 도달해 멈췄습니다."
    if not pending.empty:
        _print_fs_run(run, fs_div, len(pending), time.monotonic() - began)
    return run


def cmd_fs(
    years: list[int],
    limit: int | None,
    max_minutes: int,
    db_path: Path = DB_PATH,
    sleep_sec: float = DART_SLEEP_SEC,
) -> None:
    """5단계: (기업, 연도)별 사업보고서 재무제표 원자료를 받아 저장한다 (재개 가능).

    연결재무제표를 먼저 받고, 없다고 나온 (기업, 연도)만 개별재무제표를 이어서 받는다.
    """
    if limit is not None and not (MIN_LIMIT <= limit <= MAX_LIMIT):
        raise ValueError(f"--limit 는 {MIN_LIMIT} 이상 {MAX_LIMIT} 이하의 정수여야 합니다.")
    if not (MIN_MAX_MINUTES <= max_minutes <= MAX_MAX_MINUTES):
        raise ValueError(f"--max-minutes 는 {MIN_MAX_MINUTES} 이상 {MAX_MAX_MINUTES} 이하의 정수여야 합니다.")

    api_key = load_secrets("DART_API_KEY")["DART_API_KEY"]
    started = time.monotonic()

    with connect_db(db_path) as con:
        members_df = load_kospi_members_for_crosscheck(con)
        corp_df = load_dart_corp(con)
        all_targets = build_fs_targets(members_df, corp_df)

        selected = all_targets[all_targets["year"].isin(years)]
        if limit is not None:
            selected = selected[selected["corp_code"].isin(corp_df["corp_code"].head(limit))]
        print(
            f"5단계: 재무제표 수집 시작 — 기업 {selected['corp_code'].nunique()}개, 대상 {len(selected)}건 "
            f"(동시 요청 {FS_WORKERS}건, 시간 상한 {max_minutes}분)"
        )
        for fs_div in (CFS, OFS):
            run = _collect_fs_div(con, selected, fs_div, api_key, started, max_minutes, sleep_sec)
            if run["failed"] or run["timed_out"]:
                break
        _print_fs_summary(con, all_targets, db_path)

    if run["failed"]:
        sys.exit(1)
    print(f"\n저장 완료: {db_path}, {FS_PROGRESS_CSV}, {FS_NO_CFS_CSV}")


# ── 계정 매핑 확인: 대표 기업 출력과 전체 집계 (DB 만 읽고 OpenDART 요청 없음) ──
def load_fs_reports(con: sqlite3.Connection) -> pd.DataFrame:
    """표본에서 재무제표를 받은 (기업, 연도) 목록과, 연결·개별 중 어느 쪽인지를 반환한다."""
    targets = build_fs_targets(load_kospi_members_for_crosscheck(con), load_dart_corp(con))
    status = attach_fetch_status(con, targets)
    reports = pd.concat([
        status[status[CFS] == "000"].assign(fs_div=CFS),
        status[(status[CFS] == NO_DATA_STATUS) & (status[OFS] == "000")].assign(fs_div=OFS),
    ])
    if reports.empty:
        raise DartCollectError("저장된 재무제표가 없습니다. 먼저 fs 를 실행하세요.")
    cols = ["year", "stock_code", "corp_code", "corp_name", "fs_div"]
    return reports[cols].sort_values(["stock_code", "year"]).reset_index(drop=True)


def load_fs_accounts(con: sqlite3.Connection, reports: pd.DataFrame) -> pd.DataFrame:
    """reports 에 있는 보고서의 계정 행을 모두 읽는다. report 는 보고서 번호(reports 의 행 번호)다."""
    accounts = pd.read_sql_query(
        "SELECT corp_code, bsns_year AS year, fs_div, sj_div, ord, account_id, account_nm, thstrm_amount "
        "FROM dart_fs_raw",
        con,
    )
    keys = reports[["corp_code", "year", "fs_div"]].assign(report=reports.index)
    return accounts.merge(keys, on=["corp_code", "year", "fs_div"], how="inner")


def match_accounts(accounts: pd.DataFrame) -> pd.DataFrame:
    """ACCOUNT_RULES 와 관련 있는 계정 행을 찾아 변수 이름과 후보 여부를 붙인다."""
    names = accounts["account_nm"].str.replace(r"\s+", "", regex=True)
    found = []
    for rule in ACCOUNT_RULES:
        related = accounts["sj_div"].isin(rule.sj_divs) & (
            accounts["account_id"].str.contains(rule.id_pattern) | names.str.contains(rule.name_pattern)
        )
        rows = accounts[related]
        found.append(rows.assign(
            variable=rule.variable,
            is_candidate=names[related].str.contains(rule.name_pattern)
            & ~names[related].str.contains(rule.exclude_pattern),
            has_amount=~rows["thstrm_amount"].isin(BLANK_AMOUNTS),
        ))
    return pd.concat(found, ignore_index=True)


def export_account_candidates(matched: pd.DataFrame, out_path: Path | None = None) -> pd.DataFrame:
    """계정 이름·태그마다 몇 개 보고서에 쓰였는지 세어 CSV 로 내보낸다."""
    out_path = out_path or ACCOUNT_CANDIDATES_CSV
    keys = ["variable", "is_candidate", "sj_div", "account_id", "account_nm"]
    per_report = matched.groupby([*keys, "report", "year"], as_index=False)["has_amount"].any()
    table = per_report.groupby(keys, as_index=False).agg(
        reports=("has_amount", "sum"),
        blank_reports=("has_amount", lambda x: int((~x).sum())),
        first_year=("year", "min"),
        last_year=("year", "max"),
    )
    order = {rule.variable: i for i, rule in enumerate(ACCOUNT_RULES)}
    table = (
        table.assign(rank=table["variable"].map(order))
        .sort_values(["rank", "is_candidate", "reports", "account_nm"], ascending=[True, False, False, True])
        .drop(columns="rank")
        .reset_index(drop=True)
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(out_path, index=False, encoding="utf-8-sig")
    return table


def reports_with(matched: pd.DataFrame, variable: str) -> set[int]:
    """variable 후보 계정에 금액이 있는 보고서 번호를 반환한다."""
    rows = matched[(matched["variable"] == variable) & matched["is_candidate"] & matched["has_amount"]]
    return set(rows["report"])


def export_account_missing(firm_year: pd.DataFrame, out_path: Path | None = None) -> pd.DataFrame:
    """영업이익이나 이자를 찾지 못한 보고서 목록을 CSV 로 내보낸다."""
    out_path = out_path or ACCOUNT_MISSING_CSV
    no_op, no_interest = firm_year["op_income"].isna(), firm_year["interest_source"] == NO_INTEREST
    cols = ["year", "stock_code", "corp_code", "corp_name", "fs_div"]
    missing = firm_year.loc[no_op | no_interest, cols].assign(no_op_income=no_op, no_interest=no_interest)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    missing.to_csv(out_path, index=False, encoding="utf-8-sig")
    return missing


def _print_account_coverage(reports: pd.DataFrame, matched: pd.DataFrame) -> None:
    """변수마다 후보 계정이 있는 보고서 수를 출력한다."""
    total = len(reports)
    print(f"\n=== 전체 집계: 재무제표 {total}건 (후보 계정에 금액이 있는 보고서 수) ===")
    for rule in ACCOUNT_RULES:
        found = reports_with(matched, rule.variable)
        by_div = reports[reports.index.isin(found)]["fs_div"].value_counts().to_dict()
        rows = matched[(matched["variable"] == rule.variable) & matched["is_candidate"] & matched["has_amount"]]
        several = int((rows.groupby("report")["thstrm_amount"].nunique() > 1).sum())
        print(
            f"  {rule.label}: {len(found)}건 ({len(found) / total * 100:.1f}%) "
            f"— 연결 {by_div.get(CFS, 0)} / 개별 {by_div.get(OFS, 0)}, 서로 다른 금액이 2개 이상 {several}건"
        )


def _format_amount(value: str) -> str:
    """정수로 읽히면 천 단위 쉼표를 넣고, 아니면 원문 그대로 보여준다."""
    try:
        return f"{int(value.replace(',', '')):,}"
    except ValueError:
        return value or "(빈칸)"


def dump_report(
    con: sqlite3.Connection, report: int, reports: pd.DataFrame, accounts: pd.DataFrame, matched: pd.DataFrame
) -> Path:
    """보고서 1건의 전체 계정을 CSV 로 내보내고, 매핑 후보와 관련 있는 줄만 출력한다."""
    info = reports.loc[report]
    corp_code = _validate_corp_code(str(info["corp_code"]))
    rcept_no = con.execute(
        "SELECT rcept_no FROM dart_fetch_log WHERE corp_code = ? AND bsns_year = ? AND fs_div = ?",
        (corp_code, int(info["year"]), info["fs_div"]),
    ).fetchone()[0]
    cols = ["sj_div", "ord", "account_id", "account_nm", "thstrm_amount"]
    rows = accounts[accounts["report"] == report].sort_values(["sj_div", "ord"])
    out_dir = REVIEW_DIR
    out_path = out_dir / f"dump_{corp_code}_{info['year']}.csv"
    if not out_path.resolve().is_relative_to(out_dir.resolve()):
        raise DartCollectError(f"출력 경로가 허용된 폴더를 벗어났습니다: {out_path}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rows[cols].to_csv(out_path, index=False, encoding="utf-8-sig")

    print(f"\n--- {info['corp_name']} {info['year']} {FS_DIV_NAMES[info['fs_div']]} (계정 {len(rows)}행) ---")
    print(f"DART 원문: https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept_no}")
    related = matched[matched["report"] == report].sort_values(["sj_div", "ord"])
    for rule in ACCOUNT_RULES:
        picked = related[related["variable"] == rule.variable]
        print(f"[{rule.label}]" + (" 관련 계정 없음" if picked.empty else ""))
        for r in picked.itertuples(index=False):
            mark = "" if r.is_candidate else " (이름이 맞지 않아 후보에서 제외)"
            print(f"  {r.sj_div} {r.account_nm} | {r.account_id} | {_format_amount(r.thstrm_amount)}{mark}")
    return out_path


def cmd_dump(corp_code: str | None = None, year: int | None = None, db_path: Path = DB_PATH) -> None:
    """계정 매핑을 정하기 위한 확인용 출력.

    인자가 없으면 대표 기업 5곳×2개 연도와 전체 집계를, 있으면 그 보고서 1건만 출력한다.
    """
    if (corp_code is None) != (year is None):
        raise ValueError("dump 는 인자 없이 실행하거나, corp_code 와 연도를 함께 넣어야 합니다.")
    if year is not None and not (MIN_YEAR <= year <= MAX_YEAR):
        raise ValueError(f"연도는 {MIN_YEAR}~{MAX_YEAR} 범위여야 합니다: {year}")

    with connect_db(db_path) as con:
        reports = load_fs_reports(con)
        if corp_code is not None:
            picked = reports[(reports["corp_code"] == corp_code) & (reports["year"] == year)]
            if picked.empty:
                raise DartCollectError(f"표본에 {corp_code} {year}년 재무제표가 없습니다.")
        else:
            picked = reports[reports["stock_code"].isin(DUMP_STOCK_CODES) & reports["year"].isin(DUMP_YEARS)]
            expected = len(DUMP_STOCK_CODES) * len(DUMP_YEARS)
            if len(picked) < expected:
                print(f"  ! 경고: 대표 기업 보고서 {expected}건 중 {len(picked)}건만 저장돼 있습니다.")

        accounts = load_fs_accounts(con, reports if corp_code is None else picked)
        matched = match_accounts(accounts)
        saved = [dump_report(con, report, reports, accounts, matched) for report in picked.index]

    if corp_code is None:
        firm_year, _ = build_firm_year(reports, matched)
        export_account_candidates(matched)
        export_account_missing(firm_year)
        _print_account_coverage(reports, matched)
        _print_firm_year_by_year(firm_year)
        saved += [ACCOUNT_CANDIDATES_CSV, ACCOUNT_MISSING_CSV]
    print("\n저장 완료: " + ", ".join(path.name for path in saved))


# ── 6단계: 계정 추출 → dart_firm_year ────────────────────────────
def parse_amount(value: str) -> int | None:
    """금액 문자열을 정수로 바꾼다. 괄호는 음수로 보고, 빈칸이나 숫자가 아닌 값은 None 이다."""
    text = str(value).replace(",", "").strip()
    negative = text.startswith("(") and text.endswith(")")
    text = text.strip("()")
    try:
        number = int(text)
    except ValueError:
        try:
            number = round(float(text))
        except (ValueError, OverflowError):
            return None
    return -number if negative else number


def pick_op_income(rows: pd.DataFrame) -> pd.DataFrame:
    """보고서마다 영업이익 1줄을 고른다. 영업이익 태그가 붙은 줄이 먼저고, 여러 줄이면 앞에 나온 줄을 쓴다."""
    ranked = rows.assign(no_tag=rows["account_id"] != OP_INCOME_TAG).sort_values(["report", "no_tag", "ord"])
    return ranked.drop_duplicates("report").drop(columns="no_tag")


def pick_interest(rows: pd.DataFrame) -> pd.DataFrame:
    """합칠 이자 줄을 고른다. 부호는 회사마다 달라 절댓값으로 바꾸고, 같은 금액이 반복되면 한 번만 쓴다.

    투자활동 태그의 이자는 자산 취득에 든 이자일 수 있어, 다른 이자 지급 줄이 있으면 뺀다.
    """
    investing = rows["account_id"].str.contains("InvestingActivities")
    has_other = rows["report"].isin(rows.loc[~investing, "report"])
    picked = rows[~(investing & has_other)]
    return picked.assign(amount=picked["amount"].abs()).drop_duplicates(["report", "amount"])


def select_interest_used(firm_year: pd.DataFrame) -> pd.DataFrame:
    """INTEREST_SOURCES 순서로 0보다 큰 첫 금액을 쓴다. 모두 0이면 0, 금액이 없으면 빈칸(NONE)이다."""
    out = firm_year.assign(interest_used=pd.array([pd.NA] * len(firm_year), dtype="Int64"), interest_source=NO_INTEREST)
    for only_positive in (True, False):
        for source, variable in INTEREST_SOURCES:
            amount = out[variable]
            usable = amount.notna() & ((amount > 0).fillna(False) | (not only_positive))
            fill = (out["interest_source"] == NO_INTEREST) & usable
            out.loc[fill, "interest_used"] = amount[fill]
            out.loc[fill, "interest_source"] = source
    return out


def build_firm_year(reports: pd.DataFrame, matched: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """보고서마다 영업이익과 이자를 뽑는다. (기업·연도 표, 사람이 확인할 계정 줄)을 반환한다."""
    rows = matched[matched["is_candidate"]].copy()
    rows["amount"] = pd.array([parse_amount(v) for v in rows["thstrm_amount"]], dtype="Int64")
    rows = rows[rows["amount"].notna()]

    out = reports.copy()
    review = []
    for variable in ("op_income", *(v for _, v in INTEREST_SOURCES)):
        found = rows[rows["variable"] == variable]
        picked = pick_op_income(found) if variable == "op_income" else pick_interest(found)
        out[variable] = picked.groupby("report")["amount"].sum().reindex(out.index).astype("Int64")
        several = found.assign(size=found["amount"].abs()).groupby("report")["size"].nunique() > 1
        review.append(found[found["report"].isin(several[several].index)].assign(
            reason="금액이 여러 개", used=lambda d, keep=picked.index: d.index.isin(keep)
        ))
    op_rows = rows[rows["variable"] == "op_income"]
    loss_name = op_rows["account_nm"].str.replace(r"\s+", "", regex=True).str.contains(r"영업손실$")
    review.append(op_rows[loss_name & (op_rows["amount"] > 0)].assign(reason="영업손실인데 금액이 양수", used=True))
    return select_interest_used(out), pd.concat(review, ignore_index=True)


def load_corrections(path: Path | None = None) -> pd.DataFrame:
    """원문의 잘못을 확인해 고친 값(정정표)을 읽는다."""
    dtype = {"corp_code": str, "rcept_no": str, "original": "Int64", "corrected": "Int64"}
    return pd.read_csv(path or CORRECTIONS_CSV, encoding="utf-8-sig", dtype=dtype)


def apply_corrections(firm_year: pd.DataFrame, corrections: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """정정표의 값으로 바꾸고 이자를 다시 고른다. 원래 값이 추출값과 다르면 바꾸지 않는다.

    정정표의 원래 값이 빈칸이면 추출값도 빈칸일 때만 채운다. 이렇게 채운 차입금은 출처를 NOTE 로 적는다.
    (고친 표, applied 열을 붙인 정정표)를 반환한다.
    """
    out = firm_year.copy()
    applied = []
    for c in corrections.itertuples():
        value = out[c.variable]
        blank = pd.isna(c.original)
        same = (out["corp_code"] == c.corp_code) & (out["year"] == c.year)
        same &= value.isna() if blank else (value == c.original).fillna(False)
        out.loc[same, c.variable] = c.corrected
        if blank and c.variable == "borrowings":
            out.loc[same, "borrowings_source"] = DEBT_NOTE
        applied.append(bool(same.any()))
    return select_interest_used(out), corrections.assign(applied=applied)


def collect_check_amounts(accounts: pd.DataFrame, matched: pd.DataFrame, index: pd.Index) -> pd.DataFrame:
    """보고서마다 점검에 쓸 금액을 부호까지 그대로 모은다. 같은 계정이 여러 줄이면 앞에 나온 줄을 쓴다."""
    names = accounts["account_nm"].str.replace(r"\s+", "", regex=True)
    found = {
        variable: accounts[accounts["sj_div"].isin(sj_divs) & names.str.contains(name) & ~names.str.contains(exclude)]
        for variable, (sj_divs, name, exclude) in CHECK_ACCOUNTS.items()
    }
    usable = matched[matched["is_candidate"]]
    for variable in ("interest_paid", "finance_cost"):
        found[f"{variable}_raw"] = usable[usable["variable"] == variable]

    out = pd.DataFrame(index=index)
    for variable, rows in found.items():
        rows = rows.assign(amount=pd.array([parse_amount(v) for v in rows["thstrm_amount"]], dtype="Int64"))
        rows = rows[rows["amount"].notna()].sort_values(["report", "ord"])
        out[variable] = rows.drop_duplicates("report").set_index("report")["amount"].reindex(index)

    # 차입·발행처럼 돈이 들어오는 줄인데 금액이 음수인 것 (이자가 다른 이름으로 적혔을 수 있다)
    inflow = accounts[
        (accounts["sj_div"] == "CF")
        & names.str.contains(r"(?:차입|사채).*(?:증가|차입|발행)$")
        & ~names.str.contains(r"감소|상환|순|비용")
    ]
    amount = pd.array([parse_amount(v) for v in inflow["thstrm_amount"]], dtype="Int64")
    negative = inflow.assign(amount=amount)[lambda d: (d["amount"] < 0).fillna(False)]
    text = negative["account_nm"].str.strip() + " " + negative["amount"].astype(str)
    out["negative_inflow"] = text.groupby(negative["report"]).agg("; ".join).reindex(index)
    out["negative_inflow_amount"] = negative.groupby("report")["amount"].min().reindex(index)
    return out


def find_suspects(firm_year: pd.DataFrame, amounts: pd.DataFrame) -> pd.DataFrame:
    """원문의 줄 이름이나 부호가 잘못된 것으로 의심되는 보고서를 찾는다. 값을 바꾸지는 않는다.

    OpenDART 는 '이자의 지급'도 보통 양수로 주고, 줄 이름과 돈의 방향이 반대일 때 음수로 준다.
    그래서 '수취'가 음수면 이자의 지급과 이름이 바뀌었을 수 있다.
    changes_result 는 의심되는 금액으로 바꿨을 때 이자보상배율 1 미만 판정이 달라지는지다.
    """
    d = firm_year.join(amounts)

    def yes(condition: pd.Series) -> pd.Series:
        return condition.fillna(False).astype(bool)

    interest = d["interest_used"].fillna(0)
    finance_cost = d["finance_cost_raw"].abs()
    ratio = interest.astype(float) / finance_cost.astype(float).replace(0, float("nan"))
    low, high = INTEREST_TO_COST_RANGE
    received = d[["dividends_received", "interest_received"]].min(axis=1)
    # 비용 기준 이자를 쓴 보고서는 '이자의 지급' 이름이 바뀌어도 영향이 없다
    from_cash = (d["interest_source"] == "CF_PAID") | (interest == 0)
    swapped = from_cash & yes(received < 0) & (yes(d["interest_paid_raw"] < 0) | yes(received.abs() > interest))

    by_gross = d["gross_profit"] - d["sga"].abs()
    computed = by_gross.fillna(d["revenue"] - d["operating_cost"].abs())
    opposite = yes((d["op_income"] > 0) & (computed < 0)) | yes((d["op_income"] < 0) & (computed > 0))
    mirrored = opposite & yes((d["op_income"] + computed).abs() <= computed.abs() * 0.01)

    # 점검 이름 → (해당 보고서, 바꿔 볼 이자, 바꿔 볼 영업이익)
    checks = {
        "이자·배당 수취가 음수 (이자 지급과 이름이 바뀜?)": (swapped, received.abs(), d["op_income"]),
        "이자가 없거나 0인데 차입·발행이 음수": (
            (interest == 0) & d["negative_inflow"].notna(), d["negative_inflow_amount"].abs(), d["op_income"]),
        "이자가 금융비용보다 훨씬 큼": (yes(ratio > high), finance_cost, d["op_income"]),
        "이자가 금융비용보다 훨씬 작음": (yes(ratio < low) & (interest > 0), finance_cost, d["op_income"]),
        "영업이익 부호가 계산한 값과 반대": (mirrored, interest, computed),
        "영업이익과 계산한 값의 부호가 다름 (금액도 다름)": (opposite & ~mirrored, interest, computed),
    }
    below_one = yes(d["op_income"] < interest)
    d = d.assign(interest_to_cost=ratio.round(4), op_computed=computed)
    return pd.concat([
        d[flag].assign(check=name, changes_result=(yes(other_op < other_interest) != below_one)[flag])
        for name, (flag, other_interest, other_op) in checks.items()
    ], ignore_index=True)


def export_extract_checks(suspects: pd.DataFrame, corrections: pd.DataFrame, out_path: Path | None = None) -> pd.DataFrame:
    """의심 보고서를 CSV 로 내보내고, 이미 정정표에 있는 보고서인지 표시한다."""
    out_path = out_path or EXTRACT_CHECKS_CSV
    known = set(zip(corrections["corp_code"], corrections["year"]))
    cols = ["check", "changes_result", "in_corrections", "year", "stock_code", "corp_code", "corp_name", "fs_div",
            "op_income", "op_computed", "interest_used", "interest_source", "finance_cost_raw", "interest_to_cost",
            "interest_paid_raw", "dividends_received", "interest_received", "tax_paid", "negative_inflow"]
    table = suspects.assign(in_corrections=[key in known for key in zip(suspects["corp_code"], suspects["year"])])[cols]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(out_path, index=False, encoding="utf-8-sig")
    return table


def _print_suspects(table: pd.DataFrame, corrections: pd.DataFrame, reports: int) -> None:
    """정정 결과와 의심 보고서 수를 출력한다."""
    print(f"\n=== 원문 오류 정정 (dart_corrections.csv) ===\n  {len(corrections)}건 중 {int(corrections['applied'].sum())}건 적용")
    for c in corrections[~corrections["applied"]].itertuples():
        print(f"  ! 경고: {c.corp_name} {c.year} {c.variable} — 정정표의 원래 값과 추출값이 달라 고치지 않았습니다.")
    print(f"\n=== 원문 오류 점검: 보고서 {reports}건 (extract_checks.csv) ===")
    for check, grp in table.groupby("check", sort=False):
        print(f"  {check}: {len(grp)}건 (정정표에 있는 것 {int(grp['in_corrections'].sum())}건, "
              f"1 미만 판정이 바뀔 수 있는 것 {int(grp['changes_result'].sum())}건)")
    unique = table.drop_duplicates(["corp_code", "year"])
    print(f"  겹치는 것을 빼면 {len(unique)}건, 이 중 정정표에 없는 것 {int((~unique['in_corrections']).sum())}건")


def _debt_kinds(name: str) -> set[str]:
    """차입금 줄의 종류. '차입부채'처럼 둘 다 담을 수 있는 이름은 둘 다 반환한다."""
    body = re.sub(r"\(?사채제외\)?", "", name)
    kinds = {kind for kind, pattern in (("차입금", "차입|유동화"), ("사채", "사채")) if re.search(pattern, body)}
    return {"차입금", "사채"} if not kinds or re.search("부채|채무", body) else kinds


def _debt_term(name: str) -> str:
    """차입금 줄의 만기 구분. 유동 항목 전체를 뜻하는 이름과 구분이 없는 이름은 빈 문자열이다."""
    if "대체부분" in name:
        return "" if "및" in name else "유동성장기"
    for term, pattern in (("유동성장기", r"유동성\)?장기"), ("단기", "단기"), ("장기", "장기|비유동")):
        if re.search(pattern, name):
            return term
    return ""


def is_same_debt(total: str, detail: str) -> bool:
    """금액이 같은 두 줄이 합계와 세부 관계인지 이름으로 판단한다 (예: 유동성장기차입금 아래 유동성장기부채)."""
    total, detail = (re.sub(r"[()\[\]]", "", n) for n in (total, detail))
    if total == detail:
        return True
    if not _debt_kinds(total) & _debt_kinds(detail) or _debt_term(total) not in ("", _debt_term(detail)):
        return False
    special = [set(re.findall("전환|교환|신주인수권|유동화", n)) for n in (total, detail)]
    return special[0] == special[1] or ("대체부분" in total and not special[0])


def find_debt_details(names: list[str], amounts: list[int], is_debt: list[bool]) -> tuple[set[int], bool]:
    """합계 줄에 이미 들어 있는 세부 차입금 줄의 위치를 찾는다. (세부 줄 위치, 애매한 줄이 있는지)를 반환한다.

    재무상태표의 모든 줄을 차례로 더해 보므로 할인발행차금·전환권조정이 사이에 있어도 합이 맞는다.
    우연히 합이 맞는 일을 막으려고 차입금도 그 조정 줄도 아닌 줄이 나오면 멈춘다.
    할인차금을 양수로 준 보고서가 있어, 적힌 부호로 안 맞으면 할인·조정은 빼고 할증은 더해서 한 번 더 본다.
    안쪽 합계부터 처리하려고 아래에서 위로 본다. 세부가 한 줄뿐이면 이름까지 맞을 때만 세부로 본다.
    """
    signed = [
        a if debt or not re.search(DEBT_ADJUSTMENT_PATTERN, n) else abs(a) if "할증" in n else -abs(a)
        for n, a, debt in zip(names, amounts, is_debt)
    ]
    details: set[int] = set()
    unclear = False
    for i in reversed(range(len(amounts))):
        if not is_debt[i] or amounts[i] <= 0:
            continue
        # 세부 줄은 보통 합계 아래에 있지만 위에 있는 보고서도 있다
        for step, values in ((1, amounts), (1, signed), (-1, amounts), (-1, signed)):
            added, picked, j = 0, [], i + step
            while 0 <= j < len(amounts) and len(picked) < MAX_DEBT_DETAILS and i not in details:
                if amounts[j] and j not in details:
                    if not is_debt[j] and not re.search(DEBT_ADJUSTMENT_PATTERN, names[j]):
                        break
                    added += values[j]
                    picked.append(j)
                    if added == amounts[i]:
                        found = [k for k in picked if is_debt[k]]
                        same = [k for k in found if is_same_debt(names[i], names[k])]
                        if len(picked) == 1:
                            details.update(same if step == 1 else [])
                            unclear |= step == 1 and bool(found) and not same
                        elif same or (found and all(_debt_kinds(names[i]) & _debt_kinds(names[k]) for k in found)):
                            details.update(picked)  # 조정 줄도 바깥 합계에서 다시 더하지 않게 함께 뺀다
                        break
                j += step
    return {k for k in details if is_debt[k]}, unclear


def load_debt_rows(accounts: pd.DataFrame) -> pd.DataFrame:
    """재무상태표의 모든 줄에 금액과 차입금 여부를 붙인다.

    is_debt 는 차입금·사채 줄이다. 그런 줄이 하나도 없는 보고서에서는 '금융부채' 줄이고 is_fin 도 True 다.
    """
    rules = {rule.variable: rule for rule in ACCOUNT_RULES}
    rows = accounts.loc[accounts["sj_div"] == "BS", ["report", "ord", "account_nm", "thstrm_amount"]]
    rows = rows.sort_values(["report", "ord"]).reset_index(drop=True)
    names = rows["account_nm"].str.replace(r"\s+", "", regex=True)
    borrowings, fin = (
        names.str.contains(rules[v].name_pattern) & ~names.str.contains(rules[v].exclude_pattern)
        for v in ("borrowings", "fin_liabilities")
    )
    fin &= ~rows["report"].isin(rows.loc[borrowings, "report"])
    # 줄은 있는데 금액이 빈칸이면 올해 남은 차입금이 없다는 뜻이라 0으로 본다
    amount = [parse_amount(v) or 0 for v in rows["thstrm_amount"]]
    return rows.assign(name=names, amount=amount, is_debt=borrowings | fin, is_fin=fin)


def build_borrowings(rows: pd.DataFrame, index: pd.Index) -> tuple[pd.DataFrame, dict[str, pd.Index]]:
    """보고서마다 차입금을 더한다. (차입금 표, 확인할 이유 → 보고서 번호)를 반환한다.

    bonds 는 사채만 적힌 줄의 합, debt_mixed 는 차입금과 사채가 한 줄에 섞인 보고서인지다.
    """
    debt = rows[rows["is_debt"]]
    details, overlapped, unclear = [], [], []
    for report, grp in rows[rows["report"].isin(debt["report"])].groupby("report", sort=False):
        found, is_unclear = find_debt_details(grp["name"].tolist(), grp["amount"].tolist(), grp["is_debt"].tolist())
        details.extend(grp.index[sorted(found)])
        if found:
            overlapped.append(report)
        if is_unclear:
            unclear.append(report)
    used = debt[(debt["amount"] > 0) & ~debt.index.isin(details)]
    kinds = [_debt_kinds(name) for name in used["name"]]
    is_bond = pd.Series([k == {"사채"} for k in kinds], index=used.index, dtype=bool)
    is_mixed = pd.Series([len(k) == 2 for k in kinds], index=used.index, dtype=bool)

    with_line = pd.Index(debt["report"].unique())
    fin = pd.Index(debt.loc[debt["is_fin"], "report"].unique())

    def total(lines: pd.DataFrame) -> pd.Series:
        added = lines.groupby("report")["amount"].sum()
        return added.reindex(with_line, fill_value=0).reindex(index).astype("Int64")

    out = pd.DataFrame({"borrowings": total(used), "bonds": total(used[is_bond])}, index=index)
    out["debt_mixed"] = index.isin(used.loc[is_mixed, "report"])
    out["borrowings_source"] = DEBT_NONE
    out.loc[with_line, "borrowings_source"] = DEBT_LINES
    out.loc[fin, "borrowings_source"] = DEBT_FIN_LIABILITIES
    reasons = {
        "금융부채를 차입금으로 씀": fin,
        "합계와 세부가 겹쳐 합계만 씀": pd.Index(overlapped),
        "붙어 있는 두 줄의 금액이 같음": pd.Index(unclear),
        "차입금이 음수": pd.Index(debt.loc[debt["amount"] < 0, "report"].unique()),
    }
    return out, reasons


def describe_debt_lines(rows: pd.DataFrame, with_others: pd.Index) -> pd.DataFrame:
    """확인 목록에 적을 줄 이름과 금액(억 원). lines 는 차입금 줄, other_lines 는 with_others 보고서의 큰 부채 줄 6개다."""
    debt = rows[rows["is_debt"] & (rows["thstrm_amount"].map(lambda v: v not in BLANK_AMOUNTS))]
    is_liability = rows["name"].str.contains("부채|채무|미지급|차입") & ~rows["name"].str.contains(
        r"총계|합계|총부채|자본|이연법인세|충당|^[^가-힣]*비?유동성?부채$"
    )
    others = rows[is_liability & (rows["amount"] > 0) & ~rows["is_debt"] & rows["report"].isin(with_others)]
    others = others.sort_values(["report", "amount"], ascending=[True, False])
    others = others[others.groupby("report").cumcount() < 6]

    def join(lines: pd.DataFrame) -> pd.Series:
        text = lines["account_nm"].str.strip() + " " + (lines["amount"] / 1e8).map("{:,.1f}".format)
        return text.groupby(lines["report"]).agg("; ".join)

    return pd.DataFrame({"lines": join(debt), "other_lines": join(others)})


def find_financial_items(accounts: pd.DataFrame) -> pd.DataFrame:
    """재무제표 전체에서 금융업 항목으로 보이는 줄을 찾아 종류(kind)와 금액을 붙인다."""
    raw = accounts["account_nm"]
    unique = pd.Series(raw.unique())
    names = unique.str.replace(r"\s+", "", regex=True)
    kind = pd.Series(None, index=unique.index, dtype=object)
    for label, pattern in FINANCIAL_ITEM_PATTERNS.items():
        kind = kind.where(kind.notna() | ~names.str.contains(pattern), label)
    kinds = raw.map(dict(zip(unique, kind)))
    rows = accounts.loc[kinds.notna(), ["report", "sj_div", "ord", "account_nm", "thstrm_amount"]]
    rows = rows.assign(kind=kinds[kinds.notna()], amount=[parse_amount(v) or 0 for v in rows["thstrm_amount"]])
    return rows[rows["amount"] != 0].sort_values(["report", "sj_div", "ord"])


def export_financial_items(
    firm_year: pd.DataFrame, accounts: pd.DataFrame, out_path: Path | None = None,
) -> pd.DataFrame:
    """금융업 항목이 있는 보고서를 CSV 로 내보낸다.

    bs_largest 는 재무상태표의 금융업 줄 중 가장 큰 금액이다. 대출채권은 외상값과 합쳐 적은 줄이 많아 뺀다.
    """
    out_path = out_path or FINANCIAL_ITEMS_CSV
    items = find_financial_items(accounts)
    by_report = items.groupby("report")
    text = items["sj_div"] + " " + items["account_nm"].str.strip() + " " + (items["amount"] / 1e8).map("{:,.1f}".format)
    balance = accounts[accounts["sj_div"] == "BS"]
    names = balance["account_nm"].str.replace(r"\s+", "", regex=True)
    totals = balance[names.str.contains(r"^[^가-힣]*(?:자산총계|총자산|자산합계)")]
    totals = pd.Series([parse_amount(v) or 0 for v in totals["thstrm_amount"]], index=totals["report"], dtype="float64")
    found = pd.DataFrame({
        "kinds": by_report["kind"].agg(lambda k: ", ".join(dict.fromkeys(k))),
        "bs_largest": items[(items["sj_div"] == "BS") & (items["kind"] != "대출·카드")].groupby("report")["amount"].max(),
        "lines": text.groupby(items["report"]).agg("; ".join),
    })
    found["assets"] = totals.groupby(level=0).max()
    found["share"] = (found["bs_largest"] / found["assets"].where(found["assets"] > 0)).round(4)
    cols = ["year", "stock_code", "corp_code", "corp_name", "fs_div", "op_income", "interest_used", "interest_source",
            "borrowings", "kinds", "bs_largest", "assets", "share", "lines"]
    table = found.join(firm_year)[cols].sort_values(["stock_code", "year"])
    for name in ("bs_largest", "assets"):
        table[name] = table[name].astype("Int64")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(out_path, index=False, encoding="utf-8-sig")
    return table


def fill_no_debt(firm_year: pd.DataFrame) -> pd.DataFrame:
    """빚이 없는 보고서를 0으로 채운다 (사용자 확정, 2026-12-25).

    차입금 줄이 없고 이자도 없거나 0이면 차입금과 이자를 0으로 둔다. 이자가 있으면 차입금을 비워 둔다.
    """
    out = firm_year.copy()
    no_interest = out["interest_used"].isna() | (out["interest_used"] == 0).fillna(False)
    zero = (out["borrowings_source"] == DEBT_NONE) & no_interest
    out.loc[zero, ["borrowings", "bonds"]] = 0
    out.loc[zero, "borrowings_source"] = DEBT_ZERO
    no_debt = out["interest_used"].isna() & (out["borrowings"] == 0).fillna(False)
    out.loc[no_debt, "interest_used"] = 0
    out.loc[no_debt, "interest_source"] = NO_DEBT
    return out


def find_debt_ceiling(rows: pd.DataFrame, index: pd.Index) -> pd.Series:
    """보고서마다 차입금이 섞여 있을 수 있는 줄의 합을 구한다. 그런 줄이 없으면 0이다."""
    mixed = rows["name"].str.contains(MIXED_DEBT_PATTERN) & ~rows["name"].str.contains(NOT_MIXED_DEBT_PATTERN)
    return rows[mixed & (rows["amount"] > 0)].groupby("report")["amount"].sum().reindex(index, fill_value=0)


def estimate_borrowings(firm_year: pd.DataFrame, ceiling: pd.Series) -> tuple[pd.DataFrame, pd.Index]:
    """이자는 있는데 차입금 줄이 없는 보고서의 차입금을 어림한다 (사용자 확정, 2026-12-25).

    추정 차입금 = 이자 ÷ 그해 중앙값 이자율. 중앙값은 차입금과 이자가 모두 있는 보고서로 구한다.
    이자에 리스 이자가 섞이면 너무 커지므로, 차입금이 섞여 있을 수 있는 줄의 합(ceiling)을 넘지 않게 한다.
    사채는 어림할 수 없어 bonds 는 비워 둔다. (채운 표, 상한을 적용한 보고서 번호)를 반환한다.
    """
    out = firm_year.copy()
    interest, debt = out["interest_used"].astype("Float64"), out["borrowings"].astype("Float64")
    known = ((interest > 0) & (debt > 0)).fillna(False)
    median_rate = (interest / debt)[known].groupby(out.loc[known, "year"]).median()
    estimated = interest / out["year"].map(median_rate).astype("Float64")
    missing = (out["borrowings_source"] == DEBT_NONE) & estimated.notna() & (interest > 0).fillna(False)
    limit = ceiling.reindex(out.index).astype("Float64")
    out.loc[missing, "borrowings"] = estimated.where(estimated <= limit, limit)[missing].round().astype("Int64")
    out.loc[missing, "borrowings_source"] = DEBT_ESTIMATED
    return out, out.index[missing & (estimated > limit).fillna(False)]


def export_borrowings_review(
    firm_year: pd.DataFrame, reasons: dict[str, pd.Index], rows: pd.DataFrame, out_path: Path | None = None,
) -> pd.DataFrame:
    """차입금에서 사람이 확인할 보고서를 CSV 로 내보낸다. lines·other_lines 는 재무상태표 줄의 이름과 금액(억 원)이다."""
    out_path = out_path or BORROWINGS_REVIEW_CSV
    d = firm_year.copy()
    total = rows[rows["name"].str.contains(r"^[^가-힣]*(?:부채총계|총부채|부채합계)")]
    d["liabilities"] = total.groupby("report")["amount"].max().reindex(d.index).astype("Int64")

    interest = d["interest_used"].fillna(0).astype(float)
    debt = d["borrowings"].astype("Float64")
    d["interest_rate"] = (interest / debt.where(debt > 0)).round(4)
    low, high = INTEREST_RATE_RANGE

    def where(condition: pd.Series) -> pd.Index:
        return d.index[condition.fillna(False).astype(bool)]

    reasons = {
        "차입금은 있는데 이자가 없거나 0": where((debt > 0) & (interest == 0)),
        "이자는 있는데 차입금 줄이 없음": where(d["borrowings_source"].isin([DEBT_NONE, DEBT_ESTIMATED])),
        "차입금은 0인데 이자가 있음": where((debt == 0) & (interest > 0)),
        "줄도 이자도 없어 0으로 둠": where(d["borrowings_source"] == DEBT_ZERO),
        "차입금이 부채총계보다 큼": where(debt > d["liabilities"].astype("Float64")),
        "이자가 차입금에 비해 큼": where(d["interest_rate"] > high),
        "이자가 차입금에 비해 작음": where((d["interest_rate"] < low) & (interest > 0)),
        **reasons,
    }
    # 차입금 줄이 없거나 이자에 비해 차입금이 적으면, 다른 부채 줄에 차입금이 섞였는지 볼 수 있게 함께 적는다
    unsure = where(~d["borrowings_source"].isin([DEBT_LINES, DEBT_FIN_LIABILITIES]) | (d["interest_rate"] > high))
    d = d.join(describe_debt_lines(rows, unsure))
    cols = ["reason", "year", "stock_code", "corp_code", "corp_name", "fs_div", "op_income", "interest_used",
            "interest_source", "borrowings", "borrowings_source", "interest_rate", "liabilities", "lines", "other_lines"]
    table = pd.concat([d.loc[idx].assign(reason=reason) for reason, idx in reasons.items()], ignore_index=True)[cols]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(out_path, index=False, encoding="utf-8-sig")
    return table


def _print_borrowings(firm_year: pd.DataFrame, review: pd.DataFrame) -> None:
    """차입금 출처, 이자 ÷ 차입금 분포, 확인할 보고서 수를 출력한다."""
    source = firm_year["borrowings_source"]
    print("\n=== 연도별 차입금 출처 ===")
    print("DEBT 차입금·사채 줄 / FIN_LIAB '금융부채' 줄 / ZERO 줄도 이자도 없어 0 / "
          "NOTE 주석에서 확인 / EST 줄은 없고 이자만 있어 추정 / NONE 없음")
    by_year = pd.DataFrame({
        "year": firm_year["year"], "reports": 1,
        **{name: source == name for name in (DEBT_LINES, DEBT_FIN_LIABILITIES, DEBT_ZERO, DEBT_NOTE, DEBT_ESTIMATED, DEBT_NONE)},
        "no_debt": (firm_year["borrowings"] == 0).fillna(False),
        "mixed": firm_year["debt_mixed"],
    }).groupby("year").sum()
    by_year.loc["합계"] = by_year.sum()
    print(by_year.reset_index().to_string(index=False))

    both = (firm_year["borrowings"] > 0).fillna(False) & (firm_year["interest_used"] > 0).fillna(False)
    both &= source != DEBT_ESTIMATED
    rate = firm_year.loc[both, "interest_used"].astype(float) / firm_year.loc[both, "borrowings"].astype(float) * 100
    print("\n=== 이자 ÷ 연말 차입금 (%), 추정한 보고서 제외. 50% 열이 추정에 쓴 중앙값 이자율 ===")
    if not rate.empty:
        table = rate.groupby(firm_year.loc[both, "year"]).describe(percentiles=[0.1, 0.25, 0.5, 0.75, 0.9])
        print(table[["count", "10%", "25%", "50%", "75%", "90%"]].round(2).to_string())
    print("\n확인할 보고서 (borrowings_review.csv):")
    for reason, grp in review.groupby("reason", sort=False):
        print(f"  {reason}: {len(grp)}건")


def export_extract_review(reports: pd.DataFrame, review: pd.DataFrame, out_path: Path | None = None) -> pd.DataFrame:
    """추출한 뒤 사람이 확인할 계정 줄을 CSV 로 내보낸다. used 는 실제로 쓴 줄인지다."""
    out_path = out_path or EXTRACT_REVIEW_CSV
    names = reports[["stock_code", "corp_name"]]
    cols = ["reason", "variable", "year", "stock_code", "corp_code", "corp_name", "fs_div",
            "sj_div", "account_id", "account_nm", "amount", "used"]
    table = review.join(names, on="report")[cols].sort_values(["reason", "variable", "stock_code", "year"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(out_path, index=False, encoding="utf-8-sig")
    return table


def save_firm_year(con: sqlite3.Connection, firm_year: pd.DataFrame) -> None:
    """dart_firm_year 를 새로 만들어 저장한다 (dart_fs_raw 에서 언제든 다시 만들 수 있는 표)."""
    cols = ["corp_code", "year", "fs_div", "currency", "op_income", "interest_expense", "interest_expense_cf",
            "interest_paid", "interest_used", "interest_source", "borrowings", "bonds", "debt_mixed", "borrowings_source"]
    rows = firm_year[cols].astype(object)
    rows = rows.where(rows.notna(), None)
    con.execute("DROP TABLE IF EXISTS dart_firm_year")
    con.executescript(SCHEMA_SQL)
    con.executemany(
        f"INSERT INTO dart_firm_year ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
        rows.itertuples(index=False, name=None),
    )
    con.commit()


def _print_firm_year_by_year(firm_year: pd.DataFrame) -> None:
    """연도별로 영업이익 유무와 이자 출처를 출력한다."""
    source, has_op = firm_year["interest_source"], firm_year["op_income"].notna()
    by_year = pd.DataFrame({
        "year": firm_year["year"], "reports": 1, "op_income": has_op,
        **{name: source == name for name in (*(s for s, _ in INTEREST_SOURCES), NO_DEBT, NO_INTEREST)},
        "both": has_op & (source != NO_INTEREST),
    }).groupby("year").sum()
    by_year.loc["합계"] = by_year.sum()
    print("\n=== 연도별 영업이익과 이자 출처 ===")
    print("IS 손익계산서 이자비용 / CF_ADJ 현금흐름표 조정 항목의 이자비용 / CF_PAID 이자의 지급 / NO_DEBT 빚이 없어 0 / NONE 없음")
    print("both 는 영업이익과 이자가 모두 있는 보고서")
    print(by_year.reset_index().to_string(index=False))


def _print_extract_checks(firm_year: pd.DataFrame, review: pd.DataFrame) -> None:
    """현금으로 낸 이자가 비용으로 잡은 이자와 얼마나 비슷한지, 확인할 줄이 몇 건인지 출력한다."""
    expense = firm_year["interest_expense"].fillna(firm_year["interest_expense_cf"])
    both = (expense > 0).fillna(False) & firm_year["interest_paid"].notna()
    ratio = (firm_year.loc[both, "interest_paid"] / expense[both]).astype(float)
    print("\n=== 이자의 지급 ÷ 이자비용 (두 금액이 모두 있는 보고서) ===")
    if not ratio.empty:
        q = ratio.quantile([0.1, 0.25, 0.5, 0.75, 0.9])
        print(f"  {len(ratio)}건: 중앙값 {q[0.5]:.2f}, 가운데 50% {q[0.25]:.2f}~{q[0.75]:.2f}, 가운데 80% {q[0.1]:.2f}~{q[0.9]:.2f}")
        print(f"  차이가 10% 이내 {(abs(ratio - 1) <= 0.1).mean() * 100:.1f}%, 절반 미만만 지급 {(ratio < 0.5).mean() * 100:.1f}%")

    used = firm_year[~firm_year["interest_source"].isin([NO_INTEREST, NO_DEBT])]
    is_cash = used["interest_source"] == "CF_PAID"
    kinds = is_cash.groupby(used["corp_code"]).nunique()
    print(f"\n연도에 따라 이자 기준(비용/현금)이 바뀌는 기업: {int((kinds > 1).sum())}/{len(kinds)}개")
    print(f"이자가 0으로 적힌 보고서: {int((used['interest_used'] == 0).sum())}건")
    print("확인할 보고서 (extract_review.csv):")
    for (reason, variable), grp in review.groupby(["reason", "variable"]):
        print(f"  {reason} — {variable}: {grp['report'].nunique()}건")


def cmd_extract(db_path: Path = DB_PATH) -> None:
    """6단계: dart_fs_raw 에서 영업이익·이자·차입금을 뽑아 dart_firm_year 와 CSV 로 저장한다."""
    with connect_db(db_path) as con:
        reports = load_fs_reports(con)
        accounts = load_fs_accounts(con, reports)
        matched = match_accounts(accounts)
        extracted, review = build_firm_year(reports, matched)
        # 점검은 정정하기 전 값으로 해서, 정정한 보고서가 점검에 걸리는지도 함께 확인한다
        suspects = find_suspects(extracted, collect_check_amounts(accounts, matched, reports.index))
        debt_rows = load_debt_rows(accounts)
        borrowings, reasons = build_borrowings(debt_rows, reports.index)
        firm_year, corrections = apply_corrections(extracted.join(borrowings), load_corrections())
        firm_year, capped = estimate_borrowings(fill_no_debt(firm_year), find_debt_ceiling(debt_rows, reports.index))
        reasons["추정 차입금에 상한을 적용함"] = capped

        currency = pd.read_sql_query(
            "SELECT corp_code, bsns_year AS year, fs_div, currency FROM dart_fetch_log WHERE status = '000'", con
        )
        targets = build_fs_targets(load_kospi_members_for_crosscheck(con), load_dart_corp(con))
        keys = ["year", "stock_code", "corp_code", "corp_name"]
        table = (
            targets[keys]
            .merge(firm_year, on=keys, how="left")
            .merge(currency, on=["corp_code", "year", "fs_div"], how="left")
            .fillna({"interest_source": NO_INTEREST, "borrowings_source": DEBT_NONE})
        )
        save_firm_year(con, table)

    cols = [*keys, "fs_div", "currency", "op_income", "interest_expense", "interest_expense_cf",
            "interest_paid", "interest_used", "interest_source", "borrowings", "bonds", "debt_mixed", "borrowings_source"]
    FIRM_YEAR_CSV.parent.mkdir(parents=True, exist_ok=True)
    table[cols].to_csv(FIRM_YEAR_CSV, index=False, encoding="utf-8-sig")
    export_extract_review(reports, review)
    checks = export_extract_checks(suspects, corrections)
    debt_review = export_borrowings_review(firm_year, reasons, debt_rows)
    financial = export_financial_items(firm_year, accounts)

    print(f"6단계: 계정 추출 — 대상 {len(table)}건, 재무제표 있음 {len(reports)}건, 없음 {len(table) - len(reports)}건(빈칸)")
    unreadable = matched[matched["is_candidate"] & matched["has_amount"]]["thstrm_amount"].map(parse_amount).isna()
    if unreadable.any():
        print(f"  ! 경고: 숫자로 읽지 못한 금액 {int(unreadable.sum())}개")
    _print_firm_year_by_year(firm_year)
    _print_extract_checks(firm_year, review)
    _print_suspects(checks, corrections, len(reports))
    _print_borrowings(firm_year, debt_review)
    print(f"\n금융업 항목이 있는 보고서 (financial_items.csv): {len(financial)}건, {financial['corp_code'].nunique()}개 기업")
    print(f"\n저장 완료: {db_path}, {FIRM_YEAR_CSV}, {EXTRACT_REVIEW_CSV}, {EXTRACT_CHECKS_CSV}, {BORROWINGS_REVIEW_CSV}, {FINANCIAL_ITEMS_CSV}")


# ── CLI 진입점 ───────────────────────────────────────────────────
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="DART·KRX 상장사 재무 데이터 수집기 (분석 ②)",
        allow_abbrev=False,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_members = sub.add_parser(
        "members", help="1단계: 연도별 KOSPI 구성 → krx_kospi_members", allow_abbrev=False
    )
    p_members.add_argument(
        "--years",
        default=DEFAULT_YEARS,
        help=f"수집 연도 (예: 2015 또는 2015-2025, 기본 {DEFAULT_YEARS})",
    )

    sub.add_parser(
        "crosscheck", help="2단계: KIND 폐지 목록 대조 (inputs/kind_delisted.xls)", allow_abbrev=False
    )

    p_corps = sub.add_parser(
        "corps", help="3·4단계: 종목코드 매핑 + 업종 필터 → dart_corp", allow_abbrev=False
    )
    p_corps.add_argument("--limit", type=int, default=None, help="앞의 N개 기업만 시험 실행")

    p_fs = sub.add_parser(
        "fs", help="5단계: 재무제표 원자료 → dart_fs_raw (재개 가능)", allow_abbrev=False
    )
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

    p_dump = sub.add_parser(
        "dump", help="계정 매핑 확인용 출력 (인자가 없으면 대표 기업 5곳과 전체 집계)", allow_abbrev=False
    )
    p_dump.add_argument("corp_code", nargs="?", default=None, help="DART 고유번호 8자리")
    p_dump.add_argument("year", nargs="?", type=int, default=None, help="사업연도 YYYY")

    sub.add_parser(
        "extract", help="6단계: 영업이익·이자·차입금 추출 → dart_firm_year", allow_abbrev=False
    )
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
            if args.year is not None and not (MIN_YEAR <= args.year <= MAX_YEAR):
                raise ValueError(f"연도는 {MIN_YEAR}~{MAX_YEAR} 범위여야 합니다: {args.year}")
            cmd_dump(args.corp_code, args.year)
        elif args.command == "extract":
            cmd_extract()
    except (ValueError, DartCollectError) as exc:
        sys.exit(f"오류 — {exc}")


if __name__ == "__main__":
    main()
