"""메일 조립과 SMTP 발송."""
import smtplib
import urllib.parse
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid


def build_message(rendered, sender, to, subject_prefix=""):
    msg = EmailMessage()
    addr = sender["address"]
    msg["Subject"] = subject_prefix + rendered.subject
    msg["From"] = formataddr((sender["name"], addr))
    msg["To"] = to
    msg["Reply-To"] = addr
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=addr.split("@")[-1])
    msg["List-Unsubscribe"] = f"<mailto:{addr}?subject={urllib.parse.quote('수신거부')}>"
    msg.set_content(rendered.text)
    msg.add_alternative(rendered.html, subtype="html")
    html_part = msg.get_payload()[1]
    for cid, data in rendered.images.items():
        subtype = "png" if data[:4] == b"\x89PNG" else "jpeg"
        html_part.add_related(data, maintype="image", subtype=subtype, cid=f"<{cid}>",
                        filename=f"{cid}.{'png' if subtype == 'png' else 'jpg'}", disposition="inline")
    return msg


class Mailer:
    def __init__(self, sender, smtp_factory=smtplib.SMTP_SSL):
        self.sender, self.factory, self.smtp = sender, smtp_factory, None

    def __enter__(self):
        port = int(self.sender["smtp_port"])
        if self.factory is smtplib.SMTP_SSL and port == 587:
            self.smtp = smtplib.SMTP(self.sender["smtp_host"], port, timeout=30)
            self.smtp.starttls()
        else:
            self.smtp = self.factory(self.sender["smtp_host"], port, timeout=30)
        self.smtp.login(self.sender["address"], self.sender["password"])
        return self

    def send(self, msg):
        self.smtp.send_message(msg)

    def __exit__(self, *exc):
        try:
            self.smtp.quit()
        except Exception:
            pass
        return False
