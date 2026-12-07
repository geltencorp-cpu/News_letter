# 안전택 뉴스레터 자동 발송 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 헤르메스가 서버 PC(우분투)에서 명령 다섯 개로 뉴스레터를 만들고, 보고하고, 시험 발송하고, 카테고리별로 발송할 수 있는 파이썬 도구를 만든다.

**Architecture:** `newsletter` 파이썬 패키지 하나. 호 내용 파일(JSON)과 설정(JSON)을 읽어 메일용 HTML을 만들고, 구글 시트에서 수신자를 읽어 네이버 SMTP로 한 명씩 보낸다. 발송 기록은 호별 JSONL 파일에 쌓아 시험 발송 선행·중복 방지·이어 보내기를 강제한다. 네트워크와 SMTP는 함수 인자로 주입해 시험에서 가짜로 바꾼다.

**Tech Stack:** Python 3.10+, 표준 라이브러리(json, smtplib, email, urllib, xml.etree, argparse, hashlib), Pillow(사진 크기 줄이기), pytest. 미리보기 그림은 Playwright가 설치돼 있을 때만 만든다.

**Spec:** `docs/superpowers/specs/2026-12-07-newsletter-automation-design.md`

## Global Constraints

- 추가 설치는 Pillow와 pytest뿐이다. 그 밖의 서드파티 패키지를 쓰지 않는다.
- 비밀번호, 실제 설정(`config.json`), 주소록 내용, `out/`은 저장소에 올리지 않는다(`.gitignore`).
- 시험 코드와 예시 파일에 실제 사람의 이름·메일 주소를 쓰지 않는다. `example.com`/`example.kr` 주소만 쓴다.
- 메일 HTML은 표(table)와 줄 안 스타일만 쓴다. `<style>` 블록의 규칙에 의존하지 않고, 호버·웹폰트·절대 위치를 쓰지 않는다. 최대 폭 720px.
- 글꼴: `'Malgun Gothic','맑은 고딕','Apple SD Gothic Neo',sans-serif`.
- 사진은 `cid:`로 메일에 담는다. 가로 1280px 이하 JPEG, 메일 전체 3MB 이하.
- 제안서 주소: `https://geltencorp-cpu.github.io/SFT/`, 요청 양식: `#proposal-request`.
- 꼬리표: `utm_source=newsletter&utm_medium=email&utm_campaign=<연도>-vol<두 자리>&utm_content=<카테고리>`.
- 호 구분값(issue id): `f"{year}-vol{vol:02d}"`.
- 사용자에게 보이는 모든 출력과 오류 문구는 한국어.
- 가져오기 실패 시 내용을 지어내지 않고 오류로 멈춘다.

## Review Focus

1. 수신자 주소 칸에 주소가 두 개 들어 있거나 앞뒤 공백·대문자가 섞인 경우: 첫 주소를 소문자로 정리해 한 번만 보낸다.
2. 발송 도중 SMTP가 끊긴 경우: 이미 나간 사람은 기록에 남고, 다시 `send` 하면 나머지에게만 간다.
3. 호 파일에 시트에 없는 카테고리 이름이 적힌 경우: 조용히 0명 처리하지 않고 오류로 알린다.
4. 사진 파일이 없거나 너무 커서 3MB를 넘는 경우: `build`가 어느 사진인지 말하며 멈춘다.
5. 제목·멘트·카드 문구에 `<`, `&`, 따옴표가 들어간 경우: HTML이 깨지지 않게 이스케이프된다.

## 계획 작성 뒤 바뀐 것 (설계서 5.10)

- `recipients.categories` 설정은 없다. `read_rows`는 시트의 모든 탭을 읽고 열 제목에 `이름`과 `이메일`이 없는 탭은 건너뛴다. `sheets.read_tabs`는 탭 목록을 먼저 조회한다.
- 호 파일의 `theme`은 `"winter"|"spring"|"summer"|"autumn"` 또는 `{"bg","accent","band","deco"?}` 색 객체다.
- 설정에 `approvers: [str]`를 둔다. `build` 요약 끝에 "승인 가능: …"을 출력한다.
- `plan`은 추가로 (1) `prepare_from`이 지났는데 `issues/<issue_id>.json`이 없는 달력 항목, (2) 사람이 1명 이상 있는데 달력의 어느 항목 `categories`에도 없는 카테고리를 알린다. 시험: `test_plan_reports_missing_issue_file`, `test_plan_reports_uncovered_category`.

