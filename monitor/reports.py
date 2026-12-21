import csv
import json
import re
from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

from .core import ACTIVE, PLANNED, ROOT, UNKNOWN, write_json

HEADERS = ["Periode", "Prosjekt / anskaffelse", "Oppdragsgiver", "Sted", "Kategori", "CPV-kode",
           "Estimert verdi", "Publisert", "Tilbudsfrist", "Dager igjen", "Status", "Lenke til Doffin",
           "Treffgrunnlag", "Ord og fraser"]
TEMPLATES = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=select_autoescape(["html"]))


def norwegian_date(value):
    return date.fromisoformat(value[:10]).strftime("%d.%m.%Y") if value else UNKNOWN


TEMPLATES.filters["dato"] = norwegian_date


def overview(row):
    return [row["period"], row["title"], row["buyer"], row["place"], ", ".join(row["categories"]),
            ", ".join(row["codes"]), row["estimate"], date.fromisoformat(row["published"]),
            date.fromisoformat(row["deadline"]) if row["deadline"] else UNKNOWN,
            row["days"] if row["days"] is not None else UNKNOWN, row["status"], row["url"],
            row.get("source", "CPV-kode"), ", ".join(row.get("words", []))]


def safe_csv(value):
    if isinstance(value, str) and (value.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠"))
                                   or value.startswith(("\t", "\n", "\r"))):
        return "'" + value
    return value


def sheet(book, title, headers, rows, link_column=None):
    page = book.create_sheet(title)
    page.append(headers)
    widths = [len(h) for h in headers]
    for values in rows:
        page.append([ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) and v else
                     UNKNOWN if v is None or v == "" else v for v in values])
        for index, cell in enumerate(page[page.max_row]):
            value = cell.value
            if isinstance(value, str):
                cell.data_type = "s"
                if index == link_column and re.fullmatch(r"https://www\.doffin\.no/notices/[0-9]{4}-[0-9]{5,8}", value):
                    cell.hyperlink = value
                    cell.style = "Hyperlink"
            if isinstance(value, date):
                cell.number_format = "dd.mm.yyyy"
            widths[index] = max(widths[index], min(50, len(str(value))))
    for cell in page[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = PatternFill("solid", fgColor="285646")
        cell.alignment = Alignment(vertical="center")
    page.row_dimensions[1].height = 25
    page.auto_filter.ref = page.dimensions
    page.freeze_panes = "B2"
    for i, width in enumerate(widths, 1):
        page.column_dimensions[get_column_letter(i)].width = width + 3


def export(report, folder):
    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    rows = report["records"]
    html = TEMPLATES.get_template("report.html").render(r=report, unknown=UNKNOWN,
                                                       css=(ROOT/"static/style.css").read_text(encoding="utf-8"))
    (folder / "rapport.html").write_text(html, encoding="utf-8")
    with (folder / "rapport.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file, delimiter=";", quoting=csv.QUOTE_ALL)
        writer.writerow(HEADERS)
        writer.writerows([safe_csv(v) for v in overview(row)] for row in rows)
    book = Workbook()
    book.remove(book.active)
    for name, selected in [
        ("Oversikt", rows), ("Aktive konkurranser", [r for r in rows if r["status"] == ACTIVE]),
        ("Planlagte anskaffelser", [r for r in rows if r["status"] in PLANNED]),
        ("Endringer og resultater", [r for r in rows if r["status"] not in PLANNED | {ACTIVE}]),
    ]:
        sheet(book, name, HEADERS, map(overview, selected), 11)
    sheet(book, "Delkontrakter", ["Doffin-ID", "Delkontrakt", "Felt", "Verdi"],
          ([r["id"], lot["ID"], key, val] for r in rows for lot in r["lots"] for key, val in lot.items()))
    sheet(book, "CPV-analyse", ["Doffin-ID", "Kode", "Kategori", "Nivå", "Type", "Inkludert fordi"],
          ([r["id"], *[m[k] for k in ("code", "category", "scope", "kind", "reason")]]
           for r in rows for m in r["matches"]))
    sheet(book, "Alle datafelter", ["Doffin-ID", "Felt", "Verdi"],
          ([r["id"], k, json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v]
           for r in rows for k, v in {**r, **r["fields"]}.items() if k != "fields"))
    sheet(book, "Kjøringslogg", ["Måling", "Verdi"],
          [["Generert", report["at"]], ["Fra", report["start"]], ["Til", report["end"]],
           ["Unike hentet", report["fetched"]], ["Relevante", len(rows)], ["Aktive i perioden", report["active"]],
           ["Status", "Fullført" if report["complete"] else "Ufullstendig"],
           ["Feil", len(report["errors"])], *[["Avvik", e] for e in report["errors"]]])
    book.save(folder / "rapport.xlsx")
    temporary = folder / "rapport.json.tmp"
    write_json(temporary, report)
    temporary.replace(folder / "rapport.json")
