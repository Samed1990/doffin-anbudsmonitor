import os
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from .api import DataError
from .reports import TEMPLATES, norwegian_date


def build_message(r, folder, settings, sender, recipient):
    message = EmailMessage()
    message["From"], message["To"] = sender, recipient
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = make_msgid()
    title = f"Doffin | Bygg og anlegg | {norwegian_date(r['end'])} | {r['active']} nye relevante anbud"
    message["Subject"] = title if r["complete"] else "[Ufullstendig] " + title
    if not r["complete"]:
        summary = f"Ufullstendig datainnhenting. Antall avvik: {len(r['errors'])}."
    elif not r["records"]:
        summary = "Ingen nye relevante kunngjøringer ble funnet i dagens gjennomgang."
    else:
        summary = f"{r['relevant']} relevante i perioden, {r['active']} aktive og {r['catchup']} fra tidligere dager."
    lines = [summary, *r["errors"]]
    lines.extend(f"{row['period']} | {row['title']} | {row['status']} | {row['url']}" for row in r["records"])
    message.set_content("\n".join(lines))
    message.add_alternative(TEMPLATES.get_template("email.html").render(r=r, summary=summary), subtype="html")
    if r["records"]:
        attachments = [("xlsx", "application", "vnd.openxmlformats-officedocument.spreadsheetml.sheet")]
        if settings["attach_csv"]:
            attachments.append(("csv", "text", "csv"))
        if settings["attach_json"]:
            attachments.append(("json", "application", "json"))
        for ext, major, minor in attachments:
            path = folder / f"rapport.{ext}"
            message.add_attachment(path.read_bytes(), maintype=major, subtype=minor, filename=path.name)
    return message


def send_report(report, folder, settings):
    required = ("SMTP_HOST", "SMTP_PORT", "SMTP_USERNAME", "SMTP_PASSWORD", "EMAIL_FROM", "EMAIL_TO")
    if any(not os.getenv(key) for key in required):
        raise DataError("E-postkonfigurasjon mangler. Sjekk SMTP-variablene, EMAIL_FROM og EMAIL_TO.")
    try:
        message = build_message(report, folder, settings, os.environ["EMAIL_FROM"], os.environ["EMAIL_TO"])
        context = ssl.create_default_context()
        host, port = os.environ["SMTP_HOST"], int(os.environ["SMTP_PORT"])
        if port == 465:
            smtp = smtplib.SMTP_SSL(host, port, context=context, timeout=30)
        else:
            smtp = smtplib.SMTP(host, port, timeout=30)
        with smtp:
            if port != 465:
                smtp.starttls(context=context)
            smtp.login(os.environ["SMTP_USERNAME"], os.environ["SMTP_PASSWORD"])
            smtp.send_message(message)
    except (OSError, ValueError, smtplib.SMTPException):
        raise DataError("E-postsending feilet. Sjekk TLS, konto, app-passord og mottaker.") from None
