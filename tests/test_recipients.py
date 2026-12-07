import json, pytest
from newsletter.recipients import read_rows, select, RecipientError
from newsletter import sheets
from tests.conftest import base_config


def rows(tmp_path):
    return read_rows(base_config(tmp_path))


def test_read_rows_skips_non_addressbook_tabs(tmp_path):
    assert set(rows(tmp_path)) == {"안전과", "교통·도로과"}


def test_select_only_requested_categories(tmp_path):
    ok, ex = select(rows(tmp_path), ["안전과"], set())
    assert [r.email for r in ok] == ["hong@example.kr", "kim@example.kr"]
    assert all(r.category == "안전과" for r in ok)


def test_unknown_category_raises(tmp_path):
    with pytest.raises(RecipientError) as e:
        select(rows(tmp_path), ["없는과"], set())
    assert "없는과" in str(e.value) and "안전과" in str(e.value)


def test_excluded_reasons(tmp_path):
    _, ex = select(rows(tmp_path), ["안전과"], set())
    assert sorted(x.reason for x in ex) == ["수신거부", "주소 없음", "주소 형식 오류"]


@pytest.mark.parametrize("v", ["거부", " 거부 ", "수신거부", "수신 거부"])
def test_excludes_refused_variants(v):
    data = {"가": [{"이름": "a", "이메일": "a@example.kr", "수신동의": v}]}
    ok, ex = select(data, ["가"], set())
    assert not ok and ex[0].reason == "수신거부"


def test_excludes_already_sent_case_insensitive(tmp_path):
    ok, ex = select(rows(tmp_path), ["안전과"], {"HONG@example.kr"})
    assert [r.email for r in ok] == ["kim@example.kr"]
    assert "이미 발송" in [x.reason for x in ex]


def test_duplicate_across_tabs_sent_once(tmp_path):
    ok, ex = select(rows(tmp_path), ["안전과", "교통·도로과"], set())
    emails = [r.email for r in ok]
    assert emails.count("hong@example.kr") == 1
    assert next(r for r in ok if r.email == "hong@example.kr").category == "안전과"
    assert [x.category for x in ex if x.reason == "중복"] == ["교통·도로과"]


def test_first_address_when_cell_has_two(tmp_path):
    ok, _ = select(rows(tmp_path), ["교통·도로과"], set())
    assert "two@example.kr" in [r.email for r in ok] and "other@example.kr" not in [r.email for r in ok]


def test_needs_check_carried(tmp_path):
    ok, _ = select(rows(tmp_path), ["안전과"], set())
    assert next(r for r in ok if r.email == "kim@example.kr").needs_check == "번호 확인"


def test_rejects_header_injection_in_address():
    data = {"가": [{"이름": "a", "이메일": "a@example.kr\nBcc: x@example.kr", "수신동의": ""}]}
    ok, ex = select(data, ["가"], set())
    assert all("\n" not in r.email for r in ok)


def _token(tmp_path):
    p = tmp_path / "token.json"
    p.write_text(json.dumps({"client_id": "c", "client_secret": "s", "refresh_token": "r"}))
    return str(p)


def test_sheets_read_tabs_maps_header_to_keys(tmp_path):
    calls = []

    def post(url, data):
        calls.append(("post", url, data)); return {"access_token": "AT"}

    def get(url, token):
        calls.append(("get", url, token))
        if "fields=sheets.properties.title" in url:
            return {"sheets": [{"properties": {"title": "안전과"}}, {"properties": {"title": "메모"}}]}
        return {"valueRanges": [{"values": [["이름", "이메일", "수신동의"], ["가", "a@example.kr"], []]},
                                {"values": [["메모"], ["x"]]}]}
    out = sheets.read_tabs("SID", _token(tmp_path), post=post, get=get)
    assert out == {"안전과": [{"이름": "가", "이메일": "a@example.kr", "수신동의": ""}], "메모": [{"메모": "x"}]}
    assert calls[0][2]["grant_type"] == "refresh_token" and calls[1][2] == "AT"


def test_sheets_auth_failure_message(tmp_path):
    def post(url, data):
        raise OSError("401")
    with pytest.raises(RecipientError, match="구글 인증"):
        sheets.read_tabs("SID", _token(tmp_path), post=post, get=None)


def test_sheets_token_file_missing(tmp_path):
    with pytest.raises(RecipientError, match="인증 파일"):
        sheets.read_tabs("SID", str(tmp_path / "none.json"))


def test_sheets_token_file_wrong_shape(tmp_path):
    p = tmp_path / "t.json"; p.write_text('{"type": "service_account"}')
    with pytest.raises(RecipientError, match="refresh_token"):
        sheets.read_tabs("SID", str(p))


# ---- 검토에서 나온 문제들 ----
H = {"이름": "a", "수신동의": "", "확인 필요": ""}


def test_refusal_applies_to_address_across_tabs():
    data = {"가": [dict(H, 이메일="lee@example.kr", 수신동의="거부")],
            "나": [dict(H, 이메일="LEE@example.kr"), dict(H, 이메일="ok@example.kr")],
            "다": [dict(H, 이메일="x@example.kr", 수신동의="거부")]}
    ok, ex = select(data, ["나"], set())
    assert [r.email for r in ok] == ["ok@example.kr"]
    assert [x.reason for x in ex] == ["수신거부"]


@pytest.mark.parametrize("v", ["거절", "X", "n", "미동의", "NO", "보내지 마세요"])
def test_other_refusal_wordings_are_not_sent(v):
    ok, ex = select({"가": [dict(H, 이메일="a@example.kr", 수신동의=v)]}, ["가"], set())
    assert not ok and ex[0].reason in ("수신거부", "수신동의 값 확인 필요")


@pytest.mark.parametrize("v", ["", "동의", "O", "수신 동의", "Y"])
def test_blank_or_consent_is_sent(v):
    ok, _ = select({"가": [dict(H, 이메일="a@example.kr", 수신동의=v)]}, ["가"], set())
    assert len(ok) == 1


def test_header_with_space_is_recognised():
    ok, ex = select({"가": [{"이름": "a", "이메일": "a@example.kr", "수신 동의": "거부"}]}, ["가"], set())
    assert not ok and ex[0].reason == "수신거부"


def test_missing_consent_column_is_error():
    with pytest.raises(RecipientError, match="수신동의"):
        select({"가": [{"이름": "a", "이메일": "a@example.kr"}]}, ["가"], set())


def test_uncertain_addresses_excluded():
    ok, ex = select({"가": [dict(H, 이메일="a@example.kr")]}, ["가"], set(), uncertain={"A@example.kr"})
    assert not ok and ex[0].reason == "발송 여부 불확실"


def test_two_addresses_in_cell_flagged():
    ok, _ = select({"가": [dict(H, 이메일="a@example.kr, b@example.kr")]}, ["가"], set())
    assert "주소가 2개" in ok[0].needs_check
