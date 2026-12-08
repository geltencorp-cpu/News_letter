"""호별 발송 기록. 한 줄에 사건 하나(JSON)."""
import contextlib
import fcntl
import json
import os
from datetime import datetime


class SendLog:
    def __init__(self, out_dir, issue_id):
        self.path = os.path.join(out_dir, "log", f"{issue_id}.jsonl")

    def _append(self, entry):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        entry["at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        needs_newline = False
        if os.path.exists(self.path) and os.path.getsize(self.path) > 0:
            with open(self.path, "rb") as f:
                f.seek(-1, os.SEEK_END)
                needs_newline = f.read(1) != b"\n"
        with open(self.path, "a", encoding="utf-8") as f:
            # 앞 줄이 쓰다가 끊겼으면 줄을 바꿔 이번 기록이 그 조각에 붙지 않게 한다
            f.write(("\n" if needs_newline else "") + json.dumps(entry, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())

    def entries(self):
        if not os.path.exists(self.path):
            return []
        out = []
        with open(self.path, encoding="utf-8") as f:
            for line in f:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue  # 쓰다가 끊긴 줄은 무시
                if isinstance(d, dict) and "event" in d:
                    out.append(d)
        return out

    @contextlib.contextmanager
    def lock(self):
        """같은 호를 두 군데서 동시에 보내지 못하게 한다. 이미 잠겨 있으면 RuntimeError."""
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        f = open(self.path[:-len(".jsonl")] + ".lock", "w")
        try:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise RuntimeError("locked")
            yield
        finally:
            f.close()

    def sent_on(self, day):
        """그 날짜(YYYY-MM-DD)에 발송이 기록된 통수."""
        return sum(1 for e in self.entries() if e["event"] == "sent" and str(e.get("at", "")).startswith(day))

    def record_test(self, hashes, targets):
        self._append({"event": "test", "hashes": sorted(hashes), "targets": sorted(targets)})

    def record_attempt(self, email, category):
        self._append({"event": "attempt", "email": email.strip().lower(), "category": category})

    def record_sent(self, email, category, hash):
        self._append({"event": "sent", "email": email.strip().lower(), "category": category, "hash": hash})

    def record_failed(self, email, category, error):
        self._append({"event": "failed", "email": email.strip().lower(), "category": category, "error": str(error)[:300]})

    def record_uncertain(self, email, category, error):
        self._append({"event": "uncertain", "email": email.strip().lower(), "category": category, "error": str(error)[:300]})

    def last_test(self):
        tests = [e for e in self.entries() if e["event"] == "test"]
        return tests[-1] if tests else None

    def sent_emails(self):
        return {e["email"] for e in self.entries() if e["event"] == "sent"}

    def last_events(self):
        """주소별 마지막 사건."""
        last = {}
        for e in self.entries():
            if "email" in e:
                last[e["email"]] = e
        return last

    def uncertain_emails(self):
        """보냈는지 알 수 없는 주소: 보내기 시작만 기록됐거나, 서버 응답 없이 끊긴 경우."""
        sent = self.sent_emails()
        return {em for em, e in self.last_events().items()
                if e["event"] in ("attempt", "uncertain") and em not in sent}
