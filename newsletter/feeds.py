"""유튜브·네이버 블로그의 최신 글 가져오기. 실패하면 지어내지 않고 FeedError."""
import re
import urllib.request
import xml.etree.ElementTree as ET
from html import unescape


class FeedError(Exception):
    pass


UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0.0.0 Safari/537.36")
_ATOM = "{http://www.w3.org/2005/Atom}"
_YT = "{http://www.youtube.com/xml/schemas/2015}"
_MEDIA = "{http://search.yahoo.com/mrss/}"
_CID = re.compile(r"UC[\w-]{22}")
_CID_IN_PAGE = [re.compile(p) for p in (
    r"feeds/videos\.xml\?channel_id=(UC[\w-]{22})",
    r'"channelId":"(UC[\w-]{22})"',
    r'"externalId":"(UC[\w-]{22})"',
    r"youtube\.com/channel/(UC[\w-]{22})",
)]
MAX_DOWNLOAD = 15_000_000


def http_get(url):
    headers = {"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"}
    if "pstatic.net" in url or "naver" in url:
        headers["Referer"] = "https://blog.naver.com/"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as r:
        data = r.read(MAX_DOWNLOAD + 1)
    if len(data) > MAX_DOWNLOAD:
        raise OSError("응답이 너무 큽니다")
    return data


def _xml(data):
    return ET.fromstring(data)


def _channel_id(channel, fetch):
    if _CID.fullmatch(channel):
        return channel
    m = re.search(r"/channel/(UC[\w-]{22})", channel)
    if m:
        return m.group(1)
    page = fetch(channel).decode("utf-8", "replace")
    for pat in _CID_IN_PAGE:
        m = pat.search(page)
        if m:
            return m.group(1)
    raise ValueError("채널 ID를 찾지 못했습니다")


def _views(entry):
    st = entry.find(f"{_MEDIA}group/{_MEDIA}community/{_MEDIA}statistics")
    try:
        return int(st.get("views")) if st is not None else None
    except (TypeError, ValueError):
        return None


def latest_youtube(channel, fetch=http_get):
    """피드에 실린 최근 영상(15개 안팎) 중 조회수가 가장 높은 영상. 조회수가 없으면 최신 영상.

    channel: 채널 주소(@핸들 포함) 또는 UC로 시작하는 채널 ID."""
    try:
        cid = _channel_id(channel, fetch)
    except Exception as e:
        raise FeedError(f"유튜브 채널을 확인하지 못했습니다: {e}")
    last = None
    for url in (f"https://www.youtube.com/feeds/videos.xml?playlist_id=UU{cid[2:]}",
                f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}"):
        try:
            entries = _xml(fetch(url)).findall(_ATOM + "entry")
            if not entries:
                last = "영상이 없습니다"
                continue
            # max는 같은 값이면 앞의 것(더 최신)을 고른다
            entry = max(entries, key=lambda x: _views(x) or 0)
            vid = (entry.findtext(_YT + "videoId") or "").strip()
            title = (entry.findtext(_ATOM + "title") or "").strip()
            if not re.fullmatch(r"[\w-]{6,20}", vid) or not title:
                last = "영상 정보가 비어 있습니다"
                continue
            return {"title": title, "url": f"https://www.youtube.com/watch?v={vid}",
                    "image": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg", "views": _views(entry)}
        except Exception as e:
            last = e
    raise FeedError(f"유튜브 최신 영상을 가져오지 못했습니다: {last}")


def _blog_id(blog_url):
    m = re.search(r"blog\.naver\.com/([\w-]+)", blog_url)
    if not m:
        raise FeedError(f"블로그 주소가 네이버 블로그가 아닙니다: {blog_url}")
    return m.group(1)


def latest_blog(blog_url, fetch=http_get):
    bid = _blog_id(blog_url)
    try:
        item = _xml(fetch(f"https://rss.blog.naver.com/{bid}.xml")).find("./channel/item")
    except Exception as e:
        raise FeedError(f"블로그 최신 글을 가져오지 못했습니다: {e}")
    if item is None:
        raise FeedError("블로그 최신 글을 가져오지 못했습니다: 글이 없습니다")
    title = unescape((item.findtext("title") or "").strip())
    link = (item.findtext("link") or "").strip().split("?")[0]
    if not title or not link.startswith("http"):
        raise FeedError("블로그 최신 글을 가져오지 못했습니다: 글 정보가 비어 있습니다")
    m = re.search(r'<img[^>]+src=["\'](https?://[^"\']+)["\']', item.findtext("description") or "")
    image = alt = None
    if m:
        alt = unescape(m.group(1))
        image = re.sub(r"\?type=\w+$", "?type=w800", alt)
    # 블로그 조회수는 공개돼 있지 않아 자동으로는 알 수 없다(views 없음)
    return {"title": title, "url": link, "image": image, "image_alt": alt if alt != image else None}


def resolve_channel(issue, config, fetch=http_get):
    ch = issue.get("channel") or {}
    out = {}
    yt, bl = ch.get("youtube", "auto"), ch.get("blog", "auto")
    out["youtube"] = dict(yt) if isinstance(yt, dict) else latest_youtube(
        config["links"].get("youtube_channel_id") or config["links"]["youtube"], fetch)
    out["blog"] = dict(bl) if isinstance(bl, dict) else latest_blog(config["links"]["blog"], fetch)
    for v in out.values():
        v.setdefault("image", None)
    return out
