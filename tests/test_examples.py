"""저장소에 든 예시 파일이 실제로 읽히는지 확인."""
import json, pathlib, re
from newsletter.config import load_config
from newsletter.issue import load_issue

ROOT = pathlib.Path(__file__).parent.parent


def test_example_config_loads():
    c = load_config(str(ROOT / "config.example.json"))
    assert c["sender"]["smtp_host"] == "smtp.naver.com" and c["send"]["ad_prefix"] is True


def test_example_issue_loads_and_images_exist():
    iss = load_issue(str(ROOT / "issues" / "2027-vol01.json"))
    for src in [iss["hero"]["image"]] + [c["image"] for c in iss["cards"]]:
        assert (ROOT / "issues" / src).is_file()


def test_calendar_entries_are_complete():
    cal = json.loads((ROOT / "calendar.json").read_text(encoding="utf-8"))
    assert cal
    for e in cal:
        assert re.fullmatch(r"\d{4}-vol\d{2}", e["issue_id"]) and e["categories"]
        assert e["prepare_from"] < e["send_from"]


def test_no_real_addresses_in_repo_files():
    # config.json은 서버 PC의 실제 설정이다(.gitignore, 저장소에 올라가지 않음). 검사하지 않는다.
    for p in [x for x in ROOT.glob("*.json") if x.name != "config.json"] + list(ROOT.glob("issues/*.json")) + list(ROOT.glob("docs/*.md")) + [ROOT / "README.md"]:
        text = p.read_text(encoding="utf-8")
        for addr in re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", text):
            assert addr.endswith(("example.com", "example.kr")) or addr == "your-account@naver.com", (p.name, addr)
