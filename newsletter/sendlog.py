"""호별 발송 기록. 한 줄에 사건 하나(JSON)."""
import json
import os
from datetime import datetime


class SendLog:
    def __init__(self, out_dir, issue_id):
        self.path = os.path.join(out_dir, "log", f"{issue_id}.jsonl")

    def _append(self, entry):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        entry["at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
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

    def record_test(self, hashes):
        self._append({"event": "test", "hashes": sorted(hashes)})

    def record_sent(self, email, category, hash):
        self._append({"event": "sent", "email": email.strip().lower(), "category": category, "hash": hash})

    def record_failed(self, email, category, error):
        self._append({"event": "failed", "email": email.strip().lower(), "category": category, "error": str(error)[:300]})

    def tested_hashes(self):
        return {h for e in self.entries() if e["event"] == "test" for h in e.get("hashes", [])}

    def sent_emails(self):
        return {e["email"] for e in self.entries() if e["event"] == "sent"}
