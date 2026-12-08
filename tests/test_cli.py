import copy, datetime, json, os, smtplib
from newsletter.cli import main


def nofetch(url):
    raise OSError("no network")


class SMTP:
    """가짜 SMTP. fail_on에 든 주소로 보낼 때 예외."""
    sent, fail_on, login_error, uncertain_on, hook = [], set(), None, set(), None

    def __init__(self, host, port, timeout=None):
        pass

    def login(self, u, p):
        if SMTP.login_error:
            raise SMTP.login_error

    def send_message(self, m):
        if m["To"] in SMTP.fail_on:
            raise smtplib.SMTPDataError(550, b"rejected")
        if SMTP.hook:
            SMTP.hook(m)
        SMTP.sent.append((m["To"], m["Subject"]))
        if m["To"] in SMTP.uncertain_on:
            raise OSError("응답 시간 초과")

    def quit(self):
        pass


def run(env, *args, capsys=None, today=None):
    SMTP.sent = []
    if capsys:
        capsys.readouterr()
    code = main(["--config", str(env.config_path), *args], fetch=nofetch, smtp_factory=SMTP,
                sleep=lambda s: None, today=today)
    out = capsys.readouterr().out if capsys else ""
    return code, out


def setup_function(_):
    SMTP.sent, SMTP.fail_on, SMTP.login_error, SMTP.uncertain_on, SMTP.hook = [], set(), None, set(), None


ISSUE = lambda env: str(env.issue_path)
# 안전과: hong, kim (2명) / 교통·도로과: jung, two (2명, hong은 중복) → 4명


def test_build_summary_lists_counts_per_category(env, capsys):
    code, out = run(env, "build", ISSUE(env), capsys=capsys)
    assert code == 0
    assert "안전과: 2명" in out and "교통·도로과: 2명" in out and "합계: 4명" in out
    assert "재난·화재 안전교육을 준비하시는 담당자님께" in out
    assert "수신거부 1" in out and "중복 1" in out
    assert "번호 확인" in out
    assert "영상 제목" in out and "카드1" in out
    assert "승인 가능: 대표" in out


def test_build_writes_html_per_category(env, capsys):
    run(env, "build", ISSUE(env), capsys=capsys)
    d = os.path.join(env.config["out_dir"], "2027-vol01")
    assert sorted(f for f in os.listdir(d) if f.endswith(".html")) == ["교통·도로과.html", "안전과.html"]
    html = open(os.path.join(d, "안전과.html"), encoding="utf-8").read()
    assert "cid:" not in html and "data:image/jpeg;base64," in html


def test_build_json_output_is_valid_json(env, capsys):
    code, out = run(env, "--json", "build", ISSUE(env), capsys=capsys)
    d = json.loads(out)
    assert d["total"] == 4 and d["issue_id"] == "2027-vol01"
    assert d["categories"][0] == {"name": "안전과", "count": 2, "note": "재난·화재 안전교육을 준비하시는 담당자님께"}


def test_build_stops_on_feed_error(env, capsys):
    d = copy.deepcopy(env.issue); d["channel"] = {"youtube": "auto", "blog": "auto"}; env.write_issue(d)
    code, out = run(env, "build", ISSUE(env), capsys=capsys)
    assert code == 2 and "오류" in out
    assert not os.path.exists(os.path.join(env.config["out_dir"], "2027-vol01", "안전과.html"))


def test_build_unknown_category_is_error(env, capsys):
    d = copy.deepcopy(env.issue); d["categories"] = ["없는과"]; d["category_notes"] = {}; env.write_issue(d)
    code, out = run(env, "build", ISSUE(env), capsys=capsys)
    assert code == 2 and "없는과" in out


def test_test_requires_build_first(env, capsys):
    code, out = run(env, "test", ISSUE(env), capsys=capsys)
    assert code == 2 and "build" in out


def test_test_sends_only_to_test_recipients(env, capsys):
    run(env, "build", ISSUE(env))
    code, out = run(env, "test", ISSUE(env), capsys=capsys)
    assert code == 0
    assert {t for t, _ in SMTP.sent} == {"boss@example.com", "staff@example.com"}
    assert len(SMTP.sent) == 4  # 완성본 2벌(멘트 있음/없음) x 2명
    assert all(s.startswith("[시험") for _, s in SMTP.sent)


