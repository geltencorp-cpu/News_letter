"""명령 다섯 개: plan, build, test, send, status."""
import argparse
import datetime
import json
import os
import re
import smtplib
import time

from .config import ConfigError, load_config
from .feeds import FeedError, http_get, resolve_channel
from .images import ImageError
from .issue import IssueError, load_issue
from .mailer import Mailer, build_message
from .recipients import RecipientError, read_rows, select
from .render import content_hash, load_images, preview_html, render
from .sendlog import SendLog

ERRORS = (ConfigError, IssueError, FeedError, ImageError, RecipientError)


class Stop(Exception):
    """사용자에게 보여줄 문구와 종료 코드."""

    def __init__(self, message, code=2):
        super().__init__(message)
        self.code = code


def _safe_name(name):
    return re.sub(r'[\\/:*?"<>|\s]+', "_", name).strip("._") or "category"


class Job:
    """한 호에 대한 작업 묶음: 설정, 호 내용, 수신자, 발송 기록."""

    def __init__(self, cfg, issue_path, tables, include_uncertain=False):
        self.cfg = cfg
        self.issue = load_issue(issue_path)
        self.log = SendLog(cfg["out_dir"], self.issue["id"])
        self.rows = read_rows(cfg, tables)
        self.uncertain = self.log.uncertain_emails()
        self.targets, self.excluded = select(self.rows, self.issue["categories"], self.log.sent_emails(),
                                             () if include_uncertain else self.uncertain)
        self.dir = os.path.join(cfg["out_dir"], self.issue["id"])
        self.channel_path = os.path.join(self.dir, "channel.json")

    def count(self, category):
        return sum(1 for r in self.targets if r.category == category)

    def note(self, category):
        return self.issue["category_notes"].get(category, "")

    def load_channel(self):
        if not os.path.exists(self.channel_path):
            raise Stop("먼저 build 명령으로 메일을 만들어 주세요(유튜브·블로그 글 정보가 아직 없습니다).")
        with open(self.channel_path, encoding="utf-8") as f:
            return json.load(f)

    def render_all(self, channel, fetch):
        images = load_images(self.issue, channel, fetch)
        return {c: render(self.issue, self.cfg, channel, c, fetch, images) for c in self.issue["categories"]}


def _emit(args, data, lines):
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print("\n".join(lines))


def _try_png(html_path, png_path):
    """Playwright가 설치돼 있을 때만 미리보기 그림을 만든다."""
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return None
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            page = b.new_page(viewport={"width": 760, "height": 900})
            page.goto("file://" + html_path)
            page.screenshot(path=png_path, full_page=True)
            b.close()
        return png_path
    except Exception:
        return None


