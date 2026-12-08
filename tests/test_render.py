import copy, re, urllib.parse, pytest
from newsletter.config import load_config
from newsletter.issue import load_issue
from newsletter.render import render, proposal_url, content_hash, MAX_BYTES
from newsletter.images import load_image, ImageError
from tests.conftest import jpeg

CH = {"youtube": {"title": "영상 제목", "url": "https://www.youtube.com/watch?v=abc", "image": "hero.jpg"},
      "blog": {"title": "블로그 제목", "url": "https://blog.naver.com/safe-tytech/2", "image": None}}


def nofetch(url):
    raise OSError("no network in tests")


def make(env, category="안전과", issue_change=None, config_change=None):
    if issue_change:
        d = copy.deepcopy(env.issue); issue_change(d); env.write_issue(d)
    if config_change:
        c = copy.deepcopy(env.config); config_change(c); env.write_config(c)
    cfg, iss = load_config(str(env.config_path)), load_issue(str(env.issue_path))
    return render(iss, cfg, CH, category, nofetch), cfg, iss


def test_proposal_url_has_utm(env):
    _, cfg, iss = make(env)
    u = proposal_url(cfg, iss, "안전과")
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)
    assert q == {"utm_source": ["newsletter"], "utm_medium": ["email"],
                 "utm_campaign": ["2027-vol01"], "utm_content": ["안전과"]}
    assert u.startswith("https://geltencorp-cpu.github.io/SFT/?")
    assert "안전과" not in u


def test_proposal_url_anchor_after_query(env):
    _, cfg, iss = make(env)
    u = proposal_url(cfg, iss, "안전과", "proposal-request")
    assert u.endswith("#proposal-request") and u.index("?") < u.index("#")


def test_proposal_url_without_category(env):
    _, cfg, iss = make(env)
    assert "utm_content" not in proposal_url(cfg, iss, None)


def test_render_has_three_proposal_links(env):
    r, _, _ = make(env)
    links = re.findall(r'<a [^>]*href="(https://geltencorp-cpu\.github\.io/SFT/[^"]*)"', r.html)
    assert len(links) == 3
    assert sum("#proposal-request" in l for l in links) == 1


def test_button_labels(env):
    r, _, _ = make(env)
    assert "우리 기관 맞춤 제안서 보기" in r.html and "맞춤 제안서 받기" in r.html
    assert "블로그에서 자세히 보기" not in r.html


def test_category_note_shown_only_for_that_category(env):
    a, _, _ = make(env, "안전과")
    b, _, _ = make(env, "교통·도로과")
    note = "재난·화재 안전교육을 준비하시는 담당자님께"
    assert note in a.html and note in a.text
    assert note not in b.html and note not in b.text


def test_subject_ad_prefix(env):
    r, _, _ = make(env)
    assert r.subject == "(광고) 2027년 첫 안전교육 소식"
    r, _, _ = make(env, config_change=lambda c: c["send"].update(ad_prefix=False))
    assert r.subject == "2027년 첫 안전교육 소식"


def test_escapes_html_in_text(env):
    def ch(d):
        d["hero"]["title"] = 'A<B & "C"'
        d["category_notes"]["안전과"] = "<script>x</script>"
    r, _, _ = make(env, issue_change=ch)
    assert "A&lt;B &amp; &quot;C&quot;" in r.html
    assert "<script>" not in r.html


def test_fixed_fields_from_config(env):
    r, _, _ = make(env)
    for s in ("15,150", "방문 기관", "031-000-0000", "경기도 예시시 예시로 1", "2026년 안전택 교육 실적"):
        assert s in r.html


def test_images_are_cid(env):
    r, _, _ = make(env)
    srcs = re.findall(r'<img [^>]*src="([^"]+)"', r.html)
    assert srcs and all(s.startswith("cid:") for s in srcs)
    assert {s[4:] for s in srcs} == set(r.images)
    assert {"hero", "card1", "card2", "card3", "card4", "youtube", "blog", "logo", "deco"} <= set(r.images)


def test_all_images_have_alt_and_width(env):
    r, _, _ = make(env)
    for tag in re.findall(r"<img [^>]*>", r.html):
        assert ' alt="' in tag and ' width="' in tag


def test_no_fragile_css(env):
    r, _, _ = make(env)
    for bad in ("position:absolute", ":hover", "@font-face", "<script", "display:flex", "display:grid"):
        assert bad not in r.html.replace(" ", "")


def test_unsubscribe_mailto(env):
    r, _, _ = make(env)
    assert 'href="mailto:sender@example.com?subject=' + urllib.parse.quote("수신거부") + '"' in r.html
    assert "수신거부" in r.text and "sender@example.com" in r.text


def test_text_part_has_proposal_link(env):
    r, cfg, iss = make(env)
    assert proposal_url(cfg, iss, "안전과") in r.text
    assert "카드1" in r.text and "영상 제목" in r.text


def test_custom_theme_color_used(env):
    r, _, _ = make(env, issue_change=lambda d: d.update(theme={"bg": "#123456"}))
    assert "#123456" in r.html and "deco" not in r.images


