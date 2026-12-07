"""구글 시트 읽기(표준 라이브러리만 사용). 인증은 기존 구글 연결의 인증 파일을 쓴다."""
import json
import os
import urllib.parse
import urllib.request

TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://sheets.googleapis.com/v4/spreadsheets/"


def _err(msg):
    from .recipients import RecipientError
    return RecipientError(msg)


def _post(url, data):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST")
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def _get(url, token):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def _credentials(token_file):
    if not os.path.isfile(token_file):
        raise _err(f"구글 인증 파일이 없습니다: {token_file}")
    try:
        with open(token_file, encoding="utf-8") as f:
            d = json.load(f)
    except (ValueError, OSError) as e:
        raise _err(f"구글 인증 파일을 읽을 수 없습니다: {token_file} ({e})")
    missing = [k for k in ("client_id", "client_secret", "refresh_token") if not d.get(k)]
    if missing:
        raise _err("구글 인증 파일에 client_id, client_secret, refresh_token이 있어야 합니다(없는 항목: "
                   + ", ".join(missing) + "). 서비스 계정 파일은 지원하지 않습니다.")
    return d


def read_tables(spreadsheet_id, token_file, post=None, get=None):
    """모든 탭을 읽어 {탭 이름: (열 제목 목록, 줄 목록)}으로 돌려준다."""
    post, get = post or _post, get or _get
    cred = _credentials(token_file)
    try:
        token = post(cred.get("token_uri") or TOKEN_URL, {
            "grant_type": "refresh_token", "client_id": cred["client_id"],
            "client_secret": cred["client_secret"], "refresh_token": cred["refresh_token"]})["access_token"]
    except Exception as e:
        raise _err(f"구글 인증에 실패했습니다(인증 파일이 만료됐을 수 있습니다): {e}")
    base = API + urllib.parse.quote(spreadsheet_id, safe="")
    try:
        meta = get(base + "?fields=sheets.properties.title", token)
        titles = [s["properties"]["title"] for s in meta.get("sheets", [])]
        if not titles:
            return {}
        q = "&".join("ranges=" + urllib.parse.quote("'" + t.replace("'", "''") + "'", safe="") for t in titles)
        data = get(base + "/values:batchGet?" + q, token)
    except Exception as e:
        raise _err(f"구글 시트를 읽지 못했습니다: {e}")
    out = {}
    for title, vr in zip(titles, data.get("valueRanges", [])):
        values = vr.get("values") or []
        header = [str(h).strip() for h in values[0]] if values else []
        rows = []
        for raw in values[1:]:
            if not any(str(c).strip() for c in raw):
                continue
            rows.append({h: (str(raw[i]) if i < len(raw) else "") for i, h in enumerate(header) if h})
        out[title] = (header, rows)
    return out


def read_tabs(spreadsheet_id, token_file, post=None, get=None):
    return {k: rows for k, (_, rows) in read_tables(spreadsheet_id, token_file, post, get).items()}