---

## File Structure

```
newsletter/__init__.py
newsletter/__main__.py      python -m newsletter 진입점
newsletter/config.py        설정 읽기·검증
newsletter/issue.py         호 파일 읽기·검증
newsletter/feeds.py         유튜브·블로그 최신 글
newsletter/images.py        사진 읽기·크기 줄이기
newsletter/render.py        HTML·글자 본문 만들기
newsletter/recipients.py    수신자 고르기·제외 사유
newsletter/sheets.py        구글 시트 API / CSV 폴더 읽기
newsletter/sendlog.py       호별 발송 기록
newsletter/mailer.py        메일 조립·SMTP 발송
newsletter/cli.py           명령 다섯 개
templates/email.html        메일 틀
templates/themes.json       테마 4종 색
templates/assets/           로고, 계절 장식 그림
issues/2027-vol01.json      예시 호
calendar.json               영업 달력 초안
config.example.json
docs/hermes-guide.md
tests/
```

---

### Task 1: 설정과 호 파일

**Files:**
- Create: `newsletter/__init__.py`, `newsletter/config.py`, `newsletter/issue.py`, `config.example.json`, `issues/2027-vol01.json`, `.gitignore`, `requirements.txt`
- Test: `tests/test_config_issue.py`

**Interfaces:**
- Produces:
  - `class ConfigError(Exception)`, `class IssueError(Exception)`
  - `load_config(path: str) -> dict` — 키: `company{name,tel,email,address}`, `stats[{value,unit,label}]`(정확히 3개), `links{proposal,blog,youtube}`, `sender{address,name,smtp_host,smtp_port,password}`, `test_recipients[str]`, `recipients{source:"sheets"|"csv", spreadsheet_id, token_file, csv_dir, categories[str]}`, `send{max_per_run:100, delay_seconds:3, ad_prefix:true}`, `out_dir:"out"`
  - `load_issue(path: str) -> dict` — 키: `year:int`, `vol:int`, `period:str`, `theme:"winter"|"spring"|"summer"|"autumn"`, `subject:str`, `hero{title,subtitle,description,image,caption,blog_url}`, `cards[4]{image,tag,title,description,url?}`, `cta_banner:str`, `categories[str]`, `category_notes{카테고리:문장}`(선택), `channel{youtube:"auto"|{title,url,image}, blog:"auto"|{...}}`(기본 auto). 반환값에 `id`(issue id)와 `base_dir`(호 파일이 있는 폴더, 사진 상대 경로 기준)를 더한다.

- [ ] **Step 1: 실패하는 시험 작성** — `tests/test_config_issue.py`
  - `test_load_issue_adds_id`: `year=2027, vol=1` → `issue["id"] == "2027-vol01"`
  - `test_issue_requires_four_cards`: 카드 3장 → `IssueError`, 메시지에 "카드" 포함
  - `test_issue_rejects_unknown_theme`: `theme="fall"` → `IssueError`
  - `test_issue_rejects_note_for_untargeted_category`: `category_notes`에 `categories`에 없는 이름 → `IssueError`
  - `test_issue_ignores_fixed_fields`: 호 파일에 `stats`나 `company`가 있으면 → `IssueError`("호 파일에서 바꿀 수 없는 항목")
  - `test_config_defaults`: `send` 생략 → `max_per_run == 100`, `ad_prefix is True`
  - `test_config_requires_three_stats`: 2개 → `ConfigError`
