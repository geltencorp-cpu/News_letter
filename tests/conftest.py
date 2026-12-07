import io, json, pathlib, pytest
from PIL import Image

FIX = pathlib.Path(__file__).parent / "fixtures"


def jpeg(w=800, h=400, color=(30, 60, 136)):
    b = io.BytesIO()
    Image.new("RGB", (w, h), color).save(b, "JPEG")
    return b.getvalue()


def base_config(tmp_path):
    return {
        "company": {"name": "안전택", "brand": "안전비서", "tel": "031-000-0000",
                    "email": "info@example.com", "address": "경기도 예시시 예시로 1"},
        "stats_title": "2026년 안전택 교육 실적",
        "stats": [{"value": "261", "unit": "회", "label": "교육 진행"},
                  {"value": "15,150", "unit": "명", "label": "참여 인원"},
                  {"value": "228", "unit": "곳", "label": "방문 기관"}],
        "links": {"proposal": "https://geltencorp-cpu.github.io/SFT/",
                  "blog": "https://blog.naver.com/safe-tytech",
                  "youtube": "https://www.youtube.com/@safetytech_official"},
        "sender": {"address": "sender@example.com", "name": "안전교육 전문 기업 안전택",
                   "smtp_host": "smtp.example.com", "smtp_port": 465, "password": "pw"},
        "test_recipients": ["boss@example.com", "staff@example.com"],
        "approvers": ["대표"],
        "recipients": {"source": "csv", "csv_dir": str(FIX / "csv")},
        "send": {"delay_seconds": 0},
        "out_dir": str(tmp_path / "out"),
    }


def base_issue(img="hero.jpg"):
    return {
        "year": 2027, "vol": 1, "period": "JAN – FEB 2027", "theme": "winter",
        "subject": "2027년 첫 안전교육 소식",
        "hero": {"title": "2027년 첫 안전교육, 현장으로 직접 찾아갑니다", "subtitle": "1~2월 안전택 소식",
                 "description": "지자체 맞춤형 안전교육", "image": img, "caption": "예시어린이집 VR교통안전교육",
                 "blog_url": "https://blog.naver.com/safe-tytech/1"},
        "cards": [{"image": img, "tag": f"분류{i}", "title": f"카드{i}", "description": f"설명{i}"} for i in range(1, 5)],
        "cta_banner": "2027 교육 상담 접수 중",
        "categories": ["안전과", "교통·도로과"],
        "category_notes": {"안전과": "재난·화재 안전교육을 준비하시는 담당자님께"},
        "channel": {"youtube": {"title": "영상 제목", "url": "https://www.youtube.com/watch?v=abc", "image": img},
                    "blog": {"title": "블로그 제목", "url": "https://blog.naver.com/safe-tytech/2", "image": img}},
    }


@pytest.fixture
def env(tmp_path):
    """설정·호 파일·사진이 준비된 작업 폴더."""
    (tmp_path / "issues").mkdir()
    (tmp_path / "issues" / "hero.jpg").write_bytes(jpeg())
    cfg, iss = base_config(tmp_path), base_issue()
    cp, ip = tmp_path / "config.json", tmp_path / "issues" / "2027-vol01.json"
    cp.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    ip.write_text(json.dumps(iss, ensure_ascii=False), encoding="utf-8")

    class E:
        root, config_path, issue_path, config, issue = tmp_path, cp, ip, cfg, iss

        @staticmethod
        def write_issue(d):
            ip.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")

        @staticmethod
        def write_config(d):
            cp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return E
