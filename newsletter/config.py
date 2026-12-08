"""설정 파일 읽기와 검증."""
import copy
import json
import os


class ConfigError(Exception):
    pass


DEFAULTS = {
    "stats_title": "안전택 교육 실적",
    "approvers": [],
    "send": {"max_per_run": 100, "delay_seconds": 3, "ad_prefix": True, "daily_limit": 30},
    "out_dir": "out",
    "calendar": "calendar.json",
    "issues_dir": "issues",
    "program": {
        "tags": ["어린이 안전교육", "교통안전", "소방안전", "생활안전", "어르신 안전교육", "맞춤형 안전교육",
                 "찾아가는 안전교육", "강사 파견형 안전교육", "VR안전교육", "예산 절감형 안전교육",
                 "행안부", "40대안전교육", "로보카 폴리 안전교육"],
    },
}

_REQUIRED = {
    "company": ["name", "tel", "email", "address"],
    "links": ["proposal", "blog", "youtube"],
    "sender": ["address", "name", "smtp_host", "smtp_port"],
    "recipients": ["source"],
}


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path):
    if not os.path.exists(path):
        raise ConfigError(f"설정 파일이 없습니다: {path} (config.example.json을 복사해 만드세요)")
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
    except (ValueError, OSError) as e:
        raise ConfigError(f"설정 파일을 읽을 수 없습니다: {path} ({e})")
    if not isinstance(raw, dict):
        raise ConfigError("설정 파일의 최상위는 객체여야 합니다")
    cfg = _merge(DEFAULTS, raw)
    for section, keys in _REQUIRED.items():
        if not isinstance(cfg.get(section), dict):
            raise ConfigError(f"설정에 {section} 항목이 없습니다")
        for k in keys:
            if cfg[section].get(k) in (None, ""):
                raise ConfigError(f"설정에 {section}.{k} 값이 없습니다")
    stats = cfg.get("stats")
    if not isinstance(stats, list) or len(stats) != 3:
        raise ConfigError("설정의 stats는 정확히 3개여야 합니다")
    tags = cfg["program"].get("tags")
    if not isinstance(tags, list) or not tags or not all(isinstance(t, str) and t.strip() for t in tags):
        raise ConfigError("설정의 program.tags(해시태그 목록)가 비어 있습니다")
    for k in ("max_per_run", "daily_limit"):
        n = cfg["send"].get(k)
        if not isinstance(n, int) or isinstance(n, bool) or n < 0:
            raise ConfigError(f"설정의 send.{k}는 0 이상의 숫자여야 합니다")
    if not cfg.get("test_recipients"):
        raise ConfigError("설정에 test_recipients(시험 메일 받을 주소)가 없습니다")
    src = cfg["recipients"]["source"]
    if src not in ("sheets", "csv"):
        raise ConfigError("recipients.source는 sheets 또는 csv여야 합니다")
    need = ["spreadsheet_id", "token_file"] if src == "sheets" else ["csv_dir"]
    for k in need:
        if not cfg["recipients"].get(k):
            raise ConfigError(f"설정에 recipients.{k} 값이 없습니다")
    base = os.path.dirname(os.path.abspath(path))
    cfg["base_dir"] = base
    for k in ("out_dir", "calendar", "issues_dir"):
        cfg[k] = os.path.join(base, os.path.expanduser(cfg[k]))
    for k in ("csv_dir", "token_file"):
        if cfg["recipients"].get(k):
            cfg["recipients"][k] = os.path.join(base, os.path.expanduser(cfg["recipients"][k]))
    if not cfg["sender"].get("password"):
        cfg["sender"]["password"] = os.environ.get("NEWSLETTER_SMTP_PASSWORD", "")
    return cfg