- [ ] **Step 2: 실패 확인** — `pytest tests/test_config_issue.py -q` → 모듈 없음으로 실패
- [ ] **Step 3: 구현.** `config.example.json`은 `example.com` 주소와 빈 비밀번호로, `stats`는 `261회/교육 진행`, `15,150명/참여 인원`, `228곳/방문 기관`, 전화 `031-489-4349`. `issues/2027-vol01.json`은 피그마 1~2월호 문구(제목 "2027년 첫 안전교육, 현장으로 직접 찾아갑니다", 부제 "1~2월 안전택 소식", 설명 "지자체 맞춤형 '찾아가는 안전교육'으로 해답을 드립니다", 캡션 "반포서래어린이집 VR교통안전교육", 띠 문구 "2027 교육 상담 접수 중", 카드 4장은 피그마 그대로)로 채운다. 예시 사진은 `issues/assets/`의 자리표시 그림을 가리킨다.
- [ ] **Step 4: 통과 확인** — `pytest tests/test_config_issue.py -q`
- [ ] **Step 5: 커밋**

### Task 2: 유튜브·블로그 최신 글

**Files:**
- Create: `newsletter/feeds.py`, `tests/fixtures/youtube.xml`, `tests/fixtures/naver.xml`
- Test: `tests/test_feeds.py`

**Interfaces:**
- Produces:
  - `class FeedError(Exception)`
  - `Fetch = Callable[[str], bytes]`; `http_get(url: str) -> bytes`(urllib, 10초, 브라우저 User-Agent)
  - `latest_youtube(channel_url: str, fetch: Fetch = http_get) -> dict` → `{"title","url","image"}`. 채널 페이지에서 `UC…` 채널 ID를 찾고(`SFT/update_site.py`의 `resolve_channel_id` 정규식 참고), `feeds/videos.xml?playlist_id=UU…` → `?channel_id=…` 순으로 시도. 그림은 `https://i.ytimg.com/vi/<id>/hqdefault.jpg`.
  - `latest_blog(blog_url: str, fetch: Fetch = http_get) -> dict` → 같은 모양. `https://rss.blog.naver.com/<id>.xml`의 첫 글. 그림은 글 설명의 첫 `<img>`, 없으면 `image`는 `None`.
  - `resolve_channel(issue: dict, config: dict, fetch: Fetch = http_get) -> dict` → `{"youtube":{…},"blog":{…}}`, 호 파일에 지정돼 있으면 그것을 쓴다.

- [ ] **Step 1: 시험 작성** (가짜 `fetch`는 주소→바이트 사전)
  - `test_latest_youtube_picks_first_entry`: 견본에서 첫 영상 제목·`watch?v=` 주소·`hqdefault.jpg`
  - `test_youtube_falls_back_to_channel_feed`: 재생목록 피드가 예외 → 채널 피드 사용
  - `test_latest_blog_title_link_image`
  - `test_blog_without_image_returns_none`
  - `test_fetch_failure_raises_feed_error`: 모든 주소 실패 → `FeedError`, 메시지에 "유튜브" 포함
  - `test_resolve_channel_prefers_issue_override`
- [ ] **Step 2–5:** 실패 확인 → 구현 → `pytest tests/test_feeds.py -q` → 커밋

### Task 3: 사진과 메일 틀

**Files:**
- Create: `newsletter/images.py`, `newsletter/render.py`, `templates/email.html`, `templates/themes.json`, `templates/assets/*`
- Test: `tests/test_render.py`

**Interfaces:**
- Consumes: Task 1의 `load_issue`/`load_config` 결과, Task 2의 `resolve_channel` 결과, `Fetch`
- Produces:
  - `class ImageError(Exception)`
  - `load_image(src: str, base_dir: str, fetch: Fetch, max_width: int = 1280) -> bytes` — 경로 또는 http 주소. JPEG(품질 82)로 반환.
  - `@dataclass Rendered: subject: str; html: str; text: str; images: dict[str, bytes]`(키는 cid) `; category: str | None`
  - `render(issue: dict, config: dict, channel: dict, category: str | None, fetch: Fetch = http_get) -> Rendered`
  - `proposal_url(config: dict, issue: dict, category: str | None, anchor: str = "") -> str`
  - `content_hash(rendered: Rendered) -> str` — subject·html·text·사진 바이트의 sha256 앞 16자
  - `MAX_BYTES = 3_000_000`

