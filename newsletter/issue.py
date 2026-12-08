"""호 내용 파일 읽기와 검증."""
import json
import os
import re


class IssueError(Exception):
    pass


THEMES = ("winter", "spring", "summer", "autumn")
FIXED = ("stats", "stats_title", "company", "links", "sender", "program", "send",
         "test_recipients", "approvers", "recipients")
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
_HTTP = re.compile(r"^https?://[^\s\"'<>]+$")


def issue_id(year, vol):
    return f"{int(year)}-vol{int(vol):02d}"


def _text(d, key, where):
    v = d.get(key)
    if not isinstance(v, str) or not v.strip():
        raise IssueError(f"호 파일의 {where}{key} 값이 비어 있습니다")
    return v


def _url(v, where):
    if not isinstance(v, str) or not _HTTP.match(v):
        raise IssueError(f"호 파일의 {where} 주소가 올바르지 않습니다(http/https만 가능): {v!r}")


def load_issue(path):
    if not os.path.exists(path):
        raise IssueError(f"호 파일이 없습니다: {path}")
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (ValueError, OSError) as e:
        raise IssueError(f"호 파일을 읽을 수 없습니다: {path} ({e})")
    if not isinstance(d, dict):
        raise IssueError("호 파일의 최상위는 객체여야 합니다")
    bad = [k for k in FIXED if k in d]
    if bad:
        raise IssueError("호 파일에서 바꿀 수 없는 항목입니다(설정 파일에서만 정함): " + ", ".join(bad))
    for k in ("year", "vol"):
        if not isinstance(d.get(k), int) or isinstance(d.get(k), bool) or d[k] <= 0:
            raise IssueError(f"호 파일의 {k}는 양의 정수여야 합니다")
    for k in ("period", "subject", "cta_banner"):
        _text(d, k, "")
    if "\n" in d["subject"] or "\r" in d["subject"]:
        raise IssueError("호 파일의 subject(제목)에 줄바꿈을 넣을 수 없습니다")
    theme = d.get("theme")
    if isinstance(theme, dict):
        if "bg" not in theme:
            raise IssueError("theme을 색으로 적을 때는 bg가 필요합니다")
        for k, v in theme.items():
            if k in ("bg", "box", "box_border", "accent") and not (isinstance(v, str) and _COLOR.match(v)):
                raise IssueError(f"theme.{k} 색은 #RRGGBB 형식이어야 합니다: {v!r}")
    elif theme not in THEMES:
        raise IssueError("theme은 " + "/".join(THEMES) + " 중 하나이거나 색 객체여야 합니다")
    hero = d.get("hero")
    if not isinstance(hero, dict):
        raise IssueError("호 파일에 hero(표지)가 없습니다")
    for k in ("title", "subtitle", "description", "image", "caption", "blog_url"):
        _text(hero, k, "hero.")
    _url(hero["blog_url"], "hero.blog_url")
    if d.get("greeting") is not None and (not isinstance(d["greeting"], str) or not d["greeting"].strip()):
        raise IssueError("호 파일의 greeting(인사말)이 비어 있습니다")
    cards = d.get("cards")
    if not isinstance(cards, list) or len(cards) != 4:
        raise IssueError("교육카드(cards)는 정확히 4장이어야 합니다")
    for i, c in enumerate(cards, 1):
        if not isinstance(c, dict):
            raise IssueError(f"카드 {i}의 형식이 올바르지 않습니다")
        for k in ("image", "tag", "title", "description"):
            _text(c, k, f"cards[{i}].")
        if c.get("url"):
            _url(c["url"], f"cards[{i}].url")
    cats = d.get("categories")
    if not isinstance(cats, list) or not cats or not all(isinstance(c, str) and c.strip() for c in cats):
        raise IssueError("호 파일의 categories(보낼 카테고리)가 비어 있습니다")
    if len(set(cats)) != len(cats):
        raise IssueError("호 파일의 categories에 같은 이름이 두 번 있습니다")
    notes = d.setdefault("category_notes", {})
    if not isinstance(notes, dict):
        raise IssueError("category_notes는 {카테고리: 문장} 형식이어야 합니다")
    for k, v in notes.items():
        if k not in cats:
            raise IssueError(f"category_notes의 '{k}'는 보낼 카테고리(categories)에 없습니다")
        if not isinstance(v, str) or not v.strip():
            raise IssueError(f"category_notes의 '{k}' 문장이 비어 있습니다")
    ch = d.setdefault("channel", {})
    for k in ("youtube", "blog"):
        v = ch.setdefault(k, "auto")
        if v != "auto":
            if not isinstance(v, dict):
                raise IssueError(f"channel.{k}는 \"auto\" 또는 {{title,url,image}}여야 합니다")
            for kk in ("title", "url"):
                _text(v, kk, f"channel.{k}.")
            _url(v["url"], f"channel.{k}.url")
            if v.get("views") is not None and (not isinstance(v["views"], int) or isinstance(v["views"], bool)
                                               or v["views"] < 0):
                raise IssueError(f"channel.{k}.views(조회수)는 0 이상의 숫자여야 합니다")
    d["id"] = issue_id(d["year"], d["vol"])
    d["base_dir"] = os.path.dirname(os.path.abspath(path))
    d["path"] = os.path.abspath(path)
    return d
