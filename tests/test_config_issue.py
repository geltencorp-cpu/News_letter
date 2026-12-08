import copy, pytest
from newsletter.config import load_config, ConfigError
from newsletter.issue import load_issue, IssueError


def test_load_issue_adds_id(env):
    iss = load_issue(str(env.issue_path))
    assert iss["id"] == "2027-vol01"
    assert iss["base_dir"] == str(env.issue_path.parent)


def _bad(env, **change):
    d = copy.deepcopy(env.issue); d.update(change); env.write_issue(d)
    return str(env.issue_path)


def test_issue_requires_four_cards(env):
    with pytest.raises(IssueError, match="카드"):
        load_issue(_bad(env, cards=env.issue["cards"][:3]))


def test_issue_rejects_unknown_theme(env):
    with pytest.raises(IssueError, match="theme"):
        load_issue(_bad(env, theme="fall"))


def test_issue_accepts_custom_theme_colors(env):
    assert load_issue(_bad(env, theme={"bg": "#123456"}))["theme"] == {"bg": "#123456"}


def test_issue_rejects_bad_theme_color(env):
    with pytest.raises(IssueError, match="색"):
        load_issue(_bad(env, theme={"bg": "red; x"}))


def test_issue_rejects_note_for_untargeted_category(env):
    with pytest.raises(IssueError, match="어르신과"):
        load_issue(_bad(env, category_notes={"어르신과": "x"}))


def test_issue_rejects_fixed_fields(env):
    with pytest.raises(IssueError, match="바꿀 수 없는"):
        load_issue(_bad(env, stats=[]))


def test_issue_requires_categories(env):
    with pytest.raises(IssueError, match="categories"):
        load_issue(_bad(env, categories=[]))


def test_issue_channel_defaults_to_auto(env):
    d = copy.deepcopy(env.issue); del d["channel"]; env.write_issue(d)
    assert load_issue(str(env.issue_path))["channel"] == {"youtube": "auto", "blog": "auto"}


def test_issue_rejects_non_http_links(env):
    d = copy.deepcopy(env.issue); d["hero"]["blog_url"] = "javascript:alert(1)"; env.write_issue(d)
    with pytest.raises(IssueError, match="주소"):
        load_issue(str(env.issue_path))


def test_config_defaults(env):
    c = load_config(str(env.config_path))
    assert c["send"]["max_per_run"] == 100 and c["send"]["ad_prefix"] is True
    assert c["send"]["delay_seconds"] == 0
    assert "어린이 안전교육" in c["program"]["tags"] and c["send"]["daily_limit"] == 30


def test_config_requires_three_stats(env):
    d = copy.deepcopy(env.config); d["stats"] = d["stats"][:2]; env.write_config(d)
    with pytest.raises(ConfigError, match="stats"):
        load_config(str(env.config_path))


def test_config_missing_file_message(tmp_path):
    with pytest.raises(ConfigError, match="config.example.json"):
        load_config(str(tmp_path / "nope.json"))


def test_config_password_from_env(env, monkeypatch):
    d = copy.deepcopy(env.config); d["sender"]["password"] = ""; env.write_config(d)
    monkeypatch.setenv("NEWSLETTER_SMTP_PASSWORD", "secret")
    assert load_config(str(env.config_path))["sender"]["password"] == "secret"
