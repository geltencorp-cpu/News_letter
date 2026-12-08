import pathlib, pytest
from newsletter.feeds import latest_youtube, latest_blog, resolve_channel, FeedError

FIX = pathlib.Path(__file__).parent / "fixtures"
YT, NV = (FIX / "youtube.xml").read_bytes(), (FIX / "naver.xml").read_bytes()
CID = "UC" + "x" * 22
PAGE = ('<link rel="alternate" href="https://www.youtube.com/feeds/videos.xml?channel_id=%s">' % CID).encode()
CH = "https://www.youtube.com/@safetytech_official"
BLOG = "https://blog.naver.com/safe-tytech"


def fake(table):
    def fetch(url):
        if url not in table:
            raise OSError("no " + url)
        return table[url]
    return fetch


def test_youtube_picks_most_viewed_and_reports_views():
    stat = lambda n: ('<media:group><media:community><media:statistics views="%d"/></media:community></media:group>'
                      '</entry>' % n).encode()
    xml = YT.replace(b"</entry>", stat(120), 1)
    i = xml.rindex(b"</entry>")
    xml = xml[:i] + stat(3400) + xml[i + len(b"</entry>"):]
    v = latest_youtube(CID, fake({f"https://www.youtube.com/feeds/videos.xml?channel_id={CID}": xml}))
    assert v["url"].endswith("BBBBBBBBBBB") and v["views"] == 3400


def test_latest_youtube_picks_first_entry():
    f = fake({CH: PAGE, f"https://www.youtube.com/feeds/videos.xml?playlist_id=UU{CID[2:]}": YT})
    v = latest_youtube(CH, f)
    assert v == {"title": "어린이 VR안전교육 [예시초등학교]", "url": "https://www.youtube.com/watch?v=AAAAAAAAAAA",
                 "image": "https://i.ytimg.com/vi/AAAAAAAAAAA/hqdefault.jpg", "views": None}


def test_youtube_falls_back_to_channel_feed():
    f = fake({CH: PAGE, f"https://www.youtube.com/feeds/videos.xml?channel_id={CID}": YT})
    assert latest_youtube(CH, f)["url"].endswith("AAAAAAAAAAA")


def test_youtube_channel_id_given_directly_skips_page():
    f = fake({f"https://www.youtube.com/feeds/videos.xml?channel_id={CID}": YT})
    assert latest_youtube(CID, f)["title"].startswith("어린이")


def test_latest_blog_title_link_image():
    b = latest_blog(BLOG, fake({"https://rss.blog.naver.com/safe-tytech.xml": NV}))
    assert b == {"title": "VR 소방안전교육 [예시초등학교]", "url": "https://blog.naver.com/safe-tytech/224500750783",
                 "image": "https://blogthumb.pstatic.net/a/b.jpg?type=w800",
                 "image_alt": "https://blogthumb.pstatic.net/a/b.jpg?type=s3"}


def test_blog_without_image_returns_none():
    xml = NV.replace('<img src="https://blogthumb.pstatic.net/a/b.jpg?type=s3" />'.encode(), b"")
    assert latest_blog(BLOG, fake({"https://rss.blog.naver.com/safe-tytech.xml": xml}))["image"] is None


def test_fetch_failure_raises_feed_error():
    with pytest.raises(FeedError, match="유튜브"):
        latest_youtube(CH, fake({}))
    with pytest.raises(FeedError, match="블로그"):
        latest_blog(BLOG, fake({}))


def test_empty_feed_raises():
    with pytest.raises(FeedError, match="블로그"):
        latest_blog(BLOG, fake({"https://rss.blog.naver.com/safe-tytech.xml": b"<rss><channel></channel></rss>"}))


def test_broken_xml_raises_feed_error():
    with pytest.raises(FeedError):
        latest_blog(BLOG, fake({"https://rss.blog.naver.com/safe-tytech.xml": b"<html>blocked"}))


def test_resolve_channel_prefers_issue_override():
    issue = {"channel": {"youtube": {"title": "t", "url": "https://y", "image": "i"}, "blog": "auto"}}
    cfg = {"links": {"youtube": CH, "blog": BLOG}}
    r = resolve_channel(issue, cfg, fake({"https://rss.blog.naver.com/safe-tytech.xml": NV}))
    assert r["youtube"]["title"] == "t" and r["blog"]["title"].startswith("VR 소방")