def tested(env):
    run(env, "build", ISSUE(env)); run(env, "test", ISSUE(env))


def test_send_refused_without_test(env, capsys):
    run(env, "build", ISSUE(env))
    code, out = run(env, "send", ISSUE(env), "--confirm", "4", capsys=capsys)
    assert code == 2 and "시험 발송" in out and SMTP.sent == []


def test_send_refused_after_issue_edit(env, capsys):
    tested(env)
    d = copy.deepcopy(env.issue); d["hero"]["title"] = "바뀐 제목"; env.write_issue(d)
    code, out = run(env, "send", ISSUE(env), "--confirm", "4", capsys=capsys)
    assert code == 2 and "시험 발송" in out and SMTP.sent == []


def test_send_refused_on_confirm_mismatch(env, capsys):
    tested(env)
    code, out = run(env, "send", ISSUE(env), "--confirm", "67", capsys=capsys)
    assert code == 2 and "4명" in out and SMTP.sent == []


def test_send_requires_confirm(env, capsys):
    tested(env)
    try:
        code, _ = run(env, "send", ISSUE(env), capsys=capsys)
    except SystemExit as e:
        code = e.code
    assert code == 2 and SMTP.sent == []


def test_send_refused_over_max_per_run(env, capsys):
    c = copy.deepcopy(env.config); c["send"]["max_per_run"] = 3; env.write_config(c)
    tested(env)
    code, out = run(env, "send", ISSUE(env), "--confirm", "4", capsys=capsys)
    assert code == 2 and "3" in out and SMTP.sent == []


def test_send_one_message_per_recipient(env, capsys):
    tested(env)
    code, out = run(env, "send", ISSUE(env), "--confirm", "4", capsys=capsys)
    assert code == 0
    assert sorted(t for t, _ in SMTP.sent) == ["hong@example.kr", "jung@example.kr", "kim@example.kr", "two@example.kr"]
    assert all(s == "(광고) 2027년 첫 안전교육 소식" for _, s in SMTP.sent)
    assert "성공 4" in out


def test_send_twice_sends_nothing_second_time(env, capsys):
    tested(env)
    run(env, "send", ISSUE(env), "--confirm", "4")
    code, out = run(env, "send", ISSUE(env), "--confirm", "0", capsys=capsys)
    assert code == 0 and SMTP.sent == [] and "보낼 사람이 없습니다" in out
    code, out = run(env, "send", ISSUE(env), "--confirm", "4", capsys=capsys)
    assert code == 2 and SMTP.sent == []


def test_send_resumes_after_failure(env, capsys):
    tested(env)
    SMTP.fail_on = {"kim@example.kr"}
    code, out = run(env, "send", ISSUE(env), "--confirm", "4", capsys=capsys)
    assert code == 1 and "실패 1" in out and len(SMTP.sent) == 3
    SMTP.fail_on = set()
    code, out = run(env, "send", ISSUE(env), "--confirm", "1", capsys=capsys)
    assert code == 0 and [t for t, _ in SMTP.sent] == ["kim@example.kr"]


def test_send_login_failure_sends_nothing(env, capsys):
    tested(env)
    SMTP.login_error = OSError("인증 실패")
    code, out = run(env, "send", ISSUE(env), "--confirm", "4", capsys=capsys)
    assert code == 1 and "메일 서버" in out and SMTP.sent == []


def test_send_stops_after_repeated_failures(env, capsys):
    tested(env)
    SMTP.fail_on = {"hong@example.kr", "kim@example.kr", "jung@example.kr", "two@example.kr"}
    c = copy.deepcopy(env.config); c["send"]["max_consecutive_failures"] = 2; env.write_config(c)
    code, out = run(env, "send", ISSUE(env), "--confirm", "4", capsys=capsys)
    assert code == 1 and "중단" in out


def test_status_counts(env, capsys):
    tested(env)
    SMTP.fail_on = {"kim@example.kr"}
    run(env, "send", ISSUE(env), "--confirm", "4")
    code, out = run(env, "--json", "status", ISSUE(env), capsys=capsys)
    d = json.loads(out)
    assert d["sent"] == 3 and d["remaining"] == 1
    assert [(f["email"], f["category"]) for f in d["failed"]] == [("kim@example.kr", "안전과")]
    assert "550" in d["failed"][0]["error"] and d["uncertain"] == []
    assert {c["name"]: c["sent"] for c in d["categories"]} == {"안전과": 1, "교통·도로과": 2}