- [ ] **Step 1: 피그마에서 값 가져오기.** 파일 키 `g5egeOhJeuWuf6CeER4ggm`, 노드 `2:25`(1~2월), `2:132`(4월), `2:239`(7~8월), `2:346`(9~10월), 컴포넌트 `2:2`. 테마별 표지 배경색·포인트 색·컬러 띠 색을 `templates/themes.json`에, 교육 프로그램 영역과 푸터 문구를 틀에 옮긴다. 계절 장식은 테마별 그림 한 장(`templates/assets/deco-<theme>.png`)으로 만든다.
- [ ] **Step 2: 시험 작성**
  - `test_proposal_url_has_utm`: 카테고리 `안전과`, 호 `2027-vol01` → 주소에 `utm_source=newsletter`, `utm_medium=email`, `utm_campaign=2027-vol01`, `utm_content=`+URL 인코딩된 `안전과`
  - `test_proposal_url_anchor_after_query`: `anchor="proposal-request"` → `…?utm…#proposal-request`
  - `test_render_has_three_proposal_links`: html에서 제안서 주소로 가는 `<a` 가 정확히 3개, 그중 하나는 `#proposal-request`
  - `test_hero_button_label`: html에 "우리 기관 맞춤 제안서 보기", "맞춤 제안서 받기" 포함, "블로그에서 자세히 보기" 없음
  - `test_category_note_shown_only_for_that_category`
  - `test_subject_ad_prefix`: `ad_prefix=True` → 제목이 `(광고) `로 시작, `False` → 그대로
  - `test_escapes_html_in_text`: 제목 `A<B & "C"` → html에 `A&lt;B &amp; &quot;C&quot;`
  - `test_fixed_fields_from_config`: 실적 숫자·전화가 설정값으로 들어감
  - `test_images_are_cid`: html의 모든 `<img src=` 가 `cid:`로 시작하고 `images`에 같은 키가 있음(표지 1, 카드 4, 채널 2, 로고·장식)
  - `test_no_style_block_dependence`: html에 `position:absolute`, `:hover`, `@font-face` 없음
  - `test_unsubscribe_mailto`: `mailto:<보내는 주소>?subject=` + 인코딩된 "수신거부"
  - `test_text_part_has_proposal_link_and_unsubscribe`
  - `test_too_large_raises`: 합계가 `MAX_BYTES` 초과 → `ImageError`, 메시지에 가장 큰 사진 이름
  - `test_missing_image_names_file`: 없는 경로 → `ImageError`, 메시지에 경로
  - `test_content_hash_changes_with_text`
- [ ] **Step 3: 실패 확인**
- [ ] **Step 4: 구현.** 틀은 `{{이름}}` 자리표시를 이스케이프해 채우는 단순 치환. 구성 순서: 상단바 → (카테고리 멘트) → 표지 → 교육카드 2×2 → 채널 카드 2장 → 교육 프로그램 → 신청 안내 띠(전화 + 제안서 버튼) → 푸터(발신자 정보, 수신거부) → 컬러 띠. 블로그 글 링크는 표지 사진과 캡션에 건다.
- [ ] **Step 5: 통과 확인** — `pytest tests/test_render.py -q`
- [ ] **Step 6: 눈으로 확인.** 예시 호를 렌더해 Playwright로 폭 720·폭 375 화면을 찍어 피그마 화면과 비교하고, 어긋난 곳을 고친다.
- [ ] **Step 7: 커밋**

### Task 4: 수신자

**Files:**
- Create: `newsletter/recipients.py`, `newsletter/sheets.py`, `tests/fixtures/csv/*.csv`
- Test: `tests/test_recipients.py`

**Interfaces:**
- Produces:
  - `class RecipientError(Exception)`
  - `@dataclass Recipient: email: str; name: str; org: str; category: str; needs_check: str`
  - `@dataclass Excluded: email: str; name: str; category: str; reason: str` — reason은 `"주소 없음" | "주소 형식 오류" | "수신거부" | "이미 발송" | "중복"`
  - `read_rows(config: dict, fetch_json=None) -> dict[str, list[dict]]` — 카테고리 → 줄 목록(열 제목이 키). `source="csv"`면 `csv_dir/<카테고리>.csv`, `"sheets"`면 구글 시트 API.
  - `select(rows: dict[str, list[dict]], categories: list[str], already_sent: set[str]) -> tuple[list[Recipient], list[Excluded]]`
  - `sheets.read_tabs(spreadsheet_id: str, token_file: str, tabs: list[str], post=None, get=None) -> dict[str, list[dict]]` — `token_file`은 `client_id`, `client_secret`, `refresh_token`이 든 JSON. `https://oauth2.googleapis.com/token`으로 접근 토큰을 받고 `values:batchGet`으로 읽는다.

