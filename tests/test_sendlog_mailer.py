import email, re
from email import policy
from newsletter.sendlog import SendLog
from newsletter.mailer import build_message, Mailer
from newsletter.render import Rendered
from tests.conftest import jpeg

SENDER = {"address": "sender@example.com", "name": "안전교육 전문 기업 안전택",
          "smtp_host": "smtp.example.com", "smtp_port": 465, "password": "pw"}
R = Rendered("(광고) 제목", '<html><img src="cid:hero"><img src="cid:logo"></html>', "본문",
             {"hero": jpeg(10, 10), "logo": b"\x89PNG\r\n\x1a\n" + b"0" * 20}, "안전과")


def test_log_roundtrip(tmp_path):
    a = SendLog(str(tmp_path), "2027-vol01")
    a.record_test(["h1", "h2"], []); a.record_sent("A@Example.kr", "안전과", "h1"); a.record_failed("b@example.kr", "안전과", "boom")
    b = SendLog(str(tmp_path), "2027-vol01")
    assert b.last_test()["hashes"] == ["h1", "h2"]
    assert b.sent_emails() == {"a@example.kr"}
    assert [x["event"] for x in b.entries()] == ["test", "sent", "failed"]
    assert (tmp_path / "log" / "2027-vol01.jsonl").exists()


def test_separate_issues_do_not_mix(tmp_path):
    SendLog(str(tmp_path), "2027-vol01").record_sent("a@example.kr", "가", "h")
    assert SendLog(str(tmp_path), "2027-vol02").sent_emails() == set()


def test_log_survives_broken_line(tmp_path):
    a = SendLog(str(tmp_path), "x"); a.record_sent("a@example.kr", "가", "h")
    with open(a.path, "a") as f:
        f.write('{"event": "sent", "em')
    assert SendLog(str(tmp_path), "x").sent_emails() == {"a@example.kr"}


def test_message_structure():
    m = build_message(R, SENDER, "to@example.kr")
    raw = email.message_from_bytes(m.as_bytes(), policy=policy.default)
    types = [p.get_content_type() for p in raw.walk()]
    assert types.count("text/plain") == 1 and types.count("text/html") == 1
    assert "image/jpeg" in types and "image/png" in types
    cids = {p["Content-ID"] for p in raw.walk() if p["Content-ID"]}
    assert cids == {"<hero>", "<logo>"}
    assert raw.get_content_type() == "multipart/alternative"
    assert [p.get_content_type() for p in raw.iter_parts()] == ["text/plain", "multipart/related"]


def test_message_headers():
    m = build_message(R, SENDER, "to@example.kr")
    raw = email.message_from_bytes(m.as_bytes(), policy=policy.default)
    assert raw["To"] == "to@example.kr" and raw["Cc"] is None and raw["Bcc"] is None
    assert raw["Subject"] == "(광고) 제목"
    assert raw["From"].addresses[0].display_name == "안전교육 전문 기업 안전택"
    assert raw["From"].addresses[0].addr_spec == "sender@example.com"
    assert raw["Reply-To"] == "sender@example.com"
    assert raw["List-Unsubscribe"].startswith("<mailto:sender@example.com?subject=")
    assert raw["Date"] and raw["Message-ID"]


def test_subject_prefix_for_test():
    m = build_message(R, SENDER, "to@example.kr", subject_prefix="[시험] ")
    assert email.message_from_bytes(m.as_bytes(), policy=policy.default)["Subject"] == "[시험] (광고) 제목"


class FakeSMTP:
    log = []

    def __init__(self, host, port, timeout=None, **kw):
        FakeSMTP.log.append(("connect", host, port))

    def login(self, u, p):
        FakeSMTP.log.append(("login", u, p))

    def send_message(self, m):
        FakeSMTP.log.append(("send", m["To"]))

    def quit(self):
        FakeSMTP.log.append(("quit",))


def test_mailer_logs_in_and_sends():
    FakeSMTP.log = []
    with Mailer(SENDER, FakeSMTP) as m:
        m.send(build_message(R, SENDER, "to@example.kr"))
    assert FakeSMTP.log == [("connect", "smtp.example.com", 465), ("login", "sender@example.com", "pw"),
                            ("send", "to@example.kr"), ("quit",)]


def test_append_after_partial_line_keeps_next_record(tmp_path):
    a = SendLog(str(tmp_path), "x"); a.record_sent("a@example.kr", "가", "h")
    with open(a.path, "a") as f:
        f.write('{"event": "sent", "em')
    SendLog(str(tmp_path), "x").record_sent("b@example.kr", "가", "h")
    assert SendLog(str(tmp_path), "x").sent_emails() == {"a@example.kr", "b@example.kr"}


def test_uncertain_tracking(tmp_path):
    a = SendLog(str(tmp_path), "x")
    a.record_attempt("a@example.kr", "가"); a.record_sent("a@example.kr", "가", "h")
    a.record_attempt("b@example.kr", "가")
    a.record_attempt("c@example.kr", "가"); a.record_uncertain("c@example.kr", "가", "timeout")
    a.record_attempt("d@example.kr", "가"); a.record_failed("d@example.kr", "가", "550")
    assert a.uncertain_emails() == {"b@example.kr", "c@example.kr"}


def test_last_test_only(tmp_path):
    a = SendLog(str(tmp_path), "x")
    a.record_test(["h1"], ["a@example.kr"]); a.record_test(["h2"], ["b@example.kr"])
    assert a.last_test()["hashes"] == ["h2"] and a.last_test()["targets"] == ["b@example.kr"]


def test_lock_is_exclusive(tmp_path):
    import pytest
    a, b = SendLog(str(tmp_path), "x"), SendLog(str(tmp_path), "x")
    with a.lock():
        with pytest.raises(RuntimeError):
            with b.lock():
                pass
    with b.lock():
        pass
