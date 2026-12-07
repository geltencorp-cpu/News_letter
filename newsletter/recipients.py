"""주소록에서 이번에 보낼 사람 고르기."""
import csv
import os
import re
from dataclasses import dataclass


class RecipientError(Exception):
    pass


@dataclass
class Recipient:
    email: str
    name: str
    org: str
    category: str
    needs_check: str = ""


@dataclass
class Excluded:
    email: str
    name: str
    category: str
    reason: str


_EMAIL = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")
REQUIRED_HEADERS = ("이름", "이메일")


def _read_csv_dir(csv_dir):
    if not os.path.isdir(csv_dir):
        raise RecipientError(f"주소록 폴더가 없습니다: {csv_dir}")
    out = {}
    for fn in sorted(os.listdir(csv_dir)):
        if not fn.lower().endswith(".csv"):
            continue
        with open(os.path.join(csv_dir, fn), encoding="utf-8-sig", newline="") as f:
            rd = csv.DictReader(f)
            header = [h.strip() for h in (rd.fieldnames or [])]
            rows = [{(k or "").strip(): (v or "") for k, v in r.items() if k}
                    for r in rd if any((v or "").strip() for v in r.values() if isinstance(v, str))]
        out[fn[:-4]] = (header, rows)
    return out


def read_rows(config, tables=None):
    """{카테고리(탭 이름): 줄 목록}. 열 제목에 이름·이메일이 없는 탭은 주소록이 아니므로 건너뛴다."""
    rc = config["recipients"]
    if tables is None:
        if rc["source"] == "csv":
            tables = _read_csv_dir(rc["csv_dir"])
        else:
            from . import sheets
            tables = sheets.read_tables(rc["spreadsheet_id"], rc["token_file"])
    return {name: rows for name, (header, rows) in tables.items()
            if all(h in header for h in REQUIRED_HEADERS)}


def _first_address(cell):
    for tok in re.split(r"[\s,;/]+", (cell or "").strip()):
        if tok:
            return tok.strip("<>").lower()
    return ""


def select(rows, categories, already_sent):
    """(보낼 사람 목록, 제외된 사람 목록). categories 순서대로, 주소 하나당 한 번만."""
    unknown = [c for c in categories if c not in rows]
    if unknown:
        raise RecipientError("주소록에 없는 카테고리입니다: " + ", ".join(unknown)
                             + " (지금 있는 카테고리: " + ", ".join(rows) + ")")
    sent = {e.strip().lower() for e in already_sent}
    seen, ok, excluded = set(), [], []
    for cat in categories:
        for row in rows[cat]:
            name = (row.get("이름") or "").strip()
            email = _first_address(row.get("이메일"))

            def out(reason):
                excluded.append(Excluded(email, name, cat, reason))
            if not email:
                out("주소 없음")
            elif not _EMAIL.match(email):
                out("주소 형식 오류")
            elif "거부" in (row.get("수신동의") or ""):
                out("수신거부")
            elif email in sent:
                out("이미 발송")
            elif email in seen:
                out("중복")
            else:
                seen.add(email)
                ok.append(Recipient(email, name, (row.get("회사") or "").strip(), cat,
                                    (row.get("확인 필요") or "").strip()))
    return ok, excluded