def cmd_build(args, cfg, fetch, tables, **_):
    job = Job(cfg, args.issue, tables)
    issue = job.issue
    channel = resolve_channel(issue, cfg, fetch)
    rendered = job.render_all(channel, fetch)
    os.makedirs(job.dir, exist_ok=True)
    for old in os.listdir(job.dir):
        if old.endswith(".html") or old.endswith(".png"):
            os.remove(os.path.join(job.dir, old))
    with open(job.channel_path, "w", encoding="utf-8") as f:
        json.dump(channel, f, ensure_ascii=False, indent=2)
    files = {}
    for cat, r in rendered.items():
        path = os.path.join(job.dir, _safe_name(cat) + ".html")
        with open(path, "w", encoding="utf-8") as f:
            f.write(preview_html(r))
        files[cat] = path
    first = issue["categories"][0]
    png = _try_png(files[first], os.path.join(job.dir, "preview.png"))
    reasons = {}
    for x in job.excluded:
        reasons[x.reason] = reasons.get(x.reason, 0) + 1
    checks = [{"name": r.name, "category": r.category, "memo": r.needs_check} for r in job.targets if r.needs_check]
    size_kb = max((len(r.html.encode()) + sum(map(len, r.images.values())) * 4 // 3) for r in rendered.values()) // 1000
    daily = cfg["send"]["daily_limit"]
    per_day, days = _daily_plan(len(job.targets), daily)

    def ch_line(key, label):
        c = channel[key]
        how = "자동" if issue["channel"][key] == "auto" else "지정"
        v = f" — 조회수 {c['views']:,}회" if c.get("views") is not None else " — 조회수 표시 없음"
        return f"{label}({how}): {c['title']}{v}"

    data = {
        "issue_id": issue["id"], "subject": rendered[first].subject, "greeting": issue.get("greeting"),
        "hero": {k: issue["hero"][k] for k in ("title", "subtitle", "description", "caption", "blog_url")},
        "cards": [{"tag": c["tag"], "title": c["title"]} for c in issue["cards"]],
        "youtube": {k: channel["youtube"].get(k) for k in ("title", "url", "views")},
        "blog": {k: channel["blog"].get(k) for k in ("title", "url", "views")},
        "tags": cfg["program"]["tags"],
        "daily_limit": daily, "per_day": per_day, "days": days,
        "cta_banner": issue["cta_banner"],
        "categories": [{"name": c, "count": job.count(c), "note": job.note(c)} for c in issue["categories"]],
        "total": len(job.targets), "excluded": reasons, "needs_check": checks,
        "already_sent": len(job.log.sent_emails()),
        "preview_html": files, "preview_png": png, "size_kb": size_kb,
        "approvers": cfg.get("approvers", []),
        "next": f"test 후 send --confirm {len(job.targets)}",
    }
    lines = [f"[{issue['id']}] 메일을 만들었습니다.", "",
             f"제목: {data['subject']}",
             "인사말: " + (issue.get("greeting") or "없음"),
             f"표지: {issue['hero']['title']}",
             f"      {issue['hero']['subtitle']} / {issue['hero']['description']}",
             f"대표사진: {issue['hero']['caption']} → {issue['hero']['blog_url']}",
             "교육카드:"]
    lines += [f"  {i}. [{c['tag']}] {c['title']}" for i, c in enumerate(issue["cards"], 1)]
    lines += [ch_line("youtube", "유튜브"), ch_line("blog", "블로그"),
              "해시태그: " + " ".join("#" + t for t in cfg["program"]["tags"]),
              f"안내 띠: {issue['cta_banner']}", "", "보낼 대상:"]
    for c in data["categories"]:
        lines.append(f"  {c['name']}: {c['count']}명" + (f" — 멘트: {c['note']}" if c["note"] else " — 멘트 없음"))
    lines.append(f"  합계: {data['total']}명")
    if reasons:
        lines.append("제외: " + ", ".join(f"{k} {v}" for k, v in sorted(reasons.items())))
    if data["already_sent"]:
        lines.append(f"이 호를 이미 받은 사람: {data['already_sent']}명")
    if checks:
        lines.append("확인 필요 메모가 있는 수신자:")
        lines += [f"  {x['name']}({x['category']}): {x['memo']}" for x in checks]
    lines += ["", f"메일 용량: 약 {size_kb}KB", "미리보기: " + files[first]]
    if png:
        lines.append("미리보기 그림: " + png)
    if cfg.get("approvers"):
        lines.append("승인 가능: " + ", ".join(cfg["approvers"]))
    if days > 1:
        lines.append(f"발송 제안: 하루 {per_day}통씩 {days}일(하루 한도 {daily}통). 대표님께 하루 통수를 확인받으세요.")
        lines.append(f"다음 순서: test → (승인 후) send --confirm {data['total']} --limit {per_day}")
    else:
        lines.append(f"다음 순서: test → (승인 후) send --confirm {data['total']}")
    _emit(args, data, lines)
    return 0


def _variants(job, rendered):
    """멘트가 같은 카테고리는 완성본 한 벌로 묶는다. [(대표 카테고리, [카테고리들])]"""
    groups = {}
    for c in job.issue["categories"]:
        groups.setdefault(job.note(c), []).append(c)
    return [(cats[0], cats) for cats in groups.values()]


def _open_mailer(cfg, smtp_factory):
    if not cfg["sender"].get("password"):
        raise Stop("메일 서버 비밀번호가 설정에 없습니다(sender.password 또는 NEWSLETTER_SMTP_PASSWORD).", 1)
    m = Mailer(cfg["sender"], smtp_factory)
    try:
        m.__enter__()
    except Exception as e:
        raise Stop(f"메일 서버에 접속하지 못했습니다: {e}", 1)
    return m


def cmd_test(args, cfg, fetch, tables, smtp_factory, sleep, **_):
    job = Job(cfg, args.issue, tables)
    rendered = job.render_all(job.load_channel(), fetch)
    variants = _variants(job, rendered)
    mailer = _open_mailer(cfg, smtp_factory)
    sent = []
    try:
        for i, (cat, cats) in enumerate(variants, 1):
            prefix = "[시험] " if len(variants) == 1 else f"[시험 {i}/{len(variants)} · {', '.join(cats)}] "
            for to in cfg["test_recipients"]:
                mailer.send(build_message(rendered[cat], cfg["sender"], to, subject_prefix=prefix))
                sent.append(to)
                sleep(min(cfg["send"]["delay_seconds"], 1))
    except Exception as e:
        raise Stop(f"시험 메일 발송에 실패했습니다: {e}", 1)
    finally:
        mailer.__exit__(None, None, None)
    job.log.record_test([content_hash(r) for r in rendered.values()], [r.email for r in job.targets])
    data = {"issue_id": job.issue["id"], "test_recipients": cfg["test_recipients"], "variants": len(variants),
            "messages": len(sent), "total": len(job.targets)}
    _emit(args, data, [f"[{job.issue['id']}] 시험 메일을 보냈습니다: {', '.join(cfg['test_recipients'])}",
                       f"완성본 {len(variants)}벌 × {len(cfg['test_recipients'])}명 = {len(sent)}통",
                       f"확인 후 승인되면: send --confirm {len(job.targets)}"])
    return 0


def _sent_today(cfg, day):
    """모든 호를 합쳐 그 날짜에 발송이 기록된 통수(시험 메일은 세지 않는다)."""
    log_dir = os.path.join(cfg["out_dir"], "log")
    if not os.path.isdir(log_dir):
        return 0
    return sum(SendLog(cfg["out_dir"], name[:-len(".jsonl")]).sent_on(day)
               for name in os.listdir(log_dir) if name.endswith(".jsonl"))


def _daily_plan(total, daily):
    """(하루 통수, 필요한 날 수). 한도가 없으면 하루에 모두."""
    if total <= 0:
        return 0, 0
    per = min(total, daily) if daily else total
    return per, -(-total // per)


# 서버가 분명히 거절한 경우만 "실패"(다시 보내도 안전). 그 밖의 예외는 보냈는지 알 수 없다.
_REJECTED = (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused, smtplib.SMTPDataError)


def cmd_send(args, cfg, fetch, tables, smtp_factory, sleep, **_):
    log = SendLog(cfg["out_dir"], load_issue(args.issue)["id"])
    try:
        with log.lock():
            return _send_locked(args, cfg, fetch, tables, smtp_factory, sleep)
    except RuntimeError:
        raise Stop("이 호는 이미 발송이 진행 중입니다. 끝난 뒤 status로 결과를 확인하세요. 아무에게도 보내지 않았습니다.")


def _send_locked(args, cfg, fetch, tables, smtp_factory, sleep):
    job = Job(cfg, args.issue, tables, include_uncertain=args.retry_uncertain)
    n = len(job.targets)
    if n == 0 and args.confirm == 0:
        lines = ["보낼 사람이 없습니다(모두 발송했거나 제외됨)."]
        if job.uncertain and not args.retry_uncertain:
            lines.append(f"발송 여부가 불확실한 사람이 {len(job.uncertain)}명 있습니다. status로 확인하세요.")
        _emit(args, {"issue_id": job.issue["id"], "sent": 0, "failed": 0, "uncertain": len(job.uncertain)}, lines)
        return 0
    rendered = job.render_all(job.load_channel(), fetch)
    hashes = {c: content_hash(r) for c, r in rendered.items()}
    last = job.log.last_test()
    if not last or not set(hashes.values()) <= set(last.get("hashes", [])):
        raise Stop("지금 내용으로 시험 발송을 한 기록이 없습니다. test 명령으로 시험 발송을 먼저 하세요"
                   "(내용이 조금이라도 바뀌면 다시 해야 합니다). 아무에게도 보내지 않았습니다.")
    added = sorted({r.email for r in job.targets} - set(last.get("targets", [])))
    if added:
        raise Stop(f"시험 발송 뒤에 보낼 대상이 바뀌었습니다(새로 들어온 사람 {len(added)}명). "
                   "build로 대상을 다시 보고하고 test부터 다시 하세요. 아무에게도 보내지 않았습니다.")
    if args.confirm != n:
        raise Stop(f"--confirm {args.confirm} 이(가) 실제 대상 인원과 다릅니다. 실제 대상은 {n}명입니다. "
                   "보고한 인원과 대상을 다시 확인하세요. 아무에게도 보내지 않았습니다.")
    total = n
    if args.limit is not None:
        if args.limit <= 0:
            raise Stop("--limit(오늘 보낼 통수)은 1 이상이어야 합니다. 아무에게도 보내지 않았습니다.")
        n = min(n, args.limit)
    daily = cfg["send"]["daily_limit"]
    if daily:
        today = datetime.datetime.now().astimezone().date().isoformat()
        done = _sent_today(cfg, today)
        if done + n > daily:
            room = max(daily - done, 0)
            raise Stop(f"하루 발송 한도({daily}통)를 넘습니다. 오늘 이미 {done}통을 보냈고 이번에 {n}통을 보내려 했습니다. "
                       + (f"오늘은 --limit {room} 까지만 보낼 수 있습니다. " if room else "오늘은 더 보낼 수 없습니다. ")
                       + "아무에게도 보내지 않았습니다.")
    limit = cfg["send"]["max_per_run"]
    if n > limit:
        raise Stop(f"한 번에 보낼 수 있는 인원({limit}명)을 넘습니다(대상 {n}명). 아무에게도 보내지 않았습니다.")
    todo = job.targets[:n]
    mailer = _open_mailer(cfg, smtp_factory)
    ok = failed = unsure = streak = 0
    stop_after = cfg["send"].get("max_consecutive_failures", 5)
    aborted = False
    try:
        for i, r in enumerate(todo):
            job.log.record_attempt(r.email, r.category)
            try:
                mailer.send(build_message(rendered[r.category], cfg["sender"], r.email))
            except _REJECTED as e:
                job.log.record_failed(r.email, r.category, e)
                failed += 1
                streak += 1
            except Exception as e:
                job.log.record_uncertain(r.email, r.category, e)
                unsure += 1
                streak += 1
            else:
                job.log.record_sent(r.email, r.category, hashes[r.category])
                ok += 1
                streak = 0
            if streak >= stop_after:
                aborted = True
                break
            if i + 1 < n:
                sleep(cfg["send"]["delay_seconds"])
    finally:
        mailer.__exit__(None, None, None)
    left = total - ok - unsure
    data = {"issue_id": job.issue["id"], "sent": ok, "failed": failed, "uncertain": unsure,
            "remaining": left, "aborted": aborted}
    lines = [f"[{job.issue['id']}] 발송 결과: 성공 {ok}, 실패 {failed}, 불확실 {unsure}, 남은 인원 {left}"]
    if aborted:
        lines.append(f"연속 {stop_after}번 문제가 생겨 중단했습니다. 메일 서버 상태를 확인하세요.")
    if unsure:
        lines.append(f"불확실 {unsure}명은 메일이 나갔는지 알 수 없습니다(응답 없이 끊김). 자동으로 다시 보내지 않습니다. "
                     "status로 명단을 확인해 대표님께 보고하세요.")
    if left:
        lines.append(f"남은 사람에게 이어서 보내려면: send --confirm {left}"
                     + (f" --limit {args.limit}" if args.limit else ""))
    _emit(args, data, lines)
    return 1 if (failed or unsure) else 0


def cmd_status(args, cfg, tables, **_):
    job = Job(cfg, args.issue, tables)
    entries = job.log.entries()
    sent = {e["email"]: e for e in entries if e["event"] == "sent"}
    last = job.log.last_events()
    failed = {em: e for em, e in last.items() if e["event"] == "failed" and em not in sent}
    unsure = [{"email": em, "category": last[em]["category"], "error": last[em].get("error", "보내는 중 중단됨")}
              for em in sorted(job.uncertain)]
    cats = [{"name": c, "sent": sum(1 for e in sent.values() if e["category"] == c), "remaining": job.count(c)}
            for c in job.issue["categories"]]
    tests = [e["at"] for e in entries if e["event"] == "test"]
    data = {"issue_id": job.issue["id"], "sent": len(sent), "remaining": len(job.targets),
            "failed": [{"email": e["email"], "category": e["category"], "error": e["error"]} for e in failed.values()],
            "uncertain": unsure, "categories": cats, "last_test": tests[-1] if tests else None,
            "last_sent": max((e["at"] for e in sent.values()), default=None)}
    lines = [f"[{job.issue['id']}] 발송 {len(sent)}명, 남은 인원 {len(job.targets)}명, 실패 {len(failed)}명, "
             f"불확실 {len(unsure)}명"]
    lines += [f"  {c['name']}: 발송 {c['sent']}, 남음 {c['remaining']}" for c in cats]
    lines += [f"  실패: {e['email']} ({e['category']}) — {e['error']}" for e in failed.values()]
    lines += [f"  불확실: {u['email']} ({u['category']}) — {u['error']}" for u in unsure]
    if unsure:
        lines.append("  ※ 불확실한 사람은 메일이 이미 갔을 수 있습니다. 대표님이 다시 보내라고 하면: "
                     f"send --confirm {len(job.targets) + len(unsure)} --retry-uncertain")
    lines.append("마지막 시험 발송: " + (data["last_test"] or "없음"))
    _emit(args, data, lines)
    return 0


def cmd_plan(args, cfg, tables, today, **_):
    today = today or datetime.date.today()
    if not os.path.exists(cfg["calendar"]):
        raise Stop(f"영업 달력 파일이 없습니다: {cfg['calendar']}")
    try:
        with open(cfg["calendar"], encoding="utf-8") as f:
            cal = json.load(f)
        assert isinstance(cal, list)
    except Exception as e:
        raise Stop(f"영업 달력을 읽을 수 없습니다: {e}")
    rows = read_rows(cfg, tables)
    due, late, upcoming, covered = [], [], [], set()
    ents = []
    for ent in cal:
        if not isinstance(ent, dict) or not isinstance(ent.get("issue_id"), str) \
                or not isinstance(ent.get("categories"), list):
            raise Stop("영업 달력 항목에는 issue_id(글자)와 categories(목록)가 있어야 합니다.")
        try:
            start = datetime.date.fromisoformat(ent["prepare_from"])
            until = datetime.date.fromisoformat(ent["send_until"]) if ent.get("send_until") else None
        except Exception:
            raise Stop(f"영업 달력의 날짜가 올바르지 않습니다: {ent['issue_id']}")
        ents.append((start, until, ent))
    ents.sort(key=lambda x: x[0])
    for idx, (start, until, ent) in enumerate(ents):
        covered.update(ent["categories"])
        # 마감: send_until이 없으면 다음 호의 준비 시작일, 마지막 호는 준비 시작 뒤 90일
        if until is None:
            until = ents[idx + 1][0] if idx + 1 < len(ents) else start + datetime.timedelta(days=90)
        path = os.path.join(cfg["issues_dir"], ent["issue_id"] + ".json")
        item = {k: ent.get(k) for k in ("issue_id", "period", "topic", "theme", "categories", "prepare_from", "send_from")}
        item["issue_file"] = path
        item["issue_file_exists"] = os.path.exists(path)
        if start > today:
            upcoming.append(item)
            continue
        log = SendLog(cfg["out_dir"], ent["issue_id"])
        item["sent"] = len(log.sent_emails())
        item["missing_categories"] = []
        if item["issue_file_exists"]:
            try:
                iss = load_issue(path)
                if iss["id"] != ent["issue_id"]:
                    item["problem"] = f"호 파일 안의 연도·VOL({iss['id']})이 파일 이름과 다릅니다"
                else:
                    targets, _ = select(rows, iss["categories"], log.sent_emails(), log.uncertain_emails())
                    item["remaining"] = len(targets)
                    item["missing_categories"] = [c for c in ent["categories"] if c not in iss["categories"]]
            except ERRORS as e:
                item["problem"] = str(e)
            done = item.get("remaining") == 0 and item["sent"] > 0 and not item["missing_categories"]
        else:
            done = item["sent"] > 0
        if done:
            continue
        if today >= until:
            late.append(item)
        else:
            due.append(item)
    uncovered = []
    for name, rws in rows.items():
        if name not in covered:
            ok, _ = select({name: rws}, [name], set())
            if ok:
                uncovered.append({"name": name, "count": len(ok)})
    data = {"today": today.isoformat(), "due": due, "late": late, "upcoming": upcoming,
            "uncovered_categories": uncovered}
    lines = [f"기준일 {today.isoformat()}"]
    if not due:
        lines.append("지금 준비할 호가 없습니다.")
    for d in due:
        lines.append(f"준비할 호: {d['issue_id']} ({d['period']}, {d['topic']}) → {', '.join(d['categories'] or [])}"
                     f" / 발송 예정 {d['send_from']}")
        if not d["issue_file_exists"]:
            lines.append(f"  ※ 보낼 디자인(호 파일이 없습니다): {d['issue_file']} — 대표님께 알려 주세요.")
        elif "problem" in d:
            lines.append(f"  ※ 호 파일 문제: {d['problem']}")
        else:
            lines.append(f"  남은 대상 {d['remaining']}명, 이미 발송 {d['sent']}명")
        if d["missing_categories"]:
            lines.append("  ※ 달력에는 있는데 호 파일에 빠진 카테고리: " + ", ".join(d["missing_categories"]))
    for d in late:
        lines.append(f"지난 호(제안하지 말 것): {d['issue_id']} ({d['period']}) — 시기가 지났습니다. "
                     f"이미 발송 {d['sent']}명" + (f", 미발송 {d['remaining']}명" if "remaining" in d else ""))
    for u in uncovered:
        lines.append(f"※ '{u['name']}' 카테고리({u['count']}명)는 영업 달력의 어느 호에도 없습니다 — 보낼 디자인이 없다고 대표님께 알려 주세요.")
    for u in upcoming:
        lines.append(f"예정: {u['issue_id']} ({u['period']}) 준비 시작 {u['prepare_from']}")
    _emit(args, data, lines)
    return 0


def main(argv=None, *, fetch=http_get, smtp_factory=smtplib.SMTP_SSL, tables=None, today=None, sleep=time.sleep):
    ap = argparse.ArgumentParser(prog="python -m newsletter", description="안전택 뉴스레터 발송 도구")
    ap.add_argument("--config", default=os.environ.get("NEWSLETTER_CONFIG", "config.json"), help="설정 파일 경로")
    ap.add_argument("--json", action="store_true", help="결과를 JSON으로 출력")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan", help="영업 달력에서 지금 준비할 호 확인")
    for name, hlp in (("build", "메일 만들기와 보고용 요약"), ("test", "시험 메일 발송"),
                      ("send", "실제 발송"), ("status", "발송 현황")):
        p = sub.add_parser(name, help=hlp)
        p.add_argument("issue", help="호 내용 파일 경로")
        if name == "send":
            p.add_argument("--confirm", type=int, required=True, help="대표에게 보고한 대상 인원수")
            p.add_argument("--limit", type=int, default=None, help="이번에 보낼 통수(나머지는 다음에 이어서)")
            p.add_argument("--retry-uncertain", action="store_true",
                           help="발송 여부가 불확실한 사람도 다시 보냄(대표가 지시했을 때만)")
    args = ap.parse_args(argv)
    handler = {"plan": cmd_plan, "build": cmd_build, "test": cmd_test, "send": cmd_send, "status": cmd_status}[args.cmd]
    try:
        cfg = load_config(args.config)
        return handler(args, cfg, fetch=fetch, tables=tables, smtp_factory=smtp_factory, sleep=sleep, today=today)
    except Stop as e:
        print(f"오류: {e}")
        return e.code
    except ERRORS as e:
        print(f"오류: {e}")
        return 2
