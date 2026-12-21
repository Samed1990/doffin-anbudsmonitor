import os
import re
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from .api import DataError
from .gmail import deliver
from .reports import TEMPLATES, norwegian_date


def recipients(value):
    addresses = [address.strip() for address in re.split(r"[,;]", value) if address.strip()]
    if not addresses or any(not re.fullmatch(r"[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+", a) for a in addresses):
        raise DataError("EMAIL_TO må inneholde én eller flere gyldige adresser atskilt med komma.")
    return addresses


def build_message(r, folder, settings, sender, recipient):
    message = EmailMessage()
    message["From"], message["To"] = sender, ", ".join(recipients(recipient))
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = make_msgid()
    title = f"Doffin | Bygg og anlegg | {norwegian_date(r['end'])} | {len(r['records'])} relevante treff"
    message["Subject"] = title if r["complete"] else "[Ufullstendig] " + title
    if not r["complete"]:
        summary = f"Ufullstendig datainnhenting. Antall avvik: {len(r['errors'])}."
    elif not r["records"]:
        summary = "Ingen nye relevante kunngjøringer ble funnet i dagens gjennomgang."
    else:
        summary = f"{r['relevant']} relevante i perioden, {r['active']} aktive og {r['catchup']} fra tidligere dager."
    lines = [summary, *r["errors"]]
    if r.get("match_summary"):
        lines.append(r["match_summary"])
    for row in r["records"]:
        source = row.get("source", "CPV-kode")
        if row.get("words"):
            source += " · " + ", ".join(row["words"])
        lines.append(f"{row['period']} | {row['title']} | {source} | {row['status']} | {row['url']}")
    message.set_content("\n".join(lines))
    message.add_alternative(TEMPLATES.get_template("email.html").render(r=r, summary=summary), subtype="html")
    if r["records"]:
        attachments = []
        if settings.get("attach_xlsx"):
            attachments.append(("xlsx", "application", "vnd.openxmlformats-officedocument.spreadsheetml.sheet"))
        if settings.get("attach_csv"):
            attachments.append(("csv", "text", "csv"))
        if settings.get("attach_json"):
            attachments.append(("json", "application", "json"))
        for ext, major, minor in attachments:
            path = folder / f"rapport.{ext}"
            message.add_attachment(path.read_bytes(), maintype=major, subtype=minor, filename=path.name)
    return message


def send_report(report, folder, settings):
    sender, recipient = os.getenv("EMAIL_FROM"), os.getenv("EMAIL_TO")
    if not sender or not recipient:
        raise DataError("E-postkonfigurasjon mangler. Sjekk EMAIL_FROM og EMAIL_TO.")
    message = build_message(report, folder, settings, sender, recipient)
    deliver(message)
