"""메일용 HTML. 표와 줄 안 스타일만 쓴다(Outlook·정부 웹메일 대응)."""
from html import escape

FONT = "'Malgun Gothic','맑은 고딕','Apple SD Gothic Neo',sans-serif"
NAVY, DARK, GRAY, LIGHT, PALE = "#1f3c88", "#1a1f2b", "#6b7280", "#f4f5f7", "#e8edf8"
FOOT = "#1f2430"


def e(s):
    return escape(str(s), quote=True)


def _button(href, label, bg, color, size=14):
    return (f'<table role="presentation" cellpadding="0" cellspacing="0" border="0" align="right"><tr>'
            f'<td bgcolor="{bg}" style="background:{bg};border-radius:999px;">'
            f'<a href="{e(href)}" target="_blank" style="display:inline-block;padding:11px 20px;font-family:{FONT};'
            f'font-size:{size}px;font-weight:700;color:{color};text-decoration:none;white-space:nowrap;">{e(label)}</a>'
            f'</td></tr></table>')


def _section_head(label, title, sub=None, right=""):
    sub_html = (f'<div style="font-size:14px;color:{GRAY};padding-top:6px;line-height:1.6;">{e(sub)}</div>'
                if sub else "")
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
            f'<td style="font-family:{FONT};">'
            f'<div style="font-size:12px;font-weight:700;letter-spacing:2px;color:{NAVY};">{e(label)}</div>'
            f'<div style="font-size:22px;font-weight:700;color:{DARK};padding-top:6px;line-height:1.4;">{e(title)}</div>'
            f'{sub_html}</td>{right}</tr></table>')


def _card(img_cid, alt, inner, href=None):
    img = (f'<img src="cid:{img_cid}" alt="{e(alt)}" width="304" border="0" '
           f'style="display:block;width:100%;height:auto;border-radius:12px 12px 0 0;">')
    if href:
        img = f'<a href="{e(href)}" target="_blank" style="text-decoration:none;">{img}</a>'
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#ffffff" '
            f'style="background:#ffffff;border-radius:12px;"><tr><td>{img}</td></tr>'
            f'<tr><td style="padding:14px 16px 18px 16px;font-family:{FONT};">{inner}</td></tr></table>')


def _pair(left, right):
    """두 칸짜리 줄. 좁은 화면에서는 위아래로 쌓인다(지원하는 메일 프로그램에서만)."""
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
            f'<td class="col" width="50%" valign="top" style="padding:0 8px 16px 0;">{left}</td>'
            f'<td class="col" width="50%" valign="top" style="padding:0 0 16px 8px;">{right}</td></tr></table>')