- [ ] **Step 1: 시험 작성**
  - `test_select_only_requested_categories`
  - `test_unknown_category_raises`: 시트에 없는 이름 → `RecipientError`, 메시지에 그 이름과 실제 탭 목록
  - `test_excludes_blank_and_malformed`
  - `test_excludes_refused`: `수신동의` 칸이 `거부`, ` 거부 `, `수신거부` → 제외
  - `test_excludes_already_sent_case_insensitive`
  - `test_duplicate_across_tabs_sent_once`: 먼저 나온 카테고리에 남고 뒤쪽은 `"중복"`
  - `test_first_address_when_cell_has_two`: `"A@Example.kr, b@example.kr"` → `a@example.kr`
  - `test_needs_check_carried`: `확인 필요` 칸 내용이 `needs_check`에
  - `test_sheets_read_tabs_maps_header_to_keys`: 가짜 `post`/`get`으로 탭 2개
  - `test_sheets_auth_failure_message`: 토큰 요청 실패 → `RecipientError`, "구글 인증" 포함
- [ ] **Step 2–5:** 실패 확인 → 구현 → `pytest tests/test_recipients.py -q` → 커밋

### Task 5: 발송 기록과 메일 보내기

**Files:**
- Create: `newsletter/sendlog.py`, `newsletter/mailer.py`
- Test: `tests/test_sendlog_mailer.py`

**Interfaces:**
- Consumes: `Rendered`, `content_hash`
- Produces:
  - `class SendLog(out_dir: str, issue_id: str)` — 파일 `out/log/<issue_id>.jsonl`, 한 줄에 한 사건.
    - `record_test(hashes: list[str]) -> None`
    - `tested_hashes() -> set[str]`
    - `record_sent(email: str, category: str, hash: str) -> None`
    - `record_failed(email: str, category: str, error: str) -> None`
    - `sent_emails() -> set[str]`
    - `entries() -> list[dict]`
  - `build_message(rendered: Rendered, sender: dict, to: str) -> email.message.EmailMessage` — `multipart/related` 안에 `alternative`(text, html)와 cid 사진. `From`은 `formataddr((name, address))`, `Reply-To`는 보내는 주소, `List-Unsubscribe: <mailto:…?subject=수신거부>`.
  - `class Mailer(sender: dict, smtp_factory=smtplib.SMTP_SSL)` — `with Mailer(...) as m: m.send(msg)`

- [ ] **Step 1: 시험 작성**
  - `test_log_roundtrip`: 기록 후 새 객체로 다시 읽어도 `sent_emails`·`tested_hashes` 유지
  - `test_failed_is_not_sent`
  - `test_log_emails_lowercased`
  - `test_message_structure`: html·text 파트와 cid 사진 수, `Content-ID`가 html의 cid와 일치
  - `test_message_single_recipient`: `To`에 한 명, `Cc`/`Bcc` 없음
  - `test_from_display_name_korean`: 한글 이름이 깨지지 않고 복원됨
  - `test_mailer_logs_in_and_sends`: 가짜 SMTP가 `login`·`send_message` 호출 받음
- [ ] **Step 2–5:** 실패 확인 → 구현 → `pytest tests/test_sendlog_mailer.py -q` → 커밋

### Task 6: 명령 다섯 개