def test_too_large_raises(env, monkeypatch):
    import newsletter.render as R
    monkeypatch.setattr(R, "MAX_BYTES", 2000)
    with pytest.raises(ImageError, match="3MB|용량"):
        make(env)


def test_missing_image_names_file(env):
    with pytest.raises(ImageError, match="nope.jpg"):
        make(env, issue_change=lambda d: d["hero"].update(image="nope.jpg"))


def test_not_an_image_names_file(env):
    (env.root / "issues" / "bad.jpg").write_text("not image")
    with pytest.raises(ImageError, match="bad.jpg"):
        make(env, issue_change=lambda d: d["cards"][0].update(image="bad.jpg"))


def test_load_image_resizes_and_crops(tmp_path):
    (tmp_path / "big.jpg").write_bytes(jpeg(3000, 3000))
    from PIL import Image; import io
    im = Image.open(io.BytesIO(load_image("big.jpg", str(tmp_path), nofetch, max_width=1280, ratio=2.0)))
    assert im.size == (1280, 640) and im.format == "JPEG"


def test_load_image_from_url(tmp_path):
    data = load_image("https://example.com/a.jpg", str(tmp_path), lambda u: jpeg(100, 50))
    assert data[:2] == b"\xff\xd8"


def test_load_image_url_failure(tmp_path):
    with pytest.raises(ImageError, match="example.com/a.jpg"):
        load_image("https://example.com/a.jpg", str(tmp_path), nofetch)


def test_content_hash_changes_with_text(env):
    a, _, _ = make(env)
    b, _, _ = make(env, issue_change=lambda d: d["hero"].update(title="다른 제목"))
    a2, _, _ = make(env, issue_change=lambda d: None)
    assert content_hash(a) != content_hash(b)
    assert len(content_hash(a)) == 16


def test_custom_deco_must_be_a_real_image_inside_issue_folder(env):
    (env.root / "secret.json").write_text('{"password": "x"}')
    with pytest.raises(ImageError):
        make(env, issue_change=lambda d: d.update(theme={"bg": "#123456", "deco": "../secret.json"}))
    (env.root / "issues" / "notimg.png").write_text("password")
    with pytest.raises(ImageError):
        make(env, issue_change=lambda d: d.update(theme={"bg": "#123456", "deco": "notimg.png"}))


def test_local_image_outside_issue_folder_rejected(env):
    (env.root / "outside.jpg").write_bytes(jpeg())
    with pytest.raises(ImageError, match="폴더 밖"):
        make(env, issue_change=lambda d: d["hero"].update(image="../outside.jpg"))


def test_custom_deco_png_is_reencoded(env):
    from PIL import Image
    Image.new("RGBA", (400, 200), (255, 255, 255, 40)).save(env.root / "issues" / "d.png")
    r, _, _ = make(env, issue_change=lambda d: d.update(theme={"bg": "#123456", "deco": "d.png"}))
    assert r.images["deco"][:4] == b"\x89PNG"


def test_program_section_shows_hashtags(env):
    r, cfg, _ = make(env)
    assert "#어린이 안전교육" in r.html and "#로보카 폴리 안전교육" in r.html
    assert "#VR안전교육" in r.text
    assert "대표 교육 아이템" not in r.html


def test_channel_card_shows_views_only_when_known(env):
    r, _, iss = make(env)
    assert "조회수" not in r.html
    ch = copy.deepcopy(CH); ch["youtube"]["views"] = 12345
    r2 = render(iss, load_config(str(env.config_path)), ch, "안전과", nofetch)
    assert r2.html.count("조회수 12,345회") == 1 and "조회수 12,345회" in r2.text


def test_channel_image_falls_back_to_original_address(env):
    from newsletter.render import load_images
    _, _, iss = make(env)
    ch = copy.deepcopy(CH)
    ch["blog"].update(image="https://x.example.com/a.jpg?type=w800", image_alt="https://x.example.com/a.jpg?type=s3")
    seen = []

    def fetch(url):
        seen.append(url)
        if url.endswith("w800"):
            raise OSError("HTTP Error 404")
        return jpeg()
    assert load_images(iss, ch, fetch)["blog"][:2] == b"\xff\xd8"
    assert seen == ["https://x.example.com/a.jpg?type=w800", "https://x.example.com/a.jpg?type=s3"]


def test_issue_rejects_bad_views(env):
    from newsletter.issue import IssueError
    d = copy.deepcopy(env.issue); d["channel"]["blog"]["views"] = "많음"; env.write_issue(d)
    with pytest.raises(IssueError):
        load_issue(str(env.issue_path))


def test_greeting_shown_above_category_note(env):
    r, _, _ = make(env, issue_change=lambda d: d.update(greeting="2026년에 방문해 뵈었던 예시입니다."))
    assert "2026년에 방문해 뵈었던 예시입니다.<br>재난·화재" in r.html
    assert r.text.startswith("2026년에 방문해 뵈었던 예시입니다.")
    r2, _, _ = make(env, category="교통·도로과")
    assert "2026년에 방문해 뵈었던 예시입니다." in r2.html