CAL = [{"issue_id": "2027-vol01", "period": "1~2월", "theme": "winter", "topic": "새해 첫 교육",
        "categories": ["안전과"], "prepare_from": "2026-12-15", "send_from": "2027-01-05"},
       {"issue_id": "2027-vol02", "period": "4월", "theme": "spring", "topic": "어린이날",
        "categories": ["안전과"], "prepare_from": "2027-03-15", "send_from": "2027-04-01"}]


def write_cal(env):
    (env.root / "calendar.json").write_text(json.dumps(CAL, ensure_ascii=False), encoding="utf-8")


def test_plan_lists_due_unsent_issue(env, capsys):
    write_cal(env)
    code, out = run(env, "--json", "plan", capsys=capsys, today=datetime.date(2026, 12, 20))
    d = json.loads(out)
    assert [x["issue_id"] for x in d["due"]] == ["2027-vol01"]
    assert d["due"][0]["issue_file_exists"] is True
    code, out = run(env, "--json", "plan", capsys=capsys, today=datetime.date(2026, 12, 1))
    assert json.loads(out)["due"] == []


def test_plan_reports_missing_issue_file(env, capsys):
    write_cal(env)
    code, out = run(env, "plan", capsys=capsys, today=datetime.date(2027, 3, 20))
    assert "2027-vol02" in out and "호 파일이 없습니다" in out


def test_plan_reports_uncovered_category(env, capsys):
    write_cal(env)
    code, out = run(env, "--json", "plan", capsys=capsys, today=datetime.date(2026, 12, 20))
    assert json.loads(out)["uncovered_categories"] == [{"name": "교통·도로과", "count": 3}]


def test_plan_skips_fully_sent_issue(env, capsys):
    write_cal(env)
    d = copy.deepcopy(env.issue); d["categories"] = ["안전과"]; env.write_issue(d)
    tested(env); run(env, "send", ISSUE(env), "--confirm", "2")
    code, out = run(env, "--json", "plan", capsys=capsys, today=datetime.date(2026, 12, 20))
    assert json.loads(out)["due"] == []


def test_missing_config_is_clean_error(env, capsys):
    SMTP.sent = []
    code = main(["--config", str(env.root / "none.json"), "plan"], fetch=nofetch, smtp_factory=SMTP)
    assert code == 2 and "오류" in capsys.readouterr().out


# ---- 검토에서 나온 문제들 ----

def test_uncertain_send_is_not_retried_automatically(env, capsys):
    tested(env)
    SMTP.uncertain_on = {"kim@example.kr"}
    code, out = run(env, "send", ISSUE(env), "--confirm", "4", capsys=capsys)
    assert code == 1 and "불확실 1" in out
    SMTP.uncertain_on = set()
    code, out = run(env, "send", ISSUE(env), "--confirm", "0", capsys=capsys)
    assert code == 0 and SMTP.sent == []
    code, out = run(env, "--json", "status", ISSUE(env), capsys=capsys)
    assert [u["email"] for u in json.loads(out)["uncertain"]] == ["kim@example.kr"]
    code, out = run(env, "send", ISSUE(env), "--confirm", "1", "--retry-uncertain", capsys=capsys)
    assert code == 0 and [t for t, _ in SMTP.sent] == ["kim@example.kr"]


def test_crash_between_send_and_log_is_uncertain(env, capsys):
    tested(env)
    from newsletter.sendlog import SendLog
    SendLog(env.config["out_dir"], "2027-vol01").record_attempt("hong@example.kr", "안전과")
    code, out = run(env, "send", ISSUE(env), "--confirm", "3", capsys=capsys)
    assert code == 0 and "hong@example.kr" not in [t for t, _ in SMTP.sent]


