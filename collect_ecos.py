"""
ECOS(한국은행 경제통계시스템) 월별 금리·대출 데이터 수집기

사용법
  python collect_ecos.py                 # SERIES 전체 수집 → data/data.db, data/processed/ecos_monthly.csv
  python collect_ecos.py --start 201001  # 시작 월 지정 (기본 201001)
  python collect_ecos.py search 대출금리   # 통계표 이름으로 통계표 코드 찾기
  python collect_ecos.py items 121Y006   # 통계표 안의 항목 이름·코드 보기

인증키는 환경변수 ECOS_API_KEY 또는 같은 폴더의 .env 파일(ECOS_API_KEY=...)에 넣으세요.
"""

import argparse
import os
import re
import sqlite3
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import quote, quote_plus

import pandas as pd
import requests

BASE_URL = "https://ecos.bok.or.kr/api"
PAGE_SIZE = 10000
ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
PROCESSED_DIR = DATA_DIR / "processed"

# ── 수집할 시계열 ────────────────────────────────────────────────
# item_code 를 알면 item_code 로, 모르면 item_name(통계표 안 항목 이름)으로 지정합니다.
# 코드가 맞는지는 `python collect_ecos.py items <통계표코드>` 로 꼭 한 번 확인하세요.
SERIES = [
    {"name": "base_rate", "label": "한국은행 기준금리",
     "stat_code": "722Y001", "item_code": "0101000"},
    {"name": "loan_rate_avg", "label": "예금은행 대출금리(신규취급액) - 대출평균",
     "stat_code": "121Y006", "item_code": "BECBLA01"},
    {"name": "loan_rate_corporate", "label": "예금은행 대출금리(신규취급액) - 기업대출",
     "stat_code": "121Y006", "item_code": "BECBLA02"},
    {"name": "loan_rate_household", "label": "예금은행 대출금리(신규취급액) - 가계대출",
     "stat_code": "121Y006", "item_code": "BECBLA03"},
    {"name": "loan_rate_mortgage", "label": "예금은행 대출금리(신규취급액) - 주택담보대출",
     "stat_code": "121Y006", "item_code": "BECBLA0302"},
    {"name": "household_loan_bank", "label": "가계대출 잔액 - 예금은행",
     "stat_code": "151Y002", "item_code": "1111000"},
    {"name": "household_loan_all", "label": "가계대출 잔액 - 예금취급기관 전체",
     "stat_code": "151Y002", "item_code": "1110000"},
]