def build_html(v):
    """v: render.py가 만든 값 묶음(dict)."""
    t = v["theme"]
    bg, accent = t["bg"], t["accent"]
    pad = "padding-left:40px;padding-right:40px;"

    deco = ""
    if v["has_deco"]:
        deco = ('<td align="right" valign="top" width="190"><img src="cid:deco" alt="" width="190" border="0" '
                'style="display:block;width:190px;height:auto;"></td>')
    note = ""
    if v["note"]:
        note = (f'<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin-bottom:18px;"><tr>'
                f'<td bgcolor="{t["box"]}" style="background:{t["box"]};border:1px solid {t["box_border"]};'
                f'border-radius:8px;padding:10px 14px;font-family:{FONT};font-size:14px;line-height:1.5;'
                f'font-weight:700;color:#ffffff;">{e(v["note"])}</td></tr></table>')

    stats = ""
    for i, s in enumerate(v["stats"]):
        border = f"border-left:1px solid {t['box_border']};" if i else ""
        stats += (f'<td width="33%" align="center" style="{border}font-family:{FONT};padding:4px 0;">'
                  f'<span style="font-size:28px;font-weight:700;color:{accent};">{e(s["value"])}</span>'
                  f'<span style="font-size:13px;font-weight:700;color:{accent};">{e(s.get("unit", ""))}</span>'
                  f'<div style="font-size:12px;color:#e6ebf5;padding-top:4px;">{e(s["label"])}</div></td>')

    cards = []
    for i, c in enumerate(v["cards"], 1):
        inner = (f'<span style="display:inline-block;background:{PALE};color:{NAVY};font-size:12px;font-weight:700;'
                 f'padding:4px 10px;border-radius:999px;">{e(c["tag"])}</span>'
                 f'<div style="font-size:17px;font-weight:700;color:{DARK};padding-top:10px;line-height:1.4;">{e(c["title"])}</div>'
                 f'<div style="font-size:13px;color:{GRAY};padding-top:6px;line-height:1.6;">{e(c["description"])}</div>')
        cards.append(_card(f"card{i}", c["title"], inner, c.get("url")))

    def channel_card(key, badge, badge_bg, link_label):
        c = v["channel"][key]
        inner = (f'<span style="display:inline-block;background:{badge_bg};color:#ffffff;font-size:11px;font-weight:700;'
                 f'padding:3px 9px;border-radius:999px;">{badge}</span>'
                 f'<div style="font-size:16px;font-weight:700;color:{DARK};padding-top:10px;line-height:1.4;">{e(c["title"])}</div>'
                 f'<div style="padding-top:8px;"><a href="{e(c["url"])}" target="_blank" style="font-size:13px;'
                 f'font-weight:700;color:{NAVY};text-decoration:none;">{link_label} &rarr;</a></div>')
        return _card(key, c["title"], inner, c["url"])

    chips = "".join(
        f'<span style="display:inline-block;background:#ffffff;border:1px solid #dadbe0;border-radius:999px;'
        f'padding:7px 14px;margin:0 6px 8px 0;font-size:13px;font-weight:700;color:{DARK};">{e(m)}</span>'
        for m in v["program"]["methods"])

    def item(it):
        return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#ffffff" '
                f'style="background:#ffffff;border-radius:12px;"><tr>'
                f'<td style="padding:14px 16px;font-family:{FONT};border-left:4px solid {NAVY};border-radius:12px;">'
                f'<div style="font-size:15px;font-weight:700;color:{DARK};">{e(it["title"])}</div>'
                f'<div style="font-size:12px;color:{GRAY};padding-top:5px;line-height:1.5;">{e(it["description"])}</div>'
                f'</td></tr></table>')
    items = v["program"]["items"]
    item_rows = "".join(_pair(item(items[i]), item(items[i + 1]) if i + 1 < len(items) else "")
                        for i in range(0, len(items), 2))

    def sub_head(text):
        return (f'<div style="font-family:{FONT};font-size:15px;font-weight:700;color:{DARK};'
                f'border-left:4px solid {NAVY};padding-left:8px;margin:18px 0 12px 0;">{text}</div>')

    program_link = (f'<td align="right" valign="bottom" style="font-family:{FONT};white-space:nowrap;">'
                    f'<a href="{e(v["proposal"])}" target="_blank" style="font-size:13px;font-weight:700;color:{NAVY};'
                    f'text-decoration:none;">프로그램 전체 보기 &rarr;</a></td>')

    co = v["company"]
    return f'''<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(v["subject"])}</title>
<style>@media (max-width:600px){{.col{{display:block!important;width:100%!important;padding-left:0!important;padding-right:0!important}}.pad{{padding-left:20px!important;padding-right:20px!important}}.h1{{font-size:28px!important}}}}</style>
</head>
<body style="margin:0;padding:0;background:#e9ebf0;">
<div style="display:none;max-height:0;overflow:hidden;font-size:1px;line-height:1px;color:#e9ebf0;">{e(v["hero"]["description"])}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#e9ebf0" style="background:#e9ebf0;"><tr><td align="center">
<table role="presentation" width="720" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:720px;">

<tr><td class="pad" bgcolor="{bg}" style="background:{bg};{pad}padding-top:18px;padding-bottom:6px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
<td style="font-family:{FONT};font-size:11px;font-weight:700;letter-spacing:2px;color:#ffffff;">SAFETYTECH NEWSLETTER</td>
<td align="right" style="font-family:{FONT};font-size:11px;font-weight:700;letter-spacing:1px;color:#ffffff;">{e(v["year"])} &middot; VOL.{e(v["vol"])}</td>
</tr></table></td></tr>

<tr><td class="pad" bgcolor="{bg}" style="background:{bg};{pad}padding-top:14px;padding-bottom:44px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
<td valign="top" style="font-family:{FONT};font-size:13px;font-weight:700;color:{accent};padding-top:12px;">{e(v["period"])}</td>{deco}
</tr></table>
{note}
<div class="h1" style="font-family:{FONT};font-size:40px;font-weight:700;line-height:1.3;color:#ffffff;">{e(v["hero"]["title"])}</div>
<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:14px 0 12px 0;"><tr><td width="48" height="5" bgcolor="{accent}" style="background:{accent};font-size:0;line-height:0;border-radius:3px;">&nbsp;</td></tr></table>
<div style="font-family:{FONT};font-size:24px;font-weight:700;line-height:1.4;color:#ffffff;">{e(v["hero"]["subtitle"])}</div>
<div style="font-family:{FONT};font-size:15px;line-height:1.6;color:#e6ebf5;padding-top:6px;padding-bottom:24px;">{e(v["hero"]["description"])}</div>
<a href="{e(v["hero"]["blog_url"])}" target="_blank" style="text-decoration:none;"><img src="cid:hero" alt="{e(v["hero"]["caption"])}" width="640" border="0" style="display:block;width:100%;height:auto;border-radius:16px;"></a>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:22px;"><tr>
<td class="col" valign="middle" style="font-family:{FONT};font-size:14px;line-height:1.5;padding-bottom:10px;"><a href="{e(v["hero"]["blog_url"])}" target="_blank" style="color:#ffffff;text-decoration:none;">{e(v["hero"]["caption"])} <span style="color:{accent};">&rsaquo;</span></a></td>
<td class="col" align="right" valign="middle" style="padding-bottom:10px;">{_button(v["proposal"], "우리 기관 맞춤 제안서 보기 →", accent, FOOT)}</td>
</tr></table>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="{t["box"]}" style="background:{t["box"]};border:1px solid {t["box_border"]};border-radius:14px;margin-top:18px;"><tr><td style="padding:20px 24px;">
<div style="font-family:{FONT};font-size:13px;font-weight:700;color:#ffffff;text-align:center;padding-bottom:12px;">{e(v["stats_title"])}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>{stats}</tr></table>
</td></tr></table>
</td></tr>

<tr><td class="pad" bgcolor="{LIGHT}" style="background:{LIGHT};{pad}padding-top:48px;padding-bottom:32px;">
{_section_head("EDUCATION", "우리가 만난 현장")}
<div style="height:24px;line-height:24px;font-size:0;">&nbsp;</div>
{_pair(cards[0], cards[1])}{_pair(cards[2], cards[3])}
</td></tr>

<tr><td class="pad" bgcolor="{PALE}" style="background:{PALE};{pad}padding-top:48px;padding-bottom:32px;">
{_section_head("CHANNEL", "영상과 글로도 안전택을 만나보세요", "교육 현장의 생생한 이야기를 유튜브와 블로그에 꾸준히 올리고 있어요")}
<div style="height:24px;line-height:24px;font-size:0;">&nbsp;</div>
{_pair(channel_card("youtube", "YouTube", "#e62117", "영상 보러가기"), channel_card("blog", "Blog", "#03a94d", "글 읽으러 가기"))}
</td></tr>

<tr><td class="pad" bgcolor="{LIGHT}" style="background:{LIGHT};{pad}padding-top:44px;padding-bottom:28px;">
{_section_head("PROGRAM", "안전택 교육 프로그램", None, program_link)}
{sub_head("교육 운영 방식")}
<div style="font-family:{FONT};line-height:1.2;">{chips}</div>
{sub_head("대표 교육 아이템")}
{item_rows}
</td></tr>

<tr><td class="pad" bgcolor="{accent}" style="background:{accent};{pad}padding-top:16px;padding-bottom:16px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
<td class="col" valign="middle" style="font-family:{FONT};font-size:16px;font-weight:700;color:{FOOT};padding:6px 0;">{e(v["cta_banner"])}</td>
<td class="col" align="right" valign="middle" style="padding:6px 0;">
<table role="presentation" cellpadding="0" cellspacing="0" border="0" align="right"><tr>
<td bgcolor="{FOOT}" style="background:{FOOT};border-radius:999px;"><a href="tel:{e(co["tel"])}" style="display:inline-block;padding:10px 16px;font-family:{FONT};font-size:13px;font-weight:700;color:#ffffff;text-decoration:none;white-space:nowrap;">Tel {e(co["tel"])}</a></td>
<td width="8" style="font-size:0;">&nbsp;</td>
<td bgcolor="{NAVY}" style="background:{NAVY};border-radius:999px;"><a href="{e(v["proposal_request"])}" target="_blank" style="display:inline-block;padding:10px 16px;font-family:{FONT};font-size:13px;font-weight:700;color:#ffffff;text-decoration:none;white-space:nowrap;">맞춤 제안서 받기 &rarr;</a></td>
</tr></table></td>
</tr></table></td></tr>

<tr><td class="pad" bgcolor="{FOOT}" style="background:{FOOT};{pad}padding-top:36px;padding-bottom:32px;font-family:{FONT};">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
<td valign="middle"><table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>
<td valign="middle"><img src="cid:logo" alt="{e(co.get("brand", co["name"]))}" width="30" border="0" style="display:block;width:30px;height:auto;"></td>
<td valign="middle" style="padding-left:8px;font-family:{FONT};font-size:20px;font-weight:700;color:#ffffff;">{e(co.get("brand", co["name"]))}</td>
<td valign="middle" style="padding-left:10px;font-family:{FONT};font-size:12px;color:#9aa1b2;">by {e(co["name"])} SAFETYTECH</td>
</tr></table></td>
<td align="right" valign="middle" style="font-family:{FONT};font-size:13px;">
<a href="{e(v["links"]["youtube"])}" target="_blank" style="color:#ffffff;text-decoration:none;font-weight:700;">YouTube</a>
<span style="color:#5b6275;">&nbsp;|&nbsp;</span>
<a href="{e(v["links"]["blog"])}" target="_blank" style="color:#ffffff;text-decoration:none;font-weight:700;">Blog</a></td>
</tr></table>
<div style="font-size:14px;line-height:1.9;color:#e3e6ee;padding-top:20px;">Tel&nbsp;&nbsp;{e(co["tel"])}<br>Email&nbsp;&nbsp;{e(co["email"])}<br>{e(co["address"])}</div>
<div style="border-top:1px solid #3a4052;margin-top:20px;padding-top:16px;font-size:11px;line-height:1.7;color:#9aa1b2;">
{e(v["footer_notice"])}<br>
수신을 원하지 않으시면 <a href="{e(v["unsubscribe"])}" style="color:{accent};text-decoration:underline;">[수신거부]</a>를 눌러 회신해 주세요.<br>
If you no longer wish to receive this email, please reply via <a href="{e(v["unsubscribe"])}" style="color:{accent};text-decoration:underline;">[Unsubscribe]</a>.
</div></td></tr>

<tr><td height="8" bgcolor="{bg}" style="background:{bg};font-size:0;line-height:0;">&nbsp;</td></tr>
</table></td></tr></table>
</body></html>'''