def test_send_refused_when_new_recipient_appears_after_test(env, capsys):
    import shutil
    d = env.root / "csv"; shutil.copytree(env.config["recipients"]["csv_dir"], d)
    c = copy.deepcopy(env.config); c["recipients"]["csv_dir"] = str(d); env.write_config(c)
    tested(env)
    p = d / "안전과.csv"
    lines = p.read_text(encoding="utf-8").splitlines()
    lines[1] = lines[1].replace("hong@example.kr", "stranger@example.kr")
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    code, out = run(env, "send", ISSUE(env), "--confirm", "4", capsys=capsys)
    assert code == 2 and "대상" in out and SMTP.sent == []


def test_only_latest_test_counts(env, capsys):
    tested(env)
    d = copy.deepcopy(env.issue); d["hero"]["title"] = "B안"; env.write_issue(d)
    run(env, "build", ISSUE(env)); run(env, "test", ISSUE(env))
    env.write_issue(env.issue)
    code, out = run(env, "send", ISSUE(env), "--confirm", "4", capsys=capsys)
    assert code == 2 and SMTP.sent == []


def test_second_send_while_first_is_running_is_refused(env, capsys):
    tested(env)
    inner = {}

    def hook(m):
        if "code" not in inner:
            inner["code"] = main(["--config", str(env.config_path), "send", ISSUE(env), "--confirm", "4"],
                                 fetch=nofetch, smtp_factory=SMTP, sleep=lambda s: None)
    SMTP.hook = hook
    code, out = run(env, "send", ISSUE(env), "--confirm", "4", capsys=capsys)
    assert inner["code"] == 2 and "이미 발송이 진행 중" in out
    assert sorted(t for t, _ in SMTP.sent) == ["hong@example.kr", "jung@example.kr", "kim@example.kr", "two@example.kr"]


CAL3 = [dict(CAL[0], categories=["안전과", "교통·도로과"]), CAL[1]]


def test_plan_reports_calendar_categories_missing_from_issue(env, capsys):
    (env.root / "calendar.json").write_text(json.dumps(CAL3, ensure_ascii=False), encoding="utf-8")
    d = copy.deepcopy(env.issue); d["categories"] = ["안전과"]; env.write_issue(d)
    tested(env); run(env, "send", ISSUE(env), "--confirm", "2")
    code, out = run(env, "--json", "plan", capsys=capsys, today=datetime.date(2026, 12, 20))
    due = json.loads(out)["due"]
    assert due and due[0]["missing_categories"] == ["교통·도로과"]


def test_plan_moves_past_issue_to_late(env, capsys):
    write_cal(env)
    code, out = run(env, "--json", "plan", capsys=capsys, today=datetime.date(2027, 6, 1))
    d = json.loads(out)
    assert "2027-vol01" not in [x["issue_id"] for x in d["due"]]
    assert "2027-vol01" in [x["issue_id"] for x in d["late"]]


def test_send_limit_sends_part_and_resumes(env, capsys):
    tested(env)
    code, out = run(env, "send", ISSUE(env), "--confirm", "4", "--limit", "3", capsys=capsys)
    assert code == 0 and len(SMTP.sent) == 3
    assert "남은 인원 1" in out and "send --confirm 1 --limit 3" in out
    code, _ = run(env, "send", ISSUE(env), "--confirm", "1", capsys=capsys)
    assert code == 0 and len(SMTP.sent) == 1


def test_send_refused_over_daily_limit(env, capsys):
    c = copy.deepcopy(env.config); c["send"]["daily_limit"] = 3; env.write_config(c)
    tested(env)
    code, out = run(env, "send", ISSUE(env), "--confirm", "4", capsys=capsys)
    assert code == 2 and SMTP.sent == [] and "하루 발송 한도(3통)" in out and "--limit 3" in out
    code, _ = run(env, "send", ISSUE(env), "--confirm", "4", "--limit", "3", capsys=capsys)
    assert code == 0 and len(SMTP.sent) == 3
    code, out = run(env, "send", ISSUE(env), "--confirm", "1", capsys=capsys)
    assert code == 2 and SMTP.sent == [] and "오늘은 더 보낼 수 없습니다" in out


def test_build_proposes_daily_split(env, capsys):
    c = copy.deepcopy(env.config); c["send"]["daily_limit"] = 3; env.write_config(c)
    code, out = run(env, "build", ISSUE(env), capsys=capsys)
    assert "하루 3통씩 2일" in out and "send --confirm 4 --limit 3" in out
    assert "해시태그: #어린이 안전교육" in out and "조회수 표시 없음" in out
