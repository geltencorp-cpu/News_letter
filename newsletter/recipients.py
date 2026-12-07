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


def _tokens(cell):
    return [t.strip("<>").lower() for t in re.split(r"[\s,;/]+", (cell or "").strip()) if t]


def _first_address(cell):
    toks = _tokens(cell)
    return toks[0] if toks else ""


def _norm(row):
    """열 제목의 공백 차이를 없앤다("수신 동의" == "수신동의")."""
    return {re.sub(r"\s+", "", k or ""): (v or "") for k, v in row.items()}


_REFUSE_WORDS = ("거부", "거절", "미동의", "비동의", "안함", "않", "마세요", "unsub", "refus", "stop")
_REFUSE_EXACT = ("x", "n", "no")
_OK_EXACT = ("o", "y", "yes", "ok", "확인")


def consent(value):
    """수신동의 칸의 뜻: "ok"(빈칸·동의), "refused", "unknown"(뜻을 알 수 없는 글)."""
    v = re.sub(r"\s+", "", (value or "")).lower()
    if not v:
        return "ok"
    if any(w in v for w in _REFUSE_WORDS) or v in _REFUSE_EXACT:
        return "refused"
    if "동의" in v or v in _OK_EXACT:
        return "ok"
    return "unknown"


def select(rows, categories, already_sent, uncertain=()):
    """(보낼 사람 목록, 제외된 사람 목록). categories 순서대로, 주소 하나당 한 번만.

    수신거부는 줄이 아니라 주소에 적용한다: 어느 탭 어느 줄에서든 거부로 적힌 주소는 보내지 않는다.
    """
    unknown = [c for c in categories if c not in rows]
    if unknown:
        raise RecipientError("주소록에 없는 카테고리입니다: " + ", ".join(unknown)
                             + " (지금 있는 카테고리: " + ", ".join(rows) + ")")
    blocked = {}
    for cat, rws in rows.items():
        for raw in rws:
            row = _norm(raw)
            if "수신동의" not in row:
                if cat in categories:
                    raise RecipientError(f"'{cat}' 탭에 수신동의 열이 없습니다. 수신거부를 확인할 수 없어 보내지 않습니다.")
                continue
            state = consent(row["수신동의"])
            if state != "ok":
                for addr in _tokens(row.get("이메일")):
                    if state == "refused" or blocked.get(addr) != "refused":
                        blocked[addr] = state
    sent = {e.strip().lower() for e in already_sent}
    unsure = {e.strip().lower() for e in uncertain}
    seen, ok, excluded = set(), [], []
    for cat in categories:
        for raw in rows[cat]:
            row = _norm(raw)
            name = row.get("이름", "").strip()
            toks = _tokens(row.get("이메일"))
            email = toks[0] if toks else ""

            def out(reason):
                excluded.append(Excluded(email, name, cat, reason))
            if not email:
                out("주소 없음")
            elif not _EMAIL.match(email):
                out("주소 형식 오류")
            elif blocked.get(email) == "refused" or any(blocked.get(t) == "refused" for t in toks):
                out("수신거부")
            elif blocked.get(email) == "unknown":
                out("수신동의 값 확인 필요")
            elif email in sent:
                out("이미 발송")
            elif email in unsure:
                out("발송 여부 불확실")
            elif email in seen:
                out("중복")
            else:
                seen.add(email)
                memo = row.get("확인필요", "").strip()
                if len(toks) > 1:
                    memo = (memo + " / " if memo else "") + f"이메일 칸에 주소가 {len(toks)}개 — 첫 주소로만 보냄"
                ok.append(Recipient(email, name, row.get("회사", "").strip(), cat, memo))
    return ok, excluded