def build_text(v):
    co = v["company"]
    lines = []
    if v["note"]:
        lines += [v["note"], ""]
    lines += [v["hero"]["title"], v["hero"]["subtitle"], v["hero"]["description"], "",
              f"[{v['hero']['caption']}] {v['hero']['blog_url']}", "",
              "▶ 우리 기관 맞춤 제안서 보기", v["proposal"], "",
              v["stats_title"] + ": " + ", ".join(f"{s['label']} {s['value']}{s.get('unit', '')}" for s in v["stats"]),
              "", "■ 우리가 만난 현장"]
    for c in v["cards"]:
        lines.append(f"- [{c['tag']}] {c['title']}: {c['description']}" + (f" {c['url']}" if c.get("url") else ""))
    lines += ["", "■ 영상과 글",
              f"- 유튜브: {v['channel']['youtube']['title']} {v['channel']['youtube']['url']}",
              f"- 블로그: {v['channel']['blog']['title']} {v['channel']['blog']['url']}", "",
              "■ " + v["cta_banner"], f"전화 {co['tel']}", "맞춤 제안서 받기 " + v["proposal_request"], "",
              "--", f"{co['name']} | Tel {co['tel']} | {co['email']}", co["address"], v["footer_notice"],
              f"수신을 원하지 않으시면 {v['sender_address']} 로 제목에 '수신거부'라고 적어 회신해 주세요."]
    return "\n".join(lines) + "\n"
