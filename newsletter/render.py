"""호 내용 + 설정 + 최신 글 → 완성된 메일(제목, HTML, 글자 본문, 사진)."""
import hashlib
import json
import os
import urllib.parse
from dataclasses import dataclass, field

from .feeds import http_get
from .images import ImageError, load_image, load_png, placeholder
from .template import build_html, build_text

MAX_BYTES = 3_000_000
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATES = os.path.join(_ROOT, "templates")
FOOTER_NOTICE = "본 메일은 {name}이 명함을 주고받은 기관 담당자께 교육·행사 소식을 전하기 위해 보내 드립니다."


@dataclass
class Rendered:
    subject: str
    html: str
    text: str
    images: dict = field(default_factory=dict)
    category: str = None


def proposal_url(config, issue, category, anchor=""):
    parts = urllib.parse.urlsplit(config["links"]["proposal"])
    q = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
    q += [("utm_source", "newsletter"), ("utm_medium", "email"), ("utm_campaign", issue["id"])]
    if category:
        q.append(("utm_content", category))
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path,
                                    urllib.parse.urlencode(q), anchor or parts.fragment))


def _blend(hex_color, amount):
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(int(round(c + (255 - c) * amount)) for c in (r, g, b))


def resolve_theme(issue):
    """(색 dict, 장식 그림: ("builtin", 경로) | ("custom", 호 파일의 값) | None)"""
    theme = issue["theme"]
    if isinstance(theme, str):
        with open(os.path.join(TEMPLATES, "themes.json"), encoding="utf-8") as f:
            t = dict(json.load(f)[theme])
        return t, ("builtin", os.path.join(TEMPLATES, "assets", t["deco"]))
    t = {"bg": theme["bg"], "accent": theme.get("accent", "#ffc72c"),
         "box": theme.get("box") or _blend(theme["bg"], 0.10),
         "box_border": theme.get("box_border") or _blend(theme["bg"], 0.24)}
    deco = theme.get("deco")
    if deco is not None and not isinstance(deco, str):
        raise ImageError("theme.deco는 그림 경로(글자)여야 합니다")
    return t, (("custom", deco) if deco else None)


def load_images(issue, channel, fetch=http_get):
    """카테고리와 무관한 사진 묶음. 한 번만 만들어 여러 카테고리에 재사용한다."""
    base = issue["base_dir"]
    theme, deco = resolve_theme(issue)
    images = {"hero": load_image(issue["hero"]["image"], base, fetch, 1280, 2.0)}
    for i, c in enumerate(issue["cards"], 1):
        images[f"card{i}"] = load_image(c["image"], base, fetch, 624, 1.64)
    for key in ("youtube", "blog"):
        src = channel[key].get("image")
        if src is not None and not isinstance(src, str):
            raise ImageError(f"channel.{key}.image는 그림 경로나 주소(글자)여야 합니다")
        if not src:
            images[key] = placeholder(624, 360, theme["bg"])
            continue
        try:
            images[key] = load_image(src, base, fetch, 624, 1.73)
        except ImageError:
            alt = channel[key].get("image_alt")
            if not isinstance(alt, str) or not alt:
                raise
            images[key] = load_image(alt, base, fetch, 624, 1.73)
    with open(os.path.join(TEMPLATES, "assets", "logo.png"), "rb") as f:
        images["logo"] = f.read()
    if deco and deco[0] == "builtin":
        with open(deco[1], "rb") as f:
            images["deco"] = f.read()
    elif deco:
        images["deco"] = load_png(deco[1], base, fetch)
    return images


def render(issue, config, channel, category, fetch=http_get, images=None):
    images = dict(images) if images is not None else load_images(issue, channel, fetch)
    theme, _ = resolve_theme(issue)
    sender = config["sender"]["address"]
    subject = ("(광고) " if config["send"].get("ad_prefix", True) else "") + issue["subject"]
    v = {
        "subject": subject, "theme": theme, "has_deco": "deco" in images,
        "year": issue["year"], "vol": f"{issue['vol']:02d}", "period": issue["period"],
        "note": "\n".join(x for x in (issue.get("greeting", ""),
                                      (issue.get("category_notes") or {}).get(category, "") if category else "") if x),
        "hero": issue["hero"], "cards": issue["cards"], "channel": channel,
        "stats_title": config["stats_title"], "stats": config["stats"],
        "program": config["program"], "cta_banner": issue["cta_banner"],
        "company": config["company"], "links": config["links"],
        "proposal": proposal_url(config, issue, category),
        "proposal_request": proposal_url(config, issue, category, "proposal-request"),
        "unsubscribe": f"mailto:{sender}?subject=" + urllib.parse.quote("수신거부"),
        "sender_address": sender,
        "footer_notice": config.get("footer_notice") or FOOTER_NOTICE.format(name=config["company"]["name"]),
    }
    html, text = build_html(v), build_text(v)
    total = len(html.encode("utf-8")) + sum(len(b) for b in images.values()) * 4 // 3
    if total > MAX_BYTES:
        big = max(images, key=lambda k: len(images[k]))
        raise ImageError(f"메일 용량이 3MB 한도를 넘습니다({total // 1000}KB). 가장 큰 사진: {big} "
                         f"({len(images[big]) // 1000}KB). 사진을 줄이거나 바꿔 주세요.")
    return Rendered(subject, html, text, images, category)


def content_hash(rendered):
    h = hashlib.sha256()
    for part in (rendered.subject, rendered.html, rendered.text):
        h.update(part.encode("utf-8"))
        h.update(b"\0")
    for k in sorted(rendered.images):
        h.update(k.encode())
        h.update(hashlib.sha256(rendered.images[k]).digest())
    return h.hexdigest()[:16]


def preview_html(rendered):
    """브라우저에서 바로 열 수 있게 사진을 HTML 안에 넣은 미리보기."""
    import base64
    html = rendered.html
    for cid, data in rendered.images.items():
        mime = "image/png" if data[:4] == b"\x89PNG" else "image/jpeg"
        html = html.replace(f'"cid:{cid}"', f'"data:{mime};base64,{base64.b64encode(data).decode()}"')
    return html