**Files:**
- Create: `newsletter/cli.py`, `newsletter/__main__.py`, `calendar.json`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: 앞선 모든 Task
- Produces: `main(argv: list[str], *, fetch=http_get, smtp_factory=smtplib.SMTP_SSL, read_rows=read_rows, today: date | None = None, sleep=time.sleep) -> int`
  - 공통 옵션 `--config`(기본 `config.json`), `--json`
  - `build <호 파일>`: 카테고리별 `Rendered`를 만들어 `out/<issue_id>/<카테고리>.html` 저장, Playwright가 있으면 `preview.png`. 요약 출력: 제목, 표지 문구, 카드 4장 제목, 유튜브·블로그 글 제목, 카테고리별 대상 인원과 멘트, 제외 인원(사유별), `확인 필요` 경고, 합계.
  - `test <호 파일>`: 서로 다른 완성본(멘트가 같은 카테고리는 한 벌로 묶음)을 `test_recipients` 각각에게, 제목 앞 `[시험] `. 성공하면 모든 카테고리 완성본의 해시를 `record_test`.
  - `send <호 파일> --confirm N`: 아래 순서로 검사하고 하나라도 어긋나면 아무것도 보내지 않고 종료 코드 2.
    1. 대상 카테고리 모든 완성본의 해시가 `tested_hashes()`에 있다 → 없으면 "시험 발송을 먼저 하세요"
    2. `N == len(대상)` → 다르면 실제 인원을 알려줌
    3. `len(대상) <= max_per_run`
    그 뒤 한 명씩 보내고 `delay_seconds` 쉰다. 한 명 실패는 기록하고 계속한다. 끝에 성공·실패 수 출력, 실패가 있으면 종료 코드 1.
  - `status <호 파일>`: 카테고리별 발송·실패·남은 인원.
  - `plan`: `calendar.json`(항목: `issue_id, period, theme, topic, categories, prepare_from, send_from`)에서 `prepare_from <= today`이고 발송 기록이 없는 호를 알려줌.

- [ ] **Step 1: 시험 작성** (CSV 수신자, 가짜 fetch, 가짜 SMTP, `tmp_path`를 `out_dir`로)
  - `test_build_summary_lists_counts_per_category`
  - `test_build_writes_html_per_category`
  - `test_build_json_output_is_valid_json`
  - `test_build_stops_on_feed_error`: 종료 코드 2, html 파일 없음
  - `test_test_sends_only_to_test_recipients`: 가짜 SMTP가 받은 주소가 `test_recipients`뿐
  - `test_send_refused_without_test`
  - `test_send_refused_after_issue_edit`: `test` 뒤 호 파일 제목 수정 → 거부
  - `test_send_refused_on_confirm_mismatch`: 메시지에 실제 인원
  - `test_send_refused_over_max_per_run`
  - `test_send_one_message_per_recipient`
  - `test_send_twice_sends_nothing_second_time`
  - `test_send_resumes_after_failure`: 가짜 SMTP가 두 번째 사람에서 예외 → 종료 코드 1, 다시 `send --confirm 1` 하면 그 사람에게만
  - `test_status_counts`
  - `test_plan_lists_due_unsent_issue`
- [ ] **Step 2–5:** 실패 확인 → 구현 → `pytest -q`(전체) → 커밋

### Task 7: 헤르메스 안내문과 설치 안내

**Files:**
- Create: `docs/hermes-guide.md`
- Modify: `README.md`

- [ ] **Step 1: `docs/hermes-guide.md` 작성.** 설계서 8절의 내용에 실제 명령과 출력 예시를 더한다. 반드시 들어갈 규칙: 사례·사진은 실제 블로그 글에서만, 지시가 모호하면 보내지 않고 다시 묻기, `send`의 `--confirm`에는 대표에게 보고한 인원을 그대로 적기, 발송 뒤 `status` 보고.
- [ ] **Step 2: `README.md` 작성.** 설치(`pip install -r requirements.txt`), `config.json` 만들기, 네이버 SMTP 켜기, 구글 인증 파일 위치 적기, 명령 다섯 개, 영업 달력 고치기.
- [ ] **Step 3: 끝에서 끝까지 확인.** 예시 호와 CSV 견본, 가짜 SMTP 대신 로컬 디버그 SMTP 서버로 `build → test → send → status`를 실제로 돌려 출력과 받은 메일을 확인한다.
- [ ] **Step 4: 커밋**