# ── 공통 ──────────────────────────────────────────────────────────
def load_api_key() -> str:
    key = os.environ.get("ECOS_API_KEY")
    env_file = ROOT / ".env"
    if not key and env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("ECOS_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        sys.exit("ECOS_API_KEY 가 없습니다. .env 파일이나 환경변수에 인증키를 넣어 주세요.")
    return key


class EcosError(Exception):
    pass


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


def _mask_key(text: object, key: str) -> str:
    """오류 메시지에 포함된 인증키를 원문·URL 인코딩 형태 모두 *** 로 가린다."""
    s = str(text)
    if not key:
        return s
    patterns: dict[str, re.Pattern[str]] = {key: re.compile(re.escape(key))}
    for encoded in (quote(key, safe=""), quote(key, safe="/"), quote_plus(key)):
        if encoded and encoded not in patterns:
            patterns[encoded] = _percent_encoding_pattern(encoded)
    for variant in sorted(patterns, key=len, reverse=True):
        s = patterns[variant].sub("***", s)
    return s


def call(service: str, key: str, start: int, end: int, *path: str) -> dict:
    """ECOS API 한 번 호출. 오류 응답이면 EcosError."""
    url = "/".join([BASE_URL, service, key, "json", "kr", str(start), str(end), *path])
    for attempt in range(3):
        try:
            res = requests.get(url, timeout=30)
            res.raise_for_status()
            body = res.json()
            break
        except (requests.RequestException, ValueError) as e:
            if attempt == 2:
                raise EcosError(f"요청 실패: {_mask_key(e, key)}") from None
            time.sleep(2 ** attempt)

    if "RESULT" in body:  # ECOS는 오류도 200으로 보내고 RESULT에 코드를 담음
        code, msg = body["RESULT"].get("CODE"), body["RESULT"].get("MESSAGE")
        if code == "INFO-200":  # 해당 데이터 없음
            return {"list_total_count": 0, "row": []}
        raise EcosError(f"{_mask_key(code, key)}: {_mask_key(msg, key)}")
    return body[service]


def call_all(service: str, key: str, *path: str) -> list[dict]:
    """PAGE_SIZE 단위로 끝까지 받아오기."""
    rows, start = [], 1
    while True:
        part = call(service, key, start, start + PAGE_SIZE - 1, *path)
        rows += part.get("row", [])
        total = int(part.get("list_total_count", 0))
        start += PAGE_SIZE
        if start > total:
            return rows


# ── 수집 ──────────────────────────────────────────────────────────
def pick_item(df: pd.DataFrame, spec: dict) -> pd.DataFrame:
    """통계표 전체 행에서 원하는 항목만 고르기."""
    if "item_code" in spec:
        return df[df["ITEM_CODE1"] == spec["item_code"]]

    name = spec["item_name"]
    exact = df[df["ITEM_NAME1"].str.strip() == name]
    if not exact.empty:
        return exact

    names = sorted(df["ITEM_NAME1"].str.strip().unique())
    print(f"  ! '{name}' 항목이 정확히 일치하지 않습니다. 이 표의 항목: {', '.join(names[:20])}")
    return df.iloc[0:0]


def fetch_series(spec: dict, key: str, start: str, end: str) -> pd.DataFrame:
    path = [spec["stat_code"], spec.get("cycle", "M"), start, end]
    if "item_code" in spec:
        path.append(spec["item_code"])
    raw = pd.DataFrame(call_all("StatisticSearch", key, *path))
    if raw.empty:
        return raw

    picked = pick_item(raw, spec)
    if picked.empty:
        return picked

    # 같은 항목 이름이 하위 분류(ITEM_NAME2 등)로 여러 개면 첫 번째 코드 조합만 사용
    code_cols = [c for c in ("ITEM_CODE1", "ITEM_CODE2", "ITEM_CODE3", "ITEM_CODE4") if c in picked]
    combos = picked[code_cols].drop_duplicates()
    if len(combos) > 1:
        print(f"  ! 하위 항목이 {len(combos)}개라 첫 번째만 씁니다. `items {spec['stat_code']}` 로 확인하세요.")
        first = combos.iloc[0]
        for c in code_cols:
            picked = picked[picked[c] == first[c]]

    return pd.DataFrame({
        "date": pd.to_datetime(picked["TIME"], format="%Y%m").dt.strftime("%Y-%m"),
        "series": spec["name"],
        "label": spec["label"],
        "value": pd.to_numeric(picked["DATA_VALUE"], errors="coerce"),
        "unit": picked.get("UNIT_NAME", ""),
        "stat_code": spec["stat_code"],
    })


def save(df: pd.DataFrame) -> None:
    DATA_DIR.mkdir(exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DATA_DIR / "data.db") as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS ecos_monthly (
                date TEXT, series TEXT, label TEXT, value REAL, unit TEXT, stat_code TEXT,
                PRIMARY KEY (date, series))""")
        con.executemany(
            "INSERT OR REPLACE INTO ecos_monthly VALUES (?, ?, ?, ?, ?, ?)",
            df[["date", "series", "label", "value", "unit", "stat_code"]].itertuples(index=False, name=None))

    wide = df.pivot(index="date", columns="series", values="value").sort_index()
    wide.to_csv(PROCESSED_DIR / "ecos_monthly.csv", encoding="utf-8-sig")


def collect(key: str, start: str, end: str) -> None:
    frames = []
    for spec in SERIES:
        print(f"- {spec['label']} ({spec['stat_code']})")
        try:
            df = fetch_series(spec, key, start, end)
        except EcosError as e:
            print(f"  ! 실패: {e}")
            continue
        if df.empty:
            print("  ! 데이터 없음 — 건너뜀")
            continue
        unit = df["unit"].iloc[-1]
        print(f"  {len(df)}개월, {df['date'].min()} ~ {df['date'].max()}, 최근값 {df['value'].iloc[-1]} ({unit})")
        frames.append(df)

    if not frames:
        sys.exit("받은 데이터가 없습니다. 인증키와 통계표 코드를 확인하세요.")
    save(pd.concat(frames, ignore_index=True))
    print(f"\n저장 완료: {DATA_DIR / 'data.db'}, {PROCESSED_DIR / 'ecos_monthly.csv'}")


# ── 코드 찾기 도우미 ─────────────────────────────────────────────
def search_tables(key: str, word: str) -> None:
    rows = pd.DataFrame(call_all("StatisticTableList", key))
    hit = rows[rows["STAT_NAME"].str.contains(word, na=False) & (rows.get("SRCH_YN", "Y") == "Y")]
    if hit.empty:
        print(f"'{word}' 이(가) 들어간 통계표가 없습니다.")
    for _, r in hit.iterrows():
        print(f"{r['STAT_CODE']}  [{r.get('CYCLE', '')}]  {r['STAT_NAME']}")


def list_items(key: str, stat_code: str) -> None:
    rows = pd.DataFrame(call_all("StatisticItemList", key, stat_code))
    for _, r in rows.iterrows():
        print(f"{r['ITEM_CODE']:<14} [{r.get('CYCLE', '')}] {r['ITEM_NAME']}  "
              f"({r.get('START_TIME', '')}~{r.get('END_TIME', '')})")


START_PATTERN = re.compile(r"^[0-9]{4}(0[1-9]|1[0-2])$")


def main() -> None:
    p = argparse.ArgumentParser(description="ECOS 월별 데이터 수집", allow_abbrev=False)
    p.add_argument("command", nargs="?", default="collect", choices=["collect", "search", "items"])
    p.add_argument("arg", nargs="?", help="search: 검색어 / items: 통계표 코드")
    p.add_argument("--start", default="201001", help="시작 월 YYYYMM (기본 201001)")
    p.add_argument("--end", default=date.today().strftime("%Y%m"), help="끝 월 YYYYMM (기본 이번 달)")
    a = p.parse_args()
    if not START_PATTERN.fullmatch(a.start):
        p.error("--start 는 YYYYMM 형식의 올바른 월이어야 합니다 (예: 201001).")

    key = load_api_key()
    try:
        if a.command == "collect":
            collect(key, a.start, a.end)
        elif not a.arg:
            p.error(f"{a.command} 에는 인자가 필요합니다.")
        elif a.command == "search":
            search_tables(key, a.arg)
        else:
            list_items(key, a.arg)
    except EcosError as e:
        sys.exit(f"ECOS 오류 — {e}")


if __name__ == "__main__":
    main()
